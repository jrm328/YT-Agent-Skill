---
name: yt-edit
description: >-
  Turn a raw recording's transcript (and optional video/audio file or YouTube
  URL) into an edit decision list - dead air, filler cues, retakes, and
  protected B-roll moments, with timecodes. Use for "edit this", "cut the
  dead space", "tighten this video", "I rambled", or shortening footage.
---

# yt-edit

An edit decision list from a timestamped transcript, optionally cross-checked against actual media
audio and scene cuts via `ffmpeg`. It prints the cuts. You apply them.

```bash
# Resolve repo/plugin root from this SKILL.md's directory (works from any workspace or symlink, keeping $PWD intact):
YT_ROOT="$(cd -P "<dir-of-this-SKILL.md>" && cd -P ../.. && pwd)"

# Optional: pull captions straight from a public or unlisted YouTube URL first:
python3 "$YT_ROOT/tools/fetch.py" transcript "<VIDEO_URL>" -o /tmp/transcript.vtt

# Transcript-only EDL:
python3 "$YT_ROOT/skills/yt-edit/deadair.py" transcript.srt              # srt, vtt or whisper json
python3 "$YT_ROOT/skills/yt-edit/deadair.py" transcript.srt --floor 0.35 --json

# Audio + B-roll scene-aware EDL (requires ffmpeg; protects non-silent demos & visual cuts):
python3 "$YT_ROOT/skills/yt-edit/deadair.py" transcript.vtt --media raw_recording.mp4
```

No local transcript yet? If the user passes a YouTube URL, fetch the `.vtt` with `python3 "$YT_ROOT/tools/fetch.py"`.
Otherwise ask for one or produce one locally with `whisper` / `faster-whisper`. Do not guess at
timings.

## What it finds

- **DEAD** - gaps longer than the floor, trimmed from the MIDDLE so both sides keep a breath. When
  `--media` is passed, gaps are only marked `DEAD` if `ffmpeg` confirms the audio is actually silent
  and no visual scene change occurred.
- **HOLD** *(with `--media`)* - speech pauses intentionally protected because active audio (music,
  SFX, hardware/demo sound) or a visual B-roll cut was detected inside the pause.
- **FILLER** - cues that are nothing but "um", "so yeah", "basically".
- **REPEAT** - a sentence restarted. Compared against the last cue that was actually speech, not
  the literal previous cue, because most retakes have an "um" between the two attempts.

## What it does not do

It never mutates or re-encodes media files. Without `--media`, a 40% cut on the report is a 40% cut
of SPEECH only — always pass `--media` if the footage is locally available so silent visual demos
are protected automatically.

## The gate

Nothing here publishes. This skill writes and you edit. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?**