"""Deterministic collectors. No LLM here.

Every fetcher returns FetchResult(items, errors, pending_state). A fetcher never raises:
a failing source records an error and the run continues (the circuit breaker reports it).
"""

from __future__ import annotations

import datetime as dt
import difflib
import os
import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import quote

from .common import (Http, author_hash, detect_lang, html_to_text, read_json, sha256,
                     short_hash, to_iso, utcnow)


@dataclass
class FetchResult:
    source: str
    items: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    pending_state: dict = field(default_factory=dict)  # written only when the run finalizes
    youtube_videos: list[dict] = field(default_factory=list)


def make_item(*, source_id: str, source: str, kind: str, url: str, text: str,
              title: str = "", author: str | None = None, created_at: str | None = None,
              score: float | None = None, fidelity: str = "full", meta: dict | None = None) -> dict:
    text = (text or "").strip()
    return {
        "source_id": source_id,
        "source": source,
        "kind": kind,
        "url": url,
        "title": (title or "").strip(),
        "text": text,
        "lang": detect_lang(f"{title} {text}"),
        "author_hash": author_hash(source, author),
        "created_at": created_at,
        "score": score,
        "fidelity": fidelity,
        "content_hash": sha256(f"{(title or '').strip()}\n{text}"),
        "meta": meta or {},
    }


# ---------------------------------------------------------------- reddit


class _RedditAuth:
    """Application-only OAuth if REDDIT_CLIENT_ID/SECRET exist, else anonymous JSON."""

    def __init__(self, http: Http):
        self.http = http
        self.base = "https://www.reddit.com"
        self.headers: dict = {}
        cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
        if cid and secret:
            r = http.post("https://www.reddit.com/api/v1/access_token",
                          auth=(cid, secret), data={"grant_type": "client_credentials"})
            r.raise_for_status()
            self.headers = {"Authorization": f"bearer {r.json()['access_token']}"}
            self.base = "https://oauth.reddit.com"

    @property
    def mode(self) -> str:
        return "oauth" if self.headers else "anonymous"

    def get(self, path: str, **params):
        r = self.http.get(self.base + path, headers=self.headers, params={"raw_json": 1, **params})
        ctype = r.headers.get("content-type", "")
        if r.status_code != 200 or "json" not in ctype:
            raise RuntimeError(f"HTTP {r.status_code} {ctype.split(';')[0]} {path} ({self.mode}; "
                               "set REDDIT_CLIENT_ID/SECRET if anonymous)")
        return r.json()


ARCTIC = "https://arctic-shift.photon-reddit.com/api"
_SKIP_AUTHORS = {"AutoModerator", "[deleted]"}
_SKIP_BODIES = {"", "[removed]", "[deleted]"}


def _arctic_page(http: Http, kind: str, sub: str, after: int, before: int | None, fields: str) -> list[dict]:
    params = {"subreddit": sub, "after": after, "limit": 100, "sort": "desc", "fields": fields}
    if before:
        params["before"] = before
    err = ""
    for attempt in range(2):  # the archive returns occasional transient 422 / timeouts
        if attempt:
            time.sleep(10)
        r = http.get(f"{ARCTIC}/{kind}/search", params=params)
        if r.status_code == 200 and "json" in r.headers.get("content-type", ""):
            d = r.json()
            if not d.get("error"):
                return d.get("data") or []
            err = f"arctic-shift {kind} r/{sub}: {d['error']}"
        else:
            err = f"HTTP {r.status_code} arctic-shift {kind} r/{sub}: {getattr(r, 'text', '')[:120]}"
    raise RuntimeError(err)


def _arctic_recent(http: Http, kind: str, sub: str, after: int, limit: int, fields: str) -> list[dict]:
    """Newest first, paged with `before` until `limit` rows or the window start."""
    out: list[dict] = []
    before = None
    while len(out) < limit:
        page = _arctic_page(http, kind, sub, after, before, fields)
        out.extend(page)
        if len(page) < 100:
            break
        before = int(page[-1]["created_utc"])
    return out[:limit]


