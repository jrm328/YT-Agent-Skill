#!/usr/bin/env python3
"""memory.py - local channel performance log so past CTR & retention inform future hooks/titles.

    python3 tools/memory.py log --title "Why 90% of Home Backups Fail" --thumb "CHECK YOUR DRIVE" \
        --hook "90% of home backups fail the day you restore them." --ctr 7.4 --ret30 68.5 --views 42000
    python3 tools/memory.py recommend --format long
    python3 tools/memory.py list --json

Stores data locally in history.json inside your resolved skill home ($YT_SKILL_HOME, ./.youtube,
~/.config/yt-agent-skill, or ~/.claude/youtube). Auto-classifies hook and title formulas against
skills/yt-script/hooks.json when --formula is omitted.
"""
import argparse, datetime, json, os, statistics, sys

HERE = os.path.dirname(os.path.realpath(__file__))
REPO_ROOT = os.path.dirname(HERE)
for p in (HERE, os.path.join(REPO_ROOT, "skills", "yt-script")):
    if p not in sys.path:
        sys.path.insert(0, p)

import config as skill_config  # noqa: E402
import hookscore  # noqa: E402


def load_history(home=None):
    paths = skill_config.get_paths(explicit_home=home)
    if not os.path.isfile(paths["history"]):
        return {"version": "1.0", "videos": []}, paths["history"]
    with open(paths["history"], encoding="utf-8") as fh:
        data = json.load(fh)
    if isinstance(data, list):
        data = {"version": "1.0", "videos": data}
    data.setdefault("videos", [])
    return data, paths["history"]


