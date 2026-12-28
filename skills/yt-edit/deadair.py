#!/usr/bin/env python3
"""deadair.py - an edit decision list from a timestamped transcript (+ optional media cross-check).

    python3 skills/yt-edit/deadair.py transcript.srt
    python3 skills/yt-edit/deadair.py transcript.srt --floor 0.35 --json
    python3 skills/yt-edit/deadair.py transcript.vtt --media raw_cut.mp4 --noise -35 --scene 0.28

Finds three things to cut and one thing to protect when --media is supplied:
  DEAD    gaps between spoken cues longer than the floor (confirmed silent/static if --media given)
  FILLER  cues that are only filler ("um", "so yeah", "basically")
  REPEAT  a sentence restarted - the second take of the same opening
  HOLD    (with --media) speech gaps kept because audio was active or a visual B-roll cut occurred

WHAT IT DOES NOT DO. It does not cut the file. It prints an EDL, the total it would remove, and the
runtime you would land on, and you apply it in whatever editor you use. Nothing here mutates media.
"""
import argparse, json, os, re, shutil, subprocess, sys, unicodedata

FILLER_ONLY = re.compile(
    r"^[\s,.\-?!…]*((um+|uh+|er+|ah+|hmm+|so|okay|ok|right|yeah|yep|like|anyway|basically|"
    r"actually|literally|you know|i mean|let me see|hold on)[\s,.\-?!…]*)+$",
    re.I,
)
_TS_LINE = re.compile(r"^\s*(\d[\d:.,]*)\s*-->\s*(\d[\d:.,]*)")
_VTT_TAGS = re.compile(r"<[^>]+>")
_WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)

_SILENCE_START_RE = re.compile(r"silence_start:\s*([0-9.]+)")
_SILENCE_END_RE = re.compile(r"silence_end:\s*([0-9.]+)")
_PTS_TIME_RE = re.compile(r"pts_time:([0-9.]+)")
_SCDET_TIME_RE = re.compile(r"lavfi\.scd\.time:\s*([0-9.]+)")

AUDIO_ONLY_EXTS = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus"}


def require_ffmpeg(binary="ffmpeg"):
    path = shutil.which(binary)
    if path:
        return path
    for candidate in ("/opt/homebrew/bin/ffmpeg", "/usr/local/bin/ffmpeg", os.path.expanduser("~/.local/bin/ffmpeg")):
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate
    raise RuntimeError(
        "ffmpeg was not found on PATH. Install it with `brew install ffmpeg` to use --media, "
        "or run deadair.py without --media for transcript-only analysis."
    )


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


def parse_ffmpeg_signals(stderr_text, fallback_end=None):
    """Extract (silences, scene_cuts) from ffmpeg silencedetect + showinfo/scdet log output."""
    silences = []
    cur_start = None
    scene_cuts = []

    for line in (stderr_text or "").splitlines():
        ms = _SILENCE_START_RE.search(line)
        if ms:
            cur_start = float(ms.group(1))
            continue
        me = _SILENCE_END_RE.search(line)
        if me:
            end_t = float(me.group(1))
            start_t = cur_start if cur_start is not None else 0.0
            if end_t > start_t:
                silences.append((start_t, end_t))
            cur_start = None
            continue
        if "Parsed_showinfo" in line or "pts_time:" in line:
            mp = _PTS_TIME_RE.search(line)
            if mp:
                scene_cuts.append(float(mp.group(1)))
                continue
        msc = _SCDET_TIME_RE.search(line)
        if msc:
            scene_cuts.append(float(msc.group(1)))

    if cur_start is not None and fallback_end is not None and fallback_end > cur_start:
        silences.append((cur_start, float(fallback_end)))

    return {"silences": silences, "scene_cuts": sorted(set(scene_cuts))}


