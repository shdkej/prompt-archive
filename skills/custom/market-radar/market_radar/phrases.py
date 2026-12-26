"""Customer phrase bank: the agent picks sentences, code proves they are in the source.

  prepare -> data/phrases/<week>/batch_NN.input.json from this week's raw items
  [agent] -> batch_NN.output.json: {"items":[{source_id, polarity, exact_quote, gloss_ko}]}
  verify  -> bank.jsonl + bank.md (URL, source and date are attached by code)
"""

from __future__ import annotations

import re
from pathlib import Path

from .common import Paths, normalize, read_json, read_jsonl, write_json, write_jsonl
from .verify import QUOTE_MIN, locate_quote

BATCH_SIZE = 100
BODY_LIMIT = 800
QUOTE_MAX = 200
PER_SOURCE_MAX = 2
MIN_TOTAL = 100
MIN_PER_POLARITY = 30
POLARITY = {"like": "좋다", "struggle": "힘들다"}
EXIT_SHORT = 10
# only the commenter's own words count: a comment's title is the parent post/video title
COMMENT_KINDS = {"comment", "video_comment"}
KEYWORDS = {
    "ko": re.compile(r"미니멀|정리|비우|비움|버리|버렸|집중|루틴|알림|휴대폰|핸드폰|스마트폰|물건|습관|일정|할 ?일|메모|번아웃|도파민|디지털"),
    "en": re.compile(r"minimal|declutter|clutter|focus|distract|habit|routine|phone|screen ?time|scroll|"
                     r"notification|stuff|belonging|burnout|to-?do|note|dopamine", re.I),
}


def body_of(item: dict) -> str:
    text = item.get("text") or ""
    if item.get("kind") in COMMENT_KINDS:
        return text
    return f"{item.get('title') or ''}\n{text}".strip()


def phrase_dir(paths: Paths) -> Path:
    d = paths.data / "phrases" / paths.week
    d.mkdir(parents=True, exist_ok=True)
    return d


def _raw_by_id(paths: Paths) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for it in read_jsonl(paths.week_file("raw")):
        out.setdefault(it["source_id"], it)
    return out


def prepare(paths: Paths) -> dict:
    items = []
    for it in _raw_by_id(paths).values():
        body, lang = body_of(it), it.get("lang", "en")
        # competitor page diffs are vendor copy, not customer language
        if it.get("kind") == "page_diff" or not KEYWORDS.get(lang, KEYWORDS["en"]).search(body[:BODY_LIMIT]):
            continue
        items.append({"source_id": it["source_id"], "lang": lang, "kind": it["kind"], "body": body[:BODY_LIMIT]})
    items.sort(key=lambda x: x["lang"] != "ko")
    d = phrase_dir(paths)
    if any(d.glob("batch_*.output.json")):
        raise SystemExit(f"{d} already has agent outputs; move them away before preparing again")
    for old in d.glob("batch_*.input.json"):
        old.unlink()
    batches = []
    for n, i in enumerate(range(0, len(items), BATCH_SIZE), start=1):
        p = d / f"batch_{n:02d}.input.json"
        write_json(p, {"items": items[i:i + BATCH_SIZE]})
        batches.append(str(p))
    return {"candidates": len(items), "ko": sum(x["lang"] == "ko" for x in items), "batches": batches}


def _reasons(row, inputs: set[str], raw: dict[str, dict]) -> list[str]:
    if not isinstance(row, dict):
        return ["not_object"]
    if "url" in row:
        return ["url_field_forbidden"]
    sid, quote = row.get("source_id"), row.get("exact_quote")
    if not isinstance(sid, str) or sid not in inputs or sid not in raw:
        return ["source_id_unknown"]
    if not raw[sid].get("url"):
        return ["source_url_missing"]
    if row.get("polarity") not in POLARITY:
        return ["polarity_enum"]
    if not isinstance(quote, str) or not quote.strip():
        return ["exact_quote_missing"]
    size = len(normalize(quote))
    if size < QUOTE_MIN.get(raw[sid].get("lang", "en"), 20):
        return ["quote_too_short"]
    if size > QUOTE_MAX:
        return ["quote_too_long"]
    if locate_quote(quote, body_of(raw[sid])) is None:
        return ["quote_not_in_source"]
    return []


