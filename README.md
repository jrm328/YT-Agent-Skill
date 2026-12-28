# YT-Agent-Skill (Hardened v2 Fork)

[![CI](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml/badge.svg)](https://github.com/jrm328/YT-Agent-Skill/actions/workflows/ci.yml)

Eleven AI agent skills and ten zero-dependency Python 3 CLI tools for running a YouTube channel.
Free, MIT-licensed, no signup, no API key, and nothing auto-publishing behind your back.

Nothing gets published until you do it. These skills write and diagnose. You upload.

---

## What is Improved in This Fork

- Native plugin manifests (`plugin.json` + `.claude-plugin/plugin.json` + `assets/logo.svg`) and workspace-portable `YT_ROOT` skill execution across Antigravity, Claude Code, Codex, and Cursor.
- Multimodal thumbnail image linter (`skills/yt-package/thumbcheck.py`): 16:9 / 9:16 checks, area-averaged `168x94` mobile preview, contrast, and badge collision.
- Audio- and scene-aware editing (`deadair.py --media`): `ffmpeg` (`-fps_mode vfr`) silence and scene cuts protect B-roll as `HOLD`.
- Zero-API-key URL ingestion (`tools/fetch.py`): preserves Shorts entries with null `view_count` (`views: 0, view_count_missing: true`) while filtering stub entries.
- Cross-agent portability and channel memory (`tools/config.py`, `tools/memory.py`), with safe partial metric updates.
- Shorts vs. long-form separation in `swipe.py` and `retention.py`.
- Format-aware hook scoring (`hookscore.py`) and 25 archetypes in `hooks.json`.
- Unicode/CJK tokenization, 3-word thumbnail ceiling in `title.py`, WebVTT/overlap fixes in `deadair.py`, acronym preservation in `chapters.py`.
- Automated CI test suite: 33 `unittest` regression tests across Python 3.10-3.12.

## Install

Clone and initialize your local channel profile:

```bash
git clone https://github.com/jrm328/YT-Agent-Skill.git
cd YT-Agent-Skill
python3 tools/config.py init
```

- **Antigravity (plugin bundle):**
  ```bash
  mkdir -p ~/.gemini/config/plugins && ln -snf "$(pwd)" ~/.gemini/config/plugins/yt-agent-skill
  ```
- **Claude Code / symlinked skill directories:**
  ```bash
  mkdir -p ~/.claude/skills && ln -snf "$(pwd)"/skills/yt-* ~/.claude/skills/
  ```

Optional CLI binaries: `brew install yt-dlp ffmpeg deno`

## Running the Test Suite

python3 -m unittest discover -s tests -v

## Caveats

Shorts /shorts flat-playlist feeds often omit view_count; prefer oar2.jpg over hqdefault.jpg for Shorts cover checks and visually inspect UI rails. yt-dlp -g may warn without a JS runtime such as deno.

## License

MIT. Forked from Jakeschincariol/youtube-agent-skill; hardened in jrm328/YT-Agent-Skill.
