#!/usr/bin/env python3
"""Non-interactive smoke test for shorts_slicer.py.

Prints PASS/FAIL per check. Live-run checks print NOT PROVEN if ffmpeg
or ffprobe is missing. Exits 0 only if no check FAILs.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "shorts_slicer.py"
RESULTS = []


def check(name, ok, detail=""):
    status = "PASS" if ok else "FAIL"
    RESULTS.append(ok)
    print(f"{status}: {name}" + (f" ({detail})" if detail else ""))


def not_proven(name, reason):
    print(f"NOT PROVEN: {name} ({reason})")


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def main():
    python = sys.executable

    # 1. --help runs clean.
    r = run([python, str(TOOL), "--help"])
    check("--help exits 0 and shows usage",
          r.returncode == 0 and "usage" in (r.stdout + r.stderr).lower())

    # 2. Validation: missing file is a clean error, no traceback.
    r = run([python, str(TOOL), "/nonexistent/definitely-missing.mp4"])
    check("missing file: nonzero exit, clean error, no traceback",
          r.returncode != 0 and "Traceback" not in r.stderr and "error" in r.stderr.lower(),
          f"exit={r.returncode}")

    # 3. Validation: bad N and bad L are clean errors, no traceback.
    r = run([python, str(TOOL), __file__, "-n", "0"])
    check("bad --count 0: nonzero exit, no traceback",
          r.returncode != 0 and "Traceback" not in r.stderr, f"exit={r.returncode}")
    r = run([python, str(TOOL), __file__, "-l", "0"])
    check("bad --length 0: nonzero exit, no traceback",
          r.returncode != 0 and "Traceback" not in r.stderr, f"exit={r.returncode}")
    r = run([python, str(TOOL), __file__, "-n", "abc"])
    check("non-numeric --count: nonzero exit, no traceback",
          r.returncode != 0 and "Traceback" not in r.stderr, f"exit={r.returncode}")

    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        not_proven("live run on generated test video",
                   "ffmpeg/ffprobe not found on PATH")
        not_proven("output clips are 9:16 via ffprobe",
                   "ffmpeg/ffprobe not found on PATH")
        print("RESULT: " + ("PASS (validation only)" if all(RESULTS) else "FAIL"))
        return 0 if all(RESULTS) else 1

    with tempfile.TemporaryDirectory(prefix="shorts-slicer-smoke-") as tmp:
        tmp = Path(tmp)
        test_video = tmp / "test.mp4"
        # 90s test video: moving test pattern plus audio that is quiet,
        # then loud from 30s to 60s, then medium. Loud section should rank high.
        gen = run([
            "ffmpeg", "-y", "-v", "error",
            "-f", "lavfi", "-i", "testsrc2=duration=90:size=1280x720:rate=30",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=90:sample_rate=44100",
            "-af", "volume='if(lt(t,30),0.05,if(lt(t,60),1.0,0.3))':eval=frame",
            "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac",
            "-shortest", str(test_video),
        ])
        check("generated 90s test video with ffmpeg lavfi", gen.returncode == 0 and test_video.exists())
        if gen.returncode != 0:
            print("RESULT: FAIL")
            return 1

        out_dir = tmp / "clips"
        r = run([python, str(TOOL), str(test_video), "-n", "3", "-l", "5",
                 "-o", str(out_dir)])
        clips = sorted(out_dir.glob("clip_*.mp4")) if out_dir.exists() else []
        check("tool cuts requested 3 clips", r.returncode == 0 and len(clips) == 3,
              f"exit={r.returncode}, clips={len(clips)}")
        if r.returncode != 0:
            print(r.stdout)
            print(r.stderr)

        all_916 = bool(clips)
        details = []
        for clip in clips:
            p = run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                     "-show_entries", "stream=width,height",
                     "-of", "json", str(clip)])
            try:
                stream = json.loads(p.stdout)["streams"][0]
                w, h = int(stream["width"]), int(stream["height"])
            except (ValueError, KeyError, IndexError, json.JSONDecodeError):
                all_916 = False
                details.append(f"{clip.name}=unreadable")
                continue
            details.append(f"{clip.name}={w}x{h}")
            if w * 16 != h * 9:
                all_916 = False
        check("every output clip is exactly 9:16 (ffprobe)", all_916,
              ", ".join(details))

    print("RESULT: " + ("PASS" if all(RESULTS) else "FAIL"))
    return 0 if all(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
