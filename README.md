# YT-Agent-Skill (Hardened v2 Fork)

[![CI](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml/badge.svg)](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml)

Eleven AI agent skills and seven zero-dependency Python 3 CLI tools that help run a YouTube channel.
Free, MIT-licensed, no signup, no API key, and nothing auto-publishing behind your back.

One skill writes your script off **25 hook and title formulas** and scores the opening by format
(`short`, `long`, or `essay`) before you waste a take on it. One lints the title and thumbnail text
as a single pairing so half your click surface doesn't repeat the same words. One reads your YouTube
Studio retention export and pairs steep drop-offs with the exact lines spoken in your transcript.
One turns a transcript into an edit decision list. One pulls transcripts, comments, and competitor
channel baselines directly from public YouTube URLs via `yt-dlp`.

**Nothing gets published until you do it.** These skills write and diagnose. You upload.

---

## What's Improved in This Fork

Forked from [`Jakeschincariol/youtube-agent-skill`](https://github.com/Jakeschincariol/youtube-agent-skill)
and hardened for real-world production workflows:

- **Zero-API-key URL ingestion (`tools/fetch.py`):** Pull `.vtt` transcripts, top/pinned comment
  threads, and public channel metadata straight from YouTube URLs or `@handles` using `yt-dlp` — no
  more manual `.srt` downloads, copy-pasting comments, or hand-building competitor JSON files.
- **Shorts vs. long-form separation:** `swipe.py` splits channel medians between Shorts (`<=60s`)
  and long-form uploads (`>60s`) so high-view Shorts don't distort long-form outlier rankings.
  `retention.py` automatically distinguishes Shorts CSV exports measured in seconds from `0-100%`
  timelines and scales the opening hook window accordingly.
- **Format-aware hook scoring & 25 archetypes:** `hookscore.py` supports `--format short|long|essay`
  word-count bands instead of forcing long-form cold opens into a 15-second Short box, fixes
  currency/percentage specificity matching (`$500`, `90%`), and expands `hooks.json` from 21 to 25
  formulas with title-native tech/commentary archetypes (*The Challenger*, *The Return / Shift*,
  *The Clampdown*, *Named Friction*).
- **Unicode & multi-language support:** Replaced ASCII-only `[a-z]` tokenizers across `title.py`,
  `deadair.py`, `chapters.py`, and `hookscore.py` with Unicode-aware word and CJK character handling.
- **Core linter & parser bug fixes:**
  - Enforced the documented **3-word thumbnail ceiling** in `title.py` (upstream let 4-word
    thumbnails pass).
  - Fixed `retention.py` cliff-to-transcript matching across full drop intervals and inferred
    missing video durations from transcript cues.
  - Fixed `deadair.py` overlapping cut double-counting, WebVTT `NOTE`/`STYLE` leakage, and deleted
    numeric caption lines.
  - Preserved 3-letter technical acronyms (`NAS`, `SSH`, `SQL`, `API`, `LLM`) in `chapters.py`.
- **Automated CI test suite:** 19 `unittest` regression tests running automatically across Python
  3.10, 3.11, and 3.12 via GitHub Actions.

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
mkdir -p ~/.claude/skills ~/.claude/youtube
cp -r YT-Agent-Skill/skills/yt-* ~/.claude/skills/
cp -n YT-Agent-Skill/templates/voice.md ~/.claude/youtube/voice.md
```

*(Tip: if you are actively hacking on the repo, symlink `ln -snf "$(pwd)"/skills/yt-* ~/.claude/skills/`
so edits take effect immediately.)*

**Optional URL fetching (`yt-dlp`):** All core linters run on pure Python 3 standard library. To let
`tools/fetch.py` pull transcripts, comments, and channel stats directly from YouTube URLs, install
`yt-dlp` on your `PATH`:

```bash
brew install yt-dlp
```

Then spend ten minutes on [`templates/voice.md`](templates/voice.md) (`~/.claude/youtube/voice.md`),
or pass three of your own video URLs to your agent so it can fetch their transcripts with
`tools/fetch.py` and draft your `voice.md` automatically. Every writing skill reads that file.

---

## The Eleven Skills

| Command | What it does |
| --- | --- |
| `/yt-script` | Turns an idea into a spoken script. Drafts five hooks off [25 formulas](skills/yt-script/hooks.json), scores them by format (`short`, `long`, `essay`), and marks retention beats. |
| `/yt-package` | Writes and lints title + thumbnail text as one pairing for truncation, 3-word thumb limits, duplication, and vagueness. |
| `/yt-edit` | Converts a `.srt`/`.vtt`/Whisper `.json` transcript (or YouTube URL) into an edit decision list: dead air, filler cues, and retakes with merged runtime totals. |
| `/yt-comment` | Pulls or reads a comment section, triages into four piles (Questions, Corrections, Praise, Bait), drafts replies in your voice, and picks the one comment to pin. |
| `/yt-plan` | Builds a realistic weekly upload plan around the hours you actually have. |
| `/yt-viral` | Collects niche channels and ranks outlier videos by multiple over each channel's own format median (`long` vs. `short`). |
| `/yt-retention` | Diagnoses YouTube Studio audience-retention CSVs: opening hook leak, steep cliffs (paired with spoken transcript lines), and mid-video pacing slide. |
| `/yt-shorts` | Finds standalone Shorts hiding inside a long-form transcript and writes a fresh opening hook for each. |
| `/yt-seo` | Writes the description, chapters hook, worth-having tags, and the three search queries the video can realistically win. |
| `/yt-chapters` | Generates YouTube chapters from a transcript or URL, validated against YouTube's `00:00`, 3-chapter, and 10-second rules. |
| `/yt-audit` | Reviews the whole channel and prescribes ONE highest-leverage fix rather than twenty. |

---

## The Seven CLI Tools

Every script runs on standard-library Python 3 (only `tools/fetch.py` invokes the external `yt-dlp`
binary when fetching live URLs).

```bash
# 0. Fetch public transcripts, channel baselines, or top comments (requires yt-dlp)
python3 tools/fetch.py transcript "<VIDEO_URL>" -o /tmp/transcript.vtt
python3 tools/fetch.py channel @CreatorOne @CreatorTwo --limit 25 -o /tmp/collected.json
python3 tools/fetch.py comments "<VIDEO_URL>" --limit 50 --markdown -o /tmp/comments.md

# 1. 5-property hook panel (--format short | long | essay)
python3 skills/yt-script/hookscore.py --hook "one line" --format long

# 2. Title + thumbnail pairing linter
python3 skills/yt-package/title.py --title "Why 90% of Home Backups Fail" --thumb "CHECK YOUR DRIVE"

# 3. Edit decision list from .srt, .vtt, or Whisper .json
python3 skills/yt-edit/deadair.py /tmp/transcript.vtt --floor 0.45

# 4. YouTube-validated chapter generator
python3 skills/yt-chapters/chapters.py /tmp/transcript.vtt --target 8

# 5. Studio retention leak & cliff analyzer
python3 skills/yt-retention/retention.py retention.csv --transcript /tmp/transcript.vtt

# 6. Outlier ranker by own-channel format median (--format all | long | short)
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
less reliably. Treat a low score as a prompt to tighten the weakest property, not a high score as a
guarantee.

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