def save_history(data, history_path):
    os.makedirs(os.path.dirname(os.path.abspath(history_path)), exist_ok=True)
    with open(history_path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
        fh.write("\n")


def _score_hook_verdict(hook_text, fmt):
    target_fmt = fmt if fmt in ("short", "long", "essay") else "long"
    _, verdict, _, _ = hookscore.score(hook_text, fmt=target_fmt)
    return verdict


def upsert_entry(data, entry):
    videos = data.setdefault("videos", [])
    vid = entry.get("video_id")
    title = (entry.get("title") or "").strip().lower()
    for existing in videos:
        same_id = vid and existing.get("video_id") == vid
        same_title = not vid and title and (existing.get("title") or "").strip().lower() == title
        if same_id or same_title:
            has_new_hook = bool(entry.get("hook"))
            for k, v in entry.items():
                if k == "title_formula" and not entry.get("title"):
                    continue
                if v is not None and v != "":
                    existing[k] = v
            # If no hook has ever been recorded and formula wasn't explicitly set, sync formula to updated title
            if not existing.get("hook") and not entry.get("formula") and entry.get("title_formula"):
                existing["formula"] = entry["title_formula"]
            # Re-score hook verdict against existing format if hook changed without an explicit --format
            if has_new_hook and not entry.get("format"):
                existing["hook_verdict"] = _score_hook_verdict(existing["hook"], existing.get("format"))
            return existing, False

    entry["published_at"] = entry.get("published_at") or datetime.date.today().isoformat()
    entry["format"] = entry.get("format") or "long"
    entry["formula"] = entry.get("formula") or entry.get("title_formula") or "Unclassified"
    videos.append(entry)
    return entry, True


def build_entry(title, thumb=None, hook=None, fmt=None, formula=None, video_id=None,
                ctr=None, ret30=None, avd_pct=None, views=None, notes=None, published_at=None):
    clean_hook = (hook or "").strip()
    title_formula, _ = hookscore.classify(title or "")
    resolved_formula = formula
    if not resolved_formula and clean_hook:
        resolved_formula, _ = hookscore.classify(clean_hook)

    hook_verdict = _score_hook_verdict(clean_hook, fmt or "long") if clean_hook else None

    return {
        "video_id": video_id or "",
        "published_at": published_at,
        "format": fmt,
        "title": (title or "").strip(),
        "thumb": (thumb or "").strip(),
        "hook": clean_hook,
        "formula": resolved_formula,
        "title_formula": title_formula,
        "hook_verdict": hook_verdict,
        "ctr": round(float(ctr), 2) if ctr is not None else None,
        "retention_30s": round(float(ret30), 2) if ret30 is not None else None,
        "avd_pct": round(float(avd_pct), 2) if avd_pct is not None else None,
        "views": int(views) if views is not None else None,
        "notes": (notes or "").strip(),
    }


def summarize_performance(videos, fmt_filter="all"):
    rows = [v for v in videos if fmt_filter == "all" or v.get("format") == fmt_filter]
    ctrs = [v["ctr"] for v in rows if v.get("ctr") is not None]
    rets = [v["retention_30s"] for v in rows if v.get("retention_30s") is not None]
    views = [v["views"] for v in rows if v.get("views") is not None]

    baseline = {
        "count": len(rows),
        "median_ctr": round(statistics.median(ctrs), 2) if ctrs else None,
        "median_retention_30s": round(statistics.median(rets), 2) if rets else None,
        "median_views": int(statistics.median(views)) if views else None,
    }

    by_formula = {}
    for v in rows:
        f = v.get("formula") or "Unclassified"
        by_formula.setdefault(f, []).append(v)

    formula_stats = []
    for f, items in by_formula.items():
        f_ctrs = [x["ctr"] for x in items if x.get("ctr") is not None]
        f_rets = [x["retention_30s"] for x in items if x.get("retention_30s") is not None]
        f_views = [x["views"] for x in items if x.get("views") is not None]
        avg_ctr = round(sum(f_ctrs) / len(f_ctrs), 2) if f_ctrs else None
        avg_ret = round(sum(f_rets) / len(f_rets), 2) if f_rets else None
        med_v = int(statistics.median(f_views)) if f_views else None

        # Composite rank key: weight 30s retention + CTR + view multiple against baseline
        score = 0.0
        if avg_ret is not None:
            score += avg_ret * 0.6
        if avg_ctr is not None:
            score += avg_ctr * 4.0
        if med_v and baseline["median_views"]:
            score += (med_v / baseline["median_views"]) * 10.0

        formula_stats.append({
            "formula": f,
            "uses": len(items),
            "avg_ctr": avg_ctr,
            "avg_retention_30s": avg_ret,
            "median_views": med_v,
            "rank_score": round(score, 2),
        })

    formula_stats.sort(key=lambda r: (-r["rank_score"], -r["uses"]))
    return {"format": fmt_filter, "baseline": baseline, "formulas": formula_stats}


def build_parser():
    p = argparse.ArgumentParser(description="Manage local channel performance memory (history.json).")
    p.add_argument("--home", help="Override skill home directory")
    sub = p.add_subparsers(dest="cmd")

    p_log = sub.add_parser("log", help="Record or update a video's packaging, hook, and analytics")
    p_log.add_argument("--title", required=True)
    p_log.add_argument("--thumb")
    p_log.add_argument("--hook")
    p_log.add_argument("--id", dest="video_id", help="Optional YouTube video ID")
    p_log.add_argument("--date", dest="published_at", help="YYYY-MM-DD")
    p_log.add_argument("--format", choices=["short", "long", "essay"], default=None)
    p_log.add_argument("--formula", help="Override auto-detected hook formula")
    p_log.add_argument("--ctr", type=float, help="Impressions click-through rate (e.g. 6.8)")
    p_log.add_argument("--ret30", type=float, help="Percentage still watching at 0:30 (e.g. 64.0)")
    p_log.add_argument("--avd", type=float, dest="avd_pct", help="Average percentage viewed")
    p_log.add_argument("--views", type=int)
    p_log.add_argument("--notes")
    p_log.add_argument("--json", action="store_true", dest="as_json")

    p_rec = sub.add_parser("recommend", help="Summarize your historical baselines and top-performing formulas")
    p_rec.add_argument("--format", choices=["all", "short", "long", "essay"], default="all")
    p_rec.add_argument("--json", action="store_true", dest="as_json")

    p_list = sub.add_parser("list", help="List logged videos")
    p_list.add_argument("--limit", type=int, default=15)
    p_list.add_argument("--json", action="store_true", dest="as_json")
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        print(__doc__)
        sys.exit(1)

    data, history_path = load_history(home=args.home)

    if args.cmd == "log":
        entry = build_entry(
            title=args.title,
            thumb=args.thumb,
            hook=args.hook,
            fmt=args.format,
            formula=args.formula,
            video_id=args.video_id,
            ctr=args.ctr,
            ret30=args.ret30,
            avd_pct=args.avd_pct,
            views=args.views,
            notes=args.notes,
            published_at=args.published_at,
        )
        saved, created = upsert_entry(data, entry)
        save_history(data, history_path)
        if args.as_json:
            print(json.dumps({"action": "created" if created else "updated", "path": history_path, "entry": saved}, indent=1))
            return
        verb = "logged" if created else "updated"
        print(f"\n  {verb} '{saved['title']}' ({saved['formula']}) -> {history_path}\n")

    elif args.cmd == "list":
        rows = list(reversed(data.get("videos", [])))[: args.limit]
        if args.as_json:
            print(json.dumps(rows, indent=1, ensure_ascii=False))
            return
        print(f"\n  {len(data.get('videos', []))} logged video(s) in {history_path}\n")
        for r in rows:
            ctr_s = f"CTR {r['ctr']:.1f}%" if r.get("ctr") is not None else "CTR --"
            ret_s = f"30s {r['retention_30s']:.1f}%" if r.get("retention_30s") is not None else "30s --"
            v_s = f"{r['views']:,} views" if r.get("views") is not None else "-- views"
            print(f"    [{r.get('format','long'):<5}] {ctr_s:<10} {ret_s:<10} {v_s:>12}   {r['title'][:46]}  ({r.get('formula')})")
        print()

    elif args.cmd == "recommend":
        report = summarize_performance(data.get("videos", []), fmt_filter=args.format)
        if args.as_json:
            print(json.dumps(report, indent=1, ensure_ascii=False))
            return
        b = report["baseline"]
        print(f"\n  Channel memory ({b['count']} videos, format={args.format}) — {history_path}")
        if b["count"] == 0:
            print("  No videos logged yet. Run `python3 tools/memory.py log --title ...` after publishing.\n")
            return
        print(f"  Baselines: median CTR {b['median_ctr'] or '--'}% | median 30s retention {b['median_retention_30s'] or '--'}% | median views {b['median_views'] or '--'}\n")
        print("  Formulas ranked by your audience response:")
        for f in report["formulas"]:
            c_s = f"{f['avg_ctr']:.1f}% CTR" if f["avg_ctr"] is not None else "-- CTR"
            r_s = f"{f['avg_retention_30s']:.1f}% @30s" if f["avg_retention_30s"] is not None else "-- @30s"
            v_s = f"{f['median_views']:,} med views" if f["median_views"] is not None else "-- views"
            print(f"    {f['uses']:2d}x  {f['formula']:<22} {c_s:<11}  {r_s:<12}  {v_s}")
        print()


if __name__ == "__main__":
    main()