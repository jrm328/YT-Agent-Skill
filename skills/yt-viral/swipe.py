#!/usr/bin/env python3
"""swipe.py - rank collected videos by how far each beat its OWN channel, then name the formula.

    python3 swipe.py collected.json
    python3 swipe.py collected.json --min 2.0 --json
    python3 swipe.py collected.json --format long        # only long-form (>60s)
    python3 swipe.py collected.json --mix-formats        # pool Shorts and long-form medians together

Input is a list you collected - one object per video:

    [{"channel":"Some Channel","title":"...","views":412000,"url":"...","duration":613}, ...]

Raw view counts rank channel size, not ideas. A 400k video on a 2M-subscriber channel is a normal
Tuesday; a 400k video on a channel whose median is 30k is the thing worth studying. So every video
is scored as a MULTIPLE OF ITS OWN CHANNEL'S MEDIAN (split between Shorts <=60s and long-form >60s
when duration is provided), needing at least four videos per bucket to mean anything.

The formula comes from skills/yt-script/hooks.json, matched against the TITLE. It is a judgement
about the words on screen, not a claim about why the video worked.
"""
import argparse, json, os, re, statistics, sys

HERE = os.path.dirname(os.path.realpath(__file__))
SHORT_MAX_SECONDS = 60

with open(os.path.join(HERE, "..", "yt-script", "hooks.json"), encoding="utf-8") as _fh:
    FORMULAS = json.load(_fh)["hooks"]


def classify(title):
    scored = []
    for f in FORMULAS:
        n = sum(1 for p in f["match"] if re.search(p, title or "", re.I))
        if n:
            scored.append((n, f["name"]))
    scored.sort(reverse=True)
    return scored[0][1] if scored else "Unclassified"


def infer_format(video):
    if "is_short" in video and video["is_short"] is not None:
        return "short" if bool(video["is_short"]) else "long"
    url = str(video.get("url") or "")
    if "/shorts/" in url.lower():
        return "short"
    dur = video.get("duration")
    if dur is not None:
        try:
            return "short" if float(dur) <= SHORT_MAX_SECONDS else "long"
        except (TypeError, ValueError):
            pass
    return "unknown"


def rank_outliers(rows, min_multiple=1.5, format_filter="all", mix_formats=False):
    if isinstance(rows, dict):
        rows = rows.get("videos", [])

    by = {}
    for r in rows:
        fmt = infer_format(r)
        if format_filter != "all" and fmt != format_filter:
            continue
        ch = r.get("channel", "?")
        bucket_key = (ch, "all") if (mix_formats or fmt == "unknown") else (ch, fmt)
        by.setdefault(bucket_key, []).append((r, fmt))

    out, thin = [], []
    for (ch, bucket_fmt), items in by.items():
        if len(items) < 4:
            label = ch if bucket_fmt == "all" else f"{ch} [{bucket_fmt}]"
            thin.append((label, len(items)))
            continue
        views = [float(v.get("views", 0) or 0) for v, _ in items]
        med = statistics.median(views) if views else 0
        for v, fmt in items:
            raw_views = float(v.get("views", 0) or 0)
            m = (raw_views / med) if med > 0 else 0.0
            out.append({
                "channel": ch,
                "format": fmt,
                "title": v.get("title", ""),
                "views": int(raw_views),
                "median": int(med),
                "multiple": round(m, 2),
                "formula": classify(v.get("title", "")),
                "url": v.get("url", ""),
            })

    out = [r for r in out if r["multiple"] >= min_multiple]
    out.sort(key=lambda r: -r["multiple"])
    return out, thin, len(by)


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("json_file", nargs="?")
    p.add_argument("--min", type=float, default=1.5, dest="min_multiple")
    p.add_argument("--format", choices=["all", "long", "short"], default="all")
    p.add_argument("--mix-formats", action="store_true")
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("-h", "--help", action="store_true")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown or not args.json_file or not os.path.exists(args.json_file):
        print(__doc__)
        sys.exit(0 if args.help else 1)

    with open(args.json_file, encoding="utf-8") as fh:
        rows = json.load(fh)
    raw_list = rows.get("videos", []) if isinstance(rows, dict) else rows

    out, thin, bucket_count = rank_outliers(
        raw_list,
        min_multiple=args.min_multiple,
        format_filter=args.format,
        mix_formats=args.mix_formats,
    )

    if args.as_json:
        print(json.dumps({"outliers": out, "skipped_thin_channels": thin}, indent=1, ensure_ascii=False))
        return

    print(f"\n  {len(raw_list)} videos across {bucket_count} channel buckets, outliers at {args.min_multiple}x or better\n")
    for r in out[:25]:
        tag = f"[{r['format']}] " if r["format"] != "unknown" else ""
        print(f"    {r['multiple']:5.2f}x  {r['views']:>9,}  vs {r['median']:>9,} median   {r['channel'][:22]:<22} {tag}{r['title'][:50]}")
        print(f"            {r['formula']}")
    if not out:
        print("    nothing cleared the threshold - collect more per channel or lower --min")
    if thin:
        print(f"\n  skipped {len(thin)} bucket(s) with under 4 videos collected - a median off one or")
        print("  two videos is not a median: " + ", ".join(f"{c} ({n})" for c, n in thin[:6]))
    counts = {}
    for r in out:
        counts[r["formula"]] = counts.get(r["formula"], 0) + 1
    if counts:
        print("\n  formulas among the outliers")
        for f, n in sorted(counts.items(), key=lambda x: -x[1]):
            print(f"    {n:2d}x  {f}")
    print()


if __name__ == "__main__":
    main()