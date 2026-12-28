#!/usr/bin/env python3
"""chapters.py - YouTube chapters from a timestamped transcript.

    python3 chapters.py transcript.srt            # or .vtt / whisper .json
    python3 chapters.py transcript.srt --target 8 --json

Prints a description block you can paste straight under a video. YouTube's own rules, enforced here
rather than assumed: the list must start at 00:00, needs at least three entries, and each chapter
must be at least 10 seconds long. A block that breaks any of those silently does not become
chapters, which is why this checks instead of trusting.

Boundaries come from the gaps - the pauses you actually took between sections - scored by how long
the pause was and how much the vocabulary changes across it. It is a first draft you retitle, not a
summariser.
"""
import argparse, collections, json, os, re, sys, unicodedata

EDIT_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "yt-edit")
if EDIT_DIR not in sys.path:
    sys.path.insert(0, EDIT_DIR)
from deadair import load, parse_ts  # noqa: E402

STOP = set(
    "the a an of for to in on and or is are was were be been being with this that these those it its "
    "as at by from you your yours i me my we us our they them their he him his she her but so if then "
    "than there here what which who whom how when where why not no yes do does did done just really "
    "very like about into over out up down can could will would should shall may might must have has "
    "had get got getting make made making go going went gone one two three first second also some any "
    "more most other such only own same too each every all both few many much thing things way ways".split()
)

_CJK_SEQ = r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\uac00-\ud7af]{2,}"
_WORD_RE = re.compile(rf"{_CJK_SEQ}|[^\W_\d]+(?:'[^\W_\d]+)*", re.UNICODE)


def tokenize_keywords(text):
    normed = unicodedata.normalize("NFC", (text or "").lower())
    out = []
    for m in _WORD_RE.finditer(normed):
        w = m.group(0)
        if w in STOP:
            continue
        # Allow 2+ char CJK sequences or 3+ char alphabetic words (keeps 'api', 'sql', 'nas', 'llm')
        if len(w) >= 3 or re.match(_CJK_SEQ, w):
            out.append(w)
    return out


def keywords(text):
    return set(tokenize_keywords(text))


def mmss(t):
    t = max(0, int(t))
    h, m, s = t // 3600, (t % 3600) // 60, t % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def generate_chapters(cues, target=7, min_len=10.0):
    dur = max(c[1] for c in cues)
    cand = []
    for i in range(1, len(cues)):
        gap = max(0.0, cues[i][0] - cues[i - 1][1])
        before = " ".join(c[2] for c in cues[max(0, i - 12):i])
        after = " ".join(c[2] for c in cues[i:i + 12])
        kb, ka = keywords(before), keywords(after)
        shift = 1.0 - (len(kb & ka) / len(kb | ka)) if (kb | ka) else 0.0
        cand.append((gap * 1.6 + shift * 3.2, cues[i][0], i))

    cand.sort(reverse=True)
    picked = [0.0]
    for _, t, _ in cand:
        if len(picked) >= max(1, target):
            break
        if all(abs(t - p) >= min_len for p in picked) and (dur - t) >= min_len:
            picked.append(t)
    picked.sort()

    chapters = []
    for n, t in enumerate(picked):
        end = picked[n + 1] if n + 1 < len(picked) else dur + 0.001
        seg_text = " ".join(c[2] for c in cues if c[0] >= t and c[0] < end)
        counts = collections.Counter(tokenize_keywords(seg_text))
        top_words = [w for w, _ in counts.most_common(3)]
        title = " ".join(w.upper() if len(w) == 3 and w.isascii() else w.capitalize() for w in top_words) or "Section"
        actual_end = picked[n + 1] if n + 1 < len(picked) else dur
        chapters.append({
            "start": round(t, 2),
            "label": mmss(t),
            "draft_title": title,
            "seconds": round(actual_end - t, 2),
        })

    ok = (
        len(chapters) >= 3
        and chapters[0]["start"] == 0
        and all(c["seconds"] >= min_len for c in chapters)
    )
    return {"valid": ok, "chapters": chapters}


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("transcript", nargs="?")
    p.add_argument("--target", type=int, default=7)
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
    if len(cues) < 6:
        print("too few cues to chapter")
        sys.exit(1)

    res = generate_chapters(cues, target=args.target)
    if args.as_json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return

    print()
    for c in res["chapters"]:
        print(f"  {c['label']} {c['draft_title']}")
    status = "" if res["valid"] else "  -- INVALID: YouTube needs 3+, a 00:00 first entry and 10s minimum each"
    print(f"\n  {len(res['chapters'])} chapters{status}")
    print("  Retitle every line before pasting. These are the topic words, not your words.\n")


if __name__ == "__main__":
    main()