def fetch_reddit_arctic(cfg: list[dict], http: Http, cap: int, days: int = 9) -> FetchResult:
    """Arctic Shift public archive of Reddit (no key). Rows are captured seconds after posting,
    so score / num_comments are ~0 and cannot rank; the prefilter picks the signal instead.
    The archive lags Reddit by a few days: a 9-day window plus seen-ids keeps weeks gap-free."""
    res = FetchResult("reddit")
    after = int(time.time()) - days * 86400
    for sub in cfg:
        name = sub["subreddit"]
        try:
            posts = _arctic_recent(http, "posts", name, after, sub.get("max_posts", 100),
                                   "id,author,created_utc,title,selftext,num_comments")
            comments = _arctic_recent(http, "comments", name, after, sub.get("max_comments", 100),
                                      "id,author,created_utc,body,link_id")
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"r/{name}: {e}")
            continue
        for p in posts:
            body = p.get("selftext") or ""
            if p.get("author") in _SKIP_AUTHORS or body in ("[removed]", "[deleted]"):
                continue  # removed by mods or the author; link posts ("") stay as title-only
            res.items.append(make_item(
                source_id=f"rd_{p['id']}", source=f"reddit/r/{name}", kind="post",
                url=f"https://www.reddit.com/r/{name}/comments/{p['id']}/",
                title=p.get("title", ""), text=body,
                author=p.get("author"), created_at=to_iso(p.get("created_utc")),
                meta={"via": "arctic_shift"}))
        for c in comments:
            body = c.get("body") or ""
            if c.get("author") in _SKIP_AUTHORS or body in _SKIP_BODIES:
                continue
            link = str(c.get("link_id") or "").removeprefix("t3_")
            res.items.append(make_item(
                source_id=f"rdc_{c['id']}", source=f"reddit/r/{name}", kind="comment",
                url=f"https://www.reddit.com/r/{name}/comments/{link}/_/{c['id']}/",
                text=body, author=c.get("author"), created_at=to_iso(c.get("created_utc")),
                meta={"parent_post": f"rd_{link}", "via": "arctic_shift"}))
    # no cap here: max_posts / max_comments bound each subreddit, and collect() applies the
    # per-source cap after moving signal-bearing items to the front
    return res


def fetch_reddit(cfg: list[dict], http: Http, cap: int, backend: str = "auto") -> FetchResult:
    """backend: auto (OAuth when REDDIT_CLIENT_ID/SECRET are set, else Arctic Shift),
    oauth, or arctic_shift."""
    has_keys = bool(os.environ.get("REDDIT_CLIENT_ID") and os.environ.get("REDDIT_CLIENT_SECRET"))
    if backend == "arctic_shift" or (backend == "auto" and not has_keys):
        return fetch_reddit_arctic(cfg, http, cap)
    res = FetchResult("reddit")
    try:
        api = _RedditAuth(http)
    except Exception as e:  # noqa: BLE001
        res.errors.append(f"reddit auth failed: {e}")
        return res
    for sub in cfg:
        name = sub["subreddit"]
        try:
            listing = api.get(f"/r/{name}/{sub.get('sort', 'top')}",
                              t=sub.get("time_filter", "week"), limit=sub.get("limit", 25))
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"r/{name}: {e}")
            continue
        posts = [c["data"] for c in listing.get("data", {}).get("children", [])]
        for p in posts:
            if p.get("stickied"):
                continue
            res.items.append(make_item(
                source_id=f"rd_{p['id']}", source=f"reddit/r/{name}", kind="post",
                url="https://www.reddit.com" + p.get("permalink", ""),
                title=p.get("title", ""), text=p.get("selftext", ""), author=p.get("author"),
                created_at=to_iso(p.get("created_utc")), score=p.get("score"),
                meta={"num_comments": p.get("num_comments")}))
        # top comments of the most-discussed posts: pain often lives in replies
        top = sorted(posts, key=lambda p: p.get("num_comments", 0), reverse=True)
        for p in top[: sub.get("comments_top_posts", 3)]:
            if p.get("num_comments", 0) < 3:
                continue
            try:
                thread = api.get(f"/comments/{p['id']}", sort="top",
                                 limit=sub.get("comments_per_post", 20), depth=1)
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"r/{name} comments {p['id']}: {e}")
                continue
            for c in thread[1]["data"]["children"] if len(thread) > 1 else []:
                d = c.get("data", {})
                if c.get("kind") != "t1" or not d.get("body"):
                    continue
                res.items.append(make_item(
                    source_id=f"rdc_{d['id']}", source=f"reddit/r/{name}", kind="comment",
                    url="https://www.reddit.com" + d.get("permalink", ""),
                    title=p.get("title", ""), text=d["body"], author=d.get("author"),
                    created_at=to_iso(d.get("created_utc")), score=d.get("score"),
                    meta={"parent_post": f"rd_{p['id']}"}))
        if len(res.items) >= cap:
            break
    res.items = res.items[:cap]
    return res


# ---------------------------------------------------------------- hacker news