def check(rows: list[tuple[dict, set[str]]], raw: dict[str, dict]) -> tuple[list[dict], list[dict]]:
    """rows: (agent row, source_ids of the batch it answers). Returns (accepted, rejected)."""
    accepted, rejected, per_source, seen = [], [], {}, []
    for row, inputs in rows:
        reasons = _reasons(row, inputs, raw)
        if not reasons:
            sid, nq = row["source_id"], normalize(row["exact_quote"])
            if any(nq in other or other in nq for other in seen):
                reasons = ["duplicate_quote"]
            elif per_source.get(sid, 0) >= PER_SOURCE_MAX:
                reasons = ["source_limit"]
        if reasons:
            rejected.append({"row": row, "reasons": reasons})
            continue
        seen.append(nq)
        per_source[sid] = per_source.get(sid, 0) + 1
        item = raw[sid]
        accepted.append({"source_id": sid, "polarity": row["polarity"], "exact_quote": row["exact_quote"],
                         "gloss_ko": str(row.get("gloss_ko") or "")[:60], "lang": item.get("lang", "en"),
                         "url": item["url"], "source": item.get("source"), "created_at": item.get("created_at")})
    return accepted, rejected


def _markdown(paths: Paths, accepted: list[dict]) -> str:
    lines = [f"# 고객 언어 {len(accepted)}개 — {paths.cluster} {paths.week}", "",
             "원문 대조를 통과한 표현입니다. 좋다·힘들다 분류는 에이전트 판단이며 검증 대상이 아닙니다."]
    for key, label in POLARITY.items():
        part = [a for a in accepted if a["polarity"] == key]
        lines += ["", f"## {label} ({len(part)})", ""]
        for i, a in enumerate(part, start=1):
            quote = " ".join(a["exact_quote"].split())
            gloss = f" — {a['gloss_ko']}" if a["gloss_ko"] and a["lang"] != "ko" else ""
            lines.append(f"{i}. “{quote}”{gloss} ([{a['source']}]({a['url']}))")
    return "\n".join(lines) + "\n"


def verify(paths: Paths) -> tuple[dict, int]:
    d, raw = phrase_dir(paths), _raw_by_id(paths)
    rows, errors = [], []
    for inp in sorted(d.glob("batch_*.input.json")):
        out = inp.with_name(inp.name.replace(".input.", ".output."))
        if not out.exists():
            continue
        ids = {x["source_id"] for x in read_json(inp, {}).get("items", [])}
        try:
            data = read_json(out, None)
        except ValueError as e:
            errors.append(f"{out.name}: not json: {e}")
            continue
        items = data.get("items") if isinstance(data, dict) else None
        if not isinstance(items, list):
            errors.append(f"{out.name}: items is not a list")
            continue
        rows += [(row, ids) for row in items]
    accepted, rejected = check(rows, raw)
    write_jsonl(d / "bank.jsonl", accepted)
    (d / "bank.md").write_text(_markdown(paths, accepted), encoding="utf-8")
    write_json(d / "rejected.json", rejected)
    counts = {k: sum(a["polarity"] == k for a in accepted) for k in POLARITY}
    reasons: dict[str, int] = {}
    for r in rejected:
        for why in r["reasons"]:
            reasons[why] = reasons.get(why, 0) + 1
    enough = len(accepted) >= MIN_TOTAL and min(counts.values()) >= MIN_PER_POLARITY
    result = {"accepted": len(accepted), **counts,
              "ko": sum(a["lang"] == "ko" for a in accepted), "en": sum(a["lang"] == "en" for a in accepted),
              "rejected": len(rejected), "reject_reasons": reasons, "errors": errors,
              "bank": str(d / "bank.md"), "passed": enough and not errors}
    return result, 0 if result["passed"] else EXIT_SHORT
