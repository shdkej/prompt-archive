"""Korean community collectors: clien, svrforum, dcinside, disquiet, and the table-list boards
(theqoo, instiz, ppomppu, ruliweb, dogdrip, bobaedream, inven). No LLM here.

Rules shared by every site:
- honest User-Agent (common.USER_AGENT), the Http client's fixed delay between requests;
- robots.txt is checked for every URL before it is requested (disallowed -> error, skipped);
- bounded volume: a few list pages per board and at most `posts_per_board` post pages;
- only posts from the last `days` days when the list shows a date.

Parsers are pure functions on HTML so tests can run on saved pages.
Markup was checked on 2026-12-20; when a site changes its markup the parser returns
nothing and the circuit breaker reports the source as DEGRADED.
"""

from __future__ import annotations

import datetime as dt
import html as htmllib
import json
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from .common import USER_AGENT, Http, html_to_text
from .fetchers import FetchResult, make_item

KST = dt.timezone(dt.timedelta(hours=9))


# ---------------------------------------------------------------- shared helpers


class Robots:
    """robots.txt per host, fetched once through the polite client."""

    def __init__(self, http: Http):
        self.http = http
        self._by_host: dict[str, RobotFileParser | None] = {}

    def allowed(self, url: str) -> bool:
        u = urlparse(url)
        host = f"{u.scheme}://{u.netloc}"
        if host not in self._by_host:
            rp = RobotFileParser()
            try:
                r = self.http.get(host + "/robots.txt")
                if r.status_code >= 500:
                    rp = None  # server error: treat as disallow-all (RFC 9309 2.3.1.4)
                elif r.status_code >= 400:
                    rp.parse([])  # no robots.txt: everything allowed
                else:
                    rp.parse(r.text.splitlines())
            except Exception:  # noqa: BLE001
                rp = None  # unknown -> be conservative
            self._by_host[host] = rp
        rp = self._by_host[host]
        return bool(rp and rp.can_fetch(USER_AGENT, url))


def _get_html(http: Http, robots: Robots, url: str) -> str:
    if not robots.allowed(url):
        raise PermissionError(f"robots.txt disallows {url}")
    r = http.get(url)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {url}")
    if "charset" not in r.headers.get("content-type", "").lower():
        m = re.search(rb'charset=["\']?([A-Za-z0-9_-]+)', r.content[:4000])
        r.encoding = m.group(1).decode() if m else "utf-8"  # requests would guess ISO-8859-1
    if "Just a moment" in r.text[:3000] and "challenge" in r.text[:20000]:
        raise RuntimeError(f"bot challenge page {url}")
    return r.text


def _between(raw: str, start: str, end: str) -> str:
    i = raw.find(start)
    if i < 0:
        return ""
    j = raw.find(end, i + len(start))
    return raw[i:j if j > 0 else None]


def _int(s: str | None) -> int:
    m = re.search(r"\d[\d,]*", s or "")
    return int(m.group().replace(",", "")) if m else 0


def _kst(s: str | None) -> dt.datetime | None:
    """'2026-12-20 09:31:13' (KST) or ISO with offset -> aware datetime."""
    if not s:
        return None
    s = s.strip()
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=KST)


def _iso(d: dt.datetime | None) -> str | None:
    return d.astimezone(dt.timezone.utc).isoformat(timespec="seconds") if d else None


def _recent(d: dt.datetime | None, since: dt.datetime) -> bool:
    return d is None or d >= since


def _past_window(rows: list[dict], since: dt.datetime) -> bool:
    """Lists are newest first except pinned notices at the top: judge by the last row."""
    last = rows[-1]["created"] if rows else None
    return last is not None and last < since


# ---------------------------------------------------------------- clien

CLIEN = "https://www.clien.net"
_CLIEN_ROW = re.compile(r'<div class="list_item[^"]*symph_row[^"]*"[^>]*data-role="list-row"(.*?)'
                        r'(?=<div class="list_item|<div class="board_bottom|$)', re.S)


