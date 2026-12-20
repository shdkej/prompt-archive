"""Offline tests: invariants, prefilter, diff, gaps, and a full collect->verify->report cycle."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from market_radar import fetchers as F  # noqa: E402
from market_radar import pipeline  # noqa: E402
from market_radar.common import Paths, normalize  # noqa: E402
from market_radar.fetchers import diff_text, make_item  # noqa: E402
from market_radar.prefilter import classify, compile_filters, run_prefilter, wtp_regexes  # noqa: E402
from market_radar.verify import locate_quote, verify_gaps, verify_outputs  # noqa: E402

CFG = yaml.safe_load((ROOT / "targets.example.yaml").read_text(encoding="utf-8"))
FILTERS = compile_filters(CFG)

TEXT_EN = ("I have been manually copying invoices into a spreadsheet every Friday. "
           "Honestly I'd pay for a tool that just syncs Stripe to my bookkeeping, "
           "QuickBooks is too bloated for a solo founder.")


def item(sid="rd_1", text=TEXT_EN, kind="post", **kw):
    it = make_item(source_id=sid, source="reddit/r/SaaS", kind=kind,
                   url=f"https://example.com/{sid}", text=text, title=kw.pop("title", "help"),
                   author=kw.pop("author", "alice"), **kw)
    it["filter"] = {"decision": "pass", "groups": [], "audit_sample": False}
    return it


def good_row(sid="rd_1", **kw):
    row = {"source_id": sid, "is_relevant": True, "signal_type": "workaround",
           "wtp_level": "explicit",
           "exact_quote": "Honestly I’d pay for a tool that just syncs Stripe to my bookkeeping",
           "target_persona": "solo founder", "persona_basis": "quoted",
           "current_workaround": "spreadsheet", "summary_ko": "수작업 장부 정리",
           "theme_key": "stripe-bookkeeping-sync", "theme_label_ko": "결제-장부 동기화"}
    row.update(kw)
    return row


class TestNormalizeAndQuote(unittest.TestCase):
    def test_curly_quotes_and_space(self):
        self.assertEqual(normalize("I’d  pay for"), "i'd pay for")

    def test_locate(self):
        self.assertIsNotNone(locate_quote("QUICKBOOKS is too   bloated", TEXT_EN))
        self.assertIsNone(locate_quote("QuickBooks is too expensive", TEXT_EN))


class TestVerify(unittest.TestCase):
    def run_v(self, rows, inputs=None):
        inputs = inputs or {"rd_1": item()}
        return verify_outputs(rows, inputs, wtp_regexes(FILTERS))

    def test_pass_and_url_injected(self):
        r = self.run_v([good_row()])
        self.assertEqual(len(r["verified"]), 1)
        v = r["verified"][0]
        self.assertEqual(v["url"], "https://example.com/rd_1")
        self.assertEqual(v["wtp_level"], "explicit")

    def test_fabricated_quote(self):
        r = self.run_v([good_row(exact_quote="I would happily pay $50 a month for this tool")])
        self.assertEqual(r["failed"][0]["reasons"], ["quote_not_in_source"])

    def test_unknown_and_duplicate_ids(self):
        r = self.run_v([good_row(), good_row(), good_row(sid="rd_999")])
        reasons = [f["reasons"] for f in r["failed"]]
        self.assertIn(["source_id_duplicate"], reasons)
        self.assertIn(["source_id_unknown"], reasons)

    def test_url_forbidden_and_enum(self):
        r = self.run_v([good_row(url="https://x", signal_type="vibes")])
        self.assertIn("url_field_forbidden", r["failed"][0]["reasons"])
        self.assertIn("signal_type_enum", r["failed"][0]["reasons"])

    def test_short_quote(self):
        r = self.run_v([good_row(exact_quote="to my")])
        self.assertEqual(r["failed"][0]["reasons"], ["quote_too_short"])

    def test_wtp_downgrade(self):
        r = self.run_v([good_row(exact_quote="QuickBooks is too bloated for a solo founder")])
        self.assertEqual(r["verified"][0]["wtp_level"], "implicit")
        self.assertIn("wtp_downgraded_no_regex_match", r["verified"][0]["flags"])

    def test_missing(self):
        r = self.run_v([], {"rd_1": item(), "rd_2": item("rd_2")})
        self.assertEqual(r["missing_ids"], ["rd_1", "rd_2"])

    def test_irrelevant(self):
        r = self.run_v([{"source_id": "rd_1", "is_relevant": False}])
        self.assertEqual(len(r["irrelevant"]), 1)


class TestPrefilter(unittest.TestCase):
    def test_decisions(self):
        self.assertEqual(classify(item(text="short"), FILTERS)[0], "short")
        self.assertEqual(classify(item(), FILTERS)[0], "pass")
        noise = item(text=TEXT_EN + " use my referral code please")
        self.assertEqual(classify(noise, FILTERS)[0], "noise")
        plain = item(text="Here is my weekly update about the weather and my cat, nothing else to add here at all.")
        self.assertEqual(classify(plain, FILTERS)[0], "no_signal")
        ko = item(text="매번 수동으로 엑셀에 정리하는데 자동화 하고 싶어요 방법이 있을까요 정말 힘듭니다")
        self.assertEqual(classify(ko, FILTERS)[0], "pass")

    def test_audit_and_cap(self):
        items = [item(f"rd_{i}") for i in range(5)]
        items += [item(f"rd_n{i}", text="Nothing relevant here, just chatting about weekend plans and the football game tonight.")
                  for i in range(20)]
        q, st = run_prefilter(items, FILTERS, max_llm=3, audit_rate=0.1, seed="w")
        self.assertEqual(st["over_cap"], 2)
        self.assertEqual(st["audit_sample"], 2)
        self.assertEqual(len(q), 5)


class TestDiff(unittest.TestCase):
    def test_diff(self):
        a, r = diff_text("Free plan\nPro $10/mo\nTeam", "Free plan\nPro $12/mo\nTeam\nEnterprise")
        self.assertEqual(a, ["Pro $12/mo", "Enterprise"])
        self.assertEqual(r, ["Pro $10/mo"])


class TestGaps(unittest.TestCase):
    def setUp(self):
        self.videos = [{"query": "q", "title": "자동화 꿀팁", "description": "노션 사용법",
                        "transcript_full": "오늘은 노션으로 할일을 정리합니다"}]
        mk = lambda cid, t: {"source_id": cid, "text": t, "url": "u", "score": 3, "meta": {"query": "q"}}
        self.comments = {"ytc_1": mk("ytc_1", "세금계산서 발행도 자동화 되나요?"),
                         "ytc_2": mk("ytc_2", "세금계산서는 어떻게 하나요"),
                         "ytc_3": mk("ytc_3", "노션 템플릿 있나요?")}

    def test_ok(self):
        r = verify_gaps([{"query": "q", "topic_keyword": "세금계산서", "comment_ids": ["ytc_1", "ytc_2"]}],
                        self.videos, self.comments)
        self.assertEqual(len(r["verified"]), 1)

    def test_keyword_in_video(self):
        r = verify_gaps([{"query": "q", "topic_keyword": "노션", "comment_ids": ["ytc_3", "ytc_1"]}],
                        self.videos, self.comments)
        self.assertEqual(len(r["verified"]), 0)

    def test_one_comment(self):
        r = verify_gaps([{"query": "q", "topic_keyword": "세금계산서", "comment_ids": ["ytc_1", "ytc_1"]}],
                        self.videos, self.comments)
        self.assertIn("fewer_than_2_comments", r["failed"][0]["reasons"])

    def test_no_transcript_unverifiable(self):
        self.videos[0]["transcript_full"] = None
        r = verify_gaps([{"query": "q", "topic_keyword": "세금계산서", "comment_ids": ["ytc_1", "ytc_2"]}],
                        self.videos, self.comments)
        self.assertEqual(len(r["unverifiable"]), 1)


class TestPipelineCycle(unittest.TestCase):
    """collect (fetchers mocked) -> agent writes outputs -> verify(retry) -> report -> next week dedupe."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = {"runtime": {"batch_size": 2, "audit_sample_rate": 0, "max_llm_items_per_run": 10,
                                "circuit_breaker": {"min_raw_fetched": 1}},
                    "filters": CFG["filters"],
                    "clusters": {"solo_agent": {"hacker_news": {"queries": ["x"]}}}}
        self.items = [make_item(source_id=f"hn_{i}", source="hn", kind="comment",
                                url=f"https://news.ycombinator.com/item?id={i}", text=TEXT_EN + f" #{i}",
                                author=f"u{i}") for i in range(3)]

    def tearDown(self):
        self.tmp.cleanup()

    def _collect(self, week):
        paths = Paths(self.tmp.name, week)
        with mock.patch.object(F, "fetch_hn", return_value=F.FetchResult("hn", items=[dict(i) for i in self.items])):
            return paths, pipeline.collect(self.cfg, paths, "solo_agent")

    def test_cycle(self):
        paths, m = self._collect("2026-W51")
        self.assertEqual(m["batches"], ["batch_01", "batch_02"])
        bd = pipeline.batch_dir(paths)
        # batch_01: one good, one fabricated; batch_02: missing file
        (bd / "batch_01.output.json").write_text(json.dumps({"items": [
            good_row("hn_0"), good_row("hn_1", exact_quote="I love paying for software every month")]}))
        m = pipeline.verify(self.cfg, paths)
        self.assertEqual(m["stage"], "retry_pending")
        retry = json.loads((bd / "retry_01.input.json").read_text())
        self.assertEqual(sorted(x["source_id"] for x in retry["items"]), ["hn_1", "hn_2"])
        (bd / "retry_01.output.json").write_text(json.dumps({"items": [
            good_row("hn_1"), {"source_id": "hn_2", "is_relevant": False}]}))
        m = pipeline.verify(self.cfg, paths)
        self.assertEqual(m["verify"]["verified"], 2)
        self.assertEqual(m["verify"]["dlq"], 0)
        r = pipeline.report(self.cfg, paths, None)
        self.assertEqual(r["status"], "OK")
        md = paths.report.read_text()
        self.assertIn("https://news.ycombinator.com/item?id=0", md)
        self.assertIn("<!-- sid:hn_0 src:hn -->", md)
        page = paths.report_html.read_text()
        self.assertIn("2026-W51", page)
        self.assertIn("https://news.ycombinator.com/item?id=0", page)
        # next week: same items are seen -> nothing new
        paths2, m2 = self._collect("2026-W52")
        self.assertEqual(m2["counts"]["fresh"], 0)
        self.assertEqual(m2["counts"]["duplicate"], 3)

    def test_unanswered_retry_goes_to_dlq(self):
        paths, _ = self._collect("2026-W51")
        r = pipeline.report(self.cfg, paths, None)  # agent wrote nothing at all
        self.assertEqual(r["status"], "DEGRADED")
        self.assertEqual(len(list(paths.week_file("dlq").read_text().splitlines())), 3)

    def test_late_batch_and_retry_counted_once(self):
        paths, _ = self._collect("2026-W51")
        bd = pipeline.batch_dir(paths)
        self.assertEqual(pipeline.verify(self.cfg, paths)["stage"], "retry_pending")  # nothing written yet
        rows = {"hn_0": good_row("hn_0"), "hn_1": good_row("hn_1"), "hn_2": {"source_id": "hn_2", "is_relevant": False}}
        for b in ("batch_01", "batch_02", "retry_01"):  # agent writes late batch files and the retry
            inp = json.loads((bd / f"{b}.input.json").read_text())
            (bd / f"{b}.output.json").write_text(json.dumps({"items": [rows[x["source_id"]] for x in inp["items"]]}))
        m = pipeline.verify(self.cfg, paths)
        self.assertEqual((m["verify"]["verified"], m["verify"]["irrelevant"], m["verify"]["dlq"]), (2, 1, 0))


    def test_signal_items_survive_per_source_cap(self):
        noise = [make_item(source_id=f"hn_n{i}", source="hn", kind="comment", url=f"https://x/{i}",
                           text="A perfectly ordinary comment about the weather and nothing else. " * 2 + str(i),
                           author=f"n{i}") for i in range(5)]
        self.cfg["runtime"]["max_raw_items_per_source"] = 3
        paths = Paths(self.tmp.name, "2026-W51")
        with mock.patch.object(F, "fetch_hn", return_value=F.FetchResult("hn", items=noise + [dict(i) for i in self.items])):
            m = pipeline.collect(self.cfg, paths, "solo_agent")
        kept = [json.loads(l)["source_id"] for l in paths.week_file("filtered").read_text().splitlines()]
        self.assertEqual(kept, ["hn_0", "hn_1", "hn_2"])  # signal items first, noise cut by the cap
        self.assertEqual(m["counts"]["over_raw_cap"], 5)


