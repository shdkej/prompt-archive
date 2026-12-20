"""Rule-based noise filter before any LLM work. Pure functions."""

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


def run_prefilter(items: list[dict], filters: dict, max_llm: int, audit_rate: float,
                  seed: str) -> tuple[list[dict], dict]:
    """Return (llm_queue, stats). Adds `filter` metadata to every item in place.

    audit_rate: share of `no_signal` drops sent to the LLM anyway to measure filter recall.
    """
    stats: dict[str, int] = {}
    passed, no_signal = [], []
    for it in items:
        decision, groups = classify(it, filters)
        it["filter"] = {"decision": decision, "groups": groups, "audit_sample": False}
        stats[decision] = stats.get(decision, 0) + 1
        if decision == "pass":
            passed.append(it)
        elif decision == "no_signal":
            no_signal.append(it)
    passed.sort(key=lambda it: priority(it, it["filter"]["groups"]), reverse=True)
    queue = passed[:max_llm]
    stats["over_cap"] = max(0, len(passed) - max_llm)
    rng = random.Random(seed)
    k = min(len(no_signal), max(1 if no_signal and audit_rate > 0 else 0, round(len(no_signal) * audit_rate)))
    for it in rng.sample(no_signal, k):
        it["filter"]["audit_sample"] = True
        queue.append(it)
    stats["audit_sample"] = k
    return queue, stats
