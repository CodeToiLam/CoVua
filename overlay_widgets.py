# -*- coding: utf-8 -*-
"""Extracted pure UI-thread PyQt6 overlay & kinetic typography widgets for Shiro Desktop."""

from __future__ import annotations

import ctypes
import math
import os
import random
import re
import threading
import time
from ctypes import wintypes

import chess
from PyQt6.QtCore import QPoint, QPointF, QRectF, QThread, QTimer, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

def exclude_window_from_capture(widget) -> bool:
    if os.name != "nt":
        return False
    if not getattr(exclude_window_from_capture, "_timer_set", False):
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            exclude_window_from_capture._timer_set = True
        except Exception:
            pass
    try:
        hwnd = int(widget.winId())
        # Gan co WS_EX_NOACTIVATE (0x08000000) de click vao Overlay KHONG lam mat Focus trinh duyet (0 window.onblur)
        ex_style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex_style | 0x08000000)
        return bool(ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x00000011))
    except Exception:
        return False

def set_window_click_through(widget, enable: bool):
    if os.name != "nt":
        return
    try:
        hwnd = int(widget.winId())
        s = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, (s | 0x00000020 | 0x00080000) if enable else (s & ~0x00000020))
    except Exception:
        pass

def get_physical_window_rect(widget) -> dict:
    if os.name == "nt":
        try:
            r = wintypes.RECT()
            if ctypes.windll.user32.GetWindowRect(int(widget.winId()), ctypes.byref(r)):
                w, h = r.right - r.left, r.bottom - r.top
                if w > 0 and h > 0:
                    return {"left": int(r.left), "top": int(r.top), "width": int(w), "height": int(h)}
        except Exception:
            pass
    dpr = widget.devicePixelRatioF()
    tl = widget.mapToGlobal(QPoint(0, 0))
    return {"left": int(round(tl.x() * dpr)), "top": int(round(tl.y() * dpr)),
            "width": int(round(widget.width() * dpr)), "height": int(round(widget.height() * dpr))}

def _set_style_if_changed(widget, key, css: str):
    """Avoid redundant PyQt6 setStyleSheet() calls that force QSS reparsing and repaints."""
    if widget is None:
        return
    if getattr(widget, "_cached_style_key", None) != key:
        widget._cached_style_key = key
        widget.setStyleSheet(css)

def _set_text_if_changed(widget, text: str):
    """Avoid redundant setText() calls that trigger unnecessary layout/paint invalidations."""
    if widget is None:
        return
    if widget.text() != text:
        widget.setText(text)

