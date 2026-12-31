#!/usr/bin/env python3
"""Remove visible Google Flow / Gemini sparkle (✦) watermarks from images.

Uses calibrated Reverse Alpha Blending + optional 2px boundary-ring harmonic
interpolation so interior/exterior textures stay razor-sharp while 1px edge
halos disappear. Never overwrites originals unless --in-place is passed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw

SKILL_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = SKILL_ROOT / "assets"
SUPPORTED_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

# Empirical floor/peak of bg_96.png (0.0078 dark noise floor, 0.5020 interior peak)
BG96_FLOOR = 0.0078
BG96_PEAK = 0.5020
BG48_FLOOR = 0.0078
BG48_PEAK = 0.5020

# Flow 2048x2048 calibrated constants (verified across 8 real Nano Banana / Flow PNGs):
#   x0 = 1638.4 (= 2048 * 0.8), y0 = 1638.4, size = 135.5
#   margin = 2048 - 1638.4 - 135.5 = 274.1
FLOW_SIZE_RATIO = 135.5 / 2048.0
FLOW_MARGIN_RATIO = 274.1 / 2048.0


def load_normalized_template(path: Path, floor: float, peak: float) -> Image.Image:
    raw = np.array(Image.open(path).convert("RGB"), dtype=np.float32).max(axis=2) / 255.0
    norm = np.clip((raw - floor) / (peak - floor), 0.0, 1.0)
    return Image.fromarray((norm * 255.0).astype(np.uint8), mode="L")


def preset_geometry(preset: str, width: int, height: int) -> Dict[str, float]:
    short_side = float(min(width, height))
    if preset == "flow":
        size = max(16.0, short_side * FLOW_SIZE_RATIO)
        margin = short_side * FLOW_MARGIN_RATIO
        return {
            "x": width - margin - size,
            "y": height - margin - size,
            "size": size,
            "alpha": 0.295,
            "gamma": 0.65,
            "seam_ring": 2,
            "template": "bg_96",
        }
    if preset == "compact":
        size = max(8.0, round(short_side / 32.0))
        margin = round(short_side / 16.0)
        return {
            "x": float(max(0, width - margin - size)),
            "y": float(max(0, height - margin - size)),
            "size": float(size),
            "alpha": 0.30,
            "gamma": 1.0,
            "seam_ring": 1,
            "template": "bg_96",
        }
    if preset == "inset":
        is_large = width > 1024 and height > 1024
        size = 96.0 if is_large else 48.0
        margin = 64.0 if is_large else 32.0
        return {
            "x": float(max(0, width - margin - size - 128.0)),
            "y": float(max(0, height - margin - size - 128.0)),
            "size": size,
            "alpha": 0.30,
            "gamma": 1.0,
            "seam_ring": 0,
            "template": "bg_96" if is_large else "bg_48",
        }
    if preset == "classic":
        is_large = width > 1024 and height > 1024
        size = 96.0 if is_large else 48.0
        margin = 64.0 if is_large else 32.0
        return {
            "x": float(width - margin - size),
            "y": float(height - margin - size),
            "size": size,
            "alpha": 0.502,
            "gamma": 1.0,
            "seam_ring": 0,
            "template": "bg_96" if is_large else "bg_48",
        }
    raise ValueError(f"Unknown preset: {preset}")


def render_mask(
    tpl_pil: Image.Image,
    x0: float,
    y0: float,
    size: float,
    box_x: int,
    box_y: int,
    box_w: int,
    box_h: int,
) -> np.ndarray:
    tpl_w = float(tpl_pil.width)
    sc = tpl_w / size
    warped = tpl_pil.transform(
        (box_w, box_h),
        Image.Transform.AFFINE,
        (sc, 0.0, (box_x - x0) * sc, 0.0, sc, (box_y - y0) * sc),
        resample=Image.Resampling.BILINEAR,
    )
    return np.array(warped, dtype=np.float32) / 255.0


def compute_ncc(rgb: np.ndarray, tpl_pil: Image.Image, cfg: Dict[str, float]) -> float:
    """Edge-gradient NCC along the sparkle contour (invariant to background lighting/steps)."""
    h, w = rgb.shape[:2]
    size = cfg["size"]
    pad = max(12, int(round(size * 0.25)))
    bx0 = max(0, int(np.floor(cfg["x"])) - pad)
    by0 = max(0, int(np.floor(cfg["y"])) - pad)
    bx1 = min(w, int(np.ceil(cfg["x"] + size)) + pad)
    by1 = min(h, int(np.ceil(cfg["y"] + size)) + pad)
    bw, bh = bx1 - bx0, by1 - by0
    if bw < 8 or bh < 8:
        return -1.0

    m = render_mask(tpl_pil, cfg["x"], cfg["y"], size, bx0, by0, bw, bh)
    patch = rgb[by0:by1, bx0:bx1].mean(axis=2)

    gx_p, gy_p = patch[:, 2:] - patch[:, :-2], patch[2:, :] - patch[:-2, :]
    gx_m, gy_m = m[:, 2:] - m[:, :-2], m[2:, :] - m[:-2, :]
    ex = np.abs(gx_m) > 0.02
    ey = np.abs(gy_m) > 0.02
    if not ex.any() and not ey.any():
        return 0.0

    num = float((gx_p[ex] * gx_m[ex]).sum() + (gy_p[ey] * gy_m[ey]).sum())
    den = float(
        np.sqrt(
            ((gx_p[ex] ** 2).sum() + (gy_p[ey] ** 2).sum())
            * ((gx_m[ex] ** 2).sum() + (gy_m[ey] ** 2).sum())
        )
    )
    if den < 1e-6:
        return 0.0
    return num / den


def detect_preset(
    rgb: np.ndarray, templates: Dict[str, Image.Image], candidates: Tuple[str, ...] = ("flow", "compact", "inset", "classic")
) -> Tuple[str, float, Dict[str, float]]:
    h, w = rgb.shape[:2]
    best_name = "flow"
    best_ncc = -1.0
    best_cfg = preset_geometry("flow", w, h)
    for name in candidates:
        cfg = preset_geometry(name, w, h)
        ncc = compute_ncc(rgb, templates[cfg["template"]], cfg)
        if ncc > best_ncc:
            best_ncc = ncc
            best_name = name
            best_cfg = cfg
    return best_name, best_ncc, best_cfg


def apply_removal(
    rgb: np.ndarray,
    tpl_pil: Image.Image,
    x0: float,
    y0: float,
    size: float,
    alpha_peak: float,
    gamma: float,
    seam_ring: int,
    seam_iters: int = 18,
) -> Tuple[np.ndarray, Tuple[int, int, int, int]]:
    h, w = rgb.shape[:2]
    pad = max(24, int(round(size * 0.25)))
    bx0 = max(0, int(np.floor(x0)) - pad)
    by0 = max(0, int(np.floor(y0)) - pad)
    bx1 = min(w, int(np.ceil(x0 + size)) + pad)
    by1 = min(h, int(np.ceil(y0 + size)) + pad)
    bw, bh = bx1 - bx0, by1 - by0

    m0 = render_mask(tpl_pil, x0, y0, size, bx0, by0, bw, bh)
    alpha = np.clip(np.power(np.clip(m0, 0.0, 1.0), gamma) * alpha_peak, 0.0, 0.99)
    mask = alpha >= 0.002
    a3 = alpha[:, :, None]

    out_rgb = rgb.copy()
    patch = out_rgb[by0:by1, bx0:bx1]
    cl = np.where(mask[:, :, None], (patch - a3 * 255.0) / (1.0 - a3), patch)
    cl = np.clip(cl, 0.0, 255.0)

    if seam_ring > 0 and seam_iters > 0:
        ring = (m0 > 0.01) & (m0 < 0.97)
        for _ in range(seam_ring - 1):
            r2 = ring.copy()
            r2[1:, :] |= ring[:-1, :]
            r2[:-1, :] |= ring[1:, :]
            r2[:, 1:] |= ring[:, :-1]
            r2[:, :-1] |= ring[:, 1:]
            ring = r2

        work = cl.copy()
        r_sub = ring[1:-1, 1:-1, None]
        for _ in range(seam_iters):
            avg = (
                work[:-2, 1:-1]
                + work[2:, 1:-1]
                + work[1:-1, :-2]
                + work[1:-1, 2:]
                + 0.5 * (work[:-2, :-2] + work[:-2, 2:] + work[2:, :-2] + work[2:, 2:])
            ) / 6.0
            work[1:-1, 1:-1] = np.where(r_sub, avg, work[1:-1, 1:-1])
        cl = work

    out_rgb[by0:by1, bx0:bx1] = np.clip(np.round(cl), 0.0, 255.0)
    return out_rgb, (bx0, by0, bx1, by1)


def collect_inputs(path: Path) -> List[Path]:
    if path.is_file():
        return [path]
    if path.is_dir():
        return sorted(
            p for p in path.iterdir() if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS and not p.name.startswith("_")
        )
    raise FileNotFoundError(f"Input path does not exist: {path}")


def default_output_path(src: Path, input_root: Path, out_arg: Optional[Path], in_place: bool) -> Path:
    if in_place:
        return src
    if input_root.is_file():
        if out_arg is None:
            return src.with_name(f"{src.stem}-cleaned{src.suffix}")
        if out_arg.suffix.lower() in SUPPORTED_EXTS:
            return out_arg
        return out_arg / src.name
    out_dir = out_arg if out_arg is not None else input_root.with_name(f"{input_root.name}-cleaned")
    return out_dir / src.name


def save_image(im_out: Image.Image, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    ext = dst.suffix.lower()
    if ext in {".jpg", ".jpeg"}:
        im_out.convert("RGB").save(dst, quality=95)
    elif ext == ".webp":
        im_out.save(dst, quality=95)
    else:
        im_out.save(dst)


def save_compare_sheet(pairs: List[Tuple[str, Image.Image, Image.Image]], dst: Path) -> None:
    if not pairs:
        return
    tile = 220
    cols_pairs = 2 if len(pairs) > 1 else 1
    rows = (len(pairs) + cols_pairs - 1) // cols_pairs
    sheet = Image.new("RGB", (tile * cols_pairs * 2, tile * rows), (24, 24, 24))
    for i, (label, before, after) in enumerate(pairs):
        b = before.resize((tile, tile), Image.Resampling.LANCZOS) if before.size != (tile, tile) else before.copy()
        a = after.resize((tile, tile), Image.Resampling.LANCZOS) if after.size != (tile, tile) else after.copy()
        for im, text in [(b, f"{label} BEFORE"), (a, f"{label} AFTER")]:
            dr = ImageDraw.Draw(im)
            dr.rectangle((0, 0, min(tile, len(text) * 7 + 10), 18), fill=(0, 0, 0))
            dr.text((4, 3), text, fill=(255, 255, 255))
        r = i // cols_pairs
        c = (i % cols_pairs) * 2
        sheet.paste(b, (c * tile, r * tile))
        sheet.paste(a, ((c + 1) * tile, r * tile))
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst)


def main() -> int:
    ap = argparse.ArgumentParser(description="Remove visible Google Flow / Gemini sparkle watermarks.")
    ap.add_argument("input", type=Path, help="Input image file or directory")
    ap.add_argument("--out", type=Path, default=None, help="Output file or directory (default: <name>-cleaned)")
    ap.add_argument("--in-place", action="store_true", help="Overwrite input files directly")
    ap.add_argument(
        "--preset",
        choices=["auto", "flow", "compact", "inset", "classic"],
        default="auto",
        help="Watermark layout preset (default: auto)",
    )
    ap.add_argument("--min-ncc", type=float, default=0.35, help="Auto mode detection threshold (default: 0.35)")
    ap.add_argument("--force", action="store_true", help="Force removal even when auto NCC is below --min-ncc")
    ap.add_argument("--x", type=float, default=None, help="Override watermark top-left X")
    ap.add_argument("--y", type=float, default=None, help="Override watermark top-left Y")
    ap.add_argument("--size", type=float, default=None, help="Override watermark size (px)")
    ap.add_argument("--alpha", type=float, default=None, help="Override peak alpha (0..0.99)")
    ap.add_argument("--gamma", type=float, default=None, help="Override edge gamma")
    ap.add_argument("--seam-ring", type=int, choices=[0, 1, 2], default=None, help="Boundary-ring polish width in px (0=off)")
    ap.add_argument("--compare", type=Path, default=None, help="Optional path to save 1:1 before/after comparison sheet")
    ap.add_argument("--json", action="store_true", help="Print JSON summary")
    args = ap.parse_args()

    if args.in_place and args.out is not None:
        ap.error("--in-place and --out cannot be used together")

    templates = {
        "bg_96": load_normalized_template(ASSETS_DIR / "bg_96.png", BG96_FLOOR, BG96_PEAK),
        "bg_48": load_normalized_template(ASSETS_DIR / "bg_48.png", BG48_FLOOR, BG48_PEAK),
    }

    inputs = collect_inputs(args.input)
    if not inputs:
        print(f"No supported images found in {args.input}", file=sys.stderr)
        return 1

    results = []
    compare_pairs: List[Tuple[str, Image.Image, Image.Image]] = []

    for src in inputs:
        im_orig = Image.open(src)
        mode = im_orig.mode
        arr = np.array(im_orig, dtype=np.float32)
        if arr.ndim == 2:
            rgb = np.stack([arr, arr, arr], axis=2)
            alpha_ch = None
        elif arr.shape[2] >= 4:
            rgb = arr[:, :, :3]
            alpha_ch = arr[:, :, 3:4]
        else:
            rgb = arr[:, :, :3]
            alpha_ch = None

        h, w = rgb.shape[:2]
        if args.preset == "auto":
            chosen, ncc, cfg = detect_preset(rgb, templates)
            if ncc < args.min_ncc and not args.force:
                results.append(
                    {
                        "input": str(src),
                        "status": "skipped",
                        "reason": f"low_ncc ({ncc:.3f} < {args.min_ncc})",
                        "best_preset": chosen,
                        "ncc": round(ncc, 4),
                    }
                )
                continue
        else:
            chosen = args.preset
            cfg = preset_geometry(chosen, w, h)
            ncc = compute_ncc(rgb, templates[cfg["template"]], cfg)

        x0 = args.x if args.x is not None else cfg["x"]
        y0 = args.y if args.y is not None else cfg["y"]
        size = args.size if args.size is not None else cfg["size"]
        alpha_peak = args.alpha if args.alpha is not None else cfg["alpha"]
        gamma = args.gamma if args.gamma is not None else cfg["gamma"]
        seam_ring = args.seam_ring if args.seam_ring is not None else int(cfg["seam_ring"])

        tpl = templates[cfg["template"]]
        cleaned_rgb, roi = apply_removal(rgb, tpl, x0, y0, size, alpha_peak, gamma, seam_ring)

        if mode == "RGBA" and alpha_ch is not None:
            out_arr = np.concatenate([cleaned_rgb, alpha_ch], axis=2).astype(np.uint8)
            im_out = Image.fromarray(out_arr, mode="RGBA")
        elif mode == "L":
            im_out = Image.fromarray(cleaned_rgb[:, :, 0].astype(np.uint8), mode="L")
        else:
            im_out = Image.fromarray(cleaned_rgb.astype(np.uint8), mode="RGB")

        dst = default_output_path(src, args.input, args.out, args.in_place)
        save_image(im_out, dst)

        if args.compare is not None:
            compare_pairs.append((src.stem, im_orig.convert("RGB").crop(roi), im_out.convert("RGB").crop(roi)))

        results.append(
            {
                "input": str(src),
                "output": str(dst),
                "status": "cleaned",
                "preset": chosen,
                "ncc": round(ncc, 4),
                "box": {"x": round(x0, 2), "y": round(y0, 2), "size": round(size, 2)},
                "alpha": alpha_peak,
                "gamma": gamma,
                "seam_ring": seam_ring,
            }
        )

    if args.compare is not None and compare_pairs:
        save_compare_sheet(compare_pairs, args.compare)

    if args.json:
        print(json.dumps({"count": len(results), "results": results}, ensure_ascii=False, indent=2))
    else:
        for r in results:
            if r["status"] == "cleaned":
                b = r["box"]
                print(
                    f"[OK] {Path(r['input']).name} -> {r['output']} "
                    f"(preset={r['preset']}, ncc={r['ncc']:.3f}, box={b['x']},{b['y']} {b['size']}px, ring={r['seam_ring']})"
                )
            else:
                print(f"[SKIP] {Path(r['input']).name}: {r['reason']} (best={r['best_preset']})")
        if args.compare is not None and compare_pairs:
            print(f"[COMPARE] {args.compare}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
