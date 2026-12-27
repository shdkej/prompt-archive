"""Render the one-page A4 HTML digest to a PNG with headless Chrome (code only).

Slack does not render HTML attachments, so the cron uploads this PNG instead.
Failure never blocks the report: the caller gets ``(False, reason)``; a clipped page still yields
an image with detail ``overflow``.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path

A4_W, A4_H = 794, 1123  # 210x297mm at 96dpi
CANDIDATES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")


def find_chrome() -> str | None:
    env = os.environ.get("MARKET_RADAR_CHROME")
    if env and shutil.which(env):
        return shutil.which(env)
    for name in CANDIDATES:
        p = shutil.which(name)
        if p:
            return p
    return None


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)


def render_png(html_path: Path, png_path: Path) -> tuple[bool, str]:
    """-> (made, detail). made: a non-empty PNG exists. detail: ``ok`` if the page fit one A4 sheet,
    ``overflow``/``unknown`` if the image may be clipped, else the failure reason."""
    chrome = find_chrome()
    if not chrome:
        return False, "chrome_not_found (set MARKET_RADAR_CHROME)"
    base = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", f"--window-size={A4_W},{A4_H}",
            "--virtual-time-budget=3000"]
    uri = html_path.resolve().as_uri()
    try:
        dom = _run(base + ["--dump-dom", uri])
        m = re.search(r'data-fit="([^"]+)"', dom.stdout or "")
        fit = m.group(1) if m else "unknown"
        png_path.parent.mkdir(parents=True, exist_ok=True)
        png_path.unlink(missing_ok=True)
        shot = _run(base + ["--force-device-scale-factor=2", "--hide-scrollbars",
                            f"--screenshot={png_path.resolve()}", uri])
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"chrome_failed: {type(e).__name__}"
    if shot.returncode != 0 or not png_path.exists() or png_path.stat().st_size == 0:
        return False, f"chrome_screenshot_failed: {(shot.stderr or '')[:160]}"
    return True, fit


def render_pdf(html_path: Path, pdf_path: Path) -> tuple[bool, str]:
    """Print a multi-page HTML list to PDF (links stay clickable). -> (made, detail)."""
    chrome = find_chrome()
    if not chrome:
        return False, "chrome_not_found (set MARKET_RADAR_CHROME)"
    try:
        pdf_path.parent.mkdir(parents=True, exist_ok=True)
        pdf_path.unlink(missing_ok=True)
        r = _run([chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
                  f"--print-to-pdf={pdf_path.resolve()}", html_path.resolve().as_uri()])
    except (subprocess.TimeoutExpired, OSError) as e:
        return False, f"chrome_failed: {type(e).__name__}"
    if r.returncode != 0 or not pdf_path.exists() or pdf_path.stat().st_size == 0:
        return False, f"chrome_pdf_failed: {(r.stderr or '')[:160]}"
    return True, "ok"