def parse_clien_list(raw: str) -> list[dict]:
    rows = []
    for m in _CLIEN_ROW.finditer(raw):
        head, body = m.group(0)[:400], m.group(1)
        sn = re.search(r"data-board-sn=\"?(\d+)", head)
        href = re.search(r'class="list_subject" href="([^"?]+)', body)
        title = re.search(r'class="subject_fixed"[^>]*title="([^"]*)"', body)
        if not (sn and href and title):
            continue
        rows.append({
            "id": sn.group(1),
            "path": href.group(1),
            "title": htmllib.unescape(title.group(1)).strip(),
            "comments": _int((re.search(r'data-comment-count="?(\d+)', head) or [None, "0"])[1]),
            "views": _int((re.search(r'<span class="hit">([^<]*)', body) or [None, "0"])[1]),
            "created": _kst((re.search(r'<span class="timestamp">([^<]+)', body) or [None, None])[1]),
            "author": (re.search(r"data-author-id=\"?([^\s\">]+)", head) or [None, None])[1],
        })
    return rows


def parse_clien_post(raw: str) -> dict:
    art = _between(raw, '<article class="post">', "</article>")
    body = _between(art, '<div class="content">', '<p class="attached">') or \
        _between(art, '<div class="content">', "</article>")
    comments = []
    for li in re.finditer(r'<li id="comment_(\d+)">(.*?)</li>', _between(raw, '<section class="comments"', "</section>"), re.S):
        c = li.group(2)
        comments.append({
            "id": li.group(1),
            "author": (re.search(r'<span class="author">([^<]+)', c) or [None, None])[1],
            "created": _kst((re.search(r'<time datetime="([^"]+)"', c) or [None, None])[1]),
            "likes": _int((re.search(r"공감\s*(\d+)", c) or [None, "0"])[1]),
            "text": html_to_text(_between(c, '<div class="comment">', "</div>")),
        })
    return {"text": html_to_text(body), "comments": comments}


def fetch_clien(cfg: dict, http: Http, robots: Robots, since: dt.datetime, res: FetchResult) -> None:
    rows: dict[str, dict] = {}
    for board in cfg.get("boards", []):
        for po in range(cfg.get("pages", 2)):
            url = f"{CLIEN}/service/board/{board}?po={po}"
            try:
                page = parse_clien_list(_get_html(http, robots, url))
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"clien {board} p{po}: {e}")
                break
            if not page:
                res.errors.append(f"clien {board} p{po}: 0 rows parsed (markup changed?)")
                break
            for r in page:
                if _recent(r["created"], since):
                    rows.setdefault(r["id"], r)
            if _past_window(page, since):
                break
    picked = sorted(rows.values(), key=lambda r: (r["comments"], r["views"]), reverse=True)
    for r in picked[:cfg.get("posts_per_run", 30)]:
        url = CLIEN + r["path"]
        try:
            post = parse_clien_post(_get_html(http, robots, url))
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"clien post {r['id']}: {e}")
            continue
        res.items.append(make_item(
            source_id=f"cl_{r['id']}", source=res.source, kind="post", url=url,
            title=r["title"], text=post["text"], author=r["author"], created_at=_iso(r["created"]),
            score=r["comments"], meta={"views": r["views"], "comments": r["comments"],
                                       "board": r["path"].split("/")[3] if r["path"].count("/") >= 4 else ""}))
        for c in post["comments"][:cfg.get("comments_per_post", 20)]:
            if len(c["text"]) < 10:
                continue
            res.items.append(make_item(
                source_id=f"clc_{c['id']}", source=res.source, kind="comment", url=f"{url}#comment_{c['id']}",
                title=r["title"], text=c["text"], author=c["author"], created_at=_iso(c["created"]),
                score=c["likes"], meta={"parent": f"cl_{r['id']}"}))


