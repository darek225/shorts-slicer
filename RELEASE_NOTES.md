# Shorts Slicer v0.1.0

First release.

## What is in it

- shorts_slicer.py: single-file Python 3 program, standard library only. Shells out to ffmpeg and ffprobe.
- Picks the N most active moments of a video (default 5) using audio loudness per 0.5 second bucket plus ffmpeg scene-change scores.
- Picks are ranked by activity and chosen with a non-overlap rule so clips are spread across the video.
- Cuts clips of L seconds (default 30), clamped to the video duration.
- Converts to vertical 9:16 with a centred crop. Output is 1080x1920 when the source allows it, otherwise the largest exact 9:16 size the source supports.
- Outputs clip_01.mp4, clip_02.mp4, and so on into the output directory (default ./clips).
- Clean validation: missing file, empty file, a file that is not a video, missing ffmpeg, an unwritable output directory, and bad clip count or length values print a short error and exit nonzero, with no traceback.
- Terminal output lists the input, the scoring method used, the moments chosen, each clip with its full output path, and a done line with the clip count.
- --clips is accepted as an alias for -n / --count, so `python3 shorts_slicer.py <video> --clips 5 --length 30` works as written.
- A video with no audio track falls back to scene change scoring (and to windows from the start if there is no scene signal either) and says so in its output. A video shorter than the requested clip length produces one clip at the full video length.

## Verified

- Built and tested on a machine with ffmpeg 8.1.2 and Python 3.12.3.
- smoke_test.py passes all 8 checks: help, three validation cases, test video generation, a live run cutting 3 clips of 5 seconds from a generated 90 second video, and ffprobe verification that every clip is exactly 9:16 (396x704 from a 1280x720 source) with a 5.0 second duration.
- In that test the three picks landed at 32.5s, 45.0s, and 52.5s, all inside the loud 30 to 60 second section of the test video, as designed.
- Polish pass demo run (60 second 1280x720 generated video, quiet first half, loud second half, --clips 3 --length 5): picks at 32.5s, 47.5s, and 55.0s, all in the loud half. Output clips probe at 396x704 and 5.0 seconds. One clip and a frame from it are kept in assets/ (demo-clip.mp4, demo-frame.png).

## Known limits

- Centre crop only. No blurred pad background.
- Loudness plus scene change only. No speech or face detection.
- Short videos produce fewer clips than requested if N non-overlapping windows do not fit. The tool reports this when it happens.

## Requirements

- Python 3, ffmpeg, and ffprobe on PATH.
