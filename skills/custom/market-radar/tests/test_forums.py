"""Forum collectors (Discourse, GeekNews Ask, OKKY) and the reserved forum share."""

import datetime as dt
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from market_radar import community as C  # noqa: E402
from market_radar.prefilter import compile_filters, select_for_agent  # noqa: E402
from test_community import FakeHttp  # noqa: E402

NOW = dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
ALLOW = "User-agent: *\nAllow: /"
DAY = "2026-12-26T01:00:00.000Z"


def dpost(n, text, **kw):
    return {"id": 900 + n, "post_number": n, "username": f"u{n}", "cooked": f"<p>{text}</p>", "created_at": DAY, **kw}


class Forums(unittest.TestCase):
    def test_discourse_posts_replies_and_window(self):
        topics = [{"id": 5, "title": "t", "created_at": DAY, "posts_count": 6},
                  {"id": 4, "title": "old", "created_at": "2026-11-01T00:00:00Z", "posts_count": 50},
                  {"id": 3, "title": "pin", "created_at": DAY, "pinned": True, "posts_count": 9}]
        topic = {"id": 5, "title": "Agent handoff", "posts_count": 6, "post_stream": {"posts": [
            dpost(1, "The handoff keeps failing"), dpost(2, "Same here, I check it by hand"),
            dpost(3, "Official staff answer here", staff=True), dpost(4, "spam link spam link", hidden=True),
            dpost(5, "This post was flagged by the community and is temporarily hidden."), dpost(6, "ok")]}}
        http = FakeHttp({"/robots.txt": ALLOW, "latest.json": json.dumps({"topic_list": {"topics": topics}}),
                         "/t/5.json": json.dumps(topic)})
        res = C.fetch_community({"site": "discourse", "name": "n8n-forum", "host": "f.test",
                                 "categories": ["questions/12"]}, http, 50, now=NOW)
        self.assertEqual(res.errors, [])
        self.assertEqual([(i["source"], i["kind"], i["text"]) for i in res.items],
                         [("community/n8n-forum", "post", "The handoff keeps failing"),
                          ("community/n8n-forum", "comment", "Same here, I check it by hand")])
        self.assertEqual(res.items[0]["score"], 5)
        self.assertEqual(res.items[1]["meta"]["parent"], res.items[0]["source_id"])

    def test_geeknews_ask(self):
        row = ("<div class='topic_row' data-topic-state-id='7'><h2 class='topic-title-heading'>Ask GN: 설치가 안 늘어요</h2>"
               "<a href='/@kim'>kim</a><time datetime=\"2026-12-20T19:42:12+09:00\"></time>"
               "<a data-topic-comment-count='1'>댓글 1개</a></div>")
        page = ("<div id='topic_contents'><p>노출은 늘었는데 설치가 그대로입니다</p></div><!-- comments -->"
                "<div class=comment_row id=cid8 data-comment-state-id='8'><a href=\"/@lee\">lee</a>"
                "<time datetime=\"2026-12-21T09:37:05+09:00\"></time><div class=commentTD>"
                "<span id='contents8' class='comment_contents'><p>광고를 태워봤지만 중단했습니다</p></span></div></div>")
        http = FakeHttp({"/robots.txt": ALLOW, "/ask": row, "topic?id=7": page})
        res = C.fetch_community({"site": "geeknews_ask", "days": 30}, http, 50, now=NOW)
        self.assertEqual(res.errors, [])
        self.assertEqual([(i["kind"], i["text"]) for i in res.items],
                         [("post", "노출은 늘었는데 설치가 그대로입니다"), ("comment", "광고를 태워봤지만 중단했습니다")])
        self.assertIn("markup changed", C.fetch_community(
            {"site": "geeknews_ask"}, FakeHttp({"/robots.txt": ALLOW, "/ask": "<p>x</p>"}), 5, now=NOW).errors[0])

    def test_okky_nested_comments(self):
        def note(n, text, kids=()):
            return {"@type": "Comment", "url": f"https://okky.kr/spaces/codex/9#note-{n}", "text": text,
                    "datePublished": "2026-12-27T10:59:06+09:00", "author": {"name": "a"}, "comment": list(kids)}
        ld = json.dumps({"@context": "https://schema.org", "@type": "DiscussionForumPosting", "headline": "비용 고민",
                         "text": "에이전트 비용이 너무 커요", "datePublished": "2026-12-27T10:37:42+09:00", "commentCount": 2,
                         "comment": [note(1, "저도 한도를 걸어두고 씁니다", [note(2, "한도는 어디서 거시나요?")])]},
                        ensure_ascii=False, separators=(",", ":"))
        page = f'<script>self.__next_f.push([1,{json.dumps("52:T1," + ld, ensure_ascii=False)}])</script>'
        http = FakeHttp({"/robots.txt": ALLOW, "/spaces/codex/9": page, "/spaces/codex": '<a href="/spaces/codex/9?topic=x">'})
        res = C.fetch_community({"site": "okky", "boards": ["spaces/codex"]}, http, 50, now=NOW)
        self.assertEqual(res.errors, [])
        self.assertEqual([i["source_id"] for i in res.items], ["okky_9", "okkyc_1", "okkyc_2"])

    def test_reserved_share_survives_matching_reviews(self):
        def it(src, n, text, kind="post"):
            return {"source_id": f"{src}{n}", "source": src, "kind": kind, "title": "", "text": text, "lang": "en",
                    "score": n, "meta": {}, "url": "", "created_at": DAY}
        import yaml
        cfg = yaml.safe_load((ROOT / "targets.example.yaml").read_text())
        f = compile_filters(cfg)
        items = [it("app_store", n, f"Way too expensive, I cancelled my subscription after the second month of billing, number {n}", "review") for n in range(60)]
        items += [it("community/okky", n, f"Our booking workflow stops when someone is away and nobody on the team notices for days {n}") for n in range(20)]
        q, st = select_for_agent(items, f, 40, 0.0, "s", {"items": 10, "sources": ["community/okky", "community/none"]})
        self.assertEqual((len(q), st["selected_reserved"]), (40, 10))
        self.assertEqual(len({i["source_id"] for i in q}), 40)
        self.assertGreaterEqual(sum(i["source"] == "community/okky" for i in q), 10)
        self.assertEqual(select_for_agent(items, f, 40, 0.0, "s")[1]["selected_reserved"], 0)


if __name__ == "__main__":
    unittest.main()