# ---------------------------------------------------------------- svrforum (RSS per board)

SVR = "https://svrforum.com"


def parse_rss(raw: bytes | str) -> list[dict]:
    root = ET.fromstring(raw if isinstance(raw, bytes) else raw.encode("utf-8"))
    out = []
    for e in root.findall(".//item"):
        def tx(tag):
            el = e.find(tag)
            return (el.text or "").strip() if el is not None else ""
        pub = None
        try:
            pub = parsedate_to_datetime(tx("pubDate")) if tx("pubDate") else None
        except (TypeError, ValueError):
            pub = None
        out.append({"title": htmllib.unescape(tx("title")), "link": tx("link"),
                    "text": html_to_text(tx("description")), "created": pub,
                    "author": tx("{http://purl.org/dc/elements/1.1/}creator") or None})
    return out


def parse_svr_post(raw: str) -> str:
    body = _between(raw, "rhymix_content xe_content", "<!--AfterDocument")
    return html_to_text(body[body.find(">") + 1:] if body else "")


def fetch_svrforum(cfg: dict, http: Http, robots: Robots, since: dt.datetime, res: FetchResult) -> None:
    full = cfg.get("fetch_full_text", True)
    budget = cfg.get("posts_per_run", 30)
    for board in cfg.get("boards", []):
        url = f"{SVR}/{board}/rss"
        try:
            if not robots.allowed(url):
                raise PermissionError(f"robots.txt disallows {url}")
            r = http.get(url)
            r.raise_for_status()
            items = parse_rss(r.content)
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"svrforum {board}: {e}")
            continue
        for it in items:
            if not _recent(it["created"], since):
                continue
            doc = re.search(r"/(\d+)$", it["link"])
            if not doc:
                continue
            text, fidelity = it["text"], "excerpt"
            if full and budget > 0:
                budget -= 1
                try:
                    text, fidelity = parse_svr_post(_get_html(http, robots, it["link"])) or text, "full"
                except Exception as e:  # noqa: BLE001
                    res.errors.append(f"svrforum post {doc.group(1)}: {e}")
            res.items.append(make_item(
                source_id=f"sv_{doc.group(1)}", source=res.source, kind="post", url=it["link"],
                title=it["title"], text=text, author=it["author"], created_at=_iso(it["created"]),
                fidelity=fidelity, meta={"board": board}))


# ---------------------------------------------------------------- dcinside

DC = "https://gall.dcinside.com"
_DC_ROW = re.compile(r'<tr class="ub-content us-post[^"]*"\s+data-no="(\d+)"\s+data-type="([a-z_]+)"(.*?)</tr>', re.S)


def _dc_author(row: str) -> str | None:
    """Member id when logged in; anonymous posters ('ㅇㅇ') are told apart by nick + IP prefix."""
    uid = re.search(r'data-uid="([^"]+)"', row)
    if uid:
        return uid.group(1)
    nick = re.search(r'data-nick="([^"]*)"', row)
    ip = re.search(r'data-ip="([^"]*)"', row)
    return f"{nick.group(1) if nick else ''}({ip.group(1) if ip else ''})" if nick or ip else None


def parse_dc_list(raw: str) -> list[dict]:
    rows = []
    for no, typ, body in _DC_ROW.findall(raw):
        num = (re.search(r'<td class="gall_num"\s*>([^<]*)<', body) or [None, ""])[1].strip()
        if typ == "icon_notice" or not num.isdigit():
            continue  # notices, ads, surveys
        a = re.search(r'<td class="gall_tit[^"]*">\s*<a href="([^"]+)"[^>]*>(.*?)</a>', body, re.S)
        if not a:
            continue
        rows.append({
            "id": no,
            "path": htmllib.unescape(a.group(1)),
            "title": html_to_text(a.group(2)).strip(),
            "comments": _int((re.search(r'class="reply_num">\[(\d+)', body) or [None, "0"])[1]),
            "views": _int((re.search(r'<td class="gall_count">([^<]*)', body) or [None, "0"])[1]),
            "likes": _int((re.search(r'<td class="gall_recommend">([^<]*)', body) or [None, "0"])[1]),
            "created": _kst((re.search(r'<td class="gall_date" title="([^"]+)"', body) or [None, None])[1]),
            "author": _dc_author(body),
        })
    return rows


