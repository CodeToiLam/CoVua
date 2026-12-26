# -*- coding: utf-8 -*-
"""Extracted Win32 OS mouse automation & ballistic cursor engine for Shiro Desktop."""

from __future__ import annotations

import ctypes
import math
import os
import random
import threading
import time
from ctypes import wintypes

import chess
try:
    import local_upgrade_bridge as _phantom_bridge
except Exception:
    _phantom_bridge = None


def _clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("mi", _MOUSEINPUT),
    ]


class HumanAutoPlayer:
    """
    Dong co chuyen dong chuot Ballistic Inertia v3.2 (Fitts's Law + Quan tinh bac 2 + 1ms High-Res Timer):
    - Bo dem thoi gian winmm.timeBeginPeriod(1) + hybrid sleep/spin-wait (chong loi Windows 15.6ms lam cham chuot!)
    - Bao toan van toc co tay (vx, vy) giua cac doan di chuyen (Momentum Carry-Over)
    - Quan tinh bac 2 (2nd-Order Spring-Damper) tao Overshoot cong mem tu nhien & micro-settle dan hoi
    - Post-Release Inertial Glide (truot nhe theo da quan tinh 3..10px sau khi tha quan)
    - Khoa luong _mouse_lock chong xung dot tuyet doi giua _auto, pre_hover va ambient_idle_drift
    """
    _rng = random.Random()
    _mouse_lock = _phantom_bridge._OS_MOUSE_ACTING_LOCK if (_phantom_bridge is not None and hasattr(_phantom_bridge, "_OS_MOUSE_ACTING_LOCK")) else threading.Lock()
    _SQRT3 = math.sqrt(3.0)
    _SQRT5 = math.sqrt(5.0)
    _vel_x = 0.0
    _vel_y = 0.0
    _last_move_ts = 0.0
    _on_safety_trip = None
    _active_board_roi = None

    @classmethod
    def set_safety_hooks(cls, on_safety_trip=None, active_board_roi=None):
        cls._on_safety_trip = on_safety_trip
        if active_board_roi is not None:
            cls._active_board_roi = active_board_roi

    @staticmethod
    def _begin_hi_res_timer() -> bool:
        if os.name != "nt":
            return False
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            return True
        except Exception:
            return False

    @staticmethod
    def _end_hi_res_timer(active: bool):
        if active and os.name == "nt":
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass

    @staticmethod
    def _precision_sleep_until(target_t: float):
        """Hybrid sleep + spin-wait dat do chinh xac < 1ms tren Windows."""
        while True:
            rem = target_t - time.perf_counter()
            if rem <= 0.0:
                break
            if rem > 0.0028:
                time.sleep(min(rem - 0.0018, 0.010))
            elif rem > 0.0005:
                time.sleep(0)
            else:
                pass

    @classmethod
    def _send_mouse_input(cls, flags: int, x: int = 0, y: int = 0):
        if os.name != "nt":
            return
        dx = dy = 0
        if flags & 0x8000:
            sm_x = max(1, int(ctypes.windll.user32.GetSystemMetrics(0)) - 1)
            sm_y = max(1, int(ctypes.windll.user32.GetSystemMetrics(1)) - 1)
            dx = max(0, min(65535, int(round(int(x) * 65535 / sm_x))))
            dy = max(0, min(65535, int(round(int(y) * 65535 / sm_y))))
        inp = _INPUT(type=0, mi=_MOUSEINPUT(dx=dx, dy=dy, mouseData=0, dwFlags=flags, time=0, dwExtraInfo=0))
        ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(inp))

    @staticmethod
    def get_cursor_pos():
        if os.name != "nt":
            return (0, 0)
        pt = wintypes.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return (int(pt.x), int(pt.y))

    @classmethod
    def set_cursor_pos(cls, x: int, y: int):
        if os.name == "nt":
            cls._send_mouse_input(0x8001, int(x), int(y))

    @classmethod
    def mouse_click_at(cls, x: int, y: int, hold_sec: float = 0.048):
        if os.name == "nt":
            cls.set_cursor_pos(int(x), int(y))
            t_hi = cls._begin_hi_res_timer()
            try:
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.014, 0.036))
                cls._send_mouse_input(0x0002)
                h_s = _clamp(hold_sec, 0.024, 0.090)
                if cls._rng.random() < 0.10:
                    cls._precision_sleep_until(time.perf_counter() + h_s * 0.55)
                    dx = cls._rng.choice((-1, 1))
                    dy = cls._rng.choice((-1, 0, 1))
                    cls.set_cursor_pos(int(x + dx), int(y + dy))
                    cls._precision_sleep_until(time.perf_counter() + h_s * 0.45)
                else:
                    cls._precision_sleep_until(time.perf_counter() + h_s)
                cls._send_mouse_input(0x0004)
            finally:
                cls._end_hi_res_timer(t_hi)

    @classmethod
    def square_to_screen_xy(cls, sq: int, roi: dict, flipped: bool, jitter: float = 0.14) -> tuple:
        f, rk = chess.square_file(sq), chess.square_rank(sq)
        col, row = (7 - f) if flipped else f, rk if flipped else (7 - rk)
        sw, sh = roi["width"] / 8.0, roi["height"] / 8.0
        jx = max(-0.24 * sw, min(0.24 * sw, cls._rng.gauss(0.0, jitter * sw)))
        jy = max(-0.24 * sh, min(0.24 * sh, cls._rng.gauss(0.0, jitter * sh)))
        return int(round(roi["left"] + (col + 0.5) * sw + jx)), int(round(roi["top"] + (row + 0.5) * sh + jy))

    @classmethod
    def estimate_fitts_duration(cls, dist_px: float, urgency: float = 1.15, is_drag: bool = False) -> float:
        """
        Fitts's Law: T = a + b * log2(1 + D / W) dieu chinh theo do khan cap (urgency).
        - Khoang cach 1 o (~85px): ~85..120ms (nhanh ~65..95ms)
        - Khoang cach 4 o (~340px): ~135..185ms (nhanh ~98..140ms)
        - Cheo ban co (~750px): ~180..255ms (nhanh ~130..185ms)
        """
        d = max(0.0, float(dist_px))
        if d < 5.0:
            return 0.025
        spd = _clamp(float(urgency), 0.85, 1.85)
        w_eff = 74.0 if is_drag else 66.0
        fitts_id = math.log2(1.0 + d / w_eff)
        base_s = (0.048 + 0.056 * fitts_id) * (1.07 if is_drag else 1.0)
        jitter = cls._rng.uniform(0.90, 1.11)
        return _clamp((base_s * jitter) / (spd ** 0.72), 0.055, 0.36)

    @classmethod
    def estimate_move_motor_sec(cls, move: chess.Move, roi: dict, flipped: bool, urgency: float = 1.15) -> float:
        """Uoc luong tong thoi gian vat ly cua tay chuot cho 1 nuoc di de tru vao Cognitive Delay (khong bi cong don!)."""
        if not move or roi.get("width", 0) < 120:
            return 0.24
        x1, y1 = cls.square_to_screen_xy(move.from_square, roi, flipped, jitter=0.0)
        x2, y2 = cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.0)
        cx, cy = cls.get_cursor_pos()
        d1 = math.hypot(x1 - cx, y1 - cy)
        d2 = math.hypot(x2 - x1, y2 - y1)
        spd = _clamp(float(urgency), 0.85, 1.85)
        t1 = (0.048 + 0.056 * math.log2(1.0 + d1 / 66.0)) / (spd ** 0.72)
        t2 = (0.052 + 0.058 * math.log2(1.0 + d2 / 74.0)) / (spd ** 0.72)
        contact_s = 0.068 / (spd ** 0.35)
        return _clamp(t1 + t2 + contact_s, 0.14, 0.68)

    @classmethod
    def _generate_windmouse_path(cls, sx: float, sy: float, tx: float, ty: float,
                                 gravity: float = 9.5, wind: float = 3.2,
                                 max_step: float = 16.0, target_area: float = 14.0,
                                 duration: float = 0.18,
                                 init_vel: tuple = (0.0, 0.0),
                                 allow_overshoot: bool = True) -> list:
        """
        Quy dao Ballistic Inertia v3.2 (2nd-Order Spring-Damper + Momentum Carry-Over + Natural Arc):
        - Tich phan gia toc-van toc co quan tinh that, co van toc dau (vx0, vy0) tiep noi tu doan truoc
        - Khi keo nhanh/xa: he so tat dan underdamped (zeta 0.71..0.85) tu sinh overshoot cong mem & micro-settle
        - KHONG con duong thang gia tao 4 diem nhu ban cu!
        """
        dx, dy = float(tx - sx), float(ty - sy)
        dist = math.hypot(dx, dy)
        if dist < 2.0:
            cls._vel_x, cls._vel_y = 0.0, 0.0
            return [(int(tx), int(ty))]

        dur = _clamp(float(duration), 0.055, 0.48)
        ux, uy = dx / dist, dy / dist
        nx, ny = -uy, ux

        # Chay mo phong vat ly ~160..220Hz -> buoc dt ~4.8..6.2ms rat muot
        n_steps = int(_clamp(round(dur / 0.0052), 12, 68))
        dt = dur / float(n_steps)

        # Van toc dau tu chuyen dong lien truoc (co gioi han chong vang qua da)
        vx, vy = float(init_vel[0]), float(init_vel[1])
        v0_mag = math.hypot(vx, vy)
        max_v0 = min(1400.0, dist / max(0.08, dur) * 0.75)
        if v0_mag > max_v0 and v0_mag > 1e-3:
            s0 = max_v0 / v0_mag
            vx *= s0
            vy *= s0

        # He so tan so rieng (omega_n) va tat dan (zeta) theo khoang cach & toc do flick
        do_over = allow_overshoot and (dist >= 150.0) and (cls._rng.random() < (0.48 if dist >= 280.0 else 0.30))
        zeta = cls._rng.uniform(0.70, 0.83) if do_over else cls._rng.uniform(0.92, 1.06)
        omega_n = (5.4 if do_over else 6.1) / dur

        # Cung cong co tay tu nhien (asymmetric wrist arc)
        arc_dir = 1.0 if cls._rng.random() < 0.54 else -1.0
        arc_amp = arc_dir * cls._rng.uniform(0.022, 0.068) * min(dist, 560.0) * (wind / 3.2)
        arc_skew = cls._rng.uniform(0.36, 0.58)

        # Nhieu vi chan tay Ornstein-Uhlenbeck
        ou_x = ou_y = 0.0
        theta_ou = 0.34
        sigma_ou = min(1.35, dist * 0.0045)

        x, y = float(sx), float(sy)
        pts = []
        end_vx, end_vy = 0.0, 0.0

        for i in range(1, n_steps + 1):
            u = i / float(n_steps)
            # Duong dan co tay dich chuyen theo u^skew de tao dinh cung cong tu nhien (som hon 0.5)
            arc_env = math.sin(math.pi * (u ** arc_skew)) ** 1.15
            # Diem hut tam thoi dich ve dich som hon (lead target) de tao pha tang toc nhanh -> giam toc mem
            lead = min(1.0, (u / 0.76) ** 0.82)
            gx = sx + dx * lead + nx * (arc_amp * arc_env)
            gy = sy + dy * lead + ny * (arc_amp * arc_env)

            # Phuong trinh lo xo giam chan bac 2 co quan tinh
            ax = (omega_n * omega_n) * (gx - x) - (2.0 * zeta * omega_n) * vx
            ay = (omega_n * omega_n) * (gy - y) - (2.0 * zeta * omega_n) * vy

            vx += ax * dt
            vy += ay * dt
            x += vx * dt
            y += vy * dt

            ou_x += -theta_ou * ou_x + sigma_ou * cls._rng.gauss(0.0, 1.0)
            ou_y += -theta_ou * ou_y + sigma_ou * cls._rng.gauss(0.0, 1.0)
            damp_end = max(0.0, 1.0 - (u ** 1.6))

            # Neo mem trong 14% cuoi de khop chinh xac tam dich ma khong giat cuc
            if u > 0.86:
                pull = ((u - 0.86) / 0.14) ** 2
                rx = x * (1.0 - pull) + tx * pull + ou_x * damp_end * 0.4
                ry = y * (1.0 - pull) + ty * pull + ou_y * damp_end * 0.4
            else:
                rx = x + ou_x * damp_end
                ry = y + ou_y * damp_end

            px, py = int(round(rx)), int(round(ry))
            pts.append((px, py))
            if i == n_steps - 2:
                end_vx, end_vy = vx, vy

        if not pts or pts[-1] != (int(tx), int(ty)):
            pts[-1] = (int(tx), int(ty)) if pts else (int(tx), int(ty))
        cls._vel_x, cls._vel_y = end_vx, end_vy
        return pts

    @classmethod
    def smooth_move_to(cls, tx: int, ty: int, duration: float, abort_check=None,
                       carry_inertia: bool = True, allow_overshoot: bool = True) -> bool:
        """Di chuyen chuot theo quy dao Ballistic Inertia v3.2 voi 1ms High-Res Timer (nhanh, muot, co quan tinh that)."""
        if os.name != "nt":
            return False
        sx, sy = cls.get_cursor_pos()
        dist = math.hypot(tx - sx, ty - sy)
        if dist < 3.0:
            cls.set_cursor_pos(tx, ty)
            cls._vel_x = cls._vel_y = 0.0
            cls._last_move_ts = time.perf_counter()
            return True

        dur = _clamp(float(duration), 0.055, 0.48)
        now_t = time.perf_counter()
        init_vel = (0.0, 0.0)
        if carry_inertia and (now_t - cls._last_move_ts) < 0.45:
            decay = math.exp(-(now_t - cls._last_move_ts) / 0.16)
            init_vel = (cls._vel_x * decay, cls._vel_y * decay)

        wind = _clamp(dist * 0.011, 1.8, 4.2)
        pts = cls._generate_windmouse_path(
            sx, sy, tx, ty,
            gravity=9.8, wind=wind, max_step=16.0,
            target_area=max(12.0, dist * 0.14),
            duration=dur,
            init_vel=init_vel,
            allow_overshoot=allow_overshoot,
        )
        n_pts = len(pts)
        dt_step = dur / float(max(1, n_pts))

        t_hi = cls._begin_hi_res_timer()
        try:
            t0 = time.perf_counter()
            last_exp = (sx, sy)
            for idx, (ix, iy) in enumerate(pts):
                if abort_check and abort_check():
                    return False
                # [SAFETY LOCK 2 & 3] Kiem tra goc (0,0) va Human Touch Interrupt > 25px
                if (idx & 1) == 0 or idx == n_pts - 1:
                    cx, cy = cls.get_cursor_pos()
                    if cx <= 4 and cy <= 4:
                        if callable(cls._on_safety_trip):
                            cls._on_safety_trip("panic_failsafe_corner_0_0")
                        return False
                    if math.hypot(cx - last_exp[0], cy - last_exp[1]) > 25.0:
                        if callable(cls._on_safety_trip):
                            cls._on_safety_trip("human_touch_interrupt_25px")
                        return False
                if (ix, iy) != last_exp:
                    cls.set_cursor_pos(ix, iy)
                    last_exp = (ix, iy)
                target_t = t0 + (idx + 1) * dt_step
                cls._precision_sleep_until(target_t)
            cls.set_cursor_pos(tx, ty)
            cls._last_move_ts = time.perf_counter()
            return True
        finally:
            cls._end_hi_res_timer(t_hi)

    @classmethod
    def pre_hover_near_move(cls, move: chess.Move, roi: dict, flipped: bool, abort_check=None):
        """Khong bay thang den move.from_square giua luc dang suy nghi de tranh lo y dinh som."""
        if os.name != "nt" or not move or roi["width"] < 120 or (abort_check and abort_check()):
            return
        if cls._rng.random() > 0.62 or not cls._mouse_lock.acquire(blocking=False):
            return
        try:
            tx = roi["left"] + int(roi["width"] * cls._rng.uniform(0.24, 0.76))
            ty = roi["top"] + int(roi["height"] * cls._rng.uniform(0.24, 0.76))
            cx, cy = cls.get_cursor_pos()
            d = math.hypot(tx - cx, ty - cy)
            if d > 45:
                dur = cls.estimate_fitts_duration(d, urgency=0.95)
                cls.smooth_move_to(tx, ty, dur, abort_check, allow_overshoot=False)
        finally:
            cls._mouse_lock.release()

    @classmethod
    def ambient_idle_drift(cls, roi: dict, abort_check=None):
        """Re chuot nhan roi nhe nhang tren ban co khi dang doi doi thu suy nghi (Khong bao gio tranh chap voi _auto)."""
        if os.name != "nt" or roi["width"] < 150 or (abort_check and abort_check()):
            return
        if not cls._mouse_lock.acquire(blocking=False):
            return
        try:
            cx, cy = cls.get_cursor_pos()
            pad = 120
            if not (roi["left"] - pad <= cx <= roi["left"] + roi["width"] + pad and roi["top"] - pad <= cy <= roi["top"] + roi["height"] + pad):
                return
            tx = int(_clamp(cx + cls._rng.gauss(0, roi["width"] * 0.11), roi["left"] + 40, roi["left"] + roi["width"] - 40))
            ty = int(_clamp(cy + cls._rng.gauss(0, roi["height"] * 0.11), roi["top"] + 40, roi["top"] + roi["height"] - 40))
            d = math.hypot(tx - cx, ty - cy)
            if d >= 28:
                cls.smooth_move_to(tx, ty, cls.estimate_fitts_duration(d, urgency=0.90), abort_check, allow_overshoot=False)
        finally:
            cls._mouse_lock.release()

    @classmethod
    def execute_human_move(
        cls,
        move: chess.Move,
        roi: dict,
        flipped: bool,
        abort_check=None,
        urgency: float = 1.15,
        force_click: bool = False,
    ) -> bool:
        if os.name != "nt" or not move or roi["width"] < 120 or (abort_check and abort_check()):
            return False
        with cls._mouse_lock:
            return cls._execute_human_move_locked(move, roi, flipped, abort_check, urgency, force_click=force_click)

    @classmethod
    def execute_premove(
        cls,
        move: chess.Move,
        roi: dict,
        flipped: bool,
        abort_check=None,
    ) -> bool:
        """Dat san Premove sieu gon khi can gio (<= 10s) voi keo tha Fitts nhanh, khong overshoot."""
        if os.name != "nt" or not move or roi["width"] < 120 or (abort_check and abort_check()):
            return False
        if not cls._mouse_lock.acquire(blocking=False):
            return False
        try:
            if abort_check and abort_check():
                return False
            x1, y1 = cls.square_to_screen_xy(move.from_square, roi, flipped, jitter=0.07)
            x2, y2 = cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.07)
            # [SAFETY LOCK 4A] Chan cung ngoai Bounding Box 4 goc ban co
            if _phantom_bridge is not None and not (
                _phantom_bridge.is_point_in_board_bbox(x1, y1, roi)
                and _phantom_bridge.is_point_in_board_bbox(x2, y2, roi)
            ):
                if callable(cls._on_safety_trip):
                    cls._on_safety_trip("bbox_guard_premove_out_of_board")
                return False
            cx, cy = cls.get_cursor_pos()
            d1 = cls.estimate_fitts_duration(math.hypot(x1 - cx, y1 - cy), urgency=1.78, is_drag=False)
            if not cls.smooth_move_to(x1, y1, d1, abort_check, carry_inertia=True, allow_overshoot=False):
                return False
            d2 = cls.estimate_fitts_duration(math.hypot(x2 - x1, y2 - y1), urgency=1.80, is_drag=True)
            t_hi = cls._begin_hi_res_timer()
            try:
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.010, 0.022))
                cls._send_mouse_input(0x0002)
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.010, 0.020))
                ok_drag = cls.smooth_move_to(x2, y2, d2, abort_check, carry_inertia=True, allow_overshoot=False)
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.012, 0.024))
                cls._send_mouse_input(0x0004)
                return bool(ok_drag)
            finally:
                cls._end_hi_res_timer(t_hi)
        finally:
            cls._mouse_lock.release()

    @classmethod
    def _execute_human_move_locked(
        cls,
        move: chess.Move,
        roi: dict,
        flipped: bool,
        abort_check=None,
        urgency: float = 1.15,
        force_click: bool = False,
    ) -> bool:
        if abort_check and abort_check():
            return False
        spd = _clamp(float(urgency), 0.85, 1.85)
        jitter_scale = 0.06 if force_click else (0.11 if spd >= 1.35 else 0.14)
        x1, y1 = cls.square_to_screen_xy(move.from_square, roi, flipped, jitter=jitter_scale)
        x2, y2 = cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=jitter_scale)
        # [SAFETY LOCK 4A] Chan cung ngoai Bounding Box 4 goc ban co
        if _phantom_bridge is not None and not (
            _phantom_bridge.is_point_in_board_bbox(x1, y1, roi)
            and _phantom_bridge.is_point_in_board_bbox(x2, y2, roi)
        ):
            if callable(cls._on_safety_trip):
                cls._on_safety_trip("bbox_guard_move_out_of_board")
            return False
        cx, cy = cls.get_cursor_pos()

        dist1 = math.hypot(x1 - cx, y1 - cy)
        dist2 = math.hypot(x2 - x1, y2 - y1)
        d1 = cls.estimate_fitts_duration(dist1, urgency=spd, is_drag=False)
        if not cls.smooth_move_to(
            x1, y1, d1, abort_check,
            carry_inertia=(not force_click),
            allow_overshoot=(not force_click) and (dist1 >= 180.0),
        ):
            return False

        d2 = cls.estimate_fitts_duration(dist2, urgency=spd, is_drag=(not force_click))
        t_hi = cls._begin_hi_res_timer()
        try:
            use_drag = (not force_click) and (not move.promotion) and (cls._rng.random() < 0.78)
            if use_drag:
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.014, 0.034) / (spd ** 0.35))
                cls._send_mouse_input(0x0002)
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.014, 0.032) / (spd ** 0.35))
                # Bao toan 1 phan quan tinh tu pha di chuyen sang pha keo quan
                ok_drag = cls.smooth_move_to(x2, y2, d2, abort_check, carry_inertia=True, allow_overshoot=(dist2 >= 160.0))
                cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.015, 0.036) / (spd ** 0.35))
                cls._send_mouse_input(0x0004)
                if not ok_drag:
                    return False
            else:
                # Lan retry thu 2 (force_click=True) ep sang click-click giua tam o, giu phim chac hon de an 100%!
                hold_1 = cls._rng.uniform(0.044, 0.070) if force_click else (cls._rng.uniform(0.034, 0.062) / (spd ** 0.35))
                hold_2 = cls._rng.uniform(0.046, 0.072) if force_click else (cls._rng.uniform(0.034, 0.064) / (spd ** 0.35))
                cls.mouse_click_at(x1, y1, hold_1)
                cls._precision_sleep_until(
                    time.perf_counter() + (cls._rng.uniform(0.042, 0.078) if force_click else cls._rng.uniform(0.032, 0.075) / spd)
                )
                if abort_check and abort_check():
                    return False
                if not cls.smooth_move_to(
                    x2, y2, d2 * (0.90 if force_click else 0.94), abort_check,
                    carry_inertia=(not force_click),
                    allow_overshoot=(not force_click) and (dist2 >= 180.0),
                ):
                    return False
                cls.mouse_click_at(x2, y2, hold_2)
                if move.promotion:
                    cls._precision_sleep_until(time.perf_counter() + cls._rng.uniform(0.075, 0.115))
                    promo_step = {chess.QUEEN: 0, chess.KNIGHT: 1, chess.ROOK: 2, chess.BISHOP: 3}.get(move.promotion, 0)
                    sh_px = roi["height"] / 8.0
                    dir_y = 1 if (y2 - roi["top"]) < (roi["height"] * 0.5) else -1
                    py_promo = int(round(y2 + dir_y * promo_step * sh_px))
                    if promo_step > 0:
                        cls.smooth_move_to(x2, py_promo, cls._rng.uniform(0.055, 0.088), abort_check, allow_overshoot=False)
                    cls.mouse_click_at(x2, py_promo, 0.038)

            # Post-Release Inertial Glide (bo qua khi dang force_click retry de tranh lam lech trang thai click!)
            if (not force_click) and dist2 >= 70.0 and cls._rng.random() < 0.65:
                ux2 = (x2 - x1) / max(1.0, dist2)
                uy2 = (y2 - y1) / max(1.0, dist2)
                glide_px = cls._rng.uniform(3.5, 11.5) * min(1.35, dist2 / 220.0)
                gx = int(round(x2 + ux2 * glide_px + cls._rng.gauss(0.0, 2.2)))
                gy = int(round(y2 + uy2 * glide_px + cls._rng.gauss(0.0, 2.2)))
                cls.smooth_move_to(gx, gy, cls._rng.uniform(0.026, 0.052), abort_check, carry_inertia=True, allow_overshoot=False)
            return True
        finally:
            cls._end_hi_res_timer(t_hi)
