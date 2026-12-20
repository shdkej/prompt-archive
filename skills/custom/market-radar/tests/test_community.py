"""Community parsers on small synthetic pages that copy each site's markup (checked 2026-12-20)."""

import datetime as dt
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from market_radar import community as C  # noqa: E402

CLIEN_LIST = """
<div class="list_content">
<div class="list_item notice symph_row " data-role="list-row" data-author-id=admin data-board-sn=1 data-comment-count=0>
 <div class="list_title"><a class="list_subject" href="/service/board/cm_app/1?od=T31"><span class="subject_fixed" title="공지">공지</span></a></div>
 <div class="list_hit"><span class="hit">9,999</span></div>
 <div class="list_time"><span class="time">01-01<span class="timestamp">2026-01-01 00:00:00</span></span></div>
</div>
<div class="list_item symph_row " data-role="list-row" data-author-id=writer1 data-board-sn=19311143 data-comment-count=4>
 <div class="list_title"><a class="list_subject" href="/service/board/cm_app/19311143?od=T31&amp;po=0">
 <span class="subject_fixed" data-role="list-title-text" title="구독 &amp; 가격 너무 비싸요"> x </span></a></div>
 <div class="list_hit"><span class="hit">314</span></div>
 <div class="list_time"><span class="time popover"> 20:52 <span class="timestamp">2026-12-19 20:52:56</span></span></div>
</div>
<div class="list_item symph_row " data-role="list-row" data-author-id=old data-board-sn=100 data-comment-count=9>
 <div class="list_title"><a class="list_subject" href="/service/board/cm_app/100"><span class="subject_fixed" title="옛 글">x</span></a></div>
 <div class="list_time"><span class="time">11-01<span class="timestamp">2026-11-01 10:00:00</span></span></div>
</div>
<div class="board_bottom"></div>
"""

CLIEN_POST = """
<article class="post"><header><h1>t</h1></header>
<div class="content"><p>본문 첫 줄입니다.</p><p><br> 둘째 줄입니다.</p></div>
<p class="attached">출처 : <a href="https://example.com">x</a></p></article>
<section class="comments" id="comments"><h2>댓글 2</h2><ol>
<li id="comment_11"><article><header><span class="author">a1</span> · <time datetime="2026-12-19T21:50:52+09:00">x</time></header>
<div class="comment">유료화를 염두에 두고 설계된 게 아닐까 싶네요</div></article></li>
<li id="comment_12"><article><header><span class="author">a2</span> · <time datetime="2026-12-20T02:46:59+09:00">x</time> · 공감 3</header>
<div class="comment">짧음</div></article></li>
</ol></section>
"""

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss xmlns:dc="http://purl.org/dc/elements/1.1/" version="2.0"><channel><title>t</title>
<item><title>새 글 &amp; 질문</title><link>https://svrforum.com/ai/3283027</link>
<description>&lt;p&gt;요약 본문&lt;/p&gt;</description><dc:creator>u1</dc:creator>
<pubDate>Sun, 20 Dec 2026 07:27:03 +0900</pubDate></item>
<item><title>오래된 글</title><link>https://svrforum.com/ai/1</link><description>x</description>
<pubDate>Sun, 01 Nov 2026 07:27:03 +0900</pubDate></item>
</channel></rss>"""

SVR_POST = """<div class="slatc-content"><!--BeforeDocument(1,2)--><div class="document_1_2 rhymix_content xe_content">
<p>전체 본문입니다</p></div><!--AfterDocument(1,2)--></div>"""

DC_LIST = """
<tr class="ub-content us-post" data-no="9" data-type="icon_notice" ><td class="gall_num">공지</td>
<td class="gall_tit ub-word"><a href="/board/view/?id=programming&no=9&page=1">공지</a></td></tr>
<tr class="ub-content us-post" data-no="10" data-type="icon_txt" ><td class="gall_num">AD</td>
<td class="gall_tit ub-word"><a href="/x">광고</a></td></tr>
<tr class="ub-content us-post" data-no="2945824" data-type="icon_txt" > <td class="gall_num">2945824</td>
<td class="gall_tit ub-word"> <a href="/board/view/?id=programming&no=2945824&page=1" view-msg =""> <em class="icon_img icon_txt"></em>노코드 툴 너무 복잡함</a>
<a class="reply_numbox" href="#"><span class="reply_num">[5]</span></a></td>
<td class="gall_writer ub-writer" data-nick="ㅇㅇ" data-uid="" data-ip="94.194" data-loc="list"></td>
<td class="gall_date" title="2026-12-20 19:24:54">19:24</td><td class="gall_count">10</td><td class="gall_recommend">2</td></tr>
"""

DC_POST = """<div class="write_div" style="overflow:hidden;" data-tracking="x"><p>본문 텍스트</p><p><br></p></div>
<!-- //본문 -->"""

DQ_LIST = """
<article id="disquiet_post_8706" class="rounded-box" data-disquiet--post-card-url-value="/posts/A2C643">
<a class="flex items-center gap-3 group" href="/profiles/JptmGeo"></a>
<time datetime="2026-12-20T12:59:39Z">December 20</time>
<div id="body_disquiet_post_8706" class="prose prose-neutral max-w-none"><p>zerocal 1.3 출시</p><p>바뀐 것</p></div>
<a class="flex items-center gap-3 mt-3 p-3" href="/products/zerocal">product card</a>
<span role="img" aria-label="추천 3"></span></article>
"""