def fetch_hn(cfg: dict, http: Http, cap: int, days: int = 7) -> FetchResult:
    res = FetchResult("hn")
    since = int((utcnow() - dt.timedelta(days=days)).timestamp())
    for q in cfg.get("queries", []):
        try:
            r = http.get("https://hn.algolia.com/api/v1/search_by_date", params={
                "query": q, "tags": "(story,comment)", "hitsPerPage": cfg.get("hits_per_query", 20),
                "numericFilters": f"created_at_i>{since}"})
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"hn '{q}': {e}")
            continue
        for h in r.json().get("hits", []):
            is_comment = "comment" in h.get("_tags", [])
            text = html_to_text(h.get("comment_text") if is_comment else h.get("story_text"))
            res.items.append(make_item(
                source_id=f"hn_{h['objectID']}", source="hn", kind="comment" if is_comment else "post",
                url=f"https://news.ycombinator.com/item?id={h['objectID']}",
                title=h.get("story_title") or h.get("title") or "", text=text,
                author=h.get("author"), created_at=h.get("created_at"), score=h.get("points"),
                meta={"query": q}))
    # same hit can match several queries
    uniq = {i["source_id"]: i for i in res.items}
    res.items = list(uniq.values())[:cap]
    return res


# ---------------------------------------------------------------- app store


def _lookup_app_id(http: Http, name: str, country: str) -> int | None:
    r = http.get("https://itunes.apple.com/search",
                 params={"term": name, "entity": "software", "country": country, "limit": 5})
    r.raise_for_status()
    results = r.json().get("results", [])
    if not results:
        return None
    exact = [x for x in results if x.get("trackName", "").lower().startswith(name.lower())]
    return (exact or results)[0]["trackId"]


def fetch_app_store(cfg: dict, http: Http, cap: int, ids_path: Path, days: int = 14) -> FetchResult:
    res = FetchResult("app_store")
    cache = read_json(ids_path, {})
    max_rating = cfg.get("max_rating", 3)
    since = utcnow() - dt.timedelta(days=days)
    for t in cfg.get("targets", []):
        name = t["app_name"]
        for country in t.get("countries") or cfg.get("countries", ["kr"]):
            key = f"{country}:{name}"
            app_id = t.get("track_id") if str(t.get("track_id", "")).isdigit() else cache.get(key)
            try:
                if not app_id:
                    app_id = _lookup_app_id(http, name, country)
                    if not app_id:
                        res.errors.append(f"app_store lookup none: {key}")
                        continue
                    res.pending_state.setdefault("app_ids", {})[key] = app_id
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"app_store lookup {key}: {e}")
                continue
            for page in range(1, cfg.get("pages", 2) + 1):
                url = (f"https://itunes.apple.com/{country}/rss/customerreviews/page={page}"
                       f"/id={app_id}/sortby=mostRecent/json")
                try:
                    r = http.get(url)
                    r.raise_for_status()
                    entries = r.json().get("feed", {}).get("entry", [])
                except Exception as e:  # noqa: BLE001
                    res.errors.append(f"app_store {key} p{page}: {e}")
                    break
                if isinstance(entries, dict):
                    entries = [entries]
                if page == 1 and not entries:
                    res.errors.append(f"app_store {key}: review feed empty")
                stop = False
                for e in entries:
                    if "im:rating" not in e:
                        continue  # first entry can be app metadata
                    rating = int(e["im:rating"]["label"])
                    updated = e.get("updated", {}).get("label")
                    try:
                        if updated and dt.datetime.fromisoformat(updated) < since:
                            stop = True
                            continue
                    except ValueError:
                        pass
                    if rating > max_rating:
                        continue
                    rid = e.get("id", {}).get("label", short_hash(e["content"]["label"]))
                    res.items.append(make_item(
                        source_id=f"as_{country}_{rid}", source=f"app_store/{name}", kind="review",
                        url=f"https://apps.apple.com/{country}/app/id{app_id}?see-all=reviews",
                        title=e.get("title", {}).get("label", ""), text=e["content"]["label"],
                        author=e.get("author", {}).get("name", {}).get("label"),
                        created_at=updated, score=rating,
                        meta={"app": name, "country": country, "rating": rating,
                              "version": e.get("im:version", {}).get("label")}))
                if stop or not entries:
                    break
    res.items = res.items[:cap]
    return res


# ---------------------------------------------------------------- rss / atom

_ATOM = "{http://www.w3.org/2005/Atom}"


