# -*- coding: utf-8 -*-
"""
local_upgrade_bridge.py — Module nâng cấp thả thẳng vào cạnh chess_assistant.py
Tự động nhận diện:
  • stockfish-windows-x86-64-universal.exe (Stockfish Universal local)
  • UofTCSSLab__Maia3-23M (Maia-3 23M checkpoint offline)
  • Kích hoạt chế độ HUMILIATE + Blunder Double-Take Hover + Bảng Sỉ Nhục trong PyQt6 Overlay.

HƯỚNG DẪN TÍCH HỢP NHANH VÀO chess_assistant.py (Chỉ cần 3 dòng):
  1. Đặt file này + human_logic.py (v3.0) cùng thư mục với chess_assistant.py
  2. Trong chess_assistant.py, sửa ELO_PRESETS = ["HUMILIATE", "HUMAN", "BOT"]
  3. Gọi apply_local_upgrades(...) ở đầu file hoặc dùng trực tiếp lớp LocalHybridBrain bên dưới!
"""

import os
import sys
import glob
import time
import ctypes
import random
import subprocess
from ctypes import wintypes
import chess
import chess.engine
from human_logic import HumanLogicEngine, HumanDecision

BASE_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))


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
        time.sleep(random.uniform(0.008, 0.018))
        _send_key_event(vk=0, scan=code_unit, flags=0x0006)  # KEYEVENTF_UNICODE | KEYEVENTF_KEYUP


def _send_vk_enter():
    _send_key_event(vk=0x0D, scan=0, flags=0)  # VK_RETURN down
    time.sleep(random.uniform(0.025, 0.055))
    _send_key_event(vk=0x0D, scan=0, flags=0x0002)  # KEYEVENTF_KEYUP


def type_human_text_and_enter(text: str, abort_check=None) -> bool:
    """Go tung ky tu bang Win32 SendInput voi nhip tay nguoi that roi nhan Enter."""
    if os.name != "nt" or not text:
        return False
    for ch in text:
        if abort_check and abort_check():
            return False
        _send_unicode_char(ch)
        if ch in (" ", ".", ",", "!", "?"):
            time.sleep(random.uniform(0.045, 0.115))
        else:
            time.sleep(random.uniform(0.024, 0.068))
        if random.random() < 0.06:
            time.sleep(random.uniform(0.07, 0.16))
    if abort_check and abort_check():
        return False
    time.sleep(random.uniform(0.08, 0.17))
    _send_vk_enter()
    return True


def _find_chat_box_via_uia(board_roi: dict, hwnd: int = 0) -> tuple[int, int, str] | None:
    """Tim chinh xac o nhap chat (ControlType.Edit) cua Chess.com / Lichess qua Windows UIA."""
    if os.name != "nt":
        return None
    if not hwnd:
        hwnd = int(ctypes.windll.user32.GetForegroundWindow() or 0)
    if not hwnd:
        return None
    bl = int(board_roi.get("left", 0))
    bt = int(board_roi.get("top", 0))
    bw = int(board_roi.get("width", 0))
    bh = int(board_roi.get("height", 0))
    ps_script = (
        "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes; "
        f"$el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]{hwnd}); "
        "if ($el) { "
        "$wr = $el.Current.BoundingRectangle; "
        "$cond = New-Object System.Windows.Automation.PropertyCondition("
        "[System.Windows.Automation.AutomationElement]::ControlTypeProperty, "
        "[System.Windows.Automation.ControlType]::Edit); "
        "$edits = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond); "
        "foreach ($e in $edits) { "
        "if ($e.Current.IsOffscreen) { continue } "
        "$r = $e.Current.BoundingRectangle; "
        "if ($r.Width -lt 100 -or $r.Height -lt 18 -or $r.Height -gt 95) { continue } "
        "if ($r.Top -le ($wr.Top + 100)) { continue } "
        "$cx = [int]($r.Left + $r.Width / 2); "
        "$cy = [int]($r.Top + $r.Height / 2); "
        "$nm = (($e.Current.Name + ' ' + $e.Current.HelpText + ' ' + $e.Current.AutomationId) -replace '[\\r\\n]+',' '); "
        "Write-Output \"$cx|$cy|$([int]$r.Width)|$([int]$r.Height)|$nm\" "
        "} }"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=1.6,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            errors="ignore",
        )
    except Exception:
        return None

    best_score = -1.0
    best_pt = None
    chat_kws = ("chat", "message", "send", "nice", "say", "write", "type", "comment", "nhắn", "trò chuyện")
    for line in (out or "").splitlines():
        parts = line.strip().split("|", 4)
        if len(parts) < 5:
            continue
        try:
            cx, cy, ew, eh = int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3])
        except ValueError:
            continue
        meta = parts[4].lower()
        # Bo qua neu nam ben trong ban co
        if bw > 0 and bh > 0 and (bl <= cx <= bl + bw) and (bt <= cy <= bt + bh):
            continue
        # Bo qua thanh dia chi hoac thanh tim kiem top header
        if bw > 0 and cy < bt + int(bh * 0.28):
            continue
        score = 1.0
        if any(k in meta for k in chat_kws):
            score += 10.0
        if ew >= 140 and eh <= 56:
            score += 2.0
        if bh > 0 and cy >= bt + int(bh * 0.55):
            score += 1.5
        if score > best_score:
            best_score = score
            best_pt = (cx, cy, "UIA")
    return best_pt


