---
name: yt-package
description: >-
  Write and lint the title and thumbnail for a YouTube video as one pairing,
  checking truncation, duplication, vagueness, mobile-feed contrast, and
  timestamp-badge collisions before publish. Use for "title ideas", "what
  should I call this", "check my thumbnail", "thumbnail text", "my CTR is
  bad", packaging, or any request to rename or repackage a video.
---

# yt-package

The title and the thumbnail are ONE unit. Writing them separately is why most packaging fails: the
thumbnail repeats the title, and half the click surface says the same thing twice.

```bash
# Resolve repo/plugin root from this SKILL.md's directory (works from any workspace or symlink, keeping $PWD intact):
YT_ROOT="$(cd -P "<dir-of-this-SKILL.md>" && cd -P ../.. && pwd)"

# Lint title + thumbnail copy pairing:
python3 "$YT_ROOT/skills/yt-package/title.py" --title "..." --thumb "AI RAN IT"
python3 "$YT_ROOT/skills/yt-package/title.py" titles.txt            # one per line, ranked

# Lint an actual rendered thumbnail image (+ generate a 168x94 mobile preview for vision review):
python3 "$YT_ROOT/skills/yt-package/thumbcheck.py" draft.png --preview /tmp/thumb_mobile.png --title "..." --thumb "..."
```

## Before you write

1. Run `python3 "$YT_ROOT/tools/config.py" paths` and read the resolved `voice.md` (`$YT_SKILL_HOME/voice.md`, `./.youtube/voice.md`, `~/.config/yt-agent-skill/voice.md`, or `~/.claude/youtube/voice.md`) if it exists. That is the user's voice profile: how they talk
   on camera, the words they never use, who they are talking to, what they will not claim. If it
   does not exist, ask for **three of their own videos**, read or transcribe them (using
   `python3 "$YT_ROOT/tools/fetch.py" transcript "<URL>" -o /tmp/v.vtt`), infer the voice, and write the file.
   A script or title in the wrong voice is worse than none at all.
2. Never invent a number, a result or a source. If a figure would strengthen it and you do not have
   one, ask for it or write the line without it.

## Rules the tools enforce, and why

- **60 characters** is where desktop search truncates, **40** is a mobile home feed. Both are
  reported because they fail differently: a desktop cut loses the tail, a mobile cut can lose the
  subject.
- **The thumbnail must not repeat the title.** Different words, same promise.
- **Three words maximum on the thumbnail.** At feed size a fourth word is a grey smear.
- **A number, a name or a date** beats every adjective available to you.
- **Two all-caps words is the ceiling** before a title reads as spam.
- **Mobile-feed legibility & UI zones (`thumbcheck.py`):** When the user supplies an image file,
  run `thumbcheck.py --preview /tmp/thumb_mobile.png` AND visually inspect `/tmp/thumb_mobile.png`
  yourself (if multimodal image reading is available):
  1. Can you read every word and identify the primary subject within one second at `168x94`?
  2. Are there more than 2-3 competing focal points?
  3. Does any word, arrow, or face collide with YouTube's bottom-right duration badge or bottom
     progress bar?
  4. Does the image visually complement the title rather than repeating it?

## Write ten, keep two

When drafting from scratch, generate ten titles, run them all through `python3 "$YT_ROOT/skills/yt-package/title.py"`,
and show the user the top three with their scores and specific issues. For the winner, write the
thumbnail brief: the expression/subject, the framing, the three words (if any), and what the
background must do to hold contrast in both dark-mode and light-mode feeds.

## Consult channel memory

Run `python3 "$YT_ROOT/tools/memory.py" recommend` before ranking titles. Weight title/thumbnail patterns that exceeded the channel's median CTR in `history.json`.

## The gate

Nothing here publishes. This skill writes and critiques; you publish. Every output ends in a block
the user copies, and the last line of every run is the question: **ship it, or change it?**