def fetch_feed(cfg: dict, http: Http, cap: int) -> FetchResult:
    name = cfg["name"]
    res = FetchResult(f"feed/{name}")
    try:
        r = http.get(cfg["feed_url"])
        r.raise_for_status()
        root = ET.fromstring(r.content)
    except Exception as e:  # noqa: BLE001
        res.errors.append(f"feed {name}: {e}")
        return res
    entries = root.findall(f".//{_ATOM}entry") or root.findall(".//item")
    for e in entries:
        def tx(tag):
            el = e.find(f"{_ATOM}{tag}")
            if el is None:
                el = e.find(tag)
            return (el.text or "") if el is not None else ""
        link_el = e.find(f"{_ATOM}link")
        link = link_el.get("href") if link_el is not None else tx("link")
        body = tx("content") or tx("summary") or tx("description")
        uid = tx("id") or tx("guid") or link
        res.items.append(make_item(
            source_id=f"fd_{name}_{short_hash(uid)}", source=f"feed/{name}", kind="post",
            url=link, title=tx("title"), text=html_to_text(body),
            created_at=tx("published") or tx("updated") or tx("pubDate") or None))
    res.items = res.items[:cap]
    return res


# ---------------------------------------------------------------- competitor pages


def page_text(raw_html: str) -> str:
    """Main visible text, normalized so cosmetic HTML churn does not change the hash."""
    text = html_to_text(raw_html)
    lines = []
    for ln in text.splitlines():
        ln = re.sub(r"\s+", " ", ln).strip()
        if len(ln) < 3:
            continue
        lines.append(ln)
    return "\n".join(lines)


def diff_text(old: str, new: str, max_chars: int = 4000) -> tuple[list[str], list[str]]:
    sm = difflib.SequenceMatcher(a=old.splitlines(), b=new.splitlines(), autojunk=False)
    added, removed = [], []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op in ("replace", "delete"):
            removed += sm.a[a0:a1]
        if op in ("replace", "insert"):
            added += sm.b[b0:b1]

    def clip(xs):
        out, total = [], 0
        for x in xs:
            total += len(x)
            if total > max_chars:
                out.append("…")
                break
            out.append(x)
        return out
    return clip(added), clip(removed)


def fetch_competitors(urls: list[str], http: Http, pages_dir: Path, hashes: dict) -> FetchResult:
    res = FetchResult("competitor")
    for url in urls:
        key = short_hash(url, 12)
        try:
            r = http.get(url, headers={"Accept": "text/html"})
            r.raise_for_status()
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"competitor {url}: {e}")
            continue
        text = page_text(r.text)
        if len(text) < 300:
            res.errors.append(f"competitor {url}: only {len(text)} chars (JS-rendered or blocked)")
            continue
        h = sha256(text)
        res.pending_state.setdefault("pages", {})[key] = {"url": url, "hash": h, "text": text}
        prev = hashes.get(key)
        if not prev:
            continue  # first sighting = baseline only
        if prev.get("hash") == h:
            continue
        old_path = pages_dir / f"{key}.txt"
        old = old_path.read_text(encoding="utf-8") if old_path.exists() else ""
        added, removed = diff_text(old, text)
        if not added and not removed:
            continue
        body = "ADDED:\n" + "\n".join(added) + "\n\nREMOVED:\n" + "\n".join(removed)
        res.items.append(make_item(
            source_id=f"cp_{key}_{h[:8]}", source="competitor", kind="page_diff", url=url,
            title=url, text=body, created_at=utcnow().isoformat(timespec="seconds"),
            meta={"added": added, "removed": removed, "prev_hash": prev.get("hash"), "hash": h}))
    return res


# ---------------------------------------------------------------- youtube

YT = "https://www.googleapis.com/youtube/v3"


