"""One-page HTML digest: escaping, caps, unsafe URLs."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar.report_html import (MAX_DIFFS, MAX_THEMES, MAX_WORKAROUND, MAX_WTP,  # noqa: E402
                                      render_html)

EVIL = '<script>alert(1)</script>"><img src=x onerror=alert(2)>'


def sig(i, wtp="explicit", url=None):
    return {"source_id": f"s{i}", "source": "reddit/r/SaaS", "summary_ko": f"요약 {i} {EVIL}",
            "exact_quote": f"quote {i} " + "x" * 300, "signal_type": "workaround", "wtp_level": wtp,
            "target_persona": EVIL, "persona_basis": "inferred", "current_workaround": "sheet",
            "url": url if url is not None else f"https://example.com/{i}"}


def ctx(n=12):
    return {
        "week": "2026-W52", "cluster": "solo_agent", "status": "DEGRADED", "reasons": [EVIL],
        "counts": {"raw": 100, "fresh": 80, "filter": {"pass": 40}}, "verify": {"verified": n, "dlq": 1},
        "fail_rate": 0.1, "errors": {"src": [EVIL]}, "generated_at": "2026-12-21T03:00:00",
        "verified": [sig(i) for i in range(n)] + [sig(100 + i, wtp="implicit") for i in range(n)],
        "themes": [{"label_ko": f"테마 {i} {EVIL}", "theme_key": f"t{i}", "weeks": i, "authors": i, "mentions": i}
                   for i in range(10)],
        "page_diffs": [{"url": f"https://c.example/{i}", "meta": {"added": ["a"] * 5, "removed": ["b"]}}
                       for i in range(8)],
        "videos": [], "gaps": {"verified": [], "unverifiable": [], "failed": []}, "hook_min_views": 10000,
    }


class TestReportHtml(unittest.TestCase):
    def test_escapes_untrusted_text(self):
        html = render_html(ctx())
        body = html.split("<body>", 1)[1].split("<script>\n(function", 1)[0]
        self.assertNotIn("<script>alert", body)
        self.assertNotIn("<img src=x", body)
        self.assertIn("&lt;script&gt;", body)

    def test_caps_keep_one_page(self):
        html = render_html(ctx(30))
        self.assertEqual(html.count('class="quote"'), MAX_WTP + MAX_WORKAROUND)
        self.assertEqual(html.count("<tr><td>"), MAX_THEMES)
        self.assertIn(f"외 {8 - MAX_DIFFS}건", html)

    def test_unsafe_url_not_linked(self):
        c = ctx(1)
        c["verified"] = [sig(0, url="javascript:alert(1)")]
        self.assertNotIn("javascript:", render_html(c))

    def test_empty_week(self):
        c = ctx(0)
        c["verified"], c["themes"], c["page_diffs"], c["errors"], c["reasons"] = [], [], [], {}, []
        html = render_html(c)
        self.assertIn("이번 주 해당 없음", html)
        self.assertIn('data-fit', html)


if __name__ == "__main__":
    unittest.main()
