# -*- coding: utf-8 -*-
"""
generate_shiro_webp_clips.py — Deterministic 14 Animated WebP Alpha Clip Generator

Renders lightweight (< 80 KB each) transparent-background looping animated WebP
clips from public/assets/shiro_portraits/*.svg via PyQt6 QSvgRenderer + Pillow
so public/assets/shiro_clips/ works out-of-the-box on Web & PyQt6 QMovie.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QGuiApplication, QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer

ROOT_DIR = Path(__file__).resolve().parent.parent
PORTRAITS_DIR = ROOT_DIR / "public" / "assets" / "shiro_portraits"
CLIPS_DIR = ROOT_DIR / "public" / "assets" / "shiro_clips"

CANVAS_PX = 160
MAX_CLIP_BYTES = 80 * 1024


def render_svg_to_pil(svg_path: Path, size: int = CANVAS_PX) -> Image.Image:
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError(f"Invalid SVG asset: {svg_path}")
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    painter = QPainter(img)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    renderer.render(painter)
    painter.end()

    ptr = img.bits()
    ptr.setsize(img.sizeInBytes())
    raw = bytes(ptr)
    # Qt ARGB32 on little-endian stores bytes as B, G, R, A -> Pillow raw mode "BGRA"
    return Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1).copy()


def _transform_frame(
    base: Image.Image,
    *,
    dx: float = 0.0,
    dy: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    angle_deg: float = 0.0,
    glitch_px: int = 0,
) -> Image.Image:
    w, h = base.size
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    nw = max(8, int(round(w * scale_x)))
    nh = max(8, int(round(h * scale_y)))
    scaled = base.resize((nw, nh), Image.Resampling.LANCZOS)
    if abs(angle_deg) > 0.01:
        scaled = scaled.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=False)
    px = int(round((w - nw) / 2.0 + dx))
    py = int(round((h - nh) / 2.0 + dy))
    canvas.alpha_composite(scaled, (px, py))

    if glitch_px > 0:
        r, g, b, a = canvas.split()
        r_shift = Image.new("L", (w, h), 0)
        b_shift = Image.new("L", (w, h), 0)
        r_shift.paste(r, (-glitch_px, 0))
        b_shift.paste(b, (glitch_px, 0))
        canvas = Image.merge("RGBA", (r_shift, g, b_shift, a))
    return canvas


def _save_webp(frames: list[Image.Image], durations_ms: list[int], out_path: Path, loop: int = 0) -> int:
    for quality in (76, 62, 48, 36):
        frames[0].save(
            out_path,
            format="WEBP",
            save_all=True,
            append_images=frames[1:],
            duration=durations_ms,
            loop=loop,
            disposal=2,
            background=(0, 0, 0, 0),
            lossless=False,
            quality=quality,
            method=4,
        )
        size = out_path.stat().st_size
        if size <= MAX_CLIP_BYTES:
            return size
    return out_path.stat().st_size


def _make_idle_frames(idle: Image.Image, blink: Image.Image, amp_y: float, scale_amp: float, tilt_amp: float) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []
    n = 10
    for i in range(n):
        phase = (2.0 * math.pi * i) / n
        dy = math.sin(phase) * amp_y
        sy = 1.0 + math.sin(phase) * scale_amp
        sx = 1.0 - math.sin(phase) * (scale_amp * 0.45)
        ang = math.sin(phase * 0.5) * tilt_amp
        src = blink if i == 7 else idle
        frames.append(_transform_frame(src, dy=dy, scale_x=sx, scale_y=sy, angle_deg=ang))
        durations.append(95 if i == 7 else 135)
    return frames, durations


def _make_talk_frames(idle: Image.Image, talk: Image.Image, bounce_y: float, shake_x: float = 0.0) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []
    pattern = [
        (talk, 0.0, -bounce_y, 1.02, 1.03, 95),
        (idle, shake_x * 0.6, 0.4, 1.00, 0.99, 85),
        (talk, -shake_x * 0.6, -bounce_y * 1.2, 1.03, 1.04, 100),
        (idle, 0.0, 0.0, 1.00, 1.00, 90),
        (talk, shake_x * 0.4, -bounce_y * 0.7, 1.01, 1.02, 90),
        (idle, 0.0, 0.3, 1.00, 0.99, 105),
    ]
    for src, dx, dy, sx, sy, dur in pattern:
        frames.append(_transform_frame(src, dx=dx, dy=dy, scale_x=sx, scale_y=sy))
        durations.append(dur)
    return frames, durations


def main() -> int:
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)

    facets = ("trickster", "cold_prodigy", "yandere_berserk", "sleepy_deredere")
    sprites: dict[str, dict[str, Image.Image]] = {}
    for fk in facets:
        sprites[fk] = {
            expr: render_svg_to_pil(PORTRAITS_DIR / f"{fk}_{expr}.svg")
            for expr in ("idle", "talk", "blink")
        }

    jobs: list[tuple[str, list[Image.Image], list[int]]] = []

    # 4 IDLE loops
    idle_cfg = {
        "trickster": (2.2, 0.016, 1.1),
        "cold_prodigy": (1.4, 0.010, 0.3),
        "yandere_berserk": (2.0, 0.020, 1.4),
        "sleepy_deredere": (2.8, 0.018, 1.8),
    }
    for fk in facets:
        amp_y, s_amp, t_amp = idle_cfg[fk]
        fr, dur = _make_idle_frames(sprites[fk]["idle"], sprites[fk]["blink"], amp_y, s_amp, t_amp)
        jobs.append((f"idle_{fk}.webp", fr, dur))

    # 4 TALK loops
    talk_cfg = {
        "trickster": (2.6, 0.8),
        "cold_prodigy": (1.5, 0.2),
        "yandere_berserk": (2.8, 2.2),
        "sleepy_deredere": (1.8, 0.4),
    }
    for fk in facets:
        by, sx = talk_cfg[fk]
        fr, dur = _make_talk_frames(sprites[fk]["idle"], sprites[fk]["talk"], by, sx)
        jobs.append((f"talk_{fk}.webp", fr, dur))

    # 6 ONE_SHOT_REACTION loops
    jobs.append((
        "react_gambit_brilliant.webp",
        [
            _transform_frame(sprites["trickster"]["idle"], dy=1.5, scale_x=0.98, scale_y=0.97),
            _transform_frame(sprites["trickster"]["talk"], dy=-5.5, scale_x=1.05, scale_y=1.06, angle_deg=-2.5),
            _transform_frame(sprites["trickster"]["talk"], dy=-3.5, scale_x=1.04, scale_y=1.04, angle_deg=2.0),
            _transform_frame(sprites["trickster"]["talk"], dy=-4.5, scale_x=1.05, scale_y=1.05, angle_deg=-1.5),
            _transform_frame(sprites["trickster"]["idle"], dy=-1.0, scale_x=1.02, scale_y=1.02, angle_deg=0.5),
            _transform_frame(sprites["trickster"]["idle"], dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [80, 120, 110, 110, 120, 140],
    ))
    jobs.append((
        "react_player_blunder_taunt.webp",
        [
            _transform_frame(sprites["trickster"]["talk"], dx=-1.5, dy=-2.5, scale_x=1.02, scale_y=1.03, angle_deg=-3.0),
            _transform_frame(sprites["trickster"]["idle"], dx=1.5, dy=-0.5, scale_x=1.01, scale_y=0.99, angle_deg=3.0),
            _transform_frame(sprites["trickster"]["talk"], dx=-1.2, dy=-3.0, scale_x=1.03, scale_y=1.03, angle_deg=-2.2),
            _transform_frame(sprites["trickster"]["idle"], dx=1.2, dy=-0.5, scale_x=1.00, scale_y=1.00, angle_deg=2.2),
            _transform_frame(sprites["trickster"]["talk"], dx=0.0, dy=-1.8, scale_x=1.02, scale_y=1.02, angle_deg=-1.0),
            _transform_frame(sprites["trickster"]["idle"], dx=0.0, dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [95, 95, 95, 95, 100, 140],
    ))
    jobs.append((
        "react_yandere_jumpscare.webp",
        [
            _transform_frame(sprites["yandere_berserk"]["idle"], scale_x=0.96, scale_y=0.96),
            _transform_frame(sprites["yandere_berserk"]["talk"], dx=-4.0, dy=-2.0, scale_x=1.10, scale_y=1.10, glitch_px=3),
            _transform_frame(sprites["yandere_berserk"]["talk"], dx=4.0, dy=1.5, scale_x=1.08, scale_y=1.08, glitch_px=2),
            _transform_frame(sprites["yandere_berserk"]["talk"], dx=-3.0, dy=-1.0, scale_x=1.09, scale_y=1.09, glitch_px=3),
            _transform_frame(sprites["yandere_berserk"]["idle"], dx=2.0, dy=0.0, scale_x=1.05, scale_y=1.05, glitch_px=1),
            _transform_frame(sprites["yandere_berserk"]["idle"], scale_x=1.00, scale_y=1.00),
        ],
        [65, 75, 75, 75, 85, 120],
    ))
    jobs.append((
        "react_time_scramble_panic.webp",
        [
            _transform_frame(sprites["cold_prodigy"]["blink"], dx=-3.5, dy=-1.5, scale_x=1.03, scale_y=1.03, angle_deg=-2.5),
            _transform_frame(sprites["cold_prodigy"]["talk"], dx=3.5, dy=-2.0, scale_x=1.04, scale_y=1.02, angle_deg=2.5),
            _transform_frame(sprites["cold_prodigy"]["blink"], dx=-3.0, dy=1.0, scale_x=1.02, scale_y=1.04, angle_deg=-2.0),
            _transform_frame(sprites["cold_prodigy"]["talk"], dx=3.0, dy=-1.0, scale_x=1.03, scale_y=1.03, angle_deg=2.0),
            _transform_frame(sprites["cold_prodigy"]["blink"], dx=-1.5, dy=0.5, scale_x=1.01, scale_y=1.01, angle_deg=-1.0),
            _transform_frame(sprites["cold_prodigy"]["idle"], dx=0.0, dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [65, 65, 65, 65, 75, 110],
    ))
    jobs.append((
        "react_victory_smug.webp",
        [
            _transform_frame(sprites["trickster"]["idle"], dy=0.0, scale_x=1.00, scale_y=1.00),
            _transform_frame(sprites["trickster"]["talk"], dy=-2.5, scale_x=1.04, scale_y=1.04, angle_deg=1.5),
            _transform_frame(sprites["trickster"]["idle"], dy=-4.0, scale_x=1.05, scale_y=1.05, angle_deg=-1.0),
            _transform_frame(sprites["trickster"]["talk"], dy=-3.0, scale_x=1.04, scale_y=1.04, angle_deg=1.2),
            _transform_frame(sprites["trickster"]["idle"], dy=-1.2, scale_x=1.02, scale_y=1.02),
            _transform_frame(sprites["trickster"]["idle"], dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [100, 130, 140, 130, 120, 160],
    ))
    jobs.append((
        "react_defeat_glitch.webp",
        [
            _transform_frame(sprites["sleepy_deredere"]["idle"], dy=0.0, scale_x=1.00, scale_y=1.00),
            _transform_frame(sprites["sleepy_deredere"]["blink"], dx=-2.5, dy=2.5, scale_x=0.98, scale_y=0.97, glitch_px=4),
            _transform_frame(sprites["sleepy_deredere"]["blink"], dx=2.0, dy=4.0, scale_x=0.96, scale_y=0.95, glitch_px=2),
            _transform_frame(sprites["sleepy_deredere"]["idle"], dx=-1.5, dy=3.5, scale_x=0.97, scale_y=0.96, glitch_px=3),
            _transform_frame(sprites["sleepy_deredere"]["blink"], dx=0.5, dy=4.5, scale_x=0.96, scale_y=0.95, glitch_px=1),
            _transform_frame(sprites["sleepy_deredere"]["blink"], dy=3.0, scale_x=0.98, scale_y=0.97),
        ],
        [90, 95, 110, 95, 120, 180],
    ))

    print(f"Generating {len(jobs)} animated WebP clips into {CLIPS_DIR}...")
    total_bytes = 0
    for filename, frames, durations in jobs:
        out_path = CLIPS_DIR / filename
        sz = _save_webp(frames, durations, out_path, loop=0)
        total_bytes += sz
        kb = sz / 1024.0
        status = "OK" if sz <= MAX_CLIP_BYTES else "OVER_80KB"
        print(f"  [{status}] {filename:32s} {kb:5.1f} KB ({len(frames)} frames)")
        if sz > MAX_CLIP_BYTES:
            print(f"WARNING: {filename} exceeded 80 KB cap!", file=sys.stderr)
    print(f"Done: {len(jobs)} clips, total {total_bytes / 1024.0:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
