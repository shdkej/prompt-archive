"""Shared helpers: paths, env, normalization, hashing, JSONL IO, HTTP."""

from __future__ import annotations

import datetime as dt
import hashlib
import html
import json
import os
import re
import time
import unicodedata
from pathlib import Path
from typing import Iterable, Iterator

import requests

USER_AGENT = "market-radar/0.1 (weekly research script; low volume)"

# ---------------------------------------------------------------- env / paths


def load_env_file(path: str | os.PathLike | None) -> None:
    """Load simple KEY=VALUE lines into os.environ without overriding existing values.

    Lines that are not KEY=VALUE (multi-line values, comments) are skipped.
    Values are never printed.
    """
    if not path:
        return
    p = Path(path).expanduser()
    if not p.is_file():
        return
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        m = re.match(r"^\s*(?:export\s+)?([A-Z_][A-Z0-9_]*)=(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "'\"":
            val = val[1:-1]
        os.environ.setdefault(key, val)


class Paths:
    """Runtime data layout under MARKET_RADAR_HOME (never inside the skill repo)."""

    def __init__(self, home: str | os.PathLike, week: str, cluster: str | None = None):
        self.home = Path(home).expanduser().resolve()
        self.week = week
        self.cluster = cluster
        # each cluster keeps its own seen ledger, history and reports; config and lock stay shared
        self.root = self.home / "clusters" / cluster if cluster else self.home
        self.state = self.root / "state"
        self.pages = self.state / "pages"
        self.data = self.root / "data"
        self.reports = self.root / "reports"
        for d in (self.state, self.pages, self.data / "raw", self.data / "filtered",
                  self.data / "extracted", self.data / "verified", self.data / "dlq",
                  self.reports):
            d.mkdir(parents=True, exist_ok=True)

    def week_file(self, kind: str, ext: str = "jsonl") -> Path:
        return self.data / kind / f"{self.week}.{ext}"

    @property
    def report(self) -> Path:
        return self.reports / f"{self.week}.md"

    @property
    def report_html(self) -> Path:
        return self.reports / f"{self.week}.html"

    @property
    def report_png(self) -> Path:
        return self.reports / f"{self.week}.png"

    @property
    def posts_html(self) -> Path:
        return self.reports / f"{self.week}.posts.html"

    @property
    def posts_pdf(self) -> Path:
        return self.reports / f"{self.week}.posts.pdf"

    @property
    def summary(self) -> Path:
        return self.reports / f"{self.week}.summary.txt"

    @property
    def run_json(self) -> Path:
        return self.reports / f"{self.week}.run.json"


LEGACY_CLUSTER = "solo_agent"


def migrate_flat_layout(home: str | os.PathLike) -> str | None:
    """Move a pre-cluster layout (<home>/{data,state,reports}) under clusters/solo_agent once.

    Only solo_agent ever ran on the flat layout. Returns the cluster moved into, or None.
    """
    home = Path(home).expanduser().resolve()
    old = [home / d for d in ("data", "state", "reports") if (home / d).exists()]
    dest = home / "clusters" / LEGACY_CLUSTER
    if not old or dest.exists():
        return None
    dest.mkdir(parents=True)
    for d in old:
        d.rename(dest / d.name)
    return LEGACY_CLUSTER


def iso_week(now: dt.datetime | None = None) -> str:
    now = now or dt.datetime.now(dt.timezone.utc)
    y, w, _ = now.isocalendar()
    return f"{y}-W{w:02d}"


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def to_iso(ts: float | int | None) -> str | None:
    if ts is None:
        return None
    return dt.datetime.fromtimestamp(float(ts), dt.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- text

_QUOTE_MAP = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'",
    "“": '"', "”": '"', "„": '"', "″": '"',
    "–": "-", "—": "-", "−": "-",
    "…": "...",
    " ": " ",
})
_ZERO_WIDTH = re.compile(r"[​-‏⁠﻿]")
_WS = re.compile(r"\s+")


def normalize(text: str | None) -> str:
    """Normalization used on BOTH sides of the quote-existence check."""
    if not text:
        return ""
    t = html.unescape(text)
    t = unicodedata.normalize("NFKC", t)
    t = t.translate(_QUOTE_MAP)
    t = _ZERO_WIDTH.sub("", t)
    t = _WS.sub(" ", t).strip().lower()
    return t


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    t = re.sub(r"(?is)<(script|style|noscript|svg|template)[^>]*>.*?</\1>", " ", raw)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|li|h[1-6]|tr|section|article)>", "\n", t)
    t = re.sub(r"(?s)<[^>]+>", " ", t)
    t = html.unescape(t)
    lines = [_WS.sub(" ", ln).strip() for ln in t.splitlines()]
    return "\n".join(ln for ln in lines if ln)


_HANGUL = re.compile(r"[가-힣]")
_LATIN = re.compile(r"[A-Za-z]")


def detect_lang(text: str) -> str:
    h = len(_HANGUL.findall(text or ""))
    l = len(_LATIN.findall(text or ""))
    if h + l == 0:
        return "en"
    return "ko" if h / (h + l) >= 0.3 else "en"


def sha256(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def short_hash(text: str, n: int = 10) -> str:
    return sha256(text)[:n]


def author_hash(source: str, author: str | None) -> str | None:
    """Store only a salted hash of the author handle (independence counting, no PII)."""
    if not author or author in ("[deleted]", "AutoModerator"):
        return None
    salt = os.environ.get("MARKET_RADAR_AUTHOR_SALT", "market-radar")
    return short_hash(f"{salt}:{source}:{author}", 12)


# ---------------------------------------------------------------- jsonl


def read_jsonl(path: Path) -> Iterator[dict]:
    if not path.exists():
        return
    with path.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    """Atomic overwrite (a rerun of the same week replaces its own file)."""
    tmp = path.with_suffix(path.suffix + ".tmp")
    n = 0
    with tmp.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
            n += 1
    tmp.replace(path)
    return n


def append_jsonl(path: Path, rows: Iterable[dict]) -> None:
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_json(path: Path, obj) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def read_json(path: Path, default):
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- http


class Http:
    """Polite HTTP client: fixed delay between requests, one retry on 429/5xx."""

    def __init__(self, delay_sec: float = 2.5, timeout: float = 25):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = USER_AGENT
        self.delay = delay_sec
        self.timeout = timeout
        self._last = 0.0
        self.requests = 0

    def _wait(self):
        gap = time.monotonic() - self._last
        if gap < self.delay:
            time.sleep(self.delay - gap)
        self._last = time.monotonic()

    def get(self, url: str, **kw) -> requests.Response:
        kw.setdefault("timeout", self.timeout)
        for attempt in range(2):
            self._wait()
            self.requests += 1
            r = self.s.get(url, **kw)
            if r.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                time.sleep(max(self.delay * 4, 10))
                continue
            return r
        return r

    def post(self, url: str, **kw) -> requests.Response:
        kw.setdefault("timeout", self.timeout)
        self._wait()
        self.requests += 1
        return self.s.post(url, **kw)
