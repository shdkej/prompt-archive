"""Phrase bank: invented, duplicated and sourceless rows must be rejected."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar import phrases  # noqa: E402
from market_radar.__main__ import main  # noqa: E402
from market_radar.common import Paths, write_json, write_jsonl  # noqa: E402
from market_radar.fetchers import make_item  # noqa: E402

WEEK = "2026-W52"


def item(sid, text, kind="comment", title="", url=None):
    return make_item(source_id=sid, source="reddit/r/minimalism", kind=kind,
                     url=f"https://example.com/{sid}" if url is None else url,
                     text=text, title=title, author="a")


def row(sid, quote, polarity="like", **kw):
    return {"source_id": sid, "polarity": polarity, "exact_quote": quote, "gloss_ko": "번역", **kw}


class CheckTest(unittest.TestCase):
    TEXT = ("Decluttering my desk made mornings so much calmer. I still struggle to keep my phone away "
            "at night. Deleting social apps gave me two free hours.")

    def setUp(self):
        self.raw = {"a": item("a", self.TEXT, title="Only in the parent post title here"),
                    "n": item("n", self.TEXT, url=""),
                    "p": item("p", "body text", kind="post", title="A post title about my minimal routine")}

    def run_rows(self, *rows, ids=("a", "n", "p")):
        return phrases.check([(r, set(ids)) for r in rows], self.raw)

    def reason(self, *rows, **kw):
        return self.run_rows(*rows, **kw)[1][-1]["reasons"]

    def test_accepts_verbatim_and_injects_url(self):
        ok, bad = self.run_rows(row("a", "made mornings so much calmer"))
        self.assertEqual((len(ok), bad, ok[0]["url"]), (1, [], "https://example.com/a"))

    def test_post_title_counts(self):
        self.assertEqual(len(self.run_rows(row("p", "A post title about my minimal routine"))[0]), 1)

    def test_one_changed_word(self):
        self.assertEqual(self.reason(row("a", "made mornings so much quieter")), ["quote_not_in_source"])

    def test_unknown_source_and_wrong_batch(self):
        q = "made mornings so much calmer"
        self.assertEqual(self.reason(row("zz", q)), ["source_id_unknown"])
        self.assertEqual(self.reason(row("a", q), ids=("p",)), ["source_id_unknown"])

    def test_source_without_url(self):
        self.assertEqual(self.reason(row("n", "made mornings so much calmer")), ["source_url_missing"])

    def test_duplicate_and_contained(self):
        q = "Decluttering my desk made mornings so much calmer"
        self.assertEqual(self.reason(row("a", q), row("a", q.upper())), ["duplicate_quote"])
        self.assertEqual(self.reason(row("a", q), row("a", "made mornings so much calmer")), ["duplicate_quote"])

    def test_third_row_of_one_source(self):
        rows = [row("a", "made mornings so much calmer"), row("a", "struggle to keep my phone away"),
                row("a", "Deleting social apps gave me two free hours")]
        self.assertEqual(self.reason(*rows), ["source_limit"])

    def test_comment_title_is_not_the_customer(self):
        self.assertEqual(self.reason(row("a", "Only in the parent post title here")), ["quote_not_in_source"])

    def test_url_field_polarity_and_length(self):
        q = "made mornings so much calmer"
        self.assertEqual(self.reason(row("a", q, url="https://x")), ["url_field_forbidden"])
        self.assertEqual(self.reason(row("a", q, "love")), ["polarity_enum"])
        self.assertEqual(self.reason(row("a", "so calmer")), ["quote_too_short"])


class ExitCodeTest(unittest.TestCase):
    def run_bank(self, likes, struggles):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            (home / "config").mkdir()
            write_json(home / "config" / "targets.yaml", {"clusters": {"m": {}}})
            paths = Paths(home, WEEK, "m")
            n = likes + struggles
            write_jsonl(paths.week_file("raw"),
                        [item(f"s{i}", f"My phone habit entry number {i:04d} ends here.") for i in range(n)])
            args = ["--home", tmp, "--week", WEEK, "--cluster", "m", "--env-file", str(home / "none")]
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["phrases", "prepare", *args]), 0)
            d = phrases.phrase_dir(paths)
            for inp in d.glob("batch_*.input.json"):
                ids = [x["source_id"] for x in json.loads(inp.read_text())["items"]]
                write_json(inp.with_name(inp.name.replace("input", "output")), {"items": [
                    row(s, f"My phone habit entry number {int(s[1:]):04d} ends here",
                        "like" if int(s[1:]) < likes else "struggle") for s in ids]})
            with contextlib.redirect_stdout(io.StringIO()):
                return main(["phrases", "verify", *args])

    def test_99_is_short(self):
        self.assertEqual(self.run_bank(30, 69), 10)

    def test_100_passes(self):
        self.assertEqual(self.run_bank(30, 70), 0)

    def test_29_likes_is_short(self):
        self.assertEqual(self.run_bank(29, 91), 10)


if __name__ == "__main__":
    unittest.main()