class RespondBarWidget(QWidget):
    """Katana ZERO RESPOND bar: 0%..45% red interrupt zone, 45%..100% calm response zone."""
    RED_ZONE_END = 0.45

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedHeight(16)
        self._progress = 1.0

    def set_progress(self, value: float):
        v = max(0.0, min(1.0, float(value)))
        if abs(v - self._progress) > 0.005:
            self._progress = v
            self.update()

    def is_red_zone(self) -> bool:
        return self._progress < self.RED_ZONE_END

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())
        p.setPen(QPen(QColor("#27272a"), 1.0))
        p.setBrush(QColor("#09090b"))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 4.0, 4.0)

        red_w = max(8.0, (w - 2.0) * self.RED_ZONE_END)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(239, 68, 68, 72))
        p.drawRect(QRectF(1.0, 1.0, red_w, h - 2.0))
        # Diagonal hazard stripes inside red zone
        p.setPen(QPen(QColor(239, 68, 68, 120), 1.5))
        sx = -h
        while sx < red_w + h:
            p.drawLine(QPointF(1.0 + sx, h - 1.0), QPointF(1.0 + sx + h, 1.0))
            sx += 8.0

        fill_w = max(0.0, (w - 2.0) * self._progress)
        in_red = self._progress < self.RED_ZONE_END
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(239, 68, 68, 195) if in_red else QColor(99, 102, 241, 185))
        p.drawRoundedRect(QRectF(1.0, 1.0, fill_w, h - 2.0), 3.0, 3.0)

        # Crisp red-zone boundary tick
        p.setPen(QPen(QColor("#ef4444"), 1.6))
        p.drawLine(QPointF(1.0 + red_w, 1.0), QPointF(1.0 + red_w, h - 1.0))

        lbl = "RESPOND · CẮT LỜI" if in_red else "RESPOND"
        p.setFont(QFont("Consolas", 8, QFont.Weight.Bold))
        p.setPen(QColor("#fafafa"))
        p.drawText(QRectF(6.0, 0.0, w - 12.0, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, lbl)
        p.drawText(QRectF(6.0, 0.0, w - 12.0, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight, f"{int(round(self._progress * 100))}%")

class KatanaZeroDialogueWidget(QWidget):
    """
    Rebuilt 60 FPS Katana ZERO kinetic typography widget (all 7 effects + glass shatter):
      1. Typewriter char-by-char & whole-word [slam] hammering down
      2. Per-segment speed ramp ([slow]=62ms, normal=22ms, [fast]=9ms, [pause]=320ms)
      3. Tone-matched keyword coloring (clean Dark Zinc contrast, zero muddy halos)
      4. Smooth sine [wave] intonation float
      5. Independent per-char fear/tension [shake] jitter + tilt
      6. Glass-shatter physics on interrupt (text + polygon glass shards + diagonal slash)
      7. Speed/emotion-matched async sound blips (slow low, fast high, slam thump, shatter)
    """
    respond_progress_changed = pyqtSignal(float)

    def __init__(self, initial_text: str = "", parent=None):
        super().__init__(parent)
        self.setMinimumHeight(48)
        self.setMouseTracking(True)
        self._accent_hex = "#6366f1"
        self._bg_hex = "#0e0e12"
        self._tokens: list[tuple[str, str, str, float]] = []  # (ch, eff, spd, reveal_time_s)
        self._total_chars = 0
        self._shown_count = 0
        self._start_t = time.perf_counter()
        self._last_blip_t = 0.0
        self._blip_enabled = False
        self._hovered = False
        self._has_continuous_fx = False
        self._reveal_times: list[float] = []
        self._slam_bump_t0 = -10.0
        self._last_slam_word_t = -1.0
        self._shards: list[dict] = []
        self._glass_shards: list[dict] = []
        self._shatter_t0 = -10.0
        self._last_progress = 1.0
        self._timer = QTimer(self)
        self._timer.setInterval(16)  # 60 FPS while active
        self._timer.timeout.connect(self._on_tick)
        self._font_base = QFont("Segoe UI", 10)
        self._font_bold = QFont("Segoe UI", 10, QFont.Weight.Bold)
        self._font_slam = QFont("Segoe UI", 10, QFont.Weight.Black)
        self._font_whisper = QFont("Segoe UI", 9)
        self._font_whisper.setItalic(True)
        self._pad_x = 11
        self._pad_y = 8
        self._layout_cache_w = -1
        self._layout_items: list[tuple[int, str, str, float, float, float]] = []
        self._content_h = 48
        if initial_text:
            self.set_dialogue_segments([{"text": str(initial_text), "effect": "none", "speed": "normal"}], animate=False)

    def is_typing(self) -> bool:
        return self._total_chars > 0 and self._shown_count < self._total_chars

    def get_respond_progress(self) -> float:
        if self._total_chars <= 0:
            return 1.0
        if self._shown_count >= self._total_chars:
            return 1.0
        return max(0.0, min(1.0, float(self._shown_count) / float(self._total_chars)))

    def trigger_glass_shatter(self):
        """Explode currently displayed dialogue into rotating falling text & glass shards."""
        if QThread.currentThread() != self.thread():
            return
        now = time.perf_counter()
        self._shatter_t0 = now
        self._shards = []
        self._glass_shards = []
        w_cx = max(60.0, float(self.width()) * 0.5)
        for k, ch, eff, bx, by, cw in self._layout_items:
            if k >= self._shown_count or not ch.strip():
                continue
            col = {
                "shake": "#ff5f6d",
                "wave": "#67e8f9",
                "slam": "#fbbf24",
                "accent": "#a5b4fc",
                "whisper": "#9ca3af",
            }.get(eff, "#fafafa")
            dx = bx - w_cx
            vx = (dx * 1.45) + random.uniform(-110.0, 110.0)
            vy = random.uniform(-210.0, -55.0)
            self._shards.append({
                "ch": ch, "eff": eff, "x": bx, "y": by, "cw": cw,
                "vx": vx, "vy": vy, "rot": 0.0, "vrot": random.uniform(-340.0, 340.0),
                "color": col,
            })
        h_box = max(44.0, float(self.height()))
        for _ in range(12):
            sx = random.uniform(14.0, max(30.0, float(self.width()) - 14.0))
            sy = random.uniform(8.0, h_box - 8.0)
            self._glass_shards.append({
                "x": sx, "y": sy,
                "vx": random.uniform(-180.0, 180.0),
                "vy": random.uniform(-220.0, -30.0),
                "rot": random.uniform(0.0, 360.0),
                "vrot": random.uniform(-420.0, 420.0),
                "sz": random.uniform(5.0, 10.0),
                "color": random.choice(["#fafafa", "#ff5f6d", "#67e8f9", "#a5b4fc"]),
            })
        self._shown_count = self._total_chars
        self._play_blip_async("shatter", "fast")
        if self._last_progress != 1.0:
            self._last_progress = 1.0
            self.respond_progress_changed.emit(1.0)
        if not self._timer.isActive():
            self._timer.start()
        self.update()

    def set_blip_enabled(self, enabled: bool):
        self._blip_enabled = bool(enabled)

    def set_accent_color(self, hex_color: str):
        self._accent_hex = str(hex_color or "#6366f1")
        self.update()

    def setText(self, text: str):
        plain = re.sub(r"<[^>]+>", "", str(text or ""))
        self.set_dialogue_segments([{"text": plain, "effect": "none", "speed": "normal"}], animate=False)

    def setStyleSheet(self, qss: str):
        m_bar = re.search(r"border-left:\s*[\d.]+px\s+solid\s+(#[0-9a-fA-F]{6})", str(qss or ""))
        if m_bar:
            self._accent_hex = m_bar.group(1)
        self.update()

    def enterEvent(self, event):
        self._hovered = True
        if self._has_continuous_fx and not self._timer.isActive():
            self._timer.start()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        super().leaveEvent(event)

    def set_dialogue_segments(self, segments: list[dict], *, animate: bool = True):
        if QThread.currentThread() != self.thread():
            return
        self._tokens = []
        self._reveal_times = []
        self._shards = []
        self._glass_shards = []
        self._last_slam_word_t = -1.0
        t_acc = 0.0
        has_cont = False
        for sg in segments:
            eff = str(sg.get("effect", "none") or "none")
            spd = str(sg.get("speed", "normal") or "normal")
            if eff == "pause":
                t_acc += 0.32
                continue
            if eff in ("shake", "wave", "glitch"):
                has_cont = True
            txt = str(sg.get("text", "") or "")
            step_s = 0.009 if spd == "fast" else (0.056 if spd == "slow" else 0.018)
            if eff == "slam":
                # Word-level slam: whole words hammer down together!
                parts_w = re.split(r"(\s+)", txt)
                for pw in parts_w:
                    if not pw:
                        continue
                    if pw.isspace():
                        for ch in pw:
                            self._tokens.append((ch, eff, spd, t_acc))
                            self._reveal_times.append(t_acc if animate else 0.0)
                        t_acc += 0.025
                    else:
                        word_t = t_acc
                        for ch in pw:
                            self._tokens.append((ch, eff, spd, word_t))
                            self._reveal_times.append(word_t if animate else 0.0)
                        t_acc += 0.145
                continue
            for ch in txt:
                self._tokens.append((ch, eff, spd, t_acc))
                self._reveal_times.append(t_acc if animate else 0.0)
                if ch in ".!?":
                    t_acc += max(step_s, 0.18)
                elif ch in ",;:—":
                    t_acc += max(step_s, 0.095)
                else:
                    t_acc += step_s
        self._total_chars = len(self._tokens)
        self._shown_count = 0 if animate else self._total_chars
        self._start_t = time.perf_counter()
        self._has_continuous_fx = has_cont
        self._layout_cache_w = -1
        self._recompute_layout(max(120, self.width() or 260))
        self.setMinimumHeight(max(48, int(self._content_h)))
        self.updateGeometry()
        prog_now = self.get_respond_progress()
        self._last_progress = prog_now
        self.respond_progress_changed.emit(prog_now)
        if animate or has_cont:
            if not self._timer.isActive():
                self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()
        self.update()

    def _play_blip_async(self, eff: str, spd: str = "normal"):
        if not self._blip_enabled or os.name != "nt":
            return
        now = time.perf_counter()
        if eff != "shatter" and eff != "slam" and now - self._last_blip_t < 0.042:
            return
        self._last_blip_t = now
        def _beep():
            try:
                import winsound
                if eff == "shatter":
                    for f in (880, 560, 290):
                        winsound.Beep(f, 22)
                elif eff == "slam":
                    winsound.Beep(185, 42)
                else:
                    freq = 260 if spd == "slow" else (690 if spd == "fast" else (590 if eff == "shake" else (370 if eff == "whisper" else 480)))
                    dur = 24 if spd == "slow" else (11 if spd == "fast" else 16)
                    winsound.Beep(freq + random.randint(-24, 24), dur)
            except Exception:
                pass
        threading.Thread(target=_beep, daemon=True).start()

    def _on_tick(self):
        now = time.perf_counter()
        elapsed = now - self._start_t
        new_shown = 0
        for idx in range(self._total_chars):
            if elapsed >= self._reveal_times[idx]:
                new_shown = idx + 1
            else:
                break
        if new_shown > self._shown_count:
            ch_new, eff_new, spd_new, rt_new = self._tokens[new_shown - 1]
            if eff_new == "slam" and rt_new != self._last_slam_word_t:
                self._last_slam_word_t = rt_new
                self._slam_bump_t0 = now
                self._play_blip_async("slam", spd_new)
            elif ch_new.strip() and (new_shown % 2 == 1):
                self._play_blip_async(eff_new, spd_new)
            self._shown_count = new_shown
        prog_now = self.get_respond_progress()
        if abs(prog_now - self._last_progress) > 0.008 or (prog_now >= 1.0 and self._last_progress < 1.0):
            self._last_progress = prog_now
            self.respond_progress_changed.emit(prog_now)
        shatter_active = (now - self._shatter_t0) < 0.78 and bool(self._shards or self._glass_shards)
        all_revealed = self._shown_count >= self._total_chars
        slam_done = all(
            (elapsed - self._reveal_times[i]) > 0.34
            for i in range(self._total_chars)
            if self._tokens[i][1] == "slam"
        )
        if not shatter_active and (self._shards or self._glass_shards):
            self._shards.clear()
            self._glass_shards.clear()
        if all_revealed and slam_done and (not shatter_active) and (not self._has_continuous_fx) and (not self._hovered):
            self._timer.stop()
        self.update()

    def _recompute_layout(self, width_px: int):
        inner_w = max(80.0, float(width_px) - self._pad_x * 2 - 6.0)
        fm = QFontMetrics(self._font_base)
        line_h = float(max(19, fm.height() + 5))
        x = float(self._pad_x) + 3.0
        y = float(self._pad_y) + float(fm.ascent()) + 2.0
        items: list[tuple[int, str, str, float, float, float]] = []

        n = len(self._tokens)
        i = 0
        while i < n:
            if self._tokens[i][0] == "\n":
                x = float(self._pad_x) + 3.0
                y += line_h
                i += 1
                continue
            j = i
            word_w = 0.0
            is_space = self._tokens[i][0].isspace()
            while j < n and self._tokens[j][0] != "\n" and self._tokens[j][0].isspace() == is_space:
                ch_j, eff_j = self._tokens[j][0], self._tokens[j][1]
                f_j = self._font_slam if eff_j == "slam" else (self._font_bold if eff_j in ("shake", "glitch", "accent") else (self._font_whisper if eff_j == "whisper" else self._font_base))
                word_w += float(QFontMetrics(f_j).horizontalAdvance(ch_j))
                j += 1
            if (not is_space) and x > (self._pad_x + 4.0) and (x + word_w) > (self._pad_x + inner_w):
                x = float(self._pad_x) + 3.0
                y += line_h
            for k in range(i, j):
                ch_k, eff_k = self._tokens[k][0], self._tokens[k][1]
                f_k = self._font_slam if eff_k == "slam" else (self._font_bold if eff_k in ("shake", "glitch", "accent") else (self._font_whisper if eff_k == "whisper" else self._font_base))
                cw = float(QFontMetrics(f_k).horizontalAdvance(ch_k))
                if is_space and x <= (self._pad_x + 4.0):
                    continue
                items.append((k, ch_k, eff_k, x, y, cw))
                x += cw
            i = j
        self._layout_items = items
        self._layout_cache_w = int(width_px)
        self._content_h = max(48.0, (y - float(fm.ascent())) + line_h + float(self._pad_y) - 1.0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        w = max(80, self.width())
        if w != self._layout_cache_w:
            self._recompute_layout(w)
            target_h = max(48, int(self._content_h))
            if abs(self.minimumHeight() - target_h) > 2:
                self.setMinimumHeight(target_h)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        now = time.perf_counter()
        w, h = float(self.width()), float(self.height())
        if w != self._layout_cache_w:
            self._recompute_layout(int(w))

        # Subtle micro-bump on whole dialogue box when [slam] hammers down
        dt_bump = now - self._slam_bump_t0
        bump_x = bump_y = 0.0
        if 0.0 <= dt_bump < 0.16:
            mag = (1.0 - dt_bump / 0.16) * 2.6
            bump_x = math.sin(dt_bump * 95.0) * mag
            bump_y = math.cos(dt_bump * 110.0) * mag * 0.75
        p.translate(bump_x, bump_y)

        # Clean Dark Zinc card + subtle left accent bar + hairline border
        p.setPen(QPen(QColor("#27272a"), 1.0))
        p.setBrush(QColor(self._bg_hex))
        p.drawRoundedRect(QRectF(0.5, 0.5, w - 1.0, h - 1.0), 8.0, 8.0)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._accent_hex))
        p.drawRoundedRect(QRectF(0.0, 2.0, 3.2, h - 4.0), 1.5, 1.5)

        dt_shatter = now - self._shatter_t0
        if 0.0 <= dt_shatter < 0.78 and (self._shards or self._glass_shards):
            # Physics glass shatter mode (text + sharp shards + diagonal flash)
            grav = 820.0
            fade = max(0.0, 1.0 - (dt_shatter / 0.78))
            for sd in self._shards:
                sx = sd["x"] + sd["vx"] * dt_shatter
                sy = sd["y"] + sd["vy"] * dt_shatter + 0.5 * grav * dt_shatter * dt_shatter
                rot = sd["rot"] + sd["vrot"] * dt_shatter
                c = QColor(sd["color"])
                c.setAlpha(int(255 * fade))
                p.save()
                p.translate(sx + sd["cw"] * 0.5, sy - 4.0)
                p.rotate(rot)
                p.setFont(self._font_bold)
                p.setPen(c)
                p.drawText(QPointF(-sd["cw"] * 0.5, 4.0), sd["ch"])
                p.restore()
            for gs in self._glass_shards:
                gx = gs["x"] + gs["vx"] * dt_shatter
                gy = gs["y"] + gs["vy"] * dt_shatter + 0.5 * grav * dt_shatter * dt_shatter
                sz = gs["sz"]
                c = QColor(gs["color"])
                c.setAlpha(int(220 * fade))
                p.save()
                p.translate(gx, gy)
                p.rotate(gs["rot"] + gs["vrot"] * dt_shatter)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                p.drawPolygon(QPolygonF([QPointF(0, -sz), QPointF(sz * 0.65, sz * 0.7), QPointF(-sz * 0.55, sz * 0.3)]))
                p.restore()
            if dt_shatter < 0.12:
                slash_a = int(235 * (1.0 - dt_shatter / 0.12))
                p.setPen(QPen(QColor(255, 255, 255, slash_a), 2.4))
                p.drawLine(QPointF(0.0, h * 0.78), QPointF(w, h * 0.18))
            return

        elapsed = now - self._start_t
        for k, ch, eff, bx, by, cw in self._layout_items:
            if k >= self._shown_count:
                break
            if not ch.strip():
                continue
            spd_k = self._tokens[k][2] if k < len(self._tokens) else "normal"
            draw_ch = ch
            if eff == "shake":
                # Independent per-char fear/tension jitter + tiny tilt (crisp, zero muddy halo!)
                tick_bucket = int(elapsed * 28.0)
                h1 = math.sin(tick_bucket * 12.9898 + k * 78.233)
                h2 = math.cos(tick_bucket * 31.4159 + k * 45.164)
                ox = h1 * 2.3
                oy = h2 * 1.9
                ang = math.sin(tick_bucket * 19.31 + k * 13.7) * 3.2
                p.save()
                p.translate(bx + cw * 0.5 + ox, by - 4.0 + oy)
                p.rotate(ang)
                p.setFont(self._font_bold)
                p.setPen(QColor("#ff5f6d"))
                p.drawText(QPointF(-cw * 0.5, 4.0), draw_ch)
                p.restore()
            elif eff == "wave":
                oy = math.sin(elapsed * 6.4 + k * 0.62) * 3.8
                p.setFont(self._font_base)
                p.setPen(QColor("#67e8f9"))
                p.drawText(QPointF(bx, by + oy), draw_ch)
            elif eff == "glitch":
                phase = (elapsed * 2.9 + k * 0.29) % 1.0
                burst = phase > 0.88
                ox = (-1.6 if int(elapsed * 42 + k) % 2 == 0 else 1.6) if burst else 0.0
                p.setFont(self._font_bold)
                if burst:
                    p.setPen(QColor(34, 211, 238, 190))
                    p.drawText(QPointF(bx - 1.5 + ox, by), draw_ch)
                    p.setPen(QColor(239, 68, 68, 190))
                    p.drawText(QPointF(bx + 1.5 + ox, by), draw_ch)
                p.setPen(QColor("#fafafa"))
                p.drawText(QPointF(bx + ox, by), draw_ch)
            elif eff == "slam":
                dt_c = max(0.0, elapsed - self._reveal_times[k])
                # Punchy spring overshoot: 2.15 -> 0.92 -> 1.0
                if dt_c < 0.09:
                    scale = 2.15 - (dt_c / 0.09) * 1.23
                elif dt_c < 0.18:
                    scale = 0.92 + ((dt_c - 0.09) / 0.09) * 0.08
                else:
                    scale = 1.0
                p.save()
                p.translate(bx + cw * 0.5, by - 4.5)
                p.scale(scale, scale)
                p.setFont(self._font_slam)
                p.setPen(QColor("#fbbf24"))
                p.drawText(QPointF(-cw * 0.5, 4.5), draw_ch)
                if dt_c < 0.22:
                    ua = int(210 * (1.0 - dt_c / 0.22))
                    p.setPen(QPen(QColor(251, 191, 36, ua), 1.6))
                    p.drawLine(QPointF(-cw * 0.5, 7.0), QPointF(cw * 0.5, 7.0))
                p.restore()
            elif eff == "whisper":
                p.setFont(self._font_whisper)
                p.setPen(QColor("#9ca3af"))
                p.drawText(QPointF(bx, by), draw_ch)
            elif eff == "accent":
                p.setFont(self._font_bold)
                p.setPen(QColor("#a5b4fc"))
                p.drawText(QPointF(bx, by), draw_ch)
            else:
                p.setFont(self._font_base)
                p.setPen(QColor("#d4d4d8") if spd_k == "slow" else QColor("#fafafa"))
                p.drawText(QPointF(bx, by), draw_ch)

        if self._shown_count < self._total_chars and int(elapsed * 4.2) % 2 == 0:
            if self._layout_items and self._shown_count > 0:
                _, _, _, lx, ly, lcw = self._layout_items[min(self._shown_count - 1, len(self._layout_items) - 1)]
                p.setBrush(QColor(self._accent_hex))
                p.setPen(Qt.PenStyle.NoPen)
                p.drawRect(QRectF(lx + lcw + 1.5, ly - 10.0, 4.2, 12.0))

class BoardCanvasOverlay(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.flipped = False
        self.show_grid = False
        self.show_arrows = True
        self.is_my_turn = True
        self.best_move = None
        self.best_sym = "★"
        self.best_color = "#10b981"
        self.opp_last_move = None
        self.opp_sym = ""
        self.opp_color = "#22c55e"
        self.vision_state = (0, 0)

    def showEvent(self, e):
        super().showEvent(e)
        exclude_window_from_capture(self)
        set_window_click_through(self, True)

    def _sq_rect(self, sq: int) -> QRectF:
        f, rk = chess.square_file(sq), chess.square_rank(sq)
        col, row = (7 - f if self.flipped else f), (rk if self.flipped else 7 - rk)
        sw, sh = self.width() / 8.0, self.height() / 8.0
        return QRectF(col * sw, row * sh, sw, sh)

    def _draw_hud_square(self, painter: QPainter, r: QRectF, color: QColor, is_target: bool = False):
        """Draw clean Chess.com review square highlight and corner brackets."""
        box = r.adjusted(2.5, 2.5, -2.5, -2.5)
        fill_alpha = 34 if is_target else 18
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), fill_alpha))
        painter.drawRoundedRect(box, 6.0, 6.0)
        if not is_target:
            return

        clen = min(box.width(), box.height()) * 0.22
        pen_hud = QPen(QColor(color.red(), color.green(), color.blue(), 210), 1.8)
        pen_hud.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_hud)
        x0, y0, x1, y1 = box.left(), box.top(), box.right(), box.bottom()
        for cx, cy, dx, dy in ((x0, y0, clen, clen), (x1, y0, -clen, clen), (x0, y1, clen, -clen), (x1, y1, -clen, -clen)):
            painter.drawLine(QPointF(cx, cy), QPointF(cx + dx, cy))
            painter.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy))

    def _draw_chesscom_circle_badge(self, painter: QPainter, sq_rect: QRectF, sym: str, color: QColor, align_left: bool = False):
        if not sym:
            return
        diam = max(21.0, min(27.0, sq_rect.width() * 0.35))
        if align_left:
            cx = max(diam / 2 + 2, sq_rect.left() + diam * 0.40)
        else:
            cx = min(self.width() - diam / 2 - 2, sq_rect.right() - diam * 0.35)
        cy = max(diam / 2 + 2, sq_rect.top() + diam * 0.35)
        circle_rect = QRectF(cx - diam / 2, cy - diam / 2, diam, diam)

        # Soft shadow + subtle outer glow halo + crisp white border ring
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(0, 0, 0, 175))
        painter.drawEllipse(circle_rect.translated(1.2, 2.2))

        painter.setBrush(QColor(color.red(), color.green(), color.blue(), 65))
        painter.drawEllipse(circle_rect.adjusted(-2.5, -2.5, 2.5, 2.5))

        painter.setPen(QPen(QColor(255, 255, 255, 248), 2.0))
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), 250))
        painter.drawEllipse(circle_rect)

        font_sz = 9 if len(sym) >= 2 else 10
        painter.setFont(QFont("Segoe UI", font_sz, QFont.Weight.Black))
        painter.setPen(QColor(255, 255, 255))
        painter.drawText(circle_rect, Qt.AlignmentFlag.AlignCenter, sym)

    def _draw_arrow(self, painter: QPainter, move: chess.Move, color: QColor, width: int = 7, circle_sym: str = ""):
        if not move:
            return
        r1, r2 = self._sq_rect(move.from_square), self._sq_rect(move.to_square)
        p1, p2 = r1.center(), r2.center()
        self._draw_hud_square(painter, r1, color, is_target=False)
        self._draw_hud_square(painter, r2, color, is_target=True)

        df = abs(chess.square_file(move.from_square) - chess.square_file(move.to_square))
        dr = abs(chess.square_rank(move.from_square) - chess.square_rank(move.to_square))
        hl, hw = 21.0, 12.0
        path = QPainterPath()
        path.moveTo(p1)

        if (df == 1 and dr == 2) or (df == 2 and dr == 1):
            # Smooth L-bend curve for knight moves
            c_pt = QPointF(p1.x(), p2.y()) if dr == 2 else QPointF(p2.x(), p1.y())
            v1x, v1y = c_pt.x() - p1.x(), c_pt.y() - p1.y()
            l1 = max(1.0, math.hypot(v1x, v1y))
            dx, dy = p2.x() - c_pt.x(), p2.y() - c_pt.y()
            sl = max(1.0, math.hypot(dx, dy))
            ux, uy = dx / sl, dy / sl
            r_curve = min(18.0, l1 * 0.32, sl * 0.32)
            pre_c = QPointF(c_pt.x() - (v1x / l1) * r_curve, c_pt.y() - (v1y / l1) * r_curve)
            post_c = QPointF(c_pt.x() + ux * r_curve, c_pt.y() + uy * r_curve)
            path.lineTo(pre_c)
            path.quadTo(c_pt, post_c)
        else:
            dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
            sl = math.hypot(dx, dy)
            if sl < 1e-3:
                return
            ux, uy = dx / sl, dy / sl

        ang = math.atan2(dy, dx)
        shaft_end = QPointF(p2.x() - hl * 0.78 * ux, p2.y() - hl * 0.78 * uy)
        path.lineTo(shaft_end)

        # Shadow + soft outer glow + solid arrow shaft
        painter.setPen(QPen(QColor(0, 0, 0, 140), width + 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 60), width + 7.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)
        painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.drawPath(path)

        # Swept-back winged arrowhead
        ap1 = QPointF(p2.x() - hl * math.cos(ang) + hw * math.sin(ang), p2.y() - hl * math.sin(ang) - hw * math.cos(ang))
        ap_notch = QPointF(p2.x() - hl * 0.76 * math.cos(ang), p2.y() - hl * 0.76 * math.sin(ang))
        ap2 = QPointF(p2.x() - hl * math.cos(ang) - hw * math.sin(ang), p2.y() - hl * math.sin(ang) + hw * math.cos(ang))
        painter.setPen(QPen(QColor(0, 0, 0, 165), 1.3))
        painter.setBrush(color)
        painter.drawPolygon(QPolygonF([p2, ap1, ap_notch, ap2]))

        if circle_sym:
            self._draw_chesscom_circle_badge(painter, r2, circle_sym, color)

    def paintEvent(self, e):
        if getattr(self, "stealth_hidden", False):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        if self.show_grid:
            painter.setPen(QPen(QColor(56, 189, 248, 105), 1, Qt.PenStyle.DotLine))
            for i in range(1, 8):
                painter.drawLine(int(i * w / 8.0), 0, int(i * w / 8.0), h)
                painter.drawLine(0, int(i * h / 8.0), w, int(i * h / 8.0))
        # Minimal Chess.com Review overlay: ONLY best-move arrow + eval circle badges
        opp_mv = self.opp_last_move
        best_mv = self.best_move if (self.show_arrows and self.is_my_turn) else None
        if opp_mv is not None and self.opp_sym:
            r_opp = self._sq_rect(opp_mv.to_square)
            opp_c = QColor(self.opp_color or "#22c55e")
            self._draw_hud_square(painter, r_opp, opp_c, is_target=True)
            same_sq = (best_mv is not None and best_mv.to_square == opp_mv.to_square)
            self._draw_chesscom_circle_badge(painter, r_opp, str(self.opp_sym), opp_c, align_left=same_sq)
        if best_mv is not None:
            b_c = QColor(self.best_color or "#10b981")
            self._draw_arrow(painter, best_mv, b_c, width=7, circle_sym=str(self.best_sym or ""))
