#!/usr/bin/env python3
"""retention.py - read a YouTube Studio audience-retention export and find the leaks.

    python3 retention.py retention.csv
    python3 retention.py retention.csv --transcript transcript.srt   # names what was said at each drop
    python3 retention.py retention.csv --duration 612 --json
    python3 retention.py retention.csv --axis seconds                # force axis unit for <=100s Shorts

Get the file from Studio: Analytics -> a video -> Engagement -> the audience-retention chart ->
the download icon -> "Audience retention". Two columns, a position (percent or seconds) and a
percentage still watching.

It reports three things, because they are three different problems with three different fixes:
  HOOK LEAK    what you lost in the first 30 seconds (scaled down automatically for Shorts <90s)
  CLIFFS       single steep drops - a specific moment people left at
  SLIDE        the steady bleed rate across the flat middle

With --transcript it prints what you were saying at each cliff, which is the only version of this
report you can act on without scrubbing the video yourself.
"""
import argparse, csv, json, os, sys


def load_csv_with_meta(path):
    rows = []
    header_hint = None
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        for r in csv.reader(fh):
            if not r:
                continue
            nums = []
            for c in r:
                cleaned = c.strip().replace("%", "").replace(",", "")
                try:
                    nums.append(float(cleaned))
                except ValueError:
                    nums.append(None)
            vals = [n for n in nums if n is not None]
            if len(vals) >= 2:
                rows.append((vals[0], vals[1]))
            elif not rows and header_hint is None:
                first_col = r[0].strip().lower()
                if any(k in first_col for k in ("second", "time", "elapsed")):
                    header_hint = "seconds"
                elif any(k in first_col for k in ("%", "percent", "position")):
                    header_hint = "percent"
    return rows, header_hint


def load_csv(path):
    rows, _ = load_csv_with_meta(path)
    return rows


def detect_pct_axis(rows, header_hint=None, axis_override=None, duration=None):
    if axis_override == "percent":
        return True
    if axis_override == "seconds":
        return False
    xs = [r[0] for r in rows]
    max_x = max(xs)
    if max_x > 100.5:
        return False
    if header_hint == "seconds":
        return False
    if header_hint == "percent":
        return True
    # If caller supplied a Short duration closely matching max_x (e.g. 48s Short with max_x ~ 48),
    # treat the axis as seconds unless max_x sits right at 100.
    if duration and duration < 95 and abs(max_x - duration) <= 2.0 and abs(max_x - 100.0) > 5.0:
        return False
    # Integer 1-second steps stopping well short of 100 (e.g. 0..45 on a 45s Short) are seconds.
    if max_x < 95.0 and len(xs) >= 8:
        steps = [round(xs[i] - xs[i - 1], 3) for i in range(1, len(xs))]
        if all(s == 1.0 for s in steps):
            return False
    return True


