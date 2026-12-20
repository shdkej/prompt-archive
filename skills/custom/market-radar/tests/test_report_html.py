"""One-page HTML digest: escaping, caps, unsafe URLs."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar.report_html import MAX_CATS, MAX_DIFFS, MAX_SIGNALS, MAX_SUPPLY, render_html  # noqa: E402

EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(2)>'


def sig(i, wtp="explicit", url=None, role="end_user", fit="yes"):
    return {"author_role": role, "buildable_by_solo": fit, "solo_reason_ko": EVIL, "theme_category": "t1","source_id": f"s{i}", "source": "reddit/r/SaaS", "summary_ko": f"요약 {i} {EVIL}",
            "exact_quote": f"quote {i} " + "x" * 300, "signal_type": "workaround", "wtp_level": wtp,
            "target_persona": EVIL, "persona_basis": "inferred", "current_workaround": "sheet",
            "url": url if url is not None else f"https://example.com/{i}"}


def ctx(n=12):
    return {
        "week": "2026-W52", "cluster": "solo_agent", "status": "DEGRADED", "reasons": [EVIL],
        "counts": {"raw": 100, "fresh": 80, "agent_items": 60, "filter": {"pass": 40}},
        "verify": {"verified": n, "dlq": 1},
        "fail_rate": 0.1, "errors": {"src": [EVIL]}, "generated_at": "2026-12-21T03:00:00",
        "verified": [sig(i) for i in range(n)] + [sig(100 + i, wtp="implicit") for i in range(n)]
        + [sig(200 + i, role="builder") for i in range(n)] + [sig(300 + i, fit="no") for i in range(n)],
        "categories": [{"key": f"t{i}", "label_ko": f"테마 {i} {EVIL}", "weeks": 2, "demand_authors": 10 - i,
                        "source_types": 2, "demand_mentions": 10, "supply": 1, "wtp_explicit": 1, "solo_yes": 1,
                        "this_week": 1, "star": i < 2, "next_action": EVIL} for i in range(10)],
        "category_weeks": ["2026-W49", "2026-W50", "2026-W51", "2026-W52"],
        "panel": {"n": 20, "relevant": 4, "regex_caught": 2, "by_source": {},
                  "roles": {"end_user": 10, "builder": 5, "vendor": 1, "unclear": 4}},
        "page_diffs": [{"url": f"https://c.example/{i}", "meta": {"added": ["a"] * 5, "removed": ["b"]}}
                       for i in range(8)],
        "videos": [], "gaps": {"verified": [], "unverifiable": [], "failed": []}, "hook_min_views": 10000,
    }


class TestReportMd(unittest.TestCase):
    def test_demand_supply_split_and_panel(self):
        from market_radar.report import render_report
        c = ctx(2)
        c.update({"counts": {"raw": 1, "duplicate": 0, "fresh": 1, "agent_items": 1,
                             "filter": {"pass": 1, "selected_random": 1, "selected_ranked": 0}},
                  "verify": {"verified": 8, "irrelevant": 0, "dlq": 0}, "dlq": [], "per_source_raw": {},
                  "feedback": {}, "youtube_quota_units": 0, "lang_share": {"ko": 0, "en": 1}})
        md = render_report(c)
        self.assertIn("## 이번 주 판단", md)
        self.assertIn("1인 빌드 가능 (4)", md)  # 2 explicit + 2 implicit end_user fit=yes
        self.assertIn("만드는 사람·판매자 글 (2)", md)
        self.assertIn("<details>", md)
        self.assertIn("무작위 표본 20건 중 관련 신호 4건", md)


class TestReportHtml(unittest.TestCase):
    def test_escapes_untrusted_text(self):
        html = render_html(ctx())
        body = html.split("<body>", 1)[1].split("<script>\n(function", 1)[0]
        self.assertNotIn("<script>alert", body)
        self.assertNotIn("<img src=x", body)
        self.assertIn("&lt;script&gt;", body)

    def test_caps_keep_one_page(self):
        html = render_html(ctx(30))
        self.assertEqual(html.count('class="quote"'), MAX_SIGNALS)
        self.assertEqual(html.count("<tr><td>"), MAX_CATS)
        self.assertLessEqual(html.count("만드는 사람</span>"), MAX_SUPPLY)
        self.assertIn(f"외 {8 - MAX_DIFFS}건", html)

    def test_unsafe_url_not_linked(self):
        c = ctx(1)
        c["verified"] = [sig(0, url="javascript:alert(1)")]
        self.assertNotIn("javascript:", render_html(c))

    def test_empty_week(self):
        c = ctx(0)
        c["verified"], c["categories"], c["page_diffs"], c["errors"], c["reasons"] = [], [], [], {}, []
        c["panel"] = {"n": 0, "relevant": 0, "regex_caught": 0, "by_source": {}, "roles": {}}
        html = render_html(c)
        self.assertIn("이번 주 해당 없음", html)
        self.assertIn('data-fit', html)


if __name__ == "__main__":
    unittest.main()
