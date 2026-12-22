#!/usr/bin/env python3
"""content-feedback-loop (readout): 누적 지표 스냅샷 CSV를 기준선·증가분·같은 창 비교·판정으로 요약한다.

표준 라이브러리만 사용한다.
사용: python3 readout.py snapshots.csv [--format md|json] [--windows 1,24] [--min-n 3]
"""
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import datetime

OPTIONAL = ["note"]  # 미관측 사유 코드: login_wall, unreadable, dash_shown, missed_window
REQUIRED = ["item_id", "item_type", "channel", "published_at", "observed_at",
            "metric", "value", "surface", "source"]
GAP_HOURS = 6.0


class InputError(Exception):
    pass


def parse_time(text, field, line, allow_empty=False):
    text = (text or "").strip()
    if not text:
        if allow_empty:
            return None
        raise InputError(f"{line}행: {field} 비어 있음")
    try:
        t = datetime.fromisoformat(text)
    except ValueError:
        raise InputError(f"{line}행: {field} ISO8601 아님: {text}")
    if t.tzinfo is None:
        raise InputError(f"{line}행: {field} 시간대 없음: {text}")
    return t


def parse_value(text, line):
    text = (text or "").strip()
    if text == "" or text == "—":
        return None  # 미관측(null). 0으로 바꾸지 않는다.
    try:
        v = float(text)
    except ValueError:
        raise InputError(f"{line}행: value 숫자 아님: {text}")
    if not math.isfinite(v):
        raise InputError(f"{line}행: value 유한한 숫자 아님: {text}")
    if v < 0:
        raise InputError(f"{line}행: value 음수: {text}")
    return int(v) if v.is_integer() else v


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED if c not in (reader.fieldnames or [])]
        if missing:
            raise InputError(f"필수 열 없음: {', '.join(missing)}")
        rows = []
        for i, r in enumerate(reader, start=2):
            if not (r.get("source") or "").strip():
                raise InputError(f"{i}행: source 비어 있음 (근거 없는 행은 집계하지 않는다)")
            for key in ("item_id", "item_type", "channel", "metric", "surface"):
                if not (r.get(key) or "").strip():
                    raise InputError(f"{i}행: {key} 비어 있음")
            rows.append({
                "item_id": r["item_id"].strip(),
                "item_type": r["item_type"].strip(),
                "channel": r["channel"].strip(),
                "published_at": parse_time(r["published_at"], "published_at", i, allow_empty=True),
                "observed_at": parse_time(r["observed_at"], "observed_at", i),
                "metric": r["metric"].strip(),
                "value": parse_value(r["value"], i),
                "surface": r["surface"].strip(),
                "source": r["source"].strip(),
                "note": (r.get("note") or "").strip(),
                "line": i,
            })
    if not rows:
        raise InputError("데이터 행 없음")
    return rows


def hours(a, b):
    return (b - a).total_seconds() / 3600.0


