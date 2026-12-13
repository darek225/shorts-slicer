# Shorts Slicer

Shorts Slicer cuts the most active moments of a video into vertical 9:16 clips for Shorts, Reels, and TikTok.

## Run it

```
python3 shorts_slicer.py <video> --clips 5 --length 30
```

That is the whole install. Defaults are 5 clips of 30 seconds, written as clip_01.mp4, clip_02.mp4, and so on into ./clips. Use -o to pick another output directory. `-n` is a short alias for --clips. Run `python3 shorts_slicer.py --help` for all options.

Requirements: Python 3, and ffmpeg and ffprobe on PATH. No Python packages to install. The script uses only the standard library and calls ffmpeg/ffprobe to do the video work.

## Real example

The demo video is a generated 60 second 1280x720 file (ffmpeg testsrc2) with quiet audio for the first 30 seconds and loud audio from 30 to 60 seconds. This is the actual output of an actual run:

```
$ python3 shorts_slicer.py demo-source.mp4 --clips 3 --length 5 -o clips
Input: demo-source.mp4 (1280x720, 60.0s, audio: yes)
Scoring: audio loudness
Moments chosen: 32.5s, 47.5s, 55.0s
Output size: 396x704 (9:16)
Clips:
  clips/clip_01.mp4 (start 32.5s, length 5.0s)
  clips/clip_02.mp4 (start 47.5s, length 5.0s)
  clips/clip_03.mp4 (start 55.0s, length 5.0s)
Done: 3 clip(s) written to clips
```

All three moments landed in the loud second half, as expected. ffprobe on each output clip reports 396x704 (exact 9:16) and 5.0 seconds.

![Frame from the demo clip](assets/demo-frame.png)

The frame above was extracted with ffmpeg from the first demo clip. The clip itself is in the repo at [assets/demo-clip.mp4](assets/demo-clip.mp4) (5 seconds, 396x704, about 606 KB). It is real tool output from the run above, not a hand made file.

To regenerate a video like the demo source:

```
ffmpeg -f lavfi -i testsrc2=duration=60:size=1280x720:rate=30 -f lavfi -i sine=frequency=440:duration=60:sample_rate=44100 -af "volume='if(lt(t,30),0.05,1.0)':eval=frame" -c:v libx264 -preset veryfast -c:a aac -shortest demo-source.mp4
```

## How it works

- ffprobe reads duration, dimensions, and whether an audio track exists.
- Activity is scored in 0.5 second buckets. Audio loudness is the RMS level of the decoded audio track, computed in pure Python. ffmpeg scene change scores are added when they are present.
- Candidate windows are ranked by mean bucket score. Picks are chosen greedily with a non-overlap rule, so clips do not all come from one spot.
- Each clip is center cropped to the largest exact 9:16 frame the source allows, then scaled. Output is 1080x1920 when the source crop is at least that large, otherwise the crop size itself (for example 396x704 from a 1280x720 source).

## Behavior notes

- No audio track: the tool says so, falls back to scene changes only, and if there is no scene signal either, it takes windows from the start of the video. It still cuts clips.
- Video shorter than the clip length: it cuts one clip at the full video length and says so.
- Fewer clips than requested: if N non-overlapping windows of length L do not fit in the video, it cuts as many as fit and says so.
- Errors: a missing file, an empty file, a file that is not a video, a missing ffmpeg/ffprobe, an unwritable output directory, and bad values for --clips or --length each print one short error line and exit nonzero. No tracebacks. ffmpeg failures print a short message with the last line of ffmpeg output, not a full dump.

## Smoke test

```
python3 smoke_test.py
```

It checks --help, the validation errors, generates a 90 second test video with ffmpeg, runs the tool on it, and verifies with ffprobe that every output clip is exactly 9:16.

## Limits in v0.1.0

- Center crop only. No blurred pad background for landscape sources.
- Activity scoring is loudness plus scene change only. No speech or face detection.

## License

MIT. See the release notes for what is in v0.1.0.
