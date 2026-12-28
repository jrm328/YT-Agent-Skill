# YT-Agent-Skill (Hardened v2 Fork)

[![CI](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml/badge.svg)](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml)

Eleven AI agent skills and ten zero-dependency Python 3 CLI tools for running a YouTube channel.
Free, MIT-licensed, no signup, no API key, and nothing auto-publishing behind your back.

One skill writes your script off **25 hook and title formulas** and scores the opening by format
(`short`, `long`, or `essay`) before you waste a take on it. One lints your title, thumbnail copy,
and **actual rendered thumbnail image** (`168x94` mobile contrast + bottom-right timestamp collision)
as a single pairing. One reads your YouTube Studio retention export and pairs steep drop-offs with
the exact lines spoken in your transcript. One turns a transcript (and optional raw video via
`ffmpeg`) into an audio- and B-roll-aware edit decision list. One pulls transcripts, comments, and
competitor channel baselines directly from public YouTube URLs via `yt-dlp`.

**Nothing gets published until you do it.** These skills write and diagnose. You upload.

---

## What's Improved in This Fork

Forked from [`Jakeschincariol/youtube-agent-skill`](https://github.com/Jakeschincariol/youtube-agent-skill)
and upgraded across the full workflow:

- **Multimodal thumbnail image linter (`skills/yt-package/thumbcheck.py`):** Validates dimensions,
  aspect ratio (`16:9` vs `9:16`), and file size in pure Python stdlib, generates a `168x94`
  mobile-feed preview, checks luminance contrast, and flags high-detail elements colliding with
  YouTube's bottom-right duration badge.
- **Audio- & scene-aware editing (`deadair.py --media`):** Cross-checks caption pauses against
  `ffmpeg` audio silence and visual scene cuts so silent B-roll demos, music beats, or hardware
  tests are marked `HOLD` rather than mistakenly cut as dead air.
- **Zero-API-key URL ingestion (`tools/fetch.py`):** Pull `.vtt` transcripts, top/pinned comment
  threads, and public channel metadata straight from YouTube URLs or `@handles` using `yt-dlp`.
- **Cross-agent portability & channel memory (`tools/config.py`, `tools/memory.py`):** Portable
  profile resolution (`$YT_SKILL_HOME`, `./.youtube`, `~/.config/yt-agent-skill`, or
  `~/.claude/youtube`) works across Claude Code, Cursor, Gemini CLI, Codex, and VS Code, while
  `history.json` tracks past CTR and 30s retention so future hooks weight what works on your audience.
- **Shorts vs. long-form separation:** `swipe.py` splits channel medians between Shorts (`<=60s`)
  and long-form uploads (`>60s`). `retention.py` distinguishes Shorts CSV exports measured in
  seconds from `0-100%` timelines and scales the opening hook window automatically.
- **Format-aware hook scoring & 25 archetypes:** `hookscore.py` adds `--format short|long|essay`
  word-count bands, fixes currency/percentage specificity matching (`$500`, `90%`), and expands
  `hooks.json` from 21 to 25 formulas.
- **Unicode & core parser bug fixes:** Replaced ASCII-only `[a-z]` tokenizers with Unicode/CJK-aware
  tokenization, enforced the 3-word thumbnail ceiling in `title.py`, fixed `deadair.py` overlapping
  interval math and WebVTT parsing, and preserved 3-letter tech acronyms (`NAS`, `SSH`, `SQL`, `API`)
  in `chapters.py`.
- **Automated CI test suite:** 27 `unittest` regression tests running across Python 3.10, 3.11, and
  3.12 via GitHub Actions.

---

## Install

Paste this into Claude Code (or your local coding agent):

```text
[https://github.com/jrm328/YT-Agent-Skill](https://github.com/jrm328/YT-Agent-Skill)

Install this skill pack, then confirm /yt-script works.
```

Or install manually from your terminal:

```bash
git clone [https://github.com/jrm328/YT-Agent-Skill.git](https://github.com/jrm328/YT-Agent-Skill.git)
cd YT-Agent-Skill

# Symlink skills into Claude Code (or set YT_SKILL_HOME for Cursor / Gemini CLI / VS Code)
mkdir -p ~/.claude/skills
ln -snf "$(pwd)"/skills/yt-* ~/.claude/skills/

# Initialize voice.md and history.json
python3 tools/config.py init
```

**Optional CLI binaries** (all 10 Python scripts run on pure Python 3 stdlib; these unlock live URL
fetching and media audio/scene probing):

```bash
brew install yt-dlp ffmpeg
```

Then fill out your resolved `voice.md` (run `python3 tools/config.py paths` to see its path), or
pass three of your own video URLs to your agent so it can fetch their transcripts with
`tools/fetch.py` and draft your `voice.md` automatically.

---

## The Eleven Skills

| Command | What it does |
| --- | --- |
| `/yt-script` | Turns an idea into a spoken script. Consults `memory.py`, drafts five hooks off [25 formulas](skills/yt-script/hooks.json), scores them by format (`short`, `long`, `essay`), and marks retention beats. |
| `/yt-package` | Pairs title + thumbnail text (`title.py`) and rendered thumbnail images (`thumbcheck.py` + `168x94` vision preview) for truncation, duplication, contrast, and timestamp-badge overlap. |
| `/yt-edit` | Converts a `.srt`/`.vtt`/Whisper `.json` transcript (plus optional `--media video.mp4`) into an edit decision list with protected B-roll moments. |
| `/yt-comment` | Pulls or reads a comment section, triages into four piles (Questions, Corrections, Praise, Bait), drafts replies in your voice, and picks the one comment to pin. |
| `/yt-plan` | Builds a realistic weekly upload plan around the hours you actually have. |
| `/yt-viral` | Collects niche channels and ranks outlier videos by multiple over each channel's own format median (`long` vs. `short`). |
| `/yt-retention` | Diagnoses YouTube Studio audience-retention CSVs: opening hook leak, steep cliffs (paired with spoken transcript lines), and mid-video pacing slide, then logs metrics to `memory.py`. |
| `/yt-shorts` | Finds standalone Shorts hiding inside a long-form transcript and writes a fresh opening hook for each. |
| `/yt-seo` | Writes the description, chapters hook, worth-having tags, and the three search queries the video can realistically win. |
| `/yt-chapters` | Generates YouTube chapters from a transcript or URL, validated against YouTube's `00:00`, 3-chapter, and 10-second rules. |
| `/yt-audit` | Reviews the whole channel and prescribes ONE highest-leverage fix rather than twenty. |

---

## The Ten CLI Tools

Every script runs on standard-library Python 3 (`fetch.py` optionally calls `yt-dlp`, `deadair.py --media`
optionally calls `ffmpeg`, and `thumbcheck.py` optionally uses `Pillow` or macOS `sips` for non-PNG inputs).

```bash
# 1. Portable profile & channel memory setup ($YT_SKILL_HOME, ./.youtube, ~/.config/yt-agent-skill, ~/.claude/youtube)
python3 tools/config.py init
python3 tools/config.py paths

# 2. Log published video metrics & rank your best-performing hook formulas
python3 tools/memory.py log --title "Why 90% of Home Backups Fail" --ctr 7.4 --ret30 68.5 --views 42000
python3 tools/memory.py recommend --format long

# 3. Fetch public transcripts, channel baselines, or top comments (requires yt-dlp)
python3 tools/fetch.py transcript "<VIDEO_URL>" -o /tmp/transcript.vtt
python3 tools/fetch.py channel @CreatorOne @CreatorTwo --limit 25 -o /tmp/collected.json
python3 tools/fetch.py comments "<VIDEO_URL>" --limit 50 --markdown -o /tmp/comments.md

# 4. 5-property hook panel (--format short | long | essay)
python3 skills/yt-script/hookscore.py --hook "one line" --format long

# 5. Title + thumbnail copy pairing linter
python3 skills/yt-package/title.py --title "Why 90% of Home Backups Fail" --thumb "CHECK YOUR DRIVE"

# 6. Rendered thumbnail spec, mobile contrast & timestamp-badge collision linter
python3 skills/yt-package/thumbcheck.py draft.png --preview /tmp/mobile.png --title "Why 90% of Home Backups Fail" --thumb "CHECK YOUR DRIVE"

# 7. Edit decision list from transcript (+ optional ffmpeg audio/B-roll protection)
python3 skills/yt-edit/deadair.py /tmp/transcript.vtt --media raw_cut.mp4

# 8. YouTube-validated chapter generator
python3 skills/yt-chapters/chapters.py /tmp/transcript.vtt --target 8

# 9. Studio retention leak & cliff analyzer
python3 skills/yt-retention/retention.py retention.csv --transcript /tmp/transcript.vtt

# 10. Outlier ranker by own-channel format median (--format all | long | short)
python3 skills/yt-viral/swipe.py /tmp/collected.json --format long --min 1.5
```

---

## Running the Test Suite

```bash
python3 -m unittest discover -s tests -v
```

---

## The Fine Print

**It does not publish.** Every skill ends in a block you copy and a question — *ship it, or change
it?* Anything claiming to run a channel unattended should be read with that distinction in mind.

**`hookscore.py` is a heuristic, not a predictor.** Originally calibrated on 74 short-form openings
across five channels and extended with format profiles (`short`, `long`, `essay`), it catches weak
or throat-clearing intros reliably, while separating a creator's own hits from their misses much
less reliably. Pairing it with your own logged data in `tools/memory.py` gives a stronger signal
over time than static lexical scoring alone.

**The formula classifier judges the words, not the cause.** When `/yt-viral` labels a title *The
Challenger* or *The Statistic*, it describes the surface pattern of the title — not a causal proof of
why the video succeeded.

**Read-only public data.** `tools/fetch.py` and `/yt-viral` read public listings only — never a
logged-in browser session and never your account credentials.

**Nothing invents a number.** If a skill needs a figure it does not have, it asks you for it or
writes the line without one.

## License

MIT. Originally created by [Jake Schincariol](https://github.com/Jakeschincariol/youtube-agent-skill);
hardened and extended in [`jrm328/YT-Agent-Skill`](https://github.com/jrm328/YT-Agent-Skill).