def parse_dc_post(raw: str) -> str:
    body = _between(raw, '<div class="write_div"', "<!-- //본문 -->")
    return html_to_text(body[body.find(">") + 1:] if body else "")


def fetch_dcinside(cfg: dict, http: Http, robots: Robots, since: dt.datetime, res: FetchResult) -> None:
    rows: dict[str, dict] = {}
    for g in cfg.get("galleries", []):
        gid, kind = (g["id"], g.get("type", "board")) if isinstance(g, dict) else (g, "board")
        prefix = {"board": "board", "minor": "mgallery/board", "mini": "mini/board"}[kind]
        for page in range(1, cfg.get("pages", 2) + 1):
            url = f"{DC}/{prefix}/lists/?id={gid}&page={page}"
            try:
                got = parse_dc_list(_get_html(http, robots, url))
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"dcinside {gid} p{page}: {e}")
                break
            if not got:
                res.errors.append(f"dcinside {gid} p{page}: 0 rows parsed (markup changed?)")
                break
            for r in got:
                if _recent(r["created"], since):
                    r["gallery"] = gid
                    rows.setdefault(f"{gid}_{r['id']}", r)
            if _past_window(got, since):
                break
    min_c = cfg.get("min_comments", 1)  # dc is mostly chatter: only posts people answered
    picked = sorted((r for r in rows.values() if r["comments"] >= min_c),
                    key=lambda r: (r["comments"], r["likes"], r["views"]), reverse=True)
    for r in picked[:cfg.get("posts_per_run", 30)]:
        url = urljoin(DC, r["path"]).split("&page=")[0]
        try:
            text = parse_dc_post(_get_html(http, robots, url))
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"dcinside post {r['gallery']}/{r['id']}: {e}")
            continue
        res.items.append(make_item(
            source_id=f"dc_{r['gallery']}_{r['id']}", source=res.source, kind="post", url=url,
            title=r["title"], text=text, author=r["author"], created_at=_iso(r["created"]),
            score=r["comments"], meta={"gallery": r["gallery"], "views": r["views"],
                                       "comments": r["comments"], "likes": r["likes"]}))


# ---------------------------------------------------------------- disquiet (posts list has bodies)

DISQUIET = "https://disquiet.io"


def parse_disquiet_list(raw: str) -> list[dict]:
    out = []
    for chunk in re.split(r'<article id="disquiet_post_', raw)[1:]:
        pid = re.search(r'data-disquiet--post-card-url-value="/posts/([A-Za-z0-9]+)"', chunk)
        if not pid:
            continue
        body = _between(chunk, 'class="prose', '<a class="flex items-center gap-3 mt-3') or \
            _between(chunk, 'class="prose', '<div class="flex items-center gap-1 mt-3')
        body = body[body.find(">") + 1:] if body else ""
        out.append({
            "id": pid.group(1),
            "author": (re.search(r'href="/profiles/([^"]+)"', chunk) or [None, None])[1],
            "created": _kst((re.search(r'<time datetime="([^"]+)"', chunk) or [None, None])[1]),
            "likes": _int((re.search(r'aria-label="추천 (\d+)"', chunk) or [None, "0"])[1]),
            "text": html_to_text(body),
        })
    return out


