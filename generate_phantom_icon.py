# -*- coding: utf-8 -*-
"""
generate_phantom_icon.py — Tao file icon da do phan giai (phantom_chess.ico) cho ChessAssistant.exe.
Khong can cai them Pillow hay bat ky thu vien ngoai nao (chay thuan Python stdlib: math, struct, zlib).
Ho tro render anti-aliased (2x supersampling) dong bo 100% voi bieu tuong Phantom Crest cua ung dung.
"""

import math
import os
import struct
import sys
import zlib


def _dist_point_to_segment(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def _rounded_rect_sdf(px: float, py: float, cx: float, cy: float, hx: float, hy: float, r: float) -> float:
    qx = abs(px - cx) - (hx - r)
    qy = abs(py - cy) - (hy - r)
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - r


def _point_in_poly(px: float, py: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def _blend(dst: tuple[float, float, float, float], src: tuple[float, float, float, float]):
    sr, sg, sb, sa = src
    if sa <= 0.0:
        return dst
    dr, dg, db, da = dst
    out_a = sa + da * (1.0 - sa)
    if out_a <= 1e-9:
        return (0.0, 0.0, 0.0, 0.0)
    out_r = (sr * sa + dr * da * (1.0 - sa)) / out_a
    out_g = (sg * sa + dg * da * (1.0 - sa)) / out_a
    out_b = (sb * sa + db * da * (1.0 - sa)) / out_a
    return (out_r, out_g, out_b, out_a)


def _sample_phantom_crest(u: float, v: float) -> tuple[float, float, float, float]:
    """
    Sample 1 diem tren toa do chuan 0..64 cua bieu tuong PhantomCrestSvg:
      - Nen dark obsidian bo goc (#141822) + vien vang dong (#C89B54)
      - Vuong mien / Vua vang kim (#E6C384) + nen anh vang nhe
      - Mui ten do tham (#DC2626) dac trung che do Humiliate
    """
    col = (0.0, 0.0, 0.0, 0.0)

    # 1. Nen bo goc (rect x=4..60, y=4..60, rx=14)
    sd_bg = _rounded_rect_sdf(u, v, 32.0, 32.0, 28.0, 28.0, 14.0)
    if sd_bg < 1.2:
        # Radial dark gradient nhe
        d_c = math.hypot(u - 32.0, v - 26.0) / 42.0
        bg_r = max(14.0, 26.0 - d_c * 10.0)
        bg_g = max(18.0, 32.0 - d_c * 12.0)
        bg_b = max(26.0, 46.0 - d_c * 16.0)
        a_bg = max(0.0, min(1.0, 0.55 - sd_bg))
        col = _blend(col, (bg_r, bg_g, bg_b, a_bg))

        # Vien vang dong (#C89B54) do day ~2.2
        border_dist = abs(sd_bg + 0.6)
        if border_dist < 1.65:
            a_bd = max(0.0, min(1.0, (1.45 - border_dist) * 0.92))
            col = _blend(col, (200.0, 155.0, 84.0, a_bd * 0.92))

    # 2. Than vuong mien / Vua (fill + stroke)
    crown_poly = [
        (22.0, 43.0),
        (24.0, 34.5),
        (24.0, 26.0),
        (32.0, 32.0),
        (40.0, 26.0),
        (40.0, 34.5),
        (42.0, 43.0),
    ]
    if _point_in_poly(u, v, crown_poly):
        col = _blend(col, (200.0, 155.0, 84.0, 0.24))

    # De Vua: rect x=20..44, y=46..50
    sd_base = _rounded_rect_sdf(u, v, 32.0, 48.0, 12.0, 2.2, 0.8)
    if sd_base < 1.0:
        a_f = max(0.0, min(1.0, 0.5 - sd_base))
        col = _blend(col, (200.0, 155.0, 84.0, 0.26 * a_f))
        d_b = abs(sd_base)
        if d_b < 1.35:
            a_s = max(0.0, min(1.0, 1.25 - d_b))
            col = _blend(col, (230.0, 195.0, 132.0, a_s))

    # 3. Net vang kim (#E6C384): Thanh gia dinh Vua + vien vuong mien
    gold_segs = [
        (32.0, 11.5, 32.0, 20.0),
        (28.0, 15.8, 36.0, 15.8),
        (22.0, 43.0, 24.0, 34.5),
        (24.0, 34.5, 24.0, 26.0),
        (24.0, 26.0, 32.0, 32.0),
        (32.0, 32.0, 40.0, 26.0),
        (40.0, 26.0, 40.0, 34.5),
        (40.0, 34.5, 42.0, 43.0),
        (42.0, 43.0, 22.0, 43.0),
    ]
    min_g = 999.0
    for x1, y1, x2, y2 in gold_segs:
        d = _dist_point_to_segment(u, v, x1, y1, x2, y2)
        if d < min_g:
            min_g = d
    if min_g < 1.65:
        a_g = max(0.0, min(1.0, 1.40 - min_g))
        col = _blend(col, (234.0, 200.0, 136.0, a_g))

    # 4. Mui ten do tham (#DC2626) dac trung Phantom Chess
    red_segs = [
        (23.5, 25.2, 32.0, 19.6),
        (32.0, 19.6, 40.5, 25.2),
    ]
    min_r = 999.0
    for x1, y1, x2, y2 in red_segs:
        d = _dist_point_to_segment(u, v, x1, y1, x2, y2)
        if d < min_r:
            min_r = d
    if min_r < 2.0:
        a_r = max(0.0, min(1.0, 1.68 - min_r))
        col = _blend(col, (226.0, 42.0, 42.0, a_r))

    return col


def _encode_png_rgba(size: int, rgba: bytes) -> bytes:
    def chunk(ctype: bytes, data: bytes) -> bytes:
        crc = zlib.crc32(ctype + data) & 0xFFFFFFFF
        return struct.pack(">I", len(data)) + ctype + data + struct.pack(">I", crc)

    raw_rows = bytearray()
    stride = size * 4
    for y in range(size):
        raw_rows.append(0)  # filter type 0
        raw_rows.extend(rgba[y * stride : (y + 1) * stride])

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw_rows), 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _render_size_png(size: int) -> bytes:
    ss = 2 if size <= 64 else 1
    buf = bytearray(size * size * 4)
    idx = 0
    inv_ss = 1.0 / (ss * ss)
    for y in range(size):
        for x in range(size):
            ar = ag = ab = aa = 0.0
            for sy in range(ss):
                for sx in range(ss):
                    u = ((x + (sx + 0.5) / ss) / size) * 64.0
                    v = ((y + (sy + 0.5) / ss) / size) * 64.0
                    r, g, b, a = _sample_phantom_crest(u, v)
                    ar += r * a
                    ag += g * a
                    ab += b * a
                    aa += a
            aa *= inv_ss
            if aa > 1e-6:
                r_out = int(max(0, min(255, round(ar * inv_ss / aa))))
                g_out = int(max(0, min(255, round(ag * inv_ss / aa))))
                b_out = int(max(0, min(255, round(ab * inv_ss / aa))))
                a_out = int(max(0, min(255, round(aa * 255.0))))
            else:
                r_out = g_out = b_out = a_out = 0
            buf[idx] = r_out
            buf[idx + 1] = g_out
            buf[idx + 2] = b_out
            buf[idx + 3] = a_out
            idx += 4
    return _encode_png_rgba(size, bytes(buf))


def generate_phantom_ico(output_path: str = "phantom_chess.ico", sizes=(16, 24, 32, 48, 64, 128, 256)) -> str:
    """Tao file .ico chua day du 7 kich thuoc PNG chuan Windows Vista/10/11 & PyInstaller."""
    png_blobs = [(sz, _render_size_png(sz)) for sz in sizes]
    count = len(png_blobs)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + count * 16
    entries = bytearray()
    payload = bytearray()
    for sz, blob in png_blobs:
        w_byte = 0 if sz >= 256 else sz
        h_byte = 0 if sz >= 256 else sz
        entries.extend(struct.pack("<BBBBHHII", w_byte, h_byte, 0, 0, 1, 32, len(blob), offset))
        payload.extend(blob)
        offset += len(blob)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, "wb") as f:
        f.write(header)
        f.write(entries)
        f.write(payload)
    return os.path.abspath(output_path)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "phantom_chess.ico"
    path = generate_phantom_ico(out)
    print(f"[OK] Da tao icon Phantom Chess: {path} ({os.path.getsize(path)} bytes)")
