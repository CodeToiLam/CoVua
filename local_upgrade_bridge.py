# -*- coding: utf-8 -*-
"""
local_upgrade_bridge.py (v4.1) — Module nang cap tha thang vao canh chess_assistant.py
Tu dong nhan dien:
  - stockfish-windows-x86-64-universal.exe (Stockfish Universal local)
  - UofTCSSLab__Maia3-79M / Maia3-23M (Maia-3 checkpoint offline)
  - Dong co chuot Ballistic Inertia v4.1 (Quan tinh bac 2 + Fitts's Law + 1ms High-Res Timer)
  - Tang Canh Tay (Arm): Post-Blunder Shock, Memory Double-Take, Tilted/Recapture Flick
  - Khoa An Toan 4 Lop (4-Layer Safety Locks):
      1. Auto-Click mac dinh OFF khi khoi dong
      2. Global Panic Kill-Switch (ESC / F12 / goc tren-trai (0,0) < 10ms)
      3. Human Touch Interrupt (lech > 25px lap tuc huy click & PAUSED)
      4. Bounding Box ROI Guard + Vision Sanity Guard (lech > 4 o tu tat Auto)
  - Tu dong tim o Chat thong minh 4 tang (giu tuong thich nguoc)
  - Tu dong tao & gan Icon Phantom Chess cho Windows Taskbar + Cua so PyQt6
"""

import os
import sys
import glob
import math
import time
import ctypes
import random
import threading
import subprocess
from ctypes import wintypes
import chess
import chess.engine
from human_logic import HumanLogicEngine, HumanDecision

def _resolve_runtime_base_dir() -> str:
    exe_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
    nested = os.path.join(exe_dir, "build")
    if os.path.isdir(nested):
        for marker in (
            "memory.db",
            "chess_overlay_config.json",
            "maia3_models",
            "stockfish-windows-x86-64-universal.exe",
            "chess_assistant.py",
        ):
            if os.path.exists(os.path.join(nested, marker)):
                return nested
    return exe_dir


BASE_DIR = _resolve_runtime_base_dir()

# ==============================================================================
# [SAFETY LOCK 1..4] HANG SO & HAM KHOA AN TOAN 4 LOP (ZERO-LLM, < 0.1ms)
# ==============================================================================
# [SAFETY LOCK 1] Auto-Click LUON mac dinh OFF tren moi lan khoi dong app
DEFAULT_AUTO_PLAY_ON_BOOT = False
# [SAFETY LOCK 2] Global Panic Kill-Switch: goc tren-trai (0, 0) + ESC + F12
FAILSAFE = True
FAILSAFE_CORNER_PX = 4
VK_ESCAPE = 0x1B
VK_F12 = 0x7B
# [SAFETY LOCK 3] Human Touch Interrupt: nguoi dung nhuc chich chuot > 25px
HUMAN_TOUCH_INTERRUPT_PX = 25.0
# [SAFETY LOCK 4] Bounding Box ROI Guard & Vision Sanity Guard (> 4 o lech)
MAX_VISION_MISMATCH = 4


def is_failsafe_corner(x: int, y: int, corner_px: int = FAILSAFE_CORNER_PX) -> bool:
    """[SAFETY LOCK 2] Phat hien con tro bi quat vao goc tren-trai (0, 0)."""
    return int(x) <= int(corner_px) and int(y) <= int(corner_px)


def is_point_in_board_bbox(x: int, y: int, roi: dict | None, pad_px: int = 2) -> bool:
    """[SAFETY LOCK 4A] Chan cung moi thao tac mouseDown/click ngoai khung 4 goc ban co."""
    if not isinstance(roi, dict):
        return False
    w = int(roi.get("width", 0))
    h = int(roi.get("height", 0))
    if w < 100 or h < 100:
        return False
    left = int(roi.get("left", 0)) - int(pad_px)
    top = int(roi.get("top", 0)) - int(pad_px)
    right = int(roi.get("left", 0)) + w + int(pad_px)
    bottom = int(roi.get("top", 0)) + h + int(pad_px)
    return left <= int(x) <= right and top <= int(y) <= bottom


def detect_human_touch_drift(
    actual_xy: tuple[int, int],
    expected_xy: tuple[int, int],
    threshold_px: float = HUMAN_TOUCH_INTERRUPT_PX,
) -> bool:
    """[SAFETY LOCK 3] Phat hien nguoi dung giat/cham chuot lech khoi quy dao > 25px."""
    return math.hypot(actual_xy[0] - expected_xy[0], actual_xy[1] - expected_xy[1]) > float(threshold_px)


def _normalize_vision_cell(val) -> str:
    if val is None:
        return "."
    s = str(val).strip()
    if not s or s in (".", " ", "0", "empty", "EMPTY", "None"):
        return "."
    return s[0]


def verify_vision_sanity(
    obs_state,
    board_state,
    max_mismatch: int = MAX_VISION_MISMATCH,
) -> tuple[bool, int, str]:
    """
    [SAFETY LOCK 4B] So sanh trang thai camera (64 o / dict / list / board / FEN)
    voi trang thai ban co noi bo ngay truoc khi click.
    Neu ban co bi che khuat hoac sai lech > max_mismatch (4 o) -> TU DONG TAT AUTO.
    """
    if obs_state is None or board_state is None:
        return False, 64, "vision_missing_or_obscured"

    def _to_cells(state) -> list[str] | None:
        if isinstance(state, str):
            # Ho tro FEN hoac chuoi 64 ky tu ASCII
            raw = state.strip()
            if "/" in raw:
                fen_board = raw.split(" ", 1)[0]
                rows = fen_board.split("/")
                if len(rows) != 8:
                    return None
                cells = []
                for r in rows:
                    for ch in r:
                        if ch.isdigit():
                            cells.extend(["."] * int(ch))
                        else:
                            cells.append(ch)
                return cells if len(cells) == 64 else None
            cleaned = [ch for ch in raw if ch not in ("\n", "\r", " ", "|", "-")]
            if len(cleaned) == 64:
                return [_normalize_vision_cell(c) for c in cleaned]
            return None
        if hasattr(state, "board_fen") and callable(state.board_fen):
            return _to_cells(state.board_fen())
        if isinstance(state, dict):
            if "board_obscured" in state and state["board_obscured"]:
                return None
            # Dict theo index 0..63 (chess square) hoac (rank, file)
            if len(state) >= 60:
                out = ["."] * 64
                for k, v in state.items():
                    if isinstance(k, int) and 0 <= k < 64:
                        r = 7 - (k // 8)
                        c = k % 8
                        out[r * 8 + c] = _normalize_vision_cell(v)
                return out
            return None
        if isinstance(state, (list, tuple)):
            if len(state) == 64:
                return [_normalize_vision_cell(c) for c in state]
            if len(state) == 8 and all(isinstance(row, (list, tuple, str)) and len(row) == 8 for row in state):
                out = []
                for row in state:
                    out.extend(_normalize_vision_cell(c) for c in row)
                return out
        return None

    obs_cells = _to_cells(obs_state)
    brd_cells = _to_cells(board_state)
    if obs_cells is None or brd_cells is None:
        return False, 64, "vision_obscured_or_invalid"

    mismatch = sum(1 for a, b in zip(obs_cells, brd_cells) if a != b)
    if mismatch > int(max_mismatch):
        return False, mismatch, f"vision_mismatch_{mismatch}_squares"
    return True, mismatch, "ok"


class PanicKillSwitchMonitor:
    """
    [SAFETY LOCK 2] Luong lang nghe phim khan cap DOC LAP (ESC / F12 / goc (0,0)).
    Quet moi 5ms, ngat click trong < 10ms va bat Event panic_event + goi callback.
    """

    def __init__(
        self,
        on_panic=None,
        poll_interval_s: float = 0.005,
        key_probe=None,
        cursor_probe=None,
    ):
        self.on_panic = on_panic
        self.poll_interval_s = max(0.002, min(0.025, float(poll_interval_s)))
        self._key_probe = key_probe
        self._cursor_probe = cursor_probe
        self.panic_event = threading.Event()
        self.last_reason = ""
        self.last_trip_ts = 0.0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._was_esc = False
        self._was_f12 = False
        self._was_corner = False

    def _default_key_down(self, vk: int) -> bool:
        if os.name != "nt":
            return False
        try:
            return bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
        except Exception:
            return False

    def _default_cursor_xy(self) -> tuple[int, int] | None:
        if os.name != "nt":
            return None
        try:
            pt = wintypes.POINT()
            if ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                return (int(pt.x), int(pt.y))
        except Exception:
            return None
        return None

    def trigger(self, reason: str):
        self.last_reason = str(reason)
        self.last_trip_ts = time.perf_counter()
        self.panic_event.set()
        if callable(self.on_panic):
            try:
                self.on_panic(self.last_reason)
            except Exception:
                pass

    def clear_panic(self):
        self.panic_event.clear()
        self.last_reason = ""

    def poll_once(self) -> str | None:
        kfn = self._key_probe or self._default_key_down
        cfn = self._cursor_probe or self._default_cursor_xy
        esc_now = bool(kfn(VK_ESCAPE))
        f12_now = bool(kfn(VK_F12))
        xy = cfn()
        corner_now = bool(FAILSAFE and xy is not None and is_failsafe_corner(xy[0], xy[1]))

        reason = None
        if esc_now and not self._was_esc:
            reason = "panic_hotkey_ESC"
        elif f12_now and not self._was_f12:
            reason = "panic_hotkey_F12"
        elif corner_now and not self._was_corner:
            reason = "panic_failsafe_corner_0_0"

        self._was_esc = esc_now
        self._was_f12 = f12_now
        self._was_corner = corner_now

        if reason:
            self.trigger(reason)
        return reason

    def _run_loop(self):
        while not self._stop_event.is_set():
            self.poll_once()
            self._stop_event.wait(self.poll_interval_s)

    def start(self):
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop,
            name="PanicKillSwitchMonitor",
            daemon=True,
        )
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=0.15)
        self._thread = None


class _KB_MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", _KB_MOUSEINPUT),
        ("ki", _KEYBDINPUT),
        ("hi", _HARDWAREINPUT),
    ]


class _KB_INPUT(ctypes.Structure):
    _fields_ = [
        ("type", wintypes.DWORD),
        ("u", _INPUT_UNION),
    ]


_QWERTY_NEIGHBORS = {
    "a": "sqwz", "b": "vghn", "c": "xdfv", "d": "serfcx", "e": "wsdr",
    "f": "drtgvc", "g": "ftyhbv", "h": "gyujnb", "i": "ujko", "j": "huikmn",
    "k": "jiolm", "l": "kop", "m": "njk", "n": "bhjm", "o": "iklp",
    "p": "ol", "q": "wa", "r": "edft", "s": "awedxz", "t": "rfgy",
    "u": "yhji", "v": "cfgb", "w": "qase", "x": "zsdc", "y": "tghu", "z": "asx",
}

_FAST_DIGRAPHS = {
    "th", "he", "in", "er", "an", "re", "on", "at", "en", "nd",
    "ou", "st", "ng", "te", "to", "ro", "br", "gg", "oo", "ee",
}


def _send_key_event(vk: int = 0, scan: int = 0, flags: int = 0):
    if os.name != "nt":
        return
    inp = _KB_INPUT(
        type=1,
        u=_INPUT_UNION(ki=_KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=0)),
    )
    ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_KB_INPUT))


def _send_unicode_char(ch: str):
    raw = ch.encode("utf-16-le")
    for i in range(0, len(raw), 2):
        code_unit = int.from_bytes(raw[i : i + 2], "little")
        _send_key_event(vk=0, scan=code_unit, flags=0x0004)  # KEYEVENTF_UNICODE
        time.sleep(random.uniform(0.009, 0.022))
        _send_key_event(vk=0, scan=code_unit, flags=0x0006)  # KEYEVENTF_UNICODE | KEYEVENTF_KEYUP


def _send_vk(vk_code: int):
    _send_key_event(vk=vk_code, scan=0, flags=0)
    time.sleep(random.uniform(0.022, 0.052))
    _send_key_event(vk=vk_code, scan=0, flags=0x0002)  # KEYEVENTF_KEYUP


def _send_vk_enter():
    _send_vk(0x0D)  # VK_RETURN


def _send_vk_backspace():
    _send_vk(0x08)  # VK_BACK


