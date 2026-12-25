#!/usr/bin/env python3
"""Print first lines that took off (and did not) from the hook case library, closest topic first.

Usage: python3 pick_cases.py "내 문구와 주제" [--platform instagram] [--limit 30] [--cases hook-cases.json]
The library is refreshed every morning by space sites/sns/scripts/hook-cases.py.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

DEFAULT = Path(os.environ.get("HOOK_CASES", Path.home() / ".local/state/sns-daily-collect/hook-cases.json"))


def grams(text: str) -> set[str]:
    words = re.findall(r"[가-힣a-z0-9]+", text.lower())
    return {w[i:i + 2] for w in words for i in range(len(w) - 1)}


def closest(query: str, rows: list[dict], limit: int, platform: str | None = None) -> list[dict]:
    q = grams(query)
    def score(row):
        g = grams(row["text"])
        return len(q & g) / (len(g) ** 0.5 or 1)
    return sorted(rows, key=lambda r: (r["platform"] != platform, -score(r), -r["ratio"]))[:limit]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("query")
    ap.add_argument("--limit", type=int, default=30)
    ap.add_argument("--platform", help="put this platform first, e.g. instagram")
    ap.add_argument("--cases", type=Path, default=DEFAULT)
    args = ap.parse_args()
    if not args.cases.exists():
        print(f"사례 파일이 없습니다: {args.cases}", file=sys.stderr)
        return 1
    lib = json.loads(args.cases.read_text(encoding="utf-8"))
    print(f"기준 시각 {lib['built_at']} · 잘 터진 문구 {len(lib['winners'])}개 · 안 터진 문구 {len(lib['flops'])}개")
    for title, key, limit in (("잘 터진 문구", "winners", args.limit), ("안 터진 문구", "flops", args.limit // 3)):
        print(f"\n## {title} (팔로워 대비 조회수 | 팔로워 | 플랫폼 | 첫 줄 | 링크)")
        for r in closest(args.query, lib[key], limit, args.platform):
            print(f"{r['ratio']}배 | {r['followers']:,} | {r['platform']} | {r['text']} | {r['url']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