def analyze(rows, duration=None, pct_axis=True, cues=None):
    xs = [r[0] for r in rows]
    ys = [r[1] for r in rows]

    # Infer total duration when axis is seconds or from transcript cues if missing on a % axis
    effective_dur = duration
    if not effective_dur and not pct_axis:
        effective_dur = max(xs)
    elif not effective_dur and pct_axis and cues:
        effective_dur = max((q[1] for q in cues), default=None)

    def at(x):
        return (x / 100.0 * effective_dur) if (pct_axis and effective_dur) else (x if not pct_axis else None)

    start = ys[0] if ys[0] else 100.0

    # For Shorts / clips under 90s, a 30s hook window swallows most of the video; use ~20% (3s..15s).
    if effective_dur and effective_dur < 90.0:
        hook_seconds = min(15.0, max(3.0, round(effective_dur * 0.2, 1)))
    else:
        hook_seconds = 30.0

    if not pct_axis:
        cutoff = hook_seconds
    elif effective_dur:
        cutoff = (hook_seconds / effective_dur) * 100.0
    else:
        cutoff = 10.0

    hook_end = min((y for x, y in rows if x <= cutoff), default=start)
    hook_leak = start - hook_end

    drops = []
    for i in range(1, len(rows)):
        d = ys[i - 1] - ys[i]
        span = (xs[i] - xs[i - 1]) or 1.0
        drops.append((d / span, xs[i - 1], xs[i], d))
    drops.sort(reverse=True)

    cliffs = []
    for _, a1, b1, d in drops[:5]:
        if d > 0.8:
            sec_start = at(a1)
            sec_end = at(b1)
            cliffs.append({
                "from": round(a1, 2),
                "to": round(b1, 2),
                "lost": round(d, 2),
                "at_seconds": round(sec_start, 1) if sec_start is not None else None,
                "to_seconds": round(sec_end, 1) if sec_end is not None else None,
            })

    mid = [r[0] for r in drops if r[1] > cutoff]
    slide = (sum(mid) / len(mid)) if mid else 0.0

    said = {}
    if cues:
        for c in cliffs:
            if c["at_seconds"] is None:
                continue
            t0 = c["at_seconds"]
            t1 = c["to_seconds"] if c["to_seconds"] is not None else t0
            near = [q[2] for q in cues if q[0] <= t1 + 4 and q[1] >= t0 - 4]
            said[str(c["from"])] = " ".join(near)[:140]

    return {
        "points": len(rows),
        "axis": "percent" if pct_axis else "seconds",
        "hook_window_seconds": hook_seconds if (not pct_axis or effective_dur) else None,
        "start": start,
        "hook_leak": round(hook_leak, 2),
        "end": ys[-1],
        "cliffs": cliffs,
        "slide_per_unit": round(slide, 3),
        "said": said,
    }


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("csv_file", nargs="?")
    p.add_argument("--transcript", help="Path to SRT/VTT transcript")
    p.add_argument("--duration", type=float, help="Video length in seconds")
    p.add_argument("--axis", choices=["percent", "seconds"], help="Override X-axis unit detection")
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("-h", "--help", action="store_true")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown or not args.csv_file or not os.path.exists(args.csv_file):
        print(__doc__)
        sys.exit(0 if args.help else 1)

    rows, header_hint = load_csv_with_meta(args.csv_file)
    if len(rows) < 8:
        print("could not read at least 8 data points from that csv")
        sys.exit(1)

    cues = None
    if args.transcript:
        if not os.path.exists(args.transcript):
            print(f"transcript file not found: {args.transcript}", file=sys.stderr)
            sys.exit(1)
        edit_dir = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "yt-edit")
        if edit_dir not in sys.path:
            sys.path.insert(0, edit_dir)
        from deadair import load as load_cues
        cues = load_cues(args.transcript)

    pct_axis = detect_pct_axis(rows, header_hint=header_hint, axis_override=args.axis, duration=args.duration)
    out = analyze(rows, duration=args.duration, pct_axis=pct_axis, cues=cues)

    if args.as_json:
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return

    print(f"\n  {args.csv_file}   {out['points']} points ({out['axis']} axis)   {out['start']:.1f}% -> {out['end']:.1f}%\n")
    verdict = "healthy" if out["hook_leak"] < 25 else "leaking" if out["hook_leak"] < 40 else "severe"
    win_label = f"first {out['hook_window_seconds']:.0f}s" if out["hook_window_seconds"] else "opening 10%"
    print(f"  HOOK LEAK   {out['hook_leak']:.1f}% lost in the {win_label}   [{verdict}]")
    print("              under 25 is healthy for this length. Fix the first line before anything else.\n")
    print("  CLIFFS      the moments people actually left")
    for c in out["cliffs"]:
        where = f"{c['at_seconds']:.0f}s" if c["at_seconds"] is not None else f"{c['from']}%"
        quote = f"   \"{out['said'].get(str(c['from']), '')}\"" if out["said"] else ""
        print(f"    -{c['lost']:5.1f}%  at {where:>8}{quote}")
    if not out["cliffs"]:
        print("    none steeper than 0.8% - the loss is all slide, not moments")
    print(f"\n  SLIDE       {out['slide_per_unit']:.3f}% per unit across the middle")
    print("              a flat slide is pacing, not content. Cut the middle, do not rewrite it.\n")


if __name__ == "__main__":
    main()