def type_human_text_and_enter(text: str, abort_check=None, wpm: float = 78.0) -> bool:
    """
    Go tung ky tu bang Win32 SendInput voi nhip tay nguoi that:
      - Toc do theo WPM nhan cach + digraph nhanh (th, he, in, ng...)
      - 12% xac suat go nham 1 phim lan can tren ban phim QWERTY -> khang lai -> bam Backspace sua lai!
      - Nghi nhip nhe sau dau cau / khoang trang roi bam Enter.
    """
    if os.name != "nt" or not text:
        return False

    base_char_s = 60.0 / max(42.0, min(115.0, float(wpm))) / 5.0  # ~0.12s..0.28s scaled
    base_char_s *= 0.42  # blitz gamer fast rhythm (~40..95ms)

    # Quyet dinh co chen 1 loi go phim + Backspace tu nhien khong
    typo_idx = -1
    if len(text) >= 12 and random.random() < 0.13:
        eligible = [i for i, ch in enumerate(text[:-2]) if ch in _QWERTY_NEIGHBORS and i >= 2]
        if eligible:
            typo_idx = random.choice(eligible)

    prev_ch = ""
    for i, ch in enumerate(text):
        if abort_check and abort_check():
            return False

        if i == typo_idx and ch in _QWERTY_NEIGHBORS:
            wrong_ch = random.choice(_QWERTY_NEIGHBORS[ch])
            _send_unicode_char(wrong_ch)
            time.sleep(random.uniform(0.10, 0.22))  # Nhan ra go nham
            if abort_check and abort_check():
                return False
            _send_vk_backspace()
            time.sleep(random.uniform(0.055, 0.115))

        _send_unicode_char(ch)

        pair = (prev_ch + ch).lower()
        if ch in (" ", ".", ",", "!", "?"):
            delay = random.uniform(base_char_s * 1.15, base_char_s * 2.45)
        elif pair in _FAST_DIGRAPHS:
            delay = random.uniform(base_char_s * 0.48, base_char_s * 0.92)
        else:
            delay = random.uniform(base_char_s * 0.68, base_char_s * 1.48)

        if random.random() < 0.055:
            delay += random.uniform(0.075, 0.175)
        time.sleep(delay)
        prev_ch = ch

    if abort_check and abort_check():
        return False
    time.sleep(random.uniform(0.09, 0.21))
    _send_vk_enter()
    return True


def _find_chess_browser_hwnd(board_roi: dict) -> int:
    """
    Tim chinh xac cua so trinh duyet (Chrome/Edge/Brave/Firefox) nam ben duoi ban co,
    tranh loi GetForegroundWindow() trung vao chinh cua so Overlay!
    """
    if os.name != "nt":
        return 0
    user32 = ctypes.windll.user32
    bl = int(board_roi.get("left", 0))
    bt = int(board_roi.get("top", 0))
    bw = int(board_roi.get("width", 0))
    bh = int(board_roi.get("height", 0))
    cx = bl + bw // 2
    cy = bt + bh // 2

    browser_classes = ("chrome_widgetwin", "mozillawindowclass", "applicationframewindow")
    chess_hints = ("chess.com", "lichess", "play chess", "cờ vua", "chess")

    candidates = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def _cb(hwnd, _lp):
        if not user32.IsWindowVisible(hwnd):
            return True
        rect = wintypes.RECT()
        if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return True
        w = rect.right - rect.left
        h = rect.bottom - rect.top
        if w < 420 or h < 320:
            return True
        cls_buf = ctypes.create_unicode_buffer(128)
        user32.GetClassNameW(hwnd, cls_buf, 128)
        cls_l = cls_buf.value.lower()
        ttl_buf = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, ttl_buf, 256)
        ttl_l = ttl_buf.value.lower()
        if "chessassistant" in ttl_l or "phantom" in ttl_l or "qt6" in cls_l:
            return True

        score = 0
        if any(bc in cls_l for bc in browser_classes):
            score += 4
        if any(hk in ttl_l for hk in chess_hints):
            score += 10
        if bw > 0 and bh > 0 and (rect.left <= cx <= rect.right) and (rect.top <= cy <= rect.bottom):
            score += 8
        if score >= 8:
            candidates.append((score, int(hwnd)))
        return True

    try:
        user32.EnumWindows(EnumWindowsProc(_cb), 0)
    except Exception:
        pass

    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        return candidates[0][1]
    return int(user32.GetForegroundWindow() or 0)


