#!/usr/bin/env python3
"""hookscore.py - score a YouTube hook before you waste a take on it.

Five properties, 0-100 each, and a verdict that is 60% the mean and 40% the weakest one. The
weakest-link weighting is deliberate: a hook with four strong properties and one dead one is a hook
that leaks at the dead one, and averaging hides that.

    python3 hookscore.py hooks.txt                       # one hook per line, ranked
    python3 hookscore.py --hook "one line"               # score a single hook
    python3 hookscore.py --hook "one line" --format long # wider word band for long-form cold opens
    python3 hookscore.py --json hooks.txt                # machine-readable

WHAT THIS CAN AND CANNOT TELL YOU. Measured against 74 real short-form hooks (first 15 seconds of
auto-captions, top-8 and bottom-8 by views across five channels): it separates deliberately bad
hooks from real ones well, and it separates a creator's own hits from their own misses barely at
all. Treat a low score as a reason to look again, never a high score as a promise.
"""
import argparse, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.realpath(__file__))
with open(os.path.join(HERE, "hooks.json"), encoding="utf-8") as _fh:
    FORMULAS = json.load(_fh)["hooks"]

FILLER = {"basically", "actually", "literally", "just", "really", "very", "so", "kind", "sort", "like",
          "guys", "hey", "welcome", "today", "video", "subscribe", "channel"}
VAGUE = {"amazing", "incredible", "insane", "crazy", "huge", "massive", "game", "changer", "secret",
         "powerful", "ultimate", "best", "revolutionary", "mind", "blowing", "unbelievable"}

# Currency symbols & % are non-word chars, so do not wrap the outer alternation in \b...\b
CONCRETE = re.compile(
    r"(?:[$€£¥]\s?\d[\d,.]*|\b\d[\d,.]*\s?%|\b\d[\d,.]*\s?(?:k|m|b|x|s|h|fps|gb|tb|ms)\b|"
    r"\b\d+\s?(?:second|minute|hour|day|week|month|year)s?\b|\b\d[\d,.]*\b)",
    re.I,
)
YOU = re.compile(r"\b(you|your|yours|you're|youre|yourself|yourselves)\b", re.I)
STAKE = re.compile(r"\b(lose|losing|lost|wasting|waste|wasted|quit|fail|failed|failing|broke|broken|"
                   r"cost|costs|costing|risk|before|stop|never|die|dying|dead|mistake|ruin|kill|killing)\b", re.I)
CURIOSITY = re.compile(r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually|secretly|instead)\b", re.I)

_CJK_RE = r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]"
_WORD_RE = re.compile(rf"{_CJK_RE}|[^\W_]+(?:'[^\W_]+)*", re.UNICODE)

FORMAT_BANDS = {
    "short": (9, 24),   # ~4-10s punchy Short / fast-paced opening
    "long": (12, 42),   # ~15-20s standard long-form tutorial / commentary hook
    "essay": (15, 60),  # ~20-30s narrative / documentary cold open
}


def words(t):
    return [m.group(0).lower() for m in _WORD_RE.finditer(unicodedata.normalize("NFC", t or ""))]


def specificity(t):
    w = words(t)
    if not w:
        return 0
    nums = len(CONCRETE.findall(t))
    vague = sum(1 for x in w if x in VAGUE)
    filler = sum(1 for x in w if x in FILLER)
    s = 34 + nums * 22 - vague * 16 - filler * 5
    # Mid-sentence capitalized words (excluding standalone pronoun "I") read as named entities
    tokens = t.split()
    named = 0
    for idx in range(1, len(tokens)):
        prev_ends_sentence = tokens[idx - 1].endswith((".", "!", "?"))
        clean = tokens[idx].lstrip("\"'([")
        if not prev_ends_sentence and clean[:1].isupper() and clean.rstrip(".,!?\"')") != "I":
            named += 1
    s += min(18, 6 * named)
    return max(0, min(100, s))


def address(t):
    n = len(YOU.findall(t))
    first = 30 if YOU.search(" ".join(t.split()[:6])) else 0
    return max(0, min(100, 26 + n * 20 + first))


def stakes(t):
    n = len(STAKE.findall(t))
    return max(0, min(100, 22 + n * 26 + (14 if CONCRETE.search(t) else 0)))


