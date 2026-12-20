"""Stage functions. The LLM step is done by the calling agent (OpenClaw cron session):

  collect  -> writes data/batches/<week>/batch_NN.input.json (+ yt_gaps.input.json)
  [agent]  -> writes batch_NN.output.json (+ yt_gaps.output.json) per references/extract-contract.md
  verify   -> checks outputs; writes retry_01.input.json once if needed
  [agent]  -> writes retry_01.output.json (optional)
  report   -> verified + DLQ + themes + report.md + summary.txt, commits cross-week state
"""

from __future__ import annotations

import re
from itertools import zip_longest
from pathlib import Path

from . import community as K
from . import fetchers as F
from .common import (Http, Paths, read_json, read_jsonl, utcnow, write_json, write_jsonl)
from .prefilter import classify, compile_filters, run_prefilter, wtp_regexes
from .report import render_report, render_summary
from .report_html import render_html
from .state import (Seen, active_theme_hints, breaker, commit_pages, load_history, log_dlq,
                    read_feedback, save_history, theme_strength, update_themes)
from .verify import verify_gaps, verify_outputs

TEXT_LIMIT = 1500
QUESTION = re.compile(r"\?|？|(어떻게|없나요|있나요|되나요|추천|알려주|궁금|how do|is there|any (app|tool))", re.I)


def batch_dir(paths: Paths) -> Path:
    d = paths.data / "batches" / paths.week
    d.mkdir(parents=True, exist_ok=True)
    return d


def _manifest_path(paths: Paths) -> Path:
    return batch_dir(paths) / "manifest.json"


def load_manifest(paths: Paths) -> dict:
    m = read_json(_manifest_path(paths), None)
    if m is None:
        raise SystemExit(f"no manifest for {paths.week}: run `collect` first")
    return m


def _agent_item(it: dict) -> dict:
    return {"source_id": it["source_id"], "source": it["source"], "kind": it["kind"],
            "lang": it["lang"], "title": it["title"][:300], "text": it["text"][:TEXT_LIMIT],
            "filter_groups": it["filter"]["groups"]}


# ---------------------------------------------------------------- collect