def _run_uia_chat_scan(board_roi: dict, hwnd: int) -> tuple[tuple[int, int, str] | None, tuple[int, int] | None]:
    """
    Quet Windows UIA tim:
      1. O nhap chat (ControlType.Edit HOAC ControlType.Document contenteditable)
      2. Nut/Tab 'Chat' / 'Trò chuyện' (phong truong hop Chess.com dang o tab Moves nen an o chat!)
    Tra ve (chat_input_pt, chat_tab_pt).
    """
    if os.name != "nt" or not hwnd:
        return None, None
    bl = int(board_roi.get("left", 0))
    bt = int(board_roi.get("top", 0))
    bw = int(board_roi.get("width", 0))
    bh = int(board_roi.get("height", 0))

    ps_script = (
        "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes; "
        f"$el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]{hwnd}); "
        "if ($el) { "
        "$wr = $el.Current.BoundingRectangle; "
        "$cEdit = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Edit); "
        "$cDoc = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Document); "
        "$cTab = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::TabItem); "
        "$cBtn = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button); "
        "$cOr1 = New-Object System.Windows.Automation.OrCondition($cEdit, $cDoc); "
        "$edits = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cOr1); "
        "foreach ($e in $edits) { "
        "if ($e.Current.IsOffscreen -or -not $e.Current.IsEnabled) { continue } "
        "$r = $e.Current.BoundingRectangle; "
        "if ($r.Width -lt 95 -or $r.Width -gt 680 -or $r.Height -lt 18 -or $r.Height -gt 96) { continue } "
        "if ($r.Top -le ($wr.Top + 105)) { continue } "
        "$cx = [int]($r.Left + $r.Width / 2); $cy = [int]($r.Top + $r.Height / 2); "
        "$nm = (($e.Current.Name + ' ' + $e.Current.HelpText + ' ' + $e.Current.AutomationId + ' ' + $e.Current.ClassName) -replace '[\\r\\n|]+',' '); "
        "Write-Output \"INPUT|$cx|$cy|$([int]$r.Width)|$([int]$r.Height)|$nm\" "
        "} "
        "$cOr2 = New-Object System.Windows.Automation.OrCondition($cTab, $cBtn); "
        "$tabs = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cOr2); "
        "foreach ($t in $tabs) { "
        "if ($t.Current.IsOffscreen -or -not $t.Current.IsEnabled) { continue } "
        "$tn = (($t.Current.Name + ' ' + $t.Current.AutomationId) -replace '[\\r\\n|]+',' ').Trim(); "
        "if ($tn -match '^(Chat|Chat room|Trò chuyện|Nhắn tin)$' -or $tn -match 'chat-tab|tab-chat') { "
        "$tr = $t.Current.BoundingRectangle; "
        "if ($tr.Width -ge 28 -and $tr.Width -le 220 -and $tr.Height -ge 16 -and $tr.Height -le 64 -and $tr.Top -gt ($wr.Top + 70)) { "
        "$tx = [int]($tr.Left + $tr.Width / 2); $ty = [int]($tr.Top + $tr.Height / 2); "
        "Write-Output \"TAB|$tx|$ty|$([int]$tr.Width)|$([int]$tr.Height)|$tn\" "
        "} } } }"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=3.6,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
    except Exception:
        return None, None

    best_score = -1.0
    best_input = None
    best_tab = None
    best_tab_score = -1.0

    chat_kws = (
        "chat", "message", "send", "nice", "say", "write", "type",
        "comment", "mchat", "talk", "nhắn", "trò chuyện", "please be nice",
    )
    bad_kws = ("search", "url", "address", "find", "pgn", "fen", "username", "password", "tìm kiếm")

    for line in (out or "").splitlines():
        parts = line.strip().split("|", 5)
        if len(parts) < 6:
            continue
        kind = parts[0]
        try:
            cx, cy, ew, eh = int(parts[1]), int(parts[2]), int(parts[3]), int(parts[4])
        except ValueError:
            continue
        meta = parts[5].lower()

        if bw > 0 and bh > 0 and (bl <= cx <= bl + bw) and (bt <= cy <= bt + bh):
            continue

        if kind == "TAB":
            t_sc = 2.0
            if bw > 0 and (cx > bl + bw or cx < bl):
                t_sc += 4.0
            if "chat" in meta or "trò chuyện" in meta:
                t_sc += 5.0
            if t_sc > best_tab_score:
                best_tab_score = t_sc
                best_tab = (cx, cy)
            continue

        if any(bk in meta for bk in bad_kws):
            continue
        if bw > 0 and cy < bt + int(bh * 0.24):
            continue

        score = 1.0
        if any(k in meta for k in chat_kws):
            score += 12.0
        if 130 <= ew <= 480 and 22 <= eh <= 58:
            score += 2.5
        if bh > 0 and cy >= bt + int(bh * 0.55):
            score += 2.0
        # Uu tien o nam ngay ben phai (Chess.com) hoac ben trai (Lichess) ban co
        if bw > 0 and (bl + bw <= cx <= bl + bw + 520 or max(0, bl - 480) <= cx <= bl):
            score += 2.5

        if score > best_score:
            best_score = score
            best_input = (cx, cy, "UIA")

    return best_input, best_tab


def _find_chat_box_via_cv2(board_roi: dict) -> tuple[int, int, str] | None:
    """Fallback bang OpenCV quet 3 vung: Sidebar Phai (Chess.com), Sidebar Trai (Lichess) & Dai Duoi."""
    try:
        import mss
        import cv2
        import numpy as np
    except Exception:
        return None

    bl = int(board_roi.get("left", 0))
    bt = int(board_roi.get("top", 0))
    bw = int(board_roi.get("width", 0))
    bh = int(board_roi.get("height", 0))
    if bw < 160 or bh < 160:
        return None

    sw = int(ctypes.windll.user32.GetSystemMetrics(0)) if os.name == "nt" else 1920
    sh = int(ctypes.windll.user32.GetSystemMetrics(1)) if os.name == "nt" else 1080

    candidates = [
        # 1. Sidebar phai (Chess.com)
        {
            "left": bl + bw + 6,
            "top": bt + int(bh * 0.38),
            "width": max(0, min(480, sw - (bl + bw + 6))),
            "height": max(0, min(sh - (bt + int(bh * 0.38)), int(bh * 0.72) + 95)),
            "zone_bonus": 1.2,
        },
        # 2. Sidebar trai (Lichess)
        {
            "left": max(0, bl - 450),
            "top": bt + int(bh * 0.32),
            "width": max(0, min(442, bl)),
            "height": max(0, min(sh - (bt + int(bh * 0.32)), int(bh * 0.74) + 75)),
            "zone_bonus": 1.0,
        },
        # 3. Dai ben duoi ban co (cua so hep / layout doc)
        {
            "left": max(0, bl - 40),
            "top": min(sh - 40, bt + bh + 6),
            "width": max(0, min(bw + 160, sw - max(0, bl - 40))),
            "height": max(0, min(220, sh - (bt + bh + 6))),
            "zone_bonus": 0.6,
        },
    ]

    best_score = -1.0
    best_pt = None
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 3))
    try:
        with mss.mss() as sct:
            for reg in candidates:
                if reg["width"] < 140 or reg["height"] < 55:
                    continue
                grab_box = {k: reg[k] for k in ("left", "top", "width", "height")}
                raw = np.array(sct.grab(grab_box))
                if raw.size == 0:
                    continue
                gray = cv2.cvtColor(raw, cv2.COLOR_BGRA2GRAY)
                edges = cv2.Canny(gray, 22, 85)
                closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
                cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in cnts:
                    x, y, w, h = cv2.boundingRect(c)
                    if not (125 <= w <= int(reg["width"] * 0.96) and 24 <= h <= 56):
                        continue
                    aspect = w / float(max(1, h))
                    if aspect < 3.0 or aspect > 18.0:
                        continue
                    patch = gray[y + 3 : y + h - 3, x + 6 : x + w - 6]
                    if patch.size == 0:
                        continue
                    std_val = float(np.std(patch))
                    if std_val > 26.0:
                        continue
                    # O chat thuong co chu mo (placeholder) o nua ben trai va khoang trong ben phai
                    left_half = edges[y + 4 : y + h - 4, x + 6 : x + int(w * 0.55)]
                    right_half = edges[y + 4 : y + h - 4, x + int(w * 0.55) : x + w - 6]
                    ph_bonus = 1.4 if (left_half.size and right_half.size and float(np.mean(left_half)) > float(np.mean(right_half)) * 1.4 + 1.5) else 0.0
                    y_norm = (y + h * 0.5) / float(reg["height"])
                    sc = reg["zone_bonus"] + y_norm * 4.2 + min(3.0, w / 120.0) + ph_bonus - std_val * 0.045
                    if sc > best_score:
                        best_score = sc
                        best_pt = (reg["left"] + x + w // 2, reg["top"] + y + h // 2, "CV2")
    except Exception:
        return None
    return best_pt


def find_chat_input_box(
    board_roi: dict,
    hwnd: int = 0,
    auto_player_cls=None,
    allow_tab_switch: bool = True,
    abort_check=None,
) -> tuple[int, int, str] | None:
    """
    Tu dong tim o chat tren man hinh theo chien luoc 4 tang:
      1. Xac dinh dung HWND trinh duyet chua ban co
      2. Quet Windows UIA (Edit + Document contenteditable)
      3. Neu Chess.com dang an o chat trong Tab 'Chat' -> Tu click mo Tab Chat roi quet lai!
      4. Fallback sang OpenCV quet 3 vung (Phai / Trai / Duoi)
    """
    target_hwnd = hwnd or _find_chess_browser_hwnd(board_roi)
    pt, chat_tab = _run_uia_chat_scan(board_roi, target_hwnd)
    if pt is not None:
        return pt

    # Tang 3: Tu dong chuyen sang Tab "Chat" neu phat hien nut Chat bi thu gon
    if allow_tab_switch and chat_tab is not None and auto_player_cls is not None:
        if not (abort_check and abort_check()):
            tx, ty = chat_tab
            auto_player_cls.smooth_move_to(tx, ty, random.uniform(0.18, 0.30), abort_check)
            auto_player_cls.mouse_click_at(tx, ty, hold_sec=random.uniform(0.045, 0.08))
            time.sleep(random.uniform(0.24, 0.38))
            pt2, _ = _run_uia_chat_scan(board_roi, target_hwnd)
            if pt2 is not None:
                return (pt2[0], pt2[1], "UIA+Tab")

    return _find_chat_box_via_cv2(board_roi)


def pack_relative_chat_box(box: tuple, board_roi: dict) -> dict:
    """Luu toa do o chat tuong doi theo mep ban co de tu thich nghi khi cua so dich chuyen nhe."""
    cx, cy, method = int(box[0]), int(box[1]), str(box[2])
    bl = int(board_roi.get("left", 0))
    bt = int(board_roi.get("top", 0))
    bw = int(board_roi.get("width", 0))
    bh = int(board_roi.get("height", 0))
    return {
        "dx": cx - bl,
        "dy": cy - bt,
        "bw": bw,
        "bh": bh,
        "abs_x": cx,
        "abs_y": cy,
        "method": method,
    }


def resolve_cached_chat_box(cached, board_roi: dict) -> tuple[int, int, str] | None:
    if not cached:
        return None
    if isinstance(cached, tuple) and len(cached) >= 3:
        return (int(cached[0]), int(cached[1]), str(cached[2]))
    if isinstance(cached, dict) and "dx" in cached and "dy" in cached:
        bw = int(board_roi.get("width", 0))
        bh = int(board_roi.get("height", 0))
        # Neu kich thuoc ban co thay doi qua 18% thi quet lai cho chuan
        if cached.get("bw", 0) > 0 and abs(bw - cached["bw"]) > max(40, int(cached["bw"] * 0.18)):
            return None
        cx = int(board_roi.get("left", 0)) + int(cached["dx"])
        cy = int(board_roi.get("top", 0)) + int(cached["dy"])
        return (cx, cy, str(cached.get("method", "PIN")))
    return None


def send_human_chat_taunt(
    auto_player_cls,
    text: str,
    board_roi: dict,
    is_context_ok=None,
    cached_box=None,
    abort_check=None,
    followup_text: str = "",
    wpm: float = 78.0,
) -> tuple[bool, dict | None, str]:
    """
    Click vao o chat tu nhan dien -> go cau ca khia theo nhip nguoi (co typo+Backspace) -> Enter.
    Ho tro tin nhan 2 nhip (followup_text). Tra ve (ok, relative_box_dict, log_msg).
    """
    msg = (text or "").strip()
    follow = (followup_text or "").strip()
    if os.name != "nt" or not msg:
        return False, cached_box if isinstance(cached_box, dict) else None, ""
    if is_context_ok and not is_context_ok():
        return False, cached_box if isinstance(cached_box, dict) else None, "Bỏ qua chat (không ở cửa sổ cờ vua)"

    resolved = resolve_cached_chat_box(cached_box, board_roi)
    acquired = auto_player_cls._mouse_lock.acquire(timeout=1.4)
    if not acquired:
        return False, cached_box if isinstance(cached_box, dict) else None, "Chuột đang bận, bỏ qua lượt chat"
    try:
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, cached_box if isinstance(cached_box, dict) else None, "Hủy chat vì đã đổi cửa sổ"

        if resolved is None:
            resolved = find_chat_input_box(
                board_roi,
                auto_player_cls=auto_player_cls,
                allow_tab_switch=True,
                abort_check=abort_check,
            )
        if not resolved:
            return False, None, "Chưa tìm thấy ô chat (Bấm Alt+7 để ghim thủ công ô chat)"

        cx, cy, method = resolved
        packed = pack_relative_chat_box(resolved, board_roi)

        tx = cx + random.randint(-20, 20)
        ty = cy + random.randint(-4, 4)
        auto_player_cls.smooth_move_to(tx, ty, random.uniform(0.20, 0.36), abort_check)
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, packed, "Hủy chat trước khi click"
        auto_player_cls.mouse_click_at(tx, ty, hold_sec=random.uniform(0.048, 0.082))
        time.sleep(random.uniform(0.11, 0.22))
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, packed, "Hủy chat trước khi gõ phím"

        ok = type_human_text_and_enter(msg, abort_check=abort_check, wpm=wpm)
        if ok and follow and not (abort_check and abort_check()):
            time.sleep(random.uniform(0.75, 1.35))
            if not (abort_check and abort_check()) and (not is_context_ok or is_context_ok()):
                type_human_text_and_enter(follow, abort_check=abort_check, wpm=wpm * 1.05)

        if ok and board_roi.get("width", 0) >= 160:
            bx = int(board_roi["left"] + board_roi["width"] * random.uniform(0.62, 0.92))
            by = int(board_roi["top"] + board_roi["height"] * random.uniform(0.32, 0.78))
            auto_player_cls.smooth_move_to(bx, by, random.uniform(0.18, 0.32), abort_check)

        full_log = f"{msg} -> {follow}" if follow else msg
        return ok, packed, (f"Đã chat ({method}): \"{full_log}\"" if ok else "Bị hủy khi đang gõ")
    finally:
        auto_player_cls._mouse_lock.release()


def execute_thinking_micro_behaviors(
    auto_player_cls,
    alt_move: chess.Move | None,
    roi: dict,
    flipped: bool,
    abort_check=None,
):
    """
    Mo phong cu chi tay nguoi that khi dang suy nghi lau (>= 1.8s):
      - Neu co nuoc #2 hop ly -> re chuot luot qua quan #2 nhu dang can nhac (Candidate Hover)
      - Hoac dich chuyen nhe con tro 6..16px (Micro-fidget) tranh chuot dung im nhu tuong!
    """
    if roi.get("width", 0) < 120:
        return
    if not auto_player_cls._mouse_lock.acquire(blocking=False):
        return
    try:
        if abort_check and abort_check():
            return
        if alt_move is not None and random.random() < 0.62:
            ax, ay = auto_player_cls.square_to_screen_xy(alt_move.from_square, roi, flipped, jitter=0.22)
            cx, cy = auto_player_cls.get_cursor_pos()
            d = math.hypot(ax - cx, ay - cy)
            dur = (
                auto_player_cls.estimate_fitts_duration(d, urgency=0.95)
                if hasattr(auto_player_cls, "estimate_fitts_duration")
                else random.uniform(0.18, 0.30)
            )
            auto_player_cls.smooth_move_to(ax, ay, dur, abort_check)
            time.sleep(random.uniform(0.14, 0.32))
        else:
            pt = wintypes.POINT()
            if os.name == "nt" and ctypes.windll.user32.GetCursorPos(ctypes.byref(pt)):
                dx = random.randint(-16, 16)
                dy = random.randint(-12, 12)
                if abs(dx) >= 4 or abs(dy) >= 4:
                    auto_player_cls.smooth_move_to(pt.x + dx, pt.y + dy, random.uniform(0.09, 0.17), abort_check)
    finally:
        auto_player_cls._mouse_lock.release()


def execute_blunder_double_take_hover(auto_player_cls, move: chess.Move, roi: dict, flipped: bool, abort_check=None):
    """
    Gia lap cu chi con nguoi khi thay doi thu treo quan (Blunder Double-Take):
    Chay TRONG cua so cho (khong cong don delay!) -> luot nhanh qua o quan dich dang treo -> khang lai 0.16..0.28s.
    """
    if not move or roi.get("width", 0) < 120:
        return
    if not auto_player_cls._mouse_lock.acquire(blocking=False):
        return
    try:
        tx, ty = auto_player_cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.18)
        cx, cy = auto_player_cls.get_cursor_pos()
        d = math.hypot(tx - cx, ty - cy)
        dur = (
            auto_player_cls.estimate_fitts_duration(d, urgency=1.18)
            if hasattr(auto_player_cls, "estimate_fitts_duration")
            else random.uniform(0.14, 0.24)
        )
        auto_player_cls.smooth_move_to(tx, ty, dur, abort_check)
        time.sleep(random.uniform(0.16, 0.28))
    finally:
        auto_player_cls._mouse_lock.release()


def execute_memory_double_take_hover(
    auto_player_cls,
    bad_move: chess.Move | str,
    roi: dict,
    flipped: bool,
    pause_sec_range: tuple[float, float] = (0.70, 1.10),
    abort_check=None,
    on_safety_trip=None,
) -> bool:
    """
    Tang Canh Tay (Arm) — Memory Double-Take:
    Re chuot ve phia nuoc xau cu da tung dinh bay (bad_move),
    khang lai 0.7..1.1 giay nhu thoang giat minh nho ra cai bay, sau do moi vong sang human_fix_move.
    """
    if not bad_move or not isinstance(roi, dict) or roi.get("width", 0) < 120:
        return False
    if isinstance(bad_move, str):
        try:
            bad_move = chess.Move.from_uci(bad_move)
        except Exception:
            return False
    if not auto_player_cls._mouse_lock.acquire(blocking=False):
        return False
    try:
        if abort_check and abort_check():
            return False
        tx, ty = auto_player_cls.square_to_screen_xy(bad_move.from_square, roi, flipped, jitter=0.14)
        # [SAFETY LOCK 4A] Dam bao toa do nam trong khung 4 goc ban co
        if not is_point_in_board_bbox(tx, ty, roi):
            if callable(on_safety_trip):
                on_safety_trip("bbox_guard_blocked_hover")
            return False
        cx, cy = auto_player_cls.get_cursor_pos()
        if FAILSAFE and is_failsafe_corner(cx, cy):
            if callable(on_safety_trip):
                on_safety_trip("panic_failsafe_corner_0_0")
            return False
        d = math.hypot(tx - cx, ty - cy)
        dur = (
            auto_player_cls.estimate_fitts_duration(d, urgency=1.08)
            if hasattr(auto_player_cls, "estimate_fitts_duration")
            else random.uniform(0.16, 0.28)
        )
        ok = auto_player_cls.smooth_move_to(tx, ty, dur, abort_check, carry_inertia=True, allow_overshoot=False)
        if not ok:
            return False
        pause_s = random.uniform(float(pause_sec_range[0]), float(pause_sec_range[1]))
        t_end = time.perf_counter() + pause_s
        while time.perf_counter() < t_end:
            if abort_check and abort_check():
                return False
            time.sleep(0.025)
        return True
    finally:
        auto_player_cls._mouse_lock.release()