def series_summary(item_id, metric, rows):
    rows = sorted(rows, key=lambda r: r["observed_at"])
    for key in ("item_type", "channel", "published_at"):
        vals = {r[key] for r in rows}
        if len(vals) > 1:
            raise InputError(f"충돌: {item_id}/{metric}의 {key} 값이 행마다 다름: {sorted(map(str, vals))}")
    # 같은 시각·지표의 중복 정리: 값이 같으면 합치고, 다르면 충돌로 중단한다.
    merged = []
    for r in rows:
        if merged and merged[-1]["observed_at"] == r["observed_at"]:
            prev = merged[-1]
            if prev["value"] != r["value"] or prev["surface"] != r["surface"]:
                raise InputError(
                    f"충돌: {item_id}/{metric} {r['observed_at'].isoformat()} 값·화면 {prev['value']}/{prev['surface']} vs {r['value']}/{r['surface']} "
                    f"({prev['line']}행, {r['line']}행)")
            prev["sources"].add(r["source"])
            continue
        merged.append({**r, "sources": {r["source"]}})
    flags = []
    if merged[0]["value"] is None:
        flags.append("baseline_shifted")  # 첫 관측이 null → 첫 숫자 관측부터 기준선
    nums = [r for r in merged if r["value"] is not None]
    pub = merged[0]["published_at"]
    out = {
        "item_id": item_id, "item_type": merged[0]["item_type"], "channel": merged[0]["channel"],
        "metric": metric, "published_at": pub.isoformat() if pub else None,
        "observations": len(merged), "numeric_observations": len(nums),
        "baseline": None, "baseline_at": None, "last": None, "last_at": None,
        "delta": None, "span_h": None, "rate_per_h": None,
        "elapsed_baseline_h": None, "elapsed_last_h": None,
        "points": [
            {"observed_at": r["observed_at"].isoformat(), "value": r["value"], "surface": r["surface"],
             "note": r["note"] or None,
             "elapsed_h": round(hours(pub, r["observed_at"]), 2) if pub else None}
            for r in merged
        ],
        "flags": flags,
        "sources": sorted({s for r in merged for s in r["sources"]}),
    }
    if pub is None:
        flags.append("elapsed_unknown")
    if not nums:
        flags.append("no_numeric")
        return out
    b, l = nums[0], nums[-1]
    out.update(baseline=b["value"], baseline_at=b["observed_at"].isoformat(),
               last=l["value"], last_at=l["observed_at"].isoformat())
    if pub:
        out["elapsed_baseline_h"] = round(hours(pub, b["observed_at"]), 2)
        out["elapsed_last_h"] = round(hours(pub, l["observed_at"]), 2)
    if len(nums) < 2:
        flags.append("level_only")  # 증가분 없음, 현재 수준만
        return out
    out["delta"] = l["value"] - b["value"]  # 누적값은 더하지 않는다
    span = hours(b["observed_at"], l["observed_at"])
    out["span_h"] = round(span, 2)
    out["rate_per_h"] = round(out["delta"] / span, 3) if span > 0 else None
    if len({r["surface"] for r in nums}) > 1:
        flags.append("surface_change")
    pairs = list(zip(nums, nums[1:]))
    if any(n2["value"] < n1["value"] for n1, n2 in pairs):
        flags.append("decrease")
    if any(hours(n1["observed_at"], n2["observed_at"]) > GAP_HOURS for n1, n2 in pairs):
        flags.append("gap_gt_6h")
    if any(n2["value"] == n1["value"] for n1, n2 in pairs[-1:]):
        flags.append("plateau_last")
    return out


def window_compare(series, metric, item_type, channel, window_h, min_n):
    tol = max(0.25, 0.1 * window_h)
    picked, excluded = [], []
    for s in series:
        if s["metric"] != metric or s["item_type"] != item_type or s["channel"] != channel:
            continue
        if s["published_at"] is None:
            excluded.append({"item_id": s["item_id"], "reason": "게시 시각 없음"})
            continue
        best = None
        for p in s["points"]:
            if p["value"] is None or p["elapsed_h"] is None:
                continue
            d = abs(p["elapsed_h"] - window_h)
            if d <= tol and (best is None or d < best[0]):
                best = (d, p)
        if best:
            picked.append({"item_id": s["item_id"], **best[1]})
        else:
            excluded.append({"item_id": s["item_id"], "reason": f"{window_h}h±{tol:g}h 관측 없음(보간 안 함)"})
    surfaces = {p["surface"] for p in picked}
    if len(picked) < min_n:
        verdict = "판단 보류"
        why = f"같은 창 관측 {len(picked)}개 < 최소 {min_n}개"
    elif len(surfaces) > 1:
        verdict = "판단 보류"
        why = "관측 화면(surface)이 섞임"
    else:
        verdict = "가설 후보"
        why = f"같은 창·같은 화면 {len(picked)}개 (조건 그룹별 n은 사람이 확인)"
    return {"metric": metric, "item_type": item_type, "channel": channel, "window_h": window_h, "tolerance_h": tol,
            "verdict": verdict, "reason": why,
            "points": sorted(picked, key=lambda p: -p["value"]), "excluded": excluded}


