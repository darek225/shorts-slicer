# Shorts Slicer

Shorts Slicer takes one video file and cuts its most active moments into vertical 9:16 clips, ready for Shorts, Reels, or TikTok.

What it does:

- Reads duration and stream info with ffprobe.
- Scores activity in 0.5 second buckets: audio loudness (RMS, computed from the decoded audio track) plus ffmpeg scene-change scores.
- Ranks candidate windows by activity and picks the top N with a non-overlap rule, so the clips do not all come from one spot. If there is no usable audio or scene signal, windows are spread evenly.
- Cuts clips of L seconds at each picked moment, clamped to the video length.
- Crops landscape video to a centred 9:16 frame. Output is 1080x1920 when the source is large enough, otherwise the largest exact 9:16 size the source allows.
- Writes clip_01.mp4, clip_02.mp4, and so on into the output directory.

Requirements: Python 3 and ffmpeg/ffprobe on PATH. No Python packages to install, the script uses only the standard library.

Run it in one line:

```
python3 shorts_slicer.py INPUT.mp4 -n 5 -l 30 -o ./clips
```

Defaults are 5 clips of 30 seconds into ./clips. Run `python3 shorts_slicer.py --help` for all options.

Missing files, missing ffmpeg, and bad values for -n or -l print a short error and exit nonzero. No tracebacks.

## Example

ffmpeg is installed on the machine this was built on (ffmpeg 8.1.2), and the example below is from a real run against a generated 90 second test video (1280x720, quiet audio for the first 30 seconds, loud from 30 to 60 seconds):

```
$ python3 shorts_slicer.py test.mp4 -n 3 -l 5 -o clips
source: test.mp4 (1280x720, 90.0s)
output: 396x704 clips in clips
clip_01.mp4  start=32.5s  length=5.0s
clip_02.mp4  start=45.0s  length=5.0s
clip_03.mp4  start=52.5s  length=5.0s
```

All three picks landed in the loud section, spread out and non-overlapping. ffprobe on each output clip reported width=396, height=704 (exact 9:16) and duration=5.000000.

## Smoke test

```
python3 smoke_test.py
```

It checks --help, the validation errors, generates a test video with ffmpeg lavfi, runs the tool on it, and verifies with ffprobe that every output clip is exactly 9:16. It prints PASS or FAIL per check. If ffmpeg is absent, the live-run checks print NOT PROVEN with the reason.

## Limits in v0.1.0

- Centre crop only. No blurred pad background for landscape sources.
- Activity scoring is loudness plus scene change only. No speech or face detection.
- If the video is too short for N non-overlapping clips of length L, it cuts as many as fit and says so.