def execute_arm_command(
    auto_player_cls,
    arm_cmd,
    roi: dict,
    flipped: bool,
    abort_check=None,
    vision_check_fn=None,
    on_safety_trip=None,
) -> tuple[bool, str]:
    """
    Thuc thi goi lenh chuan hoa tu tang Nao/Tinh Cach:
      {move, tempted_bad_move, pre_delay_sec, cursor_style, bark_text}
    Tuan thu 4 Lop Khoa An Toan:
      - FailSafe (0,0) & abort_check
      - Human Touch Interrupt > 25px
      - Bounding Box ban co (khong click ngoai ROI)
      - Vision Sanity Guard (lech > 4 o hoac bi che -> tu tat Auto)
    Sau khi tha chuot: nha lock sach se, TUYET DOI khong giang lai chuot neu nguoi dung cuop quyen.
    """
    if hasattr(arm_cmd, "to_dict") and callable(arm_cmd.to_dict):
        payload = arm_cmd.to_dict()
    elif isinstance(arm_cmd, dict):
        payload = arm_cmd
    else:
        return False, "invalid_arm_command"

    move_raw = payload.get("move", "")
    tempted_raw = payload.get("tempted_bad_move", "") or ""
    cursor_style = str(payload.get("cursor_style", "normal") or "normal")
    pre_delay_sec = max(0.0, float(payload.get("pre_delay_sec", 0.0) or 0.0))
    vel_mult = max(0.80, min(1.35, float(payload.get("cursor_velocity_mult", 1.0) or 1.0)))
    tremor_mult = max(0.75, min(1.65, float(payload.get("cursor_tremor_mult", 1.0) or 1.0)))
    setattr(auto_player_cls, "_neural_vel_mult", vel_mult)
    setattr(auto_player_cls, "_neural_tremor_mult", tremor_mult)

    if not move_raw:
        return False, "empty_move"
    try:
        mv = chess.Move.from_uci(str(move_raw))
    except Exception:
        return False, "invalid_move_uci"

    # [SAFETY LOCK 2] Kiem tra abort & failsafe truoc khi ngu
    if abort_check and abort_check():
        return False, "aborted_before_delay"
    if cursor_style in ("tilted_flick", "recapture_snap"):
        pre_delay_sec = min(pre_delay_sec, 0.50)
    elif cursor_style == "muscle_memory_snap":
        pre_delay_sec = min(pre_delay_sec, 0.55)

    # Sleep co ngat nhanh < 15ms (Post-Blunder Shock 2.5-3.5s hoac delay binh thuong)
    if pre_delay_sec > 0.0:
        t_end = time.perf_counter() + pre_delay_sec
        while time.perf_counter() < t_end:
            if abort_check and abort_check():
                return False, "aborted_during_delay"
            time.sleep(min(0.015, max(0.002, t_end - time.perf_counter())))

    # Memory Double-Take: luot qua nuoc xau cu va khang lai 0.7..1.1s (chi khi chua thuoc nam long)
    if cursor_style == "memory_double_take" and tempted_raw:
        execute_memory_double_take_hover(
            auto_player_cls=auto_player_cls,
            bad_move=tempted_raw,
            roi=roi,
            flipped=flipped,
            pause_sec_range=(0.70, 1.10),
            abort_check=abort_check,
            on_safety_trip=on_safety_trip,
        )
        if abort_check and abort_check():
            return False, "aborted_after_double_take"

    # [SAFETY LOCK 4B] Vision Sanity Guard NGAY TRUOC KHI CLICK
    if callable(vision_check_fn):
        ok_vis, mismatch, vis_reason = vision_check_fn()
        if not ok_vis:
            if callable(on_safety_trip):
                on_safety_trip(f"vision_guard:{vis_reason}")
            return False, f"vision_guard_blocked:{vis_reason}:{mismatch}"

    # [SAFETY LOCK 4A] Bounding Box Guard cho ca o di va o den
    if not isinstance(roi, dict) or roi.get("width", 0) < 120:
        if callable(on_safety_trip):
            on_safety_trip("bbox_guard_missing_roi")
        return False, "bbox_guard_missing_roi"
    x1, y1 = auto_player_cls.square_to_screen_xy(mv.from_square, roi, flipped, jitter=0.06)
    x2, y2 = auto_player_cls.square_to_screen_xy(mv.to_square, roi, flipped, jitter=0.06)
    if not (is_point_in_board_bbox(x1, y1, roi) and is_point_in_board_bbox(x2, y2, roi)):
        if callable(on_safety_trip):
            on_safety_trip("bbox_guard_out_of_board")
        return False, "bbox_guard_out_of_board"

    if cursor_style in ("tilted_flick", "recapture_snap"):
        urgency = 1.68
    elif cursor_style == "muscle_memory_snap":
        urgency = 1.50
    else:
        urgency = 1.22
    if hasattr(auto_player_cls, "execute_human_move"):
        ok_mv = bool(
            auto_player_cls.execute_human_move(
                mv,
                roi,
                flipped,
                urgency=urgency,
                abort_check=abort_check,
            )
        )
        return ok_mv, ("executed" if ok_mv else "move_interrupted")
    return False, "missing_execute_human_move"


ARROW_ENABLE_CLOCK_SEC = 45.0
# Single shared non-reentrant OS mouse acting lock across _auto, _idle_mouse_loop, and Show-and-Tell
_OS_MOUSE_ACTING_LOCK = threading.Lock()
ARROW_AUTO_DISABLE_CLOCK_SEC = 35.0
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010


def should_sketch_chesscom_arrows(
    *,
    move_sym: str = "",
    eval_swing: float = 0.0,
    eval_gap_cp: float | None = None,
    tension: float = 0.0,
    is_deep_tank: bool = False,
    is_check: bool = False,
    is_sacrifice: bool = False,
    has_mate: bool = False,
    secs_left: float = 180.0,
    my_eval: float = 0.0,
) -> tuple[bool, str]:
    """
    Strict Chess.com OS right-click arrow trigger rule:
    ONLY sketch on Brilliant (!!) or Great (!) moves while clock >= 45s.
    All other moves stay completely clean with zero drawn arrows.
    """
    if float(secs_left or 0.0) < ARROW_ENABLE_CLOCK_SEC:
        return False, "low_clock"
    sym = str(move_sym or "").strip()
    if sym == "!!":
        return True, "brilliant"
    if sym == "!":
        return True, "great"
    return False, "routine_skip"


def sketch_intent_arrows(
    auto_player_cls,
    arrows: list[tuple[str, str]],
    roi: dict,
    flipped: bool,
    secs_left: float = 180.0,
    lichess_gate_enabled: bool = False,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
    circles: list[str] | None = None,
    max_arrows: int = 5,
    inter_arrow_pause_range: tuple[float, float] = (0.18, 0.35),
    clear_with_left_click: bool = False,
) -> tuple[bool, str, str]:
    """
    Draw native Chess.com/Lichess arrows & focal circles using REAL OS right-click
    drags (rightDown -> WindMouse drag -> rightUp; right-click in place for circles).
    - Supports up to 5-ply alternating PV sequences (both sides!).
    - Natural 180-350ms pause between arrow drags.
    - Optionally left-clicks a neutral square to clear arrows before moving.
    - Hard-blocked when Lichess Bot Gate is active or clock < 45s.
    - ALWAYS fires MOUSEEVENTF_RIGHTUP inside finally so right mouse never sticks!
    """
    if lichess_gate_enabled:
        return False, "blocked_lichess_gate_active", ""
    if not allow_non_nt_for_test and os.name != "nt":
        return False, "unsupported_os", ""
    if not arrows and not circles:
        return False, "empty_arrows", ""
    if float(secs_left or 0.0) < ARROW_ENABLE_CLOCK_SEC:
        return False, "low_clock_auto_disabled", ""
    if not isinstance(roi, dict) or roi.get("width", 0) < 120:
        return False, "bbox_guard_missing_roi", ""
    if abort_check and abort_check():
        return False, "aborted_before_sketch", ""

    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = False
    if lock is not None:
        acquired = bool(lock.acquire(blocking=False))
        if not acquired:
            return False, "mouse_lock_busy", ""

    drawn: list[tuple[str, str]] = []
    send_input = getattr(auto_player_cls, "_send_mouse_input", None)
    if not callable(send_input):
        if acquired and lock is not None:
            lock.release()
        return False, "missing_send_mouse_input", ""

    cap = max(1, min(5, int(max_arrows or 5)))
    try:
        # 1) Optional focal square circles (right-click in place)
        for sq_c in list(circles or [])[:2]:
            sq_clean = str(sq_c or "").strip().lower()
            if len(sq_clean) != 2:
                continue
            if abort_check and abort_check():
                return False, "aborted_during_circle", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
            try:
                sq_obj = chess.parse_square(sq_clean) if chess is not None else sq_clean
            except Exception:
                continue
            cx, cy = auto_player_cls.square_to_screen_xy(sq_obj, roi, flipped, jitter=0.06)
            if not is_point_in_board_bbox(cx, cy, roi):
                continue
            if not bool(auto_player_cls.smooth_move_to(cx, cy, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)):
                return False, "aborted_moving_to_circle", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
            r_down = False
            try:
                send_input(MOUSEEVENTF_RIGHTDOWN)
                r_down = True
                time.sleep(0.035 if not allow_non_nt_for_test else 0.001)
            finally:
                if r_down:
                    try:
                        send_input(MOUSEEVENTF_RIGHTUP)
                    except Exception:
                        pass
            if not allow_non_nt_for_test:
                time.sleep(random.uniform(0.12, 0.22))

        # 2) Sequential 4-5 ply alternating arrow right-click drags
        for idx, (from_sq, to_sq) in enumerate(list(arrows)[:cap]):
            f_clean = str(from_sq or "").strip().lower()
            t_clean = str(to_sq or "").strip().lower()
            if len(f_clean) != 2 or len(t_clean) != 2:
                continue
            if abort_check and abort_check():
                return False, "aborted_during_sketch", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
            try:
                sq_from = chess.parse_square(f_clean) if chess is not None else f_clean
                sq_to = chess.parse_square(t_clean) if chess is not None else t_clean
            except Exception:
                continue
            x1, y1 = auto_player_cls.square_to_screen_xy(sq_from, roi, flipped, jitter=0.06)
            x2, y2 = auto_player_cls.square_to_screen_xy(sq_to, roi, flipped, jitter=0.06)
            if not (is_point_in_board_bbox(x1, y1, roi) and is_point_in_board_bbox(x2, y2, roi)):
                if callable(on_safety_trip):
                    on_safety_trip("bbox_guard_arrow_out_of_board")
                return False, "bbox_guard_out_of_board", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")

            # WindMouse glide to source square
            ok_start = bool(auto_player_cls.smooth_move_to(x1, y1, random.uniform(0.13, 0.20), abort_check=abort_check, carry_inertia=True, allow_overshoot=False))
            if not ok_start or (abort_check and abort_check()):
                return False, "aborted_moving_to_arrow_start", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")

            # Right-button drag with IRONCLAD finally release
            right_is_down = False
            try:
                send_input(MOUSEEVENTF_RIGHTDOWN)
                right_is_down = True
                if f_clean != t_clean:
                    if abort_check and abort_check():
                        return False, "aborted_during_right_drag", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
                    ok_drag = bool(auto_player_cls.smooth_move_to(x2, y2, random.uniform(0.16, 0.26), abort_check=abort_check, carry_inertia=False, allow_overshoot=False))
                    if not ok_drag:
                        return False, "aborted_during_right_drag", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
                drawn.append((f_clean, t_clean))
            finally:
                if right_is_down:
                    try:
                        send_input(MOUSEEVENTF_RIGHTUP)
                    except Exception:
                        pass

            # Natural streamer hesitation pause (180-350ms) between chained arrows
            if idx + 1 < min(len(arrows), cap) and not allow_non_nt_for_test:
                p_lo, p_hi = inter_arrow_pause_range
                t_end = time.perf_counter() + random.uniform(float(p_lo), float(p_hi))
                while time.perf_counter() < t_end:
                    if abort_check and abort_check():
                        return False, "aborted_between_arrows", (f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else "")
                    time.sleep(0.02)

        # 3) Optional neutral left-click to clear Chess.com arrows cleanly
        if clear_with_left_click and drawn and not (abort_check and abort_check()):
            nx = int(roi["left"] + roi["width"] * random.uniform(0.42, 0.58))
            ny = int(roi["top"] + roi["height"] * random.uniform(0.42, 0.58))
            if is_point_in_board_bbox(nx, ny, roi):
                if bool(auto_player_cls.smooth_move_to(nx, ny, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)):
                    try:
                        send_input(0x0002)
                        if not allow_non_nt_for_test:
                            time.sleep(0.025)
                    finally:
                        try:
                            send_input(0x0004)
                        except Exception:
                            pass

        tag = f"[ARROW_DRAWN: {drawn[0][0]}->{drawn[0][1]}]" if drawn else ""
        return bool(drawn), ("sketched" if drawn else "no_valid_arrows"), tag
    finally:
        if acquired and lock is not None:
            lock.release()


