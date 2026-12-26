# -*- coding: utf-8 -*-
"""
generate_shiro_webp_clips.py — Deterministic 14 Animated WebP Alpha Clip Generator

Renders lightweight (< 80 KB each) transparent-background infinitely looping (loop=0)
animated WebP clips primarily from the newer anime sticker artwork in
public/assets/shiro_stickers/*.png (falling back to SVG portraits only if a sticker
file is missing) so public/assets/shiro_clips/ renders crisp modern art on both
Web and PyQt6 QMovie.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageEnhance

ROOT_DIR = Path(__file__).resolve().parent.parent
STICKERS_DIR = ROOT_DIR / "public" / "assets" / "shiro_stickers"
PORTRAITS_DIR = ROOT_DIR / "public" / "assets" / "shiro_portraits"
CLIPS_DIR = ROOT_DIR / "public" / "assets" / "shiro_clips"

CANVAS_PX = 160
MAX_CLIP_BYTES = 80 * 1024


def render_svg_fallback(svg_path: Path, size: int = CANVAS_PX) -> Image.Image:
    from PyQt6.QtCore import Qt
    from PyQt6.QtGui import QGuiApplication, QImage, QPainter
    from PyQt6.QtSvg import QSvgRenderer

    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    renderer = QSvgRenderer(str(svg_path))
    if not renderer.isValid():
        raise RuntimeError(f"Invalid fallback SVG asset: {svg_path}")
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
    return Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1).copy()


def load_sticker_sprite(sticker_file: str, fallback_svg: str, size: int = CANVAS_PX) -> tuple[Image.Image, str]:
    """Load modern PNG sticker as primary artwork; SVG portrait is strictly last-resort fallback."""
    sticker_path = STICKERS_DIR / sticker_file
    if sticker_path.is_file():
        with Image.open(sticker_path) as raw:
            rgba = raw.convert("RGBA")
            # Trim excess transparent margin slightly while keeping clean framing
            bbox = rgba.getbbox()
            if bbox:
                rgba = rgba.crop(bbox)
            inner = int(round(size * 0.92))
            rgba.thumbnail((inner, inner), Image.Resampling.LANCZOS)
            canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
            ox = (size - rgba.width) // 2
            oy = size - rgba.height - max(2, (size - inner) // 2)
            canvas.alpha_composite(rgba, (ox, oy))
            return canvas, f"sticker:{sticker_file}"
    svg_path = PORTRAITS_DIR / fallback_svg
    return render_svg_fallback(svg_path, size), f"svg-fallback:{fallback_svg}"


def _transform_frame(
    base: Image.Image,
    *,
    dx: float = 0.0,
    dy: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    angle_deg: float = 0.0,
    glitch_px: int = 0,
    tint_rgb: tuple[int, int, int, float] | None = None,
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

    if tint_rgb is not None:
        tr, tg, tb, strength = tint_rgb
        if strength > 0.01:
            r, g, b, a = canvas.split()
            overlay = Image.new("RGBA", (w, h), (tr, tg, tb, 0))
            overlay.putalpha(a.point(lambda v: int(v * strength)))
            canvas = Image.alpha_composite(canvas, overlay)

    if glitch_px > 0:
        r, g, b, a = canvas.split()
        r_shift = Image.new("L", (w, h), 0)
        b_shift = Image.new("L", (w, h), 0)
        r_shift.paste(r, (-glitch_px, 0))
        b_shift.paste(b, (glitch_px, 0))
        canvas = Image.merge("RGBA", (r_shift, g, b_shift, a))
    return canvas


def _save_webp(frames: list[Image.Image], durations_ms: list[int], out_path: Path, loop: int = 0) -> int:
    for quality in (76, 64, 52, 42, 34):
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


def _make_idle_frames(
    primary: Image.Image,
    alt_frame: Image.Image,
    amp_y: float,
    scale_amp: float,
    tilt_amp: float,
    *,
    tint_rgb: tuple[int, int, int, float] | None = None,
    use_alt_on_blink: bool = True,
) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []
    n = 8
    for i in range(n):
        phase = (2.0 * math.pi * i) / n
        dy = math.sin(phase) * amp_y
        sy = 1.0 + math.sin(phase) * scale_amp
        sx = 1.0 - math.sin(phase) * (scale_amp * 0.4)
        ang = math.sin(phase) * tilt_amp
        src = alt_frame if (use_alt_on_blink and i == 5) else primary
        t_now = None
        if tint_rgb is not None:
            tr, tg, tb, base_s = tint_rgb
            t_now = (tr, tg, tb, base_s * (0.55 + 0.45 * (0.5 + 0.5 * math.sin(phase))))
        frames.append(_transform_frame(src, dy=dy, scale_x=sx, scale_y=sy, angle_deg=ang, tint_rgb=t_now))
        durations.append(180 if (use_alt_on_blink and i == 5) else 155)
    return frames, durations


def _make_talk_frames(
    idle_src: Image.Image,
    talk_src: Image.Image,
    bounce_y: float,
    shake_x: float = 0.0,
    tint_rgb: tuple[int, int, int, float] | None = None,
) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []
    pattern = [
        (talk_src, 0.0, -bounce_y, 1.02, 1.03, -0.8, 105),
        (idle_src, shake_x * 0.5, 0.5, 1.00, 0.99, 0.5, 95),
        (talk_src, -shake_x * 0.5, -bounce_y * 1.15, 1.03, 1.04, 0.9, 110),
        (idle_src, 0.0, 0.0, 1.00, 1.00, -0.3, 100),
        (talk_src, shake_x * 0.35, -bounce_y * 0.75, 1.02, 1.02, 0.6, 100),
        (idle_src, 0.0, 0.4, 1.00, 0.99, 0.0, 115),
    ]
    for src, dx, dy, sx, sy, ang, dur in pattern:
        frames.append(_transform_frame(src, dx=dx, dy=dy, scale_x=sx, scale_y=sy, angle_deg=ang, tint_rgb=tint_rgb))
        durations.append(dur)
    return frames, durations


def main() -> int:
    CLIPS_DIR.mkdir(parents=True, exist_ok=True)

    # Load all modern anime stickers with strict SVG fallback only if missing
    sticker_defs = {
        "sleepy": ("01_sleepy_rest.png", "sleepy_deredere_idle.svg"),
        "thinking": ("02_thinking.png", "cold_prodigy_blink.svg"),
        "smile": ("03_warm_smile.png", "trickster_idle.svg"),
        "giggle": ("04_giggle.png", "trickster_talk.svg"),
        "shocked": ("05_shocked.png", "yandere_berserk_talk.svg"),
        "confused": ("06_confused.png", "trickster_blink.svg"),
        "dozing": ("07_dozing.png", "sleepy_deredere_blink.svg"),
        "blush": ("08_shy_blush.png", "sleepy_deredere_talk.svg"),
        "pout": ("09_pout.png", "yandere_berserk_idle.svg"),
        "teary": ("10_teary_sad.png", "sleepy_deredere_blink.svg"),
        "focused": ("11_focused.png", "cold_prodigy_idle.svg"),
        "smug": ("12_smug_thumbs_up.png", "trickster_talk.svg"),
    }

    s: dict[str, Image.Image] = {}
    sources_used: dict[str, str] = {}
    for key, (png_name, svg_name) in sticker_defs.items():
        img, origin = load_sticker_sprite(png_name, svg_name)
        s[key] = img
        sources_used[key] = origin

    # Slight contrast boost on yandere/pout so berserk mood pops cleanly
    pout_fierce = ImageEnhance.Contrast(s["pout"]).enhance(1.08)
    crimson_tint = (239, 68, 68, 0.14)

    jobs: list[tuple[str, list[Image.Image], list[int]]] = []

    # 4 IDLE loops
    fr, dur = _make_idle_frames(s["smile"], s["giggle"], 2.2, 0.015, 1.0, use_alt_on_blink=True)
    jobs.append(("idle_trickster.webp", fr, dur))
    fr, dur = _make_idle_frames(s["focused"], s["thinking"], 1.4, 0.010, 0.4, use_alt_on_blink=True)
    jobs.append(("idle_cold_prodigy.webp", fr, dur))
    fr, dur = _make_idle_frames(pout_fierce, s["shocked"], 2.0, 0.018, 1.3, tint_rgb=crimson_tint, use_alt_on_blink=False)
    jobs.append(("idle_yandere_berserk.webp", fr, dur))
    fr, dur = _make_idle_frames(s["sleepy"], s["dozing"], 2.6, 0.016, 1.6, use_alt_on_blink=True)
    jobs.append(("idle_sleepy_deredere.webp", fr, dur))

    # 4 TALK loops
    fr, dur = _make_talk_frames(s["smile"], s["giggle"], 2.4, 0.7)
    jobs.append(("talk_trickster.webp", fr, dur))
    fr, dur = _make_talk_frames(s["focused"], s["thinking"], 1.5, 0.25)
    jobs.append(("talk_cold_prodigy.webp", fr, dur))
    fr, dur = _make_talk_frames(pout_fierce, s["shocked"], 2.7, 2.0, tint_rgb=crimson_tint)
    jobs.append(("talk_yandere_berserk.webp", fr, dur))
    fr, dur = _make_talk_frames(s["sleepy"], s["blush"], 1.8, 0.4)
    jobs.append(("talk_sleepy_deredere.webp", fr, dur))

    # 6 ONE_SHOT_REACTION loops (all loop=0 so QMovie/Web never freeze on last frame)
    jobs.append((
        "react_gambit_brilliant.webp",
        [
            _transform_frame(s["smile"], dy=1.5, scale_x=0.98, scale_y=0.97),
            _transform_frame(s["smug"], dy=-5.0, scale_x=1.05, scale_y=1.06, angle_deg=-2.2),
            _transform_frame(s["giggle"], dy=-3.0, scale_x=1.04, scale_y=1.04, angle_deg=1.8),
            _transform_frame(s["smug"], dy=-4.2, scale_x=1.05, scale_y=1.05, angle_deg=-1.2),
            _transform_frame(s["smug"], dy=-1.0, scale_x=1.02, scale_y=1.02, angle_deg=0.4),
            _transform_frame(s["smile"], dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [100, 140, 125, 130, 130, 150],
    ))
    jobs.append((
        "react_player_blunder_taunt.webp",
        [
            _transform_frame(s["giggle"], dx=-1.5, dy=-2.5, scale_x=1.02, scale_y=1.03, angle_deg=-2.8),
            _transform_frame(s["smug"], dx=1.5, dy=-0.5, scale_x=1.01, scale_y=0.99, angle_deg=2.6),
            _transform_frame(s["giggle"], dx=-1.2, dy=-3.0, scale_x=1.03, scale_y=1.03, angle_deg=-2.0),
            _transform_frame(s["smug"], dx=1.2, dy=-0.5, scale_x=1.00, scale_y=1.00, angle_deg=2.0),
            _transform_frame(s["giggle"], dx=0.0, dy=-1.8, scale_x=1.02, scale_y=1.02, angle_deg=-0.8),
            _transform_frame(s["smug"], dx=0.0, dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [110, 110, 110, 110, 115, 150],
    ))
    jobs.append((
        "react_yandere_jumpscare.webp",
        [
            _transform_frame(pout_fierce, scale_x=0.97, scale_y=0.97, tint_rgb=crimson_tint),
            _transform_frame(s["shocked"], dx=-3.8, dy=-2.0, scale_x=1.09, scale_y=1.09, glitch_px=3, tint_rgb=(239, 68, 68, 0.20)),
            _transform_frame(pout_fierce, dx=3.8, dy=1.2, scale_x=1.07, scale_y=1.07, glitch_px=2, tint_rgb=crimson_tint),
            _transform_frame(s["shocked"], dx=-2.6, dy=-1.0, scale_x=1.08, scale_y=1.08, glitch_px=3, tint_rgb=(239, 68, 68, 0.18)),
            _transform_frame(pout_fierce, dx=1.8, dy=0.0, scale_x=1.04, scale_y=1.04, glitch_px=1, tint_rgb=crimson_tint),
            _transform_frame(pout_fierce, scale_x=1.00, scale_y=1.00, tint_rgb=crimson_tint),
        ],
        [80, 90, 90, 90, 100, 140],
    ))
    jobs.append((
        "react_time_scramble_panic.webp",
        [
            _transform_frame(s["shocked"], dx=-3.2, dy=-1.5, scale_x=1.03, scale_y=1.03, angle_deg=-2.4),
            _transform_frame(s["confused"], dx=3.2, dy=-2.0, scale_x=1.04, scale_y=1.02, angle_deg=2.4),
            _transform_frame(s["shocked"], dx=-2.8, dy=1.0, scale_x=1.02, scale_y=1.04, angle_deg=-1.8),
            _transform_frame(s["confused"], dx=2.8, dy=-1.0, scale_x=1.03, scale_y=1.03, angle_deg=1.8),
            _transform_frame(s["shocked"], dx=-1.4, dy=0.5, scale_x=1.01, scale_y=1.01, angle_deg=-0.8),
            _transform_frame(s["focused"], dx=0.0, dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [80, 80, 80, 80, 95, 130],
    ))
    jobs.append((
        "react_victory_smug.webp",
        [
            _transform_frame(s["smile"], dy=0.0, scale_x=1.00, scale_y=1.00),
            _transform_frame(s["smug"], dy=-2.5, scale_x=1.04, scale_y=1.04, angle_deg=1.5),
            _transform_frame(s["giggle"], dy=-3.8, scale_x=1.05, scale_y=1.05, angle_deg=-1.0),
            _transform_frame(s["smug"], dy=-2.8, scale_x=1.04, scale_y=1.04, angle_deg=1.2),
            _transform_frame(s["smug"], dy=-1.0, scale_x=1.02, scale_y=1.02),
            _transform_frame(s["smile"], dy=0.0, scale_x=1.00, scale_y=1.00),
        ],
        [115, 145, 150, 145, 130, 165],
    ))
    jobs.append((
        "react_defeat_glitch.webp",
        [
            _transform_frame(s["teary"], dy=0.0, scale_x=1.00, scale_y=1.00),
            _transform_frame(s["confused"], dx=-2.2, dy=2.2, scale_x=0.98, scale_y=0.97, glitch_px=3),
            _transform_frame(s["teary"], dx=1.8, dy=3.5, scale_x=0.96, scale_y=0.95, glitch_px=2),
            _transform_frame(s["teary"], dx=-1.2, dy=3.0, scale_x=0.97, scale_y=0.96, glitch_px=2),
            _transform_frame(s["confused"], dx=0.5, dy=3.8, scale_x=0.97, scale_y=0.96, glitch_px=1),
            _transform_frame(s["teary"], dy=2.6, scale_x=0.98, scale_y=0.97),
        ],
        [105, 110, 125, 110, 135, 185],
    ))

    fallback_used = [v for v in sources_used.values() if v.startswith("svg-fallback:")]
    print(
        f"Generating {len(jobs)} animated WebP clips (loop=0, primary=shiro_stickers PNG, "
        f"svg_fallbacks={len(fallback_used)}) into {CLIPS_DIR}..."
    )
    total_bytes = 0
    for filename, frames, durations in jobs:
        out_path = CLIPS_DIR / filename
        nbytes = _save_webp(frames, durations, out_path, loop=0)
        total_bytes += nbytes
        with Image.open(out_path) as check:
            anim = bool(getattr(check, "is_animated", False))
            nfr = int(getattr(check, "n_frames", 1))
            lp = check.info.get("loop", 0)
        status = "OK" if (anim and lp == 0 and nbytes <= MAX_CLIP_BYTES) else "WARN"
        print(f"  [{status}] {filename:34s} {nbytes/1024:5.1f} KB  frames={nfr:2d}  loop={lp}  animated={anim}")
    print(f"Done. Total size: {total_bytes/1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