def collect(cfg: dict, paths: Paths, cluster: str) -> dict:
    rt = cfg.get("runtime", {})
    c = cfg["clusters"][cluster]
    http = Http(delay_sec=rt.get("request_delay_sec", 2.5))
    per_cap = rt.get("max_raw_items_per_source", 120)
    hashes = read_json(paths.state / "page_hashes.json", {})
    quota: dict = {}
    results: list[F.FetchResult] = []
    if c.get("reddit"):
        results.append(F.fetch_reddit(c["reddit"], http, per_cap, c.get("reddit_backend", "auto")))
    if c.get("hacker_news"):
        results.append(F.fetch_hn(c["hacker_news"], http, per_cap))
    if c.get("app_store_reviews"):
        results.append(F.fetch_app_store(c["app_store_reviews"], http, per_cap,
                                         paths.state / "app_ids.json"))
    for feed in c.get("feeds", []):
        results.append(F.fetch_feed(feed, http, per_cap))
    if c.get("communities"):
        robots = K.Robots(http)
        for comm in c["communities"]:
            results.append(K.fetch_community(comm, http, per_cap, robots))
    if c.get("competitor_diffs"):
        results.append(F.fetch_competitors(c["competitor_diffs"], http, paths.pages, hashes))
    if c.get("youtube", {}).get("enabled"):
        results.append(F.fetch_youtube(c["youtube"], http, quota))

    seen = Seen(paths)
    filters = compile_filters(cfg)
    over_source = 0
    raw, pending, errors, videos = [], {}, {}, []
    per_source_raw: dict[str, int] = {}
    fresh_by_source: list[list[dict]] = []
    uniq: set[str] = set()
    dup = 0
    for r in results:
        per_source_raw[r.source] = len(r.items)
        if r.errors:
            errors[r.source] = r.errors
        for k, v in r.pending_state.items():
            pending.setdefault(k, {}).update(v)
        videos += r.youtube_videos
        bucket = []
        for it in r.items:
            raw.append(it)
            if seen.is_seen(it) or it["source_id"] in uniq or it["content_hash"] in uniq:
                dup += 1
                continue
            uniq |= {it["source_id"], it["content_hash"]}
            bucket.append(it)
        # signal-bearing items first (stable), then the per-source cap: a large source such as
        # reddit keeps its matching posts instead of whatever came first
        bucket.sort(key=lambda it: classify(it, filters)[0] != "pass")
        over_source += max(0, len(bucket) - per_cap)
        fresh_by_source.append(bucket[:per_cap])
    # round-robin across sources so one large source cannot starve the others at the cap
    max_raw = rt.get("max_raw_items_per_run", 300)
    fresh = [it for group in zip_longest(*fresh_by_source) for it in group if it is not None]
    over_raw = max(0, len(fresh) - max_raw) + over_source
    fresh = fresh[:max_raw]

    queue, fstats = run_prefilter(fresh, filters, rt.get("max_llm_items_per_run", 80),
                                  rt.get("audit_sample_rate", 0.05), seed=paths.week)
    page_diffs = [it for it in queue if it["kind"] == "page_diff"]
    agent_queue = [it for it in queue if it["kind"] != "page_diff"]

    write_jsonl(paths.week_file("raw"), raw)
    write_jsonl(paths.week_file("filtered"), fresh)  # every fresh item with its filter decision
    bd = batch_dir(paths)
    for old in bd.glob("*.json"):
        if old.name != "manifest.json":
            old.unlink()
    size = rt.get("batch_size", 12)
    hints = active_theme_hints(paths)
    batches = []
    for n, i in enumerate(range(0, len(agent_queue), size), start=1):
        bid = f"batch_{n:02d}"
        write_json(bd / f"{bid}.input.json", {
            "batch_id": bid, "week": paths.week, "contract": "references/extract-contract.md",
            "output_file": f"{bid}.output.json", "theme_hints": hints,
            "items": [_agent_item(it) for it in agent_queue[i:i + size]]})
        batches.append(bid)

    gap_task = None
    if videos:
        comments = [it for it in raw if it["kind"] == "video_comment"]
        queries = []
        for q in dict.fromkeys(v["query"] for v in videos):
            qs = [c for c in comments if c["meta"].get("query") == q and QUESTION.search(c["text"])]
            queries.append({
                "query": q,
                "videos": [{"title": v["title"], "transcript_available": bool(v["transcript_full"])}
                           for v in videos if v["query"] == q],
                "question_comments": [{"source_id": c["source_id"], "text": c["text"][:500],
                                       "likes": c["score"]} for c in qs[:40]]})
        write_json(bd / "yt_gaps.input.json", {
            "week": paths.week, "contract": "references/extract-contract.md#youtube-gaps",
            "output_file": "yt_gaps.output.json", "queries": queries})
        gap_task = "yt_gaps"
        write_json(paths.data / "raw" / f"{paths.week}.youtube.json", videos)

    manifest = {
        "week": paths.week, "cluster": cluster, "collected_at": utcnow().isoformat(timespec="seconds"),
        "stage": "collected", "http_requests": http.requests, "youtube_quota_units": quota.get("units", 0),
        "counts": {"raw": len(raw), "duplicate": dup, "over_raw_cap": over_raw, "fresh": len(fresh),
                   "filter": fstats, "page_diffs": len(page_diffs), "agent_items": len(agent_queue),
                   "youtube_videos": len(videos)},
        "per_source_raw": per_source_raw, "errors": errors, "pending_state": pending,
        "batches": batches, "gap_task": gap_task, "retry_round": 0,
        "page_diff_ids": [it["source_id"] for it in page_diffs],
    }
    write_json(_manifest_path(paths), manifest)
    return manifest


# ---------------------------------------------------------------- verify


def _items_by_id(paths: Paths) -> dict[str, dict]:
    return {it["source_id"]: it for it in read_jsonl(paths.week_file("filtered"))}


def _read_output(path: Path) -> tuple[list | None, str | None]:
    if not path.exists():
        return None, "output_file_missing"
    try:
        data = read_json(path, None)
    except ValueError as e:
        return None, f"output_not_json: {e}"
    items = data.get("items") if isinstance(data, dict) else data
    if not isinstance(items, list):
        return None, "output_items_not_list"
    return items, None