def clear_chesscom_arrows_left_click(
    auto_player_cls,
    roi: dict,
    neutral_square: int | None = None,
    flipped: bool = False,
    abort_check=None,
) -> bool:
    """Quick gentle left-click on an empty neutral square to wipe Chess.com's drawn arrows."""
    if os.name != "nt" or not isinstance(roi, dict) or roi.get("width", 0) < 120:
        return False
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
    if lock is not None and not acquired:
        return False
    try:
        if abort_check and abort_check():
            return False
        if neutral_square is not None:
            tx, ty = auto_player_cls.square_to_screen_xy(neutral_square, roi, flipped, jitter=0.14)
        else:
            tx = int(roi["left"] + roi["width"] * random.uniform(0.44, 0.56))
            ty = int(roi["top"] + roi["height"] * random.uniform(0.44, 0.56))
        if not is_point_in_board_bbox(tx, ty, roi):
            return False
        if not bool(auto_player_cls.smooth_move_to(tx, ty, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)):
            return False
        send_input = getattr(auto_player_cls, "_send_mouse_input", None)
        if callable(send_input):
            try:
                send_input(0x0002)
                time.sleep(0.024)
            finally:
                try:
                    send_input(0x0004)
                except Exception:
                    pass
            return True
        return False
    finally:
        if acquired and lock is not None:
            lock.release()


def perform_opponent_turn_idle_drift(
    auto_player_cls,
    roi: dict,
    flipped: bool,
    *,
    focus_square: int | None = None,
    alt_square: int | None = None,
    abort_check=None,
    on_safety_trip=None,
) -> bool:
    """
    Continuous streamer idle cursor presence during opponent's turn:
    Non-blocking gentle hover near expected recapture / focal squares or subtle
    12-36px casual hand drift inside board ROI. Strictly respects all 4 safety locks.
    """
    if os.name != "nt" or not isinstance(roi, dict) or roi.get("width", 0) < 120:
        return False
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
    if lock is not None and not acquired:
        return False
    try:
        if abort_check and abort_check():
            return False
        cx, cy = auto_player_cls.get_cursor_pos()
        if FAILSAFE and is_failsafe_corner(cx, cy):
            if callable(on_safety_trip):
                on_safety_trip("panic_failsafe_corner_0_0")
            return False
        roll = random.random()
        if focus_square is not None and roll < 0.45:
            tx, ty = auto_player_cls.square_to_screen_xy(focus_square, roi, flipped, jitter=0.22)
        elif alt_square is not None and roll < 0.72:
            tx, ty = auto_player_cls.square_to_screen_xy(alt_square, roi, flipped, jitter=0.22)
        elif is_point_in_board_bbox(cx, cy, roi):
            tx = cx + random.randint(-44, 44)
            ty = cy + random.randint(-36, 36)
        else:
            tx = int(roi["left"] + roi["width"] * random.uniform(0.30, 0.70))
            ty = int(roi["top"] + roi["height"] * random.uniform(0.30, 0.70))
        # Clamp inside safe board interior margin
        pad = 24
        tx = max(int(roi["left"]) + pad, min(int(roi["left"] + roi["width"]) - pad, int(tx)))
        ty = max(int(roi["top"]) + pad, min(int(roi["top"] + roi["height"]) - pad, int(ty)))
        if math.hypot(tx - cx, ty - cy) < 5:
            return False
        return bool(
            auto_player_cls.smooth_move_to(
                tx, ty, random.uniform(0.22, 0.42),
                abort_check=abort_check,
                carry_inertia=True,
                allow_overshoot=False,
            )
        )
    finally:
        if acquired and lock is not None:
            lock.release()


def perform_thinking_hover_pulse(
    auto_player_cls,
    roi: dict,
    flipped: bool,
    *,
    primary_move=None,
    alt_move=None,
    last_opp_square: int | None = None,
    secs_left: float = 180.0,
    lichess_gate_enabled: bool = False,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
) -> tuple[bool, str]:
    """
    Subtle active thinking-turn cursor hover between candidate pieces, target square,
    and opponent's last move (no clicking, no shapes). Respects all 4 safety locks and
    stays completely bypassed below 25s so time-scramble execution stays crisp.
    """
    if lichess_gate_enabled:
        return False, "blocked_lichess_gate"
    if float(secs_left or 0.0) < 25.0:
        return False, "low_clock_skip"
    if not allow_non_nt_for_test and os.name != "nt":
        return False, "unsupported_os"
    if not isinstance(roi, dict) or roi.get("width", 0) < 120 or roi.get("height", 0) < 120:
        return False, "missing_roi"
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
    if lock is not None and not acquired:
        return False, "mouse_lock_busy"
    try:
        if abort_check and abort_check():
            return False, "aborted"
        cx, cy = auto_player_cls.get_cursor_pos()
        if FAILSAFE and is_failsafe_corner(cx, cy):
            if callable(on_safety_trip):
                on_safety_trip("panic_failsafe_corner_0_0")
            return False, "failsafe_trip"
        targets: list[tuple[str, int]] = []
        if primary_move is not None and hasattr(primary_move, "from_square"):
            targets.append(("primary_from", int(primary_move.from_square)))
            targets.append(("primary_to", int(primary_move.to_square)))
        if alt_move is not None and hasattr(alt_move, "from_square"):
            targets.append(("alt_from", int(alt_move.from_square)))
        if last_opp_square is not None:
            targets.append(("last_opp", int(last_opp_square)))
        tag = "micro_drift"
        if targets and random.random() < 0.78:
            # Prefer moving away from where the cursor already rests
            scored = []
            for lbl, sq in targets:
                sx, sy = auto_player_cls.square_to_screen_xy(sq, roi, flipped, jitter=0.22)
                d = math.hypot(sx - cx, sy - cy)
                if d >= 18.0:
                    scored.append((lbl, sx, sy))
            if scored:
                tag, tx, ty = random.choice(scored)
            else:
                tx = cx + random.randint(-38, 38)
                ty = cy + random.randint(-32, 32)
        elif is_point_in_board_bbox(cx, cy, roi):
            tx = cx + random.randint(-38, 38)
            ty = cy + random.randint(-32, 32)
        else:
            tx = int(roi["left"] + roi["width"] * random.uniform(0.30, 0.70))
            ty = int(roi["top"] + roi["height"] * random.uniform(0.30, 0.70))
        pad = 24
        tx = max(int(roi["left"]) + pad, min(int(roi["left"] + roi["width"]) - pad, int(tx)))
        ty = max(int(roi["top"]) + pad, min(int(roi["top"] + roi["height"]) - pad, int(ty)))
        if math.hypot(tx - cx, ty - cy) < 6.0:
            return False, "too_close"
        ok = bool(
            auto_player_cls.smooth_move_to(
                tx, ty, random.uniform(0.20, 0.38),
                abort_check=abort_check,
                carry_inertia=True,
                allow_overshoot=False,
            )
        )
        return ok, tag
    finally:
        if acquired and lock is not None:
            lock.release()


# ==============================================================================
# [EXPRESSIVE STREAMER MOUSE EMOTE & ACTING ENGINE] (1:1 parity w/ sigmaDriftCursor.ts)
# ==============================================================================


def extract_mentioned_squares_from_text(text: str, max_squares: int = 2) -> list[str]:
    """Extract concrete chess squares mentioned in Shiro commentary (e.g., 'Nxf7+' -> ['f7'])."""
    import re as _re_mod
    s = str(text or "")
    if not s:
        return []
    pat = _re_mod.compile(
        r"\b(?:[KQRBN][a-h]?[1-8]?x?([a-h][1-8])(?:=[QRBN])?[+#]?|[a-h]x([a-h][1-8])(?:=[QRBN])?[+#]?|([a-h][1-8]))\b"
    )
    out: list[str] = []
    for m in pat.finditer(s):
        sq = (m.group(1) or m.group(2) or m.group(3) or "").lower()
        if len(sq) == 2 and sq not in out:
            out.append(sq)
        if len(out) >= max(1, int(max_squares)):
            break
    return out


def select_streamer_mouse_emote(
    *,
    secs_left: float = 180.0,
    move_sym: str = "",
    opp_sym: str = "",
    opp_eval_drop: float = 0.0,
    has_mate: bool = False,
    in_check: bool = False,
    king_danger: bool = False,
    is_deep_tank: bool = False,
    has_alt_candidate: bool = False,
    eval_gap_cp: float | None = None,
    force_hesitation: bool = False,
) -> str:
    """
    Deterministic priority selector matching TS selectStreamerMouseEmote():
      1. time_scramble_jitter (< 28s urgent / < 12s panic)
      2. brilliant_showman (!! / ! / forced mate)
      3. blunder_double_take (opp ?? or eval drop >= 2.0)
      4. check_danger_pointer (in check or heavy king danger)
      5. candidate_reject_shake (DEEP_TANK with close alt candidate <= 45cp, OR unified force_hesitation)
      6. calm_rest (natural still rest, NO aimless wandering)
    """
    if float(secs_left or 0.0) < 28.0:
        return "time_scramble_jitter"
    m_s = str(move_sym or "").strip()
    if m_s in ("!!", "!") or bool(has_mate):
        return "brilliant_showman"
    o_s = str(opp_sym or "").strip()
    if o_s == "??" or float(opp_eval_drop or 0.0) >= 2.0:
        return "blunder_double_take"
    if bool(in_check) or bool(king_danger):
        return "check_danger_pointer"
    if bool(has_alt_candidate) and (
        bool(force_hesitation)
        or (bool(is_deep_tank) and (eval_gap_cp is None or float(eval_gap_cp) <= 45.0))
    ):
        return "candidate_reject_shake"
    return "calm_rest"


def build_head_shake_wiggle_path(
    cx: float,
    cy: float,
    amplitude_px: float = 16.0,
    cycles: int = 3,
    steps_per_cycle: int = 6,
) -> list[tuple[int, int]]:
    """Rapid horizontal 'NO, not that' mouse wiggle centered at (cx, cy)."""
    pts: list[tuple[int, int]] = []
    total = max(1, int(cycles)) * max(4, int(steps_per_cycle))
    for i in range(total + 1):
        u = i / float(total)
        damp = 1.0 - 0.35 * u
        dx = math.sin(u * float(cycles) * 2.0 * math.pi) * float(amplitude_px) * damp
        dy = math.sin(u * float(cycles) * 4.0 * math.pi) * 1.4
        pts.append((int(round(cx + dx)), int(round(cy + dy))))
    return pts


def build_nod_path(
    cx: float,
    cy: float,
    amplitude_px: float = 8.0,
    cycles: int = 2,
    steps_per_cycle: int = 6,
) -> list[tuple[int, int]]:
    """Confident subtle vertical 'YES, that's the move' mouse nod centered at (cx, cy)."""
    pts: list[tuple[int, int]] = []
    total = max(1, int(cycles)) * max(4, int(steps_per_cycle))
    for i in range(total + 1):
        u = i / float(total)
        damp = 1.0 - 0.30 * u
        dy = math.sin(u * float(cycles) * 2.0 * math.pi) * float(amplitude_px) * damp
        pts.append((int(round(cx)), int(round(cy + dy))))
    return pts


def build_victory_swirl_path(
    cx: float,
    cy: float,
    radius_px: float = 36.0,
    loops: float = 2.0,
    steps: int = 24,
) -> list[tuple[int, int]]:
    """Expressive celebratory cursor swirl after delivering mate / winning tactic."""
    n = max(10, int(steps))
    pts: list[tuple[int, int]] = []
    for i in range(n + 1):
        u = i / float(n)
        ang = u * float(loops) * 2.0 * math.pi
        r_now = float(radius_px) * (0.45 + 0.55 * math.sin(u * math.pi))
        pts.append((int(round(cx + math.cos(ang) * r_now)), int(round(cy + math.sin(ang) * r_now))))
    return pts


def build_panic_scramble_jitter_path(
    cx: float,
    cy: float,
    amplitude_px: float = 19.0,
    cycles: int = 4,
    steps_per_cycle: int = 4,
) -> list[tuple[int, int]]:
    """High-energy irregular x/y adrenaline hand tremor for low-clock (< 28s / < 12s) scramble."""
    pts: list[tuple[int, int]] = []
    total = max(2, int(cycles)) * max(3, int(steps_per_cycle))
    amp = max(4.0, float(amplitude_px))
    for i in range(total + 1):
        u = i / float(total)
        env = 1.0 - 0.18 * u
        dx = (math.sin(u * cycles * 2.0 * math.pi) * 0.72 + math.sin(u * cycles * 5.3 * math.pi + 0.9) * 0.35) * amp * env
        dy = (math.cos(u * cycles * 3.1 * math.pi + 0.4) * 0.65 + math.sin(u * cycles * 6.7 * math.pi) * 0.28) * amp * 0.78 * env
        pts.append((int(round(cx + dx)), int(round(cy + dy))))
    return pts


