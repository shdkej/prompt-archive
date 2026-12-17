#!/usr/bin/env python3
"""Private loopback static server for minimal-collection-reels Tailscale Serve previews.

Binds 127.0.0.1 only, blocks hidden files and path traversal, and supports HTTP Range
(206 Partial Content) so MP4 videos stream cleanly on iOS Safari and desktop browsers.

Usage:
  python3 serve_preview.py --dir <output_dir> --port <port> --prefix /cards/<slug>/
"""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
import argparse
import mimetypes
import re

EXTRA_MIME = {
    ".html": "text/html; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".md": "text/plain; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
}


def make_handler(root: Path, prefix: str):
    norm_prefix = "/" + prefix.strip("/") + "/"
    bare_prefix = norm_prefix.rstrip("/")

    def resolve_path(raw_path: str) -> Path | None:
        p = unquote(urlsplit(raw_path).path)
        if p.startswith(norm_prefix):
            p = p[len(norm_prefix):]
        p = p.lstrip("/")
        if not p:
            p = "index.html"
        parts = Path(p).parts
        if not parts or any(x in ("..", ".") or x.startswith(".") for x in parts):
            return None
        target = (root / p).resolve()
        if not target.is_file() or (target != root and root not in target.parents):
            return None
        return target

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def _serve(self, send_body: bool):
            path = urlsplit(self.path).path
            if path == bare_prefix and bare_prefix != "":
                self.send_response(301)
                self.send_header("Location", norm_prefix)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                return

            target = resolve_path(self.path)
            if target is None:
                self.send_response(404)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", "9")
                self.send_header("Connection", "close")
                self.end_headers()
                if send_body:
                    self.wfile.write(b"Not Found")
                return

            size = target.stat().st_size
            mime = EXTRA_MIME.get(target.suffix.lower()) or mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            rng = self.headers.get("Range")
            start, end, status = 0, size - 1, 200
            if rng:
                m = re.match(r"bytes=(\d*)-(\d*)", rng.strip())
                if m:
                    s_str, e_str = m.groups()
                    if s_str:
                        start = int(s_str)
                        end = int(e_str) if e_str else size - 1
                    elif e_str:
                        start = max(0, size - int(e_str))
                        end = size - 1
                    end = min(end, size - 1)
                    if start <= end < size:
                        status = 206
                    else:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        return

            length = end - start + 1
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(length))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()

            if send_body:
                with target.open("rb") as f:
                    f.seek(start)
                    left = length
                    while left > 0:
                        chunk = f.read(min(65536, left))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        left -= len(chunk)

        def do_GET(self):
            self._serve(True)

        def do_HEAD(self):
            self._serve(False)

        def log_message(self, fmt, *args):
            pass

    return Handler


class ReusableThreadingHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


def main():
    ap = argparse.ArgumentParser(description="Serve a minimal-collection-reels output folder on 127.0.0.1")
    ap.add_argument("--dir", required=True, help="Output folder containing index.html and media files")
    ap.add_argument("--port", type=int, required=True, help="Unused local loopback port")
    ap.add_argument("--prefix", default="/", help="Tailscale Serve path prefix (e.g. /cards/brain-stacking/)")
    args = ap.parse_args()

    root = Path(args.dir).resolve()
    if not root.is_dir():
        raise SystemExit(f"Not a directory: {root}")
    server = ReusableThreadingHTTPServer(("127.0.0.1", args.port), make_handler(root, args.prefix))
    server.serve_forever()


if __name__ == "__main__":
    main()