def _transcript(video_id: str, langs: list[str]) -> tuple[list[dict] | None, str | None]:
    """Return ([{start, text}], error). Optional dependency; datacenter IPs often get blocked."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
    except ImportError:
        return None, "youtube-transcript-api not installed"
    try:
        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):
            fetched = api.fetch(video_id, languages=langs)
            rows = [{"start": s.start, "text": s.text} for s in fetched]
        else:  # pre-1.0 API
            rows = [{"start": s["start"], "text": s["text"]}
                    for s in YouTubeTranscriptApi.get_transcript(video_id, languages=langs)]
        return rows, None
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}"


BLOCK_ERRORS = {"IpBlocked", "RequestBlocked", "TooManyRequests", "YouTubeRequestFailed"}


def fetch_youtube(cfg: dict, http: Http, quota: dict) -> FetchResult:
    res = FetchResult("youtube")
    key = os.environ.get(cfg.get("api_key_env", "YOUTUBE_API_KEY"))
    if not key:
        res.errors.append("youtube: API key env missing")
        return res
    since = (utcnow() - dt.timedelta(days=cfg.get("published_within_days", 30)))
    hook_sec = cfg.get("hook_seconds", 45)
    langs = cfg.get("transcript_languages", ["ko", "en"])
    use_transcript = cfg.get("transcript", "auto") not in ("off", False)  # YAML reads bare off as False
    transcript_blocked = 0

    def api(path, units, **params):
        quota["units"] = quota.get("units", 0) + units
        r = http.get(f"{YT}/{path}", params={**params, "key": key})
        if r.status_code != 200:
            msg = r.json().get("error", {}).get("message", "") if r.headers.get(
                "content-type", "").startswith("application/json") else ""
            raise RuntimeError(f"HTTP {r.status_code} {path} {msg[:120]}")
        return r.json()

    for q in cfg.get("queries", []):
        try:
            found = api("search", 100, part="id", q=q, type="video",
                        order=cfg.get("order", "viewCount"), maxResults=cfg.get("videos_per_query", 10),
                        publishedAfter=since.strftime("%Y-%m-%dT%H:%M:%SZ"),
                        regionCode=cfg.get("region", "KR"), relevanceLanguage=cfg.get("language", "ko"))
            ids = [x["id"]["videoId"] for x in found.get("items", [])]
            if not ids:
                continue
            vids = api("videos", 1, part="snippet,statistics,contentDetails", id=",".join(ids))["items"]
            ch_ids = sorted({v["snippet"]["channelId"] for v in vids})
            chans = {c["id"]: c for c in api("channels", 1, part="statistics",
                                             id=",".join(ch_ids)).get("items", [])}
        except Exception as e:  # noqa: BLE001
            res.errors.append(f"youtube '{q}': {e}")
            continue
        for v in vids:
            vid, sn, st = v["id"], v["snippet"], v.get("statistics", {})
            views = int(st.get("viewCount", 0))
            subs = int(chans.get(sn["channelId"], {}).get("statistics", {}).get("subscriberCount", 0) or 0)
            rows, terr = (None, "not_attempted" if not use_transcript else "skipped_after_block")
            if use_transcript and transcript_blocked < 3:
                time.sleep(cfg.get("transcript_delay_sec", 6))  # bursts trigger IpBlocked
                rows, terr = _transcript(vid, langs)
                if terr in BLOCK_ERRORS:
                    transcript_blocked += 1
            head = " ".join(r["text"] for r in rows if r["start"] < hook_sec) if rows else None
            full = " ".join(r["text"] for r in rows) if rows else None
            video = {
                "video_id": vid, "query": q, "url": f"https://www.youtube.com/watch?v={vid}",
                "title": sn.get("title", ""), "channel": sn.get("channelTitle", ""),
                "published_at": sn.get("publishedAt"), "views": views, "subscribers": subs,
                "outlier_ratio": round(views / subs, 2) if subs else None,
                "description": sn.get("description", "")[:2000],
                "transcript_head": head, "transcript_full": full, "transcript_error": terr,
            }
            res.youtube_videos.append(video)
            try:
                th = api("commentThreads", 1, part="snippet", videoId=vid, order="relevance",
                         maxResults=min(100, cfg.get("comments_per_video", 30) * 2), textFormat="plainText")
            except Exception as e:  # noqa: BLE001
                res.errors.append(f"youtube comments {vid}: {str(e)[:80]}")
                continue
            comments = [t["snippet"]["topLevelComment"] for t in th.get("items", [])]
            comments.sort(key=lambda c: c["snippet"].get("likeCount", 0), reverse=True)
            for c in comments[: cfg.get("comments_per_video", 30)]:
                cs = c["snippet"]
                res.items.append(make_item(
                    source_id=f"ytc_{c['id']}", source="youtube", kind="video_comment",
                    url=f"https://www.youtube.com/watch?v={vid}&lc={c['id']}",
                    title=sn.get("title", ""), text=cs.get("textOriginal") or cs.get("textDisplay", ""),
                    author=cs.get("authorChannelId", {}).get("value") or cs.get("authorDisplayName"),
                    created_at=cs.get("publishedAt"), score=cs.get("likeCount"),
                    meta={"video_id": vid, "query": q}))
    if transcript_blocked >= 3:
        res.errors.append("youtube transcripts: 3+ failures, stopped trying (IP block likely)")
    return res