def verify(cfg: dict, paths: Paths) -> dict:
    m = load_manifest(paths)
    bd = batch_dir(paths)
    by_id = _items_by_id(paths)
    wtp = wtp_regexes(compile_filters(cfg))
    verified, irrelevant, dlq, retry_ids = [], [], [], []
    has_retry = (bd / "retry_01.input.json").exists()
    files = [(b, False) for b in m["batches"]] + ([("retry_01", True)] if has_retry else [])
    retried_ok: set[str] = set()
    pending_retry: dict[str, dict] = {}

    for bid, is_retry in files:
        inp = read_json(bd / f"{bid}.input.json", {})
        inputs = {x["source_id"]: by_id[x["source_id"]] for x in inp.get("items", [])}
        outputs, err = _read_output(bd / f"{bid}.output.json")
        if outputs is None:
            res = {"verified": [], "irrelevant": [], "failed": [], "missing_ids": sorted(inputs)}
            reason = err
        else:
            res = verify_outputs(outputs, inputs, wtp)
            reason = "missing_output_row"
        verified += res["verified"]
        irrelevant += res["irrelevant"]
        bad = [(f["output"].get("source_id"), f["reasons"], f["output"]) for f in res["failed"]
               if isinstance(f["output"], dict) and f["output"].get("source_id") in inputs]
        bad += [(sid, [reason], None) for sid in res["missing_ids"]]
        unknown = [f for f in res["failed"]
                   if not (isinstance(f["output"], dict) and f["output"].get("source_id") in inputs)]
        for f in unknown:  # fabricated / foreign ids never get a retry
            dlq.append({"batch": bid, "stage": "final", "reasons": f["reasons"], "output": f["output"]})
        if is_retry:
            retried_ok |= {v["source_id"] for v in res["verified"]} | {i["source_id"] for i in res["irrelevant"]}
            for sid, reasons, out in bad:
                dlq.append({"batch": bid, "stage": "final", "source_id": sid, "reasons": reasons, "output": out})
        else:
            for sid, reasons, out in bad:
                pending_retry[sid] = {"batch": bid, "source_id": sid, "reasons": reasons, "output": out}
                retry_ids.append(sid)

    # an id can be answered twice (batch file written late + retry): keep one result per id
    accepted: set[str] = set()
    verified = [v for v in verified if not (v["source_id"] in accepted or accepted.add(v["source_id"]))]
    irrelevant = [i for i in irrelevant if not (i["source_id"] in accepted or accepted.add(i["source_id"]))]
    dlq = [d for d in dlq if d.get("source_id") not in accepted]
    retried_ok |= accepted
    # first-round failures that the retry fixed are no longer failures
    first_fail = [r for sid, r in pending_retry.items() if sid not in retried_ok]
    if has_retry:
        status = "done"  # the retry batch re-asked every first-round failure; its result is final
    elif retry_ids and m["retry_round"] == 0:
        write_json(bd / "retry_01.input.json", {
            "batch_id": "retry_01", "week": paths.week, "contract": "references/extract-contract.md",
            "output_file": "retry_01.output.json", "theme_hints": active_theme_hints(paths),
            "previous_errors": {sid: pending_retry[sid]["reasons"] for sid in retry_ids},
            "items": [_agent_item(by_id[sid]) for sid in retry_ids]})
        m["retry_round"] = 1
        status = "retry_pending"
        dlq += [{**r, "stage": "first_try"} for r in first_fail]
    else:
        dlq += [{**r, "stage": "first_try"} for r in first_fail]
        status = "done"

    gaps = {"verified": [], "failed": [], "unverifiable": []}
    if m.get("gap_task"):
        g_out, g_err = _read_output(bd / "yt_gaps.output.json")
        videos = read_json(paths.data / "raw" / f"{paths.week}.youtube.json", [])
        comments = {it["source_id"]: it for it in read_jsonl(paths.week_file("raw"))
                    if it["kind"] == "video_comment"}
        if g_out is None:
            gaps["failed"].append({"gap": None, "reasons": [g_err]})
        else:
            gaps = verify_gaps(g_out, videos, comments)

    # dedupe: a retried id may appear in both first-round failure and retry success
    final_ok = {v["source_id"]: v for v in verified}
    dlq = [d for d in dlq if d.get("source_id") not in final_ok]
    write_jsonl(paths.week_file("verified"), final_ok.values())
    log_dlq(paths, dlq + [{"stage": "gap", **g} for g in gaps["failed"]])
    m["verify"] = {"status": status, "verified": len(final_ok), "irrelevant": len(irrelevant),
                   "dlq": len(dlq), "retry_ids": len(retry_ids),
                   "audit_relevant": sum(1 for i in final_ok.values() if i["audit_sample"]),
                   "gaps_verified": len(gaps["verified"]), "gaps_failed": len(gaps["failed"]),
                   "gaps_unverifiable": len(gaps["unverifiable"])}
    m["stage"] = "verified" if status == "done" else "retry_pending"
    write_json(_manifest_path(paths), m)
    write_json(bd / "gaps.verified.json", gaps)
    return m