def _replay_safe_points(
    auto_player_cls,
    pts: list[tuple[int, int]],
    roi: dict,
    step_sleep_s: float = 0.016,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
) -> bool:
    for idx, (px, py) in enumerate(pts):
        if abort_check and abort_check():
            return False
        if not is_point_in_board_bbox(px, py, roi):
            continue
        if (not allow_non_nt_for_test) and os.name == "nt":
            cx, cy = auto_player_cls.get_cursor_pos()
            if FAILSAFE and is_failsafe_corner(cx, cy):
                if callable(on_safety_trip):
                    on_safety_trip("panic_failsafe_corner_0_0")
                return False
            if idx > 0:
                prev_x, prev_y = pts[idx - 1]
                if detect_human_touch_drift((cx, cy), (prev_x, prev_y), HUMAN_TOUCH_INTERRUPT_PX):
                    if callable(on_safety_trip):
                        on_safety_trip("human_touch_interrupt_25px")
                    return False
        if hasattr(auto_player_cls, "set_cursor_pos"):
            auto_player_cls.set_cursor_pos(int(px), int(py))
        if not allow_non_nt_for_test:
            time.sleep(step_sleep_s)
    return True


def _pulse_right_click_circle(
    auto_player_cls,
    tx: int,
    ty: int,
    send_input,
    *,
    count: int = 1,
    hold_s: float = 0.032,
    gap_s: float = 0.095,
    abort_check=None,
    allow_non_nt_for_test: bool = False,
) -> int:
    fired = 0
    for i in range(max(1, int(count))):
        if abort_check and abort_check():
            break
        r_down = False
        try:
            send_input(MOUSEEVENTF_RIGHTDOWN)
            r_down = True
            if not allow_non_nt_for_test:
                time.sleep(hold_s)
            fired += 1
        finally:
            if r_down:
                try:
                    send_input(MOUSEEVENTF_RIGHTUP)
                except Exception:
                    pass
        if i + 1 < count and not allow_non_nt_for_test:
            time.sleep(gap_s)
    return fired


def execute_streamer_mouse_emote(
    auto_player_cls,
    emote_id: str,
    roi: dict,
    flipped: bool,
    *,
    primary_move=None,
    alt_move=None,
    blunder_sq: int | str | None = None,
    king_sq: int | str | None = None,
    attacker_sq: int | str | None = None,
    escape_sq: int | str | None = None,
    chain_arrows: list[tuple[str, str]] | None = None,
    circles: list[str] | None = None,
    secs_left: float = 180.0,
    lichess_gate_enabled: bool = False,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
    allow_shapes_on_non_brilliant: bool = False,
) -> tuple[bool, str, bool]:
    """
    Execute an expressive Shorts/TikTok-style streamer mouse emote on Chess.com.
    Returns (ok, emote_executed, drew_chesscom_shapes).
    Always enforces all 4 safety locks and releases right/left buttons in finally.
    """
    if lichess_gate_enabled:
        return False, "blocked_lichess_gate", False
    if not allow_non_nt_for_test and os.name != "nt":
        return False, "unsupported_os", False
    if not isinstance(roi, dict) or roi.get("width", 0) < 120 or roi.get("height", 0) < 120:
        return False, "missing_roi", False
    if emote_id == "calm_rest":
        return True, "calm_rest", False
    if abort_check and abort_check():
        return False, "aborted", False

    def _resolve_sq(sq_val):
        if sq_val is None:
            return None
        if isinstance(sq_val, int):
            return sq_val
        s_clean = str(sq_val).strip().lower()
        if len(s_clean) == 2 and chess is not None and hasattr(chess, "parse_square"):
            try:
                return chess.parse_square(s_clean)
            except Exception:
                return None
        return s_clean if len(s_clean) == 2 else None

    send_input = getattr(auto_player_cls, "_send_mouse_input", None)
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK

    # 1) BRILLIANT SHOWMAN (!! / ! / forced mate): real OS right-click 4-5 ply chain + excited hover
    if emote_id == "brilliant_showman":
        if float(secs_left or 0.0) >= ARROW_ENABLE_CLOCK_SEC and callable(send_input) and (chain_arrows or circles):
            ok_sk, _rsn_sk, _tag_sk = sketch_intent_arrows(
                auto_player_cls,
                list(chain_arrows or [])[:5],
                roi,
                flipped,
                secs_left=secs_left,
                lichess_gate_enabled=lichess_gate_enabled,
                abort_check=abort_check,
                on_safety_trip=on_safety_trip,
                allow_non_nt_for_test=allow_non_nt_for_test,
                circles=list(circles or [])[:1],
                max_arrows=5,
                inter_arrow_pause_range=(0.18, 0.30),
                clear_with_left_click=False,
            )
            if primary_move is not None and hasattr(primary_move, "from_square"):
                acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
                if lock is None or acquired:
                    try:
                        hx, hy = auto_player_cls.square_to_screen_xy(primary_move.from_square, roi, flipped, jitter=0.08)
                        if is_point_in_board_bbox(hx, hy, roi):
                            auto_player_cls.smooth_move_to(hx, hy, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)
                            _replay_safe_points(
                                auto_player_cls,
                                build_nod_path(hx, hy, amplitude_px=6.5, cycles=2, steps_per_cycle=5),
                                roi, 0.015, abort_check, on_safety_trip, allow_non_nt_for_test,
                            )
                    finally:
                        if acquired and lock is not None:
                            lock.release()
            return bool(ok_sk), "brilliant_showman", bool(ok_sk)
        return True, "brilliant_showman", False

    # 2) BLUNDER DOUBLE-TAKE (??): 320ms freeze -> snap -> 3x rapid right-click circle flash + sink-in pause
    if emote_id == "blunder_double_take":
        sq_b = _resolve_sq(blunder_sq)
        if sq_b is None and primary_move is not None and hasattr(primary_move, "to_square"):
            sq_b = primary_move.to_square
        if sq_b is None:
            return False, "missing_blunder_sq", False
        # Dramatic "WAIT... what?" freeze (clearly visible double-take)
        if not allow_non_nt_for_test:
            t_freeze = time.perf_counter() + 0.42
            while time.perf_counter() < t_freeze:
                if abort_check and abort_check():
                    return False, "aborted_freeze", False
                time.sleep(0.025)
        acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
        if lock is not None and not acquired:
            return False, "mouse_lock_busy", False
        drew = False
        try:
            bx, by = auto_player_cls.square_to_screen_xy(sq_b, roi, flipped, jitter=0.06)
            if not is_point_in_board_bbox(bx, by, roi):
                return False, "bbox_guard_blunder", False
            if not bool(auto_player_cls.smooth_move_to(bx, by, 0.12, abort_check=abort_check, carry_inertia=True, allow_overshoot=True)):
                return False, "aborted_snap", False
            if allow_shapes_on_non_brilliant and callable(send_input) and float(secs_left or 0.0) >= ARROW_ENABLE_CLOCK_SEC:
                # Right-click circle flash only when explicitly allowed (strict !! / ! rule)
                fired = _pulse_right_click_circle(
                    auto_player_cls, bx, by, send_input, count=3, hold_s=0.036, gap_s=0.135,
                    abort_check=abort_check, allow_non_nt_for_test=allow_non_nt_for_test,
                )
                drew = fired > 0
            # Small shocked hover loop around the blundered piece
            _replay_safe_points(
                auto_player_cls,
                build_victory_swirl_path(bx, by, radius_px=12.0, loops=1.0, steps=12),
                roi, 0.011, abort_check, on_safety_trip, allow_non_nt_for_test,
            )
            if not allow_non_nt_for_test:
                time.sleep(0.24)
            return True, "blunder_double_take", drew
        finally:
            if acquired and lock is not None:
                lock.release()

    # 3) CANDIDATE REJECTION ("NO, not that" Head-Shake): point Cand #2 -> quick arrow -> horizontal shake -> wipe -> nod on Cand #1
    if emote_id == "candidate_reject_shake":
        if alt_move is None or not hasattr(alt_move, "from_square"):
            return True, "calm_rest", False
        drew = False
        if allow_shapes_on_non_brilliant and callable(send_input) and float(secs_left or 0.0) >= ARROW_ENABLE_CLOCK_SEC:
            alt_pair = [(str(alt_move.uci()[:2]), str(alt_move.uci()[2:4]))]
            ok_alt, _r, _t = sketch_intent_arrows(
                auto_player_cls, alt_pair, roi, flipped, secs_left=secs_left,
                lichess_gate_enabled=lichess_gate_enabled, abort_check=abort_check,
                on_safety_trip=on_safety_trip, allow_non_nt_for_test=allow_non_nt_for_test,
                max_arrows=1, clear_with_left_click=False,
            )
            drew = bool(ok_alt)
        acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
        if lock is not None and not acquired:
            return drew, "candidate_reject_shake", drew
        try:
            ax, ay = auto_player_cls.square_to_screen_xy(alt_move.from_square, roi, flipped, jitter=0.08)
            if is_point_in_board_bbox(ax, ay, roi):
                auto_player_cls.smooth_move_to(ax, ay, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)
                _replay_safe_points(
                    auto_player_cls,
                    build_head_shake_wiggle_path(ax, ay, amplitude_px=34.0, cycles=3, steps_per_cycle=5),
                    roi, 0.013, abort_check, on_safety_trip, allow_non_nt_for_test,
                )
        finally:
            if acquired and lock is not None:
                lock.release()
        # Neutral left-click wipes the rejected arrow cleanly
        if drew and not (abort_check and abort_check()):
            if allow_non_nt_for_test and callable(send_input):
                try:
                    send_input(0x0002)
                finally:
                    send_input(0x0004)
                drew = False
            else:
                if clear_chesscom_arrows_left_click(auto_player_cls, roi, flipped=flipped, abort_check=abort_check):
                    drew = False
        # Confident vertical nod on Candidate #1
        if primary_move is not None and hasattr(primary_move, "from_square") and not (abort_check and abort_check()):
            acquired2 = bool(lock.acquire(blocking=False)) if lock is not None else False
            if lock is None or acquired2:
                try:
                    px, py = auto_player_cls.square_to_screen_xy(primary_move.from_square, roi, flipped, jitter=0.08)
                    if is_point_in_board_bbox(px, py, roi):
                        auto_player_cls.smooth_move_to(px, py, 0.14, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)
                        _replay_safe_points(
                            auto_player_cls,
                            build_nod_path(px, py, amplitude_px=18.0, cycles=2, steps_per_cycle=5),
                            roi, 0.014, abort_check, on_safety_trip, allow_non_nt_for_test,
                        )
                finally:
                    if acquired2 and lock is not None:
                        lock.release()
        return True, "candidate_reject_shake", drew

    # 4) CHECK / KING DANGER POINTER: King -> attacker line of sight -> escape/block square
    if emote_id == "check_danger_pointer":
        acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
        if lock is not None and not acquired:
            return False, "mouse_lock_busy", False
        try:
            k_sq = _resolve_sq(king_sq)
            a_sq = _resolve_sq(attacker_sq)
            e_sq = _resolve_sq(escape_sq) or (primary_move.to_square if (primary_move is not None and hasattr(primary_move, "to_square")) else None)
            for idx_ck, (sq_item, dur_s) in enumerate(((k_sq, 0.09), (a_sq, 0.13), (e_sq, 0.12))):
                if sq_item is None or (abort_check and abort_check()):
                    continue
                tx, ty = auto_player_cls.square_to_screen_xy(sq_item, roi, flipped, jitter=0.07)
                if is_point_in_board_bbox(tx, ty, roi):
                    auto_player_cls.smooth_move_to(tx, ty, dur_s, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)
                    if idx_ck == 0:
                        _replay_safe_points(
                            auto_player_cls,
                            build_head_shake_wiggle_path(tx, ty, amplitude_px=12.0, cycles=2, steps_per_cycle=4),
                            roi, 0.010, abort_check, on_safety_trip, allow_non_nt_for_test,
                        )
                    if not allow_non_nt_for_test:
                        time.sleep(0.08)
            return True, "check_danger_pointer", False
        finally:
            if acquired and lock is not None:
                lock.release()

    # 5) TIME SCRAMBLE (< 28s urgent / < 12s panic): unmistakably frantic adrenaline tremor & snap-back flick
    if emote_id == "time_scramble_jitter":
        if primary_move is None or not hasattr(primary_move, "from_square"):
            return True, "time_scramble_jitter", False
        acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
        if lock is not None and not acquired:
            return False, "mouse_lock_busy", False
        try:
            secs_now_em = float(secs_left or 0.0)
            # Under 15s: instant move priority — zero alt flick or long jitter!
            if secs_now_em < 15.0:
                return True, "time_scramble_instant", False
            sx, sy = auto_player_cls.square_to_screen_xy(primary_move.from_square, roi, flipped, jitter=0.08)
            if not is_point_in_board_bbox(sx, sy, roi):
                return False, "bbox_guard_scramble", False
            auto_player_cls.smooth_move_to(sx, sy, 0.06, abort_check=abort_check, carry_inertia=True, allow_overshoot=True)
            _replay_safe_points(
                auto_player_cls,
                build_panic_scramble_jitter_path(
                    sx, sy,
                    amplitude_px=12.5,
                    cycles=2,
                    steps_per_cycle=4,
                ),
                roi, 0.008, abort_check, on_safety_trip, allow_non_nt_for_test,
            )
            return True, "time_scramble_jitter", False
        finally:
            if acquired and lock is not None:
                lock.release()

    return True, "calm_rest", False


