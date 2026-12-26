#!/usr/bin/env python3
"""Check an A4 (a4-v1) Infinity HTML report before it is attached to a Linear issue.

Research reports are checked in full. Pass --kind result for implementation, design or operations
reports, which need no case table or external sources. Page overflow is measured at render time by
workspace-maestro/scripts/linear_extra.py.
"""

from __future__ import annotations

import argparse
import re
import sys
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

VOID = {"meta", "img", "br", "hr", "link", "input", "col", "source", "wbr"}
COMMON_PARTS = ("answer", "decide", "findings", "apply")
RESEARCH_PARTS = ("cases", "unknown", "sources")
# Role opinions and the work log, kept in <section class="record"> below the A4 page.
RECORD_PARTS = ("roles", "log")
# Bookkeeping the reader cannot use on the A4 page. It belongs in the record section.
INTERNAL = {
    "로컬 경로": r"/home/|/tmp/|\b(?:work|final|outputs)/\S+",
    "검증 기록": r"\bRed\b|\bPASS\b|validate_\w+|\.csv\b.*판정|matrix\.\w+",
    "기준 코드": r"\b[MS]\d\b",
    "실행 메타": r"서브에이전트|세션 ID|실행 방식:|Archive Card",
}


class ReportParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.version: str | None = None
        self.stack: list[tuple[str, str | None]] = []
        self.pages = 0
        self.record_depth: int | None = None
        self.parts: dict[str, list[str]] = {}
        self.items: dict[str, int] = {}
        self.links: set[str] = set()
        self.text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if tag == "html":
            self.version = values.get("data-infinity-report")
        if tag == "section" and "page" in (values.get("class") or "").split():
            self.pages += 1
        if tag == "section" and "record" in (values.get("class") or "").split() and self.record_depth is None:
            self.record_depth = len(self.stack)
        part = values.get("data-part")
        if part:
            self.parts.setdefault(part, [])
        if tag in ("li", "tr"):
            for name in {p for _, p in self.stack if p}:
                self.items[name] = self.items.get(name, 0) + 1
        if tag == "a" and self.record_depth is None and (values.get("href") or "").startswith("http"):
            self.links.add(values["href"] or "")
        if tag not in VOID:
            self.stack.append((tag, part))

    def handle_endtag(self, tag: str) -> None:
        for index in range(len(self.stack) - 1, -1, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                if self.record_depth is not None and index <= self.record_depth:
                    self.record_depth = None
                break

    def handle_data(self, data: str) -> None:
        if any(tag in ("style", "script", "title") for tag, _ in self.stack):
            return
        if self.record_depth is None:
            self.text.append(data)
        for name in {p for _, p in self.stack if p}:
            self.parts[name].append(data)


def squeeze(chunks: list[str]) -> str:
    return re.sub(r"\s+", " ", unescape(" ".join(chunks))).strip()


def check(html: str, kind: str = "research") -> list[str]:
    report = ReportParser()
    report.feed(html)
    text = squeeze(report.text)
    errors: list[str] = []

    if report.version != "a4-v1":
        errors.append("A4 양식이 아님: assets/report-template.html(a4-v1)로 다시 작성")
    if report.pages != 1:
        errors.append(f"A4 한 장이어야 함 (현재 {report.pages}장)")
    if re.search(r"{{.*?}}", html, flags=re.S):
        errors.append("채우지 않은 {{...}} 자리가 남음")

    for name in COMMON_PARTS + RECORD_PARTS + (RESEARCH_PARTS if kind == "research" else ()):
        if not squeeze(report.parts.get(name, [])):
            errors.append(f'빠진 내용: data-part="{name}"')

    if kind == "research":
        if report.items.get("findings", 0) < 3:
            errors.append("핵심 근거가 3개보다 적음")
        if report.items.get("cases", 0) < 4:
            errors.append("사례·비교가 3개보다 적음 (표는 머리행 제외 3행 이상)")
        if len(report.links) < 3:
            errors.append("서로 다른 출처 링크가 3개보다 적음")
        if len(text) < 1100:
            errors.append(f"본문이 얇음 ({len(text)}자, 1100자 이상): 구체 사실·사례·적용을 보강")

    for label, pattern in INTERNAL.items():
        found = re.search(pattern, text)
        if found:
            errors.append(f"내부 기록이 본문에 있음({label}): {found.group(0)[:40]}")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--kind", choices=("research", "result"), default="research")
    args = parser.parse_args()
    errors = check(args.report.read_text(encoding="utf-8"), args.kind)
    if errors:
        print("FAIL", file=sys.stderr)
        for error in errors:
            print(f"- {error}", file=sys.stderr)
        return 1
    print(f"PASS A4 report: {args.report}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
