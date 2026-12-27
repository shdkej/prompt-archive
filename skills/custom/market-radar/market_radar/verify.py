"""Gatekeeper: 0/1 invariants on agent extraction output. Pure functions, no network."""

from __future__ import annotations

import re

from .common import normalize

SIGNAL_TYPES = {"pain_point", "feature_gap", "pricing_complaint", "workaround"}
WTP_LEVELS = {"none", "implicit", "explicit"}
PERSONA_BASIS = {"quoted", "inferred"}
AUTHOR_ROLES = {"end_user", "builder", "vendor", "unclear"}
SOLO_FIT = {"yes", "no"}
SOLO_REASON_MAX = 60

# Fixed top-level themes for cross-week counting. A cluster can replace them with
# `theme_categories` in targets.yaml; "other" is always available.
DEFAULT_CATEGORIES = [
    {"key": "ai-cost", "label_ko": "AI·API 비용"},
    {"key": "ai-reliability", "label_ko": "AI 결과 품질·신뢰성"},
    {"key": "agent-automation", "label_ko": "에이전트·자동화 구축"},
    {"key": "integration-sync", "label_ko": "도구 연동·동기화"},
    {"key": "billing-payments", "label_ko": "결제·청구·정산"},
    {"key": "tax-admin", "label_ko": "세무·회계·행정"},
    {"key": "customer-acquisition", "label_ko": "고객 확보·마케팅"},
    {"key": "pricing-monetization", "label_ko": "가격 책정·수익화"},
    {"key": "tool-bloat", "label_ko": "도구 복잡·과잉 기능"},
    {"key": "subscription-fatigue", "label_ko": "구독 피로·요금 불만"},
    {"key": "data-reporting", "label_ko": "데이터 정리·리포팅"},
    {"key": "ops-hosting", "label_ko": "호스팅·배포·운영"},
    {"key": "support-comms", "label_ko": "고객 응대·소통"},
    {"key": "other", "label_ko": "기타"},
]


def theme_categories(cluster_cfg: dict) -> list[dict]:
    cats = [dict(c) for c in cluster_cfg.get("theme_categories") or DEFAULT_CATEGORIES]
    if not any(c["key"] == "other" for c in cats):
        cats.append({"key": "other", "label_ko": "기타"})
    return cats
THEME_KEY = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,7}$")
SUMMARY_MAX = 120
NOTE_MAX = 120
QUOTE_MIN = {"ko": 10, "en": 20}
QUOTE_MAX = 400
CONTEXT_CHARS = 90


def locate_quote(quote: str, text: str) -> tuple[int, str] | None:
    """Return (offset_in_normalized_text, context) or None if quote is not in text."""
    nq, nt = normalize(quote), normalize(text)
    if not nq:
        return None
    i = nt.find(nq)
    if i < 0:
        return None
    a, b = max(0, i - CONTEXT_CHARS), min(len(nt), i + len(nq) + CONTEXT_CHARS)
    ctx = ("…" if a else "") + nt[a:b] + ("…" if b < len(nt) else "")
    return i, ctx


def check_schema(o: dict, categories: set[str] | None = None) -> list[str]:
    errs = []
    if not isinstance(o.get("source_id"), str):
        errs.append("source_id_missing")
    if not isinstance(o.get("is_relevant"), bool):
        errs.append("is_relevant_not_bool")
    if o.get("author_role") not in AUTHOR_ROLES:
        errs.append("author_role_enum")
    if o.get("is_relevant") is not True:
        return errs
    if o.get("buildable_by_solo") not in SOLO_FIT:
        errs.append("buildable_by_solo_enum")
    sr = o.get("solo_reason_ko")
    if not isinstance(sr, str) or not sr.strip() or len(sr) > SOLO_REASON_MAX:
        errs.append("solo_reason_ko")
    if categories is not None and o.get("theme_category") not in categories:
        errs.append("theme_category_enum")
    if o.get("signal_type") not in SIGNAL_TYPES:
        errs.append("signal_type_enum")
    if o.get("wtp_level") not in WTP_LEVELS:
        errs.append("wtp_level_enum")
    if o.get("persona_basis") not in PERSONA_BASIS:
        errs.append("persona_basis_enum")
    if not isinstance(o.get("exact_quote"), str) or not o["exact_quote"].strip():
        errs.append("exact_quote_missing")
    s = o.get("summary_ko")
    if not isinstance(s, str) or not s.strip():
        errs.append("summary_missing")
    elif len(s) > SUMMARY_MAX:
        errs.append("summary_too_long")
    if not isinstance(o.get("theme_key"), str) or not THEME_KEY.match(o["theme_key"]):
        errs.append("theme_key_format")
    tl = o.get("theme_label_ko")
    if not isinstance(tl, str) or not tl.strip() or len(tl) > 40:
        errs.append("theme_label_ko")
    for k in ("target_persona", "current_workaround"):
        if o.get(k) is not None and not isinstance(o[k], str):
            errs.append(f"{k}_type")
    if "url" in o:
        errs.append("url_field_forbidden")
    return errs


