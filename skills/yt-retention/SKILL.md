---
name: yt-retention
description: >-
  Diagnose audience retention drops from a YouTube Studio CSV export, pairing
  each cliff with what was actually being said in the transcript. Use for
  "why did people click off", "analyze my retention", "retention curve",
  "where did viewers leave", or post-publish video diagnostics.
---

# yt-retention

```bash
# Resolve repo/plugin root from this SKILL.md's directory (works from any workspace or symlink, keeping $PWD intact):
YT_ROOT="$(cd -P "<dir-of-this-SKILL.md>" && cd -P ../.. && pwd)"

# Optional: pull the published video's caption track automatically instead of exporting SRT manually:
python3 "$YT_ROOT/tools/fetch.py" transcript "<VIDEO_URL>" -o /tmp/transcript.vtt

python3 "$YT_ROOT/skills/yt-retention/retention.py" retention.csv --transcript /tmp/transcript.vtt
python3 "$YT_ROOT/skills/yt-retention/retention.py" retention.csv --duration 612 --json
python3 "$YT_ROOT/skills/yt-retention/retention.py" shorts_retention.csv --axis seconds --transcript /tmp/transcript.vtt
```

## Getting the CSV

In YouTube Studio: **Analytics -> select the video -> Engagement -> Audience retention chart ->
download icon -> "Audience retention"**. Two numeric columns: video position (percent or seconds)
and percentage still watching.

`retention.py` inspects the CSV header and step intervals automatically so Shorts exported in
seconds (`<= 60s`) are not confused with `0-100%` timelines, and infers video duration from the
transcript if `--duration` is omitted. Use `--axis seconds` or `--axis percent` if a headerless
file ever needs an explicit override.

## Three leaks, three different fixes

Never prescribe the same fix for all three:

1. **HOOK LEAK** - viewers lost in the opening (first 30s on long-form; automatically scaled to ~20%
   on Shorts under 90s). Under 25% lost is healthy. Over 25% means the opening failed to confirm the
   title/thumbnail click or opened with throat-clearing.
2. **CLIFFS** - steep single-interval drops (`> 0.8%`). With `--transcript`, the tool prints the
   exact spoken lines spanning that drop window. Diagnose what triggered the exit: an unannounced
   sponsor pivot, a premature wrap-up signal ("so in conclusion..."), or dead screen time.
3. **SLIDE** - steady bleed rate across the middle. A flat slide is pacing, not a single bad line.
   Cut 15-20% of the middle runtime on the next video rather than rewriting individual sentences.

## Log back to channel memory

After diagnosing a retention export, offer to log the video's hook leak (`100 - hook_leak` as `--ret30`), CTR, and views via `python3 "$YT_ROOT/tools/memory.py" log --title "..." --ret30 ...` so `/yt-script` and `/yt-package` learn from this upload.

## The gate

Nothing here publishes. This skill diagnoses and writes concrete changes for the next upload (or a
YouTube Studio trim). End every run with the actionable fix list and the question: **ship it, or change it?**