#!/usr/bin/env python3
"""fetch.py - zero-API-key YouTube ingestion helper powered by yt-dlp.

    python3 tools/fetch.py transcript <VIDEO_URL> -o transcript.vtt
    python3 tools/fetch.py channel @SomeCreator @OtherCreator --limit 25 -o collected.json
    python3 tools/fetch.py comments <VIDEO_URL> --limit 40 -o comments.json

Bridges public YouTube URLs directly into deadair.py, chapters.py, retention.py, swipe.py,
and yt-comment without requiring OAuth tokens, API keys, or downloading full video media.
Requires the `yt-dlp` CLI binary on PATH (`brew install yt-dlp` or `pipx install yt-dlp`).
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, tempfile


def require_ytdlp(binary="yt-dlp"):
    path = shutil.which(binary)
    if path:
        return path
    fallbacks = [
        os.path.expanduser("~/.local/bin/yt-dlp"),
        os.path.expanduser(f"~/Library/Python/{sys.version_info.major}.{sys.version_info.minor}/bin/yt-dlp"),
        "/opt/homebrew/bin/yt-dlp",
        "/usr/local/bin/yt-dlp",
    ]
    for candidate in fallbacks:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError(
        "yt-dlp was not found on PATH. Install it with `brew install yt-dlp` "
        "or download yt-dlp_macos to ~/.local/bin/yt-dlp, then re-run."
    )

def normalize_channel_url(target, tab="videos"):
    t = target.strip().rstrip("/")
    if t.startswith("@"):
        return f"https://www.youtube.com/{t}/{tab}"
    if re.match(r"^UC[\w-]{20,}$", t):
        return f"https://www.youtube.com/channel/{t}/{tab}"
    if "youtube.com/" in t:
        for suffix in ("/videos", "/shorts", "/streams", "/featured"):
            if t.endswith(suffix):
                t = t[: -len(suffix)]
                break
        return f"{t}/{tab}"
    return f"https://www.youtube.com/@{t}/{tab}"


def build_video_url(entry):
    webpage = entry.get("webpage_url") or entry.get("url") or ""
    if webpage.startswith("http"):
        return webpage
    vid = entry.get("id") or webpage
    if vid:
        return f"https://www.youtube.com/watch?v={vid}"
    return ""


def parse_flat_entries(raw_or_entries, channel_label=None, is_short=False, *,
                       fallback_channel=None, forced_short=None):
    label = channel_label or fallback_channel or "channel"
    short_flag = is_short if forced_short is None else bool(forced_short)

    if isinstance(raw_or_entries, str):
        entries = []
        for line in raw_or_entries.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                entries.append(obj)
    else:
        entries = list(raw_or_entries or [])

    rows = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        vid = (entry.get("id") or "").strip()
        title = (entry.get("title") or "").strip()
        url = (entry.get("webpage_url") or entry.get("url") or "").strip()
        if url and not url.startswith("http") and vid:
            url = f"https://www.youtube.com/shorts/{vid}" if short_flag else f"https://www.youtube.com/watch?v={vid}"
        if not url and vid:
            url = f"https://www.youtube.com/shorts/{vid}" if short_flag else f"https://www.youtube.com/watch?v={vid}"
        if not title and not url:
            continue
        if title in ("[Private video]", "[Deleted video]") and not entry.get("duration"):
            continue
        if entry.get("_type") in ("playlist", "multi_playlist") and not vid:
            continue

        raw_views = entry.get("view_count")
        try:
            views = int(raw_views) if raw_views is not None else 0
        except (TypeError, ValueError):
            views = 0

        raw_duration = entry.get("duration")
        try:
            duration = int(float(raw_duration)) if raw_duration is not None else (45 if short_flag else 0)
        except (TypeError, ValueError):
            duration = 45 if short_flag else 0

        channel = (entry.get("channel") or entry.get("uploader") or label).strip()
        rows.append({
            "channel": channel,
            "title": title or vid,
            "views": views,
            "view_count_missing": raw_views is None,
            "url": url,
            "duration": duration,
            "is_short": bool(short_flag or "/shorts/" in url),
        })
    return rows

def fetch_channel(targets, limit=25, tabs=("videos",), runner=subprocess.run):
    ytdlp = require_ytdlp()
    collected = []
    for target in targets:
        fallback_name = target.lstrip("@").split("/")[-1] or "?"
        for tab in tabs:
            url = normalize_channel_url(target, tab=tab)
            cmd = [
                ytdlp,
                "--flat-playlist",
                "--dump-json",
                "--no-warnings",
                "--playlist-end",
                str(limit),
                url,
            ]
            proc = runner(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0 and not proc.stdout.strip():
                # Some channels have no /shorts tab; skip empty tab gracefully if another tab exists
                if len(tabs) > 1:
                    continue
                raise RuntimeError(f"yt-dlp failed for {url}: {(proc.stderr or '').strip()}")
            forced_short = True if tab == "shorts" else (False if tab == "videos" else None)
            collected.extend(
                parse_flat_entries(proc.stdout, fallback_channel=fallback_name, forced_short=forced_short)
            )
    return collected


def fetch_transcript(video_url, out_path, lang="en", runner=subprocess.run):
    ytdlp = require_ytdlp()
    with tempfile.TemporaryDirectory() as tmpdir:
        out_tmpl = os.path.join(tmpdir, "sub.%(ext)s")
        # Request both manual and auto subs; prefer manual when both download
        lang_pattern = f"{lang}.*,{lang}" if lang else "en.*,en"
        cmd = [
            ytdlp,
            "--skip-download",
            "--write-subs",
            "--write-auto-subs",
            "--sub-langs",
            lang_pattern,
            "--sub-format",
            "vtt",
            "--no-warnings",
            "-o",
            out_tmpl,
            video_url,
        ]
        proc = runner(cmd, capture_output=True, text=True, check=False)
        candidates = sorted(glob.glob(os.path.join(tmpdir, "sub*.vtt")))
        if not candidates:
            err = (proc.stderr or "").strip()
            raise RuntimeError(f"No captions found for {video_url} (lang={lang}). {err}".strip())

        # Prefer manual track (usually shorter filename without 'orig' or extra auto tags) over auto
        candidates.sort(key=lambda p: ("auto" in os.path.basename(p).lower(), len(os.path.basename(p))))
        chosen = candidates[0]
        os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
        shutil.copyfile(chosen, out_path)
    return out_path


def extract_comments(info_dict, limit=50):
    raw_comments = info_dict.get("comments") or []
    cleaned = []
    for c in raw_comments:
        text = (c.get("text") or "").strip()
        if not text:
            continue
        cleaned.append({
            "id": c.get("id", ""),
            "author": c.get("author", ""),
            "likes": int(c.get("like_count") or 0),
            "is_reply": c.get("parent") not in (None, "root"),
            "is_pinned": bool(c.get("is_pinned")),
            "text": text,
        })
    # Keep pinned & highest-liked top-level comments near the top
    cleaned.sort(key=lambda c: (not c["is_pinned"], c["is_reply"], -c["likes"]))
    return cleaned[:limit]


def fetch_comments(video_url, limit=50, runner=subprocess.run):
    ytdlp = require_ytdlp()
    max_arg = f"max_comments={limit},{limit},0,0"
    cmd = [
        ytdlp,
        "--skip-download",
        "--write-comments",
        "--dump-single-json",
        "--no-warnings",
        "--extractor-args",
        f"youtube:comment_sort=top;{max_arg}",
        video_url,
    ]
    proc = runner(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not proc.stdout.strip():
        raise RuntimeError(f"Failed to fetch comments for {video_url}: {(proc.stderr or '').strip()}")
    info = json.loads(proc.stdout)
    return {
        "video_id": info.get("id", ""),
        "title": info.get("title", ""),
        "channel": info.get("channel") or info.get("uploader") or "",
        "comment_count": info.get("comment_count"),
        "comments": extract_comments(info, limit=limit),
    }


def format_comments_markdown(payload):
    lines = [f"# Comments: {payload.get('title', '')} ({payload.get('channel', '')})", ""]
    for idx, c in enumerate(payload.get("comments", []), 1):
        pin = " [PINNED]" if c["is_pinned"] else ""
        lines.append(f"{idx}. **{c['author']}** ({c['likes']} likes){pin}")
        for body_line in c["text"].splitlines():
            lines.append(f"   > {body_line}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def build_parser():
    p = argparse.ArgumentParser(description="Fetch public YouTube transcripts, channel stats, or comments via yt-dlp.")
    sub = p.add_subparsers(dest="cmd")

    p_tr = sub.add_parser("transcript", help="Download VTT subtitles for a video")
    p_tr.add_argument("url", help="YouTube video URL")
    p_tr.add_argument("--lang", default="en", help="Subtitle language prefix (default: en)")
    p_tr.add_argument("-o", "--output", default="transcript.vtt", help="Output .vtt file path")

    p_ch = sub.add_parser("channel", help="Collect video view counts & durations for swipe.py")
    p_ch.add_argument("targets", nargs="+", help="One or more @handles or channel URLs")
    p_ch.add_argument("--limit", type=int, default=25, help="Max items per tab per channel (default: 25)")
    p_ch.add_argument("--tab", choices=["videos", "shorts", "both"], default="videos")
    p_ch.add_argument("--append", action="store_true", help="Merge into existing output JSON if present")
    p_ch.add_argument("-o", "--output", help="Write JSON to file instead of stdout")

    p_cm = sub.add_parser("comments", help="Fetch top comments for a video")
    p_cm.add_argument("url", help="YouTube video URL")
    p_cm.add_argument("--limit", type=int, default=50, help="Max top comments to fetch (default: 50)")
    p_cm.add_argument("--markdown", action="store_true", help="Format as Markdown instead of JSON")
    p_cm.add_argument("-o", "--output", help="Write output to file instead of stdout")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        print(__doc__)
        sys.exit(1)

    try:
        if args.cmd == "transcript":
            saved = fetch_transcript(args.url, args.output, lang=args.lang)
            print(f"  saved transcript -> {saved}")

        elif args.cmd == "channel":
            tabs = ("videos", "shorts") if args.tab == "both" else (args.tab,)
            rows = fetch_channel(args.targets, limit=args.limit, tabs=tabs)
            if args.append and args.output and os.path.exists(args.output):
                with open(args.output, encoding="utf-8") as fh:
                    existing = json.load(fh)
                if isinstance(existing, list):
                    existing_urls = {r.get("url") for r in existing if r.get("url")}
                    rows = existing + [r for r in rows if r.get("url") not in existing_urls]
            text = json.dumps(rows, indent=1, ensure_ascii=False)
            if args.output:
                os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
                with open(args.output, "w", encoding="utf-8") as fh:
                    fh.write(text + "\n")
                print(f"  collected {len(rows)} videos -> {args.output}")
            else:
                print(text)

        elif args.cmd == "comments":
            payload = fetch_comments(args.url, limit=args.limit)
            text = format_comments_markdown(payload) if args.markdown else json.dumps(payload, indent=1, ensure_ascii=False)
            if args.output:
                os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
                with open(args.output, "w", encoding="utf-8") as fh:
                    fh.write(text if text.endswith("\n") else text + "\n")
                print(f"  fetched {len(payload['comments'])} comments -> {args.output}")
            else:
                print(text)

    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()