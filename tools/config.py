#!/usr/bin/env python3
"""config.py - agent-agnostic path resolver for voice.md and channel memory (history.json).

    python3 tools/config.py paths
    python3 tools/config.py init                   # creates voice.md from template if missing
    python3 tools/config.py init --home ./.youtube # initialize a project-local channel profile

Resolution priority for skill state directory:
  1. $YT_SKILL_HOME (explicit override across Claude Code, Cursor, Gemini CLI, Codex, VS Code)
  2. ./.youtube (if present in current working directory, for multi-channel workspaces)
  3. ~/.config/yt-agent-skill (if present, XDG-friendly agent-neutral location)
  4. ~/.claude/youtube (default fallback for backward compatibility)
"""
import argparse, json, os, shutil, sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
TEMPLATE_VOICE = os.path.join(REPO_ROOT, "templates", "voice.md")


def resolve_home(explicit_home=None, cwd=None):
    if explicit_home:
        return os.path.abspath(os.path.expanduser(explicit_home))
    env_home = os.environ.get("YT_SKILL_HOME", "").strip()
    if env_home:
        return os.path.abspath(os.path.expanduser(env_home))

    work_dir = os.path.abspath(cwd or os.getcwd())
    local_dir = os.path.join(work_dir, ".youtube")
    if os.path.isdir(local_dir):
        return local_dir

    xdg_base = os.environ.get("XDG_CONFIG_HOME", "").strip() or os.path.expanduser("~/.config")
    xdg_dir = os.path.join(os.path.expanduser(xdg_base), "yt-agent-skill")
    if os.path.isdir(xdg_dir):
        return xdg_dir

    return os.path.expanduser("~/.claude/youtube")


def get_paths(explicit_home=None, cwd=None):
    home = resolve_home(explicit_home=explicit_home, cwd=cwd)
    voice_path = os.path.join(home, "voice.md")
    history_path = os.path.join(home, "history.json")
    return {
        "home": home,
        "voice": voice_path,
        "voice_exists": os.path.isfile(voice_path),
        "history": history_path,
        "history_exists": os.path.isfile(history_path),
    }


def init_home(explicit_home=None, cwd=None):
    paths = get_paths(explicit_home=explicit_home, cwd=cwd)
    os.makedirs(paths["home"], exist_ok=True)
    copied_voice = False
    if not os.path.exists(paths["voice"]) and os.path.exists(TEMPLATE_VOICE):
        shutil.copyfile(TEMPLATE_VOICE, paths["voice"])
        copied_voice = True
    if not os.path.exists(paths["history"]):
        with open(paths["history"], "w", encoding="utf-8") as fh:
            json.dump({"version": "1.0", "videos": []}, fh, indent=1)
            fh.write("\n")
    refreshed = get_paths(explicit_home=explicit_home, cwd=cwd)
    refreshed["copied_template"] = copied_voice
    return refreshed


def build_parser():
    p = argparse.ArgumentParser(description="Resolve or initialize portable YT-Agent-Skill profile paths.")
    sub = p.add_subparsers(dest="cmd")

    p_paths = sub.add_parser("paths", help="Print resolved voice.md and history.json locations")
    p_paths.add_argument("--home", help="Explicit home directory override")
    p_paths.add_argument("--json", action="store_true", dest="as_json")

    p_init = sub.add_parser("init", help="Create profile directory, voice.md (from template), and history.json")
    p_init.add_argument("--home", help="Target directory (defaults to resolved home)")
    p_init.add_argument("--json", action="store_true", dest="as_json")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    cmd = args.cmd or "paths"
    as_json = getattr(args, "as_json", False)
    home_arg = getattr(args, "home", None)

    info = init_home(explicit_home=home_arg) if cmd == "init" else get_paths(explicit_home=home_arg)
    if as_json:
        print(json.dumps(info, indent=1, ensure_ascii=False))
        return

    print(f"\n  skill home   {info['home']}")
    print(f"  voice.md     {info['voice']}  ({'found' if info['voice_exists'] else 'missing'})")
    print(f"  history.json {info['history']}  ({'found' if info['history_exists'] else 'missing'})\n")


if __name__ == "__main__":
    main()