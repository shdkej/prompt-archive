"""Full judged-post list: every post appears once, labelled, whatever the verdict."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar import report_png  # noqa: E402
from market_radar.common import Paths, write_json, write_jsonl  # noqa: E402
from market_radar.pipeline import _topic, batch_dir, write_posts  # noqa: E402
from market_radar.posts import judged_posts, render_posts, verdict_line  # noqa: E402
from market_radar.verify import verify_outputs  # noqa: E402


def setup(d):
    paths = Paths(d, "2026-W52", "c1")
    ids = ["none", "bad", "supply", "hard", "solo"]
    write_jsonl(paths.week_file("filtered"), [
        {"source_id": i, "source": "reddit/r/x", "title": f"title-{i} <script>", "text": f"body-{i}",
         "url": "javascript:alert(1)" if i == "bad" else f"https://example.com/{i}"} for i in ids + ["unjudged"]])
    write_json(batch_dir(paths) / "batch_01.input.json", {"items": [{"source_id": i} for i in ids]})
    base = {"summary_ko": "요약", "signal_type": "pain_point", "wtp_level": "none", "solo_reason_ko": "이유"}
    write_jsonl(paths.week_file("verified"), [
        {**base, "source_id": "solo", "author_role": "end_user", "buildable_by_solo": "yes"},
        {**base, "source_id": "hard", "author_role": "end_user", "buildable_by_solo": "no"},
        {**base, "source_id": "supply", "author_role": "builder", "buildable_by_solo": "yes"}])
    write_jsonl(paths.week_file("extracted"),
                [{"source_id": i} for i in ("solo", "hard", "supply")]
                + [{"source_id": "none", "author_role": "vendor", "note_ko": "광고 글"}])
    return paths


class TestPosts(unittest.TestCase):
    def test_every_judged_post_is_listed_with_its_verdict(self):
        with tempfile.TemporaryDirectory() as d:
            rows = judged_posts(setup(d), ["batch_01"])
        self.assertEqual([r["verdict"] for r in rows], ["solo", "hard", "supply", "failed", "irrelevant"])
        html = render_posts("2026-W52", "c1", rows)
        self.assertEqual(html.count("<article>"), 5)
        for i in ("solo", "hard", "supply", "bad", "none"):
            self.assertIn(f"body-{i}", html)
        self.assertNotIn("unjudged", html)
        self.assertNotIn("<script>", html)
        self.assertNotIn("javascript:", html)
        self.assertIn("광고 글", html)
        self.assertIn("관련 없음 1", verdict_line(rows))

    def test_topic_reaches_the_agent_only_when_required(self):
        self.assertEqual(_topic({"description": "수면", "topic_required": True}), {"topic": "수면"})
        self.assertEqual(_topic({"description": "수면"}), {})

    def test_optional_note_never_fails_a_row(self):
        raw = {"source": "s", "title": "t", "text": "x"}
        for note, want in (("  광고\n글 ", "광고 글"), (3, None), (None, None), ("가" * 500, "가" * 120)):
            out = [{"source_id": "a", "is_relevant": False, "author_role": "vendor", "note_ko": note}]
            r = verify_outputs(out, {"a": raw}, [])
            self.assertEqual((len(r["irrelevant"]), r["failed"]), (1, []))
            self.assertEqual(r["irrelevant"][0].get("note_ko"), want)

    @unittest.skipUnless(report_png.find_chrome(), "chrome not installed")
    def test_pdf(self):
        with tempfile.TemporaryDirectory() as d:
            paths = setup(d)
            ok, detail, rows = write_posts(paths, {"batches": ["batch_01"], "cluster": "c1"})
            self.assertTrue(ok, detail)
            self.assertEqual(paths.posts_pdf.read_bytes()[:4], b"%PDF")


if __name__ == "__main__":
    unittest.main()