def verify_outputs(outputs: list[dict], inputs: dict[str, dict], wtp_patterns: list,
                   categories: set[str] | None = None) -> dict:
    """Check every output row against the batch input it claims to come from.

    inputs: {source_id: raw item} for the batch(es) the outputs answer.
    Returns {verified, irrelevant, failed, missing_ids}. URL/date/score are injected here
    from the raw item; the agent never writes them.
    """
    verified, irrelevant, failed = [], [], []
    seen: set[str] = set()
    for o in outputs:
        sid = o.get("source_id") if isinstance(o, dict) else None
        reasons = check_schema(o, categories) if isinstance(o, dict) else ["not_object"]
        if not isinstance(sid, str) or sid not in inputs:
            reasons.append("source_id_unknown")
        elif sid in seen:
            reasons.append("source_id_duplicate")
        if reasons:
            failed.append({"output": o, "reasons": reasons})
            continue
        seen.add(sid)
        raw = inputs[sid]
        if not o["is_relevant"]:
            row = {"source_id": sid, "author_role": o["author_role"], **_sample(raw)}
            note = o.get("note_ko")  # optional: a missing or odd note never fails the row
            if isinstance(note, str) and note.strip():
                row["note_ko"] = " ".join(note.split())[:NOTE_MAX]
            irrelevant.append(row)
            continue
        quote = o["exact_quote"]
        nq = normalize(quote)
        lang = raw.get("lang", "en")
        if len(nq) < QUOTE_MIN.get(lang, 20):
            failed.append({"output": o, "reasons": ["quote_too_short"]})
            continue
        if len(nq) > QUOTE_MAX:
            failed.append({"output": o, "reasons": ["quote_too_long"]})
            continue
        hay = f"{raw.get('title', '')}\n{raw.get('text', '')}"
        loc = locate_quote(quote, hay)
        if loc is None:
            failed.append({"output": o, "reasons": ["quote_not_in_source"]})
            continue
        flags = []
        wtp = o["wtp_level"]
        if wtp == "explicit" and not any(p.search(quote) for p in wtp_patterns):
            wtp, flags = "implicit", ["wtp_downgraded_no_regex_match"]
        verified.append({
            **{k: o.get(k) for k in ("source_id", "signal_type", "exact_quote", "target_persona",
                                     "persona_basis", "current_workaround", "summary_ko",
                                     "theme_key", "theme_label_ko", "author_role",
                                     "buildable_by_solo", "solo_reason_ko")},
            "theme_category": o.get("theme_category") if categories is not None else "other",
            "wtp_level": wtp,
            "flags": flags,
            "quote_context": loc[1],
            # injected by code from the raw item
            "url": raw["url"], "source": raw["source"], "kind": raw["kind"],
            "created_at": raw.get("created_at"), "score": raw.get("score"),
            "author_hash": raw.get("author_hash"), "fidelity": raw.get("fidelity", "full"),
            "lang": lang, **_sample(raw),
            "title": raw.get("title", ""),
        })
    missing = sorted(set(inputs) - seen - {f["output"].get("source_id") for f in failed
                                            if isinstance(f["output"], dict)})
    return {"verified": verified, "irrelevant": irrelevant, "failed": failed, "missing_ids": missing}


def _sample(raw: dict) -> dict:
    f = raw.get("filter") or {}
    return {"source": raw["source"], "audit_sample": bool(f.get("audit_sample")),
            "sample": f.get("sample"), "stratum": f.get("stratum", raw["source"]),
            "regex_match": f.get("decision") == "pass"}


# ---------------------------------------------------------------- youtube gaps


def _count(keyword: str, text: str | None) -> int:
    return normalize(text).count(normalize(keyword)) if text else 0


def verify_gaps(gaps: list[dict], videos: list[dict], comments: dict[str, dict]) -> dict:
    """A gap is accepted only if code can confirm the cross-check:

    - >= 2 distinct cited comments exist under that query and each contains the keyword;
    - the keyword appears 0 times in every available transcript, title and description
      of that query's videos;
    - at least one transcript exists for the query (else: unverifiable).
    """
    ok, failed, unverifiable = [], [], []
    by_query: dict[str, list[dict]] = {}
    for v in videos:
        by_query.setdefault(v["query"], []).append(v)
    for g in gaps:
        if not isinstance(g, dict):
            failed.append({"gap": g, "reasons": ["not_object"]})
            continue
        q, kw = g.get("query"), (g.get("topic_keyword") or "").strip()
        ids = list(dict.fromkeys(g.get("comment_ids") or []))
        reasons = []
        if q not in by_query:
            reasons.append("query_unknown")
        if len(normalize(kw)) < 2:
            reasons.append("keyword_missing")
        if len(ids) < 2:
            reasons.append("fewer_than_2_comments")
        if len(g.get("note_ko") or "") > SUMMARY_MAX:
            reasons.append("note_too_long")
        cited = []
        for cid in ids:
            c = comments.get(cid)
            if not c or c.get("meta", {}).get("query") != q:
                reasons.append(f"comment_unknown:{cid}")
            elif _count(kw, c["text"]) == 0:
                reasons.append(f"keyword_not_in_comment:{cid}")
            else:
                cited.append(c)
        if reasons:
            failed.append({"gap": g, "reasons": reasons})
            continue
        vs = by_query[q]
        with_tr = [v for v in vs if v.get("transcript_full")]
        hits = sum(_count(kw, v.get("transcript_full")) + _count(kw, v.get("title"))
                   + _count(kw, v.get("description")) for v in vs)
        if hits:
            failed.append({"gap": g, "reasons": [f"keyword_present_in_videos:{hits}"]})
            continue
        row = {"query": q, "topic_keyword": kw, "note_ko": g.get("note_ko"),
               "comments": [{"source_id": c["source_id"], "text": c["text"], "url": c["url"],
                             "likes": c.get("score")} for c in cited],
               "transcript_coverage": f"{len(with_tr)}/{len(vs)}"}
        (ok if with_tr else unverifiable).append(row)
    return {"verified": ok, "failed": failed, "unverifiable": unverifiable}