def execute_post_move_celebration_swirl(
    auto_player_cls,
    target_square,
    roi: dict,
    flipped: bool,
    *,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
) -> bool:
    """Tiny celebratory cursor swirl after dropping a forced mate or brilliant tactic."""
    if not allow_non_nt_for_test and os.name != "nt":
        return False
    if not isinstance(roi, dict) or roi.get("width", 0) < 120 or target_square is None:
        return False
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
    if lock is not None and not acquired:
        return False
    try:
        cx, cy = auto_player_cls.square_to_screen_xy(target_square, roi, flipped, jitter=0.04)
        if not is_point_in_board_bbox(cx, cy, roi):
            return False
        pts = build_victory_swirl_path(cx, cy, radius_px=38.0, loops=2.0, steps=24)
        return _replay_safe_points(auto_player_cls, pts, roi, 0.012, abort_check, on_safety_trip, allow_non_nt_for_test)
    finally:
        if acquired and lock is not None:
            lock.release()


def point_at_commentary_square(
    auto_player_cls,
    square_name: str,
    roi: dict,
    flipped: bool,
    *,
    circle_with_right_click: bool = False,
    secs_left: float = 180.0,
    lichess_gate_enabled: bool = False,
    abort_check=None,
    on_safety_trip=None,
    allow_non_nt_for_test: bool = False,
) -> bool:
    """
    Dialogue-synchronized 'Show & Tell': point cursor (or right-click circle)
    at the exact square mentioned by Shiro's live commentary.
    """
    if lichess_gate_enabled:
        return False
    if not allow_non_nt_for_test and os.name != "nt":
        return False
    sq_clean = str(square_name or "").strip().lower()
    if len(sq_clean) != 2 or not isinstance(roi, dict) or roi.get("width", 0) < 120:
        return False
    try:
        sq_obj = chess.parse_square(sq_clean) if (chess is not None and hasattr(chess, "parse_square")) else sq_clean
    except Exception:
        return False
    lock = getattr(auto_player_cls, "_mouse_lock", None) or _OS_MOUSE_ACTING_LOCK
    acquired = bool(lock.acquire(blocking=False)) if lock is not None else False
    if lock is not None and not acquired:
        return False
    try:
        tx, ty = auto_player_cls.square_to_screen_xy(sq_obj, roi, flipped, jitter=0.06)
        if not is_point_in_board_bbox(tx, ty, roi):
            return False
        if not bool(auto_player_cls.smooth_move_to(tx, ty, 0.16, abort_check=abort_check, carry_inertia=True, allow_overshoot=False)):
            return False
        send_input = getattr(auto_player_cls, "_send_mouse_input", None)
        if circle_with_right_click and callable(send_input) and float(secs_left or 0.0) >= ARROW_ENABLE_CLOCK_SEC:
            _pulse_right_click_circle(
                auto_player_cls, tx, ty, send_input, count=1, hold_s=0.032, gap_s=0.05,
                abort_check=abort_check, allow_non_nt_for_test=allow_non_nt_for_test,
            )
        return True
    finally:
        if acquired and lock is not None:
            lock.release()



def gaussian_square_landing(
    square_center: tuple[float, float],
    square_px: float,
    jitter: float = 0.14,
    rng: random.Random | None = None,
) -> tuple[int, int]:
    """Return a Gaussian off-center landing point inside a square (never dead-center every move)."""
    r = rng if rng is not None else random
    lim = max(2.0, float(square_px) * 0.24)
    ox = max(-lim, min(lim, r.gauss(0.0, float(square_px) * float(jitter))))
    oy = max(-lim, min(lim, r.gauss(0.0, float(square_px) * float(jitter))))
    return (int(round(square_center[0] + ox)), int(round(square_center[1] + oy)))


def generate_windmouse_turbulent_path(
    sx: float,
    sy: float,
    tx: float,
    ty: float,
    *,
    gravity: float = 9.0,
    wind: float = 3.4,
    max_step: float = 16.5,
    target_area: float = 14.0,
    time_scramble: bool = False,
    allow_overshoot: bool = True,
    rng: random.Random | None = None,
) -> list[tuple[int, int]]:
    """
    WindMouse physics path (gravity + turbulent wind drift + damped deceleration)
    with slight overshoot + corrective settle on medium/long fast sweeps.
    """
    r = rng if rng is not None else random
    dx_total = float(tx - sx)
    dy_total = float(ty - sy)
    total_dist = math.hypot(dx_total, dy_total)
    if total_dist < 2.5:
        return [(int(round(tx)), int(round(ty)))]

    g = 13.5 if time_scramble else float(gravity)
    w_base = 1.6 if time_scramble else float(wind)
    ms = 26.0 if time_scramble else float(max_step)
    do_over = (not time_scramble) and allow_overshoot and total_dist >= 160.0 and r.random() < 0.38
    ux = dx_total / total_dist
    uy = dy_total / total_dist
    over_d = min(18.0, total_dist * r.uniform(0.025, 0.05)) if do_over else 0.0
    aim_x = tx + ux * over_d
    aim_y = ty + uy * over_d

    cur_x, cur_y = float(sx), float(sy)
    vx = vy = wx = wy = 0.0
    sqrt3 = math.sqrt(3.0)
    sqrt5 = math.sqrt(5.0)
    pts: list[tuple[int, int]] = [(int(round(sx)), int(round(sy)))]

    for _ in range(96):
        dist = math.hypot(aim_x - cur_x, aim_y - cur_y)
        if dist < 1.8:
            break
        w_mag = min(w_base, dist)
        if dist >= target_area:
            wx = wx / sqrt3 + (2.0 * r.random() - 1.0) * w_mag / sqrt5
            wy = wy / sqrt3 + (2.0 * r.random() - 1.0) * w_mag / sqrt5
        else:
            wx /= sqrt3
            wy /= sqrt3
            ms = (3.0 + r.random() * 3.0) if ms < 3.0 else (ms / sqrt5)
        vx += wx + g * (aim_x - cur_x) / dist
        vy += wy + g * (aim_y - cur_y) / dist
        v_mag = math.hypot(vx, vy)
        if v_mag > ms:
            clip = ms * 0.5 + r.random() * (ms * 0.5)
            vx = (vx / v_mag) * clip
            vy = (vy / v_mag) * clip
        cur_x += vx
        cur_y += vy
        pts.append((int(round(cur_x)), int(round(cur_y))))

    if do_over:
        for s in range(1, 6):
            u = s / 5.0
            ease = 1.0 - (1.0 - u) * (1.0 - u)
            pts.append((int(round(cur_x + (tx - cur_x) * ease)), int(round(cur_y + (ty - cur_y) * ease))))
    pts[-1] = (int(round(tx)), int(round(ty)))
    return pts


