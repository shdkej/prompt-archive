"""Stage functions. The LLM step is done by the calling agent (OpenClaw cron session):

  collect  -> writes data/batches/<week>/batch_NN.input.json (+ yt_gaps.input.json)
  [agent]  -> writes batch_NN.output.json (+ yt_gaps.output.json) per references/extract-contract.md
  verify   -> checks outputs; writes retry_01.input.json once if needed
  [agent]  -> writes retry_01.output.json (optional)
  report   -> verified + DLQ + themes + report.md + summary.txt, commits cross-week state
"""

from __future__ import annotations

import re
from pathlib import Path

from . import community as K
from . import fetchers as F
from .common import (Http, Paths, read_json, read_jsonl, utcnow, write_json, write_jsonl)
from .prefilter import compile_filters, select_for_agent, wtp_regexes
from .report import render_report, render_summary
from .report_html import render_html
from .posts import judged_posts, render_posts, verdict_line
from .report_png import render_pdf, render_png
from .state import (Seen, active_theme_hints, breaker, commit_pages, load_history, log_dlq,
                    read_feedback, save_history, theme_strength, update_themes)
from .verify import theme_categories, verify_gaps, verify_outputs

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


def _topic(cluster_cfg: dict) -> dict:
    """Clusters with `topic_required` hand their description to the agent as a relevance rule."""
    return {"topic": cluster_cfg["description"]} if cluster_cfg.get("topic_required") else {}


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
        results.append(F.fetch_app_store(c["app_store_reviews"], http,
                                         c["app_store_reviews"].get("max_items", per_cap),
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
    raw, fresh, pending, errors, videos = [], [], {}, {}, []
    per_source_raw: dict[str, int] = {}
    uniq: set[str] = set()
    dup = 0
    for r in results:
        per_source_raw[r.source] = len(r.items)
        if r.errors:
            errors[r.source] = r.errors
        for k, v in r.pending_state.items():
            pending.setdefault(k, {}).update(v)
        videos += r.youtube_videos
        for it in r.items:
            raw.append(it)
            if seen.is_seen(it) or it["source_id"] in uniq or it["content_hash"] in uniq:
                dup += 1
                continue
            uniq |= {it["source_id"], it["content_hash"]}
            fresh.append(it)

    # every fresh item is classified; the agent budget is spread across strata (subreddit,
    # board, query) with a random panel, so the regexes rank instead of gate
    queue, fstats = select_for_agent(fresh, filters, rt.get("max_llm_items_per_run", 80),
                                     rt.get("random_sample_share", 0.3), seed=paths.week,
                                     reserved=c.get("reserved"))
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
    categories = theme_categories(c)
    batches = []
    for n, i in enumerate(range(0, len(agent_queue), size), start=1):
        bid = f"batch_{n:02d}"
        write_json(bd / f"{bid}.input.json", {
            "batch_id": bid, "week": paths.week, "contract": "references/extract-contract.md",
            "output_file": f"{bid}.output.json", "theme_hints": hints,
            "theme_categories": categories, **_topic(c),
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
        "counts": {"raw": len(raw), "duplicate": dup, "fresh": len(fresh),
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
            cats = {c["key"] for c in inp["theme_categories"]} if inp.get("theme_categories") else None
            res = verify_outputs(outputs, inputs, wtp, cats)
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
            "theme_categories": theme_categories(cfg["clusters"][m["cluster"]]),
            **_topic(cfg["clusters"][m["cluster"]]),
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
    # every id the agent answered validly: the base for relevance rates and the seen ledger
    answered = [{"source_id": v["source_id"], "relevant": True, "author_role": v["author_role"],
                 **{k: v[k] for k in ("source", "stratum", "sample", "regex_match")}}
                for v in final_ok.values()]
    answered += [{**i, "relevant": False} for i in irrelevant]
    write_jsonl(paths.week_file("extracted"), answered)
    log_dlq(paths, dlq + [{"stage": "gap", **g} for g in gaps["failed"]])
    m["verify"] = {"status": status, "verified": len(final_ok), "irrelevant": len(irrelevant),
                   "relevance_rate": round(len(final_ok) / len(answered), 3) if answered else None,
                   "dlq": len(dlq), "retry_ids": len(retry_ids),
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
    answered = list(read_jsonl(paths.week_file("extracted")))
    reasons = breaker(paths, cfg, m["per_source_raw"], m["errors"], m["counts"]["raw"], fail_rate,
                      relevance=(len(answered), v.get("relevance_rate")))
    status = "DEGRADED" if reasons else "OK"

    themes = update_themes(paths, verified)
    week_keys = {x["theme_key"] for x in verified}
    theme_rows = []
    for k, t in themes.items():
        if k not in week_keys:
            continue
        theme_rows.append({"theme_key": k, "label_ko": t["label_ko"], **theme_strength(t)})
    theme_rows.sort(key=lambda r: (r["weeks"], r["authors"], r["mentions"]), reverse=True)

    cats = theme_categories(cfg["clusters"][m["cluster"]])
    weeks = [r["week"] for r in load_history(paths) if r.get("week") != paths.week][-3:] + [paths.week]
    cat_rows = category_table(paths, cats, weeks)
    ctx = {
        "week": paths.week, "cluster": m["cluster"], "status": status, "reasons": reasons,
        "counts": m["counts"], "verify": v, "fail_rate": fail_rate,
        "per_source_raw": m["per_source_raw"], "errors": m["errors"],
        "verified": verified, "dlq": dlq, "gaps": gaps, "page_diffs": page_diffs,
        "hook_min_views": (cfg["clusters"][m["cluster"]].get("youtube") or {}).get("hook_min_views", 10000),
        "videos": videos, "themes": theme_rows,
        "panel": panel_stats(answered), "categories": cat_rows, "category_weeks": weeks,
        "feedback": read_feedback(prev_report) if prev_report else {},
        "youtube_quota_units": m.get("youtube_quota_units", 0),
        "generated_at": utcnow().isoformat(timespec="seconds"),
        "lang_share": _lang_share(verified),
    }
    paths.report.write_text(render_report(ctx), encoding="utf-8")
    paths.report_html.write_text(render_html(ctx, str(paths.report)), encoding="utf-8")
    png_ok, png_detail = render_png(paths.report_html, paths.report_png)
    pdf_ok, pdf_detail, posts = write_posts(paths, m)
    summary = render_summary(ctx, paths.report) + f"전체 글 {len(posts)}건: {verdict_line(posts)}\n"
    paths.summary.write_text(summary, encoding="utf-8")

    # only items with a final decision become "seen": rule drops, page diffs and agent answers.
    # DLQ rows and items outside this week's sample stay eligible for a later run.
    done = {a["source_id"] for a in answered}
    Seen(paths).commit(paths, [it for it in filtered
                               if it["source_id"] in done or it["kind"] == "page_diff"
                               or (it.get("filter") or {}).get("decision") in ("short", "noise", "deleted")])
    commit_pages(paths, m.get("pending_state", {}))
    save_history(paths, {"week": paths.week, "status": status, "per_source_raw": m["per_source_raw"],
                         "counts": m["counts"], "verify": v, "fail_rate": fail_rate,
                         "answered": len(answered), "relevance_rate": v.get("relevance_rate"),
                         "finalized_at": ctx["generated_at"]})
    m["stage"] = "reported"
    m["status"] = status
    write_json(batch_dir(paths) / "manifest.json", m)
    write_json(paths.run_json, {k: ctx[k] for k in ("week", "status", "reasons", "counts", "verify",
                                                     "fail_rate", "per_source_raw", "errors",
                                                     "youtube_quota_units", "generated_at")})
    return {"status": status, "report": str(paths.report), "summary": summary,
            "png": str(paths.report_png) if png_ok else None, "png_detail": png_detail,
            "posts_pdf": str(paths.posts_pdf) if pdf_ok else None, "posts_detail": pdf_detail}


def write_posts(paths: Paths, m: dict) -> tuple[bool, str, list[dict]]:
    """Write the full judged-post list (HTML + PDF). Touches no cross-week state."""
    posts = judged_posts(paths, m["batches"])
    paths.posts_html.write_text(render_posts(paths.week, m["cluster"], posts), encoding="utf-8")
    return (*render_pdf(paths.posts_html, paths.posts_pdf), posts)


STAR_AUTHORS = 3


def _next_action(r: dict) -> str:
    if r["demand_authors"] >= STAR_AUTHORS and r["solo_yes"] and r["wtp_explicit"]:
        act = "검증 착수: 작성자 인터뷰·랜딩 테스트"
    elif r["demand_authors"] >= STAR_AUTHORS and r["solo_yes"]:
        act = "지불 의사 확인: 지금 쓰는 돈·대안을 묻기"
    elif r["demand_authors"] >= STAR_AUTHORS:
        act = "1인 빌드 어려움: 좁은 틈새를 찾거나 보류"
    elif r["demand_authors"]:
        act = "관찰: 다음 주 반복되는지 보기"
    else:
        act = "수요 근거 없음: 공급 동향만"
    if r["supply"] > r["demand_mentions"]:
        act += " · 만드는 사람 글이 더 많음"
    return act


def category_table(paths: Paths, cats: list[dict], weeks: list[str]) -> list[dict]:
    """Cross-week counts per fixed theme category from the verified files of `weeks`.

    Demand counts only end users (and unclear authors); builders and vendors posting about
    their own product are counted apart as supply.
    """
    label = {c["key"]: c["label_ko"] for c in cats}
    rows: dict[str, dict] = {}
    for w in weeks:
        for x in read_jsonl(paths.data / "verified" / f"{w}.jsonl"):
            key = x.get("theme_category") or "other"
            key = key if key in label else "other"
            r = rows.setdefault(key, {"key": key, "label_ko": label[key], "weeks": set(), "authors": set(),
                                      "sources": set(), "demand_mentions": 0, "supply": 0,
                                      "wtp_explicit": 0, "solo_yes": 0, "this_week": 0})
            if x.get("author_role") in ("builder", "vendor"):
                r["supply"] += 1
                continue
            r["demand_mentions"] += 1
            r["weeks"].add(w)
            r["authors"].add(x.get("author_hash") or x["source_id"])
            r["sources"].add(x["source"].split("/")[0])
            r["wtp_explicit"] += x.get("wtp_level") == "explicit"
            r["solo_yes"] += x.get("buildable_by_solo") == "yes"
            r["this_week"] += w == paths.week
    out = []
    for r in rows.values():
        r = {**r, "weeks": len(r["weeks"]), "demand_authors": len(r["authors"]),
             "source_types": len(r["sources"])}
        del r["authors"], r["sources"]
        # "other" is a catch-all, not a theme: never starred, ranked last
        r["star"] = (r["key"] != "other" and r["demand_authors"] >= STAR_AUTHORS
                     and (r["source_types"] >= 2 or r["weeks"] >= 2))
        r["next_action"] = _next_action(r)
        out.append(r)
    out.sort(key=lambda r: (r["key"] != "other", r["star"], r["demand_authors"], r["wtp_explicit"],
                            r["solo_yes"], -r["supply"]), reverse=True)
    return out


def panel_stats(answered: list[dict]) -> dict:
    """Random-panel rates: share of real signal per source, and how much the regexes catch."""
    panel = [a for a in answered if a.get("sample") == "random"]
    by_src: dict[str, dict] = {}
    for a in panel:
        s = by_src.setdefault(a["source"].split("/")[0], {"n": 0, "relevant": 0, "demand": 0})
        s["n"] += 1
        s["relevant"] += a["relevant"]
        s["demand"] += a["relevant"] and a.get("author_role") in ("end_user", "unclear")
    rel = [a for a in panel if a["relevant"]]
    return {"n": len(panel), "relevant": len(rel),
            "regex_caught": sum(1 for a in rel if a.get("regex_match")),
            "by_source": by_src,
            "roles": {r: sum(1 for a in answered if a.get("author_role") == r)
                      for r in ("end_user", "builder", "vendor", "unclear")}}


def _lang_share(verified: list[dict]) -> dict:
    n = len(verified) or 1
    ko = sum(1 for x in verified if x["lang"] == "ko")
    return {"ko": round(ko / n, 2), "en": round(1 - ko / n, 2), "n": len(verified)}


def previous_week_report(paths: Paths) -> Path | None:
    hist = [r["week"] for r in load_history(paths) if r.get("week") != paths.week]
    return paths.reports / f"{hist[-1]}.md" if hist else None
