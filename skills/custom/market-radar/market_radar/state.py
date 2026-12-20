"""Cross-week state: seen ids, theme ledger, run history, page snapshots, feedback."""

from __future__ import annotations

import re
import statistics
from pathlib import Path

from .common import Paths, append_jsonl, read_json, read_jsonl, write_json, write_jsonl


class Seen:
    def __init__(self, paths: Paths):
        self.path = paths.state / "seen_ids.jsonl"
        self.ids: set[str] = set()
        self.hashes: set[str] = set()
        for r in read_jsonl(self.path):
            if r.get("week") == paths.week:
                continue  # a rerun of the same week must see its own items again
            self.ids.add(r["source_id"])
            self.hashes.add(r["content_hash"])

    def is_seen(self, item: dict) -> bool:
        return item["source_id"] in self.ids or item["content_hash"] in self.hashes

    def commit(self, paths: Paths, items: list[dict]) -> None:
        keep = [r for r in read_jsonl(self.path) if r.get("week") != paths.week]
        keep += [{"source_id": i["source_id"], "content_hash": i["content_hash"], "week": paths.week}
                 for i in items]
        write_jsonl(self.path, keep)


def commit_pages(paths: Paths, pending: dict) -> None:
    hashes_path = paths.state / "page_hashes.json"
    hashes = read_json(hashes_path, {})
    for key, p in pending.get("pages", {}).items():
        (paths.pages / f"{key}.txt").write_text(p["text"], encoding="utf-8")
        hashes[key] = {"url": p["url"], "hash": p["hash"], "week": paths.week}
    write_json(hashes_path, hashes)
    if pending.get("app_ids"):
        ids_path = paths.state / "app_ids.json"
        write_json(ids_path, {**read_json(ids_path, {}), **pending["app_ids"]})


# ---------------------------------------------------------------- themes


def load_themes(paths: Paths) -> dict:
    return read_json(paths.state / "themes.json", {})


def active_theme_hints(paths: Paths, limit: int = 60) -> list[dict]:
    """Existing theme keys handed to the agent so it reuses them for the same problem."""
    themes = load_themes(paths)
    rows = sorted(themes.items(), key=lambda kv: max(kv[1]["weeks"]), reverse=True)[:limit]
    return [{"theme_key": k, "theme_label_ko": v["label_ko"]} for k, v in rows]


def update_themes(paths: Paths, verified: list[dict]) -> dict:
    themes = load_themes(paths)
    for t in themes.values():
        t["weeks"].pop(paths.week, None)
    for v in verified:
        t = themes.setdefault(v["theme_key"], {"label_ko": v["theme_label_ko"], "weeks": {}})
        t["weeks"].setdefault(paths.week, []).append({
            "source_id": v["source_id"], "source": v["source"], "author_hash": v["author_hash"]})
    themes = {k: t for k, t in themes.items() if t["weeks"]}
    write_json(paths.state / "themes.json", themes)
    return themes


def theme_strength(t: dict) -> dict:
    refs = [r for rs in t["weeks"].values() for r in rs]
    authors = {r["author_hash"] or r["source_id"] for r in refs}
    sources = {r["source"].split("/")[0] for r in refs}
    return {"weeks": len(t["weeks"]), "mentions": len(refs), "authors": len(authors),
            "source_types": len(sources)}


# ---------------------------------------------------------------- history / breaker


def load_history(paths: Paths) -> list[dict]:
    return [r for r in read_jsonl(paths.state / "run_history.jsonl")]


def save_history(paths: Paths, row: dict) -> None:
    rows = [r for r in load_history(paths) if r.get("week") != paths.week] + [row]
    write_jsonl(paths.state / "run_history.jsonl", rows)


def breaker(paths: Paths, cfg: dict, per_source_raw: dict, source_errors: dict,
            total_raw: int, verify_fail_rate: float | None,
            relevance: tuple[int, float | None] = (0, None)) -> list[str]:
    cb = cfg.get("runtime", {}).get("circuit_breaker", {})
    reasons = []
    if total_raw < cb.get("min_raw_fetched", 5):
        reasons.append(f"총 수집 {total_raw}건 < 최소 {cb.get('min_raw_fetched', 5)}건")
    # baselines come from healthy weeks only, so a slow decline cannot lower its own bar
    hist = [r for r in load_history(paths)
            if r.get("week") != paths.week and r.get("status", "OK") == "OK"][-4:]
    for src in sorted(set(per_source_raw) | set(source_errors)):
        n = per_source_raw.get(src, 0)
        past = [r.get("per_source_raw", {}).get(src, 0) for r in hist]
        med = statistics.median(past) if past else None
        if n == 0 and source_errors.get(src):
            reasons.append(f"{src}: 0건 + 오류 {len(source_errors[src])}개")
        elif med and n < med * 0.3:
            reasons.append(f"{src}: {n}건 (직전 4주 중앙값 {med:g}건의 30% 미만)")
    mx = cb.get("max_verify_fail_rate", 0.3)
    if verify_fail_rate is not None and verify_fail_rate > mx:
        reasons.append(f"검증 실패율 {verify_fail_rate:.0%} > {mx:.0%}")
    # an agent that answers "not relevant" to everything produces valid but empty output
    answered, rate = relevance
    min_answered = cb.get("min_answered_for_relevance", 20)
    past_rates = [r["relevance_rate"] for r in hist if r.get("relevance_rate") is not None]
    med_rate = statistics.median(past_rates) if past_rates else None
    if answered >= min_answered and rate == 0:
        reasons.append(f"관련 판정 0건 (에이전트 응답 {answered}건)")
    elif answered >= min_answered and rate is not None and med_rate and rate < med_rate * 0.3:
        reasons.append(f"관련 판정 비율 {rate:.0%} (직전 정상 주 중앙값 {med_rate:.0%}의 30% 미만)")
    return reasons


# ---------------------------------------------------------------- feedback

_FEEDBACK = re.compile(r"^- \[([ xX])\] keep .*?<!-- sid:(\S+) src:(\S+) -->", re.M)


def read_feedback(report_path: Path) -> dict:
    """Parse `- [x] keep` checkboxes the human ticked in last week's report."""
    if not report_path.exists():
        return {}
    out: dict[str, dict] = {}
    for mark, _sid, src in _FEEDBACK.findall(report_path.read_text(encoding="utf-8")):
        s = out.setdefault(src, {"keep": 0, "shown": 0})
        s["shown"] += 1
        s["keep"] += mark.lower() == "x"
    return out


def log_dlq(paths: Paths, rows: list[dict]) -> None:
    write_jsonl(paths.week_file("dlq"), rows)


__all__ = ["Seen", "commit_pages", "active_theme_hints", "update_themes", "theme_strength",
           "load_history", "save_history", "breaker", "read_feedback", "log_dlq", "append_jsonl"]
