#!/usr/bin/env python3
"""
Content Feedback Loop Analyzer (stdlib only).

Works across Reels, TikTok slideshows, YouTube Shorts, and Carousels without Postiz/RevenueCat:
  - Calls sibling skill `metric-readout/scripts/readout.py --format json`
  - Joins optional `hooks.json` (hook category, CTA, subtitle style, retention/swiped/comment notes)
  - Uses account-relative 24h median baselines (no hardcoded 10K threshold)
  - Preserves metric-readout's `판단 보류` guardrail when n < min_n or surfaces are mixed
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from pathlib import Path
from typing import Any

DEFAULT_READOUT = Path(__file__).resolve().parents[2] / "metric-readout" / "scripts" / "readout.py"


def classify_quadrant(
    views: float,
    action_val: float | None,
    v_med: float,
    a_med: float | None,
) -> tuple[str, str]:
    hi_v = views >= v_med
    if action_val is None or a_med is None:
        if hi_v:
            return "VIEWS_HIGH_ONLY", "행동 지표 미측정 — 훅 신호 양호. 다음 편에 저장·공유 또는 전환 지표 함께 기록"
        return "VIEWS_LOW_ONLY", "행동 지표 미측정 — 첫 1.5초 훅 문구 또는 첫 프레임 구도만 1개 변경"

    hi_a = action_val >= a_med and action_val > 0
    if hi_v and hi_a:
        return "SCALE", "같은 훅 카테고리로 인물·소재만 바꾼 변형 3편 제작, CTA 고정"
    if hi_v and not hi_a:
        return "FIX_CTA", "훅·본문 유지, 마지막 CTA·저장 예고 시점 또는 랜딩 첫 화면만 교체"
    if not hi_v and hi_a:
        return "FIX_HOOK", "본문·CTA 유지, 첫 1.5초 훅 문구·첫 프레임만 교체"
    return "RESET", "훅 카테고리·포맷 자체를 교체해 새 접근 1건 시험"


def load_hooks(path: Path | None) -> dict[str, dict[str, Any]]:
    if path is None:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    items = raw.get("items", raw) if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError("hooks.json must contain a list or {\"items\": [...]}")
    out: dict[str, dict[str, Any]] = {}
    for row in items:
        if isinstance(row, dict) and row.get("item_id"):
            out[str(row["item_id"])] = row
    return out


def run_readout(
    csv_path: Path,
    readout_script: Path,
    window_h: float,
    min_n: int,
) -> dict[str, Any]:
    if not readout_script.exists():
        raise FileNotFoundError(f"metric-readout script not found: {readout_script}")
    windows_arg = f"1,{window_h:g}" if window_h != 1 else "1"
    proc = subprocess.run(
        [
            sys.executable,
            str(readout_script),
            str(csv_path),
            "--format",
            "json",
            "--windows",
            windows_arg,
            "--min-n",
            str(min_n),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout or f"readout.py exited {proc.returncode}").strip()
        raise RuntimeError(msg)
    return json.loads(proc.stdout)


def extract_window_points(
    readout: dict[str, Any],
    metric: str,
    window_h: float,
) -> tuple[str, str, dict[str, dict[str, Any]]]:
    for cmp_row in readout.get("comparisons", []):
        if cmp_row.get("metric") == metric and abs(float(cmp_row.get("window_h", -1)) - window_h) < 1e-6:
            pts = {p["item_id"]: p for p in cmp_row.get("points", [])}
            return str(cmp_row.get("verdict", "판단 보류")), str(cmp_row.get("reason", "")), pts
    return "판단 보류", f"{window_h:g}h 창에 '{metric}' 비교 없음", {}


def analyze(
    readout: dict[str, Any],
    hooks: dict[str, dict[str, Any]],
    views_metric: str = "views",
    conversion_metric: str | None = "deed_saved",
    window_h: float = 24.0,
) -> dict[str, Any]:
    v_verdict, v_reason, v_pts = extract_window_points(readout, views_metric, window_h)

    c_verdict = "미측정"
    c_reason = "핵심 행동 지표 미지정 또는 관측 없음"
    c_pts: dict[str, dict[str, Any]] = {}
    if conversion_metric:
        c_verdict, c_reason, c_pts = extract_window_points(readout, conversion_metric, window_h)

    has_conv_overlap = bool(set(v_pts) & set(c_pts))
    item_ids = sorted(set(v_pts) & set(c_pts)) if has_conv_overlap else sorted(v_pts)

    v_med = statistics.median([v_pts[i]["value"] for i in item_ids]) if item_ids else None
    c_med = (
        statistics.median([c_pts[i]["value"] for i in item_ids])
        if (item_ids and has_conv_overlap)
        else None
    )

    if not item_ids:
        stage = "판단 보류"
    elif has_conv_overlap and v_verdict == "가설 후보" and c_verdict == "가설 후보":
        stage = "가설 후보"
    elif not has_conv_overlap and v_verdict == "가설 후보":
        stage = "가설 후보(조회 단독)"
    else:
        stage = "신호(판단 보류)"

    rows: list[dict[str, Any]] = []
    for item_id in item_ids:
        v_val = float(v_pts[item_id]["value"])
        c_val = float(c_pts[item_id]["value"]) if has_conv_overlap else None
        quad, action = classify_quadrant(v_val, c_val, float(v_med), c_med)
        h = hooks.get(item_id, {})
        rows.append(
            {
                "item_id": item_id,
                "channel": h.get("channel", ""),
                "format": h.get("format", ""),
                "views": v_val,
                "views_elapsed_h": v_pts[item_id].get("elapsed_h"),
                "views_surface": v_pts[item_id].get("surface"),
                "conversion": c_val,
                "conversion_elapsed_h": c_pts[item_id].get("elapsed_h") if has_conv_overlap else None,
                "conversion_surface": c_pts[item_id].get("surface") if has_conv_overlap else None,
                "quadrant": quad,
                "next_action": action,
                "hook_text": h.get("hook_text", ""),
                "hook_category": h.get("hook_category", "uncategorized"),
                "cta_text": h.get("cta_text", ""),
                "subtitle_style": h.get("subtitle_style", ""),
                "viewed_vs_swiped": h.get("viewed_vs_swiped", ""),
                "avg_watch_sec": h.get("avg_watch_sec", ""),
                "retention_dip": h.get("retention_dip", "") or h.get("dropoff_note", ""),
                "rewatch_spike": h.get("rewatch_spike", ""),
                "comment_notes": h.get("comment_notes", ""),
            }
        )

    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["hook_category"], []).append(r)

    categories: list[dict[str, Any]] = []
    for cat, items in sorted(by_cat.items()):
        med_v = statistics.median([x["views"] for x in items])
        total_c = sum(x["conversion"] for x in items if x["conversion"] is not None) if has_conv_overlap else None
        if len(items) < 2:
            cat_verdict = "표본 부족(n<2)"
        elif stage.startswith("신호") or stage == "판단 보류":
            cat_verdict = "신호(보류)"
        elif med_v >= float(v_med) and (total_c is None or total_c > 0):
            cat_verdict = "확장 후보"
        else:
            cat_verdict = "교체 후보"
        categories.append(
            {
                "hook_category": cat,
                "count": len(items),
                "median_views": med_v,
                "total_conversions": total_c,
                "verdict": cat_verdict,
            }
        )

    qualitative = [
        {
            "item_id": r["item_id"],
            "hook_category": r["hook_category"],
            "viewed_vs_swiped": r["viewed_vs_swiped"],
            "avg_watch_sec": r["avg_watch_sec"],
            "retention_dip": r["retention_dip"],
            "rewatch_spike": r["rewatch_spike"],
            "comment_notes": r["comment_notes"],
        }
        for r in rows
        if any(
            r[k]
            for k in (
                "viewed_vs_swiped",
                "avg_watch_sec",
                "retention_dip",
                "rewatch_spike",
                "comment_notes",
            )
        )
    ]

    return {
        "window_h": window_h,
        "views_metric": views_metric,
        "conversion_metric": conversion_metric if has_conv_overlap else None,
        "views_verdict": v_verdict,
        "views_reason": v_reason,
        "conversion_verdict": c_verdict,
        "conversion_reason": c_reason,
        "stage": stage,
        "medians": {"views": v_med, "conversion": c_med},
        "items": rows,
        "categories": categories,
        "qualitative": qualitative,
    }


def render_markdown(res: dict[str, Any]) -> str:
    w = f"{res['window_h']:g}h"
    conv_label = res["conversion_metric"] or "미측정"
    lines = [
        f"# 콘텐츠 피드백 루프 리포트 ({w} 같은 창)",
        "",
        f"- 종합 단계: **{res['stage']}**",
        f"- `{res['views_metric']}` {w} 판정: {res['views_verdict']} ({res['views_reason']})",
        f"- 핵심 행동(`{conv_label}`) {w} 판정: {res['conversion_verdict']} ({res['conversion_reason']})",
    ]
    med_v = res["medians"]["views"]
    med_c = res["medians"]["conversion"]
    if med_v is not None:
        med_str = f"views={med_v:g}" + (f", {conv_label}={med_c:g}" if med_c is not None else "")
        lines.append(f"- 계정 중앙값 기준선: {med_str}")
    lines.append("")

    if not res["items"]:
        lines.append("공통 같은 창 관측 항목이 없어 진단을 보류합니다. 게시 후 24h(±2.4h) 시점에 같은 화면에서 다시 기록하세요.")
        return "\n".join(lines) + "\n"

    lines.append("## 항목별 4사분면 진단")
    lines.append("")
    lines.append(f"| 항목 | 카테고리 | {w} views | {w} {conv_label} | 사분면 | 다음 편 바꿀 것 1개 |")
    lines.append("| --- | --- | ---: | ---: | --- | --- |")
    for r in res["items"]:
        c_disp = f"{r['conversion']:g}" if r["conversion"] is not None else "—"
        lines.append(
            f"| {r['item_id']} | {r['hook_category']} | {r['views']:g} | {c_disp} | `{r['quadrant']}` | {r['next_action']} |"
        )
    lines.append("")

    if res["categories"]:
        lines.append("## 훅 카테고리 집계 (한/영 공용)")
        lines.append("")
        lines.append(f"| 카테고리 | 편수 | 조회 중앙값 | {conv_label} 합계 | 판정 |")
        lines.append("| --- | ---: | ---: | ---: | --- |")
        for c in res["categories"]:
            tc = f"{c['total_conversions']:g}" if c["total_conversions"] is not None else "—"
            lines.append(
                f"| {c['hook_category']} | {c['count']} | {c['median_views']:g} | {tc} | {c['verdict']} |"
            )
        lines.append("")

    if res["qualitative"]:
        lines.append("## 유지율·댓글 정성 피드백")
        lines.append("")
        for q in res["qualitative"]:
            parts = []
            if q["viewed_vs_swiped"]:
                parts.append(f"시청선택: {q['viewed_vs_swiped']}")
            if q["avg_watch_sec"]:
                parts.append(f"평균시청: {q['avg_watch_sec']}")
            if q["retention_dip"]:
                parts.append(f"이탈(dip): {q['retention_dip']}")
            if q["rewatch_spike"]:
                parts.append(f"재시청(spike): {q['rewatch_spike']}")
            if q["comment_notes"]:
                parts.append(f"댓글: {q['comment_notes']}")
            lines.append(f"- `{q['item_id']}` ({q['hook_category']}): " + " / ".join(parts))
        lines.append("")

    lines.append("## 다음 편 실행 지침")
    lines.append("- 위 표에서 **훅·CTA·자막 스타일·전환 시점 중 딱 1개만** 변경합니다(나머지 고정).")
    lines.append("- 유지율 급락(dip) 구간은 설명을 줄이고, 재시청(spike) 구간은 다음 편 1~3초 앞으로 당깁니다.")
    lines.append("- 댓글에 반복된 질문·오해는 다음 편 첫 질문 훅 또는 2번 컷에 바로 반영합니다.")
    lines.append("- 게시 직후 다음 24h 관측 절대 시각을 기록하고, 같은 화면에서 재측정합니다.")
    return "\n".join(lines) + "\n"


def parse_args(argv: list[str]) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Post-publish Content Feedback Loop analyzer backed by metric-readout.")
    p.add_argument("csv", type=Path, help="metric-readout long format CSV path")
    p.add_argument("--hooks", type=Path, default=None, help="Optional hooks.json metadata path")
    p.add_argument("--views-metric", default="views", help="Views metric name (default: views)")
    p.add_argument("--conversion-metric", default="deed_saved", help="Core action metric name (e.g. saves, deed_saved; empty for views-only)")
    p.add_argument("--window", type=float, default=24.0, help="Target comparison window in hours (default: 24)")
    p.add_argument("--min-n", type=int, default=3, help="Minimum items per window for hypothesis stage (default: 3)")
    p.add_argument("--readout-script", type=Path, default=DEFAULT_READOUT, help="Path to metric-readout readout.py")
    p.add_argument("--format", choices=["md", "json"], default="md", help="Output format")
    p.add_argument("--out", type=Path, default=None, help="Optional output file path")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    ns = parse_args(sys.argv[1:] if argv is None else argv)
    try:
        hooks = load_hooks(ns.hooks)
        conv_metric = ns.conversion_metric.strip() or None
        readout = run_readout(ns.csv, ns.readout_script, ns.window, ns.min_n)
        result = analyze(readout, hooks, ns.views_metric, conv_metric, ns.window)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    output = (
        json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if ns.format == "json"
        else render_markdown(result)
    )
    if ns.out:
        ns.out.parent.mkdir(parents=True, exist_ok=True)
        ns.out.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