def fetch_disquiet(cfg: dict, http: Http, robots: Robots, since: dt.datetime, res: FetchResult) -> None:
    for page in range(1, cfg.get("pages", 3) + 1):
        url = f"{DISQUIET}/posts" + (f"?page={page}" if page > 1 else "")
        try:
            got = parse_disquiet_list(_get_html(http, robots, url))
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"disquiet p{page}: {e}")
            break
        if not got:
            res.errors.append(f"disquiet p{page}: 0 posts parsed (markup changed?)")
            break
        for p in got:
            if not _recent(p["created"], since) or not p["text"]:
                continue
            first = p["text"].split("\n", 1)[0][:120]
            res.items.append(make_item(
                source_id=f"dq_{p['id']}", source=res.source, kind="post", url=f"{DISQUIET}/posts/{p['id']}",
                title=first, text=p["text"], author=p["author"], created_at=_iso(p["created"]),
                score=p["likes"], meta={"likes": p["likes"]}))


# ---------------------------------------------------------------- table-list boards (one spec per site)
#
# These sites share one shape: a list page of rows (one link per post, sometimes a comment count)
# and a post page whose body sits in one element. Lists rarely carry full dates, so the date comes
# from the post page and posts outside the window are dropped after that fetch (bounded by
# posts_per_run). Comments are read only when the post page itself carries them (instiz, ppomppu,
# ruliweb, dogdrip); theqoo, bobaedream and inven load them by script from another URL, not fetched.
# Checked 2026-12-21 (robots.txt allows the list and post paths; no bot challenge for our UA).
# Members-only posts (login wall) are skipped; theqoo `talk` is entirely members-only, so it is not a target.
# Left out: quasarzone (403 bot challenge), fmkorea, nate pann, mlbpark, naver cafe (robots.txt).

BOARD_SITES: dict[str, dict] = {
    "theqoo": {
        "list": "https://theqoo.net/{board}?page={page}",
        "row": "<tr", "skip_row": r'^<tr class="notice',
        "id": r'href="/{board}/(\d+)', "post": "https://theqoo.net/{board}/{id}",
        "comments": r'class="replyNum">(\d+)',
        "body": 'class="rhymix_content xe_content"', "date": r"(\d{4}\.\d{2}\.\d{2} \d{2}:\d{2})",
    },
    "instiz": {
        "list": "https://www.instiz.net/{board}?page={page}",
        "row": "<tr", "id": r'instiz\.net/{board}/(\d+)', "post": "https://www.instiz.net/{board}/{id}",
        "comments": r'class="cmt3"[^>]*>(\d+)',
        "body": 'id="memo_content_1"', "page_comments": "_comments_instiz", "date": r'article:published_time" content="([^"]+)"',
    },
    "ppomppu": {
        "list": "https://www.ppomppu.co.kr/zboard/zboard.php?id={board}&page={page}",
        "row": "<tr", "id": r'view\.php\?id={board}&[^"]*?no=(\d+)',
        "post": "https://www.ppomppu.co.kr/zboard/view.php?id={board}&no={id}",
        "comments": r'baseList-c"[^>]*>(\d+)',
        "body": "board-contents", "page_comments": "_comments_ppomppu", "date": r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})",
    },
    "ruliweb": {  # board = "<section>/<number>", e.g. community/300034
        "list": "https://bbs.ruliweb.com/{board}?page={page}", "list_board": lambda b: b.replace("/", "/board/", 1),
        "row": '<tr class="table_body', "skip_row": r'^<tr class="table_body[^"]*\b(notice|best)',
        "id": r'/board/{num}/read/(\d+)', "post": "https://bbs.ruliweb.com/{board}/read/{id}",
        "comments": r'class="num_reply[^>]*>\D*(\d+)',
        "body": 'class="view_content', "page_comments": "_comments_ruliweb", "date": r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})",
    },
    "dogdrip": {
        "list": "https://www.dogdrip.net/{board}?page={page}",
        # table boards use <tr>; photo boards (cook, userdog) use a webzine list of <li>
        "row": ["<tr", '<li class="ed flex flex-left flex-middle webzine'],
        "id": r'data-document-srl="(\d+)"', "post": "https://www.dogdrip.net/{id}",
        "comments": r'<span class="ed text-primary(?: text-xxsmall)?">\s*(\d+)\s*</span>',
        "body": 'document_{id}_0 rhymix_content', "page_comments": "_comments_dogdrip", "date": None, "row_age": True,  # only "N 시간 전" anywhere
    },
    "bobaedream": {
        "list": "https://www.bobaedream.co.kr/list?code={board}&page={page}",
        "row": "<tr", "id": r'view\?code={board}&(?:amp;)?No=(\d+)',
        "post": "https://www.bobaedream.co.kr/view?code={board}&No={id}",
        "comments": r'totreply">(\d+)',
        "body": 'class="bodyCont"', "date": r"(\d{4}\.\d{2}\.\d{2})&nbsp;\(.\)\s*(\d{2}:\d{2})",
    },
    "inven": {
        "list": "https://www.inven.co.kr/board/webzine/{board}?p={page}",
        "row": "<tr", "id": r'inven\.co\.kr/board/webzine/{board}/(\d+)',
        "post": "https://www.inven.co.kr/board/webzine/{board}/{id}",
        "comments": r'con-comment">\[(\d+)\]',
        "body": 'id="powerbbsContent"', "date": r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2})",
    },
}


