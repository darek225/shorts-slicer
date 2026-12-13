#!/usr/bin/env python3
"""Shorts Slicer: cut the most active moments of a video into vertical 9:16 clips.

Stdlib only. Shells out to ffmpeg and ffprobe, which must be on PATH.

How activity is scored:
  - Audio: the audio track is decoded to a mono WAV (via ffmpeg) and the
    RMS level is computed in pure Python over 0.5 second buckets.
  - Video: ffmpeg scene-change detection contributes a score per bucket.
  - Bucket scores are combined and normalised, candidate windows are
    ranked by their mean bucket score, and picks are chosen greedily
    with a non-overlap rule so clips do not all come from one spot.
    If there is no usable audio or scene signal, windows are spread
    evenly across the video.
"""

import argparse
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

BUCKET_SECONDS = 0.5


def fail(message):
    print(f"error: {message}", file=sys.stderr)
    return 2


def run(cmd, **kwargs):
    return subprocess.run(cmd, capture_output=True, text=True, **kwargs)


def probe(path):
    """Return (duration_seconds, video_width, video_height, has_audio) or raise ValueError."""
    result = run([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path),
    ])
    if result.returncode != 0:
        raise ValueError(f"ffprobe could not read '{path}'")
    try:
        data = json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ValueError(f"ffprobe returned unreadable output for '{path}'")

    duration = None
    fmt_duration = (data.get("format") or {}).get("duration")
    if fmt_duration is not None:
        try:
            duration = float(fmt_duration)
        except (TypeError, ValueError):
            duration = None

    width = height = None
    has_audio = False
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video" and width is None:
            width = stream.get("width")
            height = stream.get("height")
            if duration is None and stream.get("duration"):
                try:
                    duration = float(stream["duration"])
                except (TypeError, ValueError):
                    pass
        elif stream.get("codec_type") == "audio":
            has_audio = True

    if width is None or height is None:
        raise ValueError(f"'{path}' has no video stream")
    if not duration or duration <= 0:
        raise ValueError(f"could not determine the duration of '{path}'")
    return duration, int(width), int(height), has_audio


def audio_scores(path, bucket_count):
    """RMS level per bucket, normalised to 0..1. Returns None if unusable."""
    scores = [0.0] * bucket_count
    with tempfile.TemporaryDirectory(prefix="shorts-slicer-") as tmp:
        wav_path = Path(tmp) / "audio.wav"
        result = run([
            "ffmpeg", "-y", "-v", "error", "-i", str(path),
            "-vn", "-ac", "1", "-ar", "16000", str(wav_path),
        ])
        if result.returncode != 0 or not wav_path.exists():
            return None
        try:
            with wave.open(str(wav_path), "rb") as wav:
                rate = wav.getframerate()
                channels = wav.getnchannels()
                width_bytes = wav.getsampwidth()
                frames = wav.getnframes()
                if width_bytes != 2 or frames == 0:
                    return None
                raw = wav.readframes(frames)
        except (wave.Error, EOFError, OSError):
            return None

    samples = struct.unpack(f"<{len(raw) // 2}h", raw)
    samples_per_bucket = max(1, int(rate * channels * BUCKET_SECONDS))
    sums = [0.0] * bucket_count
    counts = [0] * bucket_count
    for i, sample in enumerate(samples):
        bucket = (i // samples_per_bucket)
        if bucket >= bucket_count:
            break
        sums[bucket] += float(sample) * float(sample)
        counts[bucket] += 1
    for b in range(bucket_count):
        if counts[b]:
            scores[b] = math.sqrt(sums[b] / counts[b])
    peak = max(scores) if scores else 0.0
    if peak <= 0:
        return None
    return [s / peak for s in scores]


def scene_scores(path, bucket_count):
    """Scene-change score per bucket, normalised to 0..1. Returns None if unusable."""
    scores = [0.0] * bucket_count
    result = run([
        "ffmpeg", "-v", "info", "-i", str(path), "-an",
        "-vf", "select='gt(scene,0.05)',metadata=print",
        "-f", "null", "-",
    ])
    text = (result.stderr or "") + "\n" + (result.stdout or "")
    current_time = None
    found = False
    for line in text.splitlines():
        line = line.strip()
        if "pts_time:" in line:
            for token in line.split():
                if token.startswith("pts_time:"):
                    try:
                        current_time = float(token.split(":", 1)[1])
                    except ValueError:
                        current_time = None
        elif line.startswith("lavfi.scene_score=") and current_time is not None:
            try:
                value = float(line.split("=", 1)[1])
            except ValueError:
                continue
            bucket = int(current_time / BUCKET_SECONDS)
            if 0 <= bucket < bucket_count:
                scores[bucket] = max(scores[bucket], value)
                found = True
    if not found:
        return None
    peak = max(scores) if scores else 0.0
    if peak <= 0:
        return None
    return [s / peak for s in scores]


def pick_windows(duration, length, count, bucket_scores):
    """Return a chronologically sorted list of clip start times."""
    if duration <= length:
        return [0.0]

    step = max(1.0, min(5.0, length / 2.0))
    starts = []
    t = 0.0
    while t <= duration - length + 1e-9:
        starts.append(round(t, 3))
        t += step
    if not starts:
        starts = [0.0]

    def window_score(start):
        if bucket_scores is None:
            return 0.0
        lo = int(start / BUCKET_SECONDS)
        hi = min(len(bucket_scores), int(math.ceil((start + length) / BUCKET_SECONDS)))
        if hi <= lo:
            return 0.0
        window = bucket_scores[lo:hi]
        return sum(window) / len(window)

    ranked = sorted(starts, key=lambda s: (-window_score(s), s))
    picked = []
    for start in ranked:
        if len(picked) >= count:
            break
        if all(start + length <= p - 1e-9 or start >= p + length - 1e-9 for p in picked):
            picked.append(start)

    return sorted(picked)


def crop_geometry(width, height):
    """Largest centred exact 9:16 crop, and the output size for it.

    Crop and output dimensions are multiples of 18 wide and 32 high, so
    the 9:16 ratio is exact and both dimensions stay even for yuv420p.
    Output is 1080x1920 when the crop is at least that large.
    """
    k = min(width // 18, height // 32)
    if k < 1:
        raise ValueError(f"source video {width}x{height} is too small for a 9:16 crop")
    crop_w, crop_h = 18 * k, 32 * k
    if k >= 60:
        out_w, out_h = 1080, 1920
    else:
        out_w, out_h = crop_w, crop_h
    x = (width - crop_w) // 2
    y = (height - crop_h) // 2
    # Keep the crop origin even so encoders do not shift the frame.
    x -= x % 2
    y -= y % 2
    return crop_w, crop_h, x, y, out_w, out_h


def cut_clip(source, start, length, dest, geometry):
    crop_w, crop_h, x, y, out_w, out_h = geometry
    vf = f"crop={crop_w}:{crop_h}:{x}:{y},scale={out_w}:{out_h},setsar=1"
    result = run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{length:.3f}",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "aac", "-b:a", "128k",
        "-movflags", "+faststart",
        str(dest),
    ])
    if result.returncode != 0 or not dest.exists():
        try:
            if dest.exists():
                dest.unlink()
        except OSError:
            pass
        detail = (result.stderr or "").strip().splitlines()
        suffix = f": {detail[-1][:200]}" if detail else ""
        raise ValueError(f"ffmpeg failed cutting clip at {start:.1f}s{suffix}")


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="shorts_slicer",
        description="Cut the most active moments of a video into vertical 9:16 clips.",
    )
    parser.add_argument("input", help="input video file")
    parser.add_argument("-n", "--count", "--clips", dest="count", type=int, default=5,
                        help="number of clips to cut (default: 5)")
    parser.add_argument("-l", "--length", type=float, default=30.0,
                        help="clip length in seconds (default: 30)")
    parser.add_argument("-o", "--output-dir", default="./clips",
                        help="output directory (default: ./clips)")
    args = parser.parse_args(argv)
    if args.count < 1:
        parser.error("--count must be at least 1")
    if args.length <= 0:
        parser.error("--length must be greater than 0")
    return args


