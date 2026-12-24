#!/usr/bin/env python3
"""후킹 점수 순위와 조회수 순위를 비교한다. CSV 열: id,platform,score,views,age_days,saves"""
import csv
import sys


def ranks(values):
    """큰 값이 1위. 동점은 평균 순위."""
    order = sorted(values, reverse=True)
    return [order.index(v) + (order.count(v) + 1) / 2 for v in values]


def pearson(x, y):
    mx, my = sum(x) / len(x), sum(y) / len(y)
    num = sum((a - mx) * (b - my) for a, b in zip(x, y))
    den = (sum((a - mx) ** 2 for a in x) * sum((b - my) ** 2 for b in y)) ** 0.5
    return num / den if den else float("nan")


def main(path):
    with open(path, encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["score"] and r["views"]]
    for platform in sorted({r["platform"] for r in rows}):
        group = [r for r in rows if r["platform"] == platform]
        if len(group) < 3:
            print(f"{platform}: {len(group)}건, 비교 불가")
            continue
        sr = ranks([float(r["score"]) for r in group])
        vr = ranks([float(r["views"]) for r in group])
        print(f"\n## {platform} ({len(group)}건) Spearman={pearson(sr, vr):.2f}")
        print("| id | 점수 | 점수 순위 | 조회수 | 조회 순위 | 경과일 |")
        print("|---|---:|---:|---:|---:|---:|")
        for r, a, b in sorted(zip(group, sr, vr), key=lambda t: t[1]):
            print(f"| {r['id']} | {r['score']} | {a:g} | {r['views']} | {b:g} | {r.get('age_days', '')} |")


if __name__ == "__main__":
    main(sys.argv[1])