# ---------------------------------------------------------------- report


def report(cfg: dict, paths: Paths, prev_report: Path | None) -> dict:
    m = load_manifest(paths)
    if m["stage"] == "collected":
        m = verify(cfg, paths)
    if m["stage"] == "retry_pending":
        # agent did not answer the retry: finalize with first-round failures in DLQ
        bd = batch_dir(paths)
        if not (bd / "retry_01.output.json").exists():
            write_json(bd / "retry_01.output.json", {"items": [], "note": "retry not answered"})
        m = verify(cfg, paths)
    bd = batch_dir(paths)
    verified = list(read_jsonl(paths.week_file("verified")))
    dlq = list(read_jsonl(paths.week_file("dlq")))
    gaps = read_json(bd / "gaps.verified.json", {"verified": [], "failed": [], "unverifiable": []})
    filtered = list(read_jsonl(paths.week_file("filtered")))
    by_id = {it["source_id"]: it for it in filtered}
    page_diffs = [by_id[s] for s in m.get("page_diff_ids", []) if s in by_id]
    videos = read_json(paths.data / "raw" / f"{paths.week}.youtube.json", [])

    agent_items = m["counts"]["agent_items"]
    v = m["verify"]
    failed_ids = {d["source_id"] for d in dlq if d.get("source_id")}
    fail_rate = (len(failed_ids) / agent_items) if agent_items else None
    reasons = breaker(paths, cfg, m["per_source_raw"], m["errors"], m["counts"]["raw"], fail_rate)
    status = "DEGRADED" if reasons else "OK"

    themes = update_themes(paths, verified)
    week_keys = {x["theme_key"] for x in verified}
    theme_rows = []
    for k, t in themes.items():
        if k not in week_keys:
            continue
        theme_rows.append({"theme_key": k, "label_ko": t["label_ko"], **theme_strength(t)})
    theme_rows.sort(key=lambda r: (r["weeks"], r["authors"], r["mentions"]), reverse=True)

    audit_n = m["counts"]["filter"].get("audit_sample", 0)
    ctx = {
        "week": paths.week, "cluster": m["cluster"], "status": status, "reasons": reasons,
        "counts": m["counts"], "verify": v, "fail_rate": fail_rate,
        "per_source_raw": m["per_source_raw"], "errors": m["errors"],
        "verified": verified, "dlq": dlq, "gaps": gaps, "page_diffs": page_diffs,
        "hook_min_views": (cfg["clusters"][m["cluster"]].get("youtube") or {}).get("hook_min_views", 10000),
        "videos": videos, "themes": theme_rows,
        "audit": {"sampled": audit_n, "relevant": v.get("audit_relevant", 0)},
        "feedback": read_feedback(prev_report) if prev_report else {},
        "youtube_quota_units": m.get("youtube_quota_units", 0),
        "generated_at": utcnow().isoformat(timespec="seconds"),
        "lang_share": _lang_share(verified),
    }
    paths.report.write_text(render_report(ctx), encoding="utf-8")
    paths.report_html.write_text(render_html(ctx, str(paths.report)), encoding="utf-8")
    summary = render_summary(ctx, paths.report)
    paths.summary.write_text(summary, encoding="utf-8")

    Seen(paths).commit(paths, filtered)
    commit_pages(paths, m.get("pending_state", {}))
    save_history(paths, {"week": paths.week, "status": status, "per_source_raw": m["per_source_raw"],
                         "counts": m["counts"], "verify": v, "fail_rate": fail_rate,
                         "finalized_at": ctx["generated_at"]})
    m["stage"] = "reported"
    m["status"] = status
    write_json(batch_dir(paths) / "manifest.json", m)
    write_json(paths.run_json, {k: ctx[k] for k in ("week", "status", "reasons", "counts", "verify",
                                                     "fail_rate", "per_source_raw", "errors",
                                                     "youtube_quota_units", "generated_at")})
    return {"status": status, "report": str(paths.report), "summary": summary}


def _lang_share(verified: list[dict]) -> dict:
    n = len(verified) or 1
    ko = sum(1 for x in verified if x["lang"] == "ko")
    return {"ko": round(ko / n, 2), "en": round(1 - ko / n, 2), "n": len(verified)}


def previous_week_report(paths: Paths) -> Path | None:
    hist = [r["week"] for r in load_history(paths) if r.get("week") != paths.week]
    return paths.reports / f"{hist[-1]}.md" if hist else None