def _comments_instiz(raw: str, pid: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<tr id="tr(\d+)" class="cmt_view">(.*?)</tr>', raw, re.S):
        text = re.search(r'<span id="n\d+">(.*?)</span>', m.group(2), re.S)
        when = re.search(r"'(\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})'", m.group(2))
        out.append({"id": m.group(1), "text": html_to_text(text.group(1)) if text else "", "likes": 0,
                    "created": _kst(when.group(1).replace("/", "-")) if when else None})
    return out


def _comments_dogdrip(raw: str, pid: str, now: dt.datetime | None = None) -> list[dict]:
    out, seen = [], set()
    now = now or dt.datetime.now(dt.timezone.utc)
    for m in re.finditer(r'class="ed comment-item[^"]*" id="comment_(\d+)"', raw):
        cid = m.group(1)
        if cid in seen:
            continue
        seen.add(cid)
        head = raw[m.end():raw.find(f"comment_{cid}_0", m.end())]
        tail = raw[raw.find(f"AfterComment({cid}", m.end()):][:800]
        likes = re.search(r'class="count">(\d+)', tail)
        out.append({"id": cid, "text": html_to_text(_element(raw, f'class="comment_{cid}_0')), "likes":
                    int(likes.group(1)) if likes else 0, "created": _row_age(head, now)})
    return out


def _comments_ruliweb(raw: str, pid: str) -> list[dict]:
    out, seen = [], set()
    for m in re.finditer(r'<tr class="comment_element[^"]*" id="ct_(\d+)"(.*?)</tr>', raw, re.S):
        if m.group(1) in seen:  # BEST comments are listed twice
            continue
        seen.add(m.group(1))
        row = m.group(2)
        text = re.search(r'<span class="text">(.*?)</span>', row, re.S)
        when = re.search(r'class="time">\s*(\d{2})\.(\d{2})\.(\d{2}) (\d{2}:\d{2})', row)
        likes = re.search(r'class="btn_like.*?class="num">(\d+)', row, re.S)
        out.append({"id": m.group(1), "text": html_to_text(text.group(1)) if text else "",
                    "likes": int(likes.group(1)) if likes else 0,
                    "created": _kst("20{}-{}-{} {}".format(*when.groups())) if when else None})
    return out


def _comments_ppomppu(raw: str, pid: str) -> list[dict]:
    m = re.search(r"var initialCommentData = (\{.*?\});\s*\n", raw, re.S)  # embedded in the page
    if not m:
        return []
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return []
    return [{"id": str(c.get("no")), "text": html_to_text(c.get("memo") or ""), "created": None,
             "likes": (c.get("vote_btn") or {}).get("vote_count", 0)} for c in data.get("comments", [])]


def _element(raw: str, marker: str) -> str:
    """Inner HTML of the element whose opening tag contains `marker`, matching nested same-name tags."""
    i = raw.find(marker)
    if i < 0:
        return ""
    start = raw.rfind("<", 0, i)
    m = re.match(r"<([a-zA-Z0-9]+)", raw[start:])
    if not m:
        return ""
    tag = m.group(1).lower()
    body = raw.find(">", i) + 1
    depth = 1
    for t in re.compile(rf"<(/?){tag}\b[^>]*>", re.I).finditer(raw, body):
        depth += -1 if t.group(1) else 1
        if depth == 0:
            return raw[body:t.start()]
    return raw[body:]


def _post_date(raw: str, pat: str | None) -> dt.datetime | None:
    if not pat:
        return None
    m = re.search(pat, raw)
    if not m:
        return None
    s = " ".join(g for g in m.groups() if g).replace(".", "-")
    return _kst(s)


_MEMBERS_ONLY = re.compile(r"회원에게만 공개된 글|로그인이 필요합니다|로그인 후 이용")
_AGE = re.compile(r"(\d+)\s*(분|시간|일)\s*전")


def _row_age(row: str, now: dt.datetime) -> dt.datetime | None:
    m = _AGE.search(html_to_text(row))
    if not m:
        return None
    unit = {"분": "minutes", "시간": "hours", "일": "days"}[m.group(2)]
    return now - dt.timedelta(**{unit: int(m.group(1))})


def parse_board_list(site: str, board: str, raw: str, now: dt.datetime | None = None) -> list[dict]:
    spec = BOARD_SITES[site]
    num = board.rsplit("/", 1)[-1]
    id_re = re.compile(spec["id"].format(board=re.escape(board), num=num))
    now = now or dt.datetime.now(dt.timezone.utc)
    for marker in spec["row"] if isinstance(spec["row"], list) else [spec["row"]]:
        out, seen = [], set()
        for chunk in raw.split(marker)[1:]:
            row = marker + chunk
            if spec.get("skip_row") and re.match(spec["skip_row"], row):
                continue
            m = id_re.search(row)
            if not m or m.group(1) in seen:
                continue
            pid = m.group(1)
            seen.add(pid)
            title = ""
            for a in re.finditer(r"<a\b([^>]*)>(.*?)</a>", row, re.S):
                if pid in a.group(1):
                    t = re.sub(r"\s+", " ", html_to_text(a.group(2))).strip()
                    if t and not t.isdigit():
                        title = t
                        break
            c = re.search(spec["comments"], row) if spec.get("comments") else None
            n = int(c.group(1)) if c else 0
            if n:  # some sites render the count inside the title link
                title = re.sub(rf"\s*\(?{n}\)?$", "", title)
            created = _row_age(row, now) if spec.get("row_age") else None
            out.append({"id": pid, "title": title, "comments": n, "created": created})
        if out:
            return out
    return []


def parse_board_post(site: str, raw: str, pid: str, now: dt.datetime | None = None) -> dict:
    spec = BOARD_SITES[site]
    body = _element(raw, spec["body"].format(id=pid))
    relative = {"now": now} if spec.get("row_age") else {}  # only these sites print "N 시간 전" ages
    comments = globals()[spec["page_comments"]](raw, pid, **relative) if spec.get("page_comments") else []
    return {"text": html_to_text(body).strip(), "created": _post_date(raw, spec.get("date")), "comments": comments}


def fetch_board_site(cfg: dict, http: Http, robots: Robots, since: dt.datetime, res: FetchResult,
                     now: dt.datetime | None = None) -> None:
    site = cfg["site"]
    spec = BOARD_SITES[site]
    rows: dict[str, dict] = {}
    for board in cfg.get("boards", []):
        board = str(board)
        list_board = spec.get("list_board", lambda b: b)(board)
        for page in range(1, cfg.get("pages", 2) + 1):
            url = spec["list"].format(board=list_board, page=page)
            try:
                got = parse_board_list(site, board, _get_html(http, robots, url), now)
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"{site} {board} p{page}: {e}")
                break
            if not got:
                res.errors.append(f"{site} {board} p{page}: 0 rows parsed (markup changed?)")
                break
            for r in got:
                if _recent(r["created"], since):
                    r["board"] = board
                    rows.setdefault(f"{board}_{r['id']}", r)
    min_c = cfg.get("min_comments", 0)
    picked = sorted((r for r in rows.values() if r["comments"] >= min_c),
                    key=lambda r: r["comments"], reverse=True)
    for r in picked[:cfg.get("posts_per_run", 20)]:
        url = spec["post"].format(board=spec.get("list_board", lambda b: b)(r["board"]), id=r["id"])
        try:
            post = parse_board_post(site, _get_html(http, robots, url), r["id"], now)
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"{site} post {r['board']}/{r['id']}: {e}")
            continue
        if _MEMBERS_ONLY.search(post["text"][:300]):
            continue  # members-only post: we do not log in
        if not post["text"] and not r["title"]:
            res.errors.append(f"{site} post {r['board']}/{r['id']}: empty body (markup changed?)")
            continue
        created = post["created"] or r["created"]
        if not _recent(created, since):
            continue
        text = post["text"] or r["title"]
        res.items.append(make_item(
            source_id=f"{site}_{r['board'].replace('/', '_')}_{r['id']}", source=res.source, kind="post",
            url=url, title=r["title"], text=text, author=None, created_at=_iso(created),
            score=r["comments"], meta={"board": r["board"], "comments": r["comments"]}))
        for c in post["comments"][:cfg.get("comments_per_post", 20)]:
            if len(c["text"]) < 10:
                continue
            res.items.append(make_item(
                source_id=f"{site}c_{c['id']}", source=res.source, kind="comment", url=f"{url}#c{c['id']}",
                title=r["title"], text=c["text"], author=None, created_at=_iso(c["created"]),
                score=c["likes"], meta={"parent": f"{site}_{r['board'].replace('/', '_')}_{r['id']}"}))


