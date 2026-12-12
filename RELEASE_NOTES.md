# Shorts Slicer v0.1.0

First local release. Draft only, nothing published.

## What is in it

- shorts_slicer.py: single-file Python 3 program, standard library only. Shells out to ffmpeg and ffprobe.
- Picks the N most active moments of a video (default 5) using audio loudness per 0.5 second bucket plus ffmpeg scene-change scores.
- Picks are ranked by activity and chosen with a non-overlap rule so clips are spread across the video.
- Cuts clips of L seconds (default 30), clamped to the video duration.
- Converts to vertical 9:16 with a centred crop. Output is 1080x1920 when the source allows it, otherwise the largest exact 9:16 size the source supports.
- Outputs clip_01.mp4, clip_02.mp4, and so on into the output directory (default ./clips).
- Clean validation: missing file, missing ffmpeg, and bad -n or -l values print a short error and exit nonzero, with no traceback.

## Verified

- Built and tested on a machine with ffmpeg 8.1.2 and Python 3.12.3.
- smoke_test.py passes all 8 checks: help, three validation cases, test video generation, a live run cutting 3 clips of 5 seconds from a generated 90 second video, and ffprobe verification that every clip is exactly 9:16 (396x704 from a 1280x720 source) with a 5.0 second duration.
- In that test the three picks landed at 32.5s, 45.0s, and 52.5s, all inside the loud 30 to 60 second section of the test video, as designed.

## Known limits

- Centre crop only. No blurred pad background.
- Loudness plus scene change only. No speech or face detection.
- Short videos produce fewer clips than requested if N non-overlapping windows do not fit. The tool reports this when it happens.

## Requirements

- Python 3, ffmpeg, and ffprobe on PATH.
