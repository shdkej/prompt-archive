"""PNG render: Chrome-dependent cases skip when Chrome is absent."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar import report_png  # noqa: E402


class TestReportPng(unittest.TestCase):
    def test_no_chrome_is_a_soft_failure(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(report_png, "find_chrome", return_value=None):
            ok, detail = report_png.render_png(Path(d) / "a.html", Path(d) / "a.png")
        self.assertFalse(ok)
        self.assertIn("chrome_not_found", detail)

    @unittest.skipUnless(report_png.find_chrome(), "chrome not installed")
    def test_fit_and_overflow(self):
        page = ('<html><body><main id="s" style="height:100px;overflow:hidden">{}</main><script>'
                "var s=document.getElementById('s');document.documentElement.setAttribute('data-fit',"
                "s.scrollHeight>s.clientHeight+1?'overflow':'ok')</script></body></html>")
        with tempfile.TemporaryDirectory() as d:
            for body, want in (("hi", "ok"), ("<p>x</p>" * 500, "overflow")):
                h = Path(d) / "p.html"
                h.write_text(page.format(body), encoding="utf-8")
                made, detail = report_png.render_png(h, Path(d) / "p.png")
                self.assertTrue(made)
                self.assertEqual(detail, want)
                self.assertGreater((Path(d) / "p.png").stat().st_size, 0)


if __name__ == "__main__":
    unittest.main()
