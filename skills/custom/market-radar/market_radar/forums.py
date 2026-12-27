"""Discussion forums where posts come with replies: Discourse sites, GeekNews Ask, OKKY.

Same contract as community.py collectors: (cfg, http, robots, since, res). Posts carry their
reply count as score; replies become separate `comment` items titled with the parent post.
"""

from __future__ import annotations

import datetime as dt
import json
import re

from .common import Http, html_to_text
from .fetchers import FetchResult, make_item

MIN_COMMENT = 10


def _when(s: str | None) -> dt.datetime | None:
    try:
        d = dt.datetime.fromisoformat((s or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def _get(http: Http, robots, url: str) -> str:
    if not robots.allowed(url):
        raise RuntimeError(f"robots.txt disallows {url}")
    r = http.get(url)
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {url}")
    return r.text


def _add(res: FetchResult, cfg: dict, prefix: str, pid: str, url: str, board: str, post: dict) -> None:
    sid = f"{prefix}_{pid}"
    res.items.append(make_item(
        source_id=sid, source=res.source, kind="post", url=url, title=post["title"],
        text=post["text"] or post["title"], author=post["author"], created_at=post["created"],
        score=post["replies"], meta={"board": board, "comments": post["replies"]}))
    kept = [c for c in post["comments"] if len(c["text"]) >= MIN_COMMENT]
    for c in kept[:cfg.get("comments_per_post", 10)]:
        res.items.append(make_item(
            source_id=f"{prefix}c_{c['id']}", source=res.source, kind="comment", url=c["url"],
            title=post["title"], text=c["text"], author=c["author"], created_at=c["created"],
            score=c.get("likes"), meta={"board": board, "parent": sid}))


# ---------------------------------------------------------------- Discourse (public JSON)

_QUOTE = re.compile(r'<aside class="quote.*?</aside>', re.S)


def parse_discourse_topic(raw: str, base: str) -> dict:
    t = json.loads(raw)
    posts = t["post_stream"]["posts"]
    clean = lambda p: html_to_text(_QUOTE.sub(" ", p.get("cooked") or "")).strip()
    url = f"{base}/t/{t['id']}"
    return {"title": t["title"], "text": clean(posts[0]), "author": posts[0].get("username"),
            "created": posts[0]["created_at"], "replies": max(0, t.get("posts_count", 1) - 1),
            "comments": [{"id": p["id"], "text": clean(p), "author": p.get("username"),
                          "created": p["created_at"], "url": f"{url}/{p['post_number']}"}
                         # staff answers are support, not a user's voice
                         for p in posts[1:] if not p.get("staff") and p.get("post_type", 1) == 1
                         and not p.get("hidden") and "flagged by the community" not in (p.get("cooked") or "")]}


def fetch_discourse(cfg: dict, http: Http, robots, since: dt.datetime, res: FetchResult) -> None:
    base = f"https://{cfg['host']}"
    prefix = "dcs_" + cfg["host"].replace(".", "-")
    rows: dict[int, tuple[dict, str]] = {}
    for cat in cfg.get("categories", []):
        for page in range(cfg.get("pages", 1)):
            url = f"{base}/c/{cat}/l/latest.json?order=created&page={page}"
            try:
                topics = json.loads(_get(http, robots, url))["topic_list"]["topics"]
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"{cfg['host']} {cat} p{page}: {e}")
                break
            for t in topics:
                made = _when(t.get("created_at"))
                if made and made >= since and not t.get("pinned"):
                    rows[t["id"]] = (t, cat.split("/")[0])
    # most discussed first: the per-run page budget goes to threads people answered
    for t, board in sorted(rows.values(), key=lambda x: x[0].get("posts_count", 1),
                           reverse=True)[:cfg.get("posts_per_run", 20)]:
        try:
            post = parse_discourse_topic(_get(http, robots, f"{base}/t/{t['id']}.json"), base)
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"{cfg['host']} topic {t['id']}: {e}")
            continue
        _add(res, cfg, prefix, str(t["id"]), f"{base}/t/{t['id']}", board, post)


# ---------------------------------------------------------------- GeekNews Ask

GEEK = "https://news.hada.io"


def parse_geek_list(raw: str) -> list[dict]:
    out = []
    for row in raw.split("<div class='topic_row'")[1:]:
        pid = re.search(r"data-topic-state-id='(\d+)'", row)
        title = re.search(r"class='topic-title-heading'>(.*?)</h2>", row, re.S)
        if pid and title:
            made = re.search(r'datetime="([^"]+)"', row)
            n = re.search(r"data-topic-comment-count='(\d+)'", row)
            who = re.search(r"href='/@([^']+)'", row)
            out.append({"id": pid[1], "title": html_to_text(title[1]).strip(), "created": made and made[1],
                        "replies": int(n[1]) if n else 0, "author": who and who[1]})
    return out