def install_ballistic_mouse_upgrade(auto_player_cls):
    """
    Nang cap HumanAutoPlayer cua cac ban chess_assistant.py len Ballistic Inertia v4.1:
    - 1ms High-Res timer (winmm.timeBeginPeriod(1)) chong loi Windows 15.6ms
    - Fitts's Law + 2nd-Order Spring-Damper inertia + Velocity carry-over
    - Khoa an toan: FailSafe (0,0), Human Touch Interrupt > 25px, Bounding Box ROI Guard
    """
    if hasattr(auto_player_cls, "_v41_safety_installed"):
        return

    auto_player_cls._vel_x = 0.0
    auto_player_cls._vel_y = 0.0
    auto_player_cls._last_move_ts = 0.0

    def _begin_hi():
        if os.name != "nt":
            return False
        try:
            ctypes.windll.winmm.timeBeginPeriod(1)
            return True
        except Exception:
            return False

    def _end_hi(active):
        if active and os.name == "nt":
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass

    def _prec_sleep(target_t):
        while True:
            rem = target_t - time.perf_counter()
            if rem <= 0.0:
                break
            if rem > 0.0028:
                time.sleep(min(rem - 0.0018, 0.010))
            elif rem > 0.0005:
                time.sleep(0)

    @classmethod
    def estimate_fitts_duration(cls, dist_px: float, urgency: float = 1.15, is_drag: bool = False) -> float:
        d = max(0.0, float(dist_px))
        if d < 5.0:
            return 0.025
        spd = max(0.85, min(1.85, float(urgency)))
        w_eff = 74.0 if is_drag else 66.0
        base_s = (0.048 + 0.056 * math.log2(1.0 + d / w_eff)) * (1.07 if is_drag else 1.0)
        return max(0.055, min(0.36, (base_s * cls._rng.uniform(0.90, 1.11)) / (spd ** 0.72)))

    @classmethod
    def estimate_move_motor_sec(cls, move: chess.Move, roi: dict, flipped: bool, urgency: float = 1.15) -> float:
        if not move or roi.get("width", 0) < 120:
            return 0.24
        x1, y1 = cls.square_to_screen_xy(move.from_square, roi, flipped, jitter=0.0)
        x2, y2 = cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.0)
        cx, cy = cls.get_cursor_pos()
        spd = max(0.85, min(1.85, float(urgency)))
        t1 = (0.048 + 0.056 * math.log2(1.0 + math.hypot(x1 - cx, y1 - cy) / 66.0)) / (spd ** 0.72)
        t2 = (0.052 + 0.058 * math.log2(1.0 + math.hypot(x2 - x1, y2 - y1) / 74.0)) / (spd ** 0.72)
        return max(0.14, min(0.68, t1 + t2 + 0.068 / (spd ** 0.35)))

    @classmethod
    def _gen_ballistic(cls, sx, sy, tx, ty, gravity=9.5, wind=3.2, max_step=16.0, target_area=14.0, duration=0.18, init_vel=(0.0, 0.0), allow_overshoot=True):
        dx, dy = float(tx - sx), float(ty - sy)
        dist = math.hypot(dx, dy)
        if dist < 2.0:
            cls._vel_x, cls._vel_y = 0.0, 0.0
            return [(int(tx), int(ty))]
        dur = max(0.055, min(0.48, float(duration)))
        nx, ny = -dy / dist, dx / dist
        n_steps = max(12, min(68, int(round(dur / 0.0052))))
        dt = dur / float(n_steps)
        vx, vy = float(init_vel[0]), float(init_vel[1])
        v0_mag = math.hypot(vx, vy)
        max_v0 = min(1400.0, dist / max(0.08, dur) * 0.75)
        if v0_mag > max_v0 and v0_mag > 1e-3:
            vx *= max_v0 / v0_mag
            vy *= max_v0 / v0_mag
        do_over = allow_overshoot and (dist >= 150.0) and (cls._rng.random() < (0.48 if dist >= 280.0 else 0.30))
        zeta = cls._rng.uniform(0.70, 0.83) if do_over else cls._rng.uniform(0.92, 1.06)
        omega_n = (5.4 if do_over else 6.1) / dur
        arc_dir = 1.0 if cls._rng.random() < 0.54 else -1.0
        arc_amp = arc_dir * cls._rng.uniform(0.022, 0.068) * min(dist, 560.0) * (wind / 3.2)
        arc_skew = cls._rng.uniform(0.36, 0.58)
        ou_x = ou_y = 0.0
        tremor_mult = max(0.75, min(1.65, float(getattr(cls, "_neural_tremor_mult", 1.0) or 1.0)))
        sigma_ou = min(2.0, dist * 0.0045 * tremor_mult)
        x, y = float(sx), float(sy)
        pts, end_vx, end_vy = [], 0.0, 0.0
        for i in range(1, n_steps + 1):
            u = i / float(n_steps)
            arc_env = math.sin(math.pi * (u ** arc_skew)) ** 1.15
            lead = min(1.0, (u / 0.76) ** 0.82)
            gx = sx + dx * lead + nx * (arc_amp * arc_env)
            gy = sy + dy * lead + ny * (arc_amp * arc_env)
            vx += ((omega_n * omega_n) * (gx - x) - (2.0 * zeta * omega_n) * vx) * dt
            vy += ((omega_n * omega_n) * (gy - y) - (2.0 * zeta * omega_n) * vy) * dt
            x += vx * dt
            y += vy * dt
            ou_x += -0.34 * ou_x + sigma_ou * cls._rng.gauss(0.0, 1.0)
            ou_y += -0.34 * ou_y + sigma_ou * cls._rng.gauss(0.0, 1.0)
            damp_end = max(0.0, 1.0 - (u ** 1.6))
            if u > 0.86:
                pull = ((u - 0.86) / 0.14) ** 2
                rx = x * (1.0 - pull) + tx * pull + ou_x * damp_end * 0.4
                ry = y * (1.0 - pull) + ty * pull + ou_y * damp_end * 0.4
            else:
                rx, ry = x + ou_x * damp_end, y + ou_y * damp_end
            pts.append((int(round(rx)), int(round(ry))))
            if i == n_steps - 2:
                end_vx, end_vy = vx, vy
        pts[-1] = (int(tx), int(ty))
        cls._vel_x, cls._vel_y = end_vx, end_vy
        return pts

    @classmethod
    def smooth_move_v32(cls, tx: int, ty: int, duration: float, abort_check=None, carry_inertia: bool = True, allow_overshoot: bool = True) -> bool:
        if os.name != "nt":
            return False
        sx, sy = cls.get_cursor_pos()
        # [SAFETY LOCK 2] FailSafe goc tren-trai (0, 0)
        if FAILSAFE and is_failsafe_corner(sx, sy):
            cb = getattr(cls, "_on_safety_trip", None)
            if callable(cb):
                cb("panic_failsafe_corner_0_0")
            return False
        dist = math.hypot(tx - sx, ty - sy)
        if dist < 3.0:
            cls.set_cursor_pos(tx, ty)
            cls._vel_x = cls._vel_y = 0.0
            cls._last_move_ts = time.perf_counter()
            return True
        dur = max(0.055, min(0.48, float(duration)))
        now_t = time.perf_counter()
        init_vel = (0.0, 0.0)
        if carry_inertia and (now_t - cls._last_move_ts) < 0.45:
            decay = math.exp(-(now_t - cls._last_move_ts) / 0.16)
            init_vel = (cls._vel_x * decay, cls._vel_y * decay)
        pts = cls._generate_windmouse_path(sx, sy, tx, ty, wind=max(1.8, min(4.2, dist * 0.011)), duration=dur, init_vel=init_vel, allow_overshoot=allow_overshoot)
        dt_step = dur / float(max(1, len(pts)))
        t_hi = _begin_hi()
        try:
            t0, last_exp = time.perf_counter(), (sx, sy)
            for idx, (ix, iy) in enumerate(pts):
                if abort_check and abort_check():
                    return False
                # [SAFETY LOCK 2 & 3] Kiem tra goc (0,0) va Human Touch Interrupt > 25px
                if (idx & 1) == 0 or idx == len(pts) - 1:
                    cx, cy = cls.get_cursor_pos()
                    if FAILSAFE and is_failsafe_corner(cx, cy):
                        cb = getattr(cls, "_on_safety_trip", None)
                        if callable(cb):
                            cb("panic_failsafe_corner_0_0")
                        return False
                    if detect_human_touch_drift((cx, cy), last_exp, HUMAN_TOUCH_INTERRUPT_PX):
                        cb = getattr(cls, "_on_safety_trip", None)
                        if callable(cb):
                            cb("human_touch_interrupt_25px")
                        return False
                if (ix, iy) != last_exp:
                    cls.set_cursor_pos(ix, iy)
                    last_exp = (ix, iy)
                _prec_sleep(t0 + (idx + 1) * dt_step)
            cls.set_cursor_pos(tx, ty)
            cls._last_move_ts = time.perf_counter()
            return True
        finally:
            _end_hi(t_hi)

    @classmethod
    def execute_premove_v33(cls, move: chess.Move, roi: dict, flipped: bool, abort_check=None) -> bool:
        if os.name != "nt" or not move or roi.get("width", 0) < 120 or (abort_check and abort_check()):
            return False
        if not cls._mouse_lock.acquire(blocking=False):
            return False
        try:
            x1, y1 = cls.square_to_screen_xy(move.from_square, roi, flipped, jitter=0.07)
            x2, y2 = cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.07)
            # [SAFETY LOCK 4A] Chan cung ngoai Bounding Box ban co
            if not (is_point_in_board_bbox(x1, y1, roi) and is_point_in_board_bbox(x2, y2, roi)):
                cb = getattr(cls, "_on_safety_trip", None)
                if callable(cb):
                    cb("bbox_guard_premove_out_of_board")
                return False
            cx, cy = cls.get_cursor_pos()
            d1 = cls.estimate_fitts_duration(math.hypot(x1 - cx, y1 - cy), urgency=1.78, is_drag=False)
            if not cls.smooth_move_to(x1, y1, d1, abort_check, carry_inertia=True, allow_overshoot=False):
                return False
            d2 = cls.estimate_fitts_duration(math.hypot(x2 - x1, y2 - y1), urgency=1.80, is_drag=True)
            t_hi = _begin_hi()
            try:
                _prec_sleep(time.perf_counter() + cls._rng.uniform(0.010, 0.022))
                cls._send_mouse_input(0x0002)
                _prec_sleep(time.perf_counter() + cls._rng.uniform(0.010, 0.020))
                ok_drag = cls.smooth_move_to(x2, y2, d2, abort_check, carry_inertia=True, allow_overshoot=False)
                _prec_sleep(time.perf_counter() + cls._rng.uniform(0.012, 0.024))
                cls._send_mouse_input(0x0004)
                return bool(ok_drag)
            finally:
                _end_hi(t_hi)
        finally:
            cls._mouse_lock.release()

    auto_player_cls.estimate_fitts_duration = estimate_fitts_duration
    auto_player_cls.estimate_move_motor_sec = estimate_move_motor_sec
    auto_player_cls._generate_windmouse_path = _gen_ballistic
    auto_player_cls.smooth_move_to = smooth_move_v32
    auto_player_cls.execute_premove = execute_premove_v33
    auto_player_cls._v41_safety_installed = True


def ensure_phantom_icon_path() -> str:
    """Tim hoac tu dong tao file phantom_chess.ico cho Taskbar va cua so PyQt6."""
    meipass = getattr(sys, "_MEIPASS", "")
    candidates = [
        os.path.join(meipass, "phantom_chess.ico") if meipass else "",
        os.path.join(BASE_DIR, "phantom_chess.ico"),
        os.path.join(os.getcwd(), "phantom_chess.ico"),
    ]
    for p in candidates:
        if p and os.path.isfile(p):
            return p
    try:
        import generate_phantom_icon
        target = os.path.join(BASE_DIR, "phantom_chess.ico")
        return generate_phantom_icon.generate_phantom_ico(target)
    except Exception:
        return ""


def apply_phantom_app_icon(qt_app, *windows):
    """Gan AppUserModelID cua Windows + QIcon Phantom Chess cho Taskbar va moi cua so PyQt6."""
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PhantomChess.Assistant.v41")
        except Exception:
            pass
    try:
        from PyQt6.QtGui import QIcon
        ico_path = ensure_phantom_icon_path()
        if ico_path and os.path.isfile(ico_path):
            icon = QIcon(ico_path)
            if not icon.isNull():
                if qt_app is not None:
                    qt_app.setWindowIcon(icon)
                for w in windows:
                    if w is not None:
                        w.setWindowIcon(icon)
    except Exception:
        pass


def find_stockfish_universal(saved_path: str = "") -> str:
    """Uu tien tim chinh xac stockfish-windows-x86-64-universal.exe tren may local."""
    priority_names = (
        "stockfish-windows-x86-64-universal.exe",
        "stockfish-windows-x86-64-avx2.exe",
        "stockfish.exe",
    )
    if saved_path and os.path.isfile(saved_path):
        return saved_path

    search_roots = [
        BASE_DIR,
        os.getcwd(),
        os.path.join(BASE_DIR, "stockfish"),
        os.path.expanduser("~/Downloads"),
        os.path.expanduser("~/Desktop"),
    ]
    for root_d in search_roots:
        if not root_d or not os.path.isdir(root_d):
            continue
        for pname in priority_names:
            direct = os.path.join(root_d, pname)
            if os.path.isfile(direct):
                return direct
        for r, subs, files in os.walk(root_d):
            if r[len(root_d):].count(os.sep) > 3:
                del subs[:]
                continue
            for f in files:
                fl = f.lower()
                if "stockfish" in fl and "universal" in fl and fl.endswith(".exe"):
                    return os.path.join(r, f)
    return ""


def resolve_local_maia3_dir() -> str:
    """Tu dong tim thu muc cache goc chua checkpoint Maia3-79M / Maia3-23M offline."""
    def _has_ckpts(path_d: str) -> bool:
        if not os.path.isdir(path_d):
            return False
        for ext in ("*.pt", "*.pth", "*.safetensors", "*.ckpt"):
            if glob.glob(os.path.join(path_d, "**", ext), recursive=True):
                return True
        return False

    cache_roots = [
        os.path.join(BASE_DIR, "maia3_models"),
        os.path.join(os.getcwd(), "maia3_models"),
        BASE_DIR,
        os.getcwd(),
    ]
    for root in cache_roots:
        for sub in ("UofTCSSLab__Maia3-79M", "UofTCSSLab__Maia3-23M"):
            if _has_ckpts(os.path.join(root, sub)):
                return root
    for legacy in (
        os.path.join(BASE_DIR, "UofTCSSLab__Maia3-79M"),
        os.path.join(BASE_DIR, "UofTCSSLab__Maia3-23M"),
        os.path.expanduser("~/Downloads/UofTCSSLab__Maia3-79M"),
        os.path.expanduser("~/Downloads/UofTCSSLab__Maia3-23M"),
    ):
        if _has_ckpts(legacy):
            return os.path.dirname(legacy) if os.path.basename(legacy).startswith("UofTCSSLab__") else legacy
    return os.path.join(BASE_DIR, "maia3_models")


def resolve_local_maia3_23m_dir() -> str:
    """Giu tuong thich nguoc voi ten ham cu, tra ve thu muc cache Maia3 goc."""
    return resolve_local_maia3_dir()


def select_personal_move_for_chess_assistant(
    human_logic: HumanLogicEngine,
    board: chess.Board,
    sf_candidates: list,
    maia_logits: dict,
    maia_ev_white: float | None,
    opp_ep_loss: float,
    opp_move_sym: str,
    secs_left: float = 180.0,
    match_total_secs: float = 180.0,
    book_ucis: list = None,
    opp_think_s: float | None = None,
) -> HumanDecision | None:
    sign = 1.0 if board.turn == chess.WHITE else -1.0
    sf_eval_map = {}
    for c in sf_candidates:
        my_ev = float(c.eval_white) * sign
        my_mate = None if c.mate is None else int(c.mate * sign)
        sf_eval_map[c.move.uci()] = (my_ev, my_mate)

    return human_logic.choose_move(
        board=board,
        maia_logits=maia_logits,
        maia_ev_white=maia_ev_white,
        elo=2050,
        secs_left=secs_left,
        match_total_secs=match_total_secs,
        book_ucis=book_ucis or [],
        sf_eval_map=sf_eval_map,
        opp_ep_loss=opp_ep_loss,
        opp_move_sym=opp_move_sym,
        opp_think_s=opp_think_s,
    )


if __name__ == "__main__":
    print("=== KIEM TRA MOI TRUONG LOCAL ===")
    print("Stockfish Universal :", find_stockfish_universal() or "[CHUA TIM THAY]")
    print("Maia3 Models Folder :", resolve_local_maia3_dir())
    print("Phantom Icon        :", ensure_phantom_icon_path() or "[CHUA CO]")