def probe_media_signals(media_path, floor=0.45, noise_db=-35.0, scene_thresh=0.28,
                        fallback_end=None, runner=subprocess.run):
    ffmpeg = require_ffmpeg()
    ext = os.path.splitext(media_path)[1].lower()
    min_sil = max(0.15, round(floor * 0.7, 2))
    af = f"silencedetect=noise={noise_db}dB:d={min_sil}"

    cmd = [ffmpeg, "-hide_banner", "-nostats", "-i", media_path, "-af", af]
    if ext in AUDIO_ONLY_EXTS:
        cmd.extend(["-vn"])
    else:
        vf = f"select='gt(scene,{scene_thresh})',showinfo"
        cmd.extend(["-vf", vf, "-fps_mode", "vfr"])
    cmd.extend(["-f", "null", "-"])

    proc = runner(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 and not (proc.stderr or "").strip():
        raise RuntimeError(f"ffmpeg probe failed on {media_path}")
    return parse_ffmpeg_signals(proc.stderr, fallback_end=fallback_end)


def interval_overlap(a0, a1, intervals):
    total = 0.0
    for b0, b1 in intervals:
        lo, hi = max(a0, b0), min(a1, b1)
        if hi > lo:
            total += hi - lo
    return total


def analyze_cues(cues, floor=0.45, media_signals=None):
    dur = max(c[1] for c in cues) if cues else 0.0
    cuts = []
    holds = []
    seen_repeats = set()

    silences = (media_signals or {}).get("silences") or []
    scene_cuts = (media_signals or {}).get("scene_cuts") or []

    for i, (s, e, t) in enumerate(cues):
        is_filler = bool(FILLER_ONLY.match(t))
        if is_filler:
            cuts.append({"kind": "FILLER", "start": round(s, 3), "end": round(e, 3), "why": t.strip()[:48]})
        if i:
            prev_end = cues[i - 1][1]
            gap = s - prev_end
            if gap > floor:
                keep = floor / 2.0
                c_start = round(prev_end + keep, 3)
                c_end = round(s - keep, 3)
                if c_end > c_start:
                    if media_signals is not None:
                        sil_overlap = interval_overlap(c_start, c_end, silences)
                        sil_ratio = sil_overlap / (c_end - c_start)
                        cuts_in_gap = [ts for ts in scene_cuts if prev_end <= ts <= s]

                        # Protect gap if audio is predominantly active (<55% silent) or a visual B-roll cut occurs
                        if sil_ratio < 0.55 or cuts_in_gap:
                            reasons = []
                            if sil_ratio < 0.55:
                                reasons.append(f"active audio ({int((1.0 - sil_ratio) * 100)}% non-silent)")
                            if cuts_in_gap:
                                reasons.append(f"{len(cuts_in_gap)} scene cut(s)")
                            holds.append({
                                "kind": "HOLD",
                                "start": c_start,
                                "end": c_end,
                                "why": f"{gap:.2f}s speech pause kept: {', '.join(reasons)}",
                            })
                        else:
                            cuts.append({
                                "kind": "DEAD",
                                "start": c_start,
                                "end": c_end,
                                "why": f"{gap:.2f}s confirmed silent/static gap",
                            })
                    else:
                        cuts.append({
                            "kind": "DEAD",
                            "start": c_start,
                            "end": c_end,
                            "why": f"{gap:.2f}s gap",
                        })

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
    holds.sort(key=lambda h: (h["start"], h["end"]))
    removed = merge_intervals(cuts)
    out = {
        "duration": dur,
        "cuts": cuts,
        "holds": holds,
        "removed": round(removed, 3),
        "out": round(max(0.0, dur - removed), 3),
        "media_checked": media_signals is not None,
    }
    return out


def build_parser():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument("transcript", nargs="?")
    p.add_argument("--floor", type=float, default=0.45, help="Minimum gap in seconds (default: 0.45)")
    p.add_argument("--media", help="Optional video/audio file to cross-check silence and B-roll scene cuts via ffmpeg")
    p.add_argument("--noise", type=float, default=-35.0, help="ffmpeg silence threshold in dB (default: -35.0)")
    p.add_argument("--scene", type=float, default=0.28, help="ffmpeg scene-change threshold 0..1 (default: 0.28)")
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

    media_signals = None
    if args.media:
        if not os.path.exists(args.media):
            print(f"error: media file not found: {args.media}", file=sys.stderr)
            sys.exit(1)
        try:
            dur_hint = max(c[1] for c in cues)
            media_signals = probe_media_signals(
                args.media,
                floor=args.floor,
                noise_db=args.noise,
                scene_thresh=args.scene,
                fallback_end=dur_hint,
            )
        except RuntimeError as exc:
            print(f"error: {exc}", file=sys.stderr)
            sys.exit(1)

    res = analyze_cues(cues, floor=args.floor, media_signals=media_signals)
    if args.as_json:
        payload = {"source": args.transcript, "media": args.media, **res}
        print(json.dumps(payload, indent=1, ensure_ascii=False))
        return

    dur, cuts, holds, removed, out_dur = res["duration"], res["cuts"], res["holds"], res["removed"], res["out"]
    pct = (removed / dur * 100.0) if dur > 0 else 0.0
    mode = f" + media ({args.media})" if args.media else ""
    print(f"\n  {args.transcript}{mode}   {dur:.2f}s in, {len(cues)} cues, dead-air floor {args.floor}s\n")
    for c in cuts:
        span = c["end"] - c["start"]
        print(f"    {c['kind']:<7} {c['start']:8.2f} -> {c['end']:8.2f}   {span:5.2f}s   {c['why']}")
    if holds:
        print("\n  PROTECTED MOMENTS (not counted as cuts)")
        for h in holds:
            span = h["end"] - h["start"]
            print(f"    {h['kind']:<7} {h['start']:8.2f} -> {h['end']:8.2f}   {span:5.2f}s   {h['why']}")
    print(f"\n  {len(cuts)} cuts, {removed:.2f}s removed, {out_dur:.2f}s out ({pct:.1f}% shorter)\n")


if __name__ == "__main__":
    main()