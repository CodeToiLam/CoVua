#!/usr/bin/env python3
"""Slice Shiro's 3x4 expression sheet into 12 clean, high-res transparent PNG stickers.

Uses pure Python stdlib + ImageMagick `convert` (no Pillow/NumPy required):
1. Measures the flat gray sheet background RGB directly from outer border pixels.
2. Runs boundary BFS flood-fill so ONLY outer gray background is removed, keeping
   the thick white die-cut borders and all interior shading 100% opaque.
3. Applies smooth 2px edge feathering + white-border color decontamination (zero gray halo).
4. Extracts connected components across the whole sheet (so horns/ears never clip at grid lines).
5. Centers each sticker inside a uniform padded square RGBA canvas, resized to 512x512 PNG.
6. Writes /public/assets/shiro_stickers/<name>.png + manifest.json + dark-bg preview sheet.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import deque

SRC_IMAGE = "src/assets/images/shiro_expression_sheet_1798180645500.jpg"
OUT_DIR = "public/assets/shiro_stickers"
TARGET_SIZE = 512
PADDING_RATIO = 0.06  # uniform padding on each side of the sticker square

STICKER_NAMES = [
    ("01_sleepy_rest", "sleepy_rest", "Sleepy dreamy half-lidded gaze resting cheek on hand"),
    ("02_thinking", "thinking", "Curious thinking with finger on chin"),
    ("03_warm_smile", "warm_smile", "Soft warm smile"),
    ("04_giggle", "giggle", "Giggling behind sweater sleeve"),
    ("05_shocked", "shocked", "Wide-eyed shocked with perked ears"),
    ("06_confused", "confused", "Confused head tilt with drooping ears"),
    ("07_dozing", "dozing", "Peacefully dozing with eyes closed"),
    ("08_shy_blush", "shy_blush", "Shy deep blush hiding lower face in sleeves"),
    ("09_pout", "pout", "Pouting puffed cheeks with furrowed white brows"),
    ("10_teary_sad", "teary_sad", "Teary sad eyes"),
    ("11_focused", "focused", "Focused attentive gaze"),
    ("12_smug_thumbs_up", "smug_thumbs_up", "Gentle smug grin with thumbs-up peeking from sleeve"),
]


def load_rgb(path: str) -> tuple[int, int, int, bytes]:
    ident = subprocess.check_output(["identify", "-format", "%w %h", path], text=True).strip()
    w_s, h_s = ident.split()
    w, h = int(w_s), int(h_s)
    raw = subprocess.check_output(["convert", path, "-depth", "8", "rgb:-"])
    assert len(raw) == w * h * 3, f"Expected {w*h*3} bytes, got {len(raw)}"
    return w, h, 3, raw


def median_bg_rgb(raw: bytes, w: int, h: int) -> tuple[float, float, float]:
    rs, gs, bs = [], [], []
    step = 4
    for x in range(0, w, step):
        for y in (0, 2, h - 3, h - 1):
            i = (y * w + x) * 3
            rs.append(raw[i])
            gs.append(raw[i + 1])
            bs.append(raw[i + 2])
    for y in range(0, h, step):
        for x in (0, 2, w - 3, w - 1):
            i = (y * w + x) * 3
            rs.append(raw[i])
            gs.append(raw[i + 1])
            bs.append(raw[i + 2])
    rs.sort()
    gs.sort()
    bs.sort()
    mid = len(rs) // 2
    return float(rs[mid]), float(gs[mid]), float(bs[mid])


def is_bg_pixel(r: int, g: int, b: int, bg_r: float, bg_g: float, bg_b: float, tol: float = 28.0) -> bool:
    chroma = max(r, g, b) - min(r, g, b)
    if chroma > 22:
        return False
    dr = abs(r - bg_r)
    dg = abs(g - bg_g)
    db = abs(b - bg_b)
    return dr <= tol and dg <= tol and db <= tol


def build_bg_mask(raw: bytes, w: int, h: int, bg_r: float, bg_g: float, bg_b: float) -> bytearray:
    """BFS flood-fill from image edges across neutral gray sheet background."""
    n = w * h
    bg = bytearray(n)
    q: deque[int] = deque()

    def try_seed(x: int, y: int) -> None:
        idx = y * w + x
        if bg[idx]:
            return
        p = idx * 3
        if is_bg_pixel(raw[p], raw[p + 1], raw[p + 2], bg_r, bg_g, bg_b, tol=30.0):
            bg[idx] = 1
            q.append(idx)

    for x in range(w):
        try_seed(x, 0)
        try_seed(x, h - 1)
    for y in range(h):
        try_seed(0, y)
        try_seed(w - 1, y)

    while q:
        idx = q.popleft()
        x = idx % w
        y = idx // w
        if x > 0:
            n_idx = idx - 1
            if not bg[n_idx]:
                p = n_idx * 3
                if is_bg_pixel(raw[p], raw[p + 1], raw[p + 2], bg_r, bg_g, bg_b, tol=30.0):
                    bg[n_idx] = 1
                    q.append(n_idx)
        if x + 1 < w:
            n_idx = idx + 1
            if not bg[n_idx]:
                p = n_idx * 3
                if is_bg_pixel(raw[p], raw[p + 1], raw[p + 2], bg_r, bg_g, bg_b, tol=30.0):
                    bg[n_idx] = 1
                    q.append(n_idx)
        if y > 0:
            n_idx = idx - w
            if not bg[n_idx]:
                p = n_idx * 3
                if is_bg_pixel(raw[p], raw[p + 1], raw[p + 2], bg_r, bg_g, bg_b, tol=30.0):
                    bg[n_idx] = 1
                    q.append(n_idx)
        if y + 1 < h:
            n_idx = idx + w
            if not bg[n_idx]:
                p = n_idx * 3
                if is_bg_pixel(raw[p], raw[p + 1], raw[p + 2], bg_r, bg_g, bg_b, tol=30.0):
                    bg[n_idx] = 1
                    q.append(n_idx)

    return bg


def find_components(bg: bytearray, w: int, h: int, min_area: int = 4000) -> list[tuple[int, int, int, int, int, float, float]]:
    """Find connected foreground components (stickers) with bounding boxes & centroids."""
    n = w * h
    visited = bytearray(n)
    comps = []
    for start in range(n):
        if bg[start] or visited[start]:
            continue
        q: deque[int] = deque([start])
        visited[start] = 1
        x0 = w
        y0 = h
        x1 = 0
        y1 = 0
        area = 0
        sx = 0
        sy = 0
        while q:
            idx = q.popleft()
            x = idx % w
            y = idx // w
            area += 1
            sx += x
            sy += y
            if x < x0:
                x0 = x
            if x > x1:
                x1 = x
            if y < y0:
                y0 = y
            if y > y1:
                y1 = y
            if x > 0:
                ni = idx - 1
                if not bg[ni] and not visited[ni]:
                    visited[ni] = 1
                    q.append(ni)
            if x + 1 < w:
                ni = idx + 1
                if not bg[ni] and not visited[ni]:
                    visited[ni] = 1
                    q.append(ni)
            if y > 0:
                ni = idx - w
                if not bg[ni] and not visited[ni]:
                    visited[ni] = 1
                    q.append(ni)
            if y + 1 < h:
                ni = idx + w
                if not bg[ni] and not visited[ni]:
                    visited[ni] = 1
                    q.append(ni)
        if area >= min_area:
            comps.append((x0, y0, x1, y1, area, sx / area, sy / area))
    return comps


def save_rgba_png(rgba: bytes, cw: int, ch: int, out_path: str, resize_to: int = TARGET_SIZE) -> None:
    cmd = [
        "convert",
        "-size",
        f"{cw}x{ch}",
        "-depth",
        "8",
        "rgba:-",
        "-alpha",
        "set",
        "-filter",
        "Lanczos",
        "-resize",
        f"{resize_to}x{resize_to}!",
        "-define",
        "png:compression-level=9",
        out_path,
    ]
    proc = subprocess.run(cmd, input=rgba, check=True)
    assert proc.returncode == 0


def build_sticker_rgba(
    raw: bytes,
    bg: bytearray,
    w: int,
    h: int,
    bbox: tuple[int, int, int, int],
    bg_lum: float,
) -> tuple[bytes, int]:
    """Extract sticker onto square transparent canvas with uniform padding & crisp white-edge AA."""
    x0, y0, x1, y1 = bbox
    bw = x1 - x0 + 1
    bh = y1 - y0 + 1
    max_dim = max(bw, bh)
    pad = max(8, int(round(max_dim * PADDING_RATIO)))
    canvas_sz = max_dim + pad * 2
    ox = (canvas_sz - bw) // 2
    oy = (canvas_sz - bh) // 2

    out = bytearray(canvas_sz * canvas_sz * 4)  # initialized to fully transparent (0,0,0,0)

    # Identify pixels strictly inside the component bbox that are NOT background,
    # and mark 1-2px outer rim adjacent to background for smooth white-border feathering.
    def is_near_bg(gx: int, gy: int, radius: int) -> bool:
        for dy in range(-radius, radius + 1):
            ny = gy + dy
            if ny < 0 or ny >= h:
                return True
            row_off = ny * w
            for dx in range(-radius, radius + 1):
                nx = gx + dx
                if nx < 0 or nx >= w:
                    return True
                if bg[row_off + nx]:
                    return True
        return False

    for ly in range(bh):
        gy = y0 + ly
        cy = oy + ly
        for lx in range(bw):
            gx = x0 + lx
            gidx = gy * w + gx
            if bg[gidx]:
                continue
            p = gidx * 3
            r, g, b = raw[p], raw[p + 1], raw[p + 2]
            alpha = 255
            # Smooth anti-aliased edge on pixels bordering the removed gray background
            if is_near_bg(gx, gy, 1):
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                chroma = max(r, g, b) - min(r, g, b)
                # Edge pixels are gray-to-white transitions against the die-cut border
                if chroma <= 28 and lum < 246.0:
                    t = (lum - (bg_lum + 4.0)) / max(1.0, (242.0 - (bg_lum + 4.0)))
                    if t <= 0.0:
                        continue
                    alpha = int(max(0, min(255, round(t * 255.0))))
                    # Decontaminate edge RGB toward crisp white so dark backgrounds have zero gray halo
                    r = 255
                    g = 255
                    b = 255
            elif is_near_bg(gx, gy, 2):
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                chroma = max(r, g, b) - min(r, g, b)
                if chroma <= 20 and bg_lum < lum < 240.0:
                    # Lift slight JPEG ringing on the outer white die-cut rim
                    r = min(255, int(r + (255 - r) * 0.75))
                    g = min(255, int(g + (255 - g) * 0.75))
                    b = min(255, int(b + (255 - b) * 0.75))

            dst = ((cy * canvas_sz) + (ox + lx)) * 4
            out[dst] = r
            out[dst + 1] = g
            out[dst + 2] = b
            out[dst + 3] = alpha

    return bytes(out), canvas_sz


def main() -> None:
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(".playwright-cli", exist_ok=True)

    w, h, _, raw = load_rgb(SRC_IMAGE)
    bg_r, bg_g, bg_b = median_bg_rgb(raw, w, h)
    bg_lum = 0.299 * bg_r + 0.587 * bg_g + 0.114 * bg_b
    print(f"Loaded {SRC_IMAGE}: {w}x{h}, detected bg RGB=({bg_r:.1f}, {bg_g:.1f}, {bg_b:.1f}), lum={bg_lum:.1f}")

    bg = build_bg_mask(raw, w, h, bg_r, bg_g, bg_b)
    comps = find_components(bg, w, h, min_area=4000)
    print(f"Detected {len(comps)} sticker components")
    if len(comps) != 12:
        for i, c in enumerate(comps):
            print(f"  comp {i}: bbox=({c[0]},{c[1]},{c[2]},{c[3]}) area={c[4]} center=({c[5]:.1f},{c[6]:.1f})")
        sys.exit(f"Expected 12 components, got {len(comps)}")

    # Sort into 4 rows (by centroid y) and 3 columns (by centroid x)
    comps_sorted_y = sorted(comps, key=lambda c: c[6])
    ordered = []
    for r in range(4):
        row = sorted(comps_sorted_y[r * 3 : (r + 1) * 3], key=lambda c: c[5])
        ordered.extend(row)

    manifest_entries = {}
    saved_paths = []
    for idx, comp in enumerate(ordered):
        file_stem, key, desc = STICKER_NAMES[idx]
        x0, y0, x1, y1, area, cx, cy = comp
        rgba, csz = build_sticker_rgba(raw, bg, w, h, (x0, y0, x1, y1), bg_lum)
        out_path = os.path.join(OUT_DIR, f"{file_stem}.png")
        save_rgba_png(rgba, csz, csz, out_path, resize_to=TARGET_SIZE)
        saved_paths.append(out_path)
        size_kb = os.path.getsize(out_path) / 1024.0
        manifest_entries[key] = {
            "id": key,
            "file": f"{file_stem}.png",
            "url": f"/assets/shiro_stickers/{file_stem}.png",
            "index": idx + 1,
            "description": desc,
            "source_bbox": [x0, y0, x1, y1],
            "canvas_px": TARGET_SIZE,
            "size_kb": round(size_kb, 1),
        }
        print(
            f"  [{idx+1:2d}] {file_stem}.png  bbox=({x0:3d},{y0:3d})-({x1:3d},{y1:3d})  "
            f"raw_sq={csz}px  -> {TARGET_SIZE}x{TARGET_SIZE}  {size_kb:.1f} KB"
        )

    manifest_path = os.path.join(OUT_DIR, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "version": "1.0.0",
                "source": SRC_IMAGE,
                "count": 12,
                "canvas_px": TARGET_SIZE,
                "padding_ratio": PADDING_RATIO,
                "stickers": manifest_entries,
            },
            f,
            indent=2,
        )
    print(f"Wrote {manifest_path}")

    # Build a dark zinc (#18181b) verification contact sheet so we can visually inspect edges & borders
    preview_path = ".playwright-cli/shiro_stickers_check.png"
    subprocess.run(
        [
            "montage",
            *saved_paths,
            "-background",
            "#18181b",
            "-geometry",
            "256x256+8+8",
            "-tile",
            "3x4",
            preview_path,
        ],
        check=True,
    )
    print(f"Wrote verification contact sheet: {preview_path}")


if __name__ == "__main__":
    main()
