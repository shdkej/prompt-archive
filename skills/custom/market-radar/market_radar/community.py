"""Korean community collectors: clien, svrforum, dcinside, disquiet. No LLM here.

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


# ---------------------------------------------------------------- entry point

SITES = {"clien": fetch_clien, "svrforum": fetch_svrforum, "dcinside": fetch_dcinside,
         "disquiet": fetch_disquiet}


def fetch_community(cfg: dict, http: Http, cap: int, robots: Robots | None = None,
                    days: int = 7, now: dt.datetime | None = None) -> FetchResult:
    site = cfg["site"]
    res = FetchResult(f"community/{site}")
    fn = SITES.get(site)
    if not fn:
        res.errors.append(f"unknown community site {site!r} (known: {', '.join(SITES)})")
        return res
    since = (now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=cfg.get("days", days))
    try:
        fn(cfg, http, robots or Robots(http), since, res)
    except Exception as e:  # noqa: BLE001  - a collector never raises
        res.errors.append(f"{site}: {type(e).__name__}: {e}")
    seen, uniq = set(), []
    for it in res.items:
        if it["source_id"] not in seen and it["text"]:
            seen.add(it["source_id"])
            uniq.append(it)
    res.items = uniq[:cap]
    return res
