#!/usr/bin/env python3
"""title.py - lint a YouTube title and thumbnail pairing before you publish it.

    python3 title.py --title "..." --thumb "AI RAN IT"
    python3 title.py titles.txt            # one per line, ranked
    python3 title.py --title "..." --json

The pairing is the unit, not the title. A title that repeats the thumbnail text wastes half the
click surface, and that is the single most common mistake this checks for.

Length: YouTube truncates around 60 characters on desktop search and around 40 on a mobile home
feed. Both limits are reported because they are different failures - a desktop truncation loses the
tail, a mobile one can lose the subject.
"""
import argparse, json, os, re, sys, unicodedata

DESKTOP, MOBILE, HARD = 60, 40, 100
THUMB_MAX_WORDS = 3
VAGUE = {"amazing", "incredible", "insane", "crazy", "huge", "massive", "ultimate", "best", "powerful",
         "secret", "revolutionary", "mindblowing", "epic", "perfect", "complete", "everything"}
STOP = {"the", "a", "an", "of", "for", "to", "in", "on", "and", "or", "is", "are", "with", "your",
        "you", "my", "i", "this", "that", "it", "how", "what", "why"}

# Match Unicode letters/digits plus internal apostrophes; treat each CJK ideograph as an individual token
_CJK_RE = (
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]"
)
_WORD_RE = re.compile(rf"{_CJK_RE}|[^\W_]+(?:'[^\W_]+)*", re.UNICODE)


def words(t):
    return [m.group(0).lower() for m in _WORD_RE.finditer(unicodedata.normalize("NFC", t or ""))]


def _is_shouting_word(raw_token):
    letters = "".join(ch for ch in raw_token if ch.isalpha())
    return len(letters) > 2 and letters.isupper()


def check(title, thumb=None):
    t = unicodedata.normalize("NFC", (title or "").strip())
    n = len(t)
    issues, good = [], []

    if n > HARD:
        issues.append(("length", f"{n} characters - YouTube's hard limit is {HARD}"))
    elif n > DESKTOP:
        issues.append(("length", f"{n} characters - desktop search cuts near {DESKTOP}"))
    else:
        good.append(f"{n} characters, inside the {DESKTOP}-character desktop cut")

    if n > MOBILE:
        slice_ = t[:MOBILE]
        head = slice_.rsplit(" ", 1)[0] if " " in slice_ else slice_
        issues.append(("mobile", f'a mobile feed shows about "{head}..." - check the subject survives'))

    caps = [w for w in t.split() if _is_shouting_word(w)]
    if len(caps) > 2:
        issues.append(("shouting", f"{len(caps)} all-caps words - two is the ceiling before it reads as spam"))
    elif caps:
        noun = "word" if len(caps) == 1 else "words"
        good.append(f"{len(caps)} all-caps {noun} for emphasis")

    toks = words(t)
    v = [w for w in toks if w in VAGUE]
    if v:
        issues.append(("vague", f"{', '.join(sorted(set(v)))} - swap for a number, a name or a date"))

    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums:
        good.append(f"carries a concrete figure ({', '.join(nums[:3])})")
    else:
        issues.append(("no-number", "no number, date or name - the most reliable single fix"))

    if t.endswith(("?", "？")):
        good.append("open question in the title")

    front = [w for w in toks[:3] if w not in STOP]
    if not front:
        issues.append(("front-load", "the first three words are all filler - move the subject forward"))

    if thumb is not None and thumb.strip():
        thumb_toks = words(thumb)
        tw, hw = set(toks) - STOP, set(thumb_toks) - STOP
        shared = tw & hw
        if shared:
            issues.append(("duplicate", f"thumbnail repeats the title on {', '.join(sorted(shared))} - "
                                        "the thumbnail should say what the title does not"))
        else:
            good.append("thumbnail and title carry different words")

        if len(thumb_toks) > THUMB_MAX_WORDS:
            issues.append((
                "thumb-length",
                f"{len(thumb_toks)} words on the thumbnail - three is the ceiling at feed size",
            ))

    score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))
    return {"title": t, "chars": n, "score": score, "issues": issues, "good": good}


def show(r):
    print(f'\n  "{r["title"]}"')
    print(f"  {r['chars']} chars   score {r['score']}/100")
    for k, m in r["issues"]:
        print(f"    x  {k:<12} {m}")
    for m in r["good"]:
        print(f"    ok              {m}")


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("file", nargs="?", help="Path to a text file with one title per line")
    p.add_argument("--title", help="Single title string to lint")
    p.add_argument("--thumb", help="Thumbnail text paired with the title")
    p.add_argument("--json", action="store_true", dest="as_json", help="Emit JSON")
    p.add_argument("-h", "--help", action="store_true", help="Show help")
    return p


def main(argv=None):
    parser = build_parser()
    args, unknown = parser.parse_known_args(argv)
    if args.help or unknown:
        print(__doc__)
        sys.exit(0 if args.help else 1)

    if args.title:
        rows = [check(args.title, args.thumb)]
    elif args.file and os.path.exists(args.file):
        with open(args.file, encoding="utf-8") as fh:
            rows = [check(line, args.thumb) for line in fh.read().splitlines() if line.strip()]
    else:
        print(__doc__)
        sys.exit(1)

    rows.sort(key=lambda r: -r["score"])
    if args.as_json:
        print(json.dumps(rows, indent=1, ensure_ascii=False))
        return
    for r in rows:
        show(r)
    print()


if __name__ == "__main__":
    main()