def main(argv=None):
    args = parse_args(argv)

    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            return fail(f"{tool} not found on PATH. Install ffmpeg first.")

    source = Path(args.input)
    if not source.exists():
        return fail(f"input file not found: {args.input}")
    if not source.is_file():
        return fail(f"input is not a file: {args.input}")
    if source.stat().st_size == 0:
        return fail(f"input file is empty: {args.input}")

    try:
        duration, width, height, has_audio = probe(source)
        geometry = crop_geometry(width, height)
    except ValueError as exc:
        return fail(str(exc))

    bucket_count = max(1, int(math.ceil(duration / BUCKET_SECONDS)))
    combined = None
    used_audio = False
    used_scene = False
    if has_audio:
        audio = audio_scores(source, bucket_count)
        if audio is not None:
            combined = audio
            used_audio = True
    scene = scene_scores(source, bucket_count)
    if scene is not None:
        used_scene = True
        if combined is None:
            combined = scene
        else:
            combined = [a + s for a, s in zip(combined, scene)]

    if used_audio and used_scene:
        scoring = "audio loudness + scene changes"
    elif used_audio:
        scoring = "audio loudness"
    elif used_scene:
        scoring = "scene changes only"
    else:
        scoring = "no audio or scene signal, windows spread from the start"

    starts = pick_windows(duration, args.length, args.count, combined)

    out_dir = Path(args.output_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        return fail(f"cannot create output directory '{out_dir}': {exc.strerror or exc}")
    if not out_dir.is_dir():
        return fail(f"output path is not a directory: {out_dir}")
    # mkdir succeeds on an existing read-only directory, so check writability here.
    if not os.access(out_dir, os.W_OK):
        return fail(f"output directory is not writable: {out_dir}")

    print(f"Input: {source} ({width}x{height}, {duration:.1f}s, audio: {'yes' if has_audio else 'no'})")
    if not has_audio:
        print("Note: no audio track found, falling back to scene changes only.")
    print(f"Scoring: {scoring}")
    if duration <= args.length:
        print(f"Note: video is {duration:.1f}s, shorter than the requested clip length "
              f"({args.length:g}s). Cutting 1 clip of {duration:.1f}s.")
    elif len(starts) < args.count:
        print(f"Note: only {len(starts)} non-overlapping {args.length:g}s window(s) "
              f"fit in a {duration:.1f}s video, cutting {len(starts)} clip(s).")
    moments = ", ".join(f"{s:.1f}s" for s in starts)
    print(f"Moments chosen: {moments}")
    print(f"Output size: {geometry[4]}x{geometry[5]} (9:16)")
    print("Clips:")
    for index, start in enumerate(starts, start=1):
        dest = out_dir / f"clip_{index:02d}.mp4"
        clip_len = min(args.length, duration - start)
        try:
            cut_clip(source, start, clip_len, dest, geometry)
        except ValueError as exc:
            return fail(str(exc))
        print(f"  {dest} (start {start:.1f}s, length {clip_len:.1f}s)")
    print(f"Done: {len(starts)} clip(s) written to {out_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