def parse_geek_topic(raw: str, pid: str) -> dict:
    head, _, thread = raw.partition("<!-- comments -->")
    body = re.search(r"<[^>]*(?:id|class)=['\"]?topic_contents['\"]?[^>]*>(.*)", head, re.S)
    text = re.split(r"<div (?:id|class)=['\"]?(?:comment|topic_comment|commentform|related)", body[1])[0] if body else ""
    comments = []
    for row in thread.split("<div class=comment_row")[1:]:
        cid = re.search(r"data-comment-state-id='(\d+)'", row)
        t = re.search(r"class='comment_contents'>(.*?)</span></div>", row, re.S)
        made = re.search(r'datetime="([^"]+)"', row)
        who = re.search(r'href="/@([^"]+)"', row)
        if cid and t:
            comments.append({"id": cid[1], "text": html_to_text(t[1]).strip(), "author": who and who[1],
                             "created": made and made[1], "url": f"{GEEK}/topic?id={pid}#cid{cid[1]}"})
    return {"text": html_to_text(text).strip(), "comments": comments}


def fetch_geeknews_ask(cfg: dict, http: Http, robots, since: dt.datetime, res: FetchResult) -> None:
    rows = parse_geek_list(_get(http, robots, f"{GEEK}/ask"))
    if not rows:
        res.errors.append("geeknews ask: 0 rows parsed (markup changed?)")
    for r in [r for r in rows if (_when(r["created"]) or since) >= since][:cfg.get("posts_per_run", 20)]:
        url = f"{GEEK}/topic?id={r['id']}"
        try:
            post = parse_geek_topic(_get(http, robots, url), r["id"])
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"geeknews topic {r['id']}: {e}")
            continue
        if not post["text"]:
            res.errors.append(f"geeknews topic {r['id']}: empty body (markup changed?)")
        _add(res, cfg, "gn", r["id"], url, "ask", {**r, **post})


# ---------------------------------------------------------------- OKKY (JSON-LD inside the page)

OKKY = "https://okky.kr"
_FLIGHT = re.compile(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)')


def parse_okky_post(raw: str) -> dict | None:
    data = "".join(json.loads(f'"{m}"') for m in _FLIGHT.findall(raw))
    for m in re.finditer(r'\{"@context":"https://schema\.org"', data):
        try:
            d = json.JSONDecoder().raw_decode(data[m.start():])[0]
        except ValueError:
            continue
        if "comment" not in d and "commentCount" not in d and d.get("@type") != "DiscussionForumPosting":
            continue
        comments: list[dict] = []

        def walk(nodes):
            for c in nodes or []:
                cid = re.search(r"note-(\d+)", c.get("url", ""))
                if cid:
                    comments.append({"id": cid[1], "text": html_to_text(c.get("text")).strip(), "url": c["url"],
                                     "author": (c.get("author") or {}).get("name"), "created": c.get("datePublished")})
                walk(c.get("comment"))
        walk(d.get("comment"))
        return {"title": d.get("headline", ""), "text": html_to_text(d.get("text") or d.get("description")).strip(),
                "author": (d.get("author") or {}).get("name"), "created": d.get("datePublished"),
                "replies": d.get("commentCount") or len(comments), "comments": comments}
    return None


def fetch_okky(cfg: dict, http: Http, robots, since: dt.datetime, res: FetchResult) -> None:
    for board in cfg.get("boards", []):  # "spaces/codex", "community/ai"
        try:
            raw = _get(http, robots, f"{OKKY}/{board}")
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"okky {board}: {e}")
            continue
        section = re.escape(board) if board.startswith("spaces/") else "articles"
        ids = sorted(set(re.findall(rf'href="/{section}/(\d+)', raw)), key=int, reverse=True)
        if not ids:
            res.errors.append(f"okky {board}: 0 rows parsed (markup changed?)")
        old = 0
        for pid in ids[:cfg.get("posts_per_run", 10)]:
            url = f"{OKKY}/{board if board.startswith('spaces/') else 'articles'}/{pid}"
            try:
                post = parse_okky_post(_get(http, robots, url))
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"okky {pid}: {e}")
                continue
            if not post:
                res.errors.append(f"okky {pid}: no post data (markup changed?)")
                continue
            if (_when(post["created"]) or since) < since:
                old += 1
                if old >= 2:  # newest first: the rest is older still
                    break
                continue
            _add(res, cfg, "okky", pid, url, board.split("/")[-1], post)