def _find_chat_box_via_cv2(board_roi: dict) -> tuple[int, int, str] | None:
    """Fallback bang OpenCV quet khung Sidebar Phai (Chess.com), Trai (Lichess) & Duoi tim o input ngang."""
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
        # Sidebar phai (Chess.com)
        {
            "left": bl + bw + 6,
            "top": bt + int(bh * 0.42),
            "width": max(0, min(460, sw - (bl + bw + 6))),
            "height": max(0, min(sh - (bt + int(bh * 0.42)), int(bh * 0.65) + 90)),
        },
        # Sidebar trai (Lichess)
        {
            "left": max(0, bl - 440),
            "top": bt + int(bh * 0.35),
            "width": max(0, min(432, bl)),
            "height": max(0, min(sh - (bt + int(bh * 0.35)), int(bh * 0.70) + 70)),
        },
    ]

    best_score = -1.0
    best_pt = None
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 3))
    try:
        with mss.mss() as sct:
            for reg in candidates:
                if reg["width"] < 150 or reg["height"] < 80:
                    continue
                raw = np.array(sct.grab(reg))
                if raw.size == 0:
                    continue
                gray = cv2.cvtColor(raw, cv2.COLOR_BGRA2GRAY)
                edges = cv2.Canny(gray, 25, 90)
                closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel)
                cnts, _ = cv2.findContours(closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
                for c in cnts:
                    x, y, w, h = cv2.boundingRect(c)
                    if not (120 <= w <= int(reg["width"] * 0.96) and 22 <= h <= 54):
                        continue
                    aspect = w / float(max(1, h))
                    if aspect < 3.2:
                        continue
                    patch = gray[y + 3 : y + h - 3, x + 6 : x + w - 6]
                    if patch.size == 0:
                        continue
                    std_val = float(np.std(patch))
                    if std_val > 24.0:
                        continue
                    # O chat thuong nam o phia duoi panel & co do rong hop ly
                    y_norm = (y + h * 0.5) / float(reg["height"])
                    sc = y_norm * 4.0 + min(3.0, w / 120.0) - std_val * 0.05
                    if sc > best_score:
                        best_score = sc
                        best_pt = (reg["left"] + x + w // 2, reg["top"] + y + h // 2, "CV2")
    except Exception:
        return None
    return best_pt


def find_chat_input_box(board_roi: dict, hwnd: int = 0) -> tuple[int, int, str] | None:
    """Tu dong tim o chat tren man hinh: Uu tien Windows UIA, fallback sang OpenCV."""
    pt = _find_chat_box_via_uia(board_roi, hwnd=hwnd)
    if pt is not None:
        return pt
    return _find_chat_box_via_cv2(board_roi)


def send_human_chat_taunt(
    auto_player_cls,
    text: str,
    board_roi: dict,
    is_context_ok=None,
    cached_box: tuple | None = None,
    abort_check=None,
) -> tuple[bool, tuple | None, str]:
    """
    Click vao o chat tu nhan dien -> go cau tieng Anh Gen-Z theo nhip nguoi -> bam Enter.
    Tra ve (ok, detected_box, log_msg).
    """
    msg = (text or "").strip()
    if os.name != "nt" or not msg:
        return False, cached_box, ""
    if is_context_ok and not is_context_ok():
        return False, cached_box, "Bo qua chat (khong o cua so co vua)"

    box = cached_box or find_chat_input_box(board_roi)
    if not box:
        return False, None, "Chua tim thay o chat tren man hinh"

    cx, cy, method = int(box[0]), int(box[1]), str(box[2])
    acquired = auto_player_cls._mouse_lock.acquire(timeout=1.2)
    if not acquired:
        return False, box, "Chuot dang ban, bo qua luot chat"
    try:
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, box, "Huy chat vi da doi cua so"
        tx = cx + random.randint(-18, 18)
        ty = cy + random.randint(-4, 4)
        auto_player_cls.smooth_move_to(tx, ty, random.uniform(0.22, 0.38), abort_check)
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, box, "Huy chat truoc khi click"
        auto_player_cls.mouse_click_at(tx, ty, hold_sec=random.uniform(0.05, 0.085))
        time.sleep(random.uniform(0.12, 0.24))
        if (abort_check and abort_check()) or (is_context_ok and not is_context_ok()):
            return False, box, "Huy chat truoc khi go phim"
        ok = type_human_text_and_enter(msg, abort_check=abort_check)
        if ok and board_roi.get("width", 0) >= 160:
            # Re nhe chuot ve gan mep ban co cho tu nhien
            bx = int(board_roi["left"] + board_roi["width"] * random.uniform(0.65, 0.92))
            by = int(board_roi["top"] + board_roi["height"] * random.uniform(0.35, 0.75))
            auto_player_cls.smooth_move_to(bx, by, random.uniform(0.18, 0.32), abort_check)
        return ok, box, (f"Da chat ({method}): \"{msg}\"" if ok else "Bi huy khi dang go")
    finally:
        auto_player_cls._mouse_lock.release()


def find_stockfish_universal(saved_path: str = "") -> str:
    """Uu tien tim chinh xac stockfish-windows-x86-64-universal.exe tren may local."""
    priority_names = (
        "stockfish-windows-x86-64-universal.exe",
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


def resolve_local_maia3_23m_dir() -> str:
    """Tu dong tim thu muc checkpoint UofTCSSLab__Maia3-23M offline (khong can tai lai tu mang)."""
    candidates = [
        os.path.join(BASE_DIR, "UofTCSSLab__Maia3-23M"),
        os.path.join(BASE_DIR, "maia3_models", "UofTCSSLab__Maia3-23M"),
        os.path.join(BASE_DIR, "maia3_models"),
        os.path.join(os.getcwd(), "UofTCSSLab__Maia3-23M"),
        os.path.expanduser("~/Downloads/UofTCSSLab__Maia3-23M"),
    ]
    for c in candidates:
        if os.path.isdir(c):
            ckpts = glob.glob(os.path.join(c, "**", "*.pt"), recursive=True) + \
                    glob.glob(os.path.join(c, "**", "*.pth"), recursive=True) + \
                    glob.glob(os.path.join(c, "**", "*.safetensors"), recursive=True) + \
                    glob.glob(os.path.join(c, "**", "*.ckpt"), recursive=True)
            if ckpts:
                return c
    return os.path.join(BASE_DIR, "maia3_models")


def execute_blunder_double_take_hover(auto_player_cls, move: chess.Move, roi: dict, flipped: bool, abort_check=None):
    """
    Gia lap cu chi con nguoi khi thay doi thu treo quan (Blunder Double-Take):
    Re chuot luong lu qua o quan dich dang treo -> dung lai 0.35s kiem tra -> roi moi cam quan an!
    """
    if not move or roi.get("width", 0) < 120:
        return
    if not auto_player_cls._mouse_lock.acquire(blocking=False):
        return
    try:
        tx, ty = auto_player_cls.square_to_screen_xy(move.to_square, roi, flipped, jitter=0.20)
        auto_player_cls.smooth_move_to(tx, ty, random.uniform(0.24, 0.42), abort_check)
        time.sleep(random.uniform(0.28, 0.52))
    finally:
        auto_player_cls._mouse_lock.release()


def select_humiliate_move_for_chess_assistant(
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
    humiliation_level: str = "humiliate",
) -> HumanDecision | None:
    """
    Goi truc tiep tu ChessBrain.analyze() trong chess_assistant.py:
    Truyen Stockfish MultiPV + Maia3-23M logits + Muc sai lam doi thu vao HumanLogicEngine v3.0.
    """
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
        elo=2300,
        secs_left=secs_left,
        match_total_secs=match_total_secs,
        book_ucis=book_ucis or [],
        sf_eval_map=sf_eval_map,
        opp_ep_loss=opp_ep_loss,
        opp_move_sym=opp_move_sym,
        humiliation_level=humiliation_level,
    )


if __name__ == "__main__":
    print("=== KIEM TRA MOI TRUONG LOCAL ===")
    print("Stockfish Universal :", find_stockfish_universal() or "[CHUA TIM THAY]")
    print("Maia3-23M Folder    :", resolve_local_maia3_23m_dir())