# ---------------------------------------------------------------- entry point

from .forums import fetch_discourse, fetch_geeknews_ask, fetch_okky  # noqa: E402

SITES = {"discourse": fetch_discourse, "geeknews_ask": fetch_geeknews_ask, "okky": fetch_okky, "clien": fetch_clien, "svrforum": fetch_svrforum, "dcinside": fetch_dcinside,
         "disquiet": fetch_disquiet, **{name: fetch_board_site for name in BOARD_SITES}}


def fetch_community(cfg: dict, http: Http, cap: int, robots: Robots | None = None,
                    days: int = 7, now: dt.datetime | None = None) -> FetchResult:
    site = cfg["site"]
    res = FetchResult(f"community/{cfg.get('name', site)}")  # name: several forums on one engine
    fn = SITES.get(site)
    if not fn:
        res.errors.append(f"unknown community site {site!r} (known: {', '.join(SITES)})")
        return res
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(days=cfg.get("days", days))
    try:
        extra = {"now": now} if site in BOARD_SITES else {}
        fn(cfg, http, robots or Robots(http), since, res, **extra)
    except Exception as e:  # noqa: BLE001  - a collector never raises
        res.errors.append(f"{site}: {type(e).__name__}: {e}")
    seen, uniq = set(), []
    for it in res.items:
        if it["source_id"] not in seen and it["text"]:
            seen.add(it["source_id"])
            uniq.append(it)
    res.items = uniq[:cap]
    return res