def curiosity(t):
    n = len(CURIOSITY.findall(t))
    q = 18 if t.strip().endswith(("?", "？")) else 0
    closed = -18 if re.search(r"\b(because|so that|which means)\b", t, re.I) else 0
    return max(0, min(100, 24 + n * 17 + q + closed))


def make_brevity(fmt="short"):
    lo, hi = FORMAT_BANDS.get(fmt, FORMAT_BANDS["short"])

    def _brevity(t):
        n = len(words(t))
        if n == 0:
            return 0
        if lo <= n <= hi:
            return 100
        if n < lo:
            return max(30, 100 - (lo - n) * 11)
        slope = 7 if fmt == "short" else 4
        return max(10, 100 - (n - hi) * slope)

    return _brevity


def classify(t):
    best, hits = None, 0
    for f in FORMULAS:
        n = sum(1 for p in f["match"] if re.search(p, t or "", re.I))
        if n > hits:
            best, hits = f, n
    return (best["name"] if best else "Unclassified"), hits


def score(t, fmt="short"):
    props = [
        ("SPECIFICITY", specificity),
        ("ADDRESS", address),
        ("STAKES", stakes),
        ("CURIOSITY", curiosity),
        ("BREVITY", make_brevity(fmt)),
    ]
    parts = {n: fn(t) for n, fn in props}
    vals = list(parts.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    name, hits = classify(t)
    return parts, verdict, name, hits


def band(v):
    return "STRONG" if v >= 72 else "WORKABLE" if v >= 55 else "WEAK"


FIX = {
    "SPECIFICITY": "swap one adjective for a number, a name or a date",
    "ADDRESS": "say 'you' in the first six words",
    "STAKES": "name what it costs them to keep doing it the current way",
    "CURIOSITY": "cut the half of the sentence that answers itself",
    "BREVITY": "trim or expand into the target spoken word band for this format",
}


def report(t, parts, verdict, name, hits, fmt="short"):
    lo, hi = FORMAT_BANDS[fmt]
    print(f"\n  {t.strip()}")
    print(f"  {'-' * min(72, max(20, len(t.strip())))}")
    for k, v in parts.items():
        print(f"    {k:<12} {v:3d}  {'#' * (v // 5)}")
    print(f"    {'VERDICT':<12} {verdict:3d}  {band(verdict)}  (format: {fmt}, {lo}-{hi}w)")
    suffix = (
        f"  ({hits} pattern{'s' if hits != 1 else ''} matched)"
        if hits
        else "  (no formula matched - that is usually a summary, not a hook)"
    )
    print(f"    formula      {name}{suffix}")
    low = min(parts, key=parts.get)
    fix_msg = f"{lo} to {hi} words. Read it out loud and stop where you run out of breath" if low == "BREVITY" else FIX[low]
    print(f"    weakest      {low} - {fix_msg}")


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("file", nargs="?")
    p.add_argument("--hook", help="Score a single hook string")
    p.add_argument("--format", choices=["short", "long", "essay"], default="short")
    p.add_argument("--json", action="store_true", dest="as_json")
    p.add_argument("-h", "--help", action="store_true")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown:
        print(__doc__)
        sys.exit(0 if args.help else 1)

    if args.hook:
        lines = [args.hook]
    elif args.file and os.path.exists(args.file):
        with open(args.file, encoding="utf-8") as fh:
            lines = [line for line in fh.read().splitlines() if line.strip()]
    else:
        print(__doc__)
        sys.exit(1)

    out = []
    for t in lines:
        parts, verdict, name, hits = score(t, fmt=args.format)
        out.append({
            "hook": t.strip(),
            "format": args.format,
            "properties": parts,
            "verdict": verdict,
            "band": band(verdict),
            "formula": name,
            "matched": hits,
        })
    out.sort(key=lambda r: -r["verdict"])
    if args.as_json:
        print(json.dumps([{k: v for k, v in r.items() if k != "matched"} for r in out], indent=1, ensure_ascii=False))
        return
    for r in out:
        report(r["hook"], r["properties"], r["verdict"], r["formula"], r["matched"], fmt=args.format)
    if len(out) > 1:
        print(f"\n  winner: {out[0]['hook'].strip()}  ({out[0]['verdict']}, {out[0]['band']})\n")


if __name__ == "__main__":
    main()