class FakeResp:
    def __init__(self, data, status=200):
        self.status_code, self._d = status, data
        self.headers = {"content-type": "application/json; charset=utf-8"}

    def json(self):
        return self._d


class TestArcticShift(unittest.TestCase):
    def test_paging_skips_and_urls(self):
        calls = []

        def get(url, params=None, **kw):
            calls.append((url.rsplit("/", 2)[-2], dict(params)))
            if "/posts/" in url:
                if "before" not in params:  # first page full -> page again with before
                    rows = [{"id": f"p{i}", "author": "a", "created_utc": str(1000 - i), "title": f"t{i}",
                             "selftext": "body"} for i in range(100)]
                    rows[0]["selftext"] = "[removed]"
                    rows[1]["author"] = "AutoModerator"
                    return FakeResp({"data": rows})
                return FakeResp({"data": [{"id": "p_last", "author": "b", "created_utc": "800", "title": "x",
                                           "selftext": "y"}]})
            return FakeResp({"data": [{"id": "c1", "author": "c", "created_utc": "900", "body": "hello",
                                       "link_id": "t3_p5"}, {"id": "c2", "author": "d", "body": "[deleted]"}]})

        http = mock.Mock(get=get)
        with mock.patch.dict("os.environ", {}, clear=True):
            res = F.fetch_reddit([{"subreddit": "SaaS", "max_posts": 150, "max_comments": 50}], http, 10)
        self.assertEqual(res.errors, [])
        posts = [i for i in res.items if i["kind"] == "post"]
        self.assertEqual(len(posts), 99)  # 101 fetched, [removed] and AutoModerator dropped, no cap in fetcher
        self.assertEqual(posts[0]["source_id"], "rd_p2")
        self.assertEqual(calls[1][1]["before"], 901)
        c = [i for i in res.items if i["kind"] == "comment"]
        self.assertEqual([i["source_id"] for i in c], ["rdc_c1"])
        self.assertEqual(c[0]["url"], "https://www.reddit.com/r/SaaS/comments/p5/_/c1/")

    def test_error_payload_is_source_error(self):
        http = mock.Mock(get=lambda url, params=None, **kw: FakeResp({"error": "Timeout"}))
        with mock.patch.object(F.time, "sleep") as slept:
            res = F.fetch_reddit([{"subreddit": "SaaS"}], http, 10, backend="arctic_shift")
        slept.assert_called_once_with(10)  # one retry, then a source error
        self.assertEqual(res.items, [])
        self.assertIn("Timeout", res.errors[0])


if __name__ == "__main__":
    unittest.main()
