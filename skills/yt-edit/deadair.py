#!/usr/bin/env python3
"""deadair.py - an edit decision list from a timestamped transcript.

    python3 deadair.py transcript.srt            # or .vtt, or whisper .json
    python3 deadair.py transcript.srt --floor 0.35 --json

Finds three things and prints the cuts as a list you can act on:
  DEAD    gaps between spoken cues longer than the floor
  FILLER  cues that are only filler ("um", "so yeah", "basically")
  REPEAT  a sentence restarted - the second take of the same opening

WHAT IT DOES NOT DO. It does not cut the file. It prints an EDL, the total it would remove, and the
runtime you would land on, and you apply it in whatever editor you use. Nothing here touches media.
"""
import argparse, json, os, re, sys, unicodedata

FILLER_ONLY = re.compile(
    r"^[\s,.\-?!…]*((um+|uh+|er+|ah+|hmm+|so|okay|ok|right|yeah|yep|like|anyway|basically|"
    r"actually|literally|you know|i mean|let me see|hold on)[\s,.\-?!…]*)+$",
    re.I,
)
_TS_LINE = re.compile(r"^\s*(\d[\d:.,]*)\s*-->\s*(\d[\d:.,]*)")
_VTT_TAGS = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)


def parse_ts(s):
    s = s.strip().replace(",", ".")
    p = s.split(":")
    if len(p) == 3:
        return int(p[0]) * 3600 + int(p[1]) * 60 + float(p[2])
    return int(p[0]) * 60 + float(p[1])


def load(path):
    with open(path, encoding="utf-8-sig", errors="replace") as fh:
        raw = fh.read()
    if path.lower().endswith(".json"):
        d = json.loads(raw)
        segs = d.get("segments", d if isinstance(d, list) else [])
        return [
            (float(s["start"]), float(s["end"]), (s.get("text") or "").strip())
            for s in segs
            if (s.get("text") or "").strip()
        ]

    cues, cur = [], None
    skip_block = False
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped:
            cur = None
            skip_block = False
            continue
        if skip_block:
            continue
        if cur is None and (
            stripped.upper().startswith("WEBVTT")
            or stripped.startswith(("NOTE", "STYLE", "REGION"))
        ):
            skip_block = stripped.startswith(("NOTE", "STYLE", "REGION"))
            continue

        m = _TS_LINE.match(line)
        if m:
            cur = [parse_ts(m.group(1)), parse_ts(m.group(2)), []]
            cues.append(cur)
        elif cur is not None:
            cleaned = _VTT_TAGS.sub("", stripped).strip()
            if cleaned:
                cur[2].append(cleaned)

    return [(a, b, " ".join(t)) for a, b, t in cues if t and b >= a]


def norm(t):
    normalized = unicodedata.normalize("NFC", (t or "").lower())
    return _WORD_RE.findall(normalized)


def merge_intervals(cuts):
    if not cuts:
        return 0.0
    spans = sorted((c["start"], c["end"]) for c in cuts if c["end"] > c["start"])
    merged = [list(spans[0])]
    for s, e in spans[1:]:
        if s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])
    return sum(e - s for s, e in merged)


def analyze_cues(cues, floor=0.45):
    dur = max(c[1] for c in cues) if cues else 0.0
    cuts = []
    seen_repeats = set()

    for i, (s, e, t) in enumerate(cues):
        is_filler = bool(FILLER_ONLY.match(t))
        if is_filler:
            cuts.append({"kind": "FILLER", "start": round(s, 3), "end": round(e, 3), "why": t.strip()[:48]})
        if i:
            gap = s - cues[i - 1][1]
            if gap > floor:
                keep = floor / 2.0
                cuts.append({
                    "kind": "DEAD",
                    "start": round(cues[i - 1][1] + keep, 3),
                    "end": round(s - keep, 3),
                    "why": f"{gap:.2f}s gap",
                })
        # Compare against the last cue that was actual speech so an intervening "um" doesn't hide a retake
        if t.strip() and not is_filler:
            j = i - 1
            while j >= 0 and (FILLER_ONLY.match(cues[j][2]) or not cues[j][2].strip()):
                j -= 1
            if j >= 0 and j not in seen_repeats:
                a1, b1 = norm(cues[j][2])[:5], norm(t)[:5]
                if len(a1) >= 3 and a1 == b1:
                    seen_repeats.add(j)
                    cuts.append({
                        "kind": "REPEAT",
                        "start": round(cues[j][0], 3),
                        "end": round(cues[j][1], 3),
                        "why": f'restart of "{" ".join(a1)}"',
                    })

    cuts = [c for c in cuts if c["end"] > c["start"]]
    cuts.sort(key=lambda c: (c["start"], c["end"]))
    removed = merge_intervals(cuts)
    return {"duration": dur, "cuts": cuts, "removed": round(removed, 3), "out": round(max(0.0, dur - removed), 3)}


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("transcript", nargs="?")
    p.add_argument("--floor", type=float, default=0.45)
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("-h", "--help", action="store_true")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown or not args.transcript or not os.path.exists(args.transcript):
        print(__doc__)
        sys.exit(0 if args.help else 1)

    cues = load(args.transcript)
    if not cues:
        print("no cues found - is this an srt, vtt or whisper json?")
        sys.exit(1)

    res = analyze_cues(cues, floor=args.floor)
    if args.as_json:
        payload = {"source": args.transcript, **res}
        print(json.dumps(payload, indent=1, ensure_ascii=False))
        return

    dur, cuts, removed, out_dur = res["duration"], res["cuts"], res["removed"], res["out"]
    pct = (removed / dur * 100.0) if dur > 0 else 0.0
    print(f"\n  {args.transcript}   {dur:.2f}s in, {len(cues)} cues, dead-air floor {args.floor}s\n")
    for c in cuts:
        span = c["end"] - c["start"]
        print(f"    {c['kind']:<7} {c['start']:8.2f} -> {c['end']:8.2f}   {span:5.2f}s   {c['why']}")
    print(f"\n  {len(cuts)} cuts, {removed:.2f}s removed, {out_dur:.2f}s out ({pct:.1f}% shorter)\n")


if __name__ == "__main__":
    main()