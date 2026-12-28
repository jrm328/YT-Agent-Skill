---
name: yt-viral
description: >-
  Find what is actually working in the user's niche on YouTube and rank it
  by how far each video beat its own channel, then name the formula. Use for
  "what's working right now", "find viral videos in my niche", "why did this
  blow up", competitor research, or a swipe file.
---

# yt-viral

Raw view counts rank channel size, not ideas. This ranks by **multiple over each channel's own
median** (separating Shorts `<=60s` from long-form `>60s` automatically when durations are present),
which is the only version of the question that is about the video.

```bash
# Resolve repo/plugin root from this SKILL.md's directory (works from any workspace or symlink, keeping $PWD intact):
YT_ROOT="$(cd -P "<dir-of-this-SKILL.md>" && cd -P ../.. && pwd)"

# Collect public video metadata straight from @handles or channel URLs:
python3 "$YT_ROOT/tools/fetch.py" channel @CreatorOne @CreatorTwo --limit 25 -o /tmp/collected.json

# Rank outliers against each channel's own format median:
python3 "$YT_ROOT/skills/yt-viral/swipe.py" /tmp/collected.json --min 2.0
python3 "$YT_ROOT/skills/yt-viral/swipe.py" /tmp/collected.json --format long --min 1.5
```

## Collecting the input

You need at least **four videos per channel bucket** or a median means nothing, and the tool will
skip thin buckets and tell you it did.

- **If the user gives `@handles` or channel URLs:** run `python3 "$YT_ROOT/tools/fetch.py" channel ... -o /tmp/collected.json`
  (add `--tab both` if they want Shorts included alongside long-form, or `--append` to add more
  channels into an existing JSON file).
- **If `yt-dlp` is unavailable or the user already has a file:** accept JSON matching:

```json
[{"channel":"...","title":"...","views":412000,"url":"...","duration":613}]
```

**Read, do not scrape with credentials.** Public listings only, never a logged-in session, never
the user's own account credentials.

## Reading the output

The multiple is the signal. The formula line is a judgement about the TITLE, matched against
[hooks.json](../yt-script/hooks.json) - it is not a claim about why the video worked, and you
should say so when you present it.

What to hand back: the top five with their multiples, the formula each used, and the ONE structural
thing they share. Then the harder line - which of those the user could actually make this week, in
their voice, with what they have.

## The gate

Nothing here publishes. This skill writes and you publish. Every output ends in a block the user
copies, and the last line of every run is the question: **ship it, or change it?**