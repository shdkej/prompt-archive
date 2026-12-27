"""Rule-based noise filter and agent sampling before any LLM work. Pure functions."""

from __future__ import annotations

import random
import re

# kinds that skip the include-signal gate (already pain-shaped by collection rule)
BYPASS_INCLUDE = {"review", "page_diff"}


def compile_filters(cfg: dict) -> dict:
    f = cfg.get("filters", {})
    inc = {k: re.compile(v) for k, v in f.get("include_signal_regex", {}).items()}
    exc = {k: re.compile(v) for k, v in f.get("exclude_noise_regex", {}).items()}
    return {"min_chars": f.get("min_chars", {"ko": 40, "en": 80}), "include": inc, "exclude": exc}


def wtp_regexes(filters: dict) -> list[re.Pattern]:
    return [p for k, p in filters["include"].items() if k.startswith("wtp")]


def classify(item: dict, filters: dict) -> tuple[str, list[str]]:
    """Return (decision, matched_groups). decision: pass | short | noise | no_signal | deleted."""
    text = item.get("text", "")
    body = f"{item.get('title', '')}\n{text}" if item["kind"] == "post" else text
    if text.strip() in ("", "[deleted]", "[removed]"):
        return "deleted", []
    if item["kind"] == "page_diff":
        return "pass", ["page_diff"]
    if len(text.strip()) < filters["min_chars"].get(item.get("lang", "en"), 80):
        return "short", []
    for name, pat in filters["exclude"].items():
        if pat.search(body):
            return "noise", [name]
    matched = [name for name, pat in filters["include"].items() if pat.search(body)]
    if matched or item["kind"] in BYPASS_INCLUDE:
        return "pass", matched
    return "no_signal", []


def priority(item: dict, groups: list[str]) -> tuple:
    g = " ".join(groups)
    return (
        "wtp" in g,
        "workaround" in g,
        "pain" in g or "complexity" in g,
        item.get("score") or 0,
    )


def stratum(item: dict) -> str:
    """Sampling unit below the fetcher: subreddit, board, gallery or search query."""
    m = item.get("meta") or {}
    sub = m.get("board") or m.get("gallery") or m.get("query")
    return f"{item['source']}/{sub}" if sub else item["source"]


def _round_robin(groups: dict[str, list[dict]], n: int) -> list[dict]:
    out: list[dict] = []
    lists = [list(v) for _, v in sorted(groups.items())]
    while len(out) < n and any(lists):
        for lst in lists:
            if lst and len(out) < n:
                out.append(lst.pop(0))
    return out


def select_for_agent(items: list[dict], filters: dict, budget: int, random_share: float,
                     seed: str, reserved: dict | None = None) -> tuple[list[dict], dict]:
    """Pick the items the agent classifies. Adds `filter` metadata to every item in place.

    The regexes rank items; they no longer decide alone what the agent sees.
    - short / noise / deleted items are dropped (cheap, reliable rules);
    - a random panel (random_share of the budget) is drawn evenly across strata from every
      eligible item, regex match or not: it measures each source's base rate of real signal
      and how much the regexes miss;
    - the rest of the budget goes to regex matches by priority, then to unmatched items,
      again round-robin across strata so one large subreddit cannot fill the queue.
    - `reserved` ({items, sources}) keeps part of the budget for discussion sources that rarely
      match the regexes, so app reviews (which always match) cannot crowd them out;
    Page diffs are passed through outside the budget.
    """
    stats: dict[str, int] = {}
    eligible: dict[str, list[dict]] = {}
    page_diffs = []
    for it in items:
        decision, groups = classify(it, filters)
        it["filter"] = {"decision": decision, "groups": groups, "audit_sample": False,
                        "sample": None, "stratum": stratum(it)}
        stats[decision] = stats.get(decision, 0) + 1
        if it["kind"] == "page_diff":
            page_diffs.append(it)
        elif decision in ("pass", "no_signal"):
            eligible.setdefault(it["filter"]["stratum"], []).append(it)
    rng = random.Random(seed)
    n_random = min(sum(map(len, eligible.values())), round(budget * random_share))
    panel = _round_robin({s: rng.sample(v, len(v)) for s, v in eligible.items()}, n_random)
    for it in panel:
        it["filter"]["sample"] = "random"
        it["filter"]["audit_sample"] = True
    picked = {id(it) for it in panel}
    held = []
    if reserved:
        pool = {src: sorted((it for v in eligible.values() for it in v if it["source"] == src and id(it) not in picked),
                            key=lambda it: (it["filter"]["decision"] == "pass", it["kind"] == "post", it.get("score") or 0),
                            reverse=True) for src in reserved.get("sources", [])}
        held = _round_robin(pool, min(reserved.get("items", 0), max(0, budget - len(panel))))
        for it in held:
            it["filter"]["sample"] = "reserved"
        picked |= {id(it) for it in held}
    ranked = {}
    for s, v in eligible.items():
        rest = [it for it in v if id(it) not in picked]
        hits = sorted((it for it in rest if it["filter"]["decision"] == "pass"),
                      key=lambda it: priority(it, it["filter"]["groups"]), reverse=True)
        misses = [it for it in rest if it["filter"]["decision"] != "pass"]
        ranked[s] = hits + rng.sample(misses, len(misses))
    # matched items first across all strata, then unmatched, each round-robin
    room = max(0, budget - len(panel) - len(held))
    first = _round_robin({s: [it for it in v if it["filter"]["decision"] == "pass"] for s, v in ranked.items()}, room)
    second = _round_robin({s: [it for it in v if it["filter"]["decision"] != "pass"] for s, v in ranked.items()},
                          room - len(first))
    for it in first + second:
        it["filter"]["sample"] = "ranked"
    queue = panel + held + first + second
    stats["selected_random"] = len(panel)
    stats["selected_reserved"] = len(held)
    stats["selected_ranked"] = len(first) + len(second)
    stats["not_selected"] = sum(map(len, eligible.values())) - len(queue)
    stats["strata"] = len(eligible)
    # kept for older readers of the stats
    stats["audit_sample"] = len(panel)
    stats["over_cap"] = stats["not_selected"]
    return queue + page_diffs, stats

