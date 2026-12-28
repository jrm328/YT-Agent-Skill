---
name: yt-script
description: >-
  Write and score YouTube hooks and spoken scripts in the creator's own voice,
  linting openings against 25 hook formulas before filming. Use for "write a
  script", "write a hook", "how should I open this video", "fix my intro",
  or script outlines.
---

# yt-script

Write for the mouth, not the page. Every hook gets scored through `hookscore.py` before you hand
the script back.

```bash
# Resolve repo/plugin root from this SKILL.md's directory (works from any workspace or symlink, keeping $PWD intact):
YT_ROOT="$(cd -P "<dir-of-this-SKILL.md>" && cd -P ../.. && pwd)"

python3 "$YT_ROOT/skills/yt-script/hookscore.py" hooks.txt                          # rank multiple candidates
python3 "$YT_ROOT/skills/yt-script/hookscore.py" --hook "..." --format short        # 9-24 words (~10s punchy hook)
python3 "$YT_ROOT/skills/yt-script/hookscore.py" --hook "..." --format long         # 12-42 words (~15-20s tutorial/commentary)
python3 "$YT_ROOT/skills/yt-script/hookscore.py" --hook "..." --format essay        # 15-60 words (~20-30s narrative cold open)
```

## Before you write

1. Run `python3 "$YT_ROOT/tools/config.py" paths` and read the resolved `voice.md` (`$YT_SKILL_HOME/voice.md`, `./.youtube/voice.md`, `~/.config/yt-agent-skill/voice.md`, or `~/.claude/youtube/voice.md`) if it exists. That is the user's voice profile: sentence
   cadence, banned buzzwords, target viewer, and claims they refuse to make. If it does not exist,
   ask for **three of their own videos**, pull their captions with
   `python3 "$YT_ROOT/tools/fetch.py" transcript "<URL>" -o /tmp/v.vtt`, infer the voice, and write the file.
2. Read `$YT_ROOT/skills/yt-script/hooks.json` for the 25 hook shapes, worked examples, and failure modes.
3. Never invent a statistic, benchmark, dollar figure, or outcome. Ask the user for real numbers or
   pick a formula that does not rely on one.

## Write five hooks, score all five

1. Draft **five distinct openings** using different formulas from `hooks.json` that confirm the
   packaged title in sentence one.
2. Run all five through `python3 "$YT_ROOT/skills/yt-script/hookscore.py"` using the `--format` matching the video
   (`short`, `long`, or `essay`).
3. Present the top two hooks with their `hookscore.py` breakdown before expanding the full spoken
   script. Treat a low score as a reason to revise the weakest property (`SPECIFICITY`, `ADDRESS`,
   `STAKES`, `CURIOSITY`, or `BREVITY`), never a high score as a guarantee.

## Scripting rules

- **Confirm the click in line one.** Never open with "Hey guys, welcome back" or channel throat-clearing.
- **Show the artifact inside 20 seconds** if the title or thumbnail promised one.
- **Mark visual cues inline** (`[ON SCREEN: ...]`, `[CUT TO: ...]`) whenever a silent beat or B-roll
  proof carries the point better than talking.
- **Re-hook at every major transition** by closing one loop only after opening the next question.

## Consult channel memory

Run `python3 "$YT_ROOT/tools/memory.py" recommend --format long` (matching the target format). If past videos are logged in `history.json`, favor hook formulas that beat the creator's own median 30-second retention and avoid repeating formulas that consistently leaked early.

## The gate

Nothing here publishes. This skill writes and you film. Every output ends in a clean script block
ready to read aloud, followed by: **ship it, or change it?**