def analyze(rows, windows, min_n):
    groups = defaultdict(list)
    for r in rows:
        groups[(r["item_id"], r["metric"])].append(r)
    series = [series_summary(k[0], k[1], v) for k, v in sorted(groups.items())]
    comparisons = []
    groups3 = sorted({(s["metric"], s["item_type"], s["channel"]) for s in series})
    for metric, itype, ch in groups3:
        n_items = sum(1 for s in series if (s["metric"], s["item_type"], s["channel"]) == (metric, itype, ch))
        if n_items < 2:
            continue
        for w in windows:
            comparisons.append(window_compare(series, metric, itype, ch, w, min_n))
    any_ok = any(c["verdict"] == "가설 후보" for c in comparisons)
    overall = "가설 후보 창 있음 — 조건 그룹별 n 확인 후 가설로만 쓰고 검증 설계는 ab-testing" if any_ok else \
        "선호·효과 판단 보류 — 같은 조건 관측이 부족함"
    return {"rows": len(rows), "items": len({s['item_id'] for s in series}),
            "series": series, "comparisons": comparisons, "overall": overall,
            "rules": {"min_n": min_n, "windows_h": windows, "gap_h": GAP_HOURS}}


def fmt(v):
    return "—" if v is None else str(v)


def to_markdown(res):
    out = ["# 지표 판독 결과", "",
           f"- 입력: {res['rows']}행, 항목 {res['items']}개",
           f"- 종합: **{res['overall']}**", "",
           "## 항목별 (기준선=첫 숫자 관측, 증가분=마지막−기준선, 누적 합산 안 함)", "",
           "| 항목 | 유형 | 지표 | 기준선 | 마지막 | 증가분 | 시간당 | 게시 후(h) | 플래그 |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in res["series"]:
        el = "—" if s["elapsed_last_h"] is None else f"{fmt(s['elapsed_baseline_h'])}→{s['elapsed_last_h']}"
        out.append(f"| {s['item_id']} | {s['item_type']} | {s['metric']} | {fmt(s['baseline'])} | {fmt(s['last'])} | "
                   f"{fmt(s['delta'])} | {fmt(s['rate_per_h'])} | {el} | {', '.join(s['flags']) or '—'} |")
    out += ["", "## 같은 창 비교 (보간 없음)", ""]
    if not res["comparisons"]:
        out.append("- 비교할 항목이 2개 이상인 지표가 없음")
    for c in res["comparisons"]:
        pts = ", ".join(f"{p['item_id']}={p['value']}({p['elapsed_h']}h,{p['surface']})" for p in c["points"]) or "없음"
        exc = "; ".join(f"{e['item_id']}: {e['reason']}" for e in c["excluded"]) or "없음"
        out.append(f"- {c['metric']}/{c['item_type']}/{c['channel']} {c['window_h']}h±{c['tolerance_h']:g}h → **{c['verdict']}** "
                   f"({c['reason']}). 포함: {pts}. 제외: {exc}")
    notes = [(s["item_id"], s["metric"], p["observed_at"], p["note"]) for s in res["series"]
             for p in s["points"] if p["value"] is None]
    if notes:
        out += ["", "## 미관측(null) 기록", ""]
        out += [f"- {i}/{m} {t}: {n or '사유 없음'}" for i, m, t, n in notes]
    out += ["", "## 플래그 뜻",
            "- baseline_shifted: 첫 관측이 미관측(null) → 첫 숫자부터 기준선",
            "- surface_change: 기준선~마지막 사이 관측 화면이 바뀜 → 증가분에 화면 차이가 섞일 수 있음",
            "- level_only: 숫자 관측 1개 → 증가분 없음",
            "- gap_gt_6h: 관측 사이 6시간 초과 공백",
            "- plateau_last: 마지막 두 관측 값이 같음",
            "- decrease: 누적값 감소 → 입력 오류 후보",
            "- elapsed_unknown: 게시 시각 없음 → 경과 시간·창 비교 제외",
            "- no_numeric: 숫자 관측 없음"]
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("csv")
    ap.add_argument("--format", choices=["md", "json"], default="md")
    ap.add_argument("--windows", default="1,24", help="비교 창(게시 후 시간, 쉼표 구분)")
    ap.add_argument("--min-n", type=int, default=3)
    a = ap.parse_args(argv)
    try:
        windows = [float(x) for x in a.windows.split(",") if x.strip()]
        windows = [int(w) if w.is_integer() else w for w in windows]
        if not windows or any(w <= 0 for w in windows):
            raise InputError("--windows 는 0보다 큰 시간이어야 함")
        if a.min_n < 2:
            raise InputError("--min-n 은 2 이상이어야 함")
        res = analyze(load(a.csv), windows, a.min_n)
    except (InputError, ValueError) as e:
        print(f"입력 오류: {e}", file=sys.stderr)
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1, allow_nan=False) if a.format == "json" else to_markdown(res), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