class FakeResp:
    def __init__(self, text, status=200):
        self.text, self.status_code, self.content = text, status, text.encode("utf-8")

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class FakeHttp:
    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def get(self, url, **kw):
        self.calls.append(url)
        for key, body in self.routes.items():
            if key in url:
                return FakeResp(body) if isinstance(body, str) else FakeResp("", body)
        return FakeResp("", 404)


NOW = dt.datetime(2026, 12, 20, 15, 0, tzinfo=dt.timezone.utc)


class ParserTest(unittest.TestCase):
    def test_clien_list_and_post(self):
        rows = C.parse_clien_list(CLIEN_LIST)
        self.assertEqual([r["id"] for r in rows], ["1", "19311143", "100"])
        r = rows[1]
        self.assertEqual((r["title"], r["comments"], r["views"], r["path"]),
                         ("구독 & 가격 너무 비싸요", 4, 314, "/service/board/cm_app/19311143"))
        self.assertEqual(r["created"].utcoffset(), dt.timedelta(hours=9))
        post = C.parse_clien_post(CLIEN_POST)
        self.assertEqual(post["text"], "본문 첫 줄입니다.\n둘째 줄입니다.")
        self.assertEqual([c["id"] for c in post["comments"]], ["11", "12"])
        self.assertEqual(post["comments"][1]["likes"], 3)

    def test_rss_and_svr_post(self):
        items = C.parse_rss(RSS)
        self.assertEqual(items[0]["title"], "새 글 & 질문")
        self.assertEqual(items[0]["text"], "요약 본문")
        self.assertEqual(items[0]["author"], "u1")
        self.assertEqual(C.parse_svr_post(SVR_POST), "전체 본문입니다")

    def test_dc_skips_notice_and_ads(self):
        rows = C.parse_dc_list(DC_LIST)
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["title"], rows[0]["comments"], rows[0]["likes"], rows[0]["author"]),
                         ("노코드 툴 너무 복잡함", 5, 2, "ㅇㅇ(94.194)"))
        self.assertEqual(C.parse_dc_post(DC_POST), "본문 텍스트")

    def test_disquiet_list(self):
        p = C.parse_disquiet_list(DQ_LIST)[0]
        self.assertEqual((p["id"], p["author"], p["likes"]), ("A2C643", "JptmGeo", 3))
        self.assertEqual(p["text"], "zerocal 1.3 출시\n바뀐 것")


class FetchTest(unittest.TestCase):
    def test_clien_end_to_end_with_window_and_comments(self):
        http = FakeHttp({"/robots.txt": "User-agent: *\nAllow:/service/board/\nDisallow:/service/mypage/",
                         "/service/board/cm_app?po=": CLIEN_LIST,
                         "/service/board/cm_app/19311143": CLIEN_POST})
        res = C.fetch_community({"site": "clien", "boards": ["cm_app"], "pages": 2}, http, 50, now=NOW)
        self.assertEqual(res.source, "community/clien")
        self.assertEqual([i["source_id"] for i in res.items], ["cl_19311143", "clc_11"])  # pinned notice + old row + short comment dropped
        self.assertEqual(res.items[1]["kind"], "comment")
        self.assertEqual(sum("po=" in u for u in http.calls), 1)  # stopped paging at the window edge
        self.assertEqual(res.errors, [])

    def test_robots_disallow_is_an_error_not_a_request(self):
        http = FakeHttp({"/robots.txt": "User-agent: *\nDisallow: /"})
        res = C.fetch_community({"site": "disquiet"}, http, 50, now=NOW)
        self.assertEqual(res.items, [])
        self.assertIn("robots.txt disallows", res.errors[0])
        self.assertEqual(http.calls, ["https://disquiet.io/robots.txt"])

    def test_robots_server_error_denies_missing_allows(self):
        http = FakeHttp({"/robots.txt": 503})
        self.assertFalse(C.Robots(http).allowed("https://disquiet.io/"))
        http = FakeHttp({})  # 404 -> no robots.txt -> allowed
        self.assertTrue(C.Robots(http).allowed("https://disquiet.io/"))

    def test_dc_min_comments_and_svr_full_text(self):
        http = FakeHttp({"/robots.txt": "User-agent: *\nAllow: /", "lists/?id=programming": DC_LIST,
                         "view/?id=programming&no=2945824": DC_POST})
        res = C.fetch_community({"site": "dcinside", "galleries": ["programming"], "pages": 1,
                                 "min_comments": 6}, http, 50, now=NOW)
        self.assertEqual(res.items, [])  # 5 replies < 6
        http = FakeHttp({"/robots.txt": "User-agent: *\nAllow: /", "/ai/rss": RSS, "/ai/3283027": SVR_POST})
        res = C.fetch_community({"site": "svrforum", "boards": ["ai"]}, http, 50, now=NOW)
        self.assertEqual([(i["source_id"], i["text"], i["fidelity"]) for i in res.items],
                         [("sv_3283027", "전체 본문입니다", "full")])

    def test_challenge_page_and_unknown_site(self):
        http = FakeHttp({"/robots.txt": "", "/posts": "<title>Just a moment...</title> challenge-platform"})
        res = C.fetch_community({"site": "disquiet", "pages": 1}, http, 50, now=NOW)
        self.assertIn("bot challenge", res.errors[0])
        with mock.patch.dict(C.SITES, {}, clear=True):
            self.assertIn("unknown community site", C.fetch_community({"site": "x"}, http, 5).errors[0])


if __name__ == "__main__":
    unittest.main()
