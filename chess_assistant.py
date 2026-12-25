# [PHANTOM_V41_BRAIN_SOUL_ARM_APPLIED]
import sys, os, json, html, time, math, random, ctypes, shutil, sqlite3, subprocess, threading, traceback
# Chống xung đột OpenMP DLL giữa PyTorch, OpenCV và PyQt6 trên Windows
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")

# --- AUTO-ENABLE SITE-PACKAGES & VENV (CHỈ NẠP ĐÚNG PHIÊN BẢN PYTHON HIỆN TẠI) ---
try:
    import site, glob as _glob
    if getattr(sys.flags, "no_site", 0):
        site.main()
    _py_tag = f"Python{sys.version_info.major}{sys.version_info.minor}"
    _py_dot = f"{sys.version_info.major}.{sys.version_info.minor}"
    _base_d = os.path.dirname(os.path.abspath(sys.argv[0]))
    _exe_d = os.path.dirname(os.path.abspath(sys.executable))
    _local_app = os.environ.get("LOCALAPPDATA", "")
    _roam_app = os.environ.get("APPDATA", "")
    _sp_cands = [
        os.path.join(_base_d, ".venv", "Lib", "site-packages"),
        os.path.join(_base_d, "venv", "Lib", "site-packages"),
        os.path.join(_exe_d, "Lib", "site-packages"),
        os.path.join(os.path.dirname(_exe_d), "Lib", "site-packages"),
    ]
    if _local_app:
        for _p_core in _glob.glob(os.path.join(_local_app, "Python", f"pythoncore-{_py_dot}*", "Lib", "site-packages")):
            _sp_cands.append(_p_core)
        _sp_cands.append(os.path.join(_local_app, "Programs", "Python", _py_tag, "Lib", "site-packages"))
    if _roam_app:
        _sp_cands.append(os.path.join(_roam_app, "Python", _py_tag, "site-packages"))
    for _sp in _sp_cands:
        if os.path.isdir(_sp) and _sp not in sys.path:
            site.addsitedir(_sp)
except Exception:
    pass
# ---------------------------------------------------------------------------------
from ctypes import wintypes
from datetime import datetime
from collections import deque, OrderedDict

import numpy as np
import cv2
import mss
import chess
import chess.engine
from human_logic import (
    HumanLogicEngine,
    BulletPredictionPlanner,
    PERSONAL_OPENING_BOOK,
    PersonalPGNProfiler,
    normalize_fen_key,
    detect_cognitive_phase,
    classify_mistake_motif,
    ebbinghaus_retention,
    update_stability_on_rehit,
    select_worst_mistakes,
)
try:
    import local_upgrade_bridge as _phantom_bridge
except Exception:
    _phantom_bridge = None
try:
    import shiro_nim_client as _shiro_nim
except Exception:
    _shiro_nim = None
try:
    import shiro_facets_plan as _shiro_fp
except Exception:
    _shiro_fp = None
try:
    import shiro_lichess_gate as _lichess_gate
except Exception:
    _lichess_gate = None
try:
    import shiro_avatar_director as _shiro_avatar
except Exception:
    _shiro_avatar = None
try:
    import fair_play_monitor as _fair_play
except Exception:
    _fair_play = None
import webbrowser
from PyQt6.QtWidgets import QApplication, QWidget, QPushButton, QLabel, QHBoxLayout, QVBoxLayout, QPlainTextEdit, QTextBrowser, QLineEdit, QComboBox, QTabWidget, QSlider, QFileDialog, QProgressBar, QFrame, QGridLayout, QScrollArea, QSplitter, QSizeGrip
from PyQt6.QtCore import Qt, QRect, QRectF, QPoint, QPointF, QSize, QTimer, pyqtSignal, QObject
from PyQt6.QtGui import QPainter, QColor, QPen, QFont, QPolygonF, QRegion, QPainterPath, QMovie, QPixmap, QLinearGradient, QBrush

# ==============================================================================
# 1. CẤU HÌNH & TIỆN ÍCH HỆ THỐNG
# ==============================================================================
BOARD_SIZE_PX = 512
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
CONFIG_FILE = os.path.join(BASE_DIR, "chess_overlay_config.json")
START_STATE = (chess.BB_RANK_1 | chess.BB_RANK_2, chess.BB_RANK_7 | chess.BB_RANK_8)
CENTER_SQUARES = {chess.D4, chess.E4, chess.D5, chess.E5}
EXTENDED_CENTER = CENTER_SQUARES | {
    chess.C3, chess.D3, chess.E3, chess.F3, chess.C4, chess.F4,
    chess.C5, chess.F5, chess.C6, chess.D6, chess.E6, chess.F6,
}
PIECE_NAMES_VI = {
    chess.PAWN: "Tốt", chess.KNIGHT: "Mã", chess.BISHOP: "Tượng",
    chess.ROOK: "Xe", chess.QUEEN: "Hậu", chess.KING: "Vua",
}
PIECE_VALUES = {
    chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
    chess.ROOK: 500, chess.QUEEN: 950, chess.KING: 20000,
}
ELO_PRESETS = ["PERSONAL", "BOT"]

_popcount = int.bit_count
_board_state = lambda b: (b.occupied_co[chess.WHITE], b.occupied_co[chess.BLACK])
_mismatch = lambda a, b: ((a[0] ^ b[0]) | (a[1] ^ b[1])).bit_count()


import tempfile

def cleanup_orphaned_mei_temp():
    """Tu dong xoa cac thu muc tam _MEIxxxxxx cu bi sot lai trong %TEMP% do tat nong .exe."""
    if not getattr(sys, "frozen", False):
        return
    cur_mei = getattr(sys, "_MEIPASS", "")
    tmp_dir = tempfile.gettempdir()
    now = time.time()
    try:
        for item in os.listdir(tmp_dir):
            if item.startswith("_MEI"):
                full_p = os.path.join(tmp_dir, item)
                if os.path.isdir(full_p) and os.path.abspath(full_p) != os.path.abspath(cur_mei):
                    # Xoa cac thu muc _MEI cu hon 10 phut (khong dang duoc su dung)
                    if (now - os.path.getmtime(full_p)) > 600:
                        shutil.rmtree(full_p, ignore_errors=True)
    except Exception:
        pass


def load_config() -> dict:
    cfg = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    cfg = loaded
        except Exception:
            pass
    cfg.setdefault("chat_language", "en")
    cfg.setdefault("voice_enabled", False)
    cfg.setdefault("sfx_blip", False)
    cfg.setdefault("llm_provider", "local")
    cfg.setdefault("local_llm_url", "http://127.0.0.1:11434")
    cfg.setdefault("local_llm_model", "qwen3.5:4b")
    cfg.setdefault("sketch_arrows_enabled", True)
    cfg.setdefault("idle_chatter_enabled", True)
    cfg.setdefault("lichess_gate_enabled", False)
    cfg.setdefault("lichess_bot_token", "")
    cfg.setdefault("lichess_auto_matchmaking", False)
    cfg.setdefault("lichess_time_control", "3+2")
    return cfg


def save_config(data: dict):
    try:
        cfg = load_config()
        cfg.update(data)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2, ensure_ascii=False)
    except Exception:
        pass


def find_stockfish(saved_path: str = "") -> str:
    if _phantom_bridge is not None:
        _sf_uni = _phantom_bridge.find_stockfish_universal(saved_path)
        if _sf_uni:
            return _sf_uni
    if saved_path and os.path.exists(saved_path):
        return saved_path
    if exe := shutil.which("stockfish"):
        return exe
    dirs = [BASE_DIR, os.getcwd(), os.path.expanduser("~/Downloads"), os.path.expanduser("~/Desktop")]
    if hasattr(sys, "_MEIPASS"):
        dirs.insert(0, sys._MEIPASS)
    seen = set()
    for base in dirs:
        if not base or not os.path.isdir(base) or base in seen:
            continue
        seen.add(base)
        try:
            for root, sub, files in os.walk(base):
                if root[len(base):].count(os.sep) > 3:
                    del sub[:]
                    continue
                for f in files:
                    low = f.lower()
                    if "stockfish" in low and (low.endswith(".exe") or "." not in low):
                        return os.path.join(root, f)
        except Exception:
            pass
    return ""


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


def is_left_mouse_down() -> bool:
    return bool(ctypes.windll.user32.GetAsyncKeyState(0x01) & 0x8000) if os.name == "nt" else False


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


def format_move_vi(board: chess.Board, move: chess.Move) -> str:
    if not move or move not in board.legal_moves:
        return ""
    p = board.piece_at(move.from_square)
    return f"{PIECE_NAMES_VI.get(p.piece_type, '') if p else ''} {chess.square_name(move.from_square)}→{chess.square_name(move.to_square)} ({board.san(move)})"


def build_side_by_side_ascii(obs_state: tuple, board: chess.Board, flipped: bool) -> str:
    w_bb, b_bb = obs_state or (0, 0)
    lines = ["  CAMERA NHÌN THẤY       BÀN CỜ NỘI BỘ (FEN)", "  -----------------     -------------------"]
    for r in range(8):
        vis_row, int_row = [], []
        rk = (r + 1) if flipped else (8 - r)
        for c in range(8):
            sq = chess.square(7 - c if flipped else c, r if flipped else 7 - r)
            bb = chess.BB_SQUARES[sq]
            vis_row.append("W" if (w_bb & bb) else ("b" if (b_bb & bb) else "."))
            p = board.piece_at(sq)
            int_row.append(p.symbol() if p else ".")
        lines.append(f"{rk} {' '.join(vis_row)}   |   {rk} {' '.join(int_row)}")
    f_str = "h g f e d c b a" if flipped else "a b c d e f g h"
    lines.append(f"  {f_str}       {f_str}")
    return "\n".join(lines)


class BrowserChessDetector:
    """
    Chỉ cho phép hiển thị Tool khi trình duyệt đang mở chess.com, lichess,
    hoặc bất kỳ trang web nào có chữ 'chess' trong Tiêu đề / URL.
    """
    ALLOWED_KEYWORDS = ("chess.com", "lichess.org", "lichess", "chess")
    BROWSER_EXES = {
        "chrome.exe", "msedge.exe", "brave.exe", "firefox.exe",
        "opera.exe", "coccoc.exe", "vivaldi.exe", "arc.exe",
        "waterfox.exe", "librewolf.exe", "zen.exe", "whale.exe"
    }
    NON_CHESS_FAST_SKIP = (
        "youtube", "facebook", "messenger", "zalo", "tiktok", "instagram",
        "netflix", "gmail", "google search", "chatgpt", "claude", "github",
        "visual studio", "word", "excel", "powerpoint", "discord", "spotify"
    )

    def __init__(self):
        self._my_pid = os.getpid()
        self._last_state = True
        self._last_valid_ts = 0.0
        self._url_cache = {}
        self._pending_keys = set()
        self._lock = threading.Lock()
        self._uia_queue = deque(maxlen=8)
        self._uia_event = threading.Event()
        threading.Thread(target=self._uia_worker_loop, daemon=True).start()

    @staticmethod
    def _matches_chess_text(text: str) -> bool:
        if not text:
            return False
        low = text.lower()
        return any(k in low for k in BrowserChessDetector.ALLOWED_KEYWORDS)

    @staticmethod
    def _get_window_title(hwnd: int) -> str:
        if not hwnd or os.name != "nt":
            return ""
        length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value or ""

    @staticmethod
    def _get_process_info(hwnd: int) -> tuple:
        if not hwnd or os.name != "nt":
            return 0, ""
        pid = wintypes.DWORD(0)
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        pid_val = int(pid.value)
        if pid_val <= 0:
            return 0, ""
        h_proc = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid_val)
        if not h_proc:
            return pid_val, ""
        try:
            buf = ctypes.create_unicode_buffer(512)
            size = wintypes.DWORD(512)
            if ctypes.windll.kernel32.QueryFullProcessImageNameW(h_proc, 0, buf, ctypes.byref(size)):
                return pid_val, os.path.basename(buf.value).lower()
        finally:
            ctypes.windll.kernel32.CloseHandle(h_proc)
        return pid_val, ""

    def _uia_worker_loop(self):
        while True:
            self._uia_event.wait(timeout=1.0)
            self._uia_event.clear()
            while self._uia_queue:
                try:
                    hwnd, title = self._uia_queue.popleft()
                except IndexError:
                    break
                key = (hwnd, title)
                url_str = self._read_browser_url_via_uia(hwnd)
                is_match = self._matches_chess_text(url_str)
                with self._lock:
                    self._url_cache[key] = is_match
                    self._pending_keys.discard(key)
                    if len(self._url_cache) > 120:
                        self._url_cache.clear()

    @staticmethod
    def _read_browser_url_via_uia(hwnd: int) -> str:
        if os.name != "nt" or not hwnd:
            return ""
        ps_script = (
            f"Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes; "
            f"$el = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]{int(hwnd)}); "
            f"if ($el) {{ "
            f"$cond = New-Object System.Windows.Automation.PropertyCondition("
            f"[System.Windows.Automation.AutomationElement]::ControlTypeProperty, "
            f"[System.Windows.Automation.ControlType]::Edit); "
            f"$edits = $el.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond); "
            f"foreach ($e in $edits) {{ "
            f"$vp = $null; "
            f"if ($e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) {{ "
            f"$v = $vp.Current.Value; "
            f"if ($v -and ($v -match 'chess|lichess|http|www|\\.')) {{ Write-Output $v; break }} "
            f"}} }} }}"
        )
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script],
                creationflags=flags, timeout=1.2, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="ignore"
            )
            return (out or "").strip()
        except Exception:
            return ""

    def is_chess_context_active(self) -> bool:
        if os.name != "nt":
            return True
        now = time.perf_counter()
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return self._last_state if (now - self._last_valid_ts) < 0.35 else False

        pid, exe_name = self._get_process_info(hwnd)
        if pid == self._my_pid:
            self._last_valid_ts = now
            return self._last_state

        title = self._get_window_title(hwnd).strip()
        title_low = title.lower()

        if self._matches_chess_text(title_low):
            self._last_state = True
            self._last_valid_ts = now
            return True

        if exe_name in self.BROWSER_EXES and title_low:
            if not any(skip in title_low for skip in self.NON_CHESS_FAST_SKIP):
                key = (hwnd, title)
                with self._lock:
                    if key in self._url_cache:
                        res = self._url_cache[key]
                        self._last_state = res
                        self._last_valid_ts = now
                        return res
                    if key not in self._pending_keys:
                        self._pending_keys.add(key)
                        self._uia_queue.append(key)
                        self._uia_event.set()

        self._last_state = False
        self._last_valid_ts = now
        return False


class AdaptiveMemory:
    """Bo nho tu hoc sieu nhe (1 file SQLite memory.db < 250KB, WAL + Auto-Migration user_version=5)."""
    SCHEMA_VERSION = 5

    def __init__(self, db_path: str = None):
        self.db_path = db_path or os.path.join(BASE_DIR, "memory.db")
        self._lock = threading.Lock()
        self.conn = None
        try:
            self.conn = sqlite3.connect(self.db_path, timeout=5.0, check_same_thread=False)
            self.conn.execute("PRAGMA busy_timeout=5000;")
            with self._lock:
                self.migrate_schema()
        except Exception:
            self.conn = None

    @staticmethod
    def _ensure_column(cursor, table: str, column: str, col_ddl: str) -> bool:
        """Chay ALTER TABLE idempotent neu cot chua ton tai."""
        existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})").fetchall()}
        if column not in existing:
            cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl}")
            return True
        return False

    def migrate_schema(self) -> int:
        """
        [ZERO-REGRESSION GUARDRAIL 1] Auto-migration theo PRAGMA user_version (WAL mode).
        Tu dong sao luu nhe memory.db.bak truoc khi nang cap schema cu -> moi, KHONG mat du lieu.
        """
        if not self.conn:
            return 0
        c = self.conn.cursor()
        c.execute("PRAGMA journal_mode=WAL;")
        cur_ver = int(c.execute("PRAGMA user_version;").fetchone()[0] or 0)
        has_existing_tables = bool(
            c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' LIMIT 1").fetchone()
        )
        if has_existing_tables and cur_ver < self.SCHEMA_VERSION and os.path.exists(self.db_path):
            try:
                self.conn.commit()
                shutil.copy2(self.db_path, f"{self.db_path}.bak")
            except Exception:
                pass
        c.execute(
            "CREATE TABLE IF NOT EXISTS opening_stats ("
            "fen_key TEXT, move_uci TEXT, plays INTEGER DEFAULT 0, "
            "wins INTEGER DEFAULT 0, draws INTEGER DEFAULT 0, losses INTEGER DEFAULT 0, "
            "avg_eval REAL DEFAULT 0.0, last_ts REAL DEFAULT 0.0, "
            "PRIMARY KEY (fen_key, move_uci))"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS game_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, side TEXT, result TEXT, "
            "moves_cnt INTEGER, my_acc REAL, opp_acc REAL, note TEXT)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS vision_themes ("
            "theme_key TEXT PRIMARY KEY, occ_thresh REAL, color_thresh REAL, "
            "white_ref REAL, black_ref REAL, bg0 TEXT, bg1 TEXT, last_ts REAL)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS learned_games ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, side TEXT, result TEXT, "
            "moves_cnt INTEGER, real_acc REAL, pgn TEXT, style_json TEXT)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS personal_style_state ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "games_learned INTEGER DEFAULT 0, moves_learned INTEGER DEFAULT 0, "
            "forward_cnt INTEGER DEFAULT 0, check_cnt INTEGER DEFAULT 0, "
            "capture_cnt INTEGER DEFAULT 0, sac_cnt INTEGER DEFAULT 0, "
            "castle_cnt INTEGER DEFAULT 0, flank_pawn_cnt INTEGER DEFAULT 0, "
            "knight_cnt INTEGER DEFAULT 0, bishop_cnt INTEGER DEFAULT 0, "
            "q_trade_opps INTEGER DEFAULT 0, q_trade_taken INTEGER DEFAULT 0, "
            "sum_acc REAL DEFAULT 0.0, updated_ts REAL DEFAULT 0.0)"
        )
        # [BRAIN v4.1] Bo nho sai lam co Ebbinghaus forgetting curve (LRU ~500 ban ghi)
        c.execute(
            "CREATE TABLE IF NOT EXISTS mistake_memory ("
            "fen_key TEXT PRIMARY KEY, "
            "phase TEXT DEFAULT 'middlegame', "
            "bad_move TEXT, "
            "human_fix_move TEXT, "
            "motif_tag TEXT, "
            "ep_loss REAL DEFAULT 0.0, "
            "hit_count INTEGER DEFAULT 1, "
            "stability REAL DEFAULT 6.0, "
            "last_seen_game_id INTEGER DEFAULT 0, "
            "last_ts REAL DEFAULT 0.0)"
        )
        self._ensure_column(c, "mistake_memory", "hit_count", "INTEGER DEFAULT 1")
        self._ensure_column(c, "mistake_memory", "stability", "REAL DEFAULT 6.0")
        self._ensure_column(c, "mistake_memory", "last_seen_game_id", "INTEGER DEFAULT 0")
        # [BRAIN v4.1] Thong ke sai lam theo giai doan van co
        c.execute(
            "CREATE TABLE IF NOT EXISTS phase_feedback ("
            "phase TEXT PRIMARY KEY, "
            "plays INTEGER DEFAULT 0, "
            "mistakes INTEGER DEFAULT 0, "
            "sum_ep_loss REAL DEFAULT 0.0, "
            "last_ts REAL DEFAULT 0.0)"
        )
        # [SOUL v4.1] Trang thai tam ly ben vung xuyen van
        c.execute(
            "CREATE TABLE IF NOT EXISTS mood_state ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "tilt REAL DEFAULT 0.0, "
            "confidence REAL DEFAULT 4.5, "
            "fatigue REAL DEFAULT 0.0, "
            "win_streak INTEGER DEFAULT 0, "
            "games_in_session INTEGER DEFAULT 0, "
            "last_played_at REAL DEFAULT 0.0, "
            "recent_accs_json TEXT DEFAULT '[]', "
            "bark_cooldowns_json TEXT DEFAULT '{}')"
        )
        # [LINK 1 v4.2] Ho so diem yeu chien thuat & khai cuoc cua nguoi choi
        c.execute(
            "CREATE TABLE IF NOT EXISTS opponent_weakness_profile ("
            "motif TEXT PRIMARY KEY, "
            "hit_count INTEGER DEFAULT 0, "
            "last_opening TEXT DEFAULT '', "
            "last_game_id INTEGER DEFAULT 0, "
            "last_ts REAL DEFAULT 0.0)"
        )
        # [LINK 2 v4.2] Trong so thich nghi cho 4 bai tu Gambit
        c.execute(
            "CREATE TABLE IF NOT EXISTS gambit_branch_stats ("
            "branch_key TEXT PRIMARY KEY, "
            "wins INTEGER DEFAULT 0, "
            "draws INTEGER DEFAULT 0, "
            "losses INTEGER DEFAULT 0, "
            "consecutive_heavy_losses INTEGER DEFAULT 0, "
            "weight_mult REAL DEFAULT 1.0, "
            "is_pouting INTEGER DEFAULT 0, "
            "last_loss_game_id INTEGER DEFAULT 0, "
            "last_updated_game_id INTEGER DEFAULT 0, "
            "last_ts REAL DEFAULT 0.0)"
        )
        # [NEURAL v4.4] Vi mach Than kinh Lai 24 No-ron (Liquid-Spiking) + Offline Sleep Consolidation
        c.execute(
            "CREATE TABLE IF NOT EXISTS neural_state ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), "
            "state_json TEXT DEFAULT '{}', "
            "updated_ts REAL DEFAULT 0.0)"
        )
        # [BOND & MEMORY v5] Tri nho dai han + Weakness & Grudge Puzzles (LRU 120, Ebbinghaus)
        _sfp_mod = globals().get("_shiro_fp")
        if _sfp_mod is not None and hasattr(_sfp_mod, "ensure_relational_schema_v5"):
            _sfp_mod.ensure_relational_schema_v5(c)
        elif _sfp_mod is not None and hasattr(_sfp_mod, "ensure_relational_schema_v4"):
            _sfp_mod.ensure_relational_schema_v4(c)
            self._ensure_column(c, "player_relationships", "weakness_profile_json", "TEXT DEFAULT '{}'")
        else:
            c.execute(
                "CREATE TABLE IF NOT EXISTS player_relationships ("
                "opponent_id TEXT PRIMARY KEY, games_played INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, "
                "losses INTEGER DEFAULT 0, draws INTEGER DEFAULT 0, streak INTEGER DEFAULT 0, "
                "affinity REAL DEFAULT 0.0, respect REAL DEFAULT 25.0, known_habits_json TEXT DEFAULT '[]', "
                "opening_counts_json TEXT DEFAULT '{}', queen_trade_opps INTEGER DEFAULT 0, "
                "queen_trade_taken INTEGER DEFAULT 0, blunder_phases_json TEXT DEFAULT '{}', "
                "gambit_history_json TEXT DEFAULT '{}', weakness_profile_json TEXT DEFAULT '{}', "
                "updated_ts REAL DEFAULT 0.0)"
            )
            self._ensure_column(c, "player_relationships", "weakness_profile_json", "TEXT DEFAULT '{}'")
            c.execute(
                "CREATE TABLE IF NOT EXISTS episodic_memories ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, opponent_id TEXT DEFAULT 'local_player', "
                "opening_tag TEXT DEFAULT '', gambit_tag TEXT DEFAULT '', event_type TEXT DEFAULT 'game_end', "
                "summary_en TEXT DEFAULT '', salience_score REAL DEFAULT 1.0, created_at REAL DEFAULT 0.0, "
                "last_recalled_at REAL DEFAULT 0.0, last_recalled_game_key TEXT DEFAULT '')"
            )
        c.execute(
            "CREATE TABLE IF NOT EXISTS weakness_puzzles ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, "
            "player_id TEXT DEFAULT 'local_player', "
            "fen_before TEXT NOT NULL, "
            "player_blunder_uci TEXT NOT NULL, "
            "best_solution_pv TEXT DEFAULT '', "
            "motif_tag TEXT NOT NULL, "
            "phase TEXT DEFAULT 'middlegame', "
            "eval_drop_cp INTEGER DEFAULT 0, "
            "ebbinghaus_stage INTEGER DEFAULT 0, "
            "next_due_ts INTEGER DEFAULT 0, "
            "solved_count INTEGER DEFAULT 0, "
            "fail_count INTEGER DEFAULT 0, "
            "created_ts INTEGER DEFAULT 0)"
        )
        c.execute(f"PRAGMA user_version = {int(self.SCHEMA_VERSION)};")
        self.conn.commit()
        return self.SCHEMA_VERSION

    def get_relationship(self, opponent_id: str = "local_player") -> dict:
        if not self.conn or _shiro_fp is None:
            return {"opponent_id": "local_player", "games_played": 0, "wins": 0, "losses": 0, "draws": 0, "streak": 0, "affinity": 0.0, "respect": 25.0, "known_habits": [], "tier": "Stranger", "is_rival_dere": False, "is_grudge": False}
        with self._lock:
            return _shiro_fp.db_get_relationship(self.conn, opponent_id)

    def apply_relationship_interaction(self, opponent_id: str, event: str) -> dict:
        if not self.conn or _shiro_fp is None:
            return self.get_relationship(opponent_id)
        with self._lock:
            return _shiro_fp.db_apply_relationship_interaction(self.conn, opponent_id, event)

    def record_game_relationship(
        self,
        opponent_id: str = "local_player",
        outcome: str = "draw",
        opening_tag: str = "",
        queen_trade_opps: int = 0,
        queen_trade_taken: int = 0,
        blunder_phase: str = "",
        gambit_played: bool = False,
        brilliant_cnt: int = 0,
        blunder_cnt: int = 0,
    ) -> dict:
        if not self.conn or _shiro_fp is None:
            return self.get_relationship(opponent_id)
        with self._lock:
            return _shiro_fp.db_record_game_relationship(
                self.conn,
                opponent_id=opponent_id,
                outcome=outcome,
                opening_tag=opening_tag,
                queen_trade_opps=queen_trade_opps,
                queen_trade_taken=queen_trade_taken,
                blunder_phase=blunder_phase,
                gambit_played=gambit_played,
                brilliant_cnt=brilliant_cnt,
                blunder_cnt=blunder_cnt,
            )

    def record_episodic_memory(
        self,
        opponent_id: str = "local_player",
        event_type: str = "game_end",
        opening_tag: str = "",
        summary_en: str = "",
        salience_score=None,
        max_eval_swing: float = 0.0,
        streak: int = 0,
        player_won: bool = False,
    ) -> dict:
        if not self.conn or _shiro_fp is None:
            return {}
        with self._lock:
            return _shiro_fp.db_record_episodic_memory(
                self.conn,
                opponent_id=opponent_id,
                event_type=event_type,
                opening_tag=opening_tag,
                summary_en=summary_en,
                salience_score=salience_score,
                max_eval_swing=max_eval_swing,
                streak=streak,
                player_won=player_won,
            )

    def get_relevant_episodic_memory(
        self,
        opponent_id: str = "local_player",
        opening_tag: str = "",
        game_key: str = "",
        exclude_ids=None,
    ):
        if not self.conn or _shiro_fp is None:
            return None
        with self._lock:
            return _shiro_fp.db_get_relevant_episodic_memory(
                self.conn,
                opponent_id=opponent_id,
                opening_tag=opening_tag,
                game_key=game_key,
                exclude_ids=exclude_ids,
            )

    def mark_memory_recalled(self, memory_id: int, game_key: str = "") -> None:
        if not self.conn or _shiro_fp is None:
            return
        with self._lock:
            _shiro_fp.db_mark_memory_recalled(self.conn, memory_id, game_key=game_key)

    def get_bond_memory_snapshot(self, opponent_id: str = "local_player", top_k: int = 3) -> dict:
        if not self.conn or _shiro_fp is None:
            return {"relationship": self.get_relationship(opponent_id), "top_memories": []}
        with self._lock:
            return _shiro_fp.db_get_bond_memory_snapshot(self.conn, opponent_id=opponent_id, top_k=top_k)

    def clear_relational_memory(self) -> None:
        if not self.conn:
            return
        with self._lock:
            if _shiro_fp is not None and hasattr(_shiro_fp, "db_clear_relational_memory"):
                _shiro_fp.db_clear_relational_memory(self.conn)
            else:
                self.conn.execute("DELETE FROM player_relationships")
                self.conn.execute("DELETE FROM episodic_memories")
                self.conn.commit()

    def record_weakness_puzzle(
        self,
        *,
        player_id: str = "local_player",
        fen_before: str,
        player_blunder_uci: str,
        best_solution_pv: str,
        motif_tag: str,
        phase: str = "middlegame",
        eval_drop_cp: int = 180,
    ) -> dict:
        if not self.conn or _shiro_fp is None or not hasattr(_shiro_fp, "db_record_weakness_puzzle"):
            return {}
        with self._lock:
            return _shiro_fp.db_record_weakness_puzzle(
                self.conn,
                player_id=player_id,
                fen_before=fen_before,
                player_blunder_uci=player_blunder_uci,
                best_solution_pv=best_solution_pv,
                motif_tag=motif_tag,
                phase=phase,
                eval_drop_cp=eval_drop_cp,
            )

    def list_due_weakness_puzzles(self, player_id: str = "local_player", limit: int = 10) -> list:
        if not self.conn or _shiro_fp is None or not hasattr(_shiro_fp, "db_list_due_weakness_puzzles"):
            return []
        with self._lock:
            return _shiro_fp.db_list_due_weakness_puzzles(self.conn, player_id=player_id, limit=limit)

    def grade_weakness_puzzle(self, puzzle_id: int, solved: bool, lang: str = "vi") -> dict:
        if not self.conn or _shiro_fp is None or not hasattr(_shiro_fp, "db_grade_weakness_puzzle"):
            return {}
        with self._lock:
            return _shiro_fp.db_grade_weakness_puzzle(self.conn, puzzle_id=puzzle_id, solved=solved, lang=lang) or {}

    def get_weakness_puzzle_profile(self, player_id: str = "local_player") -> dict:
        if not self.conn or _shiro_fp is None or not hasattr(_shiro_fp, "db_get_weakness_profile"):
            return {}
        with self._lock:
            return _shiro_fp.db_get_weakness_profile(self.conn, player_id=player_id)

    def record_opponent_weakness(self, motif: str, opening_key: str = "", game_id: int = 0) -> None:
        if not self.conn or not motif:
            return
        now = time.time()
        m_key = str(motif).strip().lower()
        op_k = str(opening_key or "").strip().lower()[:32]
        try:
            with self._lock:
                c = self.conn.cursor()
                row = c.execute("SELECT hit_count FROM opponent_weakness_profile WHERE motif=?", (m_key,)).fetchone()
                if row:
                    c.execute(
                        "UPDATE opponent_weakness_profile SET hit_count=hit_count+1, last_opening=?, last_game_id=?, last_ts=? WHERE motif=?",
                        (op_k, int(game_id), now, m_key),
                    )
                else:
                    c.execute(
                        "INSERT INTO opponent_weakness_profile (motif, hit_count, last_opening, last_game_id, last_ts) VALUES (?,?,?,?,?)",
                        (m_key, 1, op_k, int(game_id), now),
                    )
                self.conn.commit()
        except Exception:
            pass

    def get_opponent_weakness_profile(self) -> dict:
        out = {
            "motifs": {
                "fork": 0,
                "pin": 0,
                "back_rank": 0,
                "king_safety": 0,
                "time_trouble_blunder": 0,
            }
        }
        if not self.conn:
            return out
        try:
            with self._lock:
                rows = self.conn.execute("SELECT motif, hit_count FROM opponent_weakness_profile").fetchall()
            for m, cnt in rows:
                mk = str(m or "").lower()
                if mk in out["motifs"]:
                    out["motifs"][mk] = int(cnt or 0)
        except Exception:
            pass
        return out

    def update_gambit_branch_result(self, branch_key: str, outcome: str, game_id: int, heavy_loss: bool = False) -> None:
        if not self.conn or not branch_key:
            return
        bk = str(branch_key).strip().lower()
        try:
            with self._lock:
                row = self.conn.execute(
                    "SELECT wins, draws, losses, consecutive_heavy_losses, weight_mult, is_pouting, last_loss_game_id "
                    "FROM gambit_branch_stats WHERE branch_key=?",
                    (bk,),
                ).fetchone()
                cur = (
                    {
                        "wins": row[0], "draws": row[1], "losses": row[2],
                        "consecutiveHeavyLosses": row[3], "weightMult": row[4],
                        "isPouting": bool(row[5]), "lastLossGameId": row[6],
                    }
                    if row else {}
                )
                from human_logic import update_adaptive_gambit_weight
                nxt = update_adaptive_gambit_weight(cur, outcome, int(game_id), heavy_loss=bool(heavy_loss))
                self.conn.execute(
                    "INSERT OR REPLACE INTO gambit_branch_stats "
                    "(branch_key, wins, draws, losses, consecutive_heavy_losses, weight_mult, is_pouting, last_loss_game_id, last_updated_game_id, last_ts) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        bk, nxt["wins"], nxt["draws"], nxt["losses"], nxt["consecutiveHeavyLosses"],
                        nxt["weightMult"], 1 if nxt["isPouting"] else 0, nxt["lastLossGameId"],
                        nxt["lastUpdatedGameId"], time.time(),
                    ),
                )
                self.conn.commit()
        except Exception:
            pass

    def get_gambit_branch_weights(self) -> dict:
        out = {}
        if not self.conn:
            return out
        try:
            with self._lock:
                rows = self.conn.execute(
                    "SELECT branch_key, wins, draws, losses, consecutive_heavy_losses, weight_mult, is_pouting, last_loss_game_id, last_updated_game_id "
                    "FROM gambit_branch_stats"
                ).fetchall()
            for r in rows:
                out[str(r[0])] = {
                    "wins": int(r[1] or 0),
                    "draws": int(r[2] or 0),
                    "losses": int(r[3] or 0),
                    "consecutiveHeavyLosses": int(r[4] or 0),
                    "weightMult": float(r[5] if r[5] is not None else 1.0),
                    "isPouting": bool(r[6]),
                    "lastLossGameId": int(r[7] or 0),
                    "lastUpdatedGameId": int(r[8] or 0),
                }
        except Exception:
            pass
        return out

    @staticmethod
    def _extract_style_counters(board: chess.Board, side_color: chess.Color) -> dict:
        """Trich xuat chi so phong cach THAT tu 1 van co da choi (cho phe side_color)."""
        pv_map = {chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330, chess.ROOK: 500, chess.QUEEN: 950, chess.KING: 20000}
        out = {
            "moves": 0, "forward": 0, "checks": 0, "captures": 0,
            "sacs": 0, "castles": 0, "flank_pawns": 0,
            "knights": 0, "bishops": 0, "q_opps": 0, "q_taken": 0,
        }
        try:
            tmp = board.root()
            for mv in board.move_stack:
                if mv not in tmp.legal_moves:
                    break
                if tmp.turn == side_color:
                    out["moves"] += 1
                    r1, r2 = chess.square_rank(mv.from_square), chess.square_rank(mv.to_square)
                    f2 = chess.square_file(mv.to_square)
                    adv = (r2 - r1) if tmp.turn == chess.WHITE else (r1 - r2)
                    if adv > 0:
                        out["forward"] += 1
                    if tmp.gives_check(mv):
                        out["checks"] += 1
                    if tmp.is_capture(mv):
                        out["captures"] += 1
                    if tmp.is_castling(mv):
                        out["castles"] += 1
                    mp = tmp.piece_at(mv.from_square)
                    vp = tmp.piece_at(mv.to_square)
                    if mp:
                        if mp.piece_type == chess.KNIGHT:
                            out["knights"] += 1
                        elif mp.piece_type == chess.BISHOP:
                            out["bishops"] += 1
                        elif mp.piece_type == chess.PAWN and adv > 0 and f2 in (0, 1, 6, 7) and tmp.fullmove_number >= 4:
                            out["flank_pawns"] += 1
                        if mp.piece_type != chess.KING:
                            mv_v = pv_map.get(mp.piece_type, 100)
                            vc_v = pv_map.get(vp.piece_type, 0) if vp else 0
                            if mv_v - vc_v >= 180 and tmp.is_attacked_by(not tmp.turn, mv.to_square):
                                out["sacs"] += 1
                    q_caps = [
                        lm for lm in tmp.legal_moves
                        if tmp.is_capture(lm)
                        and (m_p := tmp.piece_at(lm.from_square)) and m_p.piece_type == chess.QUEEN
                        and (v_p := tmp.piece_at(lm.to_square)) and v_p.piece_type == chess.QUEEN
                    ]
                    if q_caps:
                        out["q_opps"] += 1
                        if mv in q_caps:
                            out["q_taken"] += 1
                tmp.push(mv)
        except Exception:
            pass
        return out

    def get_personal_learning_stats(self) -> dict:
        """Tong hop toan bo DNA tu hoc + phong do gan day + ban do khai cuoc tu memory.db."""
        if not self.conn:
            return {}
        try:
            with self._lock:
                c = self.conn.cursor()
                total_g = int(c.execute("SELECT COUNT(*) FROM game_history").fetchone()[0] or 0)
                recent_rows = c.execute(
                    "SELECT side, result, my_acc FROM game_history ORDER BY id DESC LIMIT 12"
                ).fetchall()
                st_row = c.execute(
                    "SELECT games_learned, moves_learned, forward_cnt, check_cnt, capture_cnt, "
                    "sac_cnt, castle_cnt, flank_pawn_cnt, knight_cnt, bishop_cnt, "
                    "q_trade_opps, q_trade_taken, sum_acc FROM personal_style_state WHERE id=1"
                ).fetchone()
                op_rows = c.execute(
                    "SELECT fen_key, move_uci, plays, wins, draws FROM opening_stats "
                    "ORDER BY plays DESC LIMIT 400"
                ).fetchall()
                lg_cnt = int(c.execute("SELECT COUNT(*) FROM learned_games").fetchone()[0] or 0)

            # Tinh win_rate va recent_form [-1..+1] tu 12 van gan nhat
            wins_r, draws_r, losses_r = 0, 0, 0
            form_acc = 0.0
            form_w = 0.0
            for idx, (sd, rs, _acc) in enumerate(recent_rows):
                w = 0.85 ** idx
                is_w = (str(sd).upper() == "WHITE")
                if (rs == "1-0" and is_w) or (rs == "0-1" and not is_w):
                    wins_r += 1
                    form_acc += w * 1.0
                elif rs == "1/2-1/2":
                    draws_r += 1
                else:
                    losses_r += 1
                    form_acc -= w * 1.0
                form_w += w
            win_rate = (wins_r + 0.5 * draws_r) / max(1, len(recent_rows)) if recent_rows else 0.50
            recent_form = (form_acc / form_w) if form_w > 0 else 0.0

            db_book: dict[str, list[tuple[str, float, float]]] = {}
            for fk, u_m, pl, w_c, d_c in op_rows:
                pl_f = max(1.0, float(pl))
                wr_i = (float(w_c) + 0.5 * float(d_c)) / pl_f
                db_book.setdefault(fk, []).append((u_m, pl_f, wr_i))

            out = {
                "total_db_games": total_g,
                "saved_pgn_games": lg_cnt,
                "win_rate": win_rate,
                "recent_form": max(-1.0, min(1.0, recent_form)),
                "db_book": db_book,
                "games_learned": 0,
                "moves_learned": 0,
            }
            if st_row and int(st_row[0] or 0) > 0 and int(st_row[1] or 0) >= 10:
                g_l, m_l, fwd_c, chk_c, cap_c, sac_c, cas_c, flk_c, kn_c, bi_c, q_opp, q_tak, s_acc = st_row
                m_f = max(1.0, float(m_l))
                g_f = max(1.0, float(g_l))
                fwd_r = fwd_c / m_f
                chk_r = chk_c / m_f
                cap_r = cap_c / m_f
                sac_r = sac_c / m_f
                flk_r = flk_c / m_f
                minor_t = max(1.0, float(kn_c + bi_c))
                piece_pref = max(-0.45, min(0.45, ((kn_c - bi_c) / minor_t) * 1.4))
                q_rate = (q_tak / q_opp) if q_opp >= 3 else 0.40
                agg = max(-0.40, min(0.75, (fwd_r - 0.41) * 1.8 + (chk_r - 0.055) * 2.8 + (cap_r - 0.18) * 0.9 + (flk_r - 0.08) * 1.4 + 0.16))
                sac_a = max(-0.22, min(0.60, (sac_r - 0.022) * 5.2 + 0.14))
                trd_eq = max(-0.45, min(0.45, (q_rate - 0.48) * 1.15))
                cpx = max(-0.35, min(0.55, -trd_eq * 0.55 + agg * 0.35 + sac_a * 0.25))
                avg_acc = max(58.0, min(96.0, float(s_acc) / g_f)) if s_acc > 0 else 84.5
                out.update({
                    "games_learned": int(g_l),
                    "moves_learned": int(m_l),
                    "aggression": agg,
                    "sacrifice_affinity": sac_a,
                    "trade_equal": trd_eq,
                    "trade_ahead": 0.28,
                    "castling_urgency": max(0.05, min(0.36, (cas_c / g_f) * 0.24)),
                    "flank_pawn_rate": flk_r,
                    "piece_pref": piece_pref,
                    "complexity_seeking": cpx,
                    "attack_tempo_mult": max(0.72, min(0.98, 0.92 - agg * 0.28)),
                    "defense_tempo_mult": max(1.08, min(1.38, 1.16 + agg * 0.18)),
                    "avg_accuracy": avg_acc,
                })
            return out
        except Exception:
            return {}

    def record_learned_game(self, board: chess.Board, side: str, result: str, real_acc: float, pgn_text: str):
        """Luu PGN thuc te + cap nhat bo dem DNA tu hoc sau moi van dau!"""
        if not self.conn or board is None or len(board.move_stack) < 6:
            return
        side_color = chess.BLACK if str(side).upper() == "BLACK" else chess.WHITE
        cnts = self._extract_style_counters(board, side_color)
        if cnts["moves"] < 3:
            return
        now = time.time()
        try:
            with self._lock:
                c = self.conn.cursor()
                c.execute(
                    "INSERT INTO learned_games (ts, side, result, moves_cnt, real_acc, pgn, style_json) VALUES (?,?,?,?,?,?,?)",
                    (now, str(side).upper(), str(result), len(board.move_stack), float(real_acc), (pgn_text or "")[:6000], json.dumps(cnts))
                )
                row = c.execute("SELECT games_learned FROM personal_style_state WHERE id=1").fetchone()
                if row:
                    c.execute(
                        "UPDATE personal_style_state SET "
                        "games_learned=games_learned+1, moves_learned=moves_learned+?, "
                        "forward_cnt=forward_cnt+?, check_cnt=check_cnt+?, capture_cnt=capture_cnt+?, "
                        "sac_cnt=sac_cnt+?, castle_cnt=castle_cnt+?, flank_pawn_cnt=flank_pawn_cnt+?, "
                        "knight_cnt=knight_cnt+?, bishop_cnt=bishop_cnt+?, "
                        "q_trade_opps=q_trade_opps+?, q_trade_taken=q_trade_taken+?, "
                        "sum_acc=sum_acc+?, updated_ts=? WHERE id=1",
                        (
                            cnts["moves"], cnts["forward"], cnts["checks"], cnts["captures"],
                            cnts["sacs"], cnts["castles"], cnts["flank_pawns"],
                            cnts["knights"], cnts["bishops"], cnts["q_opps"], cnts["q_taken"],
                            float(real_acc), now,
                        )
                    )
                else:
                    c.execute(
                        "INSERT INTO personal_style_state VALUES (1,1,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (
                            cnts["moves"], cnts["forward"], cnts["checks"], cnts["captures"],
                            cnts["sacs"], cnts["castles"], cnts["flank_pawns"],
                            cnts["knights"], cnts["bishops"], cnts["q_opps"], cnts["q_taken"],
                            float(real_acc), now,
                        )
                    )
                c.execute("DELETE FROM learned_games WHERE id NOT IN (SELECT id FROM learned_games ORDER BY id DESC LIMIT 150)")
                self.conn.commit()
        except Exception:
            pass

    def get_opening_weight_mult(self, fen_key: str, move_uci: str) -> float:
        if not self.conn:
            return 1.0
        try:
            with self._lock:
                row = self.conn.execute(
                    "SELECT plays, wins, draws, losses, avg_eval FROM opening_stats WHERE fen_key=? AND move_uci=?",
                    (fen_key, move_uci)
                ).fetchone()
            if not row or row[0] < 2:
                return 1.0
            plays, w, d, l, avg_ev = row
            score_rate = (w + 0.5 * d) / max(1, plays)
            ev_adj = max(-0.20, min(0.20, float(avg_ev) * 0.08))
            return max(0.55, min(1.55, 0.70 + 0.65 * score_rate + ev_adj))
        except Exception:
            return 1.0

    def record_game_summary(self, side: str, result: str, moves_cnt: int, my_acc: float,
                            opp_acc: float, opening_moves: list, note: str = ""):
        if not self.conn:
            return
        now = time.time()
        is_w = (side == "WHITE")
        w_inc = 1 if ((result == "1-0" and is_w) or (result == "0-1" and not is_w)) else 0
        d_inc = 1 if result == "1/2-1/2" else 0
        l_inc = 1 if ((result == "0-1" and is_w) or (result == "1-0" and not is_w)) else 0
        try:
            with self._lock:
                c = self.conn.cursor()
                c.execute(
                    "INSERT INTO game_history (ts, side, result, moves_cnt, my_acc, opp_acc, note) VALUES (?,?,?,?,?,?,?)",
                    (now, side, result, int(moves_cnt), float(my_acc), float(opp_acc), note[:120])
                )
                for fen_k, u_m, my_ev in (opening_moves or [])[:12]:
                    row = c.execute(
                        "SELECT plays, avg_eval FROM opening_stats WHERE fen_key=? AND move_uci=?",
                        (fen_k, u_m)
                    ).fetchone()
                    if row:
                        n_p = row[0] + 1
                        new_ev = (row[1] * row[0] + float(my_ev)) / n_p
                        c.execute(
                            "UPDATE opening_stats SET plays=plays+1, wins=wins+?, draws=draws+?, losses=losses+?, avg_eval=?, last_ts=? "
                            "WHERE fen_key=? AND move_uci=?",
                            (w_inc, d_inc, l_inc, new_ev, now, fen_k, u_m)
                        )
                    else:
                        c.execute(
                            "INSERT INTO opening_stats (fen_key, move_uci, plays, wins, draws, losses, avg_eval, last_ts) VALUES (?,?,1,?,?,?,?,?)",
                            (fen_k, u_m, w_inc, d_inc, l_inc, float(my_ev), now)
                        )
                # Giu gon DB < 200KB (toi da 200 van & 1500 nhanh khai cuoc)
                c.execute("DELETE FROM game_history WHERE id NOT IN (SELECT id FROM game_history ORDER BY id DESC LIMIT 200)")
                c.execute("DELETE FROM opening_stats WHERE rowid NOT IN (SELECT rowid FROM opening_stats ORDER BY last_ts DESC LIMIT 1500)")
                self.conn.commit()
        except Exception:
            pass

    def save_vision_theme(self, occ_th: float, col_th: float, w_ref: float, b_ref: float, bg0, bg1):
        if not self.conn:
            return
        try:
            b0 = [round(float(x), 1) for x in bg0]
            b1 = [round(float(x), 1) for x in bg1]
            tkey = f"{int(b0[0]//16)}_{int(b0[1]//16)}_{int(b0[2]//16)}_{int(b1[0]//16)}_{int(b1[1]//16)}"
            with self._lock:
                c = self.conn.cursor()
                c.execute(
                    "INSERT OR REPLACE INTO vision_themes (theme_key, occ_thresh, color_thresh, white_ref, black_ref, bg0, bg1, last_ts) "
                    "VALUES (?,?,?,?,?,?,?,?)",
                    (tkey, float(occ_th), float(col_th), float(w_ref), float(b_ref), json.dumps(b0), json.dumps(b1), time.time())
                )
                c.execute("DELETE FROM vision_themes WHERE theme_key NOT IN (SELECT theme_key FROM vision_themes ORDER BY last_ts DESC LIMIT 5)")
                self.conn.commit()
        except Exception:
            pass

    def get_total_games_count(self) -> int:
        if not self.conn:
            return 0
        try:
            with self._lock:
                return int(self.conn.execute("SELECT COUNT(*) FROM game_history").fetchone()[0] or 0)
        except Exception:
            return 0

    def get_mistake(self, fen_key: str) -> dict | None:
        """Tra cuu bai hoc sai lam theo fen_key da chuan hoa."""
        if not self.conn or not fen_key:
            return None
        try:
            norm_k = normalize_fen_key(fen_key)
            with self._lock:
                row = self.conn.execute(
                    "SELECT fen_key, phase, bad_move, human_fix_move, motif_tag, ep_loss, "
                    "hit_count, stability, last_seen_game_id, last_ts "
                    "FROM mistake_memory WHERE fen_key=?",
                    (norm_k,),
                ).fetchone()
            if not row:
                return None
            return {
                "fen_key": row[0],
                "phase": row[1],
                "bad_move": row[2],
                "human_fix_move": row[3],
                "motif_tag": row[4],
                "ep_loss": float(row[5] or 0.0),
                "hit_count": int(row[6] or 1),
                "stability": float(row[7] or 6.0),
                "last_seen_game_id": int(row[8] or 0),
                "last_ts": float(row[9] or 0.0),
            }
        except Exception:
            return None

    def record_game_mistakes(self, mistakes: list, game_id: int | None = None):
        """Luu toi da 1-2 sai lam dat gia nhat moi van (ep_loss >= 0.08), LRU cap 500 ban ghi."""
        if not self.conn or not mistakes:
            return
        cur_gid = int(game_id) if game_id is not None else max(1, self.get_total_games_count())
        picked = select_worst_mistakes(mistakes, max_per_game=2, min_ep_loss=0.08)
        if not picked:
            return
        now = time.time()
        try:
            with self._lock:
                c = self.conn.cursor()
                for m in picked:
                    fk = normalize_fen_key(str(m.get("fen_key", "")))
                    bad_mv = str(m.get("bad_move", "")).strip()
                    fix_mv = str(m.get("human_fix_move", "")).strip()
                    if not fk or not bad_mv:
                        continue
                    phase = str(m.get("phase", "middlegame") or "middlegame")
                    motif = str(m.get("motif_tag", "tactical_blunder") or "tactical_blunder")
                    ep_loss = float(m.get("ep_loss", 0.0) or 0.0)
                    row = c.execute(
                        "SELECT hit_count, stability, ep_loss FROM mistake_memory WHERE fen_key=?",
                        (fk,),
                    ).fetchone()
                    if row:
                        new_hits = int(row[0] or 1) + 1
                        new_stab = update_stability_on_rehit(float(row[1] or 6.0))
                        new_ep = max(float(row[2] or 0.0), ep_loss)
                        c.execute(
                            "UPDATE mistake_memory SET phase=?, bad_move=?, human_fix_move=?, motif_tag=?, "
                            "ep_loss=?, hit_count=?, stability=?, last_seen_game_id=?, last_ts=? "
                            "WHERE fen_key=?",
                            (phase, bad_mv, fix_mv or bad_mv, motif, new_ep, new_hits, new_stab, cur_gid, now, fk),
                        )
                    else:
                        c.execute(
                            "INSERT INTO mistake_memory "
                            "(fen_key, phase, bad_move, human_fix_move, motif_tag, ep_loss, hit_count, stability, last_seen_game_id, last_ts) "
                            "VALUES (?,?,?,?,?,?,1,?,?,?)",
                            (fk, phase, bad_mv, fix_mv, motif, ep_loss, 6.0, cur_gid, now),
                        )
                # Giu gon LRU toi da 500 ban ghi de memory.db luon sieu nhe
                c.execute(
                    "DELETE FROM mistake_memory WHERE fen_key NOT IN ("
                    "SELECT fen_key FROM mistake_memory ORDER BY last_ts DESC LIMIT 500)"
                )
                self.conn.commit()
        except Exception:
            pass

    def list_mistakes_with_retention(self, current_game_id: int | None = None, limit: int = 25) -> list[dict]:
        """Lay danh sach bay & bai hoc da nho kem % do nho theo duong cong Ebbinghaus."""
        if not self.conn:
            return []
        cur_gid = int(current_game_id) if current_game_id is not None else self.get_total_games_count()
        try:
            with self._lock:
                rows = self.conn.execute(
                    "SELECT fen_key, phase, bad_move, human_fix_move, motif_tag, ep_loss, "
                    "hit_count, stability, last_seen_game_id, last_ts "
                    "FROM mistake_memory ORDER BY last_ts DESC LIMIT ?",
                    (max(1, min(100, int(limit))),),
                ).fetchall()
            out = []
            for r in rows:
                last_gid = int(r[8] or 0)
                stab = float(r[7] or 6.0)
                ret = ebbinghaus_retention(max(0, cur_gid - last_gid), stab)
                out.append({
                    "fen_key": r[0],
                    "phase": r[1],
                    "bad_move": r[2],
                    "human_fix_move": r[3],
                    "motif_tag": r[4],
                    "ep_loss": float(r[5] or 0.0),
                    "hit_count": int(r[6] or 1),
                    "stability": stab,
                    "last_seen_game_id": last_gid,
                    "retention": float(ret),
                    "retention_pct": int(round(ret * 100.0)),
                })
            return out
        except Exception:
            return []

    def get_phase_feedback(self, phase: str) -> dict:
        if not self.conn or not phase:
            return {"phase": phase, "plays": 0, "mistakes": 0, "mistake_rate": 0.0, "avg_ep_loss": 0.0}
        try:
            with self._lock:
                row = self.conn.execute(
                    "SELECT plays, mistakes, sum_ep_loss FROM phase_feedback WHERE phase=?",
                    (str(phase),),
                ).fetchone()
            if not row:
                return {"phase": phase, "plays": 0, "mistakes": 0, "mistake_rate": 0.0, "avg_ep_loss": 0.0}
            pl = int(row[0] or 0)
            ms = int(row[1] or 0)
            se = float(row[2] or 0.0)
            return {
                "phase": str(phase),
                "plays": pl,
                "mistakes": ms,
                "mistake_rate": (ms / max(1, pl)),
                "avg_ep_loss": (se / max(1, pl)),
            }
        except Exception:
            return {"phase": phase, "plays": 0, "mistakes": 0, "mistake_rate": 0.0, "avg_ep_loss": 0.0}

    def update_phase_feedback(self, phase: str, mistakes_in_phase: int, total_ep_loss: float, moves_in_phase: int = 1):
        if not self.conn or not phase:
            return
        now = time.time()
        try:
            with self._lock:
                c = self.conn.cursor()
                row = c.execute("SELECT plays FROM phase_feedback WHERE phase=?", (str(phase),)).fetchone()
                if row:
                    c.execute(
                        "UPDATE phase_feedback SET plays=plays+?, mistakes=mistakes+?, sum_ep_loss=sum_ep_loss+?, last_ts=? WHERE phase=?",
                        (max(1, int(moves_in_phase)), max(0, int(mistakes_in_phase)), max(0.0, float(total_ep_loss)), now, str(phase)),
                    )
                else:
                    c.execute(
                        "INSERT INTO phase_feedback (phase, plays, mistakes, sum_ep_loss, last_ts) VALUES (?,?,?,?,?)",
                        (str(phase), max(1, int(moves_in_phase)), max(0, int(mistakes_in_phase)), max(0.0, float(total_ep_loss)), now),
                    )
                self.conn.commit()
        except Exception:
            pass

    def load_mood_state(self) -> dict:
        default = {
            "tilt": 0.0,
            "confidence": 4.5,
            "fatigue": 0.0,
            "win_streak": 0,
            "games_in_session": 0,
            "last_played_at": 0.0,
            "recent_accs": [],
            "bark_cooldowns": {},
        }
        if not self.conn:
            return default
        try:
            with self._lock:
                row = self.conn.execute(
                    "SELECT tilt, confidence, fatigue, win_streak, games_in_session, "
                    "last_played_at, recent_accs_json, bark_cooldowns_json "
                    "FROM mood_state WHERE id=1"
                ).fetchone()
            if not row:
                return default
            try:
                parsed_accs = json.loads(row[6] or "[]")
                recent_accs = parsed_accs if isinstance(parsed_accs, list) else []
            except Exception:
                recent_accs = []
            try:
                parsed_bcds = json.loads(row[7] or "{}")
                bark_cooldowns = parsed_bcds if isinstance(parsed_bcds, dict) else {}
            except Exception:
                bark_cooldowns = {}
            return {
                "tilt": max(0.0, min(10.0, float(row[0] or 0.0))),
                "confidence": max(0.0, min(10.0, float(row[1] if row[1] is not None else 4.5))),
                "fatigue": max(0.0, min(10.0, float(row[2] or 0.0))),
                "win_streak": int(row[3] or 0),
                "games_in_session": int(row[4] or 0),
                "last_played_at": float(row[5] or 0.0),
                "recent_accs": recent_accs,
                "bark_cooldowns": bark_cooldowns,
            }
        except Exception:
            return default

    def save_mood_state(self, data: dict):
        if not self.conn or not isinstance(data, dict):
            return
        try:
            tilt = max(0.0, min(10.0, float(data.get("tilt", 0.0))))
            conf = max(0.0, min(10.0, float(data.get("confidence", 4.5))))
            fatg = max(0.0, min(10.0, float(data.get("fatigue", 0.0))))
            streak = int(data.get("win_streak", 0))
            gsess = int(data.get("games_in_session", 0))
            lplay = float(data.get("last_played_at", time.time()))
            raccs = json.dumps(list(data.get("recent_accs", []))[-10:])
            bcds = json.dumps(dict(data.get("bark_cooldowns", {})))
            with self._lock:
                self.conn.execute(
                    "INSERT OR REPLACE INTO mood_state "
                    "(id, tilt, confidence, fatigue, win_streak, games_in_session, last_played_at, recent_accs_json, bark_cooldowns_json) "
                    "VALUES (1,?,?,?,?,?,?,?,?)",
                    (tilt, conf, fatg, streak, gsess, lplay, raccs, bcds),
                )
                self.conn.commit()
        except Exception:
            pass

    def load_neural_state(self) -> dict:
        if not self.conn:
            return {}
        try:
            with self._lock:
                row = self.conn.execute("SELECT state_json FROM neural_state WHERE id=1").fetchone()
            if not row or not row[0]:
                return {}
            parsed = json.loads(row[0])
            return parsed if isinstance(parsed, dict) else {}
        except Exception:
            return {}

    def save_neural_state(self, state: dict) -> None:
        if not self.conn or not isinstance(state, dict):
            return
        try:
            payload = json.dumps(state)
            now = time.time()
            with self._lock:
                self.conn.execute(
                    "INSERT OR REPLACE INTO neural_state (id, state_json, updated_ts) VALUES (1, ?, ?)",
                    (payload, now),
                )
                self.conn.commit()
        except Exception:
            pass

    def consolidate_sleep_memory(self, last_played_at: float, now_ts: float = None) -> dict:
        """Offline Sleep Consolidation sau >= 6h: gia co stability cho 2 loi dat gia nhat."""
        now_v = float(now_ts if now_ts is not None else time.time())
        elapsed = max(0.0, now_v - float(last_played_at or 0.0))
        if not self.conn or last_played_at <= 0.0 or elapsed < 6.0 * 3600.0:
            return {"consolidated": False, "boosted": 0, "hours_slept": round(elapsed / 3600.0, 2)}
        boosted = 0
        try:
            with self._lock:
                rows = self.conn.execute(
                    "SELECT fen_key, stability FROM mistake_memory ORDER BY ep_loss DESC, last_ts DESC LIMIT 2"
                ).fetchall()
                for fen_key, stab in rows:
                    new_stab = min(48.0, float(stab or 6.0) * 1.25 + 1.5)
                    self.conn.execute(
                        "UPDATE mistake_memory SET stability=? WHERE fen_key=?",
                        (round(new_stab, 2), fen_key),
                    )
                    boosted += 1
                self.conn.commit()
        except Exception:
            pass
        return {"consolidated": True, "boosted": boosted, "hours_slept": round(elapsed / 3600.0, 1)}

    def get_dashboard_text(self) -> str:
        if not self.conn:
            return "Chưa khởi tạo bộ nhớ memory.db."
        try:
            with self._lock:
                c = self.conn.cursor()
                g_cnt = c.execute("SELECT COUNT(*) FROM game_history").fetchone()[0]
                op_cnt = c.execute("SELECT COUNT(*) FROM opening_stats").fetchone()[0]
                th_cnt = c.execute("SELECT COUNT(*) FROM vision_themes").fetchone()[0]
                mk_cnt = c.execute("SELECT COUNT(*) FROM mistake_memory").fetchone()[0]
                recent = c.execute("SELECT side, result, moves_cnt, my_acc, note FROM game_history ORDER BY id DESC LIMIT 6").fetchall()
                top_ops = c.execute(
                    "SELECT move_uci, plays, wins, draws, losses, avg_eval FROM opening_stats "
                    "WHERE plays >= 2 ORDER BY (wins + 0.5*draws)*1.0/plays DESC, plays DESC LIMIT 5"
                ).fetchall()
                ph_rows = c.execute("SELECT phase, plays, mistakes, sum_ep_loss FROM phase_feedback").fetchall()
            sz_kb = (os.path.getsize(self.db_path) / 1024.0) if os.path.exists(self.db_path) else 0.0
            mood = self.load_mood_state()
            lines = [
                f"🧠 SHIRO BRAIN · Bond & Memory v4 (memory.db • {sz_kb:.1f} KB)",
                f"• Số ván đã ghi nhận : {g_cnt} (tối đa 200)",
                f"• Bẫy & Bài học nhớ  : {mk_cnt}/500 (đường cong quên Ebbinghaus)",
                f"• Nhánh khai cuộc học: {op_cnt} (tối đa 1500)",
                f"• Theme bàn cờ đã nhớ: {th_cnt}/5",
                f"• Tâm lý hiện tại    : Cay cú {mood['tilt']:.1f} | Tự tin {mood['confidence']:.1f} | Mệt mỏi {mood['fatigue']:.1f}",
                "-" * 44,
                "🧠 BẪY & BÀI HỌC ĐÃ NHỚ (Ebbinghaus):",
            ]
            traps = self.list_mistakes_with_retention(current_game_id=g_cnt, limit=8)
            if traps:
                for tr in traps:
                    lines.append(
                        f"  • [{tr['phase']:<10}] {tr['bad_move']} → {tr['human_fix_move']} "
                        f"({tr['motif_tag']}) | EP -{tr['ep_loss']:.2f} | nhớ {tr['retention_pct']}% (x{tr['hit_count']})"
                    )
            else:
                lines.append("  (Chưa ghi nhận sai lầm EP ≥ 0.08 — sẽ tự lưu 1–2 lỗi đắt nhất mỗi ván)")
            if ph_rows:
                lines.append("-" * 44)
                lines.append("📊 TỈ LỆ SAI LẦM THEO GIAI ĐOẠN:")
                for ph, pl, ms, se in ph_rows:
                    rate = (ms * 100.0) / max(1, pl)
                    lines.append(f"  • {ph:<12}: {ms}/{pl} ({rate:.1f}%) | EP TB: {se / max(1, pl):.3f}")
            lines.append("-" * 44)
            lines.append("🏆 KHAI CUỘC HIỆU QUẢ NHẤT:")
            if top_ops:
                for u, pl, w, d, l, ev in top_ops:
                    wr = (w + 0.5 * d) * 100.0 / max(1, pl)
                    lines.append(f"  • {u:<6} | {pl:>2} ván | Điểm: {wr:>4.0f}% ({w}W-{d}D-{l}L) | Eval: {ev:+.2f}")
            else:
                lines.append("  (Cần chơi ít nhất 2 ván cùng nhánh để tự chấm điểm)")
            lines.append("-" * 44)
            lines.append("📈 6 VÁN GẦN NHẤT:")
            if recent:
                for sd, rs, mc, acc, nt in recent:
                    lines.append(f"  • {sd:<5} | {rs:<7} | {mc:>2} nước | Acc ~{acc:.0f}% {nt}")
            else:
                lines.append("  (Chưa có lịch sử ván hoàn chỉnh)")
            try:
                prof = PersonalPGNProfiler.get_profile(db_stats=self.get_personal_learning_stats())
                lines.append("-" * 44)
                lines.append(f"🧬 SHIRO VON MUZIO (Maia3-79M + 24N LTC/LIF + Local AI): {prof.name}")
                lines.append(f"• Chế độ tính cách : {prof.style_mode.upper()} (độ mạnh {int(prof.style_strength * 100)}%)")
                lines.append(f"• Nguồn học       : DB {prof.db_games} ván | PGN {prof.pgn_games} ván")
                if prof.source_games > 0:
                    lines.append(f"• Dữ liệu phong cách: {prof.source_games} ván ({prof.source_moves} nước)")
                else:
                    lines.append("• Gợi ý: Đánh thêm hoặc bấm [📂 Nạp PGN] để học sâu hơn")
                lines.append(
                    f"• Hổ báo: {prof.aggression:+.2f} | Thí quân: {prof.sacrifice_affinity:+.2f} | "
                    f"Phức tạp: {prof.complexity_seeking:+.2f}"
                )
                lines.append(
                    f"• Ưa Mã/Tượng: {prof.piece_pref:+.2f} | Đổi Hậu ngang: {prof.trade_equal:+.2f} | "
                    f"Nhịp công/thủ: {prof.attack_tempo_mult:.2f}x/{prof.defense_tempo_mult:.2f}x"
                )
                lines.append(
                    f"• Form gần đây: {prof.recent_form:+.2f} | Win-rate 12 ván: {prof.win_rate * 100:.0f}% | "
                    f"EP sai số: {prof.avg_ep_tolerance:.3f}"
                )
                lines.append("• Trắng: King's Gambit (1.e4) / Smith-Morra Gambit (vs 1...c5)")
                lines.append("• Đen  : Stafford Gambit (vs 1.e4) / Budapest Gambit (vs 1.d4)")
            except Exception:
                pass
            try:
                bsnap = self.get_bond_memory_snapshot("local_player", top_k=3)
                brel = bsnap.get("relationship") or {}
                lines.append("-" * 44)
                extra_b = " · Rival-Dere" if brel.get("is_rival_dere") else (" · Grudge" if brel.get("is_grudge") else "")
                lines.append(
                    f"💞 LONG-TERM BOND ({brel.get('opponent_id', 'local_player')}): {brel.get('tier', 'Stranger')}{extra_b} "
                    f"({brel.get('games_played', 0)}g: {brel.get('wins', 0)}W-{brel.get('losses', 0)}L-{brel.get('draws', 0)}D)"
                )
                lines.append(
                    f"• Affinity: {brel.get('affinity', 0.0):+.0f}/100 | Respect: {brel.get('respect', 25.0):.0f}/100"
                )
                habits = brel.get("known_habits") or []
                if habits:
                    lines.append("• Habits: " + " | ".join(str(h) for h in habits[:3]))
                for m in (bsnap.get("top_memories") or [])[:3]:
                    lines.append(f"  - [{m.get('event_type', 'mem')}] {m.get('summary_en', '')}")
            except Exception:
                pass
            return "\n".join(lines)
        except Exception as e:
            return f"Lỗi đọc bộ nhớ: {e}"

    def clear_all(self):
        if not self.conn:
            return
        try:
            with self._lock:
                c = self.conn.cursor()
                c.execute("DELETE FROM opening_stats")
                c.execute("DELETE FROM game_history")
                c.execute("DELETE FROM vision_themes")
                c.execute("DELETE FROM learned_games")
                c.execute("DELETE FROM personal_style_state")
                c.execute("DELETE FROM mistake_memory")
                c.execute("DELETE FROM phase_feedback")
                c.execute("DELETE FROM mood_state")
                c.execute("DELETE FROM opponent_weakness_profile")
                c.execute("DELETE FROM gambit_branch_stats")
                try:
                    c.execute("DELETE FROM player_relationships")
                    c.execute("DELETE FROM episodic_memories")
                except Exception:
                    pass
                self.conn.commit()
                c.execute("VACUUM")
        except Exception:
            pass


ADAPTIVE_MEM = AdaptiveMemory()


class WorkerSignals(QObject):
    update_ui = pyqtSignal(dict)


# ==============================================================================
# 2. KIẾN TRÚC BỘ NÃO CỜ VUA PHÂN TẦNG (CLEAN CHESS BRAIN ARCHITECTURE)
# ==============================================================================
# Sơ đồ luồng xử lý:
#   Bàn cờ hợp lệ -> ChessBrain
#     ├── [2.2] ChessUtils      (Kiểm tra quân treo, Pha cờ, Tension, Fallback MVV-LVA)
#     ├── [2.3] StockfishCore   (Bắt buộc: Search, MultiPV, Eval, PV, Mate)
#     ├── [2.4] MaiaPolicy      (Tùy chọn: Move probabilities & Policy logits)
#     ├── [2.5] HybridReranker  (Độc lập: Kết hợp Stockfish + Maia, không dính Human Layer)
#     └── [2.1] AnalysisResult  (Kết quả chuẩn hóa: Best move, Eval, PV, Mate, Candidates)
#           └── (Nếu human_mode == 1) -> [2.6] HumanMoveSelector (Game Review !!, !, * & Pacing)
# ==============================================================================
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor

# ------------------------------------------------------------------------------
# [2.1] DATA MODELS: AnalysisResult & EngineCandidate
# ------------------------------------------------------------------------------
EngineCandidate = namedtuple("EngineCandidate", "move ponder eval_white mate")
_Cand = namedtuple("_Cand", "move ponder clamped_ev mate my_raw_ev my_mate human_prob matilda_prob")


class AnalysisResult:
    """Chuẩn hóa kết quả đầu ra của Bộ não (Best move, Evaluation, PV, Mate, Candidates)."""
    __slots__ = (
        "best_move", "alt_move", "ponder_move", "eval_white", "alt_eval_white",
        "mate", "candidates", "maia_probs", "maia_logits", "matilda_probs",
        "pacing", "stime", "is_human_sub",
        "pv_moves", "true_best_ev", "true_second_ev", "true_best_uci", "true_best_mate"
    )

    def __init__(self, best_move=None, alt_move=None, ponder_move=None,
                 eval_white=0.0, alt_eval_white=0.0, mate=None,
                 candidates=None, maia_probs=None, maia_logits=None, matilda_probs=None,
                 pacing="", stime="", is_human_sub=False,
                 pv_moves=None, true_best_ev=None, true_second_ev=None,
                 true_best_uci="", true_best_mate=None):
        self.best_move = best_move
        self.alt_move = alt_move
        self.ponder_move = ponder_move
        self.eval_white = eval_white
        self.alt_eval_white = alt_eval_white
        self.mate = mate
        self.candidates = candidates or []
        self.maia_probs = maia_probs or {}
        self.maia_logits = maia_logits or {}
        self.matilda_probs = matilda_probs or {}
        self.pacing = pacing
        self.stime = stime
        self.is_human_sub = is_human_sub
        self.pv_moves = pv_moves or []
        self.true_best_ev = eval_white if true_best_ev is None else true_best_ev
        self.true_second_ev = alt_eval_white if true_second_ev is None else true_second_ev
        self.true_best_uci = true_best_uci
        self.true_best_mate = mate if true_best_mate is None else true_best_mate

    def to_tuple(self):
        return (
            self.best_move, self.alt_move, self.ponder_move,
            self.eval_white, self.alt_eval_white, self.mate,
            self.pacing, self.stime, self.is_human_sub
        )


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


# ------------------------------------------------------------------------------
# [2.2] CHESS UTILS: Kiểm tra nước đi, thế cờ, quân treo (Độc lập 100% khỏi Human Layer)
# ------------------------------------------------------------------------------
class ChessUtils:
    """Chứa các thuật toán kiểm tra chiến thuật bàn cờ thuần túy, không chứa yếu tố ngẫu nhiên con người."""

    @staticmethod
    def detect_game_phase(board: chess.Board) -> str:
        npm = sum(_popcount(board.pieces_mask(pt, chess.WHITE) | board.pieces_mask(pt, chess.BLACK)) * PIECE_VALUES[pt]
                  for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN))
        if npm <= 2600:
            return "ENDGAME"
        return "OPENING" if (board.fullmove_number <= 10 and npm >= 5200) else "MIDDLEGAME"

    @staticmethod
    def is_threatened(board: chess.Board, sq: int, color: chess.Color) -> bool:
        p = board.piece_at(sq)
        if not p or p.piece_type == chess.KING:
            return False
        atks = board.attackers(not color, sq)
        if not atks:
            return False
        if not board.attackers(color, sq):
            return True
        return min((PIECE_VALUES.get(board.piece_at(a).piece_type, 100) for a in atks if board.piece_at(a)), default=100) < PIECE_VALUES.get(p.piece_type, 100)

    @classmethod
    def see_capture_gain(cls, board: chess.Board, move: chess.Move) -> int:
        """
        Static Exchange Evaluation (SEE) đệ quy chuẩn cờ vua (dùng trong WintrCat/freechess):
        Tính điểm vật chất ròng (centipawns) mà bên đi `move` thu được tại ô `move.to_square`
        sau chuỗi ăn đổi tối ưu hợp lệ của cả 2 bên (tự động tính cả quân bị ghim & X-ray).
        """
        if not board.is_capture(move):
            return 0
        to_sq = move.to_square
        vp = board.piece_at(to_sq)
        gain0 = PIECE_VALUES.get(vp.piece_type, 100) if vp else (100 if board.is_en_passant(move) else 0)
        if move.promotion:
            gain0 += PIECE_VALUES.get(move.promotion, 900) - 100

        b_sim = board.copy(stack=False)
        b_sim.push(move)
        recaps = [
            m for m in b_sim.legal_moves
            if m.to_square == to_sq and b_sim.is_capture(m)
        ]
        if not recaps:
            return gain0
        recaps.sort(
            key=lambda m: PIECE_VALUES.get(b_sim.piece_at(m.from_square).piece_type, 100) if b_sim.piece_at(m.from_square) else 100
        )
        return gain0 - max(0, cls.see_capture_gain(b_sim, recaps[0]))

    @classmethod
    def leaves_piece_hanging(cls, board: chess.Board, move: chess.Move) -> bool:
        """
        Kiem tra nuoc di co lam mat quan >= Ma/Tuong (320) mot cach vo ich khong.
        Da tru gia tri quan dich vua an duoc (captured_val) de KHONG bao nham khi Doi quan (Trade)!
        """
        us = board.turn
        mover_p = board.piece_at(move.from_square)
        mover_val = PIECE_VALUES.get(mover_p.piece_type, 100) if mover_p else 100
        cap_p = board.piece_at(move.to_square)
        captured_val = PIECE_VALUES.get(cap_p.piece_type, 0) if cap_p else (100 if board.is_en_passant(move) else 0)

        before = {
            sq for sq in chess.SQUARES
            if board.color_at(sq) == us and PIECE_VALUES.get(board.piece_type_at(sq), 0) >= 320 and cls.is_threatened(board, sq, us)
        }
        board.push(move)
        try:
            if board.is_check():
                for opp_m in board.legal_moves:
                    if board.is_capture(opp_m):
                        victim = board.piece_at(opp_m.to_square)
                        attacker = board.piece_at(opp_m.from_square)
                        if victim and victim.color == us:
                            v_val = PIECE_VALUES.get(victim.piece_type, 0)
                            a_val = PIECE_VALUES.get(attacker.piece_type, 100) if attacker else 100
                            is_king_cap = bool(attacker and attacker.piece_type == chess.KING)
                            # Chi coi la mat quan neu gia tri quan bi an lon hon quan ta vua an duoc >= 180
                            if (v_val - captured_val >= 180) and (
                                is_king_cap
                                or (not board.is_attacked_by(us, opp_m.to_square))
                                or (v_val - a_val >= 180)
                            ):
                                return True
                return False

            # 1. Xet tai o dich (move.to_square): Neu ta vua an quan ngang gia hoac lon hon (captured_val >= mover_val - 50)
            #    thi du doi thu an lai cung la DOI QUAN (Trade), KHONG PHAI treo quan!
            if mover_val - captured_val >= 180:
                if cls.is_threatened(board, move.to_square, us):
                    return True
                for opp_m in board.legal_moves:
                    if opp_m.to_square == move.to_square and board.is_capture(opp_m):
                        if cls.see_capture_gain(board, opp_m) - captured_val >= 180:
                            return True

            # 2. Xet cac quan khac tren ban co bi ho suon sau khi di
            after = {
                sq for sq in chess.SQUARES
                if sq != move.to_square and board.color_at(sq) == us
                and (PIECE_VALUES.get(board.piece_type_at(sq), 0) - captured_val >= 180)
                and cls.is_threatened(board, sq, us)
            }
            return bool(after - before)
        finally:
            board.pop()

    @staticmethod
    def is_fast_reflex_position(board: chess.Board) -> bool:
        legal = list(board.legal_moves)
        if len(legal) == 1:
            return True
        if board.move_stack:
            last_m = board.peek()
            if any(m.to_square == last_m.to_square and board.is_capture(m) for m in legal):
                return True
        return False

    @staticmethod
    def compute_board_tension(board: chess.Board) -> float:
        legal = list(board.legal_moves)
        caps = sum(1 for m in legal if board.is_capture(m))
        chks = sum(1 for m in legal if board.gives_check(m))
        return float(min(1.0, (caps * 1.55 + chks * 1.25) / 14.0 + min(1.0, max(1, len(legal)) / 40.0) * 0.35))

    @classmethod
    def score_positional_prior(cls, board: chess.Board, move: chess.Move, phase: str) -> float:
        """Hàm đánh giá Prior hình cờ cơ sở (Độc lập, dùng cho HybridReranker khi không có Maia logits)."""
        p = board.piece_at(move.from_square)
        if not p:
            return -1.5
        bonus, us, pt = 0.0, board.turn, p.piece_type
        ff, fr = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        back = 0 if us == chess.WHITE else 7
        adv = (tr - fr) if us == chess.WHITE else (fr - tr)
        is_cap, chk = board.is_capture(move), board.gives_check(move)

        if board.move_stack and move.to_square == board.move_stack[-1].to_square and is_cap:
            bonus += 0.60
        if board.is_castling(move):
            bonus += 0.55
        if phase == "OPENING":
            if pt in (chess.KNIGHT, chess.BISHOP) and fr == back and adv > 0:
                bonus += 0.40
            if move.to_square in CENTER_SQUARES:
                bonus += 0.30
            elif move.to_square in EXTENDED_CENTER:
                bonus += 0.16
            if pt == chess.QUEEN and board.fullmove_number <= 6 and not is_cap:
                bonus -= 0.32
        elif phase == "MIDDLEGAME":
            if move.to_square in EXTENDED_CENTER:
                bonus += 0.15
            if is_cap or chk:
                bonus += 0.20
        elif phase == "ENDGAME":
            if pt in (chess.PAWN, chess.KING) and adv > 0:
                bonus += 0.30
        if adv < 0 and pt in (chess.KNIGHT, chess.BISHOP, chess.QUEEN) and not cls.is_threatened(board, move.from_square, us):
            bonus -= 0.32
        return bonus

    @classmethod
    def fallback_tactical_candidates(cls, board: chess.Board) -> list:
        """Bộ đánh giá chiến thuật dự phòng (MVV-LVA + Checkmate + Stalemate + Safety) khi mất Stockfish."""
        sign = 1.0 if board.turn == chess.WHITE else -1.0
        cands = []
        scored = []
        for m in board.legal_moves:
            sc = 0.0
            victim = board.piece_at(m.to_square)
            attacker = board.piece_at(m.from_square)
            if victim:
                v_val = PIECE_VALUES.get(victim.piece_type, 100) / 100.0
                a_val = PIECE_VALUES.get(attacker.piece_type, 100) / 100.0 if attacker else 1.0
                sc += v_val - 0.08 * a_val
            elif board.is_en_passant(m):
                sc += 1.0
            if m.promotion:
                sc += (PIECE_VALUES.get(m.promotion, 900) - 100) / 100.0
            if m.to_square in CENTER_SQUARES:
                sc += 0.25
            elif m.to_square in EXTENDED_CENTER:
                sc += 0.12
            if board.is_castling(m):
                sc += 0.45
            board.push(m)
            is_mate = board.is_checkmate()
            is_stalemate = board.is_stalemate()
            is_chk = board.is_check()
            board.pop()
            if is_mate:
                cands.append(EngineCandidate(m, None, 99.0 * sign, 1 * int(sign)))
                continue
            if is_stalemate:
                sc -= 5.0
            if is_chk:
                sc += 0.35
            if cls.leaves_piece_hanging(board, m):
                sc -= 2.8
            scored.append((sc, m))
        if not cands and scored:
            scored.sort(key=lambda x: x[0], reverse=True)
            cands = [EngineCandidate(m, None, _clamp(sc, -9.5, 9.5) * sign, None) for sc, m in scored[:6]]
        return cands

    @classmethod
    def extract_tactical_fact(cls, board: chess.Board, move: chess.Move, mate=None) -> str:
        """Deterministic Fact Extractor (~0.5ms): Giai thich ly do chien thuat cua nuoc di."""
        if not move or move not in board.legal_moves:
            return ""
        us = board.turn
        them = not us
        sign = 1 if us == chess.WHITE else -1
        if mate is not None and mate * sign > 0:
            return "Chiếu hết!" if abs(int(mate)) == 1 else f"Chiếu hết {abs(int(mate))} nước"
        mover = board.piece_at(move.from_square)
        if not mover:
            return ""
        is_cap = board.is_capture(move)
        was_threat = cls.is_threatened(board, move.from_square, us)
        see_g = cls.see_capture_gain(board, move) if is_cap else 0
        was_pinned_them = {sq for sq in chess.SQUARES if board.color_at(sq) == them and board.is_pinned(them, sq)}
        b2 = board.copy(stack=False)
        b2.push(move)
        if b2.is_checkmate():
            return "Chiếu hết!"
        if move.promotion:
            return "Phong cấp"
        if board.is_castling(move):
            return "Nhập thành an toàn"
        m_val = PIECE_VALUES.get(mover.piece_type, 100)
        fork_targets = 0
        for sq_t in b2.attacks(move.to_square):
            tp = b2.piece_at(sq_t)
            if tp and tp.color == them:
                t_val = PIECE_VALUES.get(tp.piece_type, 100)
                if tp.piece_type == chess.KING or t_val > m_val or (t_val >= 320 and not b2.is_attacked_by(them, sq_t)):
                    fork_targets += 1
        if fork_targets >= 2:
            return "Bắt đôi (Fork)"
        if mover.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            for sq_t in b2.attacks(move.to_square):
                if b2.color_at(sq_t) == them and sq_t not in was_pinned_them and b2.is_pinned(them, sq_t):
                    return "Ghim quân (Pin)"
        if is_cap and see_g >= 180:
            return "Ăn lời chất"
        if b2.is_check():
            if move.to_square not in b2.checkers():
                return "Chiếu mở!"
            return "Chiếu Vua"
        if was_threat and not cls.is_threatened(b2, move.to_square, us):
            return "Cứu quân"
        if mover.piece_type == chess.PAWN:
            tr = chess.square_rank(move.to_square)
            if (us == chess.WHITE and tr >= 5) or (us == chess.BLACK and tr <= 2):
                return "Đẩy Tốt phong cấp"
        return ""


# ------------------------------------------------------------------------------
# [2.3] STOCKFISH CORE (Bắt buộc: Search, MultiPV, Eval, PV, Mate)
# ------------------------------------------------------------------------------
class StockfishCore:
    """Lõi Engine Stockfish độc lập: Chỉ phụ trách UCI Search, MultiPV, Eval, PV và Mate."""

    def __init__(self, saved_path: str = ""):
        self.engine = None
        self.engine_path = ""
        self.sf_name = "SF"
        self.last_error = ""
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        if saved_path:
            self.load_engine(saved_path)

    def _kill_unlocked(self):
        eng, self.engine = self.engine, None
        if eng:
            try:
                eng.quit()
            except Exception:
                try:
                    proc = getattr(eng, "process", None) or getattr(getattr(eng, "transport", None), "_proc", None)
                    if proc:
                        proc.kill()
                except Exception:
                    pass

    def _spawn_unlocked(self, sf_path: str) -> bool:
        try:
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
            eng = chess.engine.SimpleEngine.popen_uci(sf_path, creationflags=flags, timeout=4.0)
            cpu_n = os.cpu_count() or 4
            n_threads = min(4, max(1, min(2, cpu_n // 2)))
            for k, v in (("Threads", n_threads), ("Hash", 128), ("Move Overhead", 10), ("UCI_LimitStrength", False)):
                if k in eng.options:
                    try:
                        eng.configure({k: v})
                    except Exception:
                        pass
            self.engine, self.engine_path = eng, sf_path
            self.last_error = ""
            return True
        except Exception as e:
            self.engine, self.last_error = None, f"Không thể chạy Engine: {e}"
            return False

    def load_engine(self, sf_path: str) -> bool:
        if not sf_path or not (os.path.exists(sf_path) or shutil.which(sf_path)):
            self.last_error = "Đường dẫn Stockfish không tồn tại!"
            return False
        self.cancel.set()
        with self.lock:
            self._kill_unlocked()
            if self._spawn_unlocked(sf_path):
                save_config({"stockfish_path": sf_path})
                return True
            return False

    def clear_hash(self):
        if self.lock.acquire(timeout=0.25):
            try:
                if self.engine and "Clear Hash" in self.engine.options:
                    self.engine.configure({"Clear Hash": None})
            except Exception:
                pass
            finally:
                self.lock.release()

    def search_multipv(self, board: chess.Board, depth: int, time_limit: float, multipv: int, should_abort=None) -> list:
        """Chạy Stockfish MultiPV và trả về danh sách EngineCandidate(move, ponder, eval_white, mate)."""
        cands = []
        acquired = self.lock.acquire(timeout=max(1.5, float(time_limit) + 1.5))
        if not acquired:
            self.last_error = "Stockfish busy timeout"
            return cands
        try:
            self.cancel.clear()
            if should_abort and should_abort():
                return cands
            if self.engine is None and self.engine_path:
                self._spawn_unlocked(self.engine_path)
            if self.engine is not None:
                try:
                    pv_map, t0 = {}, time.perf_counter()
                    hard_cap = max(1.2, float(time_limit) + 1.2)
                    self.last_top_pv = []
                    with self.engine.analysis(board, chess.engine.Limit(depth=depth, time=time_limit), multipv=multipv) as an:
                        for info in an:
                            if "pv" in info and "score" in info:
                                pv_map[info.get("multipv", 1)] = info
                            elapsed = time.perf_counter() - t0
                            if (self.cancel.is_set() or (should_abort and should_abort())) and pv_map:
                                break
                            if elapsed >= (time_limit + 0.35) and pv_map:
                                break
                            if elapsed >= hard_cap:
                                break
                    if 1 in pv_map:
                        self.last_top_pv = list(pv_map[1].get("pv", [])[:5])
                    for idx in sorted(pv_map):
                        pv = pv_map[idx].get("pv", [])
                        if pv:
                            sc = pv_map[idx]["score"].white()
                            cp = sc.score(mate_score=10000)
                            cands.append(EngineCandidate(
                                pv[0],
                                pv[1] if len(pv) >= 2 else None,
                                (cp / 100.0) if cp is not None else 0.0,
                                sc.mate()
                            ))
                except Exception:
                    self._kill_unlocked()
        finally:
            self.lock.release()
        return cands

    def eval_specific_moves(self, board: chess.Board, moves: list, depth: int = 10, time_limit: float = 0.06, should_abort=None) -> list:
        if not moves:
            return []
        cands = []
        with self.lock:
            self.cancel.clear()
            if should_abort and should_abort():
                return []
            if self.engine is None and self.engine_path:
                self._spawn_unlocked(self.engine_path)
            if self.engine is None:
                return []
            try:
                pv_map, t0 = {}, time.perf_counter()
                with self.engine.analysis(board, chess.engine.Limit(depth=depth, time=time_limit), multipv=len(moves), root_moves=moves) as an:
                    for info in an:
                        if "pv" in info and "score" in info:
                            pv_map[info.get("multipv", 1)] = info
                        if (self.cancel.is_set() or (should_abort and should_abort())) and pv_map:
                            break
                        if (time.perf_counter() - t0) >= time_limit:
                            break
                for idx in sorted(pv_map):
                    pv = pv_map[idx].get("pv", [])
                    if pv:
                        sc = pv_map[idx]["score"].white()
                        cp = sc.score(mate_score=10000)
                        cands.append(EngineCandidate(
                            pv[0], pv[1] if len(pv) >= 2 else None,
                            (cp / 100.0) if cp is not None else 0.0, sc.mate()
                        ))
            except Exception:
                proc_obj = getattr(getattr(self.engine, "protocol", None), "transport", None)
                proc_rc = None
                try:
                    proc_rc = proc_obj.get_returncode() if proc_obj is not None and hasattr(proc_obj, "get_returncode") else None
                except Exception:
                    proc_rc = -1
                if proc_rc is not None:
                    self._kill_unlocked()
        return cands

    def quick_eval_white(self, board: chess.Board) -> float | None:
        info_t = self.quick_eval_details(board)
        return info_t[0] if info_t is not None else None

    def quick_eval_details(self, board: chess.Board) -> tuple | None:
        """
        Trả về (best_white_ev, second_white_ev, best_move_uci, best_white_mate) ở Depth 10 (MultiPV=2)
        để chấm điểm nước đi của đối thủ chính xác tuyệt đối như Chess.com / WintrCat.
        """
        if not board.is_valid() or board.is_game_over():
            return None
        cands = self.search_multipv(board, depth=10, time_limit=0.065, multipv=2)
        if not cands:
            return None
        top = cands[0]
        sec = cands[1] if len(cands) > 1 else top
        return (
            _clamp(top.eval_white, -12.0, 12.0),
            _clamp(sec.eval_white, -12.0, 12.0),
            top.move.uci(),
            top.mate,
        )

    def quick_threat_san(self, board: chess.Board, should_abort=None) -> str:
        if not board.is_valid() or board.is_check() or board.is_game_over():
            return ""
        b_null = board.copy(stack=False)
        try:
            b_null.push(chess.Move.null())
        except Exception:
            return ""
        if not b_null.is_valid() or b_null.is_game_over():
            return ""
        saved_pv = list(getattr(self, "last_top_pv", []))
        try:
            cands = self.search_multipv(b_null, depth=9, time_limit=0.04, multipv=1, should_abort=should_abort)
            if not cands:
                return ""
            top = cands[0]
            opp_sign = 1.0 if b_null.turn == chess.WHITE else -1.0
            opp_mate = (top.mate * opp_sign) if top.mate is not None else None
            opp_ev = top.eval_white * opp_sign
            if (opp_mate is not None and 0 < opp_mate <= 4) or (opp_ev >= 2.2 and (b_null.is_capture(top.move) or b_null.gives_check(top.move))):
                if top.move in b_null.legal_moves:
                    m_tag = f" (M{abs(int(opp_mate))})" if (opp_mate is not None and opp_mate > 0) else ""
                    return f"{b_null.san(top.move)}{m_tag}"
            return ""
        finally:
            self.last_top_pv = saved_pv

    def close(self):
        self.cancel.set()
        if self.lock.acquire(timeout=0.5):
            try:
                self._kill_unlocked()
            finally:
                self.lock.release()
        else:
            self._kill_unlocked()


# ------------------------------------------------------------------------------
# [2.4] MAIA POLICY (Tùy chọn: Move probabilities, Policy logits)
# ------------------------------------------------------------------------------
def _install_builtin_hf_hub_shim(default_model_dir: str):
    """
    Giả lập huggingface_hub bằng urllib.request có sẵn của Python nếu máy chưa cài huggingface-hub
    (Giúp chạy hoàn hảo trên Python 3.15 mà không cần Microsoft Visual C++ 14.0 để build pyyaml).
    """
    try:
        import huggingface_hub
        return
    except ImportError:
        pass
    import types, urllib.request
    hf_mod = types.ModuleType("huggingface_hub")
    hf_utils = types.ModuleType("huggingface_hub.utils")

    class HfHubHTTPError(Exception):
        pass

    class EntryNotFoundError(Exception):
        pass

    class LocalEntryNotFoundError(FileNotFoundError):
        pass

    hf_utils.HfHubHTTPError = HfHubHTTPError
    hf_utils.EntryNotFoundError = EntryNotFoundError
    hf_utils.LocalEntryNotFoundError = LocalEntryNotFoundError
    hf_mod.utils = hf_utils

    def hf_hub_download(repo_id=None, filename=None, subfolder=None, revision=None,
                        cache_dir=None, local_dir=None, local_files_only=False, **kwargs):
        c_dir = str(cache_dir or local_dir or default_model_dir)
        os.makedirs(c_dir, exist_ok=True)
        rel_path = f"{subfolder.strip('/')}/{filename}" if subfolder else str(filename)
        safe_repo = str(repo_id).replace("/", "__")
        dest_dir = os.path.join(c_dir, safe_repo)
        os.makedirs(dest_dir, exist_ok=True)
        dest_path = os.path.join(dest_dir, rel_path.replace("/", os.sep))
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)

        if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 0:
            return dest_path
        for root, _, files in os.walk(c_dir):
            for f in files:
                if f == os.path.basename(rel_path):
                    cand = os.path.join(root, f)
                    if os.path.getsize(cand) > 0:
                        return cand
        if local_files_only:
            raise LocalEntryNotFoundError(f"Offline mode: {rel_path} not found in {c_dir}")

        rev = revision or "main"
        url = f"https://huggingface.co/{repo_id}/resolve/{rev}/{rel_path}"
        tmp_path = dest_path + ".downloading"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as resp, open(tmp_path, "wb") as out_f:
            shutil.copyfileobj(resp, out_f, length=1024 * 256)
        os.replace(tmp_path, dest_path)
        return dest_path

    def snapshot_download(repo_id=None, revision=None, cache_dir=None, local_dir=None,
                          local_files_only=False, **kwargs):
        c_dir = str(cache_dir or local_dir or default_model_dir)
        safe_repo = str(repo_id).replace("/", "__")
        dest_dir = os.path.join(c_dir, safe_repo)
        os.makedirs(dest_dir, exist_ok=True)
        for root, _, files in os.walk(dest_dir):
            for f in files:
                if f.lower().endswith((".pt", ".pth", ".ckpt", ".safetensors", ".bin")):
                    return dest_dir
        if local_files_only:
            raise LocalEntryNotFoundError(f"Offline snapshot not found for {repo_id}")
        api_url = f"https://huggingface.co/api/models/{repo_id}"
        req = urllib.request.Request(api_url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            info = json.loads(resp.read().decode("utf-8"))
        for sib in info.get("siblings", []):
            rfile = sib.get("rfilename", "")
            if rfile and not rfile.startswith("."):
                hf_hub_download(repo_id=repo_id, filename=rfile, revision=revision, cache_dir=c_dir)
        return dest_dir

    hf_mod.hf_hub_download = hf_hub_download
    hf_mod.snapshot_download = snapshot_download
    sys.modules["huggingface_hub"] = hf_mod
    sys.modules["huggingface_hub.utils"] = hf_utils


_INLINE_MAIA_BRIDGE_CODE = r"""
import os, sys, json, math, glob, re, types, shutil, urllib.request
from collections import deque
from functools import lru_cache

os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
_REAL_STDOUT = sys.stdout
sys.stdout = sys.stderr

try:
    import site
    if getattr(sys.flags, "no_site", 0):
        site.main()
    _py_tag = f"Python{sys.version_info.major}{sys.version_info.minor}"
    _py_dot = f"{sys.version_info.major}.{sys.version_info.minor}"
    _la = os.environ.get("LOCALAPPDATA", "")
    _ra = os.environ.get("APPDATA", "")
    for _p in (
        glob.glob(os.path.join(_la, "Python", f"pythoncore-{_py_dot}*", "Lib", "site-packages"))
        + [os.path.join(_la, "Programs", "Python", _py_tag, "Lib", "site-packages")]
        + [os.path.join(_ra, "Python", _py_tag, "site-packages")]
    ):
        if os.path.isdir(_p) and _p not in sys.path:
            site.addsitedir(_p)
except Exception:
    pass

MODEL_DIR = sys.argv[1] if len(sys.argv) > 1 else "maia3_models"

try:
    import huggingface_hub
except ImportError:
    hf_mod = types.ModuleType("huggingface_hub")
    hf_utils = types.ModuleType("huggingface_hub.utils")
    class LocalEntryNotFoundError(FileNotFoundError): pass
    hf_utils.LocalEntryNotFoundError = LocalEntryNotFoundError
    hf_utils.HfHubHTTPError = Exception
    hf_utils.EntryNotFoundError = Exception
    hf_mod.utils = hf_utils
    def hf_hub_download(repo_id=None, filename=None, subfolder=None, revision=None,
                        cache_dir=None, local_dir=None, local_files_only=False, **kwargs):
        c_dir = str(cache_dir or local_dir or MODEL_DIR)
        rel_path = f"{subfolder.strip('/')}/{filename}" if subfolder else str(filename)
        dest_dir = os.path.join(c_dir, str(repo_id).replace("/", "__"))
        dest_path = os.path.join(dest_dir, rel_path.replace("/", os.sep))
        os.makedirs(os.path.dirname(dest_path), exist_ok=True)
        if os.path.isfile(dest_path) and os.path.getsize(dest_path) > 0:
            return dest_path
        for root, _, files in os.walk(c_dir):
            for f in files:
                if f == os.path.basename(rel_path) and os.path.getsize(os.path.join(root, f)) > 0:
                    return os.path.join(root, f)
        if local_files_only:
            raise LocalEntryNotFoundError(rel_path)
        url = f"https://huggingface.co/{repo_id}/resolve/{revision or 'main'}/{rel_path}"
        tmp_p = dest_path + ".downloading"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=120) as r, open(tmp_p, "wb") as f_out:
            shutil.copyfileobj(r, f_out, length=1024 * 256)
        os.replace(tmp_p, dest_path)
        return dest_path
    hf_mod.hf_hub_download = hf_hub_download
    sys.modules["huggingface_hub"] = hf_mod
    sys.modules["huggingface_hub.utils"] = hf_utils

import chess

def _clamp(v, lo, hi): return max(lo, min(hi, v))
def send_json(obj):
    _REAL_STDOUT.write("MAIA_JSON:" + json.dumps(obj) + "\n")
    _REAL_STDOUT.flush()

def main():
    try:
        import torch
        torch.set_num_threads(min(4, max(2, (os.cpu_count() or 4) // 4)))
        try:
            torch.set_flush_denormal(True)
        except Exception:
            pass
        from maia3.uci import load_model, parse_args
        from maia3.model_registry import resolve_checkpoint_path
        from maia3.utils import get_all_possible_moves, mirror_move
        from maia3.dataset import get_historical_tokens, tokenize_board

        @lru_cache(maxsize=4096)
        def _cached_tokenize(fen_str: str):
            return tokenize_board(chess.Board(fen_str))

        os.makedirs(MODEL_DIR, exist_ok=True)
        cfg, tag_ver = None, "79M"
        for _m_spec, _tv in (("maia3-79m", "79M"), ("maia3-23m", "23M"), ("maia3-5m", "5M")):
            try:
                _c = parse_args(["--model", _m_spec, "--device", "cpu"])
                try:
                    _c.checkpoint_path = resolve_checkpoint_path(_c.model_spec, cache_dir=MODEL_DIR, local_files_only=True)
                except Exception:
                    _c.checkpoint_path = resolve_checkpoint_path(_c.model_spec, cache_dir=MODEL_DIR)
                cfg, tag_ver = _c, _tv
                break
            except Exception:
                continue
        if cfg is None:
            raise RuntimeError("Khong tai duoc maia3-79m / maia3-23m / maia3-5m")
        model = load_model(cfg)
        model.eval()
        index = {m: i for i, m in enumerate(get_all_possible_moves())}
        with torch.inference_mode():
            ht0 = deque([_cached_tokenize(chess.STARTING_FEN)], maxlen=8)
            t0 = get_historical_tokens(ht0, cfg, base=180.0, inc=0.0, clk_left_before=180.0, clk_ponder=0.0).unsqueeze(0)
            model(t0, torch.tensor([1900], dtype=torch.long), torch.tensor([1900], dtype=torch.long))
        send_json({"ready": True, "tag": tag_ver})
    except Exception as e:
        send_json({"ready": False, "error": f"{type(e).__name__}: {e}"})
        return

    with torch.inference_mode():
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            if line == "QUIT":
                break
            req_id = 0
            try:
                req = json.loads(line)
                req_id = int(req.get("id", 0))
                init_fen = str(req.get("initial_fen") or req.get("fen") or "startpos").replace("\r", " ").replace("\n", " ").strip()
                if init_fen.lower() in ("", "startpos"):
                    b_c = chess.Board()
                else:
                    try:
                        b_c = chess.Board(init_fen)
                    except Exception:
                        b_c = chess.Board(str(req.get("fen") or chess.STARTING_FEN))
                hist_ucis = req.get("move_history_uci")
                seq_ucis = hist_ucis if isinstance(hist_ucis, list) and hist_ucis else req.get("moves", [])
                for u in seq_ucis:
                    u_s = str(u).strip().lower()
                    if not re.match(r"^[a-h][1-8][a-h][1-8][qrbn]?$", u_s):
                        continue
                    try:
                        mv = chess.Move.from_uci(u_s)
                        if mv in b_c.legal_moves:
                            b_c.push(mv)
                    except Exception:
                        pass
                revs = [b_c.fen()]
                tmp = b_c.copy()
                while tmp.move_stack and len(revs) < 8:
                    tmp.pop()
                    revs.append(tmp.fen())
                ht = deque((_cached_tokenize(f_s) for f_s in reversed(revs)), maxlen=8)
                raw_elo = float(req.get("elo", 2000))
                if req.get("effective_elo") is not None:
                    self_elo = int(_clamp(req.get("effective_elo"), 1100, 2600))
                else:
                    t_e = _clamp(raw_elo, 800.0, 2600.0)
                    if t_e < 2200.0:
                        shift_e = 150.0 + 100.0 * _clamp((2200.0 - t_e) / 1000.0, 0.0, 1.0)
                    else:
                        shift_e = max(0.0, 150.0 * (1.0 - (t_e - 2200.0) / 400.0))
                    self_elo = int(round(_clamp(t_e + shift_e, 1100.0, 2600.0)))
                oppo_elo = int(_clamp(req.get("oppo_elo", self_elo), 1100, 2600))
                total_secs = float(req.get("total_secs", 180.0))
                secs_left = float(req.get("secs_left", 180.0))
                toks = get_historical_tokens(ht, cfg, base=total_secs, inc=0.0, clk_left_before=secs_left, clk_ponder=0.0).unsqueeze(0)
                el_s = torch.tensor([self_elo], dtype=torch.long)
                el_o = torch.tensor([oppo_elo], dtype=torch.long)
                logits, val, _ = model(toks, el_s, el_o)
                black = (b_c.turn == chess.BLACK)
                valid_ucis, idx = [], []
                for m in b_c.legal_moves:
                    u = m.uci()
                    k = mirror_move(u) if black else u
                    if k in index:
                        valid_ucis.append(u)
                        idx.append(index[k])
                if not idx:
                    send_json({"id": req_id, "probs": {}, "logits": {}, "ev": 0.0})
                    continue
                sub_logits = logits.float()[0, idx]
                raw_logits = [round(float(x), 4) for x in sub_logits.tolist()]
                # Calibrated non-greedy softmax temperature (v4.8: never 0/argmax)
                if req.get("temp_eff") is not None:
                    temp = _clamp(float(req.get("temp_eff")), 0.88, 1.38)
                else:
                    raw_p = torch.softmax(sub_logits, dim=-1).tolist()
                    top5_p = sorted([p for p in raw_p if p > 0.0], reverse=True)[:5]
                    ent_n = 0.5
                    if len(top5_p) >= 2:
                        s5 = sum(top5_p) or 1.0
                        ent_n = _clamp(-sum((p / s5) * math.log(max(1e-12, p / s5)) for p in top5_p) / math.log(len(top5_p)), 0.0, 1.0)
                    low_clk = secs_left < 25.0 or (secs_left / max(10.0, total_secs)) < 0.14
                    temp = 1.05 + _clamp((2150.0 - float(self_elo)) / 2600.0, -0.05, 0.12) + 0.18 * max(0.0, ent_n - 0.50) + (0.11 if low_clk else 0.0)
                    if ent_n >= 0.72 or low_clk:
                        temp = max(temp, 1.18)
                    temp = _clamp(temp, 0.88, 1.30)
                probs = [round(float(x), 5) for x in torch.softmax(sub_logits / temp, dim=-1).tolist()]
                wdl = torch.softmax(val.float(), dim=-1)
                ms = float(wdl[0, 2] + 0.5 * wdl[0, 1])
                ws = _clamp((1.0 - ms) if black else ms, 0.005, 0.995)
                ev = round(_clamp(2.6 * math.log(ws / (1.0 - ws)), -9.5, 9.5), 3)
                send_json({"id": req_id, "probs": dict(zip(valid_ucis, probs)), "logits": dict(zip(valid_ucis, raw_logits)), "ev": ev})
            except Exception as err:
                send_json({"id": req_id, "probs": {}, "logits": {}, "ev": None, "error": str(err)})

if __name__ == "__main__":
    main()
"""


class MaiaPolicy:
    """Module chính sách Maia-3 (79M / 23M / 5M): Tích hợp Built-in HF Downloader, LRU Token Cache & Request-ID Sync."""

    def __init__(self):
        self.available = False
        self.ort_sess = None
        self.ort_in_names = []
        self.ort_elo_dtype = np.float32
        self.ort_flip_rank = False
        self.model = self.cfg = None
        self.proc = None
        self.proc_lock = threading.Lock()
        self.index = {}
        self.status_name = "Matilda-Human"
        self.last_load_error = ""
        if _phantom_bridge is not None and hasattr(_phantom_bridge, "resolve_local_maia3_dir"):
            self.model_dir = _phantom_bridge.resolve_local_maia3_dir()
        elif _phantom_bridge is not None:
            self.model_dir = _phantom_bridge.resolve_local_maia3_23m_dir()
        else:
            self.model_dir = os.path.join(BASE_DIR, "maia3_models")
        _install_builtin_hf_hub_shim(self.model_dir)
        self._exec = ThreadPoolExecutor(max_workers=1)
        self._loading = False
        self._infer_busy = False
        self._req_counter = 0
        self._timeout_streak = 0
        self._cache_lock = threading.Lock()
        self._token_cache = OrderedDict()
        self._pred_cache = OrderedDict()

    def start_background_load(self, on_done=None):
        if on_done is not None:
            if not hasattr(self, "_callbacks"):
                self._callbacks = []
            if on_done not in self._callbacks:
                self._callbacks.append(on_done)
        if self.available:
            if on_done is not None:
                try:
                    on_done(True, self.status_name)
                except Exception:
                    pass
            return
        if self._loading:
            return
        self._loading = True

        def _job():
            ok = False
            try:
                ok = self._exec.submit(self._load_sync).result()
            except Exception as e:
                self.last_load_error = f"{type(e).__name__}: {e}"
            finally:
                self._loading = False
            for cb in list(getattr(self, "_callbacks", [])):
                try:
                    cb(ok, self.status_name)
                except Exception:
                    pass

        threading.Thread(target=_job, daemon=True).start()

    def _load_sync(self) -> bool:
        _install_builtin_hf_hub_shim(self.model_dir)
        errors = []
        if not getattr(sys, "frozen", False):
            try:
                import torch
                torch.set_num_threads(min(4, max(2, (os.cpu_count() or 4) // 4)))
                try:
                    torch.set_flush_denormal(True)
                except Exception:
                    pass
                from maia3.uci import load_model, parse_args
                from maia3.model_registry import resolve_checkpoint_path
                from maia3.utils import get_all_possible_moves

                os.makedirs(self.model_dir, exist_ok=True)
                cfg, tag_ver = None, "79M"
                for _ms, _tv in (("maia3-79m", "79M"), ("maia3-23m", "23M"), ("maia3-5m", "5M")):
                    try:
                        _c = parse_args(["--model", _ms, "--device", "cpu"])
                        try:
                            _c.checkpoint_path = resolve_checkpoint_path(_c.model_spec, cache_dir=self.model_dir, local_files_only=True)
                        except Exception:
                            _c.checkpoint_path = resolve_checkpoint_path(_c.model_spec, cache_dir=self.model_dir)
                        cfg, tag_ver = _c, _tv
                        break
                    except Exception:
                        continue
                if cfg is None:
                    raise RuntimeError("Khong nap duoc maia3-79m/23m/5m")
                model = load_model(cfg)
                model.eval()
                self.index = {m: i for i, m in enumerate(get_all_possible_moves())}
                self.cfg, self.model = cfg, model
                self._infer_sync(chess.Board(), 1950, 180.0, 180.0)
                self.available = True
                self.last_load_error = ""
                self.status_name = f"Maia3-{tag_ver}"
                return True
            except Exception as e:
                errors.append(f"Direct({type(e).__name__}: {e})")

        import glob as _glob
        local_app = os.environ.get("LOCALAPPDATA", "")
        user_prof = os.environ.get("USERPROFILE", "")
        py_candidates = [
            sys.executable if not getattr(sys, "frozen", False) else None,
            os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe"),
            os.path.join(BASE_DIR, "venv", "Scripts", "python.exe"),
        ]
        if local_app:
            py_candidates.extend(sorted(_glob.glob(os.path.join(local_app, "Python", "pythoncore-*", "python.exe")), reverse=True))
            py_candidates.extend(sorted(_glob.glob(os.path.join(local_app, "Programs", "Python", "Python*", "python.exe")), reverse=True))
        if user_prof:
            for c_dir in ("miniconda3", "anaconda3"):
                py_candidates.append(os.path.join(user_prof, c_dir, "python.exe"))
        py_candidates.extend([shutil.which("python"), shutil.which("py")])

        seen_py = set()
        for py_exe in py_candidates:
            if not py_exe or not os.path.exists(py_exe):
                continue
            norm_p = os.path.normcase(os.path.abspath(py_exe))
            if norm_p in seen_py:
                continue
            seen_py.add(norm_p)
            proc = None
            try:
                flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                proc = subprocess.Popen(
                    [py_exe, "-u", "-c", _INLINE_MAIA_BRIDGE_CODE, self.model_dir],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=flags
                )
                for _ in range(60):
                    line = proc.stdout.readline()
                    if not line:
                        err_out = ""
                        try:
                            err_lines = (proc.stderr.read() or "").strip().splitlines()
                            if err_lines:
                                err_out = err_lines[-1]
                        except Exception:
                            pass
                        if err_out:
                            errors.append(f"{os.path.basename(py_exe)}: {err_out}")
                        break
                    line = line.strip()
                    if "MAIA_JSON:" in line:
                        js = json.loads(line.split("MAIA_JSON:", 1)[1])
                        if js.get("ready"):
                            self.proc = proc
                            self.available = True
                            self.last_load_error = ""
                            _tag_b = str(js.get("tag") or "79M")
                            self.status_name = f"Maia3-{_tag_b}"
                            return True
                        else:
                            errors.append(f"{os.path.basename(py_exe)}: {js.get('error', 'Bridge init failed')}")
                        break
                proc.kill()
            except Exception as e:
                errors.append(f"{os.path.basename(py_exe)}({e})")
                if proc is not None:
                    try:
                        proc.kill()
                    except Exception:
                        pass

        self.available = False
        self.last_load_error = " | ".join(errors[:3]) if errors else "Không tìm thấy thư viện torch & maia3"
        return False

    def _tokenize_cached(self, fen_str: str):
        with self._cache_lock:
            if fen_str in self._token_cache:
                self._token_cache.move_to_end(fen_str)
                return self._token_cache[fen_str]
        from maia3.dataset import tokenize_board
        tok = tokenize_board(chess.Board(fen_str))
        with self._cache_lock:
            self._token_cache[fen_str] = tok
            self._token_cache.move_to_end(fen_str)
            while len(self._token_cache) > 512:
                self._token_cache.popitem(last=False)
        return tok

    def _infer_sync(self, board: chess.Board, elo: int, secs_left: float, total_secs: float, oppo_elo: int = None):
        if oppo_elo is None:
            oppo_elo = elo
        try:
            from human_logic import compute_effective_maia_elo as _eff_maia_elo_fn, compute_calibrated_maia_temp as _calib_temp_fn
            eff_elo_mapped = int(_eff_maia_elo_fn(elo, 0.0))
        except Exception:
            _calib_temp_fn = None
            _t_e = _clamp(float(elo), 800.0, 2600.0)
            _shift_e = (150.0 + 100.0 * _clamp((2200.0 - _t_e) / 1000.0, 0.0, 1.0)) if _t_e < 2200.0 else max(0.0, 150.0 * (1.0 - (_t_e - 2200.0) / 400.0))
            eff_elo_mapped = int(round(_clamp(_t_e + _shift_e, 1100.0, 2600.0)))

        if self.proc is not None:
            with self.proc_lock:
                if self.proc.poll() is not None:
                    raise RuntimeError("Maia3 bridge process exited")
                self._req_counter += 1
                req_id = self._req_counter
                b_c = board.copy()
                moves = []
                while b_c.move_stack and len(moves) < 8:
                    moves.append(b_c.pop().uci())
                moves.reverse()
                b_root = board.copy()
                while b_root.move_stack:
                    b_root.pop()
                init_fen = b_root.fen()
                full_move_history_uci = [mv.uci() for mv in board.move_stack]
                req = {
                    "id": req_id,
                    "fen": b_c.fen(),
                    "initial_fen": init_fen,
                    "moves": moves,
                    "move_history_uci": full_move_history_uci,
                    "elo": elo,
                    "effective_elo": eff_elo_mapped,
                    "oppo_elo": oppo_elo,
                    "secs_left": secs_left,
                    "total_secs": total_secs
                }
                self.proc.stdin.write(json.dumps(req) + "\n")
                self.proc.stdin.flush()
                for _ in range(8):
                    raw_l = self.proc.stdout.readline()
                    if not raw_l:
                        raise RuntimeError("EOF from Maia3 bridge")
                    raw_l = raw_l.strip()
                    if "MAIA_JSON:" in raw_l:
                        resp = json.loads(raw_l.split("MAIA_JSON:", 1)[-1])
                        if int(resp.get("id", req_id)) == req_id:
                            return resp.get("probs", {}), resp.get("logits", {}), resp.get("ev", None)
                return {}, {}, None

        import torch
        from maia3.dataset import get_historical_tokens
        from maia3.utils import mirror_move
        with torch.inference_mode():
            b_c = board.copy()
            revs = [b_c.fen()]
            while b_c.move_stack and len(revs) < 8:
                b_c.pop()
                revs.append(b_c.fen())
            ht = deque((self._tokenize_cached(f_s) for f_s in reversed(revs)), maxlen=8)
            eff_elo = int(_clamp(eff_elo_mapped, 1100, 2600))
            eff_oppo = int(_clamp(oppo_elo, 1100, 2600))
            toks = get_historical_tokens(ht, self.cfg, base=float(total_secs), inc=0.0, clk_left_before=float(secs_left), clk_ponder=0.0).unsqueeze(0)
            el_s = torch.tensor([eff_elo], dtype=torch.long)
            el_o = torch.tensor([eff_oppo], dtype=torch.long)
            logits, val, _ = self.model(toks, el_s, el_o)
            black = (board.turn == chess.BLACK)
            valid_ucis, idx = [], []
            for m in board.legal_moves:
                u = m.uci()
                mirrored = mirror_move(u) if black else u
                if mirrored in self.index:
                    valid_ucis.append(u)
                    idx.append(self.index[mirrored])
            if not idx:
                return {}, {}, 0.0
            sub_logits = logits.float()[0, idx]
            raw_logits = sub_logits.tolist()
            raw_p = torch.softmax(sub_logits, dim=-1).tolist()
            top5_p = sorted([p for p in raw_p if p > 0.0], reverse=True)[:5]
            ent_n = 0.5
            if len(top5_p) >= 2:
                s5 = sum(top5_p) or 1.0
                ent_n = _clamp(-sum((p / s5) * math.log(max(1e-12, p / s5)) for p in top5_p) / math.log(len(top5_p)), 0.0, 1.0)
            if _calib_temp_fn is not None:
                temp = float(_calib_temp_fn(
                    target_elo=float(elo),
                    normalized_entropy=ent_n,
                    secs_left=float(secs_left),
                    total_secs=float(total_secs),
                    ply=len(board.move_stack),
                ))
            else:
                low_clk = secs_left < 25.0 or (secs_left / max(10.0, total_secs)) < 0.14
                temp = 1.05 + _clamp((2150.0 - float(eff_elo)) / 2600.0, -0.05, 0.12) + 0.18 * max(0.0, ent_n - 0.50) + (0.11 if low_clk else 0.0)
                if ent_n >= 0.72 or low_clk:
                    temp = max(temp, 1.18)
                temp = _clamp(temp, 0.88, 1.30)
            probs = torch.softmax(sub_logits / temp, dim=-1).tolist()
            wdl = torch.softmax(val.float(), dim=-1)
            ms = float(wdl[0, 2] + 0.5 * wdl[0, 1])
            ws = _clamp((1.0 - ms) if black else ms, 0.005, 0.995)
            return dict(zip(valid_ucis, probs)), dict(zip(valid_ucis, raw_logits)), _clamp(2.6 * math.log(ws / (1.0 - ws)), -9.5, 9.5)

    def submit_async(self, board: chess.Board, elo: int = 1950, secs_left: float = 180.0, total_secs: float = 180.0):
        """Chạy Maia-3 bất đồng bộ song song với Stockfish để giảm 45% tổng độ trễ."""
        if not self.available or (self.model is None and self.proc is None):
            return None
        hist_tail = tuple(mv.uci() for mv in board.move_stack[-7:])
        cache_key = (board.board_fen(), int(board.turn), int(elo // 50), hist_tail)
        if not hasattr(self, "_cache_lock"):
            self._cache_lock = threading.Lock()
        if not hasattr(self, "_pred_cache"):
            self._pred_cache = OrderedDict()
        with self._cache_lock:
            if cache_key in self._pred_cache:
                self._pred_cache.move_to_end(cache_key)
                cached_val = self._pred_cache[cache_key]
                return ("CACHED", cached_val)
        if self._infer_busy:
            return None
        self._infer_busy = True
        fut = self._exec.submit(self._infer_sync, board.copy(), elo, secs_left, total_secs)
        fut.add_done_callback(lambda _f: setattr(self, "_infer_busy", False))
        return (cache_key, fut)

    def collect_async(self, token, timeout: float = 0.65):
        if token is None:
            return {}, {}, None
        kind, payload = token
        if kind == "CACHED":
            return payload
        try:
            res = payload.result(timeout=timeout)
            self._timeout_streak = 0
            if res and res[0]:
                with self._cache_lock:
                    self._pred_cache[kind] = res
                    self._pred_cache.move_to_end(kind)
                    while len(self._pred_cache) > 512:
                        self._pred_cache.popitem(last=False)
            return res
        except Exception:
            self._timeout_streak += 1
            proc_dead = (self.proc is not None and self.proc.poll() is not None)
            if proc_dead or self._timeout_streak >= 4:
                if self.proc is not None:
                    try:
                        self.proc.kill()
                    except Exception:
                        pass
                    self.proc = None
                self.available = False
                self._timeout_streak = 0
                self.start_background_load()
            return {}, {}, None
        finally:
            if getattr(payload, "done", lambda: True)() or self.proc is None:
                self._infer_busy = False

    def predict(self, board: chess.Board, elo: int = 1950, secs_left: float = 180.0, total_secs: float = 180.0):
        tok = self.submit_async(board, elo, secs_left, total_secs)
        return self.collect_async(tok, timeout=0.85)

    def close(self):
        if self.proc is not None:
            try:
                self.proc.kill()
            except Exception:
                pass
            self.proc = None
        try:
            self._exec.shutdown(wait=False, cancel_futures=True)
        except Exception:
            pass

Maia3LiteBrain = MaiaPolicy

# ------------------------------------------------------------------------------
# [2.5] MOVE ANALYSIS / HYBRID RERANKER (Matilda Độc lập - Không dính HumanMoveSelector)
# ------------------------------------------------------------------------------
class HybridReranker:
    """
    Kết hợp đánh giá của StockfishCore và MaiaPolicy (arXiv:2606.25176v3).
    Hoàn toàn độc lập: Chỉ gọi ChessUtils, KHÔNG phụ thuộc vào HumanMoveSelector.
    """
    _rng = random.Random()
    _style_vec = np.zeros(32, dtype=np.float32)
    _style_sigma = 0.0
    _proj_rng = np.random.RandomState(26062517)
    _MOVE_U, _, _MOVE_VT = np.linalg.svd(_proj_rng.randn(32, 12), full_matrices=False)
    _MOVE_PROJ = _MOVE_U.T.astype(np.float32)

    @classmethod
    def reset_player_style_embedding(cls):
        """
        Khởi tạo Vector DNA Phong cách Cá nhân (85% DNA cố định + 15% biến thiên theo ván):
        Sử dụng seed xác định theo số thứ tự ván đấu (_games_played) để không bị reset ngoài ý muốn.
        """
        dna_12d = np.array([-0.18, 0.58, 0.40, -0.10, 0.28, -0.05, 0.38, 0.35, -0.45, 0.28, 0.25, 0.72], dtype=np.float32)
        base_32d = np.tanh(dna_12d @ cls._MOVE_PROJ)
        game_seed = 202605 + getattr(HumanMoveSelector, "_games_played", 0) * 97
        local_rng = random.Random(game_seed)
        noise_32d = np.array([local_rng.gauss(0.0, 0.15) for _ in range(32)], dtype=np.float32)
        raw = 0.85 * base_32d + 0.15 * noise_32d
        nrm = float(np.linalg.norm(raw))
        cls._style_vec = (raw / nrm) if nrm > 1e-5 else base_32d

    @staticmethod
    def _win_prob(my_ev: float, my_mate: int | None) -> float:
        if my_mate is not None:
            return 0.999 if my_mate > 0 else 0.001
        return 1.0 / (1.0 + math.exp(-0.40 * _clamp(my_ev, -12.0, 12.0)))

    @classmethod
    def encode_move_fingerprint_32d(cls, board: chess.Board, move: chess.Move, phase: str) -> np.ndarray:
        p = board.piece_at(move.from_square)
        pt = p.piece_type if p else chess.PAWN
        us = board.turn
        ff, fr = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        adv = ((tr - fr) if us == chess.WHITE else (fr - tr)) / 7.0
        lat = abs(tf - ff) / 7.0
        dist = math.hypot(tf - ff, tr - fr) / 9.9
        is_cap = 1.0 if board.is_capture(move) else 0.0
        is_chk = 1.0 if board.gives_check(move) else 0.0
        is_cas = 1.0 if board.is_castling(move) else 0.0
        to_ctr = 1.0 if move.to_square in CENTER_SQUARES else (0.5 if move.to_square in EXTENDED_CENTER else 0.0)
        is_pawn_push = 1.0 if (pt == chess.PAWN and adv > 0 and not is_cap) else 0.0
        victim = board.piece_at(move.to_square)
        is_q_trade = 1.0 if (pt == chess.QUEEN and victim and victim.piece_type == chess.QUEEN) else 0.0
        is_dev = 1.0 if (phase == "OPENING" and pt in (chess.KNIGHT, chess.BISHOP) and adv > 0) else 0.0
        is_heavy = 1.0 if pt in (chess.ROOK, chess.QUEEN) else 0.0
        flank = 1.0 if (pt == chess.PAWN and tf in (0, 1, 6, 7) and adv > 0) else 0.0

        f12 = np.array([adv, lat, dist, is_cap, is_chk, is_cas, to_ctr, is_pawn_push, is_q_trade, is_dev, is_heavy, flank], dtype=np.float32)
        phi = np.tanh(f12 @ cls._MOVE_PROJ)
        nrm = float(np.linalg.norm(phi))
        return (phi / nrm) if nrm > 1e-5 else phi

    @classmethod
    def compute_matilda_policy(cls, board: chess.Board, engine_cands: list, maia_logits: dict,
                               phase: str, target_elo: int, secs_left: float, match_total_secs: float) -> dict:
        legal = list(board.legal_moves)
        if not legal:
            return {}
        sign = 1.0 if board.turn == chess.WHITE else -1.0

        base_logits = {}
        if maia_logits:
            for m in legal:
                base_logits[m.uci()] = float(maia_logits.get(m.uci(), -3.5))
        else:
            for m in legal:
                base_logits[m.uci()] = ChessUtils.score_positional_prior(board, m, phase) * 2.2

        sorted_prior = sorted(base_logits.items(), key=lambda x: x[1], reverse=True)
        prior_rank = {u: rk + 1 for rk, (u, _) in enumerate(sorted_prior)}
        max_prior_l = sorted_prior[0][1]

        eng_map = {}
        for rk, (mv, pd, rev, mate) in enumerate(engine_cands):
            my_ev = rev * sign
            my_m = None if mate is None else mate * sign
            eng_map[mv.uci()] = (rk + 1, my_ev, my_m, cls._win_prob(my_ev, my_m))

        best_eng_ev = max((v[1] for v in eng_map.values()), default=0.0)
        best_eng_w = max((v[3] for v in eng_map.values()), default=0.5)

        cand_ucis = list(dict.fromkeys(list(eng_map.keys()) + [u for u, _ in sorted_prior[:16]]))[:22]

        log_b = math.log1p(max(30.0, match_total_secs)) / math.log1p(600.0)
        clk_ratio = _clamp(secs_left / max(30.0, match_total_secs), 0.05, 1.0)
        elo_norm = _clamp((target_elo - 1200.0) / 1650.0, 0.05, 1.15)
        alpha_search = (0.85 + 2.75 * (elo_norm ** 1.35)) * (0.72 + 0.28 * log_b) * (0.70 + 0.30 * math.sqrt(clk_ratio))

        if len(eng_map) >= 2:
            evs = sorted([v[1] for v in eng_map.values()], reverse=True)
            spread_gate = 1.18 if (evs[0] - evs[1]) >= 0.45 else 0.92
        else:
            spread_gate = 1.0

        final_logits = dict(base_logits)
        for u in cand_ucis:
            mv_obj = chess.Move.from_uci(u)
            if mv_obj not in board.legal_moves:
                continue
            p_rk = prior_rank.get(u, 16)
            p_gap = max_prior_l - base_logits[u]
            is_p_top1 = 1.0 if p_rk == 1 else 0.0

            phi32 = cls.encode_move_fingerprint_32d(board, mv_obj, phase)
            style_delta = (cls._style_sigma / math.sqrt(32.0)) * float(np.dot(phi32, cls._style_vec))

            if u in eng_map:
                e_rk, my_ev, my_m, w_i = eng_map[u]
                cpl = max(0.0, best_eng_ev - my_ev)
                dw = max(0.0, best_eng_w - w_i)
                is_e_top1 = 1.0 if e_rk == 1 else 0.0

                synergy = 0.32 * is_e_top1 + (0.24 if (e_rk <= 2 and p_rk <= 2) else 0.0)
                loss_pen = alpha_search * spread_gate * (2.65 * dw + 0.42 * min(4.0, cpl))
                if my_m is not None and my_m > 0:
                    synergy += 2.20 / max(1, abs(my_m))
                elif my_m is not None and my_m < 0:
                    loss_pen += 5.50
                if target_elo >= 1650 and cpl > 0.30 and ChessUtils.leaves_piece_hanging(board, mv_obj):
                    loss_pen += 1.65 * elo_norm

                delta_i = synergy - loss_pen + style_delta - 0.04 * min(3.0, p_gap) * (1.0 - is_p_top1)
            else:
                unscored_pen = alpha_search * (0.55 + 0.12 * min(6, p_rk))
                delta_i = style_delta - unscored_pen

            final_logits[u] = base_logits[u] + delta_i

        m_max = max(final_logits.values())
        exps = {u: math.exp(_clamp(l_val - m_max, -25.0, 25.0)) for u, l_val in final_logits.items()}
        z_sum = sum(exps.values()) or 1.0
        return {u: v / z_sum for u, v in exps.items()}


MatildaResidualReranker = HybridReranker


# ------------------------------------------------------------------------------
# [2.6] HUMAN SIMULATION & GAME REVIEW LAYER (Tách biệt khỏi Lõi Engine)
# ------------------------------------------------------------------------------
class HumanMoveSelector:
    """
    Lớp Mô phỏng Hành vi Con người & Game Review (Chỉ chạy sau khi có kết quả từ Brain):
    - Tủ Khai Cuộc cá nhân (HUMAN_OPENING_BOOK)
    - MonkFish Simplification (Đổi quân khi dẫn trước, giữ phức tạp khi thua)
    - Phân loại nước đi Chess.com (!!, !, 📖, ★, ✓, ?!, ?, ??) & Tôm sai lầm đối thủ
    - Thời gian suy nghĩ theo Trạng thái Bàn cờ: Time(!!) > Time(!) > Time(★) > Time(📖)
    """
    _rng = random.Random()
    _last_ponder_uci = None
    _prev_think_s = 1.2
    _prev_my_eval = 0.0
    _tilt = 0.0
    _games_played = 0
    _session_fatigue = 0.0
    _persona = {"speed": 1.0, "sd_k": 0.42, "premove_bias": 1.0}
    _tactical_shield_left = 0
    _tactical_shield_source = ""
    _tactical_shield_applied_pos = ""
    _tactical_shield_active_for_pos = (False, 0, "")
    _tactical_shield_triggered_pos = ""

    last_move_meta = {
        "sym": "★", "tag": "Tốt nhất", "color": "#22c55e",
        "alt_sym": "✓", "alt_tag": "Tốt", "state_desc": ""
    }

    HUMAN_OPENING_BOOK = PERSONAL_OPENING_BOOK
    _repertoire_ext = None
    _repertoire_mtime = 0.0

    @classmethod
    def get_book_entry(cls, b_key: str):
        rep_p = os.path.join(BASE_DIR, "repertoire.json")
        try:
            if os.path.isfile(rep_p):
                mt = os.path.getmtime(rep_p)
                if cls._repertoire_ext is None or mt != cls._repertoire_mtime:
                    with open(rep_p, "r", encoding="utf-8") as f:
                        cls._repertoire_ext = json.load(f)
                    cls._repertoire_mtime = mt
        except Exception:
            pass
        src_map = cls._repertoire_ext if isinstance(cls._repertoire_ext, dict) else cls.HUMAN_OPENING_BOOK
        raw = src_map.get(b_key)
        if raw is None:
            return None
        if isinstance(raw, dict):
            return raw.get("moves", []), float(raw.get("tol", 0.95)), bool(raw.get("engine_ok", True))
        return raw, 0.95, True

    detect_game_phase = staticmethod(ChessUtils.detect_game_phase)
    _is_threatened = staticmethod(ChessUtils.is_threatened)
    leaves_piece_hanging = classmethod(lambda cls, b, m: ChessUtils.leaves_piece_hanging(b, m))
    is_fast_reflex_position = staticmethod(ChessUtils.is_fast_reflex_position)
    compute_board_tension = staticmethod(ChessUtils.compute_board_tension)

    @classmethod
    def reset_session_persona(cls):
        cls._games_played += 1
        cls._last_ponder_uci = None
        cls._prev_think_s = cls._rng.uniform(0.8, 1.4)
        cls._prev_my_eval = 0.0
        cls._tilt = 0.0
        cls._tactical_shield_left = 0
        cls._tactical_shield_source = ""
        cls._tactical_shield_applied_pos = ""
        cls._tactical_shield_active_for_pos = (False, 0, "")
        cls._tactical_shield_triggered_pos = ""
        if cls._games_played >= 3 and (cls._games_played % 4 == 0 or cls._rng.random() < 0.22):
            cls._session_fatigue = cls._rng.uniform(0.22, 0.45)
        else:
            cls._session_fatigue = cls._rng.uniform(-0.06, 0.14)
        cls._persona = {
            "speed": _clamp(cls._rng.lognormvariate(0.0, 0.14), 0.78, 1.25),
            "sd_k": _clamp(cls._rng.uniform(0.34, 0.52), 0.34, 0.52),
            "premove_bias": _clamp(cls._rng.uniform(0.85, 1.20), 0.85, 1.20),
        }
        HybridReranker.reset_player_style_embedding()

    @classmethod
    def _detect_true_bait_move(cls, board: chess.Board, move: chess.Move, cp_loss: float) -> float:
        """
        Mô phỏng 2-ply có kiểm tra tính hợp lệ (loại bỏ sai số quân bị ghim và bỏ ngoại lệ vic_val >= 500):
        1. Nước đi `move` đã được Stockfish xác nhận mạnh (cp_loss <= 0.14).
        2. Đặt quân vào ô mà đối phương có nước ăn HỢP LỆ (`legal_moves`) nhìn như lời vật chất.
        3. Sau khi đối phương ăn (`board.push(opp_cap)`), ta có nước phản kích hợp lệ (`my_reply`)
           thu lại vật chất một cách AN TOÀN (ô ăn lại không bị đối phương ăn tiếp hoặc đổi lời ròng >= 180 cp).
        """
        if cp_loss > 0.14:
            return 0.0
        us = board.turn
        them = not us
        mover = board.piece_at(move.from_square)
        if not mover or mover.piece_type == chess.KING:
            return 0.0
        mover_val = PIECE_VALUES.get(mover.piece_type, 100)
        cap_p = board.piece_at(move.to_square)
        captured_val = PIECE_VALUES.get(cap_p.piece_type, 0) if cap_p else (100 if board.is_en_passant(move) else 0)

        if captured_val >= mover_val - 50:
            return 0.0

        board.push(move)
        try:
            if board.is_check():
                return 0.0
            legal_captures = [
                opp_m for opp_m in board.legal_moves
                if opp_m.to_square == move.to_square and board.is_capture(opp_m)
            ]
            if not legal_captures:
                return 0.0

            legal_captures.sort(
                key=lambda m: PIECE_VALUES.get(board.piece_at(m.from_square).piece_type, 100) if board.piece_at(m.from_square) else 100
            )
            opp_cap = legal_captures[0]
            atk_p = board.piece_at(opp_cap.from_square)
            atk_val = PIECE_VALUES.get(atk_p.piece_type, 100) if atk_p else 100

            defended_pseudo = board.is_attacked_by(us, move.to_square)
            looks_like_loss = (not defended_pseudo) or (mover_val - atk_val >= 180)
            if not looks_like_loss:
                return 0.0

            board.push(opp_cap)
            try:
                net_loss_if_taken = mover_val - captured_val
                has_safe_punishment = False

                for my_reply in board.legal_moves:
                    if board.is_capture(my_reply):
                        vic = board.piece_at(my_reply.to_square)
                        vic_val = PIECE_VALUES.get(vic.piece_type, 0) if vic else 0
                        my_atk = board.piece_at(my_reply.from_square)
                        my_atk_val = PIECE_VALUES.get(my_atk.piece_type, 100) if my_atk else 100
                        if vic_val >= net_loss_if_taken - 20:
                            board.push(my_reply)
                            opp_can_recap = any(
                                m_op.to_square == my_reply.to_square and board.is_capture(m_op)
                                for m_op in board.legal_moves
                            )
                            is_mate_now = board.is_checkmate()
                            board.pop()
                            if is_mate_now or (not opp_can_recap) or (vic_val - my_atk_val >= net_loss_if_taken):
                                has_safe_punishment = True
                                break
                    elif board.gives_check(my_reply):
                        board.push(my_reply)
                        is_mate_now = board.is_checkmate()
                        board.pop()
                        if is_mate_now:
                            has_safe_punishment = True
                            break

                if not has_safe_punishment:
                    return 0.0
                return 0.72 if mover_val >= 320 else 0.42
            finally:
                board.pop()
        finally:
            board.pop()

    @classmethod
    def score_personal_dna(cls, board: chess.Board, move: chess.Move, phase: str, my_eval: float = 0.0, cp_loss: float = 0.0) -> tuple:
        """He so phong cach tinh gon: chi uu tien nguyen ly co vua chuan (doi quan khi thang, giu phuc tap khi thua, Outpost Ma) khi cp_loss <= 0.12."""
        prior_sc = ChessUtils.score_positional_prior(board, move, phase)
        p = board.piece_at(move.from_square)
        if not p or cp_loss > 0.14:
            return (prior_sc, 0.0, False)
        us, them, pt = board.turn, not board.turn, p.piece_type
        victim = board.piece_at(move.to_square)
        is_cap = board.is_capture(move)
        v_val = PIECE_VALUES.get(victim.piece_type, 100) if victim else 0
        a_val = PIECE_VALUES.get(pt, 100)
        dna_sc = 0.0
        my_king = board.king(us)
        king_under_fire = board.is_check()
        if my_king is not None and not king_under_fire:
            k_zone = chess.BB_KING_ATTACKS[my_king] | chess.BB_SQUARES[my_king]
            king_under_fire = sum(1 for sq_k in chess.scan_forward(k_zone) if board.is_attacked_by(them, sq_k)) >= 2

        if is_cap and victim:
            if my_eval >= 2.20:
                if pt == chess.QUEEN and victim.piece_type == chess.QUEEN:
                    dna_sc += 0.24
                elif v_val >= 320 and abs(v_val - a_val) <= 50:
                    dna_sc += 0.16
            elif my_eval <= -1.20 and not king_under_fire:
                if pt == chess.QUEEN and victim.piece_type == chess.QUEEN:
                    dna_sc -= 0.24
                elif pt == chess.ROOK and victim.piece_type == chess.ROOK:
                    dna_sc -= 0.14
        elif (not is_cap) and (not king_under_fire) and ChessUtils.is_threatened(board, move.from_square, us):
            dna_sc += 0.14
        if pt == chess.KNIGHT:
            out_bonus, _ = cls._evaluate_knight_outpost(board, move)
            dna_sc += min(0.22, out_bonus * 0.50)
        if board.gives_check(move) and cp_loss <= 0.08:
            dna_sc += 0.10
        return (prior_sc, max(-0.26, min(0.26, dna_sc)), False)

    @classmethod
    def _evaluate_knight_outpost(cls, board: chess.Board, move: chess.Move) -> tuple:
        """
        Kiểm tra Outpost Mã chuẩn lý thuyết trên bàn cờ SAU khi đi (`board.push(move)`):
        - Kiểm tra Tốt đối phương bắt Mã bằng `board.legal_moves` (loại bỏ Tốt địch đang bị ghim).
        - Kiểm tra Tốt đồng minh bảo vệ Mã KHÔNG bị ghim tuyệt đối vào Vua mình.
        """
        us = board.turn
        them = not us
        p = board.piece_at(move.from_square)
        if not p or p.piece_type != chess.KNIGHT:
            return (0.0, False)

        tf, tr = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        if tf in (0, 7):
            return (0.0, False)
        if not ((us == chess.WHITE and tr in (4, 5)) or (us == chess.BLACK and tr in (2, 3))):
            return (0.0, False)

        board.push(move)
        try:
            legal_enemy_pawn_cap = any(
                m_op.to_square == move.to_square and board.piece_at(m_op.from_square) == chess.Piece(chess.PAWN, them)
                for m_op in board.legal_moves
            )
            if legal_enemy_pawn_cap:
                return (0.0, False)

            pawn_supported = any(
                board.piece_at(sq_s) == chess.Piece(chess.PAWN, us) and not board.is_pinned(us, sq_s)
                for sq_s in board.attackers(us, move.to_square)
            )
            if not pawn_supported:
                return (0.12, False)

            chaser_rank = (tr + 2) if us == chess.WHITE else (tr - 2)
            stop_rank = (tr + 1) if us == chess.WHITE else (tr - 1)
            can_be_chased = False
            if 0 <= chaser_rank <= 7 and 0 <= stop_rank <= 7:
                for adj_f in (tf - 1, tf + 1):
                    if 0 <= adj_f <= 7:
                        sq_from = chess.square(adj_f, chaser_rank)
                        sq_to = chess.square(adj_f, stop_rank)
                        if chess.Move(sq_from, sq_to) in board.legal_moves and board.piece_at(sq_from) == chess.Piece(chess.PAWN, them):
                            can_be_chased = True
                            break

            if can_be_chased:
                return (0.18, False)

            bonus = 0.46 if tf in (2, 3, 4, 5) else 0.34
            return (bonus, bonus >= 0.44)
        finally:
            board.pop()

    @classmethod
    def score_human_style(cls, board: chess.Board, move: chess.Move, phase: str, my_eval: float = 0.0, cp_loss: float = 0.0) -> float:
        prior_sc, dna_sc, _ = cls.score_personal_dna(board, move, phase, my_eval, cp_loss)
        return prior_sc + dna_sc

    @staticmethod
    def expected_points(ev_pawns: float, mate: int | None = None) -> float:
        """
        Mô hình Xác suất thắng Kỳ vọng (Expected Points E in [0.0, 1.0]) chuẩn Lichess / WintrCat / Chess.com:
        E(cp) = 1 / (1 + exp(-0.00368208 * cp))
        """
        if mate is not None:
            if mate > 0:
                return max(0.960, 1.0 - 0.002 * min(15, abs(mate)))
            return min(0.040, 0.002 * min(15, abs(mate)))
        return 1.0 / (1.0 + math.exp(-0.368208 * _clamp(ev_pawns, -15.0, 15.0)))

    @staticmethod
    def compute_move_accuracy(ep_before: float, ep_after: float) -> float:
        """
        Công thức tính Độ chính xác nước đi (Accuracy % từ 0..100%) chính thức của Lichess & WintrCat:
        Accuracy% = 103.1668 * exp(-0.04354 * winPercentLost) - 3.1669
        """
        win_pct_lost = max(0.0, (ep_before - ep_after) * 100.0)
        acc = 103.1668 * math.exp(-0.04354 * win_pct_lost) - 3.1669
        return _clamp(acc, 0.0, 100.0)

    @classmethod
    def _is_true_wintrcat_sacrifice(cls, board: chess.Board, move: chess.Move) -> bool:
        """
        Thuật toán Danger Levels & SEE Sacrifice chuẩn WintrCat/freechess:
        Kiểm tra nước đi có thực sự thí quân (cho phép đối phương ăn lời ròng >= 180 cp theo SEE)
        mà không phải là đổi quân ngang giá!
        """
        mover_p = board.piece_at(move.from_square)
        if not mover_p or mover_p.piece_type == chess.KING:
            return False
        cap_p = board.piece_at(move.to_square)
        captured_val = PIECE_VALUES.get(cap_p.piece_type, 0) if cap_p else (100 if board.is_en_passant(move) else 0)

        board.push(move)
        try:
            max_opp_see_gain = 0
            for opp_m in board.legal_moves:
                if not board.is_capture(opp_m):
                    continue
                victim = board.piece_at(opp_m.to_square)
                if not victim or PIECE_VALUES.get(victim.piece_type, 0) < 320:
                    continue
                see_g = ChessUtils.see_capture_gain(board, opp_m)
                if see_g > max_opp_see_gain:
                    max_opp_see_gain = see_g
            return (max_opp_see_gain - captured_val) >= 180
        finally:
            board.pop()

    @classmethod
    def classify_chesscom_move(cls, board: chess.Board, chosen_c, best_c, gap: float, is_book: bool = False, second_c=None) -> tuple:
        """
        Bộ phân loại nước đi chuẩn 10 cấp độ của Chess.com & WintrCat (freechess):
        - Brilliant (!!): Thí quân qua kiểm định SEE + ep_loss <= 0.020 + Thế cờ không thua (0.44 <= ep_chosen) & chưa thắng trắng trước đó (ep_best <= 0.92).
        - Great (!)     : Nước đi tốt duy nhất (ep_gap >= 0.16) hoặc cứu vãn thế cờ từ thua sang cân bằng/thắng.
        - Best (★)      : Nước #1 của Engine hoặc ep_loss <= 0.005 (0 - 0.5% Win%).
        - Excellent (✓) : 0.005 < ep_loss <= 0.020 (0.5 - 2.0% Win%).
        - Good (👍)     : 0.020 < ep_loss <= 0.050 (2.0 - 5.0% Win%).
        - Miss (✖)      : Đang có Mate hoặc thắng rõ (ep_best >= 0.78, ep_gap >= 0.14) mà đánh rơi lợi thế.
        - Inaccuracy (?!): 0.050 < ep_loss <= 0.100 (5.0 - 10.0% Win%).
        - Mistake (?)   : 0.100 < ep_loss <= 0.200 (10.0 - 20.0% Win%).
        - Blunder (??)  : ep_loss > 0.200 (>= 20.0% Win%) hoặc đi vào Mate âm.
        """
        if is_book:
            return ("📖", "Sách", "#d97706")
        if chosen_c is None or best_c is None:
            return ("★", "Tốt nhất", "#22c55e")

        n_legal = board.legal_moves.count()
        if n_legal == 1:
            return ("□", "Bắt buộc", "#94a3b8")

        m = chosen_c.move
        ep_best = cls.expected_points(best_c.my_raw_ev, best_c.my_mate)
        ep_chosen = cls.expected_points(chosen_c.my_raw_ev, chosen_c.my_mate)
        ep_loss = max(0.0, ep_best - ep_chosen)
        ep_second = cls.expected_points(second_c.my_raw_ev, second_c.my_mate) if second_c else max(0.0, ep_best - 0.22)
        ep_gap = max(0.0, ep_best - ep_second)

        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and m.to_square == last_m.to_square and board.is_capture(m))

        # 1. Nước đi Xuất thần (!! Brilliant) - Chuẩn WintrCat & Chess.com (Không đòi hỏi ep_gap cao)
        if (not is_recap) and ep_loss <= 0.020 and 0.44 <= ep_chosen:
            sec_mate_v = second_c.my_mate if second_c else None
            mate_bril_ok = (
                (best_c.my_mate is None and ep_best <= 0.92)
                or (best_c.my_mate is not None and best_c.my_mate >= 3 and (sec_mate_v is None or sec_mate_v < 0) and ep_second <= 0.80)
            )
            if mate_bril_ok and cls._is_true_wintrcat_sacrifice(board, m):
                return ("!!", "Xuất thần", "#06b6d4")

        # 2. Nước đi Xuất sắc (! Great Move) - Nước duy nhất giữ ưu thế hoặc cứu vãn ván cờ
        is_only_good_move = (ep_gap >= 0.16 and 0.25 <= ep_chosen <= 0.92)
        is_saving_move = (ep_best >= 0.46 and ep_second <= 0.34 and ep_gap >= 0.12)
        if second_c is not None and (not is_recap) and (m == best_c.move or ep_loss <= 0.008) and (is_only_good_move or is_saving_move) and n_legal >= 3:
            return ("!", "Xuất sắc", "#3b82f6")

        # 3. Nước đi Tốt nhất (★ Best), Tuyệt vời (✓ Excellent), Tốt (👍 Good)
        if m == best_c.move or ep_loss <= 0.005:
            return ("★", "Tốt nhất", "#22c55e")
        if ep_loss <= 0.020:
            return ("✓", "Tuyệt vời", "#84cc16")
        if ep_loss <= 0.050:
            return ("👍", "Tốt", "#65a30d")

        # 4. Bỏ lỡ cơ hội thắng / Bỏ lỡ Mate (✖ Miss)
        missed_mate = (best_c.my_mate is not None and best_c.my_mate > 0 and (chosen_c.my_mate is None or chosen_c.my_mate <= 0))
        missed_tactical_win = (ep_best >= 0.76 and ep_gap >= 0.14 and ep_loss >= 0.090 and 0.35 <= ep_chosen <= 0.62)
        if missed_mate or missed_tactical_win:
            return ("✖", "Bỏ lỡ", "#f43f5e")

        # 5. Hơi yếu (?! Inaccuracy), Sai lầm (? Mistake), Ngớ ngẩn (?? Blunder)
        if chosen_c.my_mate is not None and chosen_c.my_mate < 0 and (best_c.my_mate is None or best_c.my_mate >= 0):
            return ("??", "Ngớ ngẩn", "#ef4444")
        if ep_loss <= 0.100:
            return ("?!", "Hơi yếu", "#eab308")
        if ep_loss <= 0.200:
            return ("?", "Sai lầm", "#f97316")
        return ("??", "Ngớ ngẩn", "#ef4444")

    @classmethod
    def evaluate_opponent_last_move(cls, board: chess.Board, prev_info, cur_white_ev: float, cur_white_mate: int | None = None) -> tuple:
        """
        Chấm điểm nước vừa đi của Đối thủ bằng đúng hệ quy chiếu WintrCat / Chess.com:
        prev_info có thể là float (prev_white_ev) hoặc tuple (best_white_ev, second_white_ev, best_uci, best_white_mate).
        """
        if not board.move_stack:
            return ("", None, "", "", 0.0)
        last_m = board.peek()
        u_str = last_m.uci()
        if prev_info is None:
            return (f"[Địch: {u_str} (★ Tốt nhất)] ", last_m, "★", "#22c55e", 0.0)

        if isinstance(prev_info, tuple):
            prev_white_ev, sec_white_ev, best_uci, prev_white_mate = prev_info
        else:
            prev_white_ev = float(prev_info)
            sec_white_ev = prev_white_ev
            best_uci = ""
            prev_white_mate = None

        opp_is_white = (board.turn == chess.BLACK)
        sign_opp = 1 if opp_is_white else -1
        opp_ev_before = prev_white_ev * sign_opp
        opp_sec_before = sec_white_ev * sign_opp
        opp_ev_after = cur_white_ev * sign_opp
        opp_mate_before = (prev_white_mate * sign_opp) if prev_white_mate is not None else None
        opp_mate_after = (cur_white_mate * sign_opp) if cur_white_mate is not None else None

        # Nếu đối thủ đi đúng nước #1 của Stockfish tại thế cờ trước đó -> ep_loss = 0.0
        played_engine_top1 = bool(best_uci and u_str == best_uci)
        opp_cp_loss = 0.0 if played_engine_top1 else max(0.0, opp_ev_before - opp_ev_after)

        ep_before = cls.expected_points(opp_ev_before, opp_mate_before)
        ep_sec_before = cls.expected_points(opp_sec_before, None)
        ep_after = ep_before if played_engine_top1 else cls.expected_points(opp_ev_after, opp_mate_after)
        ep_loss = max(0.0, ep_before - ep_after)
        ep_gap = max(0.0, ep_before - ep_sec_before)
        acc_opp = cls.compute_move_accuracy(ep_before, ep_after)

        # Kiểm tra xem đối thủ có vừa đi nước Sách, Xuất thần (!!), hay Xuất sắc (!) không
        b_before = board.copy()
        b_before.pop()
        n_legal_opp = b_before.legal_moves.count()
        prev_last_m = b_before.peek() if b_before.move_stack else None
        is_opp_recap = bool(prev_last_m and last_m.to_square == prev_last_m.to_square and b_before.is_capture(last_m))
        b_key_opp = b_before.board_fen() + (" w" if b_before.turn == chess.WHITE else " b")
        in_book = (board.fullmove_number <= 12 and ep_loss <= 0.015) or any(u == u_str for u, _ in cls.HUMAN_OPENING_BOOK.get(b_key_opp, []))

        if n_legal_opp == 1:
            sym, tag, col = ("□", "Bắt buộc", "#94a3b8")
        elif in_book and board.fullmove_number <= 12:
            sym, tag, col = ("📖", "Sách", "#d97706")
        elif (not is_opp_recap) and ep_loss <= 0.020 and 0.44 <= ep_after <= 0.92 and opp_mate_before is None and cls._is_true_wintrcat_sacrifice(b_before, last_m):
            sym, tag, col = ("!!", "Xuất thần!", "#06b6d4")
        elif (not is_opp_recap) and (played_engine_top1 or ep_loss <= 0.008) and ep_gap >= 0.16 and 0.25 <= ep_after <= 0.92 and n_legal_opp >= 3:
            sym, tag, col = ("!", "Xuất sắc!", "#3b82f6")
        elif played_engine_top1 or ep_loss <= 0.005:
            sym, tag, col = ("★", "Tốt nhất", "#22c55e")
        elif ep_loss <= 0.020:
            sym, tag, col = ("✓", "Tuyệt vời", "#84cc16")
        elif ep_loss <= 0.050:
            sym, tag, col = ("👍", "Tốt", "#65a30d")
        elif ((opp_mate_before is not None and opp_mate_before > 0 and (opp_mate_after is None or opp_mate_after <= 0))
              or (ep_before >= 0.76 and ep_gap >= 0.14 and ep_loss >= 0.090 and 0.35 <= ep_after <= 0.62)):
            sym, tag, col = ("✖", "Bỏ lỡ!", "#f43f5e")
        elif opp_mate_after is not None and opp_mate_after < 0 and (opp_mate_before is None or opp_mate_before >= 0):
            sym, tag, col = ("??", "Ngớ ngẩn!", "#ef4444")
        elif ep_loss <= 0.100:
            sym, tag, col = ("?!", "Hơi yếu", "#eab308")
        elif ep_loss <= 0.200:
            sym, tag, col = ("?", "Sai lầm", "#f97316")
        else:
            sym, tag, col = ("??", "Ngớ ngẩn!", "#ef4444")

        loss_s = f" -{opp_cp_loss:.1f}" if (ep_loss >= 0.050 and opp_cp_loss >= 0.30) else f" {acc_opp:.0f}%"
        return (f"[Địch: {u_str} ({sym} {tag}{loss_s})] ", last_m, sym, col, acc_opp)

    @classmethod
    def analyze_board_state_complexity(cls, board: chess.Board, cs: list, gap: float, phase: str, matched_p: bool) -> tuple:
        us = board.turn
        them = not us
        mv_num = board.fullmove_number

        entropy = 0.0
        if len(cs) >= 2:
            best_ev = cs[0].my_raw_ev
            exps = [math.exp(_clamp(-2.8 * max(0.0, best_ev - c.my_raw_ev), -12.0, 0.0)) for c in cs[:6]]
            z = sum(exps) or 1.0
            probs = [e / z for e in exps]
            entropy = -sum(p * math.log(max(1e-6, p)) for p in probs)

        in_check = board.is_check()
        threatened_major = sum(
            1 for sq in chess.SQUARES
            if board.color_at(sq) == us and PIECE_VALUES.get(board.piece_type_at(sq), 0) >= 320 and ChessUtils.is_threatened(board, sq, us)
        )

        my_king = board.king(us)
        king_danger = 0.0
        if my_king is not None:
            king_zone = chess.BB_KING_ATTACKS[my_king] | chess.BB_SQUARES[my_king]
            for sq in chess.scan_forward(king_zone):
                if board.is_attacked_by(them, sq):
                    king_danger += 0.22

        t = ChessUtils.compute_board_tension(board)
        out_of_book_pause = (6 <= mv_num <= 10 and phase == "MIDDLEGAME" and not matched_p)

        mult = 0.75 + 0.65 * entropy + 0.55 * t + min(0.75, king_danger)
        reason = "Chuẩn"

        if in_check and board.legal_moves.count() >= 3:
            mult += 0.45
            reason = "Bị chiếu"
        elif threatened_major >= 1 and not matched_p:
            mult += 0.55
            reason = "Bị đe dọa"
        elif entropy >= 1.05 and phase == "MIDDLEGAME":
            mult += 0.65
            reason = "Nhiều hướng"
        elif out_of_book_pause:
            mult += 0.40
            reason = "Lập kế hoạch"
        elif not matched_p and mv_num > 6 and t >= 0.45:
            mult += 0.30
            reason = "Tính biến"

        return (_clamp(mult, 0.55, 3.60), reason)

    @classmethod
    def estimate_pacing(cls, board: chess.Board, m: chess.Move, ponder: chess.Move,
                        gap: float, phase: str, secs_left: float = 180.0,
                        match_total_secs: float = 180.0, policy_probs: dict = None,
                        is_book: bool = False, move_sym: str = "★", cs: list = None,
                        is_signature_move: bool = False) -> tuple:
        last_m = board.peek() if board.move_stack else None
        legal_moves = list(board.legal_moves)
        n_legal = len(legal_moves)
        is_cap = bool(m and board.is_capture(m))
        recap = bool(last_m and m and m.to_square == last_m.to_square and is_cap)
        recap_count = sum(1 for lm in legal_moves if last_m and lm.to_square == last_m.to_square and board.is_capture(lm)) if last_m else 0
        matched_p = bool(last_m and cls._last_ponder_uci and last_m.uci() == cls._last_ponder_uci)
        cls._last_ponder_uci = ponder.uci() if ponder else None
        mv_num = board.fullmove_number
        is_bullet_1p = (match_total_secs <= 65.0)
        is_blitz_3p = (match_total_secs <= 195.0)

        # 0. Chế độ Sinh tồn khi đồng hồ còn dưới 15 giây (Kích hoạt ở mọi nước đi)
        if secs_left < 15.0:
            s = _clamp(cls._rng.lognormvariate(math.log(0.30), 0.25), 0.18, 0.48)
            cls._prev_think_s = s
            return f"Siêu tốc {s:.1f}s", f"{s:.1f}s"

        # 1. Nước đi hợp lệ duy nhất trên bàn cờ
        if n_legal == 1:
            low_b, high_b = (0.25, 0.62) if is_blitz_3p else (0.32, 0.78)
            s = _clamp(cls._rng.lognormvariate(math.log((low_b + high_b) * 0.46), 0.22), low_b, high_b)
            cls._prev_think_s = 0.25 * cls._prev_think_s + 0.75 * s
            return f"Bắt buộc {s:.1f}s", f"{s:.1f}s"

        # 2. Tủ Khai Cuộc Cá Nhân
        if is_book or move_sym == "📖":
            base_bk = 0.58 if is_blitz_3p else 0.82
            s = _clamp(cls._rng.lognormvariate(math.log(base_bk), 0.28), 0.35, 1.35 if is_blitz_3p else 1.75)
            cls._prev_think_s = s
            return f"Tủ cá nhân {s:.1f}s", f"{s:.1f}s"

        # 3. Phân biệt "Ăn lại hiển nhiên" và "Ăn lại có tính toán"
        if recap and not is_signature_move:
            if recap_count == 1 and gap >= 0.85:
                low_r, high_r = (0.30, 0.72) if is_blitz_3p else (0.38, 0.90)
                s = _clamp(cls._rng.lognormvariate(math.log((low_r + high_r) * 0.47), 0.24), low_r, high_r)
                cls._prev_think_s = 0.25 * cls._prev_think_s + 0.75 * s
                return f"Phản xạ {s:.1f}s", f"{s:.1f}s"
            elif gap >= 0.35:
                low_r, high_r = (0.58, 1.28) if is_blitz_3p else (0.75, 1.65)
                s = _clamp(cls._rng.lognormvariate(math.log((low_r + high_r) * 0.48), 0.26), low_r, high_r)
                cls._prev_think_s = 0.30 * cls._prev_think_s + 0.70 * s
                return f"Ăn lại {s:.1f}s", f"{s:.1f}s"

        # 4. Đoán trúng nước Ponder hoặc đang trong Chuỗi Kế Hoạch (_plan_chain_left)
        if matched_p and not is_signature_move and not board.is_check():
            low_p, high_p = (0.45, 1.15) if is_blitz_3p else (0.55, 1.38)
            s = _clamp(cls._rng.lognormvariate(math.log((low_p + high_p) * 0.46), 0.26), low_p, high_p)
            cls._prev_think_s = 0.25 * cls._prev_think_s + 0.75 * s
            return f"Đã tính trước {s:.1f}s", f"{s:.1f}s"
        if getattr(cls, "_plan_chain_left", 0) > 0 and not board.is_check() and ChessUtils.compute_board_tension(board) < 0.65:
            cls._plan_chain_left -= 1
            low_p, high_p = (0.50, 1.25) if is_blitz_3p else (0.62, 1.50)
            s = _clamp(cls._rng.lognormvariate(math.log((low_p + high_p) * 0.47), 0.25), low_p, high_p)
            cls._prev_think_s = 0.25 * cls._prev_think_s + 0.75 * s
            return f"Theo kế hoạch {s:.1f}s", f"{s:.1f}s"

        # 5. Khi đồng hồ còn dưới 35 giây
        if secs_left < 35.0:
            s = _clamp(cls._rng.lognormvariate(math.log(0.58), 0.28), 0.30, 1.15)
            cls._prev_think_s = s
            return f"Gấp {s:.1f}s", f"{s:.1f}s"

        # 6. System 2: Phân tích độ phức tạp bàn cờ & Nhịp ngâm ý tưởng cá nhân (chỉ ngâm khi còn >= 50s)
        state_mult, state_reason = cls.analyze_board_state_complexity(board, cs or [], gap, phase, matched_p)
        if is_signature_move and secs_left >= 50.0:
            state_mult *= cls._rng.uniform(1.15, 1.30)
            state_reason = "Ý tưởng riêng"

        if is_bullet_1p:
            u_curve = 0.38 + 0.52 * math.exp(-((mv_num - 16.0) ** 2) / (2.0 * (9.5 ** 2)))
            tc_scale = _clamp(secs_left / 50.0, 0.40, 1.05)
            best_min_floor = 0.25
            best_max_cap = min(2.40, max(0.80, secs_left * 0.06))
        elif is_blitz_3p:
            u_curve = 0.85 + 1.30 * math.exp(-((mv_num - 17.0) ** 2) / (2.0 * (10.5 ** 2)))
            tc_scale = _clamp(secs_left / 145.0, 0.55, 1.20)
            best_min_floor = 0.48 if phase != "OPENING" else 0.38
            best_max_cap = min(11.50, max(2.60, secs_left * 0.11))
        else:
            u_curve = 1.35 + 2.35 * math.exp(-((mv_num - 18.0) ** 2) / (2.0 * (11.5 ** 2)))
            tc_scale = _clamp((match_total_secs / 180.0) ** 0.45, 1.00, 1.85) * _clamp(secs_left / 180.0, 0.60, 1.25)
            best_min_floor = 0.85 if phase != "OPENING" else 0.60
            best_max_cap = min(22.00, max(5.00, secs_left * 0.14))

        type_mod = 0.75 if is_cap else (0.68 if matched_p else 1.05)
        mean_best = max(best_min_floor, u_curve * state_mult * type_mod * tc_scale * cls._persona["speed"] * (1.0 - 0.12 * cls._tilt))

        sd = 0.28 + 0.52 * mean_best
        sigma = math.sqrt(math.log(1.0 + (sd / mean_best) ** 2))
        mu = math.log(mean_best) - 0.5 * (sigma ** 2)
        sampled_best = cls._rng.lognormvariate(mu, sigma)

        if (not matched_p) and state_mult >= 1.52 and secs_left >= 55.0 and cls._rng.random() < 0.34:
            sampled_best *= cls._rng.uniform(1.65, 2.45)
            cls._plan_chain_left = cls._rng.randint(1, 3)

        s = _clamp(0.12 * cls._prev_think_s + 0.88 * sampled_best, best_min_floor, max(best_min_floor + 0.5, best_max_cap))
        cls._prev_think_s = s

        if s >= 4.5:
            tag = f"Nghĩ sâu ({state_reason})"
        elif s >= 2.0:
            tag = state_reason if state_reason != "Chuẩn" else "Suy nghĩ"
        elif s <= 0.9:
            tag = "Nhịp nhanh"
        else:
            tag = state_reason
        return f"{tag} {s:.1f}s", f"{s:.1f}s"

    @classmethod
    def select_move(cls, board: chess.Board, candidates: list, human_mode: int = 1,
                    elo_limit=None, secs_left: float = 180.0,
                    match_total_secs: float = 180.0, maia_probs: dict = None,
                    maia_logits: dict = None, matilda_probs: dict = None):
        if not candidates:
            return None, None, None, 0.0, 0.0, None, "", "", False
        sign = 1.0 if board.turn == chess.WHITE else -1.0
        maia_probs = maia_probs or {}
        phase = ChessUtils.detect_game_phase(board)
        mode_str = "BOT" if str(elo_limit).upper() == "BOT" else "HUMAN"
        eff_elo = 2600 if mode_str == "BOT" else 2300

        if matilda_probs is None:
            matilda_probs = HybridReranker.compute_matilda_policy(
                board, candidates, maia_logits or {}, phase, eff_elo, secs_left, match_total_secs
            )

        q_cand_map = {mv.uci()[:4]: (mv, pd, rev, mate) for mv, pd, rev, mate in candidates if mv.promotion == chess.QUEEN}
        cs = []
        seen_ucis = set()
        for idx_raw, (mv, pd, rev, mate) in enumerate(candidates):
            my_ev = rev * sign
            my_m = None if mate is None else mate * sign
            if mv.promotion and mv.promotion != chess.QUEEN:
                q_mv = chess.Move(mv.from_square, mv.to_square, promotion=chess.QUEEN)
                causes_stalemate = False
                if q_mv in board.legal_moves:
                    board.push(q_mv)
                    causes_stalemate = board.is_stalemate()
                    board.pop()
                q_info = q_cand_map.get(mv.uci()[:4])
                q_ev = (q_info[2] * sign) if q_info else -99.0
                if (my_m is not None and my_m > 0) or causes_stalemate or (idx_raw == 0 and my_ev - q_ev >= 0.50):
                    pass
                elif q_info is not None:
                    mv, pd, rev, mate = q_info
                    my_ev = rev * sign
                    my_m = None if mate is None else mate * sign
            u = mv.uci()
            if u in seen_ucis:
                continue
            seen_ucis.add(u)
            hp = maia_probs.get(u, 0.0)
            mp = matilda_probs.get(u, hp)
            cs.append(_Cand(mv, pd, _clamp(rev, -10.0, 10.0), mate, my_ev, my_m, hp, mp))

        cs.sort(key=lambda c: (999.0 if (c.my_mate is not None and c.my_mate > 0) else (-999.0 if (c.my_mate is not None and c.my_mate < 0) else c.my_raw_ev)), reverse=True)
        best = cs[0]

        pos_key = f"{board.board_fen()}_{int(board.turn)}"
        if getattr(cls, "_last_eval_pos_key", None) != pos_key:
            cls._last_eval_pos_key = pos_key
            if best.my_raw_ev - cls._prev_my_eval <= -1.4:
                cls._tilt = min(1.0, cls._tilt + 0.35)
            else:
                cls._tilt = max(0.0, cls._tilt * 0.80)
            cls._prev_my_eval = best.my_raw_ev

        second = cs[1] if len(cs) > 1 else None
        gap = abs(best.my_raw_ev - second.my_raw_ev) if (second and best.my_mate is None and second.my_mate is None) else 9.9
        chosen, is_sub, is_book = best, False, False
        is_signature_move = False
        mv_num = board.fullmove_number
        pos_rng = random.Random(hash((board.board_fen(), int(board.turn), cls._games_played)))

        # 1. Tu Khai Cuoc Co Dinh (Vienna/Evans + Dragon/Benko/Marshall + Fixed Counters toi nuoc 12)
        if human_mode >= 1 and mv_num <= 12 and not board.is_check():
            b_key = board.board_fen() + (" w" if board.turn == chess.WHITE else " b")
            entry = cls.get_book_entry(b_key)
            if entry is not None and gap < 1.35:
                book_opts, entry_tol, eng_ok = entry
                if mode_str != "BOT" or eng_ok:
                    book_tol = min(0.35, entry_tol) if mode_str == "BOT" else entry_tol
                    b_moves, b_weights = [], []
                    cand_map = {c.move.uci(): c for c in cs}
                    for u_str, w_prob in book_opts:
                        mv_b = chess.Move.from_uci(u_str)
                        is_pawn_gambit = (board.piece_type_at(mv_b.from_square) == chess.PAWN)
                        if mv_b in board.legal_moves and (is_pawn_gambit or not ChessUtils.leaves_piece_hanging(board, mv_b)):
                            if u_str in cand_map and (best.my_raw_ev - cand_map[u_str].my_raw_ev) <= book_tol:
                                mem_mult = ADAPTIVE_MEM.get_opening_weight_mult(b_key, u_str)
                                b_moves.append(cand_map[u_str])
                                b_weights.append(max(0.05, float(w_prob) * mem_mult))
                    if b_moves:
                        chosen = pos_rng.choices(b_moves, weights=b_weights, k=1)[0]
                        is_sub = (chosen.move != best.move)
                        is_book = True

        last_m = board.peek() if board.move_stack else None
        obvious_recap = bool(last_m and best.move.to_square == last_m.to_square and board.is_capture(best.move) and gap >= 0.75)
        ep_best = cls.expected_points(best.my_raw_ev, best.my_mate)

        # Luon cap nhat/tieu thu Khien Chien Thuat (!! / !) cho vi tri hien tai, ke ca khi di book/ep buoc/an lai!
        early_shield = (board.fullmove_number <= 20)
        shield_pos_key = f"{board.board_fen()}_{int(board.turn)}_{board.fullmove_number}"
        if human_mode >= 1:
            if shield_pos_key != cls._tactical_shield_applied_pos:
                cls._tactical_shield_applied_pos = shield_pos_key
                if cls._tactical_shield_left > 0:
                    rem_now = cls._tactical_shield_left
                    src_now = cls._tactical_shield_source or "!"
                    cls._tactical_shield_left -= 1
                    if cls._tactical_shield_left == 0:
                        cls._tactical_shield_source = ""
                    cls._tactical_shield_active_for_pos = (True, rem_now, src_now)
                else:
                    cls._tactical_shield_active_for_pos = (False, 0, "")
            tact_shield, tact_rem, tact_src = cls._tactical_shield_active_for_pos
        else:
            tact_shield, tact_rem, tact_src = (False, 0, "")
        any_shield = early_shield or tact_shield

        # 2. CHON NUOC: HUMAN 2300 (Maia3-23M Peak) vs ENGINE SF19 Max Styled
        if (not is_book) and human_mode >= 1 and len(cs) > 1 and board.legal_moves.count() > 1 and not obvious_recap:
            best_h_prior = max(best.human_prob, best.matilda_prob)
            if mode_str == "BOT":
                # ENGINE SF19: Chi linh hoat chon Top-2 khi gap <= 0.08 (ngang ngua tuyet doi) de tao bat trac chien thuat
                is_tactically_forced = (best.my_mate is not None and best.my_mate > 0) or (gap > 0.08)
            else:
                is_tactically_forced = (
                    (best.my_mate is not None and best.my_mate > 0 and abs(best.my_mate) <= 4)
                    or (gap >= 1.15 and best_h_prior >= 0.25)
                )
            if is_tactically_forced:
                chosen = best
            else:
                allow_inacc = False
                if mode_str == "BOT":
                    max_cp_loss, max_ep_loss = 0.08, 0.012
                elif tact_shield:
                    # Khien Chien Thuat (!! 5 nuoc / ! 3 nuoc) -> siet chat tuyet doi
                    max_cp_loss, max_ep_loss = (0.12, 0.016) if board.is_check() else (0.15, 0.020)
                elif early_shield:
                    # Khien chuan xac 20 nuoc dau (<= 20 nuoc dau)
                    max_cp_loss, max_ep_loss = (0.14, 0.020) if board.is_check() else (0.18, 0.025)
                elif board.is_check():
                    max_cp_loss, max_ep_loss = 0.16, 0.022
                else:
                    max_cp_loss, max_ep_loss = 0.25, 0.035
                    if (phase == "MIDDLEGAME" or len(cs) >= 4) and best.my_raw_ev > -1.50 and pos_rng.random() < 0.14:
                        max_cp_loss, max_ep_loss = 0.60, 0.075
                        allow_inacc = True

                safe_cands, safe_weights, sig_flags = [], [], []
                has_maia = bool(maia_probs)

                for idx_c, c in enumerate(cs[:5]):
                    if c.my_mate is not None and c.my_mate < 0:
                        continue
                    cp_loss = max(0.0, best.my_raw_ev - c.my_raw_ev)
                    ep_c = cls.expected_points(c.my_raw_ev, c.my_mate)
                    ep_loss = max(0.0, ep_best - ep_c)

                    if idx_c > 0:
                        if cp_loss > max_cp_loss or ep_loss > max_ep_loss:
                            continue
                        if ChessUtils.leaves_piece_hanging(board, c.move):
                            continue

                    prior_sc, dna_only_sc, is_sig = cls.score_personal_dna(
                        board, c.move, phase, best.my_raw_ev, cp_loss=cp_loss
                    )

                    if mode_str == "BOT":
                        sharp_bonus = 0.30 if (board.gives_check(c.move) or board.is_capture(c.move)) else 0.0
                        w = math.exp(-1.1 * idx_c - 10.0 * cp_loss + sharp_bonus + 0.35 * dna_only_sc)
                    elif has_maia:
                        prior_p = max(0.020, 0.82 * c.human_prob + 0.18 * c.matilda_prob)
                        cp_pen = 4.20 if any_shield else (1.90 if allow_inacc else 2.85)
                        w = (prior_p ** 1.15) * math.exp(0.15 * prior_sc + 0.30 * dna_only_sc - cp_pen * cp_loss)
                    else:
                        prior_p = max(0.025, c.matilda_prob)
                        cp_pen_fb = 4.00 if any_shield else 2.60
                        w = (prior_p ** 1.05) * math.exp(0.30 * dna_only_sc - cp_pen_fb * cp_loss - 0.18 * idx_c)

                    safe_cands.append(c)
                    safe_weights.append(max(0.001, w))
                    sig_flags.append(is_sig)

                if len(safe_cands) > 1:
                    chosen_idx = pos_rng.choices(range(len(safe_cands)), weights=safe_weights, k=1)[0]
                    chosen = safe_cands[chosen_idx]
                    is_sub = (chosen.move != best.move)
                    is_signature_move = sig_flags[chosen_idx]
                else:
                    chosen = best
                    is_signature_move = sig_flags[0] if sig_flags else False

        alt = best if chosen.move != best.move else second
        sym, tag_vi, hex_col = cls.classify_chesscom_move(board, chosen, best, gap, is_book=is_book, second_c=second)
        shield_pos_key_post = f"{board.board_fen()}_{int(board.turn)}_{board.fullmove_number}"
        if human_mode >= 1 and shield_pos_key_post != cls._tactical_shield_triggered_pos and sym in ("!!", "!"):
            cls._tactical_shield_triggered_pos = shield_pos_key_post
            if sym == "!!":
                cls._tactical_shield_left = max(cls._tactical_shield_left, 5)
                cls._tactical_shield_source = "!!"
            elif sym == "!" and cls._tactical_shield_left < 3:
                cls._tactical_shield_left = 3
                cls._tactical_shield_source = "!"
        if mode_str == "HUMAN" and is_signature_move and sym in ("★", "✓", "👍"):
            tag_vi = f"{tag_vi} • Cá tính"
        if tact_shield:
            tag_vi = f"{tag_vi} • Khiên {tact_src} ({tact_rem}n)"
        alt_sym, alt_tag, _ = cls.classify_chesscom_move(board, alt, best, gap, is_book=False, second_c=second) if alt else ("", "", "")
        cls.last_move_meta = {
            "sym": sym, "tag": tag_vi, "color": hex_col,
            "alt_sym": alt_sym, "alt_tag": alt_tag
        }
        ps, st = cls.estimate_pacing(
            board, chosen.move, chosen.ponder, gap, phase, secs_left, match_total_secs,
            matilda_probs or maia_probs, is_book=is_book, move_sym=sym, cs=cs,
            is_signature_move=is_signature_move
        )
        return chosen.move, (alt.move if alt else None), chosen.ponder, chosen.clamped_ev, (alt.clamped_ev if alt else chosen.clamped_ev), chosen.mate, ps, st, is_sub


# ------------------------------------------------------------------------------
# [2.7] CHESS BRAIN (Bộ điều phối trung tâm: 2 Chế độ HUMAN & BOT)
# ------------------------------------------------------------------------------
class ChessBrain:
    """
    Bộ điều phối phân tích trung tâm với 2 Chế độ:
    - Chế độ Shiro von Muzio: Kết hợp Maia3-79M + Brain-Soul-Arm + Phong cách / PGN + Bộ 4 thế tủ Gambit (King's/Smith-Morra & Stafford/Budapest) + Stockfish Guardrail.
    - Chế độ BOT     : Thuần Stockfish + Giả lập nhịp (Không dùng Maia3, 100% sức mạnh SF).
    """

    def __init__(self, saved_path: str = ""):
        self.sf_core = StockfishCore()
        self.maia = MaiaPolicy()
        self.human_logic = HumanLogicEngine(
            db_stats_provider=ADAPTIVE_MEM.get_personal_learning_stats,
            mistake_provider=ADAPTIVE_MEM.get_mistake,
            phase_feedback_provider=ADAPTIVE_MEM.get_phase_feedback,
            mood_provider=ADAPTIVE_MEM.load_mood_state,
            mood_saver=ADAPTIVE_MEM.save_mood_state,
            opponent_weakness_provider=ADAPTIVE_MEM.get_opponent_weakness_profile,
            gambit_weight_provider=ADAPTIVE_MEM.get_gambit_branch_weights,
        )
        self.elo_limit = "PERSONAL"
        self._last_opp_sym = ""
        self._last_opp_ep_loss = 0.0
        self._last_opp_eval_drop = 0.0
        self._last_opp_maia_probs = {}
        self.last_blunder_double_take = False
        self.last_is_fast_reflex = False
        self.last_mouse_urgency = 1.15
        self.last_alt_hover_move = None
        self.last_delay_breakdown = ""
        self.last_arm_command = None
        self.last_tempted_bad_move = ""
        self.last_cursor_style = "normal"
        self.last_bark_text = ""
        self.last_bark_typing_s = 0.0
        self.last_is_memory_avoid = False
        self.last_is_post_blunder_shock = False
        self.last_memory_retention = 0.0
        self.last_memory_motif_tag = ""
        self.last_milestone_tag = ""
        self.last_muscle_memory_tier = "NONE"
        self.last_offer_draw = False
        self.last_neural_tag_vi = ""
        self._neural_sleep_note = ""
        if getattr(self.human_logic, "neural", None) is not None:
            try:
                _saved_ns = ADAPTIVE_MEM.load_neural_state()
                if _saved_ns:
                    self.human_logic.neural.load_dict(_saved_ns)
                    _last_ts = float(_saved_ns.get("last_played_at", 0.0) or 0.0)
                    _sleep_nc = self.human_logic.neural.apply_sleep_consolidation(_last_ts)
                    if _sleep_nc.get("consolidated"):
                        _sleep_db = ADAPTIVE_MEM.consolidate_sleep_memory(_last_ts)
                        self._neural_sleep_note = (
                            f"Ngủ {_sleep_nc.get('hours_slept', 0):.1f}h · gia cố {_sleep_db.get('boosted', 0)} bẫy"
                        )
                        ADAPTIVE_MEM.save_neural_state(self.human_logic.neural.to_dict())
            except Exception:
                pass
        self._prefetch_cache = {}
        self._prefetch_lock = threading.Lock()
        self.maia.start_background_load()
        if saved_path:
            self.load_engine(saved_path)

    @property
    def engine_id_name(self) -> str:
        has_sf = (self.sf_core.engine is not None or bool(self.sf_core.engine_path))
        if str(self.elo_limit).upper() == "BOT":
            return "Pure-SF + HumanSim" if has_sf else "Chưa nạp SF"
        if self.maia.available and has_sf:
            return f"{self.maia.status_name}+SF19"
        if self.maia.available:
            return self.maia.status_name
        if has_sf:
            return "Matilda+SF"
        return "Chưa nạp SF"

    @engine_id_name.setter
    def engine_id_name(self, val):
        pass

    def _on_maia_loaded(self, ok: bool, name: str):
        pass

    @property
    def engine(self):
        return self.sf_core.engine

    @property
    def last_error(self) -> str:
        return self.sf_core.last_error

    @property
    def cancel(self):
        return self.sf_core.cancel

    @property
    def using_stockfish(self) -> bool:
        return self.sf_core.engine is not None or bool(self.sf_core.engine_path) or self.maia.available

    def load_engine(self, sf_path: str) -> bool:
        self.maia.start_background_load(on_done=self._on_maia_loaded)
        ok = self.sf_core.load_engine(sf_path)
        return ok or self.maia.available

    def set_last_opp_review(self, opp_sym: str = "", opp_acc: float = 100.0, opp_eval_drop: float = 0.0):
        self._last_opp_sym = str(opp_sym or "")
        self._last_opp_ep_loss = max(0.0, min(0.65, (100.0 - float(opp_acc)) / 260.0))
        self._last_opp_eval_drop = max(0.0, float(opp_eval_drop or 0.0))

    def set_strength(self, mode_val):
        _mv = str(mode_val).upper()
        self.elo_limit = "BOT" if _mv == "BOT" else "PERSONAL"
        self.sf_core.cancel.set()

    def clear_hash_on_new_game(self):
        HumanMoveSelector.reset_session_persona()
        self.human_logic.reset_for_new_game()
        with self._prefetch_lock:
            self._prefetch_cache.clear()
        self.sf_core.clear_hash()

    def has_prefetch(self, board: chess.Board) -> bool:
        pkey = (board.board_fen(), int(board.turn), int(board.castling_rights))
        with self._prefetch_lock:
            return pkey in self._prefetch_cache

    def quick_eval_white(self, board: chess.Board) -> float | None:
        return self.sf_core.quick_eval_white(board)

    def prefetch_responses(self, board: chess.Board, opp_cands: list, should_abort=None):
        """Smart Pondering: Tinh truoc Top-2 nuoc doi thu o Depth sau khi dang doi."""
        if not opp_cands or not self.using_stockfish:
            return
        for cand in opp_cands[:2]:
            if should_abort and should_abort():
                return
            mv = cand.move
            if mv not in board.legal_moves:
                continue
            b_next = board.copy(stack=False)
            b_next.push(mv)
            if b_next.is_game_over() or not b_next.is_valid():
                continue
            pkey = (b_next.board_fen(), int(b_next.turn), int(b_next.castling_rights))
            with self._prefetch_lock:
                if pkey in self._prefetch_cache:
                    continue
            d_pre = 22 if _popcount(b_next.occupied) <= 8 else 17
            c_pre = self.sf_core.search_multipv(b_next, depth=d_pre, time_limit=0.35, multipv=5, should_abort=should_abort)
            if c_pre and not (should_abort and should_abort()):
                pv_pre = list(getattr(self.sf_core, "last_top_pv", []))
                with self._prefetch_lock:
                    if len(self._prefetch_cache) > 24:
                        self._prefetch_cache.clear()
                    self._prefetch_cache[pkey] = (c_pre, pv_pre)

    def analyze(self, board: chess.Board, human_mode: int = 0,
                secs_left: float = 180.0, match_total_secs: float = 180.0, should_abort=None) -> AnalysisResult:
        if board.is_game_over() or not board.is_valid():
            return AnalysisResult()

        is_bot_mode = (str(self.elo_limit).upper() == "BOT")
        if is_bot_mode:
            eff_elo = 2600
        else:
            try:
                _cfg_elo = int(load_config().get("personal_elo", load_config().get("human_elo", 2050)))
            except Exception:
                _cfg_elo = 2050
            eff_elo = int(_clamp(_cfg_elo, 1100, 2500))

        maia_probs, maia_logits, maia_ev = {}, {}, None
        maia_token = None

        if human_mode >= 1 and not is_bot_mode and self.maia.available:
            maia_token = self.maia.submit_async(
                board, elo=eff_elo, secs_left=secs_left, total_secs=match_total_secs
            )

        pkey = (board.board_fen(), int(board.turn), int(board.castling_rights))
        cands, pv_moves = [], []
        if human_mode >= 1:
            with self._prefetch_lock:
                hit = self._prefetch_cache.pop(pkey, None)
            if hit is not None:
                cands, pv_moves = list(hit[0]), list(hit[1])

        if not cands:
            n_legal = board.legal_moves.count()
            n_occ = _popcount(board.occupied)
            is_reflex = ChessUtils.is_fast_reflex_position(board)
            is_sharp = board.is_check() or (ChessUtils.compute_board_tension(board) >= 0.48)

            if n_legal == 1:
                t_lim, d_lim, mpv = 0.03, 8, 1
            elif human_mode == 0:
                t_lim, d_lim, mpv = 0.16, 13, 2
            elif n_occ <= 8:
                t_lim, d_lim, mpv = (0.32 if secs_left >= 25.0 else 0.15), (24 if is_bot_mode else 22), 4
            elif is_bot_mode:
                if is_reflex:
                    t_lim, d_lim, mpv = 0.10, 13, 2
                elif is_sharp and secs_left >= 30.0:
                    t_lim, d_lim, mpv = 0.50, 19, 3
                else:
                    t_lim, d_lim, mpv = 0.36, 18, 3
            else:
                if secs_left < 18.0 or is_reflex:
                    t_lim, d_lim, mpv = 0.08, 11, 4
                elif secs_left < 45.0:
                    t_lim, d_lim, mpv = 0.16, 13, 6
                elif is_sharp:
                    t_lim, d_lim, mpv = 0.34, 16, 8
                else:
                    t_lim, d_lim, mpv = 0.26, 15, 8

            cands = self.sf_core.search_multipv(board, depth=d_lim, time_limit=t_lim, multipv=mpv, should_abort=should_abort)
            pv_moves = list(getattr(self.sf_core, "last_top_pv", []))

        if maia_token is not None:
            m_to = 0.25 if secs_left < 20.0 else (0.60 if secs_left < 45.0 else 0.90)
            maia_probs, maia_logits, maia_ev = self.maia.collect_async(maia_token, timeout=m_to)

        if not cands:
            sign = 1.0 if board.turn == chess.WHITE else -1.0
            if maia_probs:
                base_ev = maia_ev if maia_ev is not None else 0.0
                for rk, (u, _) in enumerate(sorted(maia_probs.items(), key=lambda x: x[1], reverse=True)[:4]):
                    mv_o = chess.Move.from_uci(u)
                    if mv_o in board.legal_moves:
                        cands.append(EngineCandidate(mv_o, None, base_ev - rk * 0.12 * sign, None))
            else:
                cands = ChessUtils.fallback_tactical_candidates(board)

        if not cands:
            return AnalysisResult()

        sign_s = 1.0 if board.turn == chess.WHITE else -1.0
        sorted_true = sorted(
            cands,
            key=lambda c: (
                999.0 if (c.mate is not None and c.mate * sign_s > 0)
                else (-999.0 if (c.mate is not None and c.mate * sign_s < 0) else c.eval_white * sign_s)
            ),
            reverse=True
        )
        t_best = sorted_true[0]
        t_sec = sorted_true[1] if len(sorted_true) > 1 else t_best
        t_best_ev = _clamp(t_best.eval_white, -12.0, 12.0)
        t_sec_ev = _clamp(t_sec.eval_white, -12.0, 12.0)
        t_best_uci = t_best.move.uci()
        t_best_mate = t_best.mate

        self.last_alt_hover_move = None
        self.last_blunder_double_take = False
        self.last_is_fast_reflex = False
        self.last_mouse_urgency = 1.15

        if human_mode == 0:
            self._opp_turn_t0 = time.perf_counter()
            self._last_opp_cands = {c.move.uci(): rk for rk, c in enumerate(sorted_true[:4])}
            self._last_opp_maia_probs = dict(maia_probs) if isinstance(maia_probs, dict) else {}
            ev1 = _clamp(t_best.eval_white, -10.0, 10.0)
            ev2 = _clamp(t_sec.eval_white, -10.0, 10.0)
            HumanMoveSelector.last_move_meta = {"sym": "★", "tag": "Dự đoán", "color": "#f87171"}
            return AnalysisResult(
                best_move=t_best.move, alt_move=(t_sec.move if t_sec.move != t_best.move else None),
                ponder_move=t_best.ponder, eval_white=ev1, alt_eval_white=ev2,
                mate=t_best.mate, candidates=sorted_true, pv_moves=pv_moves,
                true_best_ev=t_best_ev, true_second_ev=t_sec_ev,
                true_best_uci=t_best_uci, true_best_mate=t_best_mate
            )

        phase = ChessUtils.detect_game_phase(board)

        # CHE DO SHIRO VON MUZIO: Maia3-79M + Brain-Soul-Arm + 4 the tu Gambit + Stockfish Guardrail
        if (not is_bot_mode) and maia_logits:
            b_key = board.board_fen() + (" w" if board.turn == chess.WHITE else " b")
            bk_entry = HumanMoveSelector.get_book_entry(b_key)
            bk_ucis = [u for u, _ in bk_entry[0]] if bk_entry else []
            opp_think_s = None
            opp_prob = None
            if board.move_stack:
                t_o0 = getattr(self, "_opp_turn_t0", None)
                if t_o0 is not None:
                    opp_think_s = max(0.3, min(45.0, time.perf_counter() - t_o0))
                opp_map = getattr(self, "_last_opp_cands", None)
                opp_mp = getattr(self, "_last_opp_maia_probs", None)
                _last_u = board.peek().uci()
                if isinstance(opp_mp, dict) and _last_u in opp_mp:
                    opp_prob = float(opp_mp[_last_u])
                elif opp_map:
                    rk_o = opp_map.get(_last_u)
                    opp_prob = {0: 0.55, 1: 0.25, 2: 0.12, 3: 0.08}.get(rk_o, 0.04)
                self._last_opp_prob = float(opp_prob) if opp_prob is not None else 0.0
            _sign_h = 1.0 if board.turn == chess.WHITE else -1.0
            _sf_map_h = {c.move.uci(): (float(c.eval_white) * _sign_h, None if c.mate is None else int(c.mate * _sign_h)) for c in sorted_true}
            _sf_primary_ucis = set(_sf_map_h.keys())
            if self.sf_core.engine is not None and secs_left >= 15.0 and not (should_abort and should_abort()):
                _extra_maia = []
                for _u_m, _ in sorted(maia_logits.items(), key=lambda x: x[1], reverse=True)[:14]:
                    if _u_m not in _sf_map_h:
                        try:
                            _mv_m = chess.Move.from_uci(_u_m)
                            if _mv_m in board.legal_moves and not ChessUtils.leaves_piece_hanging(board, _mv_m):
                                _extra_maia.append(_mv_m)
                        except Exception:
                            pass
                    if len(_extra_maia) >= 7:
                        break
                if _extra_maia:
                    _ev_extra = self.sf_core.eval_specific_moves(board, _extra_maia, depth=10, time_limit=0.095, should_abort=should_abort)
                    for _ce in _ev_extra:
                        _sf_map_h[_ce.move.uci()] = (float(_ce.eval_white) * _sign_h, None if _ce.mate is None else int(_ce.mate * _sign_h))
            h_dec = self.human_logic.choose_move(
                board, maia_logits, maia_ev_white=maia_ev, elo=eff_elo,
                secs_left=secs_left, match_total_secs=match_total_secs,
                book_ucis=bk_ucis, top_p=0.94,
                opp_move_prob=opp_prob, opp_think_s=opp_think_s,
                sf_eval_map=_sf_map_h,
                opp_ep_loss=getattr(self, "_last_opp_ep_loss", 0.0),
                opp_move_sym=getattr(self, "_last_opp_sym", ""),
                sf_primary_ucis=_sf_primary_ucis,
                opening_weight_fn=ADAPTIVE_MEM.get_opening_weight_mult,
            )
            self.last_blunder_double_take = bool(getattr(h_dec, "is_blunder_double_take", False)) if h_dec else False
            self.last_is_fast_reflex = bool(getattr(h_dec, "is_fast_reflex", False)) if h_dec else False
            self.last_mouse_urgency = float(getattr(h_dec, "mouse_urgency", 1.15)) if h_dec else 1.15
            self.last_alt_hover_move = getattr(h_dec, "alt_hover_move", None) if h_dec else None
            self.last_delay_breakdown = str(getattr(h_dec, "delay_breakdown", "")) if h_dec else ""
            self.last_arm_command = getattr(h_dec, "arm_command", None) if h_dec else None
            self.last_tempted_bad_move = str(getattr(h_dec, "tempted_bad_move", "") or "") if h_dec else ""
            self.last_cursor_style = str(getattr(h_dec, "cursor_style", "normal") or "normal") if h_dec else "normal"
            self.last_bark_text = str(getattr(h_dec, "bark_text", "") or "") if h_dec else ""
            self.last_bark_typing_s = float(getattr(h_dec, "bark_typing_s", 0.0) or 0.0) if h_dec else 0.0
            self.last_is_memory_avoid = bool(getattr(h_dec, "is_memory_avoid", False)) if h_dec else False
            self.last_is_post_blunder_shock = bool(getattr(h_dec, "is_post_blunder_shock", False)) if h_dec else False
            self.last_memory_retention = float(getattr(h_dec, "memory_retention", 0.0) or 0.0) if h_dec else 0.0
            self.last_memory_motif_tag = str(getattr(h_dec, "memory_motif_tag", "") or "") if h_dec else ""
            self.last_milestone_tag = str(getattr(h_dec, "milestone_tag", "") or "") if h_dec else ""
            self.last_muscle_memory_tier = str(getattr(h_dec, "muscle_memory_tier", "NONE") or "NONE") if h_dec else "NONE"
            self.last_offer_draw = bool(getattr(h_dec, "offer_draw", False)) if h_dec else False
            self.last_neural_tag_vi = str(getattr(h_dec, "neural_tag_vi", "") or "") if h_dec else ""
            if getattr(self.human_logic, "neural", None) is not None:
                try:
                    ADAPTIVE_MEM.save_neural_state(self.human_logic.neural.to_dict())
                except Exception:
                    pass
            if h_dec is not None:
                cand_by_uci = {c.move.uci(): c for c in sorted_true}
                chosen_eng = cand_by_uci.get(h_dec.move.uci())
                if chosen_eng is None and self.sf_core.engine is not None and not (should_abort and should_abort()):
                    ev_single = self.sf_core.eval_specific_moves(board, [h_dec.move], depth=10, time_limit=0.05, should_abort=should_abort)
                    if ev_single:
                        chosen_eng = ev_single[0]
                ev1 = _clamp(chosen_eng.eval_white, -10.0, 10.0) if chosen_eng else (maia_ev if maia_ev is not None else t_best_ev)
                mate_in = chosen_eng.mate if chosen_eng else None
                pm = chosen_eng.ponder if chosen_eng else None
                is_sub = (h_dec.move != t_best.move)
                alt_mv = t_best.move if is_sub else (t_sec.move if t_sec.move != h_dec.move else None)
                ev2 = t_best_ev if is_sub else t_sec_ev
                sign_c = 1.0 if board.turn == chess.WHITE else -1.0
                best_c_obj = _Cand(t_best.move, t_best.ponder, t_best_ev, t_best.mate, t_best.eval_white * sign_c, None if t_best.mate is None else t_best.mate * sign_c, maia_probs.get(t_best.move.uci(), 0.0), 0.0)
                sec_c_obj = _Cand(t_sec.move, t_sec.ponder, t_sec_ev, t_sec.mate, t_sec.eval_white * sign_c, None if t_sec.mate is None else t_sec.mate * sign_c, maia_probs.get(t_sec.move.uci(), 0.0), 0.0) if len(sorted_true) > 1 else None
                ch_c_obj = _Cand(h_dec.move, pm, ev1, mate_in, ev1 * sign_c, None if mate_in is None else mate_in * sign_c, h_dec.chosen_prob, 0.0)
                gap_c = abs(best_c_obj.my_raw_ev - sec_c_obj.my_raw_ev) if sec_c_obj else 9.9
                sym, tag_vi, hex_col = HumanMoveSelector.classify_chesscom_move(board, ch_c_obj, best_c_obj, gap_c, is_book=h_dec.is_book_bias, second_c=sec_c_obj)
                if h_dec.should_resign:
                    tag_vi = f"{tag_vi} • 🏳️ Nên đầu hàng"
                elif h_dec.can_accept_draw:
                    tag_vi = f"{tag_vi} • 🤝 Có thể hòa"
                _s_tag = getattr(h_dec, "style_tag", "")
                _p_lbl = getattr(h_dec, "plan_label", "")
                _e_lbl = getattr(h_dec, "emotion_label", "")
                if _s_tag:
                    tag_vi = f"{tag_vi} • {_s_tag}"
                elif _p_lbl:
                    tag_vi = f"{tag_vi} • {_p_lbl}"
                if _e_lbl and _e_lbl not in ("Bình tĩnh", "Điềm tĩnh"):
                    tag_vi = f"{tag_vi} [{_e_lbl}]"
                HumanMoveSelector.last_move_meta = {"sym": sym, "tag": tag_vi, "color": hex_col}
                return AnalysisResult(
                    best_move=h_dec.move, alt_move=alt_mv, ponder_move=pm,
                    eval_white=ev1, alt_eval_white=ev2, mate=mate_in,
                    candidates=sorted_true, maia_probs=maia_probs, maia_logits=maia_logits,
                    matilda_probs=maia_probs, pacing=h_dec.pacing_label, stime=h_dec.stime_label,
                    is_human_sub=is_sub, pv_moves=(pv_moves if not is_sub else []),
                    true_best_ev=t_best_ev, true_second_ev=t_sec_ev,
                    true_best_uci=t_best_uci, true_best_mate=t_best_mate
                )

        if hasattr(self.human_logic, "export_tactical_shield_state"):
            _hl_left, _hl_src = self.human_logic.export_tactical_shield_state()
            if _hl_left > HumanMoveSelector._tactical_shield_left:
                HumanMoveSelector._tactical_shield_left = _hl_left
                HumanMoveSelector._tactical_shield_source = _hl_src
        matilda_probs = HybridReranker.compute_matilda_policy(
            board, sorted_true, maia_logits, phase, eff_elo, secs_left, match_total_secs
        )
        bm, am, pm, ev1, ev2, mate_in, ps, st, is_sub = HumanMoveSelector.select_move(
            board, sorted_true, 1,
            self.elo_limit, secs_left, match_total_secs,
            maia_probs=maia_probs, maia_logits=maia_logits, matilda_probs=matilda_probs
        )
        if hasattr(self.human_logic, "sync_tactical_shield_state"):
            self.human_logic.sync_tactical_shield_state(
                HumanMoveSelector._tactical_shield_left,
                HumanMoveSelector._tactical_shield_source,
            )
        if not is_bot_mode:
            ps = f"[SF-Fallback] {ps}"
        return AnalysisResult(
            best_move=bm, alt_move=am, ponder_move=pm,
            eval_white=ev1, alt_eval_white=ev2, mate=mate_in,
            candidates=sorted_true, maia_probs=maia_probs, maia_logits=maia_logits,
            matilda_probs=matilda_probs, pacing=ps, stime=st, is_human_sub=is_sub,
            pv_moves=(pv_moves if not is_sub else []),
            true_best_ev=t_best_ev, true_second_ev=t_sec_ev,
            true_best_uci=t_best_uci, true_best_mate=t_best_mate
        )

    def analyze_position(self, board: chess.Board, human_mode: int = 0,
                         secs_left: float = 180.0, match_total_secs: float = 180.0, should_abort=None):
        return self.analyze(board, human_mode, secs_left, match_total_secs, should_abort).to_tuple()

    def close(self):
        self.sf_core.close()
        self.maia.close()
StockfishAnalyzer = ChessBrain



class VisionObservation:
    def __init__(self, white_bb: int, black_bb: int, occ_prob: np.ndarray,
                 white_prob: np.ndarray, highlight_bb: int, edge_templates: dict,
                 raw_bright=None, raw_bgs=None):
        self.white_bb, self.black_bb = white_bb, black_bb
        self.occ_prob, self.white_prob = occ_prob, white_prob
        self.highlight_bb, self.edge_templates = highlight_bb, edge_templates
        self.raw_bright, self.raw_bgs = raw_bright, raw_bgs

    @property
    def state(self) -> tuple:
        return (self.white_bb, self.black_bb)


def _hungarian_min_cost(cost):
    n, m = len(cost), len(cost[0])
    INF = float("inf")
    u, v, p, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        p[0], j0 = i, 0
        minv, used = [INF] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = p[j0], INF, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[p[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if p[j0] == 0:
                break
        while True:
            j1 = way[j0]
            p[j0], j0 = p[j1], j1
            if j0 == 0:
                break
    res = [None] * n
    for j in range(1, m + 1):
        if p[j] != 0:
            res[p[j] - 1] = j - 1
    return res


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
    _mouse_lock = threading.Lock()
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
            sm_x = max(1, ctypes.windll.user32.GetSystemMetrics(0) - 1)
            sm_y = max(1, ctypes.windll.user32.GetSystemMetrics(1) - 1)
            dx = int(round(x * 65535 / sm_x))
            dy = int(round(y * 65535 / sm_y))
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



def solve_piece_types(sqs, sims, color=None, hint_board=None, locked_counts=None):
    n = len(sqs)
    if n == 0:
        return None
    BIG = 1e6
    if hint_board is not None and color is not None and len(hint_board.piece_map()) > 0:
        inv = (locked_counts or {}).get(color, {})
        hb_q = len(hint_board.pieces(chess.QUEEN, color))
        hb_r = len(hint_board.pieces(chess.ROOK, color))
        hb_n = len(hint_board.pieces(chess.KNIGHT, color))
        hb_p = len(hint_board.pieces(chess.PAWN, color))
        # Bao toan chinh xac so luong Hau/Xe/Ma/Tuong hien co tu hint_board (KHONG ep max(1, ...) lam bien Tuong thanh Hau!)
        q_c = min(2, inv.get(chess.QUEEN, hb_q))
        r_c = min(2, inv.get(chess.ROOK, hb_r))
        n_c = min(2, inv.get(chess.KNIGHT, hb_n))
        b_sqs = list(hint_board.pieces(chess.BISHOP, color))
        b_l = min(2, sum(1 for s_i in b_sqs if ((s_i & 7) + (s_i >> 3)) % 2 == 1))
        b_d = min(2, sum(1 for s_i in b_sqs if ((s_i & 7) + (s_i >> 3)) % 2 == 0))
        promo_rank = 7 if color == chess.WHITE else 0
        has_promo_cand = any((sq >> 3) == promo_rank and hint_board.piece_at(sq) is None for sq in sqs)
        slots = (
            [(chess.KING, None, -50.0)]
            + [(chess.QUEEN, None, 0.0)] * q_c
            + [(chess.ROOK, None, 0.0)] * r_c
            + [(chess.KNIGHT, None, 0.0)] * n_c
            + [(chess.BISHOP, 1, 0.0)] * b_l
            + [(chess.BISHOP, 0, 0.0)] * b_d
            + [(chess.PAWN, None, 0.0)] * min(8, max(hb_p, 0))
        )
        # Chi cho phep slot phong cap (voi phat nang) neu thuc su co Tot vua phong len hang 8/1
        if has_promo_cand and hb_p > 0:
            slots.append((chess.QUEEN, None, 2.35))
            slots.append((chess.KNIGHT, None, 2.55))
        # Neu van thieu slot (hiem gap khi hint_board cu bi mat nhieu quan), mo rong them voi phat nang
        if n > len(slots):
            slots += [
                (chess.PAWN, None, 1.50),
                (chess.BISHOP, 1, 1.80),
                (chess.BISHOP, 0, 1.80),
                (chess.KNIGHT, None, 1.80),
                (chess.ROOK, None, 1.90),
                (chess.QUEEN, None, 2.60),
            ]
    else:
        slots = (
            [(chess.KING, None, -50.0)]
            + [(chess.QUEEN, None, 0.0)]
            + [(chess.ROOK, None, 0.0)] * 2
            + [(chess.KNIGHT, None, 0.0)] * 2
            + [(chess.BISHOP, 1, 0.0), (chess.BISHOP, 0, 0.0)]
            + [(chess.PAWN, None, 0.0)] * 8
        )
        if n <= 8:
            slots += [(chess.QUEEN, None, 2.40)]

    if n > len(slots):
        return None
    cost = []
    for sq, sim in zip(sqs, sims):
        f, r = sq & 7, sq >> 3
        light = (f + r) % 2
        hp = hint_board.piece_at(sq) if (hint_board and color is not None) else None
        h_pt = hp.piece_type if (hp and hp.color == color) else None
        row = []
        for pt, par, extra in slots:
            if (pt == chess.PAWN and r in (0, 7)) or (pt == chess.BISHOP and par is not None and light != par):
                row.append(BIG)
            else:
                # Khoa chat danh tinh quan o cac o khong di chuyen de KHONG BAO GIO doi cho Tuong <-> Hau!
                hint_adj = (-2.60 if pt == h_pt else 0.45) if h_pt else 0.0
                row.append((1.0 - sim[pt]) + extra + hint_adj)
        cost.append(row)
    assign = _hungarian_min_cost(cost)
    out, tot = {}, 0.0
    for i, j in enumerate(assign):
        if j is None or cost[i][j] >= BIG:
            return None
        pt = slots[j][0]
        out[sqs[i]] = pt
        tot += sims[i][pt]
    return out, tot / n



class BoardVision:
    T_V1 = os.path.join(BASE_DIR, "chess_piece_templates.npz")
    T_V2 = os.path.join(BASE_DIR, "chess_piece_templates_v2.npz")

    def __init__(self):
        self.is_calibrated = False
        self.occ_thresh, self.color_thresh = 0.35, 128.0
        self.white_ref, self.black_ref = 210.0, 55.0
        self.bg_refs = {
            0: np.array([220, 235, 235], dtype=np.float32),
            1: np.array([100, 145, 115], dtype=np.float32),
        }
        self.piece_templates = {pt: [] for pt in range(1, 7)}
        self.templates_c = {}
        self.moved_castling_sqs = set()
        self.locked_inventory = None
        self._load_templates()

    _digit_templates = None

    @classmethod
    def _init_digit_templates(cls):
        if cls._digit_templates is not None:
            return
        cls._digit_templates = {d: [] for d in range(10)}
        for font in (cv2.FONT_HERSHEY_SIMPLEX, cv2.FONT_HERSHEY_DUPLEX):
            for thick in (2, 3):
                for d in range(10):
                    canvas = np.zeros((48, 36), dtype=np.uint8)
                    cv2.putText(canvas, str(d), (4, 38), font, 1.15, 255, thick, cv2.LINE_AA)
                    ys, xs = np.where(canvas > 40)
                    if ys.size > 0:
                        crop = cls._pad_and_resize_digit(canvas[ys.min():ys.max()+1, xs.min():xs.max()+1])
                        if crop is not None:
                            cls._digit_templates[d].append(crop)
        # Them mau chu so '1' khong chan ngang (Sans-serif '1' chuan cua Chess.com / Lichess)
        for w_bar in (4, 6):
            c1 = np.zeros((32, 16), dtype=np.uint8)
            cv2.rectangle(c1, (8 - w_bar//2, 2), (8 + w_bar//2, 30), 255, -1)
            cv2.line(c1, (3, 7), (8, 2), 255, 2)
            ys, xs = np.where(c1 > 40)
            if ys.size > 0:
                crop1 = cls._pad_and_resize_digit(c1[ys.min():ys.max()+1, xs.min():xs.max()+1])
                if crop1 is not None:
                    cls._digit_templates[1].append(crop1)

    @staticmethod
    def _pad_and_resize_digit(crop_u8: np.ndarray):
        h, w = crop_u8.shape[:2]
        if h < 4 or w < 2:
            return None
        # Giu nguyen ty le khung hinh cho cac chu so hep nhu so '1'
        target_w = max(w, int(round(h * 0.58)))
        pad_left = (target_w - w) // 2
        pad_right = target_w - w - pad_left
        padded = cv2.copyMakeBorder(crop_u8, 1, 1, pad_left + 1, pad_right + 1, cv2.BORDER_CONSTANT, value=0)
        rs = cv2.resize(padded, (14, 20), interpolation=cv2.INTER_AREA).astype(np.float32)
        rs -= float(np.mean(rs))
        nrm = float(np.linalg.norm(rs))
        return (rs / nrm) if nrm > 1e-4 else None

    @classmethod
    def _match_digit(cls, crop_u8: np.ndarray) -> tuple:
        if cls._digit_templates is None:
            cls._init_digit_templates()
        h, w = crop_u8.shape[:2]
        aspect = w / float(max(1, h))
        fill_ratio = float(np.mean(crop_u8 > 127))
        # Nhan dien nhanh chu so '1' dang thanh doc hep cua Chess.com
        if aspect <= 0.42 and fill_ratio >= 0.42:
            return 1, 0.92
        vec = cls._pad_and_resize_digit(crop_u8)
        if vec is None:
            return -1, 0.0
        best_d, best_s = -1, -1.0
        for d, refs in cls._digit_templates.items():
            for ref in refs:
                if (s := float(np.sum(vec * ref))) > best_s:
                    best_s, best_d = s, d
        return best_d, best_s

    def read_clock_seconds(self, sct, board_roi: dict) -> float | None:
        """
        Quét đồng hồ MM:SS chuẩn xác trên Chess.com & Lichess:
        - Đã sửa lỗi percentile(88) < 24 làm bỏ sót 100% ảnh Top-Hat / Black-Hat.
        - Mở rộng ROI bao phủ cả đồng hồ dưới đáy (Trái/Phải) và thanh Sidebar bên phải (màn hình DPI cao).
        - Hỗ trợ khoảng cách chữ số '1' hẹp (10:00, 01:30, 03:11).
        """
        try:
            l, t, w, h = board_roi["left"], board_roi["top"], board_roi["width"], board_roi["height"]
            if w < 180 or h < 180:
                return None
            pad_h = max(105, int(h * 0.24))
            rois = [
                {"left": l + int(w * 0.44), "top": t + h, "width": int(w * 0.58) + 16, "height": pad_h},
                {"left": l + w, "top": t + int(h * 0.34), "width": max(240, int(w * 0.48)), "height": int(h * 0.68)},
                {"left": max(0, l - 8), "top": t + h, "width": int(w * 0.56), "height": pad_h},
            ]
            max_bh = max(56, int(pad_h * 0.80))
            kernel_hat = cv2.getStructuringElement(cv2.MORPH_RECT, (21, 21))
            pref_i = getattr(self, "_clock_roi_idx", 0)
            roi_order = [pref_i] + [i for i in range(len(rois)) if i != pref_i]

            for roi_i in roi_order:
                r_box = rois[roi_i]
                try:
                    raw = np.array(sct.grab(r_box))
                except Exception:
                    continue
                if raw.size == 0:
                    continue
                gray = cv2.cvtColor(raw, cv2.COLOR_BGRA2GRAY)
                tophat = cv2.morphologyEx(gray, cv2.MORPH_TOPHAT, kernel_hat)
                blackhat = cv2.morphologyEx(gray, cv2.MORPH_BLACKHAT, kernel_hat)

                for feat_img in (tophat, blackhat):
                    p_peak = float(np.percentile(feat_img, 99.2))
                    if p_peak < 28.0:
                        continue
                    th_val = max(26.0, p_peak * 0.48)
                    _, bw = cv2.threshold(feat_img, th_val, 255, cv2.THRESH_BINARY)
                    num_l, labels, stats, centroids = cv2.connectedComponentsWithStats(bw)
                    boxes = [
                        (int(stats[i][0]), int(stats[i][1]), int(stats[i][2]), int(stats[i][3]), float(centroids[i][1]))
                        for i in range(1, num_l)
                        if 10 <= stats[i][3] <= max_bh
                        and 2 <= stats[i][2] <= int(max_bh * 0.90)
                        and stats[i][4] >= 10
                        and 0.10 <= (stats[i][2] / float(stats[i][3])) <= 0.96
                    ]
                    if len(boxes) < 3:
                        continue
                    boxes.sort(key=lambda b: b[0])
                    for i in range(len(boxes)):
                        base_y, base_h = boxes[i][4], boxes[i][3]
                        line = sorted(
                            [b for b in boxes if abs(b[4] - base_y) <= 0.25 * base_h and abs(b[3] - base_h) <= 0.25 * base_h],
                            key=lambda b: b[0]
                        )
                        if len(line) < 3:
                            continue
                        for start_idx in range(len(line) - 2):
                            for length in (4, 3):
                                if start_idx + length > len(line):
                                    continue
                                grp = line[start_idx : start_idx + length]
                                cand_modes = [(2, False), (1, True)] if length == 4 else [(1, False)]
                                for c_idx, is_tenths in cand_modes:
                                    s_d2 = 2 if is_tenths else (length - 1)
                                    s_d1 = s_d2 - 1
                                    gap_sec = grp[s_d2][0] - (grp[s_d1][0] + grp[s_d1][2])
                                    if not (0 <= gap_sec <= int(base_h * 0.65)):
                                        continue
                                    gap_c = grp[c_idx][0] - (grp[c_idx - 1][0] + grp[c_idx - 1][2])
                                    if not (max(2, int(base_h * 0.08)) <= gap_c <= int(base_h * 1.15)):
                                        continue
                                    gx1, gx2 = grp[c_idx - 1][0] + grp[c_idx - 1][2], grp[c_idx][0]
                                    gy1 = min(grp[c_idx - 1][1], grp[c_idx][1])
                                    gy2 = gy1 + max(grp[c_idx - 1][3], grp[c_idx][3])
                                    if gx2 > gx1 + 1 and gy2 > gy1 + 4:
                                        colon_slice = bw[gy1:gy2, gx1:gx2]
                                        ch_h = colon_slice.shape[0]
                                        top_dots = int(np.sum(colon_slice[int(ch_h * 0.08) : int(ch_h * 0.50), :] > 0))
                                        bot_dots = int(np.sum(colon_slice[int(ch_h * 0.50) : int(ch_h * 0.92), :] > 0))
                                        if top_dots < 1 or bot_dots < 1:
                                            continue
                                    digits = []
                                    for bx, by, bw_c, bh_c, _ in grp:
                                        d_val, sc = self._match_digit(bw[by : by + bh_c, bx : bx + bw_c])
                                        if d_val < 0 or sc < 0.54:
                                            break
                                        digits.append(d_val)
                                    if len(digits) == length:
                                        if is_tenths:
                                            mm = digits[0]
                                            ss = digits[1] * 10 + digits[2] + digits[3] * 0.1
                                        else:
                                            mm = (digits[0] * 10 + digits[1]) if length == 4 else digits[0]
                                            ss = float(digits[-2] * 10 + digits[-1])
                                        if 0 <= mm <= 60 and 0.0 <= ss < 60.0 and (mm + ss) > 0:
                                            self._clock_roi_idx = roi_i
                                            return float(mm * 60.0 + ss)
        except Exception:
            pass
        return None
    @staticmethod
    def rc_to_square(r: int, c: int, flipped: bool) -> int:
        return chess.square(7 - c if flipped else c, r if flipped else 7 - r)

    def _load_templates(self):
        try:
            if os.path.exists(self.T_V2):
                d = np.load(self.T_V2)
                tc = {
                    (c, pt): [np.asarray(v, dtype=np.float32) for v in d[f"{pre}{pt}"]]
                    for c, pre in ((chess.WHITE, "w"), (chess.BLACK, "b"))
                    for pt in range(1, 7) if f"{pre}{pt}" in d.files
                }
                if len(tc) == 12 and all(tc.values()):
                    self.templates_c = tc
                    for pt in range(1, 7):
                        self.piece_templates[pt] = tc[(chess.WHITE, pt)] + tc[(chess.BLACK, pt)]
                    return
        except Exception:
            pass

    def _learn_from_board(self, obs: VisionObservation, ref_board: chess.Board, is_verified: bool = False):
        """
        Chỉ học mẫu quân cờ khi ở thế cờ xuất phát 32 quân (_mismatch(START_STATE) == 0)
        hoặc khai cuộc <= 4 ply đã xác thực 100%, tuyệt đối không học đè khi resync giữa ván!
        """
        if not ref_board or obs is None or _mismatch(_board_state(ref_board), obs.state) != 0:
            return
        is_exact_start = (_mismatch(START_STATE, obs.state) == 0)
        if not is_exact_start and not (is_verified and len(ref_board.move_stack) <= 4 and _popcount(obs.white_bb | obs.black_bb) >= 30):
            return
        tc = {k: list(v[:6]) for k, v in self.templates_c.items()} if self.templates_c else {}
        pm = {pt: list(self.piece_templates.get(pt, [])[:12]) for pt in range(1, 7)}
        new_tc, new_pm = {}, {pt: [] for pt in range(1, 7)}
        for sq in chess.SQUARES:
            if sp := ref_board.piece_at(sq):
                v = np.asarray(obs.edge_templates[sq], dtype=np.float32)[:400]
                new_tc.setdefault((sp.color, sp.piece_type), []).append(v)
                new_pm[sp.piece_type].append(v)
        for k, lst in new_tc.items():
            tc[k] = lst
        for pt, lst in new_pm.items():
            if lst:
                pm[pt] = lst
        self.templates_c = tc
        self.piece_templates = pm
        if len(tc) == 12 and all(tc.values()) and is_exact_start:
            try:
                np.savez(self.T_V2, **{("w%d" if c == chess.WHITE else "b%d") % pt: np.stack(lst) for (c, pt), lst in tc.items()})
            except Exception:
                pass

    def _learn_from_start(self, obs: VisionObservation):
        if _mismatch(START_STATE, obs.state) == 0:
            self._learn_from_board(obs, chess.Board(), is_verified=True)

    _ZERO_VEC_406 = np.zeros(406, dtype=np.float32)

    def _grid_features(self, board_img: np.ndarray):
        if getattr(self, "_cached_img_ref", None) is board_img and getattr(self, "_cached_grid_out", None) is not None:
            return self._cached_grid_out
        res = cv2.resize(board_img, (BOARD_SIZE_PX, BOARD_SIZE_PX), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(res, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
        gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
        grad = cv2.magnitude(gx, gy)

        bgr_g = res.reshape(8, 64, 8, 64, 3).transpose(0, 2, 1, 3, 4).astype(np.float32)
        gray_g = gray.reshape(8, 64, 8, 64).transpose(0, 2, 1, 3)
        grad_g = grad.reshape(8, 64, 8, 64).transpose(0, 2, 1, 3)

        occ = np.zeros((8, 8), dtype=np.float32)
        bright = np.full((8, 8), self.color_thresh, dtype=np.float32)
        bgs = np.zeros((8, 8, 3), dtype=np.float32)
        spread = np.zeros((8, 8), dtype=np.float32)
        vecs = {}
        cols_idx = np.arange(44)[None, :]
        kernel_erode = np.ones((3, 3), np.uint8)

        for r in range(8):
            for c in range(8):
                sb, sg, sgr = bgr_g[r, c], gray_g[r, c], grad_g[r, c]
                patches = (
                    sb[2:8, 18:30].reshape(-1, 3),
                    sb[2:8, 34:46].reshape(-1, 3),
                    sb[56:62, 18:30].reshape(-1, 3),
                    sb[56:62, 34:46].reshape(-1, 3),
                    sb[22:42, 2:7].reshape(-1, 3),
                    sb[22:42, 57:62].reshape(-1, 3),
                )
                vars_p = [float(p.var(axis=0).sum()) for p in patches]
                i0, i1, i2 = sorted(range(6), key=vars_p.__getitem__)[:3]
                m0, m1, m2 = patches[i0].mean(axis=0), patches[i1].mean(axis=0), patches[i2].mean(axis=0)
                lbg = (m0 + m1 + m2) / 3.0
                bgs[r, c] = lbg
                spread[r, c] = float(np.linalg.norm(m0 - m1))

                cb, cg, cgr = sb[10:54, 10:54], sg[10:54, 10:54], sgr[10:54, 10:54]
                cl2 = np.linalg.norm(cb - lbg, axis=2)
                bnd = (cgr > 32.0) | (np.max(np.abs(cb - lbg), axis=2) > 26.0) | (cl2 > 38.0)

                fx = np.argmax(bnd, axis=1)
                lx = 43 - np.argmax(bnd[:, ::-1], axis=1)
                spans = np.where(bnd.sum(axis=1) >= 2, lx - fx + 1, 0)
                v_rows = spans >= 6

                act = int(np.sum(v_rows))
                low_s = int(np.sum(spans[22:38] >= 10))
                foot = int(np.sum(spans[30:42] >= 9))
                top_s = int(np.sum(spans[2:18] >= 5))
                p92 = float(np.percentile(cgr, 92))
                p98 = float(np.percentile(cgr, 98))

                sc = float(np.clip(
                    0.32 * (act / 34.0) +
                    0.34 * (low_s / 12.0) +
                    0.18 * (foot / 10.0) +
                    0.16 * min(1.0, p92 / 130.0),
                    0.0, 1.25
                ))

                is_center_dot = (
                    top_s <= 1
                    and int(np.sum(spans[33:42] >= 8)) <= 1
                    and act <= 18
                    and float(np.max(spans)) <= 20.0
                )
                if is_center_dot or (foot <= 1 and low_s <= 2 and top_s <= 2):
                    sc *= 0.10
                elif p98 < 55.0 and act < 16:
                    sc *= 0.20
                occ[r, c] = sc

                # FAST-SKIP EMPTY SQUARES: Bo qua erode/resize/vecs cho cac o trong (Tang toc Vision gap 4 lan!)
                if sc < 0.16:
                    vecs[(r, c)] = self._ZERO_VEC_406
                    continue

                in_c = v_rows[:, None] & (cols_idx >= (fx[:, None] + 2)) & (cols_idx <= (lx[:, None] - 2))
                fg_mask = (in_c & ((cl2 > 20.0) | (cgr > 22.0))).astype(np.uint8)
                fg_eroded = cv2.erode(fg_mask, kernel_erode, iterations=1) > 0

                if int(np.sum(fg_eroded)) >= 12:
                    pix = cg[fg_eroded]
                elif int(np.sum(fg_mask)) >= 14:
                    pix = cg[fg_mask > 0]
                else:
                    pix = cg[14:38, 12:32].flatten()

                p25, p50, p75 = np.percentile(pix, [25, 50, 75])
                bright[r, c] = float(0.25 * p25 + 0.50 * p50 + 0.25 * p75)

                sil = cv2.resize(in_c.astype(np.float32), (20, 20), interpolation=cv2.INTER_AREA)
                grd = cv2.resize(cgr, (20, 20), interpolation=cv2.INTER_AREA)
                grd_n = grd / (float(np.linalg.norm(grd)) + 1e-5)
                sil_n = sil / (float(np.linalg.norm(sil)) + 1e-5)
                combined_vec = 0.60 * grd_n.flatten() + 0.40 * sil_n.flatten()
                app_vec = combined_vec / (float(np.linalg.norm(combined_vec)) + 1e-5)

                # 6 Dac trung Hinh hoc Chuan Hoa Theo Chieu Cao Thuc cua Quan Co (Height-Normalized Profile):
                area_norm = float(np.sum(spans[2:41])) / 720.0
                valid_ys = np.where(spans[:38] >= 4)[0]
                top_y = int(valid_ys[0]) if valid_ys.size > 0 else 20
                bot_y = int(valid_ys[-1]) if valid_ys.size > 0 else 40
                piece_h = max(10, bot_y - top_y + 1)
                top_reach = float(max(0, 22 - top_y)) / 20.0

                # Lay do rong nua tren tinh tu top_y (khong tinh khoang khong khi trong phia tren dau quan Tot!)
                u_y1 = min(38, top_y + max(1, int(piece_h * 0.08)))
                u_y2 = min(40, top_y + max(4, int(piece_h * 0.52)))
                upper_w = float(np.mean(spans[u_y1:u_y2])) / 22.0 if u_y2 > u_y1 else 0.45

                base_rows = np.where(spans[26:40] >= 8)[0] + 26
                if base_rows.size >= 2:
                    mid_x = 0.5 * float(np.median(fx[base_rows]) + np.median(lx[base_rows]))
                else:
                    mid_x = 21.5
                head_rows = np.where(spans[max(4, top_y):min(32, top_y + int(piece_h * 0.65))] >= 5)[0] + max(4, top_y)
                if head_rows.size >= 3:
                    l_ext = mid_x - fx[head_rows].astype(np.float32)
                    r_ext = lx[head_rows].astype(np.float32) - mid_x
                    contour_asym = float(np.mean(np.abs(l_ext - r_ext))) / 8.0
                else:
                    contour_asym = 0.0
                t_y1 = min(35, top_y + 1)
                t_y2 = min(38, top_y + 5)
                max_w = max(8.0, float(np.max(spans[top_y:min(40, bot_y)])) if bot_y > top_y else 12.0)
                flat_top = float(np.mean(spans[t_y1:t_y2])) / max_w if t_y2 > t_y1 else 0.3
                crown_w = float(np.max(spans[max(2, top_y+2):min(36, top_y+11)])) / 24.0 if top_y < 24 else 0.4

                geo_feats = np.array([area_norm, top_reach, upper_w, contour_asym, flat_top, crown_w], dtype=np.float32)
                vecs[(r, c)] = np.concatenate([app_vec, geo_feats])

        self._cached_img_ref = board_img
        self._cached_grid_out = (occ, bright, bgs, spread, vecs)
        return self._cached_grid_out
    @staticmethod
    def _cluster_1d(vals: np.ndarray):
        v = np.asarray(vals, dtype=np.float32).flatten()
        if v.size < 2:
            return 55.0, 210.0
        lo, hi = float(np.percentile(v, 22)), float(np.percentile(v, 78))
        for _ in range(12):
            mid = 0.5 * (lo + hi)
            g1, g2 = v[v <= mid], v[v > mid]
            if not g1.size or not g2.size:
                break
            lo, hi = float(np.median(g1)), float(np.median(g2))
        return lo, hi

    def detect_orientation_from_image(self, img: np.ndarray) -> bool:
        """Tra ve True neu quan DEN o duoi (flipped=True), False neu quan TRANG o duoi (flipped=False)."""
        occ, br, *_ = self._grid_features(img)
        t, b = occ[[0, 1, 2]] > self.occ_thresh, occ[[5, 6, 7]] > self.occ_thresh
        if int(t.sum()) >= 2 and int(b.sum()) >= 2:
            return bool(float(np.median(br[[0, 1, 2]][t])) > float(np.median(br[[5, 6, 7]][b])))
        return False

    @staticmethod
    def is_orientation_inverted(obs: VisionObservation) -> bool:
        """
        Phat hien tuc thi khi self.flipped bi nguoc chieu (nhu trong anh: quan Den 'b' nam o Rank 1-2, quan Trang 'W' nam o Rank 7-8).
        Trong co vua, quan Trang luon xuat phat o Rank 1-2 va quan Den luon xuat phat o Rank 7-8!
        """
        if obs is None:
            return False
        ranks_12 = chess.BB_RANK_1 | chess.BB_RANK_2
        ranks_78 = chess.BB_RANK_7 | chess.BB_RANK_8
        normal_score = _popcount(obs.white_bb & ranks_12) + _popcount(obs.black_bb & ranks_78)
        inverted_score = _popcount(obs.white_bb & ranks_78) + _popcount(obs.black_bb & ranks_12)
        # Neu so quan nam nguoc chuong (Trang o Rank 7-8, Den o Rank 1-2) nhieu hon chieu dung tu 6 quan tro len -> Chắc chắn ngược chiều!
        return inverted_score >= normal_score + 6 and inverted_score >= 10

    def check_board_alignment(self, img: np.ndarray) -> bool:
        """
        Kiem tra ban co 8x8 da nang (Hoat dong tren MOI mau ban co va MOI kieu quan co,
        kiem tra luan phien Sang-Toi tren CA HANG NGANG va COT DOC de chong nhan nham web 100%).
        """
        if img is None or img.size == 0:
            return False
        h, w = img.shape[:2]
        side = min(h, w)
        if side < 64:
            return False
        g = cv2.cvtColor(img[:side, :side], cv2.COLOR_BGR2GRAY)
        p = cv2.resize(g, (128, 128), interpolation=cv2.INTER_AREA).astype(np.float32)

        cells = p.reshape(8, 16, 8, 16).transpose(0, 2, 1, 3)
        bg = 0.25 * (
            cells[:, :, 2:5, 2:5].mean((2, 3))
            + cells[:, :, 2:5, 11:14].mean((2, 3))
            + cells[:, :, 11:14, 2:5].mean((2, 3))
            + cells[:, :, 11:14, 11:14].mean((2, 3))
        )
        s_mat = np.where(np.indices((8, 8)).sum(0) % 2 == 0, 1.0, -1.0)
        rs = ((bg - bg.mean(1, keepdims=True)) * s_mat).mean(1)
        cs = ((bg - bg.mean(0, keepdims=True)) * s_mat).mean(0)
        sign = 1.0 if (np.sum(rs) + np.sum(cs)) >= 0 else -1.0
        ar = rs * sign
        ac = cs * sign

        # Bat buoc CA HANG NGANG (ar) VA COT DOC (ac) deu phai co quy luat ban co (Chong nhan nham trang web co dong chu ngang)
        if int(np.sum(ar > 2.0)) < 3 or int(np.sum(ac > 2.0)) < 3:
            return False
        if float(np.mean(ar)) < 1.8 or float(np.mean(ac)) < 1.8:
            return False

        return self._score_board_candidate(g, 0, 0, side) > 7.5
    @staticmethod
    def _red_badge_mask(patch_bgr: np.ndarray) -> tuple[int, int]:
        """
        Return (red_pixel_count, white_glyph_count) using combined HSV + RGB crimson rules
        so Dark Mode, Light Mode, DPI scaling, and desaturated red icons are detected reliably.
        """
        if patch_bgr is None or patch_bgr.size == 0:
            return 0, 0
        p16 = patch_bgr.astype(np.int16)
        b_c, g_c, r_c = p16[:, :, 0], p16[:, :, 1], p16[:, :, 2]
        rgb_red = (r_c > 148) & ((r_c - g_c) > 58) & ((r_c - b_c) > 58) & (g_c < 120)
        try:
            hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
            h_c, s_c, v_c = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
            hsv_red = ((h_c <= 11) | (h_c >= 168)) & (s_c >= 105) & (v_c >= 105)
            red_mask = rgb_red | hsv_red
        except Exception:
            red_mask = rgb_red
        red_cnt = int(np.sum(red_mask))
        # White flag / clock glyph pixels sitting inside the red badge help reject solid highlights
        white_glyph = int(np.sum((r_c > 205) & (g_c > 205) & (b_c > 205)))
        return red_cnt, white_glyph

    @staticmethod
    def _winner_badge_count(patch_bgr: np.ndarray) -> int:
        """Detect Chess.com winning King crown badge (emerald green or gold circle) at TR corner."""
        if patch_bgr is None or patch_bgr.size == 0:
            return 0
        try:
            hsv = cv2.cvtColor(patch_bgr, cv2.COLOR_BGR2HSV)
            h_c, s_c, v_c = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
            # Emerald/lime winner badge (Chess.com #81b64c / #5cb85c) or gold trophy/crown (#e5b842)
            green_mask = (h_c >= 38) & (h_c <= 88) & (s_c >= 105) & (v_c >= 115)
            gold_mask = (h_c >= 16) & (h_c <= 34) & (s_c >= 135) & (v_c >= 145)
            return int(np.sum(green_mask)) + int(np.sum(gold_mask))
        except Exception:
            p16 = patch_bgr.astype(np.int16)
            b_c, g_c, r_c = p16[:, :, 0], p16[:, :, 1], p16[:, :, 2]
            green_rgb = (g_c > 145) & ((g_c - r_c) > 35) & ((g_c - b_c) > 45)
            return int(np.sum(green_rgb))

    def detect_game_over_overlay(self, res_512: np.ndarray) -> bool:
        """
        Detect dimmed board + centered Game-Over modal card (Chess.com 'You Won!/Resigned'
        or Lichess result popup) by comparing corner board dimming against calibrated bg_0/bg_1
        and checking for a compact centered modal card.
        """
        if res_512 is None or res_512.size == 0 or not self.is_calibrated:
            return False
        try:
            ref_lum = 0.5 * (
                float(np.mean(self.bg_0)) + float(np.mean(self.bg_1))
            )
            if ref_lum < 75.0:
                return False
            # Outer board ring (should be dimmed significantly when a modal overlay covers the board)
            top_strip = res_512[8:36, 8:504]
            bot_strip = res_512[476:504, 8:504]
            outer_lum = 0.5 * (float(np.mean(top_strip)) + float(np.mean(bot_strip)))
            # Center modal box tends to be brighter/more uniform than the dimmed outer board
            center_box = res_512[150:362, 136:376]
            center_gray = cv2.cvtColor(center_box, cv2.COLOR_BGR2GRAY)
            center_std = float(np.std(center_gray))
            center_lum = float(np.mean(center_box))
            dim_ratio = outer_lum / max(1.0, ref_lum)
            # Guard: outer dimmed to <=62% of calibrated board AND center box distinct modal card
            if dim_ratio <= 0.62 and (center_lum - outer_lum) >= 28.0 and 12.0 <= center_std <= 78.0:
                return True
        except Exception:
            pass
        return False

    def detect_king_resign_or_flag_ex(self, board_img: np.ndarray, board: chess.Board, flipped: bool) -> dict | None:
        """
        Enhanced multi-signal resignation / timeout / game-over detector:
          1. Dual-king badge (loser red HSV+RGB icon + winner green/gold crown) -> confidence='high' (1-frame confirm)
          2. Single-king HSV+RGB red badge (handles Dark Mode, DPI scaling, edge ranks/files,
             and white flag glyph inside badge; rejects right-click full-square red highlights) -> confidence='medium'
          3. Calibrated board-dimming + centered Game-Over modal overlay -> confidence='overlay' (3-frame confirm)
        """
        if board_img is None or board_img.size == 0 or not board:
            return None
        try:
            res = cv2.resize(board_img, (BOARD_SIZE_PX, BOARD_SIZE_PX), interpolation=cv2.INTER_AREA)
            red_scores: dict[bool, tuple[int, int]] = {}
            win_scores: dict[bool, int] = {}

            for color in (chess.WHITE, chess.BLACK):
                ksq = board.king(color)
                if ksq is None:
                    continue
                f, rk = chess.square_file(ksq), chess.square_rank(ksq)
                col = (7 - f) if flipped else f
                row = rk if flipped else (7 - rk)
                x0, y0 = col * 64, row * 64

                # Top-right corner patch (expanded slightly inward for edge rank 8 / file h clipping)
                tr_x1 = max(0, x0 + 30)
                tr_x2 = min(BOARD_SIZE_PX, x0 + 70)
                tr_y1 = max(0, y0 - 8)
                tr_y2 = min(BOARD_SIZE_PX, y0 + 32)
                patch_tr = res[tr_y1:tr_y2, tr_x1:tr_x2]

                # Opposite corners (BL & CL) to reject full-square right-click red highlight / check glow
                bl_patch = res[
                    min(BOARD_SIZE_PX - 1, y0 + 34):min(BOARD_SIZE_PX, y0 + 58),
                    max(0, x0 + 6):min(BOARD_SIZE_PX, x0 + 30),
                ]
                cl_patch = res[
                    max(0, y0 + 18):min(BOARD_SIZE_PX, y0 + 42),
                    max(0, x0 + 4):min(BOARD_SIZE_PX, x0 + 26),
                ]

                red_tr, glyph_tr = self._red_badge_mask(patch_tr)
                red_bl, _ = self._red_badge_mask(bl_patch)
                red_cl, _ = self._red_badge_mask(cl_patch)
                opp_red = max(red_bl, red_cl)
                win_tr = self._winner_badge_count(patch_tr)

                red_scores[color] = (red_tr, glyph_tr if opp_red <= 18 else -1)
                win_scores[color] = win_tr

                # Dual check: top-right must have red circular icon while bottom-left/center-left stays clean
                if 32 <= red_tr <= 760 and opp_red <= 18:
                    # Prefer clear icon signal (either substantial red area or red + inner white flag glyph)
                    if red_tr >= 52 or (red_tr >= 32 and glyph_tr >= 8):
                        opp_col = not color
                        has_dual_crown = win_scores.get(opp_col, 0) >= 45
                        # Compute opposite king win badge lazily if not yet visited
                        if not has_dual_crown and opp_col not in win_scores:
                            oksq = board.king(opp_col)
                            if oksq is not None:
                                of, ork = chess.square_file(oksq), chess.square_rank(oksq)
                                ocol = (7 - of) if flipped else of
                                orow = ork if flipped else (7 - ork)
                                ox0, oy0 = ocol * 64, orow * 64
                                op_tr = res[max(0, oy0 - 8):min(BOARD_SIZE_PX, oy0 + 32), max(0, ox0 + 30):min(BOARD_SIZE_PX, ox0 + 70)]
                                win_scores[opp_col] = self._winner_badge_count(op_tr)
                                has_dual_crown = win_scores[opp_col] >= 45
                        if color == chess.WHITE:
                            return {
                                "loser": chess.WHITE,
                                "result": "0-1",
                                "reason": "Trắng đầu hàng / Hết giờ (0-1)",
                                "confidence": "high" if has_dual_crown else "medium",
                                "signal": "dual_king_badge" if has_dual_crown else "hsv_red_badge",
                                "red_px": red_tr,
                                "glyph_px": glyph_tr,
                                "winner_px": win_scores.get(opp_col, 0),
                            }
                        return {
                            "loser": chess.BLACK,
                            "result": "1-0",
                            "reason": "Đen đầu hàng / Hết giờ (1-0)",
                            "confidence": "high" if has_dual_crown else "medium",
                            "signal": "dual_king_badge" if has_dual_crown else "hsv_red_badge",
                            "red_px": red_tr,
                            "glyph_px": glyph_tr,
                            "winner_px": win_scores.get(opp_col, 0),
                        }

            # Fallback Signal 3: Dimmed board + centered Game-Over modal overlay (Lichess / Chess.com)
            if self.detect_game_over_overlay(res):
                return {
                    "loser": None,
                    "result": "*",
                    "reason": "Ván đấu kết thúc (Đầu hàng / Hết giờ / Hộp thoại kết quả)",
                    "confidence": "overlay",
                    "signal": "modal_overlay",
                }
        except Exception:
            pass
        return None

    def detect_king_resign_or_flag(self, board_img: np.ndarray, board: chess.Board, flipped: bool) -> tuple | None:
        """Backwards-compatible wrapper returning (loser_color, result_str, reason_vi) or None."""
        info = self.detect_king_resign_or_flag_ex(board_img, board, flipped)
        if info is None:
            return None
        return (info["loser"], info["result"], info["reason"])

    def calibrate_from_board(self, img: np.ndarray, force_flipped=None):
        occ, br, bgs, _, _ = self._grid_features(img)
        s_occ = np.sort(occ.flatten())
        p15 = float(np.percentile(occ[[0, 1, 6, 7]], 15))
        p85 = float(np.percentile(occ[[2, 3, 4, 5]], 85))
        if p15 > p85 + 0.08:
            nth = p85 + 0.45 * (p15 - p85)
        else:
            best_g, s_idx = -1.0, 32
            for idx in range(16, 60):
                g = float(s_occ[idx + 1] - s_occ[idx])
                if s_occ[idx + 1] > 0.22 and g > best_g:
                    best_g, s_idx = g, idx
            base = float(np.percentile(s_occ[:max(8, s_idx)], 90))
            cp15 = float(np.percentile(s_occ[s_idx + 1:], 15))
            if cp15 <= base + 0.05:
                return False, False, None, "⚠️ Chưa phân biệt được quân cờ và ô trống. Hãy căn khít 8x8 ô bàn cờ!"
            nth = base + 0.45 * (cp15 - base)

        mask = occ > nth
        if int(mask.sum()) < 4:
            return False, False, None, "⚠️ Không tìm thấy đủ quân cờ trên bàn cờ!"
        b_ref, w_ref = self._cluster_1d(br[mask])
        if abs(w_ref - b_ref) < 14.0:
            return False, False, None, "⚠️ Độ sáng quân Trắng và Đen quá gần nhau!"

        self.occ_thresh = nth
        self.white_ref = w_ref
        self.black_ref = b_ref
        self.color_thresh = 0.5 * (w_ref + b_ref)

        if force_flipped is not None:
            flipped = bool(force_flipped)
        else:
            t, b = occ[[0, 1, 2]] > nth, occ[[5, 6, 7]] > nth
            if int(t.sum()) >= 3 and int(b.sum()) >= 3:
                flipped = bool(float(np.median(br[[0, 1, 2]][t])) > float(np.median(br[[5, 6, 7]][b])))
            else:
                wr = [r for r in range(8) for c in range(8) if occ[r, c] > nth and br[r, c] >= self.color_thresh]
                br_l = [r for r in range(8) for c in range(8) if occ[r, c] > nth and br[r, c] < self.color_thresh]
                flipped = (np.mean(wr) < np.mean(br_l)) if (wr and br_l) else False

        for par in (0, 1):
            smp = [bgs[r, c] for r in range(8) for c in range(8) if (r + c) % 2 == par and occ[r, c] < nth]
            if smp:
                self.bg_refs[par] = np.median(np.array(smp), axis=0)

        self.is_calibrated = True
        self.moved_castling_sqs = set()
        ADAPTIVE_MEM.save_vision_theme(self.occ_thresh, self.color_thresh, self.white_ref, self.black_ref, self.bg_refs[0], self.bg_refs[1])
        self.locked_inventory = None
        obs = self.observe(img, flipped)
        if _mismatch(START_STATE, obs.state) <= 10:
            matched = self._match_opening_board(obs, max_plies=6)
            if matched and _mismatch(obs.state, _board_state(matched)) == 0:
                self._learn_from_board(obs, matched, is_verified=True)
                ply = len(matched.move_stack)
                side_s = "ĐEN ở dưới" if flipped else "TRẮNG ở dưới"
                return True, flipped, matched, f"✅ Đã học chuẩn bàn cờ ({side_s}){f' (khớp {ply} nước)' if ply else ''}!"

        side_s = "ĐEN ở dưới" if flipped else "TRẮNG ở dưới"
        my_turn_c = chess.BLACK if flipped else chess.WHITE
        built = self.build_board_from_image(obs, hint_board=None, default_turn=my_turn_c)
        return True, flipped, (built or chess.Board()), f"✅ Đã học & đồng bộ bàn cờ ({side_s})!"

    def _match_opening_board(self, obs: VisionObservation, max_plies: int = 6):
        b0 = chess.Board()
        if _mismatch(_board_state(b0), obs.state) == 0:
            return b0
        best_b, best_mm, best_cost = b0.copy(), _mismatch(_board_state(b0), obs.state), self.state_cost(b0, obs)

        def dfs(b: chess.Board, d: int):
            nonlocal best_b, best_mm, best_cost
            cw, cb = _board_state(b)
            diff = (cw ^ obs.white_bb) | (cb ^ obs.black_bb)
            if diff == 0:
                c = self.state_cost(b, obs, b.peek() if b.move_stack else None)
                if best_mm > 0 or c < best_cost:
                    best_mm, best_cost, best_b = 0, c, b.copy()
                return
            if d <= 0:
                return
            for m in b.legal_moves:
                if (m.promotion and m.promotion != chess.QUEEN) or not ((chess.BB_SQUARES[m.from_square] | chess.BB_SQUARES[m.to_square]) & diff):
                    continue
                b.push(m)
                mm, c = _mismatch(_board_state(b), obs.state), self.state_cost(b, obs, m)
                if mm < best_mm or (mm == best_mm and c < best_cost):
                    best_mm, best_cost, best_b = mm, c, b.copy()
                if mm <= d * 2:
                    dfs(b, d - 1)
                b.pop()

        dfs(b0, max_plies)
        return best_b

    def observe(self, img: np.ndarray, flipped: bool = False) -> VisionObservation:
        if not self.is_calibrated:
            return None
        occ, br, bgs, spread, vecs = self._grid_features(img)
        w_bb = b_bb = hl_bb = 0
        occ_p = np.zeros(64, dtype=np.float32)
        w_p = np.zeros(64, dtype=np.float32)
        edges = {}
        span = max(20.0, abs(self.white_ref - self.black_ref))
        hl_cands = []
        for r in range(8):
            for c in range(8):
                sq = self.rc_to_square(r, c, flipped)
                bb = chess.BB_SQUARES[sq]
                edges[sq] = vecs[(r, c)]
                occ_p[sq] = 1.0 / (1.0 + math.exp(-14.0 * (float(occ[r, c]) - self.occ_thresh)))
                w_p[sq] = 1.0 / (1.0 + math.exp(-6.0 * (float(br[r, c]) - self.color_thresh) / (span * 0.5)))
                if occ[r, c] > self.occ_thresh:
                    if br[r, c] >= self.color_thresh:
                        w_bb |= bb
                    else:
                        b_bb |= bb
                bg_diff = float(np.linalg.norm(bgs[r, c] - self.bg_refs[(r + c) % 2]))
                if bg_diff > 18.0 and spread[r, c] < 35.0:
                    hl_cands.append((bg_diff, bb))
        if hl_cands:
            hl_cands.sort(key=lambda x: x[0], reverse=True)
            for _, bb in hl_cands[:2]:
                hl_bb |= bb
        return VisionObservation(w_bb, b_bb, occ_p, w_p, hl_bb, edges, raw_bright=br, raw_bgs=bgs)

    def adapt_calibration_ema(self, obs: VisionObservation, flipped: bool):
        """Tu thich nghi do sang/mau nen theo thoi gian thuc (EMA) khi ban co khop 100%."""
        if not self.is_calibrated or obs is None or obs.raw_bright is None or obs.raw_bgs is None:
            return
        alpha = 0.04
        w_vals, b_vals = [], []
        bg_samples = {0: [], 1: []}
        for r in range(8):
            for c in range(8):
                sq = self.rc_to_square(r, c, flipped)
                bb = chess.BB_SQUARES[sq]
                if obs.highlight_bb & bb:
                    continue
                if obs.white_bb & bb:
                    w_vals.append(float(obs.raw_bright[r, c]))
                elif obs.black_bb & bb:
                    b_vals.append(float(obs.raw_bright[r, c]))
                else:
                    bg_samples[(r + c) % 2].append(obs.raw_bgs[r, c])
        if len(w_vals) >= 3 and len(b_vals) >= 3:
            nw, nb = float(np.median(w_vals)), float(np.median(b_vals))
            if nw - nb >= 22.0:
                self.white_ref = (1.0 - alpha) * self.white_ref + alpha * nw
                self.black_ref = (1.0 - alpha) * self.black_ref + alpha * nb
                self.color_thresh = 0.5 * (self.white_ref + self.black_ref)
        for par in (0, 1):
            if len(bg_samples[par]) >= 4:
                med_bg = np.median(np.array(bg_samples[par], dtype=np.float32), axis=0)
                self.bg_refs[par] = (1.0 - alpha) * self.bg_refs[par] + alpha * med_bg

    def score_legal_move(self, board: chess.Board, move: chess.Move, obs: VisionObservation, prev_obs: VisionObservation = None) -> float:
        fsq, tsq = move.from_square, move.to_square
        mover = board.turn
        is_cap = board.is_capture(move)
        is_castle = board.is_castling(move)
        is_ep = board.is_en_passant(move)

        b_next = board.copy(stack=False)
        b_next.push(move)
        exp_w, exp_b = _board_state(b_next)
        exact_mm = _mismatch((exp_w, exp_b), obs.state)

        po_from = float(obs.occ_prob[fsq])
        po_to = float(obs.occ_prob[tsq])
        pw_to = float(obs.white_prob[tsq])
        mover_color_prob = pw_to if mover == chess.WHITE else (1.0 - pw_to)

        # Neu nuoc di tao ra Bitboard KHOP 100% (exact_mm == 0) voi CAMERA NHIN THAY (obs.state),
        # KHONG BAO GIO loai bo no do nguong phu po_from/po_to!
        if exact_mm > 0:
            if po_from > 0.68:
                return float("inf")
            if po_to < 0.28:
                return float("inf")
            if mover_color_prob < (0.22 if is_cap else 0.30):
                return float("inf")

            exp_occ = exp_w | exp_b
            active_mask = chess.BB_SQUARES[fsq] | chess.BB_SQUARES[tsq]
            if is_castle:
                rk = chess.square_rank(fsq)
                if chess.square_file(tsq) == 6:
                    active_mask |= chess.BB_SQUARES[chess.square(7, rk)] | chess.BB_SQUARES[chess.square(5, rk)]
                else:
                    active_mask |= chess.BB_SQUARES[chess.square(0, rk)] | chess.BB_SQUARES[chess.square(3, rk)]
            elif is_ep:
                ep_victim = chess.square(chess.square_file(tsq), chess.square_rank(fsq))
                active_mask |= chess.BB_SQUARES[ep_victim]

            obs_occ = obs.white_bb | obs.black_bb
            if _popcount((exp_occ ^ obs_occ) & ~active_mask) > 1:
                return float("inf")
            if _popcount(((exp_w ^ obs.white_bb) | (exp_b ^ obs.black_bb)) & ~active_mask) > 1:
                return float("inf")

        cost = self.state_cost(b_next, obs, move)
        if exact_mm == 0:
            cost -= 2.50
        cost += 1.8 * (po_from ** 2)
        cost += 1.8 * ((1.0 - po_to) ** 2)
        cost += 1.5 * ((1.0 - mover_color_prob) ** 2)

        if obs.highlight_bb & chess.BB_SQUARES[fsq]:
            cost -= 0.75
        if obs.highlight_bb & chess.BB_SQUARES[tsq]:
            cost -= 0.85

        if is_cap and prev_obs is not None:
            prev_pw = float(prev_obs.white_prob[tsq])
            delta_w = pw_to - prev_pw
            if (mover == chess.WHITE and delta_w > 0.10) or (mover == chess.BLACK and delta_w < -0.10):
                cost -= 0.90

        return cost

    def state_cost(self, board: chess.Board, obs: VisionObservation, last_move: chess.Move = None) -> float:
        w_bb, b_bb = _board_state(board)
        cost = 0.0
        for sq in chess.SQUARES:
            bb = chess.BB_SQUARES[sq]
            po, pw = float(obs.occ_prob[sq]), float(obs.white_prob[sq])
            if w_bb & bb:
                cost += (1.0 - po) ** 2 + 0.75 * ((1.0 - pw) ** 2)
            elif b_bb & bb:
                cost += (1.0 - po) ** 2 + 0.75 * (pw ** 2)
            else:
                cost += po ** 2
        if last_move and obs.highlight_bb:
            if obs.highlight_bb & chess.BB_SQUARES[last_move.from_square]:
                cost -= 0.25
            if obs.highlight_bb & chess.BB_SQUARES[last_move.to_square]:
                cost -= 0.25
        if last_move and last_move.promotion in (chess.QUEEN, chess.KNIGHT):
            vec_to = obs.edge_templates.get(last_move.to_square)
            if vec_to is not None and len(vec_to) >= 406:
                asym = float(vec_to[403])
                crown = float(vec_to[405])
                if last_move.promotion == chess.KNIGHT:
                    cost += -0.35 if (asym >= 0.22 and crown <= 0.55) else 0.25
                else:
                    cost += -0.15 if (asym < 0.22 or crown > 0.55) else 0.15
        return cost

    @staticmethod
    def _estimate_fullmove(board: chess.Board) -> int:
        st = chess.Board()
        disp = sum(1 for sq in chess.SQUARES if (p := board.piece_at(sq)) and st.piece_at(sq) != p)
        return max(1, (disp + max(0, 32 - len(board.piece_map()))) // 2 + 1)

    def lock_piece_inventory(self, board: chess.Board):
        if not board or not board.is_valid():
            return
        inv = {}
        for c in (chess.WHITE, chess.BLACK):
            pr = 1 if (board.pieces_mask(chess.PAWN, c) & (chess.BB_RANK_7 if c == chess.WHITE else chess.BB_RANK_2)) else 0
            inv[c] = {
                chess.QUEEN: min(2, len(board.pieces(chess.QUEEN, c)) + pr),
                chess.ROOK: min(2, len(board.pieces(chess.ROOK, c))),
                chess.BISHOP: min(2, len(board.pieces(chess.BISHOP, c))),
                chess.KNIGHT: min(2, len(board.pieces(chess.KNIGHT, c)) + pr),
                chess.PAWN: min(8, len(board.pieces(chess.PAWN, c))),
            }
        self.locked_inventory = inv

    @staticmethod
    def _can_piece_reach_quickly(pt: int, from_sq: int, to_sq: int, color: chess.Color) -> float:
        """Kiem tra xem quan `pt` xuat phat tu `from_sq` co the di toi `to_sq` trong vai nuoc dau khong."""
        ff, fr = chess.square_file(from_sq), chess.square_rank(from_sq)
        tf, tr = chess.square_file(to_sq), chess.square_rank(to_sq)
        df, dr = abs(tf - ff), abs(tr - fr)
        adv = (tr - fr) if color == chess.WHITE else (fr - tr)

        if pt == chess.PAWN:
            if df == 0 and 1 <= adv <= 4:
                return 2.2 if adv <= 2 else 1.4
            if df == 1 and 1 <= adv <= 3:
                return 1.8
            if df == 2 and 2 <= adv <= 4:
                return 0.8
            return -2.5
        if pt == chess.KNIGHT:
            if (df == 1 and dr == 2) or (df == 2 and dr == 1):
                return 2.6  # Nuoc nhay Ma 1 buoc (VD: b1->c3, g1->f3, b8->c6, g8->f6)
            # Nhay Ma 2 buoc
            for mid_sq in chess.SQUARES:
                mf, mr = chess.square_file(mid_sq), chess.square_rank(mid_sq)
                if ((abs(mf - ff) == 1 and abs(mr - fr) == 2) or (abs(mf - ff) == 2 and abs(mr - fr) == 1)):
                    if ((abs(tf - mf) == 1 and abs(tr - mr) == 2) or (abs(tf - mf) == 2 and abs(tr - mr) == 1)):
                        return 1.5
            return -1.5
        if pt == chess.BISHOP:
            # Tuong luon di tren cung mau o!
            if ((ff + fr) % 2) != ((tf + tr) % 2):
                return -10.0
            if df == dr and df > 0:
                return 2.5  # Duong cheo 1 buoc (VD: f1->c4, f8->c5, c1->f4)
            return 1.1
        if pt == chess.QUEEN:
            if df == dr or df == 0 or dr == 0:
                return 2.4  # Hau di thang hoac cheo 1 buoc (VD: d8->h4, d1->h5, d1->e2)
            return 1.2
        if pt == chess.ROOK:
            if df == 0 or dr == 0:
                return 2.0
            return 0.6
        if pt == chess.KING:
            if df <= 1 and dr <= 1:
                return 2.2
            if dr == 0 and df == 2:
                return 2.2  # Nhap thanh
            return -2.0
        return 0.0

    @classmethod
    def _compute_color_piece_sims(cls, sqs: list, edge_templates: dict, color: chess.Color,
                                  hint_board: chess.Board = None, prep_tpl: dict = None, mu_tpl: np.ndarray = None) -> list:
        """
        Kết hợp:
        1. Khấu trừ vị trí xuất phát thông minh (Chỉ áp dụng nhẹ ở giai đoạn Khai cuộc >= 12 quân,
           đã sửa triệt để lỗi cộng cứng +2.25 làm Xe/Vua/Mã di chuyển ở hàng đáy bị nhận nhầm!).
        2. Live Pawn Prototype + 6 Đặc trưng Hình học Vật lý + Template Matcher.
        """
        n = len(sqs)
        if n == 0:
            return []
        sq_set = set(sqs)
        app_vecs, geos = [], []
        for sq in sqs:
            full_v = np.asarray(edge_templates[sq], dtype=np.float32)
            app_v = full_v[:400]
            app_v = app_v / (float(np.linalg.norm(app_v)) + 1e-6)
            app_vecs.append(app_v)
            if full_v.size >= 406:
                geos.append(full_v[400:406])
            else:
                geos.append(np.array([0.65, 0.50, 0.65, 0.10, 0.50, 0.60], dtype=np.float32))

        app_mat = np.stack(app_vecs)
        sim_mat = app_mat @ app_mat.T
        pawn_rk = 1 if color == chess.WHITE else 6

        start_board = chess.Board()
        start_map = {
            s_i: start_board.piece_type_at(s_i)
            for s_i in chess.SQUARES if start_board.color_at(s_i) == color
        }
        still_on_start = [s_i for s_i in start_map if s_i in sq_set]
        vacated_start = [s_i for s_i in start_map if s_i not in sq_set]
        moved_out_sqs = [s_i for s_i in sqs if s_i not in start_map]

        castled_map = {}
        k_start = chess.E1 if color == chess.WHITE else chess.E8
        ks_rook = chess.H1 if color == chess.WHITE else chess.H8
        qs_rook = chess.A1 if color == chess.WHITE else chess.A8
        ks_k_to = chess.G1 if color == chess.WHITE else chess.G8
        ks_r_to = chess.F1 if color == chess.WHITE else chess.F8
        qs_k_to = chess.C1 if color == chess.WHITE else chess.C8
        qs_r_to = chess.D1 if color == chess.WHITE else chess.D8

        if (k_start not in sq_set) and (ks_rook not in sq_set) and (ks_k_to in sq_set) and (ks_r_to in sq_set):
            castled_map[ks_k_to] = chess.KING
            castled_map[ks_r_to] = chess.ROOK
        elif (k_start not in sq_set) and (qs_rook not in sq_set) and (qs_k_to in sq_set) and (qs_r_to in sq_set):
            castled_map[qs_k_to] = chess.KING
            castled_map[qs_r_to] = chess.ROOK

        deductive_bonus = {s_i: {pt: 0.0 for pt in range(1, 7)} for s_i in sqs}
        for s_i, c_pt in castled_map.items():
            deductive_bonus[s_i][c_pt] += 0.85

        # Chỉ dùng điểm cộng vị trí xuất phát khi vẫn còn trong khai cuộc (>= 11 quân ở hàng 1-2 / 7-8)
        if len(still_on_start) >= 11:
            w_scale = 0.75 if len(still_on_start) >= 14 else 0.42
            for s_i in still_on_start:
                if s_i not in castled_map:
                    orig_pt = start_map[s_i]
                    deductive_bonus[s_i][orig_pt] += w_scale
            for to_sq in moved_out_sqs:
                for from_sq in vacated_start:
                    vac_pt = start_map[from_sq]
                    reach_sc = cls._can_piece_reach_quickly(vac_pt, from_sq, to_sq, color)
                    if reach_sc > 0:
                        deductive_bonus[to_sq][vac_pt] = max(deductive_bonus[to_sq][vac_pt], reach_sc * 0.32)

        areas = np.array([g[0] for g in geos], dtype=np.float32)
        upper_ws = np.array([g[2] for g in geos], dtype=np.float32)
        size_score = 0.65 * areas + 0.35 * upper_ws

        rank_pawns = [
            i for i, sq in enumerate(sqs)
            if chess.square_rank(sq) == pawn_rk and geos[i][3] < 0.25 and size_score[i] <= float(np.median(size_score)) * 1.15
        ]
        if len(rank_pawns) >= 2:
            pawn_proto = np.mean(app_mat[rank_pawns], axis=0)
            pawn_proto /= (float(np.linalg.norm(pawn_proto)) + 1e-6)
            ref_pawn_size = float(np.median(size_score[rank_pawns]))
        else:
            non_back = [i for i, sq in enumerate(sqs) if chess.square_rank(sq) not in (0, 7)]
            if non_back:
                min_sz = float(np.min(size_score[non_back]))
                small_idxs = [i for i in non_back if size_score[i] <= min_sz * 1.18 and geos[i][3] < 0.25]
                pawn_proto = np.mean(app_mat[small_idxs], axis=0)
                pawn_proto /= (float(np.linalg.norm(pawn_proto)) + 1e-6)
                ref_pawn_size = float(np.median(size_score[small_idxs]))
            else:
                pawn_proto = None
                ref_pawn_size = 0.52

        max_size_on_board = max(ref_pawn_size * 1.38, float(np.max(size_score)))
        sims_list = []

        for i, sq in enumerate(sqs):
            area_n, top_reach, upper_w, asym, flat_top, crown_w = [float(x) for x in geos[i]]
            sz_i = float(size_score[i])
            rk = chess.square_rank(sq)

            pawn_sim = float(app_mat[i] @ pawn_proto) if pawn_proto is not None else 0.0
            twin_count = int(np.sum(sim_mat[i] >= 0.88)) - 1
            rel_size = (sz_i - ref_pawn_size) / max(0.12, max_size_on_board - ref_pawn_size)

            sc_pawn = (
                0.75 + 1.35 * max(0.0, pawn_sim - 0.75) + 0.18 * min(4, twin_count)
                - 1.45 * max(0.0, rel_size - 0.14) - 1.30 * max(0.0, asym - 0.18)
                - 0.85 * max(0.0, upper_w - 0.65) + (0.35 if rk == pawn_rk else 0.0)
            )
            if rk in (0, 7):
                sc_pawn = -10.0

            sc_knight = (
                0.30 + 2.35 * asym + 0.75 * upper_w + 0.65 * min(0.8, max(0.0, rel_size - 0.15))
                - 1.25 * max(0.0, 0.20 - rel_size) - (0.85 if (pawn_sim >= 0.91 and rel_size <= 0.16) else 0.0)
            )
            sc_bishop = (
                0.35 + 0.90 * top_reach + 0.70 * min(0.8, max(0.0, rel_size - 0.18))
                - 1.50 * asym - 0.85 * max(0.0, flat_top - 0.62) - 1.15 * max(0.0, 0.18 - rel_size)
            )
            sc_rook = (
                0.32 + 1.45 * flat_top + 0.65 * upper_w + 0.65 * min(0.8, max(0.0, rel_size - 0.20))
                - 1.55 * asym - 0.65 * max(0.0, top_reach - 0.78) - 1.20 * max(0.0, 0.20 - rel_size)
            )
            sc_queen = (
                0.25 + 1.25 * crown_w + 1.05 * top_reach + 0.95 * max(0.0, rel_size - 0.35)
                - 1.35 * asym - 1.35 * max(0.0, 0.32 - rel_size)
            )
            sc_king = (
                0.25 + 1.55 * top_reach + 1.15 * max(0.0, rel_size - 0.40)
                - 1.40 * asym - 0.45 * max(0.0, flat_top - 0.65)
            )

            d_bon = deductive_bonus[sq]
            geo_s = {
                chess.PAWN: sc_pawn + d_bon[chess.PAWN],
                chess.KNIGHT: sc_knight + d_bon[chess.KNIGHT],
                chess.BISHOP: sc_bishop + d_bon[chess.BISHOP],
                chess.ROOK: sc_rook + d_bon[chess.ROOK],
                chess.QUEEN: sc_queen + d_bon[chess.QUEEN],
                chess.KING: sc_king + d_bon[chess.KING],
            }

            if prep_tpl is not None and mu_tpl is not None:
                q = app_vecs[i] - mu_tpl
                q = q / (float(np.linalg.norm(q)) + 1e-6)
                combined_s = {}
                for pt in range(1, 7):
                    if (color, pt) in prep_tpl:
                        t_sc = float(np.max(prep_tpl[(color, pt)] @ q))
                        combined_s[pt] = 0.68 * t_sc + 0.32 * geo_s[pt]
                    else:
                        combined_s[pt] = geo_s[pt]
                sims_list.append(combined_s)
            else:
                sims_list.append(geo_s)

        return sims_list

    @staticmethod
    def _resolve_check_validity_by_swap(board: chess.Board, sims_by_sq: dict) -> chess.Board:
        """
        Confidence-based Swap theo Review GPT:
        TUYET DOI KHONG tu y bien Hau/Xe/Tuong thanh Ma/Tot!
        Chi dao luot (turn) neu STATUS_OPPOSITE_CHECK hoac hoan doi cap quan co chenh lech diem sims nho nhat.
        """
        saved_ep = board.ep_square
        board.ep_square = None
        if board.status() & chess.STATUS_OPPOSITE_CHECK:
            board.turn = not board.turn
            saved_ep = None
        if board.is_valid():
            if saved_ep is not None:
                board.ep_square = saved_ep
                if not board.is_valid():
                    board.ep_square = None
            return board

        for check_target_color in (not board.turn, board.turn):
            ksq = board.king(check_target_color)
            if ksq is None:
                continue
            atk_color = not check_target_color
            atks = list(board.attackers(atk_color, ksq))
            same_color_sqs = [s_i for s_i in chess.SQUARES if board.color_at(s_i) == atk_color and s_i != board.king(atk_color)]
            for asq in atks:
                p_a = board.piece_at(asq)
                if not p_a or p_a.piece_type == chess.KING:
                    continue
                best_swap_sq = None
                best_swap_gain = -1e9
                for bsq in same_color_sqs:
                    if bsq == asq:
                        continue
                    p_b = board.piece_at(bsq)
                    if not p_b or p_b.piece_type == p_a.piece_type:
                        continue
                    if (p_a.piece_type == chess.PAWN and chess.square_rank(bsq) in (0, 7)) or (p_b.piece_type == chess.PAWN and chess.square_rank(asq) in (0, 7)):
                        continue
                    board.set_piece_at(asq, p_b)
                    board.set_piece_at(bsq, p_a)
                    is_ok = board.is_valid() or ((board.status() & ~chess.STATUS_OPPOSITE_CHECK) == chess.STATUS_VALID)
                    board.set_piece_at(asq, p_a)
                    board.set_piece_at(bsq, p_b)
                    if is_ok:
                        sa = sims_by_sq.get(asq, {})
                        sb = sims_by_sq.get(bsq, {})
                        gain = (sa.get(p_b.piece_type, 0.0) + sb.get(p_a.piece_type, 0.0)) - (sa.get(p_a.piece_type, 0.0) + sb.get(p_b.piece_type, 0.0))
                        if gain > best_swap_gain:
                            best_swap_gain = gain
                            best_swap_sq = bsq
                if best_swap_sq is not None:
                    p_b = board.piece_at(best_swap_sq)
                    board.set_piece_at(asq, p_b)
                    board.set_piece_at(best_swap_sq, p_a)
                    if board.status() & chess.STATUS_OPPOSITE_CHECK:
                        board.turn = not board.turn
                    if board.is_valid():
                        return board
        return board

    def build_board_from_image(self, obs: VisionObservation, hint_board=None, default_turn=None):
        if obs is None:
            return None
        mu = prep = None
        if self.templates_c:
            try:
                all_vecs = [v[:400] for lst in self.templates_c.values() for v in lst if len(v) >= 400]
                if len(all_vecs) >= 4:
                    mu = np.mean(np.stack(all_vecs), axis=0)
                    prep = {
                        k: (arr := np.stack([v[:400] for v in lst]) - mu) / (np.linalg.norm(arr, axis=1, keepdims=True) + 1e-6)
                        for k, lst in self.templates_c.items() if lst
                    }
            except Exception:
                mu = prep = None

        board = chess.Board(None)
        sims_by_sq = {}
        conf_list = []

        for color, bb in ((chess.WHITE, obs.white_bb), (chess.BLACK, obs.black_bb)):
            sqs = list(chess.scan_forward(bb))
            if not sqs:
                return None
            if len(sqs) > 16:
                sqs.sort(key=lambda s_idx: float(obs.occ_prob[s_idx]), reverse=True)
                sqs = sqs[:16]
            sims = self._compute_color_piece_sims(sqs, obs.edge_templates, color, hint_board=hint_board, prep_tpl=prep, mu_tpl=mu)
            for s_idx, sim_d in zip(sqs, sims):
                sims_by_sq[s_idx] = sim_d
            res = solve_piece_types(sqs, sims, color=color, hint_board=hint_board, locked_counts=self.locked_inventory)
            if not res:
                res = solve_piece_types(sqs, sims, color=color, hint_board=None, locked_counts=None)
            if not res:
                return None
            conf_list.append(float(res[1]))
            for sq, pt in res[0].items():
                board.set_piece_at(sq, chess.Piece(pt, color))

        self.last_build_confidence = float(np.mean(conf_list)) if conf_list else 0.0

        turn = default_turn if default_turn is not None else (hint_board.turn if hint_board else chess.WHITE)
        if obs.highlight_bb:
            hw, hb = _popcount(obs.highlight_bb & obs.white_bb), _popcount(obs.highlight_bb & obs.black_bb)
            if hw != hb:
                turn = chess.BLACK if hw > hb else chess.WHITE
        board.turn = turn

        rights = 0
        for c, ksq, rsqs in ((chess.WHITE, chess.E1, (chess.A1, chess.H1)), (chess.BLACK, chess.E8, (chess.A8, chess.H8))):
            if board.piece_at(ksq) == chess.Piece(chess.KING, c):
                for rsq in rsqs:
                    if board.piece_at(rsq) == chess.Piece(chess.ROOK, c):
                        rights |= chess.BB_SQUARES[rsq]
        board.castling_rights = rights
        self.enforce_castling_locks(board)
        board.ep_square, board.halfmove_clock, board.fullmove_number = None, 0, self._estimate_fullmove(board)
        if obs.highlight_bb and _popcount(obs.highlight_bb) == 2:
            hl_sqs = list(chess.scan_forward(obs.highlight_bb))
            f0, f1 = chess.square_file(hl_sqs[0]), chess.square_file(hl_sqs[1])
            r0, r1 = chess.square_rank(hl_sqs[0]), chess.square_rank(hl_sqs[1])
            if f0 == f1 and {r0, r1} == {1, 3} and board.piece_at(chess.square(f0, 3)) == chess.Piece(chess.PAWN, chess.WHITE) and board.turn == chess.BLACK:
                board.ep_square = chess.square(f0, 2)
            elif f0 == f1 and {r0, r1} == {6, 4} and board.piece_at(chess.square(f0, 4)) == chess.Piece(chess.PAWN, chess.BLACK) and board.turn == chess.WHITE:
                board.ep_square = chess.square(f0, 5)
        board = self._resolve_check_validity_by_swap(board, sims_by_sq)
        return board if board.is_valid() else None

    def reconstruct_board_from_observation(self, obs: VisionObservation, current_board: chess.Board) -> chess.Board:
        return self.build_board_from_image(obs, current_board) or current_board.copy()

    def update_castling_tracker(self, obs: VisionObservation):
        if not obs:
            return
        if _mismatch(START_STATE, obs.state) == 0:
            self.moved_castling_sqs = set()
            return
        for sq in (chess.E1, chess.A1, chess.H1):
            if not (obs.white_bb & chess.BB_SQUARES[sq]):
                self.moved_castling_sqs.add(sq)
        for sq in (chess.E8, chess.A8, chess.H8):
            if not (obs.black_bb & chess.BB_SQUARES[sq]):
                self.moved_castling_sqs.add(sq)

    def enforce_castling_locks(self, board: chess.Board):
        m = self.moved_castling_sqs
        if chess.E1 in m or board.piece_at(chess.E1) != chess.Piece(chess.KING, chess.WHITE):
            board.castling_rights &= ~(chess.BB_A1 | chess.BB_H1)
        if chess.A1 in m or board.piece_at(chess.A1) != chess.Piece(chess.ROOK, chess.WHITE):
            board.castling_rights &= ~chess.BB_A1
        if chess.H1 in m or board.piece_at(chess.H1) != chess.Piece(chess.ROOK, chess.WHITE):
            board.castling_rights &= ~chess.BB_H1
        if chess.E8 in m or board.piece_at(chess.E8) != chess.Piece(chess.KING, chess.BLACK):
            board.castling_rights &= ~(chess.BB_A8 | chess.BB_H8)
        if chess.A8 in m or board.piece_at(chess.A8) != chess.Piece(chess.ROOK, chess.BLACK):
            board.castling_rights &= ~chess.BB_A8
        if chess.H8 in m or board.piece_at(chess.H8) != chess.Piece(chess.ROOK, chess.BLACK):
            board.castling_rights &= ~chess.BB_H8

    @staticmethod
    def _score_board_candidate(gray: np.ndarray, left: int, top: int, side: int) -> float:
        h, w = gray.shape[:2]
        if side < 64 or left < 0 or top < 0 or left + side > w or top + side > h:
            return -1e9
        p = cv2.resize(gray[top:top + side, left:left + side], (128, 128), interpolation=cv2.INTER_AREA).astype(np.float32)
        cells = p.reshape(8, 16, 8, 16).transpose(0, 2, 1, 3)
        bg = 0.25 * (cells[:, :, 2:5, 2:5].mean((2, 3)) + cells[:, :, 2:5, 11:14].mean((2, 3)) + cells[:, :, 11:14, 2:5].mean((2, 3)) + cells[:, :, 11:14, 11:14].mean((2, 3)))
        s_mat = np.where(np.indices((8, 8)).sum(0) % 2 == 0, 1.0, -1.0)
        rs = ((bg - bg.mean(1, keepdims=True)) * s_mat).mean(1)
        ar = rs * (1.0 if np.sum(rs) >= 0 else -1.0)
        gx, gy = np.mean(np.abs(np.diff(p, axis=1)), 0), np.mean(np.abs(np.diff(p, axis=0)), 1)
        ge = float(np.mean([np.max(gx[k-1:k+2]) + np.max(gy[k-1:k+2]) for k in (15, 31, 47, 63, 79, 95, 111)]))
        return float(np.mean(ar)) * 2.5 + min(float(ar[0]), float(ar[7])) * 4.0 + int(np.sum(ar > 3.0)) * 6.0 + ge * 0.5

    @classmethod
    def _refine_axis_grid_1d(cls, profile: np.ndarray, approx_start: float, approx_side: float) -> tuple | None:
        """
        Tim chinh xac (start, side) cua 8 o vuong bang cach fit 7 duong luoi noi bo (k = 1..7)
        tren profile bien doc/ngang da khu nhieu quan co.
        Tra ve (start_px, side_px, score) hoac None neu khong du tin hieu.
        """
        n = int(profile.shape[0])
        if n < 64 or approx_side < 64:
            return None

        # Lam muot rat nhe (chi kernel 1D [0.25, 0.5, 0.25] + giu dinh sac net)
        sm = profile.astype(np.float32)
        if n >= 3:
            sm_blur = np.empty_like(sm)
            sm_blur[0] = 0.75 * sm[0] + 0.25 * sm[1]
            sm_blur[-1] = 0.75 * sm[-1] + 0.25 * sm[-2]
            sm_blur[1:-1] = 0.25 * sm[:-2] + 0.5 * sm[1:-1] + 0.25 * sm[2:]
            sm = sm_blur

        # Nguong nen cuc bo de phat hien dung 7 vach noi bo (tranh an vao vien eval bar / bong do)
        base_med = float(np.median(sm))
        base_mad = float(np.median(np.abs(sm - base_med))) + 1e-3

        def _grid_energy(st: float, sd: float) -> float:
            step = sd / 8.0
            if step < 12.0:
                return -1e9
            # 7 vach noi bo: k = 1..7 (phai nam gon trong profile)
            ks = np.arange(1, 8, dtype=np.float32)
            pos = st + ks * step
            if pos[0] < 1.0 or pos[-1] >= n - 2.0:
                return -1e9
            # Lay max trong cua so +-1px (xu ly sub-pixel) cho tung vach noi bo
            p_int = np.rint(pos).astype(np.int32)
            v_int = np.maximum(
                sm[np.clip(p_int, 0, n - 1)],
                np.maximum(sm[np.clip(p_int - 1, 0, n - 1)], sm[np.clip(p_int + 1, 0, n - 1)]),
            )
            # Nua o (diem giua o co): khong duoc co duong bien lon
            mid_pos = st + (np.arange(8, dtype=np.float32) + 0.5) * step
            mid_int = np.clip(np.rint(mid_pos).astype(np.int32), 0, n - 1)
            v_mid = sm[mid_int]
            # 2 bien ngoai (k=0, k=8): cong diem nhe neu co bien ro (khong ep buoc vi Light Mode / vien bo tron)
            e0 = sm[int(np.clip(round(st), 0, n - 1))] if 0 <= round(st) < n else base_med
            e8 = sm[int(np.clip(round(st + sd), 0, n - 1))] if 0 <= round(st + sd) < n else base_med
            # Uu tien manh neu CA 7 vach deu noi bat (dung min/percentile thap de chong lech 1 hang/cot)
            peak_score = float(np.mean(v_int)) + 0.35 * float(np.min(v_int))
            return peak_score - 0.85 * float(np.mean(v_mid)) + 0.10 * (e0 + e8)

        # Buoc 1: Tim tho voi luoi buoc rong quanh (approx_start, approx_side)
        max_shift = max(12.0, approx_side * 0.08)
        ds_max = max(16.0, approx_side * 0.08)
        best_st, best_sd, best_e = approx_start, approx_side, -1e9

        s_step = max(2.0, round(approx_side * 0.008))
        p_step = max(2.0, round(approx_side * 0.006))
        for sd in np.arange(approx_side - ds_max, approx_side + ds_max + 0.1, s_step):
            for st in np.arange(approx_start - max_shift, approx_start + max_shift + 0.1, p_step):
                e = _grid_energy(float(st), float(sd))
                if e > best_e:
                    best_e, best_st, best_sd = e, float(st), float(sd)

        if best_e <= -1e8:
            return None

        # Buoc 2: Tinh chinh den 0.5px quanh vi tri tot nhat
        cur_st, cur_sd = best_st, best_sd
        for sd in np.arange(cur_sd - max(6.0, s_step * 1.5), cur_sd + max(6.0, s_step * 1.5) + 0.1, 1.0):
            for st in np.arange(cur_st - max(6.0, p_step * 1.5), cur_st + max(6.0, p_step * 1.5) + 0.1, 1.0):
                e = _grid_energy(float(st), float(sd))
                if e > best_e:
                    best_e, best_st, best_sd = e, float(st), float(sd)

        # Buoc 3: Linear regression tren vi tri dinh thuc te cua 7 vach noi bo (k = 1..7) de dat do chinh xac sub-pixel
        step_est = best_sd / 8.0
        win = max(3, int(round(step_est * 0.14)))
        ks_ok, xs_ok = [], []
        for k in range(1, 8):
            est = best_st + k * step_est
            lo = max(0, int(round(est)) - win)
            hi = min(n, int(round(est)) + win + 1)
            if hi <= lo:
                continue
            seg = sm[lo:hi]
            rel = int(np.argmax(seg))
            pk_val = float(seg[rel])
            if pk_val > base_med + max(1.5, 1.2 * base_mad):
                pk_idx = lo + rel
                # Noi suy parabol 3 diem cho do chinh xac sub-pixel
                sub = float(pk_idx)
                if 0 < pk_idx < n - 1:
                    y0, y1, y2 = float(sm[pk_idx - 1]), float(sm[pk_idx]), float(sm[pk_idx + 1])
                    den = (y0 - 2.0 * y1 + y2)
                    if abs(den) > 1e-4:
                        delta = max(-0.5, min(0.5, 0.5 * (y0 - y2) / den))
                        sub += delta
                ks_ok.append(float(k))
                xs_ok.append(sub)

        if len(ks_ok) >= 5:
            k_arr = np.asarray(ks_ok, dtype=np.float64)
            x_arr = np.asarray(xs_ok, dtype=np.float64)
            # Fit x = st + k * step bang least-squares (chong nhieu neu 1-2 vach bi quan co che)
            A = np.column_stack([np.ones_like(k_arr), k_arr])
            sol, *_ = np.linalg.lstsq(A, x_arr, rcond=None)
            fit_st, fit_step = float(sol[0]), float(sol[1])
            # Kiem tra outlier: loai bo vach lech > 2.5px roi refit 1 lan
            resid = np.abs(x_arr - (fit_st + fit_step * k_arr))
            keep = resid <= 2.5
            if int(np.sum(keep)) >= 5 and not np.all(keep):
                A2 = np.column_stack([np.ones(int(np.sum(keep))), k_arr[keep]])
                sol2, *_ = np.linalg.lstsq(A2, x_arr[keep], rcond=None)
                fit_st, fit_step = float(sol2[0]), float(sol2[1])
            fit_sd = fit_step * 8.0
            if 0.90 * approx_side <= fit_sd <= 1.10 * approx_side and abs(fit_st - approx_start) <= max(18.0, approx_side * 0.10):
                # +0.5 vi np.diff(I)[i] = |I[i+1] - I[i]| nam giua pixel i va i+1
                return fit_st + 0.5, fit_sd, best_e

        return best_st + 0.5, best_sd, best_e

    @classmethod
    def _snap_edges_to_board_border(cls, full_gray: np.ndarray, x0: int, y0: int, side0: int) -> tuple:
        """
        Can chinh xac 4 canh (Left, Top, Side) den tung pixel tren anh full-resolution:
        Uu tien fit 7 duong luoi noi bo (k = 1..7) cua ban co 8x8 bang trimmed/clipped gradient profile
        (mien nhiem voi Light/Dark mode, Eval Bar, vien bo tron, bong do va toa do/quan co).
        Fallback ve brightness snap cu neu khong bat duoc luoi ro rang.
        """
        fh, fw = full_gray.shape[:2]
        if side0 < 64 or fh < 64 or fw < 64:
            return x0, y0, side0
        pad = max(20, int(round(side0 * 0.08)))
        xa = max(0, x0 - pad)
        xb = min(fw, x0 + side0 + pad)
        ya = max(0, y0 - pad)
        yb = min(fh, y0 + side0 + pad)
        roi = full_gray[ya:yb, xa:xb].astype(np.float32)
        if roi.size == 0 or roi.shape[0] < 64 or roi.shape[1] < 64:
            return x0, y0, side0

        # Lay vung loi ben trong de tinh gradient theo hang/cot (tranh eval bar tren/duoi va khung tieu de)
        in_y0 = max(0, min(roi.shape[0] - 8, (y0 - ya) + int(side0 * 0.06)))
        in_y1 = max(in_y0 + 8, min(roi.shape[0], (y0 - ya) + int(side0 * 0.94)))
        in_x0 = max(0, min(roi.shape[1] - 8, (x0 - xa) + int(side0 * 0.06)))
        in_x1 = max(in_x0 + 8, min(roi.shape[1], (x0 - xa) + int(side0 * 0.94)))

        # Clip gradient o 45.0 va lay trung vi/trung binh cat ngon -> xoa quan co, giu thang tắp 7 vach ban co
        gx_abs = np.minimum(np.abs(np.diff(roi[in_y0:in_y1, :], axis=1)), 45.0)
        gy_abs = np.minimum(np.abs(np.diff(roi[:, in_x0:in_x1], axis=0)), 45.0)
        gx_prof = 0.65 * np.mean(gx_abs, axis=0) + 0.35 * np.percentile(gx_abs, 60, axis=0)
        gy_prof = 0.65 * np.mean(gy_abs, axis=1) + 0.35 * np.percentile(gy_abs, 60, axis=1)

        rx = cls._refine_axis_grid_1d(gx_prof, float(x0 - xa), float(side0))
        ry = cls._refine_axis_grid_1d(gy_prof, float(y0 - ya), float(side0))

        if rx is not None and ry is not None:
            lx_f, sx_f, _ = rx
            ty_f, sy_f, _ = ry
            # Neu 2 truc cho ra kich thuoc nhat quan (ban co hinh vuong) -> khoa chinh xac tung pixel
            if abs(sx_f - sy_f) <= max(6.0, side0 * 0.025):
                s_exact = int(round(0.5 * (sx_f + sy_f)))
                cx_f = xa + lx_f + 0.5 * sx_f
                cy_f = ya + ty_f + 0.5 * sy_f
                l_exact = int(round(cx_f - 0.5 * s_exact))
                t_exact = int(round(cy_f - 0.5 * s_exact))
                l_exact = max(0, min(fw - s_exact, l_exact))
                t_exact = max(0, min(fh - s_exact, t_exact))
                # Verify checkerboard polarity va do lech voi goc thuc (chong nhay nguyen 1 o co)
                if 64 <= s_exact and l_exact + s_exact <= fw and t_exact + s_exact <= fh:
                    sc_new = cls._score_board_candidate(full_gray, l_exact, t_exact, s_exact)
                    sc_old = cls._score_board_candidate(full_gray, x0, y0, side0)
                    if sc_new >= sc_old - 2.0 and sc_new > 7.5:
                        return l_exact, t_exact, s_exact

        # Fallback: brightness snap goc (giu tuong thich nguoc cho board co vien toi dac biet)
        h_roi, w_roi = roi.shape[:2]
        col_p80 = np.percentile(roi[int(h_roi*0.15):int(h_roi*0.85), :], 80, axis=0)
        row_p80 = np.percentile(roi[:, int(w_roi*0.15):int(w_roi*0.85)], 80, axis=1)

        th_x = 0.45 * (float(np.max(col_p80)) + float(np.min(col_p80)))
        th_y = 0.45 * (float(np.max(row_p80)) + float(np.min(row_p80)))

        valid_cols = np.where(col_p80 >= max(85.0, th_x))[0]
        valid_rows = np.where(row_p80 >= max(85.0, th_y))[0]

        if valid_cols.size >= (w_roi - 4) or valid_rows.size >= (h_roi - 4):
            return x0, y0, side0

        if valid_cols.size >= int(side0 * 0.85) and valid_rows.size >= int(side0 * 0.85):
            true_l = xa + int(valid_cols[0])
            true_r = xa + int(valid_cols[-1])
            true_t = ya + int(valid_rows[0])
            true_b = ya + int(valid_rows[-1])
            w_new = true_r - true_l + 1
            h_new = true_b - true_t + 1
            if abs(w_new - h_new) <= max(10, int(side0 * 0.03)) and abs(w_new - side0) <= int(side0 * 0.06):
                s_new = int(round(0.5 * (w_new + h_new)))
                return true_l, true_t, s_new
            if w_new > h_new and abs(h_new - side0) <= int(side0 * 0.06):
                if abs(true_l - x0) > abs(true_r - (x0 + side0)):
                    return true_r - h_new + 1, true_t, h_new
                else:
                    return true_l, true_t, h_new
        return x0, y0, side0

    @classmethod
    def auto_find_chessboard_on_screen(cls) -> dict:
        best_r, best_s = None, -1.0
        gl, ngl = (15, 31, 47, 63, 79, 95, 111), (7, 23, 39, 55, 71, 87, 103, 119)
        sc = 0.5
        with mss.mss() as sct:
            monitors = sct.monitors[1:] if len(sct.monitors) > 1 else sct.monitors
            for mon in monitors:
                try:
                    raw_bgra = np.array(sct.grab(mon))
                except Exception:
                    continue
                hs, ws = raw_bgra.shape[:2]
                full_gray = cv2.cvtColor(raw_bgra, cv2.COLOR_BGRA2GRAY)
                gray = cv2.resize(full_gray, (int(ws * sc), int(hs * sc)), interpolation=cv2.INTER_AREA)
                edges = cv2.Canny(gray, 35, 120)
                edges = cv2.dilate(edges, np.ones((2, 2), np.uint8), iterations=1)
                cnts, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
                cands = []
                for cnt in cnts:
                    x, y, w, h = cv2.boundingRect(cnt)
                    if w < 110 or h < 110 or w > int(hs * sc * 0.98) or not (0.85 <= w / float(h) <= 1.15):
                        continue
                    # Thu ca min(w, h) can giua/phai neu contour dinh Eval Bar + trung binh w, h
                    if abs(w - h) <= max(4, int(0.03 * min(w, h))):
                        boxes = ((x, y, int(round(0.5 * (w + h)))),)
                    elif w > h:
                        boxes = (
                            (x + (w - h), y, h),
                            (x, y, h),
                            (x + (w - h) // 2, y, h),
                        )
                    else:
                        boxes = (
                            (x, y + (h - w) // 2, w),
                            (x, y, w),
                        )
                    for bx, by, side_half in boxes:
                        if bx < 0 or by < 0 or bx + side_half > gray.shape[1] or by + side_half > gray.shape[0]:
                            continue
                        p128 = cv2.resize(gray[by:by+side_half, bx:bx+side_half], (128, 128), interpolation=cv2.INTER_AREA).astype(np.float32)
                        gx = np.mean(np.abs(np.diff(p128[32:96, :], axis=1)), 0)
                        gy = np.mean(np.abs(np.diff(p128, axis=0)), 1)
                        rs = (np.mean([np.max(gx[k-1:k+2]) for k in gl]) / (np.mean([gx[k] for k in ngl]) + 1.0)) + (np.mean([np.max(gy[k-1:k+2]) for k in gl]) / (np.mean([gy[k] for k in ngl]) + 1.0))
                        cand_sc = cls._score_board_candidate(gray, bx, by, side_half)
                        tot = rs + max(0.0, cand_sc) * 0.04 + 1.2 * ((side_half * side_half) / float((hs * sc) ** 2))
                        if rs > 2.2 and cand_sc > 7.5:
                            cands.append((tot, bx, by, side_half))

                if not cands:
                    continue
                cands.sort(key=lambda t: t[0], reverse=True)
                # Deduplicate & tinh chinh tren full-resolution cho toi da 4 ung vien tot nhat
                picked = []
                for tot, bx, by, side_half in cands:
                    cx, cy = bx + 0.5 * side_half, by + 0.5 * side_half
                    if any(abs(cx - px) < side_half * 0.25 and abs(cy - py) < side_half * 0.25 and abs(side_half - ps) < side_half * 0.25 for px, py, ps in picked):
                        continue
                    picked.append((cx, cy, side_half))
                    fx0, fy0, fside0 = int(round(bx / sc)), int(round(by / sc)), int(round(side_half / sc))
                    tx, ty, tside = cls._snap_edges_to_board_border(full_gray, fx0, fy0, fside0)
                    # Cham diem lai tren full-res sau khi snap chinh xac 7 duong luoi
                    fp128 = cv2.resize(full_gray[ty:ty+tside, tx:tx+tside], (128, 128), interpolation=cv2.INTER_AREA).astype(np.float32)
                    fgx = np.mean(np.abs(np.diff(fp128[24:104, :], axis=1)), 0)
                    fgy = np.mean(np.abs(np.diff(fp128[:, 24:104], axis=0)), 1)
                    frs = (np.mean([np.max(fgx[k-1:k+2]) for k in gl]) / (np.mean([fgx[k] for k in ngl]) + 1.0)) + (np.mean([np.max(fgy[k-1:k+2]) for k in gl]) / (np.mean([fgy[k] for k in ngl]) + 1.0))
                    fsc = cls._score_board_candidate(full_gray, tx, ty, tside)
                    ftot = frs + max(0.0, fsc) * 0.04 + 1.2 * ((tside * tside) / float(hs * hs))
                    if ftot > best_s:
                        best_s = ftot
                        best_r = {"left": tx + mon["left"], "top": ty + mon["top"], "width": tside, "height": tside}
                    if len(picked) >= 4:
                        break
        return best_r


def _format_mode_label(ev: str) -> str:
    """Map internal ELO_PRESETS keys to current UI display names."""
    key = str(ev or "").strip().upper()
    if key == "PERSONAL":
        return "Shiro von Muzio"
    if key == "BOT":
        return "Engine SF19"
    return str(ev or "")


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


_DEFAULT_OVERLAY_UI_SPEC = {
    "palette": {
        "bgBase": "#09090b",
        "bgSurface": "#121215",
        "bgPanel": "#18181b",
        "borderSubtle": "#27272a",
        "textPrimary": "#fafafa",
        "textMuted": "#a1a1aa",
        "accentIndigo": "#6366f1",
        "accentDanger": "#ef4444",
        "accentSecondary": "#38bdf8",
        "accentCandidate": "#f59e0b",
    },
    "layout": {
        "overlayFrameRadiusPx": 12,
        "cardRadiusPx": 10,
    },
    "arrows": {
        "strokePx": 7,
    },
}


def _load_shared_overlay_ui_spec() -> dict:
    """Load shared_overlay_ui_spec.json so PyQt6 and Web Preview share identical Dark Zinc tokens."""
    spec = {
        "palette": dict(_DEFAULT_OVERLAY_UI_SPEC["palette"]),
        "layout": dict(_DEFAULT_OVERLAY_UI_SPEC["layout"]),
        "arrows": dict(_DEFAULT_OVERLAY_UI_SPEC["arrows"]),
    }
    try:
        candidates = [
            os.path.join(os.path.dirname(os.path.abspath(__file__)), "shared_overlay_ui_spec.json"),
            os.path.join(os.getcwd(), "shared_overlay_ui_spec.json"),
        ]
        for path in candidates:
            if os.path.isfile(path):
                with open(path, "r", encoding="utf-8") as fh:
                    raw = json.load(fh)
                if isinstance(raw, dict):
                    for k in ("palette", "layout", "arrows"):
                        if isinstance(raw.get(k), dict):
                            spec[k].update(raw[k])
                break
    except Exception:
        pass
    return spec


class LichessMiniBoardWidget(QWidget):
    """Compact live chessboard widget for the Lichess Bot Live Spectator Mirror."""

    _GLYPHS = {
        "P": "♙", "N": "♘", "B": "♗", "R": "♖", "Q": "♕", "K": "♔",
        "p": "♟", "n": "♞", "b": "♝", "r": "♜", "q": "♛", "k": "♚",
    }

    def __init__(self, size: int = 128, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self._fen: str = chess.STARTING_FEN
        self._board_cache: chess.Board = chess.Board()
        self._last_move: str = ""
        self._flipped: bool = False
        self._hl_squares: tuple[int, int] = (-1, -1)

    def set_position(self, fen: str, last_move_uci: str = "", flipped: bool = False):
        new_fen = str(fen) if fen else self._fen
        new_last = str(last_move_uci or "").strip().lower()
        new_flip = bool(flipped)
        if new_fen == self._fen and new_last == self._last_move and new_flip == self._flipped:
            return
        if new_fen != self._fen:
            self._fen = new_fen
            try:
                self._board_cache = chess.Board(new_fen)
            except Exception:
                self._board_cache = chess.Board()
        if new_last != self._last_move:
            self._last_move = new_last
            hl_from, hl_to = -1, -1
            if len(new_last) >= 4:
                try:
                    hl_from = chess.parse_square(new_last[:2])
                    hl_to = chess.parse_square(new_last[2:4])
                except Exception:
                    hl_from, hl_to = -1, -1
            self._hl_squares = (hl_from, hl_to)
        self._flipped = new_flip
        self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = float(self.width())
        sq = w / 8.0
        hl_from, hl_to = self._hl_squares
        b = self._board_cache
        fnt = QFont("Segoe UI Symbol", max(9, int(sq * 0.72)))
        p.setFont(fnt)
        for dr in range(8):
            for df in range(8):
                r = dr if self._flipped else (7 - dr)
                f = (7 - df) if self._flipped else df
                idx = chess.square(f, r)
                is_light = ((r + f) % 2) == 1
                col = QColor("#2f3e52") if not is_light else QColor("#6b7f99")
                if idx in (hl_from, hl_to):
                    col = QColor("#b45309") if not is_light else QColor("#d97706")
                rect = QRectF(df * sq, dr * sq, sq, sq)
                p.fillRect(rect, col)
                pc = b.piece_at(idx)
                if pc is not None:
                    sym = pc.symbol()
                    p.setPen(QColor("#f8fafc") if pc.color == chess.WHITE else QColor("#0f172a"))
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._GLYPHS.get(sym, sym))
        p.setPen(QPen(QColor(56, 189, 248, 120), 1.0))
        p.drawRect(QRectF(0.5, 0.5, w - 1.0, w - 1.0))


class ShiroAvatarWidget(QWidget):
    """Clean Portrait Stage avatar (QMovie CacheAll WebP alpha + shared artist portraits)."""

    _FACET_FILE_KEYS = {
        "YANDERE_BERSERK": "yandere_berserk",
        "COLD_PRODIGY": "cold_prodigy",
        "SLEEPY_DEREDERE": "sleepy_deredere",
        "TRICKSTER": "trickster",
    }

    def __init__(self, size: int = 56, parent=None):
        super().__init__(parent)
        self._size = max(40, int(size))
        self.setFixedSize(self._size, self._size)
        self._director = _shiro_avatar.ShiroAvatarDirector("TRICKSTER") if _shiro_avatar else None
        self._clip_dir = self._resolve_asset_dir("shiro_clips")
        self._portrait_dir = self._resolve_asset_dir("shiro_portraits")
        self._sticker_dir = self._resolve_asset_dir("shiro_stickers")
        self._default_portrait_path = self._resolve_asset_file("aistudio", "goat_b93bd0ac.png")
        self._custom_portrait_path = ""
        self._mood = ""
        self._is_thinking = False
        self._speech_text = ""
        self._movie_label = QLabel(self)
        self._movie_label.setGeometry(0, 0, self._size, self._size)
        self._movie_label.setScaledContents(True)
        self._movie_label.hide()
        self._movie: QMovie | None = None
        self._active_clip_id = ""
        self._portrait_cache: dict[tuple[str, str, bool, str, str, bool, str, str], QPixmap] = {}
        self._render_key: tuple[str, str, bool, str, str, bool, str, str] = (
            "TRICKSTER", "closed", False, "", "", False, "", ""
        )
        self._blink_count = 0
        self._is_blinking = False
        self._blink_timer = QTimer(self)
        self._blink_timer.setSingleShot(True)
        self._blink_timer.timeout.connect(self._on_blink_toggle)
        self._schedule_next_blink()

    def _resolve_asset_dir(self, subfolder: str) -> str:
        candidates = [
            os.path.join(BASE_DIR, "public", "assets", subfolder),
            os.path.join(BASE_DIR, "assets", subfolder),
        ]
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:
            candidates.insert(0, os.path.join(meipass, "public", "assets", subfolder))
        for c in candidates:
            if os.path.isdir(c):
                return c
        return ""

    def _resolve_asset_file(self, subfolder: str, filename: str) -> str:
        d = self._resolve_asset_dir(subfolder)
        if d:
            p = os.path.join(d, filename)
            if os.path.isfile(p):
                return p
        return ""

    def set_custom_portrait(self, file_path: str):
        self._custom_portrait_path = str(file_path or "").strip()
        self._portrait_cache.clear()
        self._sync_state()
        self.update()

    def _schedule_next_blink(self):
        self._blink_count += 1
        if _shiro_avatar is not None:
            ms = _shiro_avatar.compute_blink_interval_ms(self._blink_count * 97)
        else:
            ms = 4200
        self._blink_timer.start(ms)

    def _on_blink_toggle(self):
        if self._movie is not None or self._custom_portrait_path:
            self._schedule_next_blink()
            return
        self._is_blinking = not self._is_blinking
        if self._is_blinking:
            self._blink_timer.start(125)
        else:
            self._schedule_next_blink()
        self._sync_state()

    def set_facet(self, facet_name: str):
        if self._director is not None:
            self._director.set_facet(facet_name, int(time.time() * 1000))
        self._sync_state()

    def set_talking(self, active: bool):
        if self._director is not None:
            self._director.set_talking(bool(active), int(time.time() * 1000))
        self._sync_state()

    def set_thinking(self, active: bool):
        val = bool(active)
        if val != self._is_thinking:
            self._is_thinking = val
            self._sync_state()

    def set_mood(self, mood: str):
        val = str(mood or "").strip().lower()
        if val != self._mood:
            self._mood = val
            self._sync_state()

    def set_text(self, text: str):
        val = str(text or "")
        if val != self._speech_text:
            self._speech_text = val
            self._sync_state()

    def trigger_reaction(self, reaction_id: str):
        if self._director is not None:
            self._director.trigger_reaction(reaction_id, int(time.time() * 1000))
        self._sync_state()

    def _sync_state(self):
        now_ms = int(time.time() * 1000)
        if self._director is not None:
            snap = self._director.step(now_ms)
            clip_id = snap.clip_id
            filename = snap.filename
            facet = snap.facet
            mouth = snap.mouth_shape
        else:
            clip_id = "idle_trickster"
            filename = "idle_trickster.webp"
            facet = "TRICKSTER"
            mouth = "closed"

        if not self._custom_portrait_path and clip_id != self._active_clip_id:
            self._active_clip_id = clip_id
            clip_path = os.path.join(self._clip_dir, filename) if self._clip_dir else ""
            if clip_path and os.path.isfile(clip_path):
                if self._movie is not None:
                    self._movie.stop()
                    self._movie.deleteLater()
                mv = QMovie(clip_path)
                mv.setCacheMode(QMovie.CacheMode.CacheAll)
                mv.setScaledSize(QSize(self._size, self._size))
                self._movie = mv
                self._movie_label.setMovie(mv)
                self._movie_label.show()
                mv.start()
                return
            elif self._movie is not None:
                self._movie.stop()
                self._movie.deleteLater()
                self._movie = None
                self._movie_label.clear()
                self._movie_label.hide()

        if self._custom_portrait_path and self._movie is not None:
            self._movie.stop()
            self._movie.deleteLater()
            self._movie = None
            self._movie_label.clear()
            self._movie_label.hide()

        if self._movie is None:
            active_rx = snap.active_reaction if self._director is not None else ""
            new_key = (
                facet,
                mouth,
                self._is_blinking,
                self._custom_portrait_path,
                self._mood,
                self._is_thinking,
                active_rx,
                self._speech_text,
            )
            if new_key != self._render_key:
                self._render_key = new_key
                self.update()

    def _load_portrait_pixmap(
        self,
        facet: str,
        mouth: str,
        blinking: bool,
        custom_path: str,
        mood: str = "",
        is_thinking: bool = False,
        active_reaction: str = "",
        speech_text: str = "",
    ) -> QPixmap:
        s = self._size
        pm = QPixmap(s, s)
        pm.fill(Qt.GlobalColor.transparent)

        is_talking = mouth in ("open", "half")
        target_path = ""
        is_sticker = False
        if custom_path and os.path.isfile(custom_path):
            target_path = custom_path
        elif self._sticker_dir and _shiro_avatar is not None and hasattr(_shiro_avatar, "resolve_expression_sticker"):
            sticker_fn = _shiro_avatar.resolve_expression_sticker(
                facet=facet,
                mood=mood,
                is_talking=is_talking,
                is_thinking=is_thinking,
                is_blinking=blinking,
                active_reaction=active_reaction,
                text=speech_text,
            )
            cand_sticker = os.path.join(self._sticker_dir, sticker_fn)
            if os.path.isfile(cand_sticker):
                target_path = cand_sticker
                is_sticker = True

        if not target_path:
            if self._default_portrait_path and os.path.isfile(self._default_portrait_path):
                target_path = self._default_portrait_path
            elif self._portrait_dir:
                fkey = self._FACET_FILE_KEYS.get(facet, "trickster")
                expr = "blink" if blinking else ("talk" if is_talking else "idle")
                for ext in ("png", "webp", "svg"):
                    cand = os.path.join(self._portrait_dir, f"{fkey}_{expr}.{ext}")
                    if os.path.isfile(cand):
                        target_path = cand
                        break

        src_pm = QPixmap()
        if target_path:
            if target_path.lower().endswith(".svg"):
                try:
                    from PyQt6.QtSvg import QSvgRenderer
                    renderer = QSvgRenderer(target_path)
                    if renderer.isValid():
                        svg_pm = QPixmap(s, s)
                        svg_pm.fill(Qt.GlobalColor.transparent)
                        sp = QPainter(svg_pm)
                        sp.setRenderHint(QPainter.RenderHint.Antialiasing)
                        renderer.render(sp)
                        sp.end()
                        src_pm = svg_pm
                except Exception:
                    src_pm = QPixmap(target_path)
            else:
                src_pm = QPixmap(target_path)

        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0.5, 0.5, s - 1.0, s - 1.0), 12.0, 12.0)
        p.setClipPath(clip)
        p.fillRect(QRectF(0, 0, s, s), QColor("#18181b"))

        if not src_pm.isNull():
            if is_sticker:
                pad = max(2, int(round(s * 0.04)))
                box = max(1, s - pad * 2)
                scaled = src_pm.scaled(box, box, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                dx = (s - scaled.width()) // 2
                dy = (s - scaled.height()) // 2
                p.drawPixmap(dx, dy, scaled)
            else:
                scaled = src_pm.scaled(s, s, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                dx = (scaled.width() - s) // 2
                dy = int((scaled.height() - s) * 0.10)
                p.drawPixmap(0, 0, scaled, dx, dy, s, s)

        p.setClipping(False)
        border_col = "#ef4444" if facet == "YANDERE_BERSERK" else "#27272a"
        p.setPen(QPen(QColor(border_col), 1.2))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(0.6, 0.6, s - 1.2, s - 1.2), 12.0, 12.0)
        p.end()
        return pm

    def paintEvent(self, _event):
        if self._movie is not None:
            return
        pm = self._portrait_cache.get(self._render_key)
        if pm is None:
            pm = self._load_portrait_pixmap(*self._render_key)
            self._portrait_cache[self._render_key] = pm
        p = QPainter(self)
        p.drawPixmap(0, 0, pm)


# ==============================================================================
class LogDrawerWindow(QWidget):
    request_user_chat = pyqtSignal(str)
    request_toggle_ai_chat = pyqtSignal()
    request_player_reaction = pyqtSignal(str)
    request_toggle_chat_lang = pyqtSignal()
    request_toggle_lichess_gate = pyqtSignal()
    request_toggle_lichess_matchmaking = pyqtSignal()
    request_select_lichess_tc = pyqtSignal(str)
    request_challenge_lichess_user = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("Shiro")
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        _init_cfg_sz = load_config()
        _scr = QApplication.primaryScreen()
        _ag = _scr.availableGeometry() if _scr is not None else QRect(0, 0, 1280, 900)
        _min_w = min(680, max(520, _ag.width() - 32))
        _min_h = min(560, max(460, _ag.height() - 32))
        _def_w = min(880, max(_min_w, _ag.width() - 48))
        _def_h = min(840, max(_min_h, _ag.height() - 48))
        try:
            _saved_w = int(_init_cfg_sz.get("drawer_width") or _def_w)
            _saved_h = int(_init_cfg_sz.get("drawer_height") or _def_h)
        except Exception:
            _saved_w, _saved_h = _def_w, _def_h
        _start_w = max(_min_w, min(_ag.width() - 24, _saved_w))
        _start_h = max(_min_h, min(_ag.height() - 24, _saved_h))
        self._drawer_expanded = False
        self._drawer_normal_size = (_start_w, _start_h)
        self._drawer_drag_pos = None
        self._save_size_timer = QTimer(self)
        self._save_size_timer.setSingleShot(True)
        self._save_size_timer.timeout.connect(self._persist_drawer_size)
        self.setMinimumSize(_min_w, _min_h)
        self.resize(_start_w, _start_h)
        self.paused = False
        self.current_fen = chess.STARTING_FEN
        self.current_pgn = ""
        self._shiro_messages = []
        self._shiro_msg_index = {}
        _ui_spec = _load_shared_overlay_ui_spec()
        _pal = _ui_spec["palette"]
        _lay = _ui_spec["layout"]
        _frame_r = int(_lay.get("overlayFrameRadiusPx", 12))
        _card_r = int(_lay.get("cardRadiusPx", 10))
        self.container = QWidget(self)
        self.container.setGeometry(0, 0, _start_w, _start_h)
        self.container.setObjectName("DrawerCard")
        self.container.setStyleSheet(f"""
            QWidget#DrawerCard {{
                background-color: {_pal['bgBase']};
                border: 1px solid {_pal['borderSubtle']};
                border-radius: {_frame_r}px;
                color: {_pal['textPrimary']};
                font-family: 'Segoe UI', 'Inter', sans-serif;
                font-size: 13px;
            }}
            QPushButton {{
                background-color: {_pal['bgPanel']};
                border: 1px solid {_pal['borderSubtle']};
                border-radius: 8px;
                padding: 5px 10px;
                font-size: 12px;
                font-weight: 500;
                color: {_pal['textPrimary']};
            }}
            QPushButton:hover {{
                background-color: #27272a;
                border-color: #3f3f46;
            }}
            QComboBox {{
                background-color: {_pal['bgPanel']};
                border: 1px solid {_pal['borderSubtle']};
                border-radius: 8px;
                padding: 3px 8px;
                font-size: 12px;
                font-weight: 500;
                color: {_pal['textPrimary']};
            }}
            QComboBox:hover {{
                border-color: #3f3f46;
            }}
            QComboBox::drop-down {{
                border: none;
                width: 16px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {_pal['bgSurface']};
                color: {_pal['textPrimary']};
                selection-background-color: {_pal['accentIndigo']};
                selection-color: #ffffff;
                border: 1px solid {_pal['borderSubtle']};
                border-radius: 8px;
                padding: 3px;
                outline: 0;
            }}
            QScrollArea {{ background: transparent; border: none; }}
            QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px; }}
            QScrollBar::handle:vertical {{ background: {_pal['borderSubtle']}; min-height: 24px; border-radius: 3px; }}
            QScrollBar::handle:vertical:hover {{ background: #3f3f46; }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        """)

        # Outer horizontal shell: [52px Icon Rail] | [Main Surface]
        shell_hbox = QHBoxLayout(self.container)
        shell_hbox.setContentsMargins(0, 0, 0, 0)
        shell_hbox.setSpacing(0)

        # Left 52px Icon Rail (matching Dark Zinc screenshot 1:1)
        self._rail_widget = QWidget()
        self._rail_widget.setFixedWidth(52)
        self._rail_widget.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; "
            f"border-right: 1px solid {_pal['borderSubtle']}; "
            f"border-top-left-radius: {_frame_r}px; border-bottom-left-radius: {_frame_r}px;"
        )
        rail_lay = QVBoxLayout(self._rail_widget)
        rail_lay.setContentsMargins(0, 12, 0, 10)
        rail_lay.setSpacing(6)
        rail_lay.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        brand_dot = QPushButton("●")
        brand_dot.setFixedSize(34, 34)
        brand_dot.setToolTip("Shiro — kéo thanh trên để di chuyển")
        brand_dot.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            "border-radius: 9px; color: #818cf8; font-size: 13px; padding: 0px; }"
        )
        brand_dot.clicked.connect(lambda: self._switch_rail_tab(3))
        rail_lay.addWidget(brand_dot, alignment=Qt.AlignmentFlag.AlignHCenter)
        rail_lay.addSpacing(8)

        self._rail_buttons = {}
        _rail_defs = [
            (3, "✦", "Shiro Brain & Chat"),
            (1, "♟", "Board / Spectator"),
            (0, "◫", "Overlay & Log"),
            (2, "◎", "Gate & API"),
        ]
        for _tab_idx, _glyph, _tip in _rail_defs:
            rb = QPushButton(_glyph)
            rb.setFixedSize(36, 36)
            rb.setCursor(Qt.CursorShape.PointingHandCursor)
            rb.setToolTip(_tip)
            rb.clicked.connect(lambda _chk=False, i=_tab_idx: self._switch_rail_tab(i))
            self._rail_buttons[_tab_idx] = rb
            rail_lay.addWidget(rb, alignment=Qt.AlignmentFlag.AlignHCenter)

        rail_lay.addStretch(1)

        self.btn_expand = QPushButton("⤢")
        self.btn_expand.setFixedSize(34, 34)
        self.btn_expand.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_expand.setToolTip("Mở rộng / Thu gọn bảng điều khiển")
        self.btn_expand.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 8px; color: #a1a1aa; font-size: 15px; padding: 0px; }"
            "QPushButton:hover { background: #18181b; color: #fafafa; }"
        )
        self.btn_expand.clicked.connect(self._toggle_expand)
        rail_lay.addWidget(self.btn_expand, alignment=Qt.AlignmentFlag.AlignHCenter)

        btn_hide_drawer = QPushButton("×")
        btn_hide_drawer.setFixedSize(34, 34)
        btn_hide_drawer.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hide_drawer.setToolTip("Ẩn bảng (bấm ◫ trên thanh Overlay để mở lại)")
        btn_hide_drawer.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 8px; color: #a1a1aa; font-size: 17px; padding: 0px; }"
            "QPushButton:hover { background: rgba(239, 68, 68, 0.16); color: #f87171; }"
        )
        btn_hide_drawer.clicked.connect(self.hide)
        rail_lay.addWidget(btn_hide_drawer, alignment=Qt.AlignmentFlag.AlignHCenter)
        shell_hbox.addWidget(self._rail_widget)

        # Right Main Content Surface
        main_pane = QWidget()
        main_pane.setStyleSheet("background: transparent;")
        vbox = QVBoxLayout(main_pane)
        vbox.setContentsMargins(12, 10, 12, 8)
        vbox.setSpacing(8)
        shell_hbox.addWidget(main_pane, stretch=1)

        # Unified compact Mode Strip at top (hosts overlay mode controls cleanly in one quiet strip)
        mode_bar_frame = QFrame()
        mode_bar_frame.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: 10px; }}"
        )
        self.mode_strip_layout = QHBoxLayout(mode_bar_frame)
        self.mode_strip_layout.setContentsMargins(8, 6, 8, 6)
        self.mode_strip_layout.setSpacing(6)
        vbox.addWidget(mode_bar_frame)

        self._log_bar = QWidget()
        self._log_bar.setStyleSheet("background: transparent;")
        top = QHBoxLayout(self._log_bar)
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(6)
        self.lbl_panel_title = QLabel("Overlay & Log")
        self.lbl_panel_title.setStyleSheet(f"color: {_pal['textMuted']}; font-weight: 600; font-size: 11.5px; border: none; background: transparent;")
        top.addWidget(self.lbl_panel_title)
        top.addStretch()
        self.btn_pause = QPushButton("Tạm dừng")
        self.btn_pause.setFixedHeight(26)
        self.btn_pause.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {_pal['borderSubtle']}; color: {_pal['textMuted']}; border-radius: 7px; padding: 2px 8px; font-size: 11px; }}"
            f"QPushButton:hover {{ color: {_pal['textPrimary']}; border-color: #3f3f46; }}"
        )
        self.btn_pause.clicked.connect(self._toggle_pause)
        btn_pgn = QPushButton("PGN")
        btn_pgn.setFixedHeight(26)
        btn_pgn.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {_pal['borderSubtle']}; color: {_pal['textMuted']}; border-radius: 7px; padding: 2px 8px; font-size: 11px; }}"
            f"QPushButton:hover {{ color: {_pal['textPrimary']}; border-color: #3f3f46; }}"
        )
        btn_pgn.clicked.connect(self._copy_pgn)
        btn_cp = QPushButton("FEN")
        btn_cp.setFixedHeight(26)
        btn_cp.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {_pal['borderSubtle']}; color: {_pal['textMuted']}; border-radius: 7px; padding: 2px 8px; font-size: 11px; }}"
            f"QPushButton:hover {{ color: {_pal['textPrimary']}; border-color: #3f3f46; }}"
        )
        btn_cp.clicked.connect(lambda: (QApplication.clipboard().setText(self.current_fen), self.append_log_lines(["[SYSTEM] Đã copy FEN!"])))
        btn_cl = QPushButton("Xóa log")
        btn_cl.setFixedHeight(26)
        btn_cl.setToolTip("Xóa Log")
        btn_cl.setStyleSheet(
            f"QPushButton {{ background: transparent; border: 1px solid {_pal['borderSubtle']}; color: {_pal['textMuted']}; border-radius: 7px; padding: 2px 8px; font-size: 11px; }}"
            f"QPushButton:hover {{ color: {_pal['textPrimary']}; border-color: #3f3f46; }}"
        )
        btn_cl.clicked.connect(lambda: self.txt_log.clear())
        for b in (self.btn_pause, btn_pgn, btn_cp, btn_cl):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            top.addWidget(b)
        vbox.addWidget(self._log_bar)

        self.tabs = QTabWidget()
        self.tabs.tabBar().hide()
        self.tabs.setStyleSheet(
            "QTabWidget::pane { border: none; background: transparent; padding: 0px; }"
        )
        # Tab 0: Overlay (Live Diagnostics, ASCII Vision & Console Log)
        tab_live = QWidget()
        vl1 = QVBoxLayout(tab_live)
        vl1.setContentsMargins(0, 0, 0, 0)
        vl1.setSpacing(8)
        self.lbl_metrics = QLabel("FPS: --")
        self.lbl_metrics.setWordWrap(True)
        self.lbl_metrics.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; color: {_pal['textPrimary']}; font-family: 'Consolas'; "
            f"font-size: 12px; padding: 10px 12px; border-radius: {_card_r}px; border: 1px solid {_pal['borderSubtle']};"
        )
        vl1.addWidget(self.lbl_metrics)
        self.lbl_ascii = QLabel("Chưa có dữ liệu bàn cờ")
        self.lbl_ascii.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; color: {_pal['textMuted']}; font-family: 'Consolas'; "
            f"font-size: 12px; padding: 10px 12px; border-radius: {_card_r}px; border: 1px solid {_pal['borderSubtle']};"
        )
        vl1.addWidget(self.lbl_ascii)
        self.txt_log = QPlainTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setMaximumBlockCount(500)
        self.txt_log.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; color: #d4d4d8; font-family: 'Consolas'; "
            f"font-size: 12px; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; padding: 10px;"
        )
        vl1.addWidget(self.txt_log, stretch=1)

        # Tab 1: Board / Spectator (Single shared board preview + Live Spectator Mirror + PGN)
        tab_pgn = QWidget()
        vl2 = QVBoxLayout(tab_pgn)
        vl2.setContentsMargins(0, 0, 0, 0)
        vl2.setSpacing(8)

        self.lichess_mirror_frame = QFrame()
        self.lichess_mirror_frame.setVisible(True)
        self.lichess_mirror_frame.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        mir_lay = QHBoxLayout(self.lichess_mirror_frame)
        mir_lay.setContentsMargins(12, 12, 14, 12)
        mir_lay.setSpacing(14)
        self.lichess_mini_board = LichessMiniBoardWidget(size=184)
        mir_lay.addWidget(self.lichess_mini_board)
        mir_info = QVBoxLayout()
        mir_info.setSpacing(8)
        self.lbl_lichess_opponent = QLabel("Board / Spectator · Chờ ván Lichess")
        self.lbl_lichess_opponent.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 13px; font-weight: 600; border: none; background: transparent;")
        clocks_row = QHBoxLayout()
        clocks_row.setSpacing(18)
        self.lbl_lichess_clock_w = QLabel("♔ --:--")
        self.lbl_lichess_clock_w.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 20px; font-weight: 600; font-family: Consolas; border: none; background: transparent;")
        self.lbl_lichess_clock_b = QLabel("♚ --:--")
        self.lbl_lichess_clock_b.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 20px; font-weight: 600; font-family: Consolas; border: none; background: transparent;")
        clocks_row.addWidget(self.lbl_lichess_clock_w)
        clocks_row.addWidget(self.lbl_lichess_clock_b)
        clocks_row.addStretch(1)
        bub_row = QHBoxLayout()
        bub_row.setSpacing(6)
        self.lbl_lichess_badge = QLabel("")
        self.lbl_lichess_badge.setStyleSheet("color: #818cf8; font-size: 12px; font-weight: 700; border: none; background: transparent;")
        self.lbl_lichess_bubble = QLabel("Bàn cờ dùng chung: xem trước & Live Spectator khi Gate ON.")
        self.lbl_lichess_bubble.setWordWrap(True)
        self.lbl_lichess_bubble.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 12px; border: none; background: transparent;")
        bub_row.addWidget(self.lbl_lichess_badge)
        bub_row.addWidget(self.lbl_lichess_bubble, stretch=1)
        mir_info.addWidget(self.lbl_lichess_opponent)
        mir_info.addLayout(clocks_row)
        mir_info.addLayout(bub_row)
        mir_info.addStretch(1)
        mir_lay.addLayout(mir_info, stretch=1)
        vl2.addWidget(self.lichess_mirror_frame)

        self.txt_pgn_view = QPlainTextEdit()
        self.txt_pgn_view.setReadOnly(True)
        self.txt_pgn_view.setPlaceholderText("Chưa có nước đi nào")
        self.txt_pgn_view.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; color: {_pal['textPrimary']}; font-family: 'Consolas'; "
            f"font-size: 13px; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; padding: 12px;"
        )
        vl2.addWidget(self.txt_pgn_view, stretch=1)

        # Tab 2: Gate & API (Lichess Bot Gate, Auto-Match, Challenge, Local AI Status)
        tab_gate = QWidget()
        vl_gate = QVBoxLayout(tab_gate)
        vl_gate.setContentsMargins(0, 0, 0, 0)
        vl_gate.setSpacing(10)

        self._active_lichess_game_url = ""
        gate_card = QFrame()
        gate_card.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        gc_lay = QVBoxLayout(gate_card)
        gc_lay.setContentsMargins(12, 12, 12, 12)
        gc_lay.setSpacing(10)

        lichess_row = QHBoxLayout()
        lichess_row.setSpacing(8)
        self.btn_lichess_gate_tab = QPushButton("Lichess Bot Gate: OFF")
        self.btn_lichess_gate_tab.setFixedHeight(32)
        self.btn_lichess_gate_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lichess_gate_tab.setToolTip("Chế độ BOT chính thức qua Lichess API (ND-JSON). Khi ON sẽ khóa cứng Auto-Click màn hình ở OFF.")
        self.btn_lichess_gate_tab.clicked.connect(self.request_toggle_lichess_gate.emit)
        self.btn_open_lichess = QPushButton("Mở trên Lichess")
        self.btn_open_lichess.setFixedHeight(32)
        self.btn_open_lichess.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_lichess.setEnabled(False)
        self.btn_open_lichess.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 8px; padding: 4px 12px; font-size: 12px; font-weight: 500; color: {_pal['textPrimary']}; }} "
            "QPushButton:disabled { color: #52525b; }"
        )
        self.btn_open_lichess.clicked.connect(self._open_active_lichess_game)
        self.lbl_lichess_status = QLabel("OFF · Auto-Click độc lập")
        self.lbl_lichess_status.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 11.5px; border: none; background: transparent;")
        lichess_row.addWidget(self.btn_lichess_gate_tab)
        lichess_row.addWidget(self.btn_open_lichess)
        lichess_row.addWidget(self.lbl_lichess_status, stretch=1)
        gc_lay.addLayout(lichess_row)

        mm_row = QHBoxLayout()
        mm_row.setSpacing(6)
        self.btn_lichess_auto_match = QPushButton("Auto-Match: OFF")
        self.btn_lichess_auto_match.setFixedHeight(30)
        self.btn_lichess_auto_match.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lichess_auto_match.setToolTip("Tự động thách đấu các tài khoản BOT online (có cooldown lịch sự, không spam người thật).")
        self.btn_lichess_auto_match.clicked.connect(self.request_toggle_lichess_matchmaking.emit)
        self.cmb_lichess_tc = QComboBox()
        self.cmb_lichess_tc.addItems(["3+2", "5+3"])
        self.cmb_lichess_tc.setFixedSize(68, 30)
        self.cmb_lichess_tc.currentTextChanged.connect(self.request_select_lichess_tc.emit)
        self.txt_lichess_target = QLineEdit()
        self.txt_lichess_target.setFixedHeight(30)
        self.txt_lichess_target.setPlaceholderText("username...")
        self.txt_lichess_target.setStyleSheet(
            f"QLineEdit {{ background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 8px; padding: 0px 10px; color: {_pal['textPrimary']}; font-size: 12px; }}"
        )
        self.btn_lichess_challenge = QPushButton("Thách đấu")
        self.btn_lichess_challenge.setFixedHeight(30)
        self.btn_lichess_challenge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_lichess_challenge.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['accentIndigo']}; border: 1px solid {_pal['accentIndigo']}; "
            "border-radius: 8px; padding: 3px 12px; font-size: 12px; font-weight: 600; color: #ffffff; }"
            "QPushButton:hover { background-color: #5457e5; }"
        )
        self.btn_lichess_challenge.clicked.connect(
            lambda: self.request_challenge_lichess_user.emit(self.txt_lichess_target.text().strip())
        )
        mm_row.addWidget(self.btn_lichess_auto_match)
        mm_row.addWidget(self.cmb_lichess_tc)
        mm_row.addWidget(self.txt_lichess_target, stretch=1)
        mm_row.addWidget(self.btn_lichess_challenge)
        gc_lay.addLayout(mm_row)

        api_row = QHBoxLayout()
        api_row.setSpacing(8)
        self.lbl_shiro_state = QLabel("Sẵn sàng")
        self.lbl_shiro_state.setStyleSheet(
            f"background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 8px; padding: 5px 10px; color: {_pal['textPrimary']}; font-size: 11.5px; font-weight: 500;"
        )
        self.btn_ai_chat_tab = QPushButton("AI: ON")
        self.btn_ai_chat_tab.setFixedHeight(30)
        self.btn_ai_chat_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_ai_chat_tab.setToolTip("Bật/Tắt chat Shiro AI local (Ollama; tự fallback Offline nếu server tắt)")
        self.btn_ai_chat_tab.clicked.connect(self.request_toggle_ai_chat.emit)
        self.btn_chat_lang_tab = QPushButton("EN")
        self.btn_chat_lang_tab.setFixedHeight(30)
        self.btn_chat_lang_tab.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_chat_lang_tab.setToolTip("Switch Shiro chat language: EN (default VTuber) / VI (backup)")
        self.btn_chat_lang_tab.clicked.connect(self.request_toggle_chat_lang.emit)
        api_row.addWidget(self.lbl_shiro_state, stretch=1)
        api_row.addWidget(self.btn_ai_chat_tab)
        api_row.addWidget(self.btn_chat_lang_tab)
        gc_lay.addLayout(api_row)
        vl_gate.addWidget(gate_card)

        self.lbl_local_ai_status = QLabel("Local AI (Ollama): Đang kiểm tra...")
        self.lbl_local_ai_status.setWordWrap(True)
        self.lbl_local_ai_status.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: {_card_r}px; padding: 12px; color: {_pal['textPrimary']}; font-family: 'Consolas'; font-size: 11.5px;"
        )
        vl_gate.addWidget(self.lbl_local_ai_status)

        lbl_gate_note = QLabel(
            "• Lichess Bot Gate ON sẽ khóa cứng Auto-Click ở OFF để an toàn; xem trực tiếp tại Board / Spectator.\n"
            "• Local AI (Ollama) tự khởi động ngầm cùng app và tự tắt khi thoát (nếu không được mở sẵn bên ngoài)."
        )
        lbl_gate_note.setWordWrap(True)
        lbl_gate_note.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: {_card_r}px; padding: 12px; color: {_pal['textMuted']}; font-size: 11.5px;"
        )
        vl_gate.addWidget(lbl_gate_note)
        vl_gate.addStretch(1)

        # Tab 3: Shiro Brain & Chat — Clean Dark Zinc 2-column QSplitter
        tab_mem = QWidget()
        tab_mem_lay = QVBoxLayout(tab_mem)
        tab_mem_lay.setContentsMargins(0, 0, 0, 0)
        tab_mem_lay.setSpacing(6)

        self.brain_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.brain_splitter.setChildrenCollapsible(False)
        self.brain_splitter.setStyleSheet(
            f"QSplitter::handle {{ background: {_pal['borderSubtle']}; width: 2px; margin: 6px 4px; border-radius: 1px; }}"
            f"QSplitter::handle:hover {{ background: {_pal['accentIndigo']}; }}"
        )

        # Left pane: scrollable Brain telemetry + Ebbinghaus memory
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setMinimumWidth(335)
        left_scroll.setFrameShape(QFrame.Shape.NoFrame)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left_widget = QWidget()
        left_widget.setStyleSheet("background: transparent;")
        vl3 = QVBoxLayout(left_widget)
        vl3.setContentsMargins(0, 0, 8, 0)
        vl3.setSpacing(8)

        cfg_p = load_config()
        prof_card = QFrame()
        prof_card.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        pf_lay = QVBoxLayout(prof_card)
        pf_lay.setContentsMargins(12, 10, 12, 10)
        pf_lay.setSpacing(8)

        pers_row1 = QHBoxLayout()
        lbl_st = QLabel("Tính cách")
        lbl_st.setStyleSheet(f"color: {_pal['textMuted']}; font-weight: 600; font-size: 12px; border: none; background: transparent;")
        self.cmb_personal_style = QComboBox()
        self.cmb_personal_style.setFixedHeight(30)
        self._style_keys = ["auto", "attacker", "tactician", "solid", "intuition", "flow"]
        for _lbl in ("Tự học (Adaptive)", "Sát thủ (Tấn công)", "Chiến thuật (Gài bẫy)", "Điềm tĩnh (Vững)", "Trực giác (Tự do)", "Linh hoạt (Tự nhiên)"):
            self.cmb_personal_style.addItem(_lbl)
        _cur_st = str(cfg_p.get("personal_style_mode", "auto") or "auto").lower()
        self.cmb_personal_style.setCurrentIndex(self._style_keys.index(_cur_st) if _cur_st in self._style_keys else 0)
        self.cmb_personal_style.currentIndexChanged.connect(self._on_personal_cfg_changed)
        pers_row1.addWidget(lbl_st)
        pers_row1.addWidget(self.cmb_personal_style, stretch=1)
        pf_lay.addLayout(pers_row1)

        elo_r = QHBoxLayout()
        self.lbl_elo_val = QLabel(f"Elo: {int(cfg_p.get('personal_elo', 2050))}")
        self.lbl_elo_val.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 11.5px; font-weight: 500; font-family: Consolas; min-width: 78px; border: none; background: transparent;")
        self.sld_personal_elo = QSlider(Qt.Orientation.Horizontal)
        self.sld_personal_elo.setRange(1400, 2400)
        self.sld_personal_elo.setSingleStep(50)
        self.sld_personal_elo.setValue(max(1400, min(2400, int(cfg_p.get("personal_elo", 2050)))))
        self.sld_personal_elo.valueChanged.connect(self._on_personal_slider_changed)
        self.sld_personal_elo.sliderReleased.connect(self._on_personal_cfg_changed)
        elo_r.addWidget(self.lbl_elo_val)
        elo_r.addWidget(self.sld_personal_elo, stretch=1)
        pf_lay.addLayout(elo_r)

        str_r = QHBoxLayout()
        _cur_str_pct = int(round(float(cfg_p.get("personal_style_strength", 1.0)) * 100))
        self.lbl_str_val = QLabel(f"Cá tính: {_cur_str_pct}%")
        self.lbl_str_val.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 11.5px; font-weight: 500; font-family: Consolas; min-width: 88px; border: none; background: transparent;")
        self.sld_personal_str = QSlider(Qt.Orientation.Horizontal)
        self.sld_personal_str.setRange(30, 150)
        self.sld_personal_str.setSingleStep(10)
        self.sld_personal_str.setValue(max(30, min(150, _cur_str_pct)))
        self.sld_personal_str.valueChanged.connect(self._on_personal_slider_changed)
        self.sld_personal_str.sliderReleased.connect(self._on_personal_cfg_changed)
        str_r.addWidget(self.lbl_str_val)
        str_r.addWidget(self.sld_personal_str, stretch=1)
        pf_lay.addLayout(str_r)

        mem_btns = QHBoxLayout()
        mem_btns.setSpacing(6)
        btn_load_pgn = QPushButton("Nạp PGN")
        btn_load_pgn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_load_pgn.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['accentIndigo']}; border: 1px solid {_pal['accentIndigo']}; color: #ffffff; border-radius: 7px; padding: 4px 10px; font-size: 11.5px; }}"
            "QPushButton:hover { background-color: #5457e5; }"
        )
        btn_load_pgn.clicked.connect(self._import_pgn_clicked)
        btn_ref_mem = QPushButton("Làm mới")
        btn_ref_mem.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_ref_mem.setStyleSheet(f"QPushButton {{ background: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; color: {_pal['textPrimary']}; border-radius: 7px; padding: 4px 10px; font-size: 11.5px; }}")
        btn_ref_mem.clicked.connect(self.refresh_memory_tab)
        btn_clr_mem = QPushButton("Dọn DB")
        btn_clr_mem.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clr_mem.setStyleSheet(
            f"QPushButton {{ background: {_pal['bgPanel']}; border: 1px solid rgba(239, 68, 68, 0.35); color: #fca5a5; border-radius: 7px; padding: 4px 10px; font-size: 11.5px; }}"
            "QPushButton:hover { background: rgba(239, 68, 68, 0.16); }"
        )
        btn_clr_mem.clicked.connect(self._clear_memory_clicked)
        mem_btns.addWidget(btn_load_pgn)
        mem_btns.addWidget(btn_ref_mem)
        mem_btns.addWidget(btn_clr_mem)
        mem_btns.addStretch()
        pf_lay.addLayout(mem_btns)
        vl3.addWidget(prof_card)

        # Mood Card (Soul v4.1)
        mood_card = QFrame()
        mood_card.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        mood_box = QVBoxLayout(mood_card)
        mood_box.setContentsMargins(12, 10, 12, 10)
        mood_box.setSpacing(6)

        def _make_mood_bar(label_txt: str, bar_color: str):
            r = QHBoxLayout()
            r.setSpacing(8)
            lb = QLabel(label_txt)
            lb.setFixedWidth(120)
            lb.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 11.5px; font-weight: 500; border: none; background: transparent;")
            pb = QProgressBar()
            pb.setRange(0, 100)
            pb.setValue(0)
            pb.setFixedHeight(14)
            pb.setFormat("%.0f%%")
            pb.setStyleSheet(
                f"QProgressBar {{ background: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
                f"border-radius: 5px; color: {_pal['textPrimary']}; font-size: 9.5px; font-weight: 600; text-align: center; }} "
                f"QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 4px; }}"
            )
            r.addWidget(lb)
            r.addWidget(pb, stretch=1)
            mood_box.addLayout(r)
            return pb

        self.pb_mood_tilt = _make_mood_bar("Cay cú / Yandere", "#ef4444")
        self.pb_mood_conf = _make_mood_bar("Tự tin / Autopilot", "#6366f1")
        self.pb_mood_fatigue = _make_mood_bar("Mệt mỏi", "#71717a")

        self.lbl_bond_summary = QLabel("Bond: Stranger · Aff +0 · Res 25")
        self.lbl_bond_summary.setWordWrap(True)
        self.lbl_bond_summary.setStyleSheet(
            f"color: {_pal['textMuted']}; font-size: 11px; font-weight: 500; "
            f"border: none; border-top: 1px solid {_pal['borderSubtle']}; padding-top: 6px; background: transparent;"
        )
        mood_box.addWidget(self.lbl_bond_summary)
        vl3.addWidget(mood_card)

        # Neural 24-Neuron Card (LTC + LIF)
        neural_frame = QFrame()
        neural_frame.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        nf_lay = QVBoxLayout(neural_frame)
        nf_lay.setContentsMargins(12, 10, 12, 10)
        nf_lay.setSpacing(6)

        nf_hdr = QHBoxLayout()
        lbl_nf_title = QLabel("Vi mạch 24 Nơ-ron")
        lbl_nf_title.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 12px; font-weight: 600; border: none; background: transparent;")
        self.lbl_neural_spike = QLabel("Ổn định")
        self.lbl_neural_spike.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 10.5px; font-weight: 600; border: none; background: transparent;")
        self.btn_reset_neural = QPushButton("Reset")
        self.btn_reset_neural.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_neural.setStyleSheet(
            f"QPushButton {{ background: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"color: {_pal['textMuted']}; border-radius: 6px; padding: 2px 8px; font-size: 10.5px; }}"
        )
        self.btn_reset_neural.clicked.connect(self._reset_neural_clicked)
        nf_hdr.addWidget(lbl_nf_title)
        nf_hdr.addStretch(1)
        nf_hdr.addWidget(self.lbl_neural_spike)
        nf_hdr.addWidget(self.btn_reset_neural)
        nf_lay.addLayout(nf_hdr)

        def _make_chem_bar(label_txt: str, bar_color: str):
            r = QHBoxLayout()
            r.setSpacing(8)
            lb = QLabel(label_txt)
            lb.setFixedWidth(74)
            lb.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 10.5px; font-weight: 500; border: none; background: transparent;")
            pb = QProgressBar()
            pb.setRange(0, 100)
            pb.setValue(50)
            pb.setFixedHeight(12)
            pb.setFormat("%v%")
            pb.setStyleSheet(
                f"QProgressBar {{ background: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
                f"border-radius: 4px; color: {_pal['textPrimary']}; font-size: 9px; font-weight: 600; text-align: center; }} "
                f"QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 3px; }}"
            )
            r.addWidget(lb)
            r.addWidget(pb, stretch=1)
            nf_lay.addLayout(r)
            return pb

        self.pb_neural_dopamine = _make_chem_bar("Dopamine", "#6366f1")
        self.pb_neural_cortisol = _make_chem_bar("Cortisol", "#ef4444")
        self.pb_neural_adrenaline = _make_chem_bar("Adrenaline", "#38bdf8")

        self._neural_cells = []
        grid_n = QGridLayout()
        grid_n.setSpacing(3)
        for _i in range(24):
            _lbl_c = QLabel("")
            _lbl_c.setFixedHeight(14)
            _lbl_c.setStyleSheet(f"background: {_pal['bgPanel']}; border-radius: 3px; border: 1px solid {_pal['borderSubtle']};")
            self._neural_cells.append(_lbl_c)
            grid_n.addWidget(_lbl_c, _i // 8, _i % 8)
        nf_lay.addLayout(grid_n)
        vl3.addWidget(neural_frame)

        # Fair-Play / Suspicion Card (Irwin + Kaladin 1:1 parity with BrainSuitePanel.tsx)
        fp_card = QFrame()
        fp_card.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        fp_lay = QVBoxLayout(fp_card)
        fp_lay.setContentsMargins(12, 10, 12, 10)
        fp_lay.setSpacing(6)

        fp_hdr = QHBoxLayout()
        fp_hdr.setSpacing(6)
        lbl_fp_title = QLabel("Fair-Play (Irwin + Kaladin)")
        lbl_fp_title.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 12px; font-weight: 600; border: none; background: transparent;")
        self.lbl_fp_match = QLabel("match-0")
        self.lbl_fp_match.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 10px; border: none; background: transparent;")
        fp_hdr.addWidget(lbl_fp_title)
        fp_hdr.addStretch(1)
        fp_hdr.addWidget(self.lbl_fp_match)
        fp_lay.addLayout(fp_hdr)

        def _make_fp_side_box(title_txt: str):
            box = QFrame()
            box.setStyleSheet(
                f"QFrame {{ background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; border-radius: 8px; }}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(8, 6, 8, 6)
            bl.setSpacing(4)
            hr = QHBoxLayout()
            lt = QLabel(title_txt)
            lt.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 10.5px; font-weight: 600; border: none; background: transparent;")
            lr = QLabel("MẪU 0")
            lr.setStyleSheet("color: #94a3b8; font-size: 9px; font-weight: 700; border: 1px solid #27272a; border-radius: 4px; padding: 1px 4px; background: #121215;")
            hr.addWidget(lt)
            hr.addStretch(1)
            hr.addWidget(lr)
            bl.addLayout(hr)

            ls = QLabel("Giống người: 100% · Nghi: 0%")
            ls.setStyleSheet("color: #6ee7b7; font-size: 10px; font-weight: 600; border: none; background: transparent;")
            bl.addWidget(ls)

            def _fp_bar(lbl_s: str, col_hex: str):
                rr = QHBoxLayout()
                rr.setSpacing(4)
                lb = QLabel(lbl_s)
                lb.setFixedWidth(42)
                lb.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 9.5px; border: none; background: transparent;")
                pb = QProgressBar()
                pb.setRange(0, 100)
                pb.setValue(0)
                pb.setFixedHeight(9)
                pb.setFormat("%v")
                pb.setStyleSheet(
                    f"QProgressBar {{ background: {_pal['bgBase']}; border: 1px solid {_pal['borderSubtle']}; "
                    f"border-radius: 4px; color: {_pal['textPrimary']}; font-size: 8px; text-align: center; }} "
                    f"QProgressBar::chunk {{ background-color: {col_hex}; border-radius: 3px; }}"
                )
                rr.addWidget(lb)
                rr.addWidget(pb, stretch=1)
                bl.addLayout(rr)
                return pb

            pb_i = _fp_bar("Irwin", _pal["accentIndigo"])
            pb_k = _fp_bar("Kaladin", _pal["accentCandidate"])
            lf = QLabel("Đang thu thập mẫu…")
            lf.setWordWrap(True)
            lf.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 9px; border: none; background: transparent;")
            bl.addWidget(lf)
            return box, lr, ls, pb_i, pb_k, lf

        fp_grid = QHBoxLayout()
        fp_grid.setSpacing(6)
        p_box, self.lbl_fp_p_risk, self.lbl_fp_p_score, self.pb_fp_p_irwin, self.pb_fp_p_kaladin, self.lbl_fp_p_flags = _make_fp_side_box("Đối thủ")
        b_box, self.lbl_fp_b_risk, self.lbl_fp_b_score, self.pb_fp_b_irwin, self.pb_fp_b_kaladin, self.lbl_fp_b_flags = _make_fp_side_box("Shiro")
        fp_grid.addWidget(p_box, stretch=1)
        fp_grid.addWidget(b_box, stretch=1)
        fp_lay.addLayout(fp_grid)
        vl3.addWidget(fp_card)

        lbl_traps_hdr = QLabel("Bộ nhớ Ebbinghaus (LRU 500)")
        lbl_traps_hdr.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 11.5px; font-weight: 600; border: none; background: transparent;")
        vl3.addWidget(lbl_traps_hdr)

        self.txt_memory_view = QPlainTextEdit()
        self.txt_memory_view.setReadOnly(True)
        self.txt_memory_view.setMinimumHeight(150)
        self.txt_memory_view.setStyleSheet(
            f"background-color: {_pal['bgSurface']}; color: #d4d4d8; font-family: 'Consolas'; "
            f"font-size: 11.5px; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; padding: 10px;"
        )
        vl3.addWidget(self.txt_memory_view, stretch=1)
        left_scroll.setWidget(left_widget)

        # Right pane: Dedicated Shiro Chat (EXACT match to the uploaded Dark Zinc screenshot!)
        right_widget = QWidget()
        right_widget.setMinimumWidth(320)
        right_widget.setStyleSheet("background: transparent;")
        vl_chat = QVBoxLayout(right_widget)
        vl_chat.setContentsMargins(4, 0, 0, 0)
        vl_chat.setSpacing(8)

        # Hero Shiro Card (portrait 56x56 + "Shiro · Trickster" + speech bubble with indigo left bar)
        self.shiro_hero_card = QFrame()
        self.shiro_hero_card.setStyleSheet(
            f"QFrame {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; }}"
        )
        sh_lay = QHBoxLayout(self.shiro_hero_card)
        sh_lay.setContentsMargins(12, 12, 12, 12)
        sh_lay.setSpacing(12)
        self.shiro_avatar = ShiroAvatarWidget(size=56)
        sh_lay.addWidget(self.shiro_avatar, alignment=Qt.AlignmentFlag.AlignTop)

        sh_right = QVBoxLayout()
        sh_right.setSpacing(6)
        sh_title_row = QHBoxLayout()
        sh_title_row.setSpacing(6)
        lbl_shiro_name = QLabel("Shiro")
        lbl_shiro_name.setStyleSheet(f"color: {_pal['textPrimary']}; font-size: 13px; font-weight: 700; border: none; background: transparent;")
        self.lbl_shiro_facet = QLabel("· Trickster")
        self.lbl_shiro_facet.setStyleSheet(f"color: {_pal['textMuted']}; font-size: 12px; font-weight: 500; border: none; background: transparent;")
        self.lbl_shiro_mood = QLabel("")
        self.lbl_shiro_mood.setVisible(False)
        btn_clr_chat = QPushButton("↺")
        btn_clr_chat.setFixedSize(26, 24)
        btn_clr_chat.setToolTip("Xóa lịch sử chat Shiro")
        btn_clr_chat.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clr_chat.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 6px; color: #a1a1aa; font-size: 13px; padding: 0px; }"
            "QPushButton:hover { background: #18181b; color: #fafafa; }"
        )
        btn_clr_chat.clicked.connect(self.clear_shiro_chat)
        sh_title_row.addWidget(lbl_shiro_name)
        sh_title_row.addWidget(self.lbl_shiro_facet)
        sh_title_row.addStretch(1)
        sh_title_row.addWidget(btn_clr_chat)
        sh_right.addLayout(sh_title_row)

        self.lbl_shiro_hero_line = QLabel("No rush, the board is still pretty balanced.")
        self.lbl_shiro_hero_line.setTextFormat(Qt.TextFormat.RichText)
        self.lbl_shiro_hero_line.setWordWrap(True)
        self.lbl_shiro_hero_line.setStyleSheet(
            f"background-color: {_pal['bgPanel']}; color: {_pal['textPrimary']}; "
            f"border: none; border-left: 3px solid {_pal['accentIndigo']}; "
            "border-radius: 0px; border-top-right-radius: 8px; border-bottom-right-radius: 8px; "
            "padding: 7px 10px; font-size: 12.5px;"
        )
        self._hero_last_raw = ""
        self._hero_tokens = []
        self._hero_pos = 0
        self._hero_timer = QTimer(self)
        self._hero_timer.setSingleShot(True)
        self._hero_timer.timeout.connect(self._tick_hero_katana)
        sh_right.addWidget(self.lbl_shiro_hero_line)
        sh_lay.addLayout(sh_right, stretch=1)
        vl_chat.addWidget(self.shiro_hero_card)

        self.txt_shiro_log = QTextBrowser()
        self.txt_shiro_log.setOpenExternalLinks(False)
        self.txt_shiro_log.setMinimumHeight(200)
        self.txt_shiro_log.setStyleSheet(
            f"QTextBrowser {{ background-color: {_pal['bgSurface']}; color: {_pal['textPrimary']}; "
            f"border: 1px solid {_pal['borderSubtle']}; border-radius: {_card_r}px; padding: 10px; font-family: 'Segoe UI'; font-size: 12.5px; }}"
        )
        vl_chat.addWidget(self.txt_shiro_log, stretch=1)

        shiro_react = QHBoxLayout()
        shiro_react.setContentsMargins(0, 0, 0, 0)
        shiro_react.setSpacing(6)
        btn_style_react = (
            f"QPushButton {{ background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 8px; padding: 5px 8px; font-size: 12px; font-weight: 500; color: {_pal['textPrimary']}; }} "
            "QPushButton:hover { background-color: #27272a; border-color: #3f3f46; }"
        )
        self.btn_react_pat = QPushButton("Xoa đầu")
        self.btn_react_pat.setFixedHeight(32)
        self.btn_react_pat.setToolTip("Giảm cay cú, tăng tự tin → dễ vào Autopilot chủ quan")
        self.btn_react_pat.setStyleSheet(btn_style_react)
        self.btn_react_pat.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_react_pat.clicked.connect(lambda: self.request_player_reaction.emit("pat"))

        self.btn_react_tease = QPushButton("Chọc quê")
        self.btn_react_tease.setFixedHeight(32)
        self.btn_react_tease.setToolTip("Tăng +2.0 Cay cú (+0.5 nếu vừa đi hớ), dễ kích hoạt Yandere khô máu")
        self.btn_react_tease.setStyleSheet(btn_style_react)
        self.btn_react_tease.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_react_tease.clicked.connect(lambda: self.request_player_reaction.emit("tease"))

        self.btn_react_draw = QPushButton("Xin hòa")
        self.btn_react_draw.setFixedHeight(32)
        self.btn_react_draw.setToolTip("Ưu thế/Yandere → từ chối thẳng; mệt/lép → miễn cưỡng đồng ý")
        self.btn_react_draw.setStyleSheet(btn_style_react)
        self.btn_react_draw.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_react_draw.clicked.connect(lambda: self.request_player_reaction.emit("offer_draw"))

        self.btn_grudge_puzzle = QPushButton("Grudge Puzzle")
        self.btn_grudge_puzzle.setFixedHeight(32)
        self.btn_grudge_puzzle.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_grudge_puzzle.setToolTip("Mở lại nước blunder cũ từ memory.db v5 để luyện phản xạ (Ebbinghaus +1/+3/+7/+14 ngày)")
        _set_style_if_changed(self.btn_grudge_puzzle, "idle", btn_style_react)
        self.btn_grudge_puzzle.clicked.connect(self._on_open_grudge_puzzle)

        shiro_react.addWidget(self.btn_react_pat, stretch=1)
        shiro_react.addWidget(self.btn_react_tease, stretch=1)
        shiro_react.addWidget(self.btn_react_draw, stretch=1)
        shiro_react.addWidget(self.btn_grudge_puzzle, stretch=1)
        vl_chat.addLayout(shiro_react)

        shiro_comp = QHBoxLayout()
        shiro_comp.setSpacing(6)
        self.txt_shiro_chat = QLineEdit()
        self.txt_shiro_chat.setFixedHeight(36)
        self.txt_shiro_chat.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.txt_shiro_chat.setAttribute(Qt.WidgetAttribute.WA_InputMethodEnabled, True)
        self.txt_shiro_chat.setPlaceholderText("Message Shiro... (Enter to send)")
        self.txt_shiro_chat.setStyleSheet(
            f"QLineEdit {{ background-color: {_pal['bgSurface']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 9px; padding: 0px 12px; color: {_pal['textPrimary']}; font-size: 12.5px; }}"
            f"QLineEdit:focus {{ border: 1px solid {_pal['accentIndigo']}; }}"
        )
        self.txt_shiro_chat.returnPressed.connect(self._emit_user_chat)
        self.txt_shiro_chat.installEventFilter(self)
        self.btn_shiro_send = QPushButton("Gửi")
        self.btn_shiro_send.setFixedHeight(36)
        self.btn_shiro_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_shiro_send.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['accentIndigo']}; border: 1px solid {_pal['accentIndigo']}; border-radius: 9px; "
            "padding: 0px 18px; font-size: 12.5px; font-weight: 600; color: #ffffff; } "
            "QPushButton:hover { background-color: #5457e5; }"
        )
        self.btn_shiro_send.clicked.connect(self._emit_user_chat)
        shiro_comp.addWidget(self.txt_shiro_chat, stretch=1)
        shiro_comp.addWidget(self.btn_shiro_send)
        vl_chat.addLayout(shiro_comp)

        self.brain_splitter.addWidget(left_scroll)
        self.brain_splitter.addWidget(right_widget)
        self.brain_splitter.setStretchFactor(0, 5)
        self.brain_splitter.setStretchFactor(1, 6)
        self.brain_splitter.setSizes([380, 420])
        tab_mem_lay.addWidget(self.brain_splitter, stretch=1)

        self.tabs.addTab(tab_live, "Overlay")
        self.tabs.addTab(tab_pgn, "Board")
        self.tabs.addTab(tab_gate, "Gate")
        self.tabs.addTab(tab_mem, "Shiro")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        vbox.addWidget(self.tabs, stretch=1)

        # Minimal transparent bottom resize grip
        footer = QHBoxLayout()
        footer.setContentsMargins(2, 0, 0, 0)
        footer.setSpacing(6)
        lbl_grip_hint = QLabel("Kéo thanh trên để di chuyển · Kéo góc phải dưới để chỉnh cỡ")
        lbl_grip_hint.setStyleSheet("color: #52525b; font-size: 10px; border: none; background: transparent;")
        self._size_grip = QSizeGrip(self.container)
        self._size_grip.setFixedSize(14, 14)
        self._size_grip.setToolTip("Kéo để thay đổi kích thước bảng điều khiển")
        self._size_grip.setStyleSheet(
            "QSizeGrip { background: rgba(99, 102, 241, 0.25); border-top-left-radius: 5px; border-bottom-right-radius: 10px; }"
            "QSizeGrip:hover { background: rgba(99, 102, 241, 0.65); }"
        )
        footer.addWidget(lbl_grip_hint)
        footer.addStretch(1)
        footer.addWidget(self._size_grip)
        vbox.addLayout(footer)
        self._on_personal_profile_updated = None
        self._on_reset_neural_core = None
        self._neural_readout_provider = None
        _init_cfg = load_config()
        self.set_ai_chat_enabled(bool(_init_cfg.get("ai_chat_enabled", True)))
        self.set_chat_language(str(_init_cfg.get("chat_language", "en") or "en"))
        self._switch_rail_tab(3)
        self._render_shiro_chat()
        self.refresh_memory_tab()

    def eventFilter(self, obj, event):
        try:
            if obj is getattr(self, "txt_shiro_chat", None) and event.type() == event.Type.MouseButtonPress:
                self.container.setVisible(True)
                set_window_click_through(self, False)
                self.raise_()
                self.activateWindow()
                self.txt_shiro_chat.setFocus(Qt.FocusReason.MouseFocusReason)
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def mousePressEvent(self, e):
        try:
            self.raise_()
            self.activateWindow()
            if e.button() == Qt.MouseButton.LeftButton and e.position().y() <= 46:
                self._drawer_drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
                e.accept()
                return
        except Exception:
            pass
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        try:
            if self._drawer_drag_pos is not None and (e.buttons() & Qt.MouseButton.LeftButton):
                self.move(e.globalPosition().toPoint() - self._drawer_drag_pos)
                e.accept()
                return
        except Exception:
            pass
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e):
        self._drawer_drag_pos = None
        super().mouseReleaseEvent(e)

    def _switch_rail_tab(self, idx: int):
        if hasattr(self, "tabs"):
            self.tabs.setCurrentIndex(int(idx))
        self._on_tab_changed(int(idx))

    def _on_tab_changed(self, idx: int):
        titles = {
            0: "Overlay & Log",
            1: "Board / Spectator",
            2: "Gate & API",
            3: "Shiro · Chat & Brain",
        }
        if hasattr(self, "_log_bar"):
            self._log_bar.setVisible(idx in (0, 1))
        if hasattr(self, "lbl_panel_title"):
            _set_text_if_changed(self.lbl_panel_title, titles.get(idx, "Shiro"))
        for tab_i, btn in getattr(self, "_rail_buttons", {}).items():
            active = (tab_i == idx)
            _set_style_if_changed(
                btn,
                active,
                "QPushButton { background-color: rgba(99, 102, 241, 0.18); border: 1px solid rgba(99, 102, 241, 0.42); "
                "border-radius: 9px; color: #a5b4fc; font-size: 16px; padding: 0px; }"
                if active
                else "QPushButton { background: transparent; border: 1px solid transparent; "
                     "border-radius: 9px; color: #71717a; font-size: 16px; padding: 0px; }"
                     "QPushButton:hover { background: #18181b; color: #fafafa; }",
            )
        if idx == 3:
            self.refresh_memory_tab()

    def _toggle_expand(self):
        scr = QApplication.screenAt(self.frameGeometry().center()) or QApplication.primaryScreen()
        ag = scr.availableGeometry() if scr is not None else QRect(0, 0, 1280, 900)
        if not self._drawer_expanded:
            self._drawer_normal_size = (self.width(), self.height())
            new_w = min(1080, max(self.minimumWidth(), ag.width() - 32))
            new_h = min(920, max(self.minimumHeight(), ag.height() - 32))
            self._drawer_expanded = True
            self.btn_expand.setText("⤡")
            self.btn_expand.setToolTip("Thu gọn bảng điều khiển")
        else:
            new_w, new_h = self._drawer_normal_size
            new_w = max(self.minimumWidth(), min(ag.width() - 24, new_w))
            new_h = max(self.minimumHeight(), min(ag.height() - 24, new_h))
            self._drawer_expanded = False
            self.btn_expand.setText("⤢")
            self.btn_expand.setToolTip("Mở rộng bảng điều khiển")
        self.resize(new_w, new_h)
        if scr is not None:
            nx = max(ag.left(), min(self.x(), ag.right() - new_w + 1))
            ny = max(ag.top(), min(self.y(), ag.bottom() - new_h + 1))
            self.move(nx, ny)
        if hasattr(self, "brain_splitter"):
            self.brain_splitter.setSizes([int(new_w * 0.44), int(new_w * 0.48)])
        self._persist_drawer_size()

    def _persist_drawer_size(self):
        try:
            save_config({"drawer_width": int(self.width()), "drawer_height": int(self.height())})
        except Exception:
            pass

    def _emit_user_chat(self):
        msg = self.txt_shiro_chat.text().strip()
        if not msg:
            return
        self.txt_shiro_chat.clear()
        self.request_user_chat.emit(msg)

    def open_shiro_tab(self):
        self.container.setVisible(True)
        set_window_click_through(self, False)
        self.tabs.setCurrentIndex(3)
        self.raise_()
        self.activateWindow()
        if hasattr(self, "txt_shiro_chat"):
            QTimer.singleShot(25, lambda: self.txt_shiro_chat.setFocus(Qt.FocusReason.ActiveWindowFocusReason))

    def open_gate_tab(self):
        self.container.setVisible(True)
        set_window_click_through(self, False)
        self.tabs.setCurrentIndex(2)
        self.raise_()
        self.activateWindow()

    def set_ai_chat_enabled(self, enabled: bool):
        if not hasattr(self, "btn_ai_chat_tab"):
            return
        ai_on = bool(enabled)
        _set_text_if_changed(self.btn_ai_chat_tab, "AI: ON" if ai_on else "AI: OFF")
        _set_style_if_changed(
            self.btn_ai_chat_tab,
            ai_on,
            "QPushButton { background-color: rgba(99, 102, 241, 0.22); border: 1px solid #6366f1; "
            "border-radius: 8px; padding: 3px 11px; font-size: 11.5px; font-weight: 600; color: #c7d2fe; }"
            if ai_on
            else "QPushButton { background-color: #18181b; border: 1px solid #27272a; "
                 "border-radius: 8px; padding: 3px 11px; font-size: 11.5px; font-weight: 500; color: #71717a; }",
        )
        if not ai_on:
            self.set_shiro_status("Offline", "muted")
        else:
            self.set_shiro_status("Sẵn sàng", "idle")

    def set_local_ai_status(self, info: dict):
        if not hasattr(self, "lbl_local_ai_status") or not isinstance(info, dict):
            return
        state = str(info.get("state") or "offline").lower()
        provider = str(info.get("provider") or "local").lower()
        model = str(info.get("model") or "qwen3.5:4b")
        url = str(info.get("url") or "http://127.0.0.1:11434")
        latency = info.get("latency_ms")
        managed = bool(info.get("managed", False))
        reason = str(info.get("reason") or "").strip()
        life_txt = "Tự bật/tắt cùng app" if managed else "Chạy ngoài (giữ khi thoát)"
        if provider == "offline":
            txt = "Local AI: TẮT (mode=offline · dùng thoại Offline nội bộ)"
            style = "background-color: #121215; border: 1px solid #27272a; border-radius: 10px; padding: 11px 12px; color: #71717a; font-family: 'Consolas'; font-size: 11.5px;"
            key = "off_mode"
        elif state == "online":
            lat_txt = f"{float(latency):.1f}ms" if isinstance(latency, (int, float)) else "--"
            txt = (
                f"Local AI (Ollama): ● ONLINE · {lat_txt}\n"
                f"  Model: {model} | {url}\n"
                f"  Vòng đời: {life_txt}"
            )
            style = "background-color: #121215; border: 1px solid rgba(99, 102, 241, 0.45); border-radius: 10px; padding: 11px 12px; color: #e4e4e7; font-family: 'Consolas'; font-size: 11.5px;"
            key = "online"
        elif state == "starting":
            txt = (
                f"Local AI (Ollama): ◌ Đang khởi động...\n"
                f"  Model: {model} | {url}"
            )
            style = "background-color: #121215; border: 1px solid #3f3f46; border-radius: 10px; padding: 11px 12px; color: #d4d4d8; font-family: 'Consolas'; font-size: 11.5px;"
            key = "starting"
        else:
            rsn_s = f" ({reason})" if reason else ""
            txt = (
                f"Local AI (Ollama): ○ OFFLINE{rsn_s}\n"
                f"  Model: {model} | {url}\n"
                f"  Đang dùng fallback thoại Offline"
            )
            style = "background-color: #121215; border: 1px solid rgba(239, 68, 68, 0.35); border-radius: 10px; padding: 11px 12px; color: #fca5a5; font-family: 'Consolas'; font-size: 11.5px;"
            key = "offline"
        _set_text_if_changed(self.lbl_local_ai_status, txt)
        _set_style_if_changed(self.lbl_local_ai_status, key, style)

    def set_chat_language(self, lang: str):
        if not hasattr(self, "btn_chat_lang_tab"):
            return
        is_en = str(lang or "en").strip().lower() != "vi"
        _set_text_if_changed(self.btn_chat_lang_tab, "EN" if is_en else "VI")
        _set_style_if_changed(
            self.btn_chat_lang_tab,
            is_en,
            "QPushButton { background-color: #18181b; border: 1px solid #27272a; "
            "border-radius: 8px; padding: 3px 10px; font-size: 11.5px; font-weight: 600; color: #fafafa; }"
            if is_en
            else "QPushButton { background-color: rgba(99, 102, 241, 0.18); border: 1px solid #6366f1; "
                 "border-radius: 8px; padding: 3px 10px; font-size: 11.5px; font-weight: 600; color: #c7d2fe; }",
        )
        if hasattr(self, "txt_shiro_chat"):
            ph = (
                "Message Shiro... (Enter to send · English VTuber)"
                if is_en
                else "Nhắn cho Shiro... (Enter gửi · Talk-Then-Move)"
            )
            if self.txt_shiro_chat.placeholderText() != ph:
                self.txt_shiro_chat.setPlaceholderText(ph)

    def set_shiro_mood(self, mood_label: str):
        if hasattr(self, "lbl_shiro_mood") and str(mood_label or "").strip():
            _set_text_if_changed(self.lbl_shiro_mood, str(mood_label).strip())

    def update_fair_play_card(self, snap: dict):
        if not isinstance(snap, dict) or not hasattr(self, "lbl_fp_match"):
            return
        _set_text_if_changed(self.lbl_fp_match, str(snap.get("matchId", "match")))
        risk_palette = {
            "HIGH": ("#fca5a5", "#2a1219", "#ef4444"),
            "ELEVATED": ("#fdba74", "#2a1d12", "#f97316"),
            "MODERATE": ("#fde047", "#242012", "#eab308"),
            "LOW": ("#6ee7b7", "#0f261f", "#10b981"),
            "INSUFFICIENT_DATA": ("#94a3b8", "#121215", "#27272a"),
        }
        for side_key, lr, ls, pb_i, pb_k, lf in (
            ("player", self.lbl_fp_p_risk, self.lbl_fp_p_score, self.pb_fp_p_irwin, self.pb_fp_p_kaladin, self.lbl_fp_p_flags),
            ("bot", self.lbl_fp_b_risk, self.lbl_fp_b_score, self.pb_fp_b_irwin, self.pb_fp_b_kaladin, self.lbl_fp_b_flags),
        ):
            rep = snap.get(side_key)
            if not isinstance(rep, dict):
                continue
            risk = str(rep.get("riskLevel", "INSUFFICIENT_DATA"))
            fg, bg, bd = risk_palette.get(risk, risk_palette["INSUFFICIENT_DATA"])
            eff_n = int(rep.get("effectiveSamples", 0) or 0)
            _set_text_if_changed(lr, f"MẪU {eff_n}" if risk == "INSUFFICIENT_DATA" else risk)
            _set_style_if_changed(
                lr,
                risk,
                f"color: {fg}; font-size: 9px; font-weight: 700; border: 1px solid {bd}; "
                f"border-radius: 4px; padding: 1px 4px; background: {bg};",
            )
            hl_sc = int(rep.get("humanLikenessScore", 100) or 0)
            sp_sc = int(rep.get("suspicionScore", 0) or 0)
            _set_text_if_changed(ls, f"Giống người: {hl_sc}% · Nghi: {sp_sc}%")
            irw = rep.get("irwin") if isinstance(rep.get("irwin"), dict) else {}
            kal = rep.get("kaladin") if isinstance(rep.get("kaladin"), dict) else {}
            pb_i.setValue(max(0, min(100, int(irw.get("score", 0) or 0))))
            pb_k.setValue(max(0, min(100, int(kal.get("score", 0) or 0))))
            fls = rep.get("flags") if isinstance(rep.get("flags"), list) else []
            if fls:
                fl_txt = " · ".join(str(x.get("label", "")) for x in fls[:2] if isinstance(x, dict) and x.get("label"))
            else:
                fl_txt = str(rep.get("summary", ""))[:64]
            _set_text_if_changed(lf, fl_txt or "Ổn định")

    def set_shiro_facet(self, badge_label: str, facet_name: str = "TRICKSTER"):
        if not hasattr(self, "lbl_shiro_facet"):
            return
        fn = str(facet_name or "TRICKSTER").upper()
        pretty = {
            "COLD_PRODIGY": "Cold Prodigy",
            "YANDERE_BERSERK": "Yandere",
            "SLEEPY_DEREDERE": "Sleepy",
            "TRICKSTER": "Trickster",
        }.get(fn, str(badge_label or fn).strip().title())
        is_yan = (fn == "YANDERE_BERSERK")
        fg = "#f87171" if is_yan else "#a1a1aa"
        _set_text_if_changed(self.lbl_shiro_facet, f"· {pretty}")
        _set_style_if_changed(
            self.lbl_shiro_facet,
            fn,
            f"color: {fg}; font-size: 12px; font-weight: 500; border: none; background: transparent;",
        )
        if hasattr(self, "lbl_shiro_hero_line"):
            bar_col = "#ef4444" if is_yan else "#6366f1"
            _set_style_if_changed(
                self.lbl_shiro_hero_line,
                fn,
                f"background-color: #18181b; color: #fafafa; "
                f"border: none; border-left: 2.5px solid {bar_col}; "
                "border-top-right-radius: 8px; border-bottom-right-radius: 8px; "
                "padding: 7px 10px; font-size: 12.5px;",
            )
        if hasattr(self, "shiro_avatar"):
            self.shiro_avatar.set_facet(fn)

    def _open_active_lichess_game(self):
        url = str(getattr(self, "_active_lichess_game_url", "") or "").strip()
        if url:
            try:
                webbrowser.open(url)
            except Exception:
                pass

    def set_lichess_gate_state(self, enabled: bool, status_text: str = "", opponent_name: str = "", game_url: str = ""):
        if not hasattr(self, "btn_lichess_gate_tab"):
            return
        on = bool(enabled)
        _set_text_if_changed(self.btn_lichess_gate_tab, "Lichess Bot Gate: ON" if on else "Lichess Bot Gate: OFF")
        _set_style_if_changed(
            self.btn_lichess_gate_tab,
            on,
            "QPushButton { background-color: rgba(99, 102, 241, 0.22); border: 1px solid #6366f1; "
            "border-radius: 8px; padding: 3px 11px; font-size: 11.5px; font-weight: 600; color: #e0e7ff; }"
            if on
            else "QPushButton { background-color: #18181b; border: 1px solid #27272a; "
                 "border-radius: 8px; padding: 3px 11px; font-size: 11.5px; font-weight: 500; color: #a1a1aa; }",
        )
        if game_url:
            self._active_lichess_game_url = str(game_url)
        elif not on:
            self._active_lichess_game_url = ""
        if hasattr(self, "btn_open_lichess"):
            self.btn_open_lichess.setEnabled(bool(self._active_lichess_game_url))
        if hasattr(self, "lbl_lichess_status"):
            if on:
                opp_txt = f" · vs @{opponent_name}" if opponent_name else ""
                base_txt = status_text or "Connected"
                is_limit = "100 ván" in base_txt or "bot.vsBot.day" in base_txt
                if base_txt.startswith("[Auto-Match]") or is_limit:
                    _set_text_if_changed(self.lbl_lichess_status, f"{base_txt}{opp_txt}")
                else:
                    _set_text_if_changed(self.lbl_lichess_status, f"{base_txt}{opp_txt} · Auto-Click LOCKED")
                if is_limit:
                    _set_style_if_changed(self.lbl_lichess_status, "limit", "color: #fbbf24; font-size: 11px; font-weight: 800;")
                else:
                    _set_style_if_changed(self.lbl_lichess_status, "on", "color: #6ee7b7; font-size: 11px; font-weight: 700;")
            else:
                _set_text_if_changed(self.lbl_lichess_status, status_text or "OFF · Auto-Click độc lập")
                _set_style_if_changed(self.lbl_lichess_status, "off", "color: #94a3b8; font-size: 11px; font-weight: 600;")
        if hasattr(self, "lichess_mirror_frame") and not on:
            if not self.lichess_mirror_frame.isVisible():
                self.lichess_mirror_frame.setVisible(True)
            if hasattr(self, "lbl_lichess_opponent"):
                _set_text_if_changed(self.lbl_lichess_opponent, "Board / Spectator · Gate OFF")

    def update_lichess_spectator(self, snap: dict):
        """Sync live Lichess game board, clocks, opponent chat, bubble, badge, facet & 24N readout."""
        if not isinstance(snap, dict):
            return
        gid = str(snap.get("game_id") or "").strip()
        url = str(snap.get("game_url") or (f"https://lichess.org/{gid}" if gid else "")).strip()
        if url:
            self._active_lichess_game_url = url
        if hasattr(self, "btn_open_lichess"):
            want_en = bool(self._active_lichess_game_url)
            if self.btn_open_lichess.isEnabled() != want_en:
                self.btn_open_lichess.setEnabled(want_en)
        if hasattr(self, "lichess_mirror_frame") and not self.lichess_mirror_frame.isVisible():
            self.lichess_mirror_frame.setVisible(True)
        opp = str(snap.get("opponent_username") or "").strip()
        if hasattr(self, "lbl_lichess_opponent") and opp:
            side_txt = "Shiro White" if snap.get("bot_is_white", True) else "Shiro Black"
            _set_text_if_changed(self.lbl_lichess_opponent, f"vs @{opp} · {side_txt}")
        if hasattr(self, "lbl_lichess_clock_w") and snap.get("wtime_text"):
            _set_text_if_changed(self.lbl_lichess_clock_w, f"♔ {snap['wtime_text']}")
        if hasattr(self, "lbl_lichess_clock_b") and snap.get("btime_text"):
            _set_text_if_changed(self.lbl_lichess_clock_b, f"♚ {snap['btime_text']}")
        if hasattr(self, "lichess_mini_board") and snap.get("fen"):
            self.lichess_mini_board.set_position(
                str(snap["fen"]),
                last_move_uci=str(snap.get("last_move_uci") or ""),
                flipped=(not bool(snap.get("bot_is_white", True))),
            )
        if hasattr(self, "lbl_lichess_badge"):
            _set_text_if_changed(self.lbl_lichess_badge, str(snap.get("move_badge") or ""))
        if hasattr(self, "lbl_lichess_bubble") and snap.get("bubble_text"):
            _set_text_if_changed(self.lbl_lichess_bubble, str(snap["bubble_text"]))
        if snap.get("facet"):
            self.set_shiro_facet(str(snap["facet"]), str(snap["facet"]))
        ce = snap.get("chat_entry")
        if isinstance(ce, dict) and ce.get("text"):
            role = "user" if ce.get("role") == "opponent" else "assistant"
            sender = str(ce.get("sender") or ("Opponent" if role == "user" else "Shiro"))
            meta = f"[Opponent @{sender}]" if role == "user" else "[Shiro · Lichess]"
            self.add_shiro_message(role, str(ce["text"]), meta)
        if snap.get("neural_readout") and hasattr(self, "_refresh_personal_profile_ui"):
            _now_m = time.monotonic()
            if _now_m - getattr(self, "_last_neural_ui_refresh_ts", 0.0) >= 0.8:
                self._last_neural_ui_refresh_ts = _now_m
                try:
                    self._refresh_personal_profile_ui()
                except Exception:
                    pass

    def set_shiro_status(self, label: str, tone: str = "idle"):
        if not hasattr(self, "lbl_shiro_state"):
            return
        styles = {
            "idle": "background-color: #18181b; border: 1px solid #27272a; color: #d4d4d8;",
            "ok": "background-color: #18181b; border: 1px solid rgba(99, 102, 241, 0.45); color: #c7d2fe;",
            "busy": "background-color: rgba(99, 102, 241, 0.16); border: 1px solid #6366f1; color: #e0e7ff;",
            "warn": "background-color: #18181b; border: 1px solid rgba(239, 68, 68, 0.4); color: #fca5a5;",
            "muted": "background-color: #18181b; border: 1px solid #27272a; color: #71717a;",
        }
        st = styles.get(tone, styles["idle"])
        _set_text_if_changed(self.lbl_shiro_state, str(label or ""))
        _set_style_if_changed(self.lbl_shiro_state, tone, f"{st} border-radius: 8px; padding: 5px 10px; font-size: 11.5px; font-weight: 500;")

    def add_shiro_message(self, role: str, text: str, meta: str = "", msg_id: str = ""):
        txt = str(text or "").strip()
        if not txt:
            return
        ts = datetime.now().strftime("%H:%M")
        meta_s = str(meta or "").strip()
        entry = {"role": role, "text": txt, "meta": meta_s, "ts": ts, "id": msg_id}
        if msg_id and msg_id in self._shiro_msg_index:
            idx = self._shiro_msg_index[msg_id]
            if 0 <= idx < len(self._shiro_messages):
                self._shiro_messages[idx]["text"] = txt
                if meta_s:
                    self._shiro_messages[idx]["meta"] = meta_s
        else:
            if msg_id:
                self._shiro_msg_index[msg_id] = len(self._shiro_messages)
            self._shiro_messages.append(entry)
            if len(self._shiro_messages) > 80:
                self._shiro_messages = self._shiro_messages[-80:]
                self._shiro_msg_index = {
                    m["id"]: i for i, m in enumerate(self._shiro_messages) if m.get("id")
                }
        # Coalesce rapid SSE streaming deltas to ~20 FPS to avoid rebuilding full HTML on every token
        if msg_id and meta_s == "đang gõ...":
            t = getattr(self, "_shiro_render_timer", None)
            if t is None:
                t = QTimer(self)
                t.setSingleShot(True)
                t.timeout.connect(self._render_shiro_chat)
                self._shiro_render_timer = t
            if not t.isActive():
                t.start(50)
        else:
            t = getattr(self, "_shiro_render_timer", None)
            if t is not None and t.isActive():
                t.stop()
            self._render_shiro_chat()

    def _on_open_grudge_puzzle(self):
        """[v4.6 / v5] Load next due Grudge Puzzle from memory.db v5."""
        mem = globals().get("ADAPTIVE_MEM")
        due = mem.list_due_weakness_puzzles(limit=1) if (mem is not None and hasattr(mem, "list_due_weakness_puzzles")) else []
        if not due:
            if hasattr(self, "btn_grudge_puzzle"):
                _set_text_if_changed(self.btn_grudge_puzzle, "⚔ Phục thù nước lỗi (0 bài đến hạn)")
            self.append_shiro_message("assistant", "Chưa có nước blunder nào đến hạn ôn lại đâu. Đánh thêm vài ván đi.", meta="Grudge v5")
            return
        p = due[0]
        motif = str(p.get("motif_tag", "HUNG_PIECE"))
        fix_uci = str(p.get("best_solution_pv", "")).split()[0] if str(p.get("best_solution_pv", "")).strip() else ""
        drop_cp = int(p.get("eval_drop_cp", 0) or 0)
        msg = (
            f"[shake]Phục thù nước lỗi ({motif} · -{drop_cp}cp)![/shake] "
            f"FEN: {str(p.get('fen_before', ''))[:44]}... "
            + (f"[pause] Gợi ý kiểm tra hướng {fix_uci}." if fix_uci else "")
        )
        self.append_shiro_message("assistant", msg, meta="Grudge Puzzle v5")
        if hasattr(self, "btn_grudge_puzzle"):
            _set_text_if_changed(self.btn_grudge_puzzle, f"⚔ Grudge: {motif} (Stage {p.get('ebbinghaus_stage', 0)})")

    def clear_shiro_chat(self):
        self._shiro_messages = []
        self._shiro_msg_index = {}
        self._render_shiro_chat()

    def _format_hero_html(self, chars: list) -> str:
        out = []
        for ch, eff in chars:
            esc = html.escape(ch).replace("\n", "<br/>")
            if eff == "shake":
                out.append(f"<span style='color:#f87171; font-weight:700;'>{esc}</span>")
            elif eff == "wave":
                out.append(f"<span style='color:#c7d2fe; font-style:italic;'>{esc}</span>")
            elif eff == "glitch":
                out.append(f"<span style='color:#818cf8; font-weight:600;'>{esc}</span>")
            elif eff == "whisper":
                out.append(f"<span style='color:#a1a1aa; font-size:11px; font-style:italic;'>{esc}</span>")
            elif eff == "accent":
                out.append(f"<span style='color:#a5b4fc; font-weight:600;'>{esc}</span>")
            else:
                out.append(esc)
        return "".join(out)

    def play_hero_katana_line(self, raw_text: str, animate: bool = True):
        """Animate Katana ZERO typewriter + [pause]/[fast]/[slow]/[shake]/[glitch]/[wave]/[whisper]/[accent] at 0% idle CPU."""
        if not hasattr(self, "lbl_shiro_hero_line"):
            return
        raw = str(raw_text or "").strip()
        if not raw or raw == getattr(self, "_hero_last_raw", ""):
            return
        self._hero_last_raw = raw
        if _shiro_fp is not None and hasattr(_shiro_fp, "parse_dialogue_tags"):
            segs = _shiro_fp.parse_dialogue_tags(raw)
        else:
            segs = [{"text": raw, "effect": "none", "speed": "normal"}]
        tokens = []
        for sg in segs:
            eff = str(sg.get("effect", "none"))
            spd = str(sg.get("speed", "normal"))
            if eff == "pause":
                tokens.append(("", "pause", "normal"))
                continue
            for ch in str(sg.get("text", "")):
                tokens.append((ch, eff, spd))
        if not tokens:
            return
        if not animate or not hasattr(self, "_hero_timer"):
            if hasattr(self, "_hero_timer"):
                self._hero_timer.stop()
            self.lbl_shiro_hero_line.setContentsMargins(0, 0, 0, 0)
            self.lbl_shiro_hero_line.setText(self._format_hero_html([(c, e) for c, e, _ in tokens if e != "pause"]))
            return
        self._hero_tokens = tokens
        self._hero_pos = 0
        self._hero_shown = []
        self._hero_glitch_step = False
        self.lbl_shiro_hero_line.setContentsMargins(0, 0, 0, 0)
        self._hero_timer.stop()
        self._hero_timer.start(10)

    def _tick_hero_katana(self):
        if not hasattr(self, "lbl_shiro_hero_line"):
            return
        if self._hero_pos >= len(self._hero_tokens):
            self.lbl_shiro_hero_line.setContentsMargins(0, 0, 0, 0)
            return
        ch, eff, spd = self._hero_tokens[self._hero_pos]
        if eff == "pause":
            self._hero_pos += 1
            self.lbl_shiro_hero_line.setContentsMargins(0, 0, 0, 0)
            self._hero_timer.start(220)
            return
        if eff == "glitch" and (not getattr(self, "_hero_glitch_step", False)) and ch.strip():
            self._hero_glitch_step = True
            g_ch = random.choice("#$%&*01")
            preview = self._hero_shown + [(g_ch, "glitch")]
            self.lbl_shiro_hero_line.setText(self._format_hero_html(preview))
            self._hero_timer.start(24)
            return
        self._hero_glitch_step = False
        self._hero_shown.append((ch, eff))
        self._hero_pos += 1
        self.lbl_shiro_hero_line.setText(self._format_hero_html(self._hero_shown))
        if eff == "shake" and ch.strip():
            dx = random.choice((-2, 2, -1, 1))
            self.lbl_shiro_hero_line.setContentsMargins(max(0, dx), 0, max(0, -dx), 0)
        else:
            self.lbl_shiro_hero_line.setContentsMargins(0, 0, 0, 0)
        delay_ms = 14 if spd == "fast" else (52 if spd == "slow" else 26)
        if ch in ".!?":
            delay_ms = max(delay_ms, 95)
        elif ch in ",;:":
            delay_ms = max(delay_ms, 55)
        self._hero_timer.start(delay_ms)

    def _render_shiro_chat(self):
        if not hasattr(self, "txt_shiro_log"):
            return
        if not self._shiro_messages:
            self.txt_shiro_log.setHtml(
                "<div style='color:#71717a; font-size:12px; text-align:center; padding:26px 14px;'>"
                "Chưa có tin nhắn nào"
                "</div>"
            )
            return
        # Update hero speech bubble with Katana ZERO typewriter on finalized Shiro replies
        for _m in reversed(self._shiro_messages):
            if _m.get("role") != "user":
                _is_streaming = (_m.get("meta") == "đang gõ...")
                if _is_streaming:
                    _clean_h = _shiro_fp.strip_dialogue_tags(_m["text"]) if (_shiro_fp is not None and hasattr(_shiro_fp, "strip_dialogue_tags")) else _m["text"]
                    if hasattr(self, "lbl_shiro_hero_line") and _clean_h.strip():
                        self.play_hero_katana_line(_m["text"], animate=False)
                else:
                    self.play_hero_katana_line(_m["text"], animate=True)
                break
        parts = []
        for m in self._shiro_messages:
            if m["role"] != "user" and _shiro_fp is not None and hasattr(_shiro_fp, "parse_dialogue_tags"):
                segs = _shiro_fp.parse_dialogue_tags(m["text"])
                frag = []
                for sg in segs:
                    eff = sg.get("effect", "none")
                    txt_s = html.escape(str(sg.get("text", ""))).replace("\n", "<br/>")
                    if eff == "pause":
                        frag.append(" ")
                    elif eff == "shake":
                        frag.append(f"<span style='color:#f87171; font-weight:700;'>{txt_s}</span>")
                    elif eff == "wave":
                        frag.append(f"<span style='color:#c7d2fe; font-style:italic;'>{txt_s}</span>")
                    elif eff == "glitch":
                        frag.append(f"<span style='color:#818cf8; font-weight:600;'>{txt_s}</span>")
                    elif eff == "whisper":
                        frag.append(f"<span style='color:#a1a1aa; font-style:italic;'>{txt_s}</span>")
                    elif eff == "accent":
                        frag.append(f"<span style='color:#a5b4fc; font-weight:600;'>{txt_s}</span>")
                    else:
                        frag.append(txt_s)
                body_html = "".join(frag)
            else:
                body_html = html.escape(m["text"]).replace("\n", "<br/>")
            meta_txt = " · ".join(x for x in (m.get("meta", ""), m.get("ts", "")) if x)
            meta_html = html.escape(meta_txt)
            if m["role"] == "user":
                parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='0' style='margin:4px 0;'><tr>"
                    "<td width='20%'></td>"
                    "<td align='right'>"
                    "<div style='background-color:#1e1b4b; border:1px solid #3730a3; border-radius:8px; "
                    f"padding:7px 11px; color:#fafafa; font-size:12.5px; text-align:left;'>{body_html}"
                    f"<div style='color:#a5b4fc; font-size:10px; margin-top:3px; text-align:right;'>Bạn · {meta_html}</div>"
                    "</div></td></tr></table>"
                )
            else:
                parts.append(
                    "<table width='100%' cellspacing='0' cellpadding='0' style='margin:4px 0;'><tr>"
                    "<td align='left'>"
                    "<div style='background-color:#18181b; border:1px solid #27272a; border-left:2.5px solid #6366f1; border-radius:8px; "
                    f"padding:7px 11px; color:#fafafa; font-size:12.5px; text-align:left;'>{body_html}"
                    f"<div style='color:#71717a; font-size:10px; margin-top:3px;'>Shiro · {meta_html}</div>"
                    "</div></td>"
                    "<td width='14%'></td></tr></table>"
                )
        self.txt_shiro_log.setHtml("".join(parts))
        sb = self.txt_shiro_log.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _on_personal_slider_changed(self):
        if hasattr(self, "lbl_elo_val") and hasattr(self, "sld_personal_elo"):
            self.lbl_elo_val.setText(f"Elo: {self.sld_personal_elo.value()}")
        if hasattr(self, "lbl_str_val") and hasattr(self, "sld_personal_str"):
            self.lbl_str_val.setText(f"Cá tính: {self.sld_personal_str.value()}%")

    def _on_personal_cfg_changed(self):
        try:
            idx = self.cmb_personal_style.currentIndex()
            st_key = self._style_keys[idx] if 0 <= idx < len(self._style_keys) else "auto"
            elo_v = int(self.sld_personal_elo.value())
            str_v = round(self.sld_personal_str.value() / 100.0, 2)
            save_config({
                "personal_style_mode": st_key,
                "personal_elo": elo_v,
                "personal_style_strength": str_v,
            })
            if callable(getattr(self, "_on_personal_profile_updated", None)):
                self._on_personal_profile_updated()
            self.refresh_memory_tab()
            self.append_log_lines([f"[PERSONAL] Đã áp dụng: {st_key.upper()} | Elo {elo_v} | Cá tính {int(str_v * 100)}%"], force=True)
        except Exception:
            pass

    def _import_pgn_clicked(self):
        try:
            path, _ = QFileDialog.getOpenFileName(
                self, "Chọn file PGN cá nhân để bot học phong cách", BASE_DIR, "PGN Files (*.pgn);;All Files (*)"
            )
            if not path:
                return
            save_config({"personal_pgn_path": path})
            if callable(getattr(self, "_on_personal_profile_updated", None)):
                self._on_personal_profile_updated()
            self.refresh_memory_tab()
            self.append_log_lines([f"[PERSONAL] ✅ Đã nạp PGN cá nhân: {os.path.basename(path)}"], force=True)
        except Exception as e:
            self.append_log_lines([f"[PERSONAL] Lỗi nạp PGN: {e}"], force=True)

    def _reset_neural_clicked(self):
        if callable(getattr(self, "_on_reset_neural_core", None)):
            self._on_reset_neural_core()
        self.refresh_memory_tab()
        self.append_log_lines(["[NEURAL] Đã đặt lại vi mạch 24 nơ-ron về trọng số gốc!"], force=True)

    def refresh_memory_tab(self):
        if hasattr(self, "txt_memory_view"):
            self.txt_memory_view.setPlainText(ADAPTIVE_MEM.get_dashboard_text())
        try:
            mood = ADAPTIVE_MEM.load_mood_state()
            if hasattr(self, "pb_mood_tilt"):
                self.pb_mood_tilt.setValue(int(round(mood.get("tilt", 0.0) * 10.0)))
                self.pb_mood_tilt.setFormat(f"{mood.get('tilt', 0.0):.1f}/10")
            if hasattr(self, "pb_mood_conf"):
                self.pb_mood_conf.setValue(int(round(mood.get("confidence", 4.5) * 10.0)))
                self.pb_mood_conf.setFormat(f"{mood.get('confidence', 4.5):.1f}/10")
            if hasattr(self, "pb_mood_fatigue"):
                self.pb_mood_fatigue.setValue(int(round(mood.get("fatigue", 0.0) * 10.0)))
                self.pb_mood_fatigue.setFormat(f"{mood.get('fatigue', 0.0):.1f}/10")
            if hasattr(self, "lbl_bond_summary"):
                bsnap = ADAPTIVE_MEM.get_bond_memory_snapshot("local_player", top_k=1)
                brel = bsnap.get("relationship") or {}
                extra_b = " · Rival-Dere" if brel.get("is_rival_dere") else (" · Grudge" if brel.get("is_grudge") else "")
                habits = ", ".join((brel.get("known_habits") or [])[:2])
                hab_txt = f" · {habits}" if habits else ""
                self.lbl_bond_summary.setText(
                    f"💞 {brel.get('tier', 'Stranger')}{extra_b} ({brel.get('games_played', 0)}g) · "
                    f"Aff {float(brel.get('affinity', 0.0)):+.0f} · Res {float(brel.get('respect', 25.0)):.0f}{hab_txt}"
                )
        except Exception:
            pass
        try:
            ro = {}
            if callable(getattr(self, "_neural_readout_provider", None)):
                ro = self._neural_readout_provider() or {}
            if not ro:
                ns = ADAPTIVE_MEM.load_neural_state()
                v = ns.get("v_liquid") or [0.0] * 12
                u = ns.get("u_m") or [0.0] * 4
                ro = {
                    "dopamine": max(0.0, min(1.0, (sum(v[0:4]) / 4.0 + 1.0) * 0.5)),
                    "cortisol": max(0.0, min(1.0, (sum(v[4:8]) / 4.0 + 1.0) * 0.5)),
                    "adrenaline": max(0.0, min(1.0, (sum(v[8:12]) / 4.0 + 1.0) * 0.5)),
                    "yandere_spike": bool((ns.get("last_spikes") or [0.0])[0] >= 0.5),
                    "yandere_refractory_left": int((ns.get("refractory_left") or [0])[0]),
                    "sensory": [0.0] * 8,
                    "liquid": list(v[:12]),
                    "motor_u": list(u[:4]),
                }
            if hasattr(self, "pb_neural_dopamine"):
                self.pb_neural_dopamine.setValue(int(round(float(ro.get("dopamine", 0.5)) * 100)))
            if hasattr(self, "pb_neural_cortisol"):
                self.pb_neural_cortisol.setValue(int(round(float(ro.get("cortisol", 0.5)) * 100)))
            if hasattr(self, "pb_neural_adrenaline"):
                self.pb_neural_adrenaline.setValue(int(round(float(ro.get("adrenaline", 0.5)) * 100)))
            if hasattr(self, "lbl_neural_spike"):
                ref_left = int(ro.get("yandere_refractory_left", 0) or 0)
                if ro.get("yandere_spike"):
                    self.lbl_neural_spike.setText("Yandere spike")
                    self.lbl_neural_spike.setStyleSheet("color: #f87171; font-size: 10.5px; font-weight: 700; border: none; background: transparent;")
                elif ref_left > 0:
                    self.lbl_neural_spike.setText(f"Kỳ trơ ({ref_left}n)")
                    self.lbl_neural_spike.setStyleSheet("color: #a1a1aa; font-size: 10.5px; font-weight: 600; border: none; background: transparent;")
                else:
                    self.lbl_neural_spike.setText("Ổn định")
                    self.lbl_neural_spike.setStyleSheet("color: #a5b4fc; font-size: 10.5px; font-weight: 600; border: none; background: transparent;")
            n24 = list(ro.get("sensory") or [0.0] * 8)[:8] + list(ro.get("liquid") or [0.0] * 12)[:12] + list(ro.get("motor_u") or [0.0] * 4)[:4]
            if hasattr(self, "_neural_cells") and len(n24) >= 24:
                for _i, _cell in enumerate(self._neural_cells):
                    val = float(n24[_i])
                    mag = max(0.0, min(1.0, abs(val)))
                    if _i < 8:
                        col = f"rgba(99, 102, 241, {0.14 + mag * 0.72:.2f})"
                    elif _i < 20:
                        base_rgb = "129, 140, 248" if val >= 0 else "239, 68, 68"
                        col = f"rgba({base_rgb}, {0.14 + mag * 0.74:.2f})"
                    else:
                        col = f"rgba(244, 244, 245, {0.12 + mag * 0.68:.2f})"
                    _cell.setStyleSheet(f"background: {col}; border-radius: 3px; border: 1px solid #27272a;")
        except Exception:
            pass

    def _clear_memory_clicked(self):
        ADAPTIVE_MEM.clear_all()
        if callable(getattr(self, "_on_personal_profile_updated", None)):
            self._on_personal_profile_updated()
        self.refresh_memory_tab()
        self.append_log_lines(["[MEMORY] Đã dọn sạch dữ liệu memory.db!"], force=True)

    def _copy_pgn(self):
        txt = self.current_pgn.strip() if self.current_pgn else self.current_fen
        QApplication.clipboard().setText(txt)
        self.append_log_lines(["[SYSTEM] Đã copy Lịch sử nước đi (PGN) vào Clipboard!"])

    def showEvent(self, e):
        super().showEvent(e)
        exclude_window_from_capture(self)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.container.setGeometry(0, 0, self.width(), self.height())
        if hasattr(self, "_save_size_timer"):
            self._save_size_timer.start(400)

    def _toggle_pause(self):
        self.paused = not self.paused
        self.btn_pause.setText("▶ Tiếp" if self.paused else "⏸ Dừng")

    def update_diagnostics(self, m: str, a: str, f: str, pgn_str: str = ""):
        self.lbl_metrics.setText(m)
        self.lbl_ascii.setText(a)
        self.current_fen = f
        if pgn_str:
            self.current_pgn = pgn_str
            if hasattr(self, "txt_pgn_view") and self.txt_pgn_view.toPlainText() != pgn_str:
                self.txt_pgn_view.setPlainText(pgn_str)

    def append_log_lines(self, lines: list, force: bool = False):
        if not self.paused or force:
            for l in lines:
                self.txt_log.appendPlainText(l)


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
        self.show_arrows = self.is_my_turn = True
        self.best_move = self.alt_move = self.ponder_move = None
        self.best_label = self.alt_label = ""
        self.best_sym = "★"
        self.best_color = "#10b981"
        self.opp_last_move = None
        self.opp_sym = ""
        self.opp_color = "#22c55e"
        self.vision_state = (0, 0)
        self._badges = []

    def showEvent(self, e):
        super().showEvent(e)
        exclude_window_from_capture(self)
        set_window_click_through(self, True)

    def _sq_rect(self, sq: int) -> QRectF:
        f, rk = chess.square_file(sq), chess.square_rank(sq)
        col, row = (7 - f if self.flipped else f), (rk if self.flipped else 7 - rk)
        sw, sh = self.width() / 8.0, self.height() / 8.0
        return QRectF(col * sw, row * sh, sw, sh)

    def _draw_hud_square(self, painter: QPainter, r: QRectF, color: QColor, is_target: bool = False, dashed: bool = False):
        """Ve o co toi gian sach se (khong che quan co)."""
        box = r.adjusted(2.5, 2.5, -2.5, -2.5)
        fill_alpha = 34 if is_target else (18 if not dashed else 12)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(color.red(), color.green(), color.blue(), fill_alpha))
        painter.drawRoundedRect(box, 6.0, 6.0)

        if dashed:
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 120), 1.4, Qt.PenStyle.DashLine))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(box, 6.0, 6.0)
            return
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
        self._badges.append(circle_rect.adjusted(-3, -3, 3, 3))

        # Hieu ung bong do mem + Vong sang ngoai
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

    def _draw_arrow(self, painter: QPainter, move: chess.Move, color: QColor, width: int, dashed: bool = False, badge: str = "", circle_sym: str = ""):
        if not move:
            return
        r1, r2 = self._sq_rect(move.from_square), self._sq_rect(move.to_square)
        p1, p2 = r1.center(), r2.center()
        self._draw_hud_square(painter, r1, color, is_target=False, dashed=dashed)
        self._draw_hud_square(painter, r2, color, is_target=True, dashed=dashed)

        df = abs(chess.square_file(move.from_square) - chess.square_file(move.to_square))
        dr = abs(chess.square_rank(move.from_square) - chess.square_rank(move.to_square))
        hl, hw = (21.0 if not dashed else 16.0), (12.0 if not dashed else 9.0)
        path = QPainterPath()
        path.moveTo(p1)

        if ((df == 1 and dr == 2) or (df == 2 and dr == 1)) and not dashed:
            # Bo cong mem mai khuc cua chu L cua quan Ma (Smooth Quadratic Curve)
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
            anchor = QPointF(c_pt.x() * 0.52 + p2.x() * 0.48, c_pt.y() * 0.52 + p2.y() * 0.48)
        else:
            dx, dy = p2.x() - p1.x(), p2.y() - p1.y()
            sl = math.hypot(dx, dy)
            if sl < 1e-3:
                return
            ux, uy = dx / sl, dy / sl
            tp = 0.38 if sl < (self.width() / 5.5) else 0.52
            anchor = QPointF(p1.x() * (1.0 - tp) + p2.x() * tp, p1.y() * (1.0 - tp) + p2.y() * tp)

        nx, ny, ang = -uy, ux, math.atan2(dy, dx)
        shaft_end = QPointF(p2.x() - hl * 0.78 * ux, p2.y() - hl * 0.78 * uy)
        path.lineTo(shaft_end)
        self._badges.append(QRectF(p2.x() - 15, p2.y() - 15, 30, 30))

        # 1. Lop Glow & Shadow mem mai ben duoi mui ten
        if not dashed:
            painter.setPen(QPen(QColor(0, 0, 0, 140), width + 4.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 60), width + 7.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(path)

        # 2. Than mui ten voi mau chuyen sac
        painter.setPen(QPen(color, width, Qt.PenStyle.DashLine if dashed else Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # 3. Dau mui ten vat canh en khi dong hoc (Swept-back Winged Arrowhead)
        ap1 = QPointF(p2.x() - hl * math.cos(ang) + hw * math.sin(ang), p2.y() - hl * math.sin(ang) - hw * math.cos(ang))
        ap_notch = QPointF(p2.x() - hl * 0.76 * math.cos(ang), p2.y() - hl * 0.76 * math.sin(ang))
        ap2 = QPointF(p2.x() - hl * math.cos(ang) - hw * math.sin(ang), p2.y() - hl * math.sin(ang) + hw * math.cos(ang))
        painter.setPen(QPen(QColor(0, 0, 0, 165), 1.3))
        painter.setBrush(color)
        painter.drawPolygon(QPolygonF([p2, ap1, ap_notch, ap2]))

        if circle_sym and not dashed:
            self._draw_chesscom_circle_badge(painter, r2, circle_sym, color)

        if badge:
            painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
            fm = painter.fontMetrics()
            tw, th = fm.horizontalAdvance(badge) + 18, fm.height() + 6
            brect = QRectF(anchor.x() - tw / 2, anchor.y() - th / 2, tw, th)
            for pt in (
                anchor,
                QPointF(anchor.x() + nx * (th + 7), anchor.y() + ny * (th + 7)),
                QPointF(anchor.x() - nx * (th + 7), anchor.y() - ny * (th + 7)),
                QPointF(anchor.x(), anchor.y() - th - 7),
                QPointF(anchor.x(), anchor.y() + th + 7),
            ):
                cx = max(tw / 2 + 4, min(self.width() - tw / 2 - 4, pt.x()))
                cy = max(th / 2 + 4, min(self.height() - th / 2 - 4, pt.y()))
                cand = QRectF(cx - tw / 2, cy - th / 2, tw, th)
                if not any(cand.adjusted(-4, -3, 4, 3).intersects(o) for o in self._badges):
                    brect = cand
                    break
            self._badges.append(brect)
            radius_pill = th / 2.0
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 150))
            painter.drawRoundedRect(brect.translated(1.0, 2.0), radius_pill, radius_pill)

            painter.setPen(QPen(color, 1.6))
            painter.setBrush(QColor(11, 15, 25, 242))
            painter.drawRoundedRect(brect, radius_pill, radius_pill)
            painter.setPen(QColor(248, 250, 252))
            painter.drawText(brect, Qt.AlignmentFlag.AlignCenter, badge)

    def paintEvent(self, e):
        if getattr(self, "stealth_hidden", False):
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._badges = []
        w, h = self.width(), self.height()
        if self.show_grid:
            painter.setPen(QPen(QColor(56, 189, 248, 105), 1, Qt.PenStyle.DotLine))
            for i in range(1, 8):
                painter.drawLine(int(i * w / 8.0), 0, int(i * w / 8.0), h)
                painter.drawLine(0, int(i * h / 8.0), w, int(i * h / 8.0))
        if not self.show_arrows:
            return
        if self.opp_last_move and self.opp_sym:
            opp_c = QColor(self.opp_color) if self.opp_color else QColor(234, 179, 8)
            r_opp = self._sq_rect(self.opp_last_move.to_square)
            self._draw_hud_square(painter, r_opp, opp_c, is_target=False, dashed=True)
            same_sq = bool(self.is_my_turn and self.best_move and self.best_move.to_square == self.opp_last_move.to_square)
            self._draw_chesscom_circle_badge(painter, r_opp, self.opp_sym, opp_c, align_left=same_sq)

        if self.is_my_turn:
            main_col = QColor(self.best_color) if self.best_color else QColor(16, 185, 129)
            main_col.setAlpha(248)
            self._draw_arrow(painter, self.best_move, main_col, 7, False, self.best_label, circle_sym=self.best_sym)
            if self.alt_move and self.alt_move != self.best_move:
                self._draw_arrow(painter, self.alt_move, QColor(56, 189, 248, 130), 3, False, self.alt_label, circle_sym="")
        else:
            self._draw_arrow(painter, self.best_move, QColor(244, 63, 94, 230), 6, False, f"Địch: {self.best_label}", circle_sym=self.best_sym)
            self._draw_arrow(painter, self.ponder_move, QColor(16, 185, 129, 200), 5, True, "Đáp trả", circle_sym="")


class GlassFrameWindow(QWidget):
    request_start_or_sync = pyqtSignal()
    request_toggle_autoplay = pyqtSignal()
    request_autosnap = pyqtSignal()
    request_select_tc = pyqtSignal(int)
    request_select_elo = pyqtSignal(int)

    def __init__(self, canvas: BoardCanvasOverlay, log_drawer: LogDrawerWindow):
        super().__init__()
        self.setWindowTitle("Shiro")
        self.canvas, self.log_drawer = canvas, log_drawer
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.PAD = 4
        self.HEADER_H = 40
        self.FOOTER_H = 8
        self.LEFT_BAR_W = 10
        self.BORDER_W = 0
        self.setMinimumSize(320, 320 + self.HEADER_H + self.FOOTER_H)

        cfg = load_config()
        init_w = max(340, cfg.get("win_w", 560))
        board_side = max(260, init_w - self.LEFT_BAR_W - self.BORDER_W - 2 * self.PAD)
        init_h = board_side + self.HEADER_H + self.FOOTER_H + 2 * self.PAD
        self.setGeometry(cfg.get("win_x", 180), cfg.get("win_y", 90), board_side + self.LEFT_BAR_W + self.BORDER_W + 2 * self.PAD, init_h)

        self.dragging = self.resizing = self.locked = self.flipped = False
        self.drag_offset = QPoint()
        self.eval_score = 0.0
        self.screen_roi = {"left": 0, "top": 0, "width": 0, "height": 0}

        _ui_spec = _load_shared_overlay_ui_spec()
        _pal = _ui_spec["palette"]
        self.top_bar = QWidget(self)
        self.top_bar.setObjectName("TopBarContainer")
        self.top_bar.setStyleSheet(f"""
            QWidget#TopBarContainer {{
                background-color: rgba(9, 9, 11, 228);
                border: 1px solid {_pal['borderSubtle']};
                border-radius: 10px;
                color: {_pal['textPrimary']};
                font-family: 'Segoe UI', 'Inter', sans-serif;
            }}
            QPushButton {{
                background-color: transparent;
                border: 1px solid transparent;
                border-radius: 7px;
                padding: 2px 7px;
                font-weight: 500;
                font-size: 11px;
                color: #d4d4d8;
            }}
            QPushButton:hover {{
                background-color: {_pal['bgPanel']};
                border-color: {_pal['borderSubtle']};
                color: {_pal['textPrimary']};
            }}
        """)
        self._last_clock_str = "03:00"
        bar_hbox = QHBoxLayout(self.top_bar)
        bar_hbox.setContentsMargins(10, 4, 6, 4)
        bar_hbox.setSpacing(6)

        self._overlay_brand_dot = QLabel("●")
        self._overlay_brand_dot.setStyleSheet(f"color: {_pal['accentIndigo']}; font-size: 10px; border: none; background: transparent;")
        bar_hbox.addWidget(self._overlay_brand_dot)

        self.lbl_eval_pill = QLabel("0.00 | 03:00")
        self.lbl_eval_pill.setFixedHeight(26)
        self.lbl_eval_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_eval_pill.setStyleSheet(
            f"background-color: {_pal['bgPanel']}; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 6px; padding: 0px 8px; color: {_pal['textPrimary']}; font-family: Consolas; font-size: 11px; font-weight: 600;"
        )
        bar_hbox.addWidget(self.lbl_eval_pill)

        self.lbl_status = QLabel("Sẵn sàng · bấm ⌖ rồi Sync")
        self.lbl_status.setFixedHeight(26)
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.lbl_status.setStyleSheet(
            f"background: transparent; border: none; padding: 0px 4px; color: {_pal['textMuted']}; font-size: 11px; font-weight: 500;"
        )
        bar_hbox.addWidget(self.lbl_status, stretch=1)

        self.lbl_threat_pill = QLabel("")
        self.lbl_threat_pill.setFixedHeight(24)
        self.lbl_threat_pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_threat_pill.setStyleSheet(
            f"background-color: rgba(127, 29, 29, 230); border: 1px solid {_pal['accentDanger']}; "
            "border-radius: 6px; padding: 0px 7px; color: #fef2f2; font-size: 10.5px; font-weight: 600;"
        )
        self.lbl_threat_pill.hide()
        bar_hbox.addWidget(self.lbl_threat_pill)

        self.btn_snap = QPushButton("⌖")
        self.btn_snap.setFixedSize(26, 26)
        self.btn_snap.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid transparent; border-radius: 7px; color: #d4d4d8; font-size: 14px; padding: 0px; }"
            "QPushButton:hover { background-color: #18181b; border-color: #27272a; color: #fafafa; }"
        )
        self.btn_snap.setToolTip("Tự động bắt khung 8x8")
        self.btn_snap.clicked.connect(self.request_autosnap.emit)

        self.btn_open_shiro = QPushButton("Chat")
        self.btn_open_shiro.setFixedHeight(26)
        self.btn_open_shiro.setToolTip("Mở ô chat Shiro & thanh nút chế độ")
        self.btn_open_shiro.clicked.connect(self._open_shiro_chat)

        self.btn_log = QPushButton("◫")
        self.btn_log.setFixedSize(26, 26)
        self.btn_log.setStyleSheet(
            "QPushButton { background: transparent; border: 1px solid transparent; border-radius: 7px; color: #d4d4d8; font-size: 13px; padding: 0px; }"
            "QPushButton:hover { background-color: #18181b; border-color: #27272a; color: #fafafa; }"
        )
        self.btn_log.setToolTip("Hiện / Ẩn bảng điều khiển & Chat Shiro")
        self.btn_log.clicked.connect(self._toggle_log)

        btn_close = QPushButton("×")
        btn_close.setFixedSize(26, 26)
        btn_close.setToolTip("Đóng công cụ")
        btn_close.setStyleSheet(
            "QPushButton { background: transparent; border: none; border-radius: 7px; color: #a1a1aa; font-size: 15px; padding: 0px; }"
            "QPushButton:hover { background-color: rgba(239, 68, 68, 0.22); color: #fca5a5; }"
        )
        btn_close.clicked.connect(QApplication.quit)

        for w_item in (self.btn_snap, self.btn_open_shiro, self.btn_log, btn_close):
            w_item.setCursor(Qt.CursorShape.PointingHandCursor)
            bar_hbox.addWidget(w_item)

        # Merge ALL mode controls neatly into the top compact strip of the Shiro Chat panel
        self.btn_start = QPushButton("Sync")
        self.btn_start.setFixedHeight(28)
        self.btn_start.setToolTip("Bắt đầu ván mới / Đồng bộ bàn cờ (Alt+3)")
        self.btn_start.setStyleSheet(
            f"QPushButton {{ background-color: {_pal['accentIndigo']}; border: 1px solid {_pal['accentIndigo']}; "
            "color: #ffffff; border-radius: 7px; padding: 2px 11px; font-size: 11.5px; font-weight: 600; }}"
            "QPushButton:hover { background-color: #5457e5; }"
        )
        self.btn_start.clicked.connect(self.request_start_or_sync.emit)

        self.cmb_elo = QComboBox()
        self.cmb_elo.setFixedHeight(28)
        self.cmb_elo.setMinimumWidth(128)
        self.cmb_elo.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        for ev in ELO_PRESETS:
            if ev == "PERSONAL":
                self.cmb_elo.addItem("Shiro von Muzio")
            elif ev == "BOT":
                self.cmb_elo.addItem("Engine SF19")
            else:
                self.cmb_elo.addItem(str(ev))
        self.cmb_elo.setCurrentIndex(0)
        self.cmb_elo.currentIndexChanged.connect(self.request_select_elo.emit)
        self.cmb_elo.setCursor(Qt.CursorShape.PointingHandCursor)

        self.cmb_tc = QComboBox()
        self.cmb_tc.setFixedSize(72, 28)
        self.cmb_tc.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cmb_tc.addItems(["Auto", "3p", "10p", "5p", "1p"])
        self.cmb_tc.currentIndexChanged.connect(self.request_select_tc.emit)
        self.cmb_tc.setCursor(Qt.CursorShape.PointingHandCursor)

        for cmb_w in (self.cmb_tc, self.cmb_elo):
            try:
                popup_w = cmb_w.view().window()
                popup_w.setWindowFlag(Qt.WindowType.WindowDoesNotAcceptFocus, True)
                exclude_window_from_capture(popup_w)
            except Exception:
                pass

        self.btn_autoplay = QPushButton("Auto")
        self.btn_autoplay.setFixedHeight(28)
        self.btn_autoplay.setToolTip("Bật/Tắt tự động đi quân (Alt+1)")
        self.btn_autoplay.clicked.connect(self.request_toggle_autoplay.emit)

        self.btn_open_lichess_hdr = QPushButton("Lichess")
        self.btn_open_lichess_hdr.setFixedHeight(28)
        self.btn_open_lichess_hdr.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_open_lichess_hdr.setToolTip("Mở nhanh tab Lichess Bot Gate")
        self.btn_open_lichess_hdr.clicked.connect(self._open_lichess_gate)

        self.lbl_safety_alert = QLabel("ESC·F12")
        self.lbl_safety_alert.setFixedHeight(26)
        self.lbl_safety_alert.setToolTip("Khóa An Toàn 4 Lớp: ESC / F12 / góc (0,0) / chuột lệch >25px")
        self.lbl_safety_alert.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_safety_alert.setStyleSheet(
            f"background-color: transparent; border: 1px solid {_pal['borderSubtle']}; "
            f"border-radius: 6px; padding: 0px 7px; color: #71717a; font-size: 10px; font-weight: 500;"
        )

        # Mount mode controls cleanly inside LogDrawerWindow's top compact strip
        if hasattr(self.log_drawer, "mode_strip_layout"):
            _ms = self.log_drawer.mode_strip_layout
            for _mw in (self.btn_start, self.cmb_elo, self.cmb_tc, self.btn_autoplay, self.btn_open_lichess_hdr):
                _mw.setCursor(Qt.CursorShape.PointingHandCursor)
                _ms.addWidget(_mw)
            _ms.addStretch(1)
            _ms.addWidget(self.lbl_safety_alert)
        self.canvas.show()
        self._sync_canvas_and_hole(update_mask=True)

    def _position_log_drawer(self):
        fg = self.frameGeometry()
        dw, dh = self.log_drawer.width(), self.log_drawer.height()
        scr = QApplication.screenAt(fg.center()) or QApplication.primaryScreen()
        if scr is not None:
            ag = scr.availableGeometry()
            if dw > ag.width() - 16 or dh > ag.height() - 16:
                dw = min(dw, max(self.log_drawer.minimumWidth(), ag.width() - 16))
                dh = min(dh, max(self.log_drawer.minimumHeight(), ag.height() - 16))
                self.log_drawer.resize(dw, dh)
            x = fg.right() + 8
            if x + dw > ag.right():
                x = fg.left() - dw - 8
            if x < ag.left():
                x = max(ag.left(), ag.right() - dw + 1)
            y = max(ag.top(), min(fg.top(), ag.bottom() - dh + 1))
        else:
            x, y = fg.right() + 8, fg.top()
        self.log_drawer.move(x, y)

    def _open_shiro_chat(self):
        if not self.log_drawer.isVisible():
            self._toggle_log()
        else:
            self._position_log_drawer()
        if hasattr(self.log_drawer, "open_shiro_tab"):
            self.log_drawer.open_shiro_tab()

    def _open_lichess_gate(self):
        if not self.log_drawer.isVisible():
            self._toggle_log()
        else:
            self._position_log_drawer()
        if hasattr(self.log_drawer, "open_gate_tab"):
            self.log_drawer.open_gate_tab()

    def _toggle_log(self):
        if self.log_drawer.isVisible():
            self.log_drawer.hide()
            self.btn_log.setStyleSheet(
                "QPushButton { background-color: transparent; border: 1px solid transparent; color: #a1a1aa; border-radius: 7px; padding: 0px; }"
                "QPushButton:hover { background-color: #18181b; border-color: #27272a; color: #fafafa; }"
            )
        else:
            self._position_log_drawer()
            self.log_drawer.container.setVisible(True)
            set_window_click_through(self.log_drawer, False)
            self.log_drawer.show()
            self.log_drawer.raise_()
            self.log_drawer.activateWindow()
            self.btn_log.setStyleSheet(
                "QPushButton { background-color: rgba(99, 102, 241, 0.22); border: 1px solid #6366f1; color: #c7d2fe; border-radius: 7px; padding: 0px; }"
            )

    def toggle_lock_mode(self):
        self.locked = not self.locked
        set_window_click_through(self, self.locked)
        self.update()
        return self.locked

    def snap_to_physical_board(self, r: dict):
        p = self.PAD
        phys_l = int(r["left"])
        phys_t = int(r["top"])
        phys_side = int(round(0.5 * (r["width"] + r["height"])))
        dpr = max(1.0, float(self.devicePixelRatioF()))
        try:
            cx_phys = phys_l + phys_side * 0.5
            cy_phys = phys_t + phys_side * 0.5
            best_scr = None
            for scr in QApplication.screens():
                sg = scr.geometry()
                sd = max(1.0, float(scr.devicePixelRatio()))
                if sg.left() * sd <= cx_phys <= (sg.left() + sg.width()) * sd and sg.top() * sd <= cy_phys <= (sg.top() + sg.height()) * sd:
                    best_scr = scr
                    break
            if best_scr is not None:
                dpr = max(1.0, float(best_scr.devicePixelRatio()))
        except Exception:
            pass

        bx = int(round(phys_l / dpr))
        by = int(round(phys_t / dpr))
        b_side = int(round(phys_side / dpr))

        win_w = b_side + self.LEFT_BAR_W + self.BORDER_W + 2 * p
        win_h = b_side + self.HEADER_H + self.FOOTER_H + 2 * p
        self.setGeometry(bx - self.LEFT_BAR_W - p, by - self.HEADER_H - p, win_w, win_h)
        self._sync_canvas_and_hole(update_mask=True)
        QApplication.processEvents()

        # Lap toi da 2 lan de hoi tu chinh xac tren man hinh DPI le (125%/150%) ma khong dao dong +-1px
        min_step_err = max(1, int(math.ceil(dpr * 0.6)))
        for _ in range(2):
            act = get_physical_window_rect(self.canvas)
            err_l = phys_l - act["left"]
            err_t = phys_t - act["top"]
            err_s = phys_side - act["width"]
            if max(abs(err_l), abs(err_t), abs(err_s)) < min_step_err:
                break
            dx = int(round(err_l / dpr))
            dy = int(round(err_t / dpr))
            ds = int(round(err_s / dpr))
            if dx == 0 and dy == 0 and ds == 0:
                break
            self.setGeometry(self.x() + dx, self.y() + dy, self.width() + ds, self.height() + ds)
            self._sync_canvas_and_hole(update_mask=True)
            QApplication.processEvents()

        # Khoa sat pixel vat ly cuoi cung cho canvas (tranh lech 1px do lam tron logical DPI)
        if os.name == "nt":
            try:
                hwnd = int(self.canvas.winId())
                ctypes.windll.user32.SetWindowPos(
                    hwnd, 0, phys_l, phys_t, phys_side, phys_side, 0x0004 | 0x0010  # SWP_NOZORDER | SWP_NOACTIVATE
                )
            except Exception:
                pass
        self.screen_roi = get_physical_window_rect(self.canvas)
        save_config({"win_x": self.x(), "win_y": self.y(), "win_w": self.width(), "win_h": self.height()})

    def get_board_local_rect(self) -> QRect:
        p = self.PAD
        avail_w = max(120, self.width() - self.LEFT_BAR_W - self.BORDER_W - 2 * p)
        avail_h = max(120, self.height() - self.HEADER_H - self.FOOTER_H - 2 * p)
        side = min(avail_w, avail_h)
        left_x = self.LEFT_BAR_W + p + (avail_w - side) // 2
        top_y = self.HEADER_H + p + (avail_h - side) // 2
        return QRect(left_x, top_y, side, side)

    def get_board_screen_roi(self) -> dict:
        return dict(self.screen_roi)

    def _sync_canvas_and_hole(self, update_mask: bool = True):
        if not hasattr(self, "top_bar"):
            return
        br = self.get_board_local_rect()
        if update_mask:
            self.top_bar.setGeometry(0, 0, self.width(), self.HEADER_H)
            hole = QRect(self.LEFT_BAR_W, self.HEADER_H, self.width() - self.LEFT_BAR_W - self.BORDER_W, self.height() - self.HEADER_H - self.FOOTER_H)
            self.setMask(QRegion(self.rect()).subtracted(QRegion(hole)))
            exclude_window_from_capture(self)
        tl = self.mapToGlobal(br.topLeft())
        if update_mask:
            self.canvas.setGeometry(tl.x(), tl.y(), br.width(), br.height())
            self.canvas.update()
        else:
            self.canvas.move(tl.x(), tl.y())
        self.screen_roi = get_physical_window_rect(self.canvas)
        if self.log_drawer.isVisible():
            self._position_log_drawer()

    def showEvent(self, e):
        super().showEvent(e)
        exclude_window_from_capture(self)
        self._sync_canvas_and_hole(update_mask=True)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._sync_canvas_and_hole(update_mask=True)

    def moveEvent(self, e):
        super().moveEvent(e)
        self._sync_canvas_and_hole(update_mask=False)

    def closeEvent(self, e):
        save_config({"win_x": self.x(), "win_y": self.y(), "win_w": self.width(), "win_h": self.height()})
        self.log_drawer.close()
        self.canvas.close()
        super().closeEvent(e)

    def set_stealth_hidden(self, hidden: bool):
        """An/Hien bang Paint-Mute & Widget Visibility (KHONG goi setWindowOpacity de tranh xung dot DWM DisplayAffinity)."""
        if getattr(self, "_stealth_hidden", False) == hidden:
            return
        self._stealth_hidden = hidden
        self.canvas.stealth_hidden = hidden
        if hidden:
            self.top_bar.setVisible(False)
            set_window_click_through(self, True)
            if self.log_drawer.isVisible():
                self.log_drawer.container.setVisible(False)
                set_window_click_through(self.log_drawer, True)
        else:
            self.top_bar.setVisible(True)
            set_window_click_through(self, self.locked)
            if self.log_drawer.isVisible():
                self.log_drawer.container.setVisible(True)
                set_window_click_through(self.log_drawer, False)
        self.canvas.update()
        self.update()

    def update_ui_data(self, data: dict):
        if "stealth_hidden" in data:
            self.set_stealth_hidden(bool(data["stealth_hidden"]))
        if "status_text" in data:
            self.lbl_status.setText(data["status_text"])
        if "flipped" in data:
            self.flipped = self.canvas.flipped = data["flipped"]
        if "clock_text" in data:
            self._last_clock_str = str(data["clock_text"])
        if "threat_text" in data:
            tt = str(data["threat_text"] or "").strip()
            if tt:
                self.lbl_threat_pill.setText(tt)
                self.lbl_threat_pill.show()
            else:
                self.lbl_threat_pill.hide()
        if "eval_score" in data or "clock_text" in data:
            if "eval_score" in data:
                self.eval_score = float(data["eval_score"])
            my_persp = -self.eval_score if self.flipped else self.eval_score
            if my_persp >= 0.45:
                _set_style_if_changed(
                    self.lbl_eval_pill,
                    "pos",
                    "background-color: #18181b; border: 1px solid rgba(99, 102, 241, 0.5); "
                    "border-radius: 6px; padding: 0px 8px; color: #e0e7ff; font-family: Consolas; font-size: 11px; font-weight: 600;",
                )
            elif my_persp <= -0.45:
                _set_style_if_changed(
                    self.lbl_eval_pill,
                    "neg",
                    "background-color: #18181b; border: 1px solid rgba(239, 68, 68, 0.5); "
                    "border-radius: 6px; padding: 0px 8px; color: #fca5a5; font-family: Consolas; font-size: 11px; font-weight: 600;",
                )
            else:
                _set_style_if_changed(
                    self.lbl_eval_pill,
                    "eq",
                    "background-color: #18181b; border: 1px solid #27272a; "
                    "border-radius: 6px; padding: 0px 8px; color: #fafafa; font-family: Consolas; font-size: 11px; font-weight: 600;",
                )
            _set_text_if_changed(self.lbl_eval_pill, f"{self.eval_score:+.2f} | {getattr(self, '_last_clock_str', '03:00')}")
        for k in ("is_my_turn", "best_move", "best_label", "best_sym", "best_color", "opp_last_move", "opp_sym", "opp_color", "alt_move", "alt_label", "ponder_move", "vision_state", "show_grid"):
            if k in data:
                setattr(self.canvas, k, data[k])
        if "elo_idx" in data and 0 <= data["elo_idx"] < self.cmb_elo.count():
            self.cmb_elo.blockSignals(True)
            self.cmb_elo.setCurrentIndex(data["elo_idx"])
            self.cmb_elo.blockSignals(False)
        if "tc_label" in data:
            if self.cmb_tc.currentIndex() == 0:
                self.cmb_tc.setItemText(0, data["tc_label"])
        if "safety_alert" in data and hasattr(self, "lbl_safety_alert"):
            sa = str(data["safety_alert"] or "").strip()
            if sa:
                _set_text_if_changed(self.lbl_safety_alert, f"! {sa}")
                _set_style_if_changed(
                    self.lbl_safety_alert,
                    "warn",
                    "background-color: rgba(239, 68, 68, 0.16); border: 1px solid rgba(239, 68, 68, 0.5); "
                    "border-radius: 6px; padding: 0px 7px; color: #fca5a5; font-size: 10px; font-weight: 600;",
                )
            else:
                _set_text_if_changed(self.lbl_safety_alert, "ESC·F12")
                _set_style_if_changed(
                    self.lbl_safety_alert,
                    "ok",
                    "background-color: transparent; border: 1px solid #27272a; "
                    "border-radius: 6px; padding: 0px 7px; color: #71717a; font-size: 10px; font-weight: 500;",
                )
        if "ai_chat_enabled" in data:
            ai_on = bool(data["ai_chat_enabled"])
            if hasattr(self.log_drawer, "set_ai_chat_enabled"):
                self.log_drawer.set_ai_chat_enabled(ai_on)
            if hasattr(self, "btn_open_shiro"):
                _set_text_if_changed(self.btn_open_shiro, "Chat ●" if ai_on else "Chat")
                _set_style_if_changed(
                    self.btn_open_shiro,
                    ai_on,
                    "QPushButton { background-color: rgba(99, 102, 241, 0.18); border: 1px solid rgba(99, 102, 241, 0.45); "
                    "border-radius: 7px; padding: 0px 9px; font-size: 11px; font-weight: 600; color: #c7d2fe; } "
                    "QPushButton:hover { background-color: rgba(99, 102, 241, 0.3); }"
                    if ai_on
                    else "QPushButton { background-color: transparent; border: 1px solid transparent; "
                         "border-radius: 7px; padding: 0px 9px; font-size: 11px; font-weight: 500; color: #71717a; }",
                )
        if "chat_language" in data and hasattr(self.log_drawer, "set_chat_language"):
            self.log_drawer.set_chat_language(str(data["chat_language"] or "en"))
        if "shiro_facet" in data and hasattr(self.log_drawer, "set_shiro_facet"):
            bl_f, fn_f = data["shiro_facet"]
            self.log_drawer.set_shiro_facet(bl_f, fn_f)
            if hasattr(self, "_overlay_brand_dot"):
                _is_y = str(fn_f or "").upper() == "YANDERE_BERSERK"
                _set_style_if_changed(
                    self._overlay_brand_dot,
                    _is_y,
                    f"color: {'#ef4444' if _is_y else '#6366f1'}; font-size: 10px; border: none; background: transparent;",
                )
        if "avatar_state" in data and hasattr(self.log_drawer, "shiro_avatar"):
            av_st = data["avatar_state"]
            if isinstance(av_st, dict):
                if "thinking" in av_st:
                    self.log_drawer.shiro_avatar.set_thinking(bool(av_st["thinking"]))
                if "mood" in av_st:
                    self.log_drawer.shiro_avatar.set_mood(str(av_st["mood"] or ""))
                if av_st.get("reaction"):
                    self.log_drawer.shiro_avatar.trigger_reaction(str(av_st["reaction"]))
        if "fair_play_snapshot" in data and hasattr(self.log_drawer, "update_fair_play_card"):
            self.log_drawer.update_fair_play_card(data["fair_play_snapshot"])
        if "lichess_gate_state" in data and hasattr(self.log_drawer, "set_lichess_gate_state"):
            lg = data["lichess_gate_state"]
            if isinstance(lg, dict):
                _lg_on = bool(lg.get("enabled", False))
                self.log_drawer.set_lichess_gate_state(
                    _lg_on,
                    str(lg.get("status_text", "")),
                    str(lg.get("opponent_username", "")),
                    str(lg.get("game_url", "")),
                )
                if hasattr(self, "btn_open_lichess_hdr"):
                    _set_text_if_changed(self.btn_open_lichess_hdr, "Lichess ●" if _lg_on else "Lichess")
                    _set_style_if_changed(
                        self.btn_open_lichess_hdr,
                        _lg_on,
                        "QPushButton { background-color: rgba(99, 102, 241, 0.22); border: 1px solid #6366f1; "
                        "border-radius: 7px; padding: 2px 9px; font-size: 11.5px; font-weight: 600; color: #e0e7ff; }"
                        if _lg_on
                        else "QPushButton { background-color: #18181b; border: 1px solid #27272a; "
                             "border-radius: 7px; padding: 2px 9px; font-size: 11.5px; font-weight: 500; color: #a1a1aa; } "
                             "QPushButton:hover { color: #fafafa; border-color: #3f3f46; }",
                    )
                if "auto_matchmaking" in lg and hasattr(self.log_drawer, "btn_lichess_auto_match"):
                    mm_on = bool(lg.get("auto_matchmaking", False))
                    _set_text_if_changed(self.log_drawer.btn_lichess_auto_match, "Auto-Match: ON" if mm_on else "Auto-Match: OFF")
        if "lichess_mirror" in data and hasattr(self.log_drawer, "update_lichess_spectator"):
            if isinstance(data["lichess_mirror"], dict):
                self.log_drawer.update_lichess_spectator(data["lichess_mirror"])
        if "shiro_mood" in data and hasattr(self.log_drawer, "set_shiro_mood"):
            self.log_drawer.set_shiro_mood(data["shiro_mood"])
        if "shiro_status" in data and hasattr(self.log_drawer, "set_shiro_status"):
            lbl_s, tone_s = data["shiro_status"]
            self.log_drawer.set_shiro_status(lbl_s, tone_s)
        if "local_ai_status" in data and hasattr(self.log_drawer, "set_local_ai_status"):
            self.log_drawer.set_local_ai_status(data["local_ai_status"])
        if "shiro_msg" in data and hasattr(self.log_drawer, "add_shiro_message"):
            sm = data["shiro_msg"]
            if isinstance(sm, dict):
                self.log_drawer.add_shiro_message(
                    sm.get("role", "assistant"),
                    sm.get("text", ""),
                    sm.get("meta", ""),
                    sm.get("id", ""),
                )
        if "bark_text" in data and str(data["bark_text"] or "").strip():
            _bt = str(data["bark_text"]).strip()
            _clean_bt = _shiro_fp.strip_dialogue_tags(_bt) if (_shiro_fp is not None and hasattr(_shiro_fp, "strip_dialogue_tags")) else _bt
            self.lbl_status.setText(_clean_bt.strip() or _bt)
            if hasattr(self.log_drawer, "play_hero_katana_line"):
                self.log_drawer.play_hero_katana_line(_bt, animate=True)
        if "auto_play" in data:
            on = bool(data["auto_play"])
            _set_text_if_changed(self.btn_autoplay, "Auto ●" if on else "Auto")
            _set_style_if_changed(
                self.btn_autoplay,
                on,
                "QPushButton { background-color: rgba(99, 102, 241, 0.25); "
                "border: 1px solid #6366f1; color: #e0e7ff; border-radius: 7px; padding: 2px 10px; font-size: 11.5px; font-weight: 600; }" if on
                else "QPushButton { background-color: #18181b; border: 1px solid #27272a; "
                     "border-radius: 7px; padding: 2px 10px; font-size: 11.5px; font-weight: 500; color: #a1a1aa; }",
            )
        if "set_pgn" in data:
            self.log_drawer.current_pgn = data["set_pgn"]
            if hasattr(self.log_drawer, "txt_pgn_view"):
                self.log_drawer.txt_pgn_view.setPlainText(data["set_pgn"])
        if data.get("force_log_lines"):
            self.log_drawer.append_log_lines(data["force_log_lines"], force=True)
        if data.get("refresh_memory"):
            self.log_drawer.refresh_memory_tab()
        if data.get("show_log_drawer") and not self.log_drawer.isVisible():
            self._toggle_log()
        if data.get("snap_rect"):
            self.snap_to_physical_board(data["snap_rect"])
        self.canvas.update()
        self.update()

    def paintEvent(self, e):
        if getattr(self, "_stealth_hidden", False):
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        br = self.get_board_local_rect()

        # Overlay mode: EVERYTHING around the board is invisible except the 1 slim top bar
        # and a razor-thin translucent Eval Bar along the left edge (matching the web screenshot).
        eb_x = 2.0
        eb_y = float(br.top())
        eb_w = 5.0
        eb_h = float(br.height())
        eb_rect = QRectF(eb_x, eb_y, eb_w, eb_h)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(24, 24, 27, 210))
        p.drawRoundedRect(eb_rect, 2.5, 2.5)

        w_ratio = 1.0 / (1.0 + math.exp(-0.38 * max(-12.0, min(12.0, self.eval_score))))
        bot_ratio = (1.0 - w_ratio) if self.flipped else w_ratio
        bot_h = max(4.0, min(eb_h - 4.0, eb_h * bot_ratio))
        bot_rect = QRectF(eb_x, eb_y + eb_h - bot_h, eb_w, bot_h)
        p.setBrush(QColor(161, 161, 170, 225) if self.flipped else QColor(244, 244, 245, 235))
        p.drawRoundedRect(bot_rect, 2.5, 2.5)

        mid_y = eb_y + eb_h * 0.5
        p.setPen(QPen(QColor(99, 102, 241, 200), 1.2))
        p.drawLine(QPointF(eb_x, mid_y), QPointF(eb_x + eb_w, mid_y))

        # Subtle corner resize tick only when unlocked
        if not self.locked:
            grip_pen = QPen(QColor(161, 161, 170, 120), 1.4)
            grip_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(grip_pen)
            gx, gy = self.width() - 3, self.height() - 3
            for offset in (3, 6):
                p.drawLine(gx - offset, gy, gx, gy - offset)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            if e.pos().x() >= self.width() - 30 and e.pos().y() >= self.height() - 30:
                self.resizing, self.drag_offset = True, e.globalPosition().toPoint()
            else:
                self.dragging, self.drag_offset = True, e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self.resizing:
            c = e.globalPosition().toPoint()
            d = c - self.drag_offset
            cur_br = self.get_board_local_rect()
            delta_side = int(round(0.5 * (d.x() + d.y())))
            new_side = max(240, cur_br.width() + delta_side)
            new_w = new_side + self.LEFT_BAR_W + self.BORDER_W + 2 * self.PAD
            new_h = new_side + self.HEADER_H + self.FOOTER_H + 2 * self.PAD
            self.resize(new_w, new_h)
            self.drag_offset = c
        elif self.dragging:
            self.move(e.globalPosition().toPoint() - self.drag_offset)

    def mouseReleaseEvent(self, e):
        if self.dragging or self.resizing:
            save_config({"win_x": self.x(), "win_y": self.y(), "win_w": self.width(), "win_h": self.height()})
        self.dragging = self.resizing = False

# ==============================================================================
# 6. BỘ ĐIỀU KHIỂN TRUNG TÂM (CONTROLLER)
# ==============================================================================
class AssistantController:
    def __init__(self, frame: GlassFrameWindow, log_drawer: LogDrawerWindow):
        self.frame, self.log_drawer = frame, log_drawer
        self.signals = WorkerSignals()
        self.signals.update_ui.connect(self.frame.update_ui_data)

        self.frame.request_start_or_sync.connect(self._on_click_start_or_sync)
        self.frame.request_toggle_autoplay.connect(self.trigger_toggle_autoplay)
        self.frame.request_autosnap.connect(lambda: setattr(self, "need_autosnap", True))
        self.frame.request_select_tc.connect(self.on_select_tc_idx)
        self.frame.request_select_elo.connect(self.on_select_elo_idx)
        self.log_drawer.request_player_reaction.connect(self.on_player_reaction)
        self.log_drawer.request_toggle_ai_chat.connect(self.on_toggle_ai_chat)
        self.log_drawer.request_toggle_chat_lang.connect(self.on_toggle_chat_lang)
        self.log_drawer.request_user_chat.connect(self.on_user_chat_send)
        self.log_drawer.request_toggle_lichess_gate.connect(self.on_toggle_lichess_gate)
        self.log_drawer.request_toggle_lichess_matchmaking.connect(self.on_toggle_lichess_matchmaking)
        self.log_drawer.request_select_lichess_tc.connect(self.on_select_lichess_time_control)
        self.log_drawer.request_challenge_lichess_user.connect(self.on_challenge_lichess_user)

        cfg = load_config()
        self.ai_chat_enabled = bool(cfg.get("ai_chat_enabled", True))
        self.chat_language = (
            _shiro_nim.normalize_chat_language(cfg.get("chat_language", "en"))
            if _shiro_nim is not None
            else ("vi" if str(cfg.get("chat_language", "en")).strip().lower() == "vi" else "en")
        )
        # Non-destructive: keep voice/TTS config flag defaulted OFF (text-chat only on boot)
        self.voice_enabled = bool(cfg.get("voice_enabled", False))
        # Official Lichess Bot API Gate always defaults OFF on boot
        self.lichess_gate_enabled = False
        self.lichess_auto_matchmaking = bool(cfg.get("lichess_auto_matchmaking", False))
        _tc_cfg = str(cfg.get("lichess_time_control", "3+2") or "3+2").strip()
        self.lichess_time_control = _tc_cfg if _tc_cfg in ("3+2", "5+3") else "3+2"
        self._lichess_gate = None
        self._lichess_live_neural_readout = None
        self.active_plan = None
        self.facet_controller = _shiro_fp.FacetController("TRICKSTER") if _shiro_fp is not None else None
        self.frame.update_ui_data({
            "ai_chat_enabled": self.ai_chat_enabled,
            "chat_language": self.chat_language,
            "lichess_gate_state": {"enabled": False, "status_text": "OFF · Auto-Click độc lập", "opponent_username": ""},
        })
        self.shiro_quota = _shiro_nim.ShiroQuotaGuard() if _shiro_nim is not None else None
        self._pending_user_chat = ""
        self._shiro_chat_history = deque(maxlen=6)
        self._quiet_moves_since_shiro_talk = 0
        self._last_shiro_eval = None
        self._last_shiro_facet = "TRICKSTER"
        self.human_mode = 1
        # [SAFETY LOCK 1] Auto-Click LUON mac dinh OFF tren moi lan khoi dong app
        # (bo qua moi trang thai auto_play=True da luu trong file config!)
        self.auto_play = False
        self.auto_moving = self.flipped = False
        self.safety_paused_reason = ""
        self.last_auto_fen = ""
        self.last_premove_fen = ""
        self.bullet_planner = BulletPredictionPlanner()
        self._fair_play_seq = 0
        self._last_turn_change_ts = time.perf_counter()
        self._last_fp_bot_ply = -1
        self._last_fp_player_ply = -1
        self.fair_play_monitor = _fair_play.FairPlayMonitor("match-0") if _fair_play is not None else None
        self.elo_idx = 0
        self.tc_presets = [None, 180.0, 600.0, 300.0, 60.0]
        self.tc_idx = 0
        self.match_total_secs = 180.0
        self.virtual_secs_left = 180.0
        self.last_clock_tick = time.perf_counter()
        self.last_ocr_clock_t = 0.0
        self._ocr_buf = deque(maxlen=3)
        self._eval_cache = {}
        self.move_review_history = {}
        self.game_opening_log = {}
        self._game_mistake_candidates = []
        self._game_phase_stats = {}
        self.game_finished_reported = False
        self.resign_streak = 0

        self.vision = BoardVision()
        self.browser_detector = BrowserChessDetector()
        self.is_on_chess_site = False
        self.is_auto_hidden = False
        self.force_show_override = False
        self.analyzer = StockfishAnalyzer()
        self.analyzer.set_strength(ELO_PRESETS[self.elo_idx])
        if hasattr(self, "log_drawer") and self.log_drawer is not None:
            self.log_drawer._on_personal_profile_updated = self._reload_personal_profile_live
            self.log_drawer._on_reset_neural_core = self._reset_neural_core_live
            self.log_drawer._neural_readout_provider = self._get_neural_readout_live

        # [SAFETY LOCK 2 & 3] Khoa an toan ngat click < 10ms (ESC / F12 / goc (0,0) / drift > 25px)
        HumanAutoPlayer.set_safety_hooks(on_safety_trip=self._trip_safety_lock)
        self.panic_monitor = None
        if _phantom_bridge is not None and hasattr(_phantom_bridge, "PanicKillSwitchMonitor"):
            self.panic_monitor = _phantom_bridge.PanicKillSwitchMonitor(on_panic=self._trip_safety_lock)
            self.panic_monitor.start()

        self.board_lock = threading.RLock()
        self.board = chess.Board()
        self.board_snapshot = self.board.copy()
        self.board_history = deque(maxlen=60)
        self.beam_boards = []
        self.confirmed_obs = None
        self.clip_fen_board = None

        self.need_calibrate = self.need_autosnap = self.need_resync = self.need_force_my_turn = False
        self.my_turn_stuck_t0 = None
        self.auto_deadline = 0.0
        self.next_idle_drift_t = time.perf_counter() + 5.0
        self.running = True
        self.log_queue = deque(maxlen=200)
        self.log_lock = threading.Lock()
        self.last_vision_ms = self.current_fps = 0.0
        self.last_obs_state = (0, 0)

        self.analysis_lock = threading.Lock()
        self.analysis_version = 0
        self.analysis_event = threading.Event()
        self.pending_board = self.pending_prefix = None

        self.signals.update_ui.emit({"elo_idx": self.elo_idx, "tc_label": "⏱ Auto", "auto_play": False, "safety_alert": ""})
        # Khong tu ep mau ban co cu luc khoi dong de ho tro doi mau ban co bat ky
        self.hotkey_state = {}
        self._last_slow_tick = 0.0
        self.ui_timer = QTimer()
        self.ui_timer.timeout.connect(self._flush_logs_and_hotkeys)
        self.ui_timer.start(45)

        self._clock_roi_shared = None
        self._local_ai_info = {
            "state": "starting",
            "provider": str(cfg.get("llm_provider", "local") or "local").lower(),
            "model": str(cfg.get("local_llm_model", "qwen3.5:4b") or "qwen3.5:4b"),
            "url": str(cfg.get("local_llm_url", "http://127.0.0.1:11434") or "http://127.0.0.1:11434"),
            "latency_ms": None,
            "managed": False,
            "reason": "",
        }
        threading.Thread(target=self._init_engine_async, args=(cfg.get("stockfish_path", ""),), daemon=True).start()
        threading.Thread(target=self.scan_loop, daemon=True).start()
        threading.Thread(target=self.analysis_loop, daemon=True).start()
        threading.Thread(target=self._clock_ocr_loop, daemon=True).start()
        threading.Thread(target=self._local_ai_probe_loop, daemon=True).start()

    def _local_ai_probe_loop(self):
        """Poll local Ollama server health periodically without blocking UI."""
        first = True
        while self.running:
            time.sleep(0.8 if first else 5.0)
            first = False
            if not self.running:
                break
            try:
                cfg = load_config()
                provider = str(os.environ.get("SHIRO_LLM_PROVIDER") or cfg.get("llm_provider") or "local").strip().lower()
                url = str(os.environ.get("SHIRO_LOCAL_LLM_URL") or cfg.get("local_llm_url") or "http://127.0.0.1:11434").strip()
                model = str(os.environ.get("SHIRO_LOCAL_LLM_MODEL") or cfg.get("local_llm_model") or "qwen3.5:4b").strip()
                managed = bool(globals().get("_OLLAMA_LIFECYCLE") and getattr(_OLLAMA_LIFECYCLE, "_started_by_us", False))
                if provider == "offline":
                    info = {"state": "offline", "provider": "offline", "model": model, "url": url, "latency_ms": None, "managed": managed, "reason": "disabled"}
                elif _shiro_nim is not None and hasattr(_shiro_nim, "probe_local_llm"):
                    res = _shiro_nim.probe_local_llm(url, model)
                    if res.get("ok"):
                        info = {"state": "online", "provider": provider, "model": str(res.get("model") or model), "url": url, "latency_ms": res.get("latency_ms"), "managed": managed, "reason": ""}
                    else:
                        info = {"state": "offline", "provider": provider, "model": model, "url": url, "latency_ms": res.get("latency_ms"), "managed": managed, "reason": str(res.get("reason") or "")}
                else:
                    hp = _LocalOllamaLifecycle._parse_local_host_port(url)
                    ok = bool(hp and _LocalOllamaLifecycle._is_port_open(hp[0], hp[1], timeout_s=0.35))
                    info = {"state": "online" if ok else "offline", "provider": provider, "model": model, "url": url, "latency_ms": None, "managed": managed, "reason": ""}
                self._local_ai_info = info
                self.signals.update_ui.emit({"local_ai_status": info})
            except Exception:
                pass

    def _clock_ocr_loop(self):
        sct_clk = None
        while self.running:
            time.sleep(1.15)
            if not self.running:
                break
            if not self.vision.is_calibrated or not getattr(self, "is_on_chess_site", False) or getattr(self, "is_auto_hidden", False):
                continue
            roi = getattr(self, "_clock_roi_shared", None)
            if not roi or roi.get("width", 0) < 150:
                continue
            try:
                if sct_clk is None:
                    sct_clk = mss.mss()
                ocr_s = self.vision.read_clock_seconds(sct_clk, roi)
                if ocr_s is not None:
                    self._ocr_buf.append(ocr_s)
                    med_s = float(np.median(self._ocr_buf))
                    mv_no = self.board_snapshot.fullmove_number
                    prev_s = getattr(self, "virtual_secs_left", 180.0)
                    consistent = (len(self._ocr_buf) >= 2 and abs(self._ocr_buf[-1] - self._ocr_buf[-2]) <= 4.0)
                    valid_jump = (abs(med_s - prev_s) <= 30.0) or (mv_no <= 4 and med_s >= 40.0) or (consistent and med_s >= 3.0)
                    if valid_jump:
                        self.virtual_secs_left = med_s
                        self.signals.update_ui.emit({"clock_text": f"{int(med_s // 60):02d}:{int(med_s % 60):02d}"})
                        if self.tc_presets[self.tc_idx] is None and (consistent or mv_no <= 4):
                            old_tc = self.match_total_secs
                            if med_s > 320:
                                self.match_total_secs = 600.0
                            elif med_s > 190:
                                if mv_no <= 8 or self.match_total_secs > 300.0:
                                    self.match_total_secs = 300.0
                            elif med_s > 68:
                                if mv_no <= 10 or self.match_total_secs > 180.0:
                                    self.match_total_secs = 180.0
                            elif mv_no <= 3 and 35.0 <= med_s <= 65.0:
                                self.match_total_secs = 60.0
                            if self.match_total_secs != old_tc:
                                self.signals.update_ui.emit({"tc_label": f"⏱ Auto ({int(self.match_total_secs // 60)}p)"})
            except Exception:
                try:
                    if sct_clk is not None:
                        sct_clk.close()
                except Exception:
                    pass
                sct_clk = None

    def _init_engine_async(self, saved_path: str):
        def _when_maia_ready(ok: bool, status_name: str):
            if ok:
                self.log("MAIA-3", f"✅ Đã nạp thành công mạng nơ-ron {status_name} -> Engine: {self.analyzer.engine_id_name}")
            else:
                err_m = getattr(self.analyzer.maia, "last_load_error", "") or "Chưa tìm thấy môi trường torch/maia3"
                self.log("MAIA-3", f"ℹ️ Đang chạy chế độ Matilda+SF ({err_m})")

        self.analyzer.maia.start_background_load(on_done=_when_maia_ready)
        sf = find_stockfish(saved_path)
        if sf and self.analyzer.load_engine(sf):
            self.log("ENGINE", f"Đã nạp Engine: {self.analyzer.engine_id_name} ({sf})")
        else:
            err = self.analyzer.last_error or "Không tìm thấy stockfish.exe!"
            self.log("WARN", err)
            self.signals.update_ui.emit({"status_text": f"Cảnh báo: {err}"})

    def log(self, tag: str, msg: str):
        ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        with self.log_lock:
            self.log_queue.append(f"[{ts}] [{tag}] {msg}")

    def _commit_board(self, board_obj: chess.Board, obs: VisionObservation = None, clear_hist: bool = False):
        with self.board_lock:
            self.board = board_obj
            if clear_hist:
                self.board_history.clear()
            st = _board_state(board_obj)
            if not self.board_history or _board_state(self.board_history[-1]) != st or self.board_history[-1].turn != board_obj.turn:
                self.board_history.append(board_obj.copy())
            if obs is not None:
                if _mismatch(_board_state(board_obj), obs.state) == 0:
                    self.vision.update_castling_tracker(obs)
                    self.vision.adapt_calibration_ema(obs, self.flipped)
                self.confirmed_obs = obs
                self.last_obs_state = obs.state
            self.vision.enforce_castling_locks(self.board)
            if self.board.ep_square is not None and not self.board.is_valid():
                self.board.ep_square = None
            if self.board.status() & chess.STATUS_OPPOSITE_CHECK:
                self.board.turn = not self.board.turn
                self.board.ep_square = None
            self.vision.lock_piece_inventory(self.board)
            self.board_snapshot = self.board.copy()
        self.save_session_memory()

    def save_session_memory(self, force: bool = False):
        if not self.vision.is_calibrated:
            return
        try:
            with self.board_lock:
                cur_fen = self.board.fen()
                if not force and cur_fen == getattr(self, "_last_saved_mem_fen", None) and self.flipped == getattr(self, "_last_saved_mem_flip", None):
                    return
                self._last_saved_mem_fen = cur_fen
                self._last_saved_mem_flip = self.flipped
                b_root = self.board.root()
                moves_u = [m.uci() for m in self.board.move_stack[-40:]]
                root_fen = b_root.fen()
            save_config({
                "mem_calibrated": True,
                "mem_occ_thresh": float(self.vision.occ_thresh),
                "mem_color_thresh": float(self.vision.color_thresh),
                "mem_white_ref": float(self.vision.white_ref),
                "mem_black_ref": float(self.vision.black_ref),
                "mem_bg_0": [float(x) for x in self.vision.bg_refs[0]],
                "mem_bg_1": [float(x) for x in self.vision.bg_refs[1]],
                "mem_flipped": bool(self.flipped),
                "mem_root_fen": root_fen,
                "mem_moves_uci": moves_u,
                "mem_fen": cur_fen,
                "mem_ts": time.time(),
            })
        except Exception:
            pass

    def restore_session_memory(self):
        try:
            cfg = load_config()
            if not cfg.get("mem_calibrated"):
                return
            if (time.time() - float(cfg.get("mem_ts", 0))) > 7200:
                return
            self.vision.occ_thresh = float(cfg.get("mem_occ_thresh", 0.35))
            self.vision.color_thresh = float(cfg.get("mem_color_thresh", 128.0))
            self.vision.white_ref = float(cfg.get("mem_white_ref", 210.0))
            self.vision.black_ref = float(cfg.get("mem_black_ref", 55.0))
            if "mem_bg_0" in cfg and "mem_bg_1" in cfg:
                self.vision.bg_refs[0] = np.array(cfg["mem_bg_0"], dtype=np.float32)
                self.vision.bg_refs[1] = np.array(cfg["mem_bg_1"], dtype=np.float32)
            self.flipped = bool(cfg.get("mem_flipped", False))
            b_restored = chess.Board(cfg.get("mem_root_fen", chess.STARTING_FEN))
            for u_m in cfg.get("mem_moves_uci", []):
                mv_o = chess.Move.from_uci(u_m)
                if mv_o in b_restored.legal_moves:
                    b_restored.push(mv_o)
                else:
                    b_restored = chess.Board(cfg.get("mem_fen", chess.STARTING_FEN))
                    break
            if b_restored.is_valid():
                self.vision.is_calibrated = True
                self._commit_board(b_restored, None, clear_hist=True)
                self.signals.update_ui.emit({
                    "flipped": self.flipped,
                    "status_text": "💾 Đã khôi phục Bàn cờ & Thông số Camera từ bộ nhớ phiên trước!"
                })
        except Exception:
            pass

    def _flush_logs_and_hotkeys(self):
        # 1. Kiểm tra phím Khóa An Toàn ` (~) [VK_OEM_3 = 0xC0] bất kể đang ở cửa sổ nào!
        if os.name == "nt":
            tilde_down = bool(ctypes.windll.user32.GetAsyncKeyState(0xC0) & 0x8000)
            if tilde_down and not self.hotkey_state.get(0xC0, False):
                self.force_show_override = not getattr(self, "force_show_override", False)
                if self.force_show_override:
                    self.is_on_chess_site = True
                    self.is_auto_hidden = False
                    self.my_turn_stuck_t0 = time.perf_counter()
                    msg_f = "🔓 [KHÓA AN TOÀN: BẬT] Đã cưỡng ép hiện Tool cố định (Bấm phím ` lần nữa để tự động ẩn/hiện)!"
                    self.log("FORCE-SHOW", msg_f)
                    self.signals.update_ui.emit({"stealth_hidden": False, "status_text": msg_f})
                else:
                    msg_f = "🔒 [KHÓA AN TOÀN: TẮT] Đã quay về chế độ tự động ẩn/hiện theo web cờ vua."
                    self.log("FORCE-SHOW", msg_f)
                    self.signals.update_ui.emit({"status_text": msg_f})
            self.hotkey_state[0xC0] = tilde_down

        # 2. Kiểm tra trạng thái trang web & cập nhật Log (throttle 140ms để không tốn CPU)
        now_ui = time.perf_counter()
        if (now_ui - getattr(self, "_last_slow_tick", 0.0)) >= 0.14:
            self._last_slow_tick = now_ui
            if getattr(self, "force_show_override", False):
                on_chess_now = True
            else:
                on_chess_now = self.browser_detector.is_chess_context_active()
            self.is_on_chess_site = on_chess_now

            if not on_chess_now:
                if not getattr(self, "is_auto_hidden", False):
                    self.is_auto_hidden = True
                    self.my_turn_stuck_t0 = None
                    self.analyzer.cancel.set()
                    if hasattr(self, "save_session_memory"):
                        self.save_session_memory()
                    self.signals.update_ui.emit({"stealth_hidden": True})
                    self.log("STEALTH", "Không ở trang web cờ vua -> Tự động ẩn Tool hoàn toàn (Bấm phím ` nếu muốn ép hiện)!")
            else:
                if getattr(self, "is_auto_hidden", False):
                    self.is_auto_hidden = False
                    self.my_turn_stuck_t0 = time.perf_counter()
                    self.signals.update_ui.emit({"stealth_hidden": False})
                    self.log("STEALTH", "Đang ở trang cờ vua -> Tự động hiện Tool!")

            lines = []
            with self.log_lock:
                while self.log_queue:
                    lines.append(self.log_queue.popleft())
            if lines:
                self.log_drawer.append_log_lines(lines)

            if self.log_drawer.isVisible():
                eng_s = self.analyzer.engine_id_name if self.analyzer.using_stockfish else "Chưa nạp SF"
                elo_lbl = _format_mode_label(ELO_PRESETS[self.elo_idx])
                calib_s = f"Occ>{self.vision.occ_thresh:.2f} | Màu>{self.vision.color_thresh:.0f}" if self.vision.is_calibrated else "Chưa học bàn cờ"
                lock_s = " | 🔓 ÉP HIỆN" if getattr(self, "force_show_override", False) else ""
                ai_inf = getattr(self, "_local_ai_info", None) or {}
                ai_st = str(ai_inf.get("state") or "offline").lower()
                ai_md = str(ai_inf.get("model") or "qwen3.5:4b")
                ai_lat = ai_inf.get("latency_ms")
                if str(ai_inf.get("provider") or "local").lower() == "offline" or not getattr(self, "ai_chat_enabled", True):
                    ai_line = "🤖 Local AI: 💤 OFF (Offline fallback)"
                elif ai_st == "online":
                    lat_s = f" · {float(ai_lat):.0f}ms" if isinstance(ai_lat, (int, float)) else ""
                    ai_line = f"🤖 Local AI: ● ONLINE ({ai_md}{lat_s})"
                elif ai_st == "starting":
                    ai_line = f"🤖 Local AI: ◌ Đang khởi động ({ai_md})"
                else:
                    ai_line = f"🤖 Local AI: ○ OFFLINE ({ai_md} · fallback)"
                metrics = (
                    f"FPS: {self.current_fps:.1f} | Vision: {self.last_vision_ms:.1f}ms | "
                    f"Chế độ: {elo_lbl} ({eng_s}){lock_s} | Auto: {'BẬT' if self.auto_play else 'TẮT'}\n"
                    f"{calib_s} | {ai_line}"
                )
                snap = self.board_snapshot
                self.log_drawer.update_diagnostics(metrics, build_side_by_side_ascii(self.last_obs_state, snap, self.flipped), snap.fen(), self._format_live_pgn(snap))

        if os.name == "nt":
            alt = bool(ctypes.windll.user32.GetAsyncKeyState(0x12) & 0x8000)
            vk_map = {
                0x31: self.trigger_toggle_autoplay,
                0x32: lambda: self.log("HOTKEY", f"Alt+2 -> {'KHÓA' if self.frame.toggle_lock_mode() else 'MỞ'}"),
                0x33: self._on_click_start_or_sync,
                0x34: lambda: setattr(self.frame.canvas, "show_arrows", not self.frame.canvas.show_arrows) or self.frame.canvas.update(),
                0x35: self._on_click_start_or_sync,
            }
            for vk, fn in vk_map.items():
                pressed = alt and bool(ctypes.windll.user32.GetAsyncKeyState(vk) & 0x8000)
                if pressed and not self.hotkey_state.get(vk, False) and getattr(self, "is_on_chess_site", False):
                    fn()
                self.hotkey_state[vk] = pressed

    def _trip_safety_lock(self, reason: str):
        """[SAFETY LOCK 2/3/4] Ngat Auto ngay lap tuc (<10ms) va hien canh bao vang tren HUD."""
        was_on = self.auto_play
        self.auto_play = False
        self.last_auto_fen = ""
        self.safety_paused_reason = str(reason or "safety_trip")
        self.analysis_version += 1
        short_lbl = {
            "panic_hotkey_ESC": "PAUSED (ESC)",
            "panic_hotkey_F12": "PAUSED (F12)",
            "panic_failsafe_corner_0_0": "PAUSED (0,0)",
            "human_touch_interrupt_25px": "PAUSED (Chuột >25px)",
        }.get(self.safety_paused_reason, f"PAUSED ({self.safety_paused_reason[:18]})")
        if was_on or reason:
            self.log("SAFETY-LOCK", f"⚠️ Ngắt khẩn cấp -> Auto OFF [{self.safety_paused_reason}]")
            self.signals.update_ui.emit({
                "auto_play": False,
                "safety_alert": short_lbl,
                "status_text": f"⚠️ {short_lbl} — Đã tự ngắt Auto-Click an toàn!",
            })

    def on_player_reaction(self, action: str):
        """[SOUL Cute Brutal Gambit Girl] Xu ly 3 nut: pat / tease / offer_draw."""
        try:
            eval_white = float(getattr(self.frame, "eval_score", 0.0) or 0.0)
            my_color = chess.BLACK if self.flipped else chess.WHITE
            move_num = int(getattr(self.board, "fullmove_number", 12) or 12)
            res = self.analyzer.human_logic.handle_player_reaction(
                action, eval_white=eval_white, my_color=my_color, move_num=move_num
            )
            soul = self.analyzer.human_logic.soul
            lang_now = (
                _shiro_nim.normalize_chat_language(getattr(self, "chat_language", "en"))
                if _shiro_nim is not None
                else ("vi" if str(getattr(self, "chat_language", "en")).strip().lower() == "vi" else "en")
            )
            if lang_now == "en" and _shiro_nim is not None:
                act_low = str(action or "").strip().lower()
                if act_low == "pat":
                    ev_key = "pat"
                elif act_low == "tease":
                    ev_key = "yandere_tilt" if soul.tilt >= 6.5 else "tease"
                elif act_low == "offer_draw":
                    ev_key = "draw"
                else:
                    ev_key = "tease"
                bark = _shiro_nim.build_offline_shiro_reply(
                    tilt=soul.tilt,
                    confidence=soul.confidence,
                    fatigue=soul.fatigue,
                    event_key=ev_key,
                    chat_language="en",
                )
                mood_lbl = soul.mood_label_en() if hasattr(soul, "mood_label_en") else "🌸 Sweet Gambit Hunter"
            else:
                bark = str(res.get("bark_text", "") or "")
                mood_lbl = soul.mood_label_vi()
            self.log("SOUL", f"Tương tác [{action}] · {mood_lbl} | {bark}")
            try:
                _act_l = str(action or "").strip().lower()
                if _act_l in ("pat", "tease"):
                    ADAPTIVE_MEM.apply_relationship_interaction("local_player", _act_l)
            except Exception:
                pass
            payload = {"refresh_memory": True, "shiro_mood": mood_lbl}
            if bark:
                payload["bark_text"] = bark
                meta_lbl = f"Action ({action})" if lang_now == "en" else f"Tương tác ({action})"
                payload["shiro_msg"] = {"role": "assistant", "text": bark, "meta": meta_lbl}
            else:
                payload["status_text"] = (
                    f"{mood_lbl} · Tilt {res['mood']['tilt']:.1f} | Conf {res['mood']['confidence']:.1f}"
                    if lang_now == "en"
                    else f"{mood_lbl} · Cay cú {res['mood']['tilt']:.1f} | Tự tin {res['mood']['confidence']:.1f}"
                )
            if getattr(self.analyzer.human_logic, "neural", None) is not None:
                try:
                    ADAPTIVE_MEM.save_neural_state(self.analyzer.human_logic.neural.to_dict())
                except Exception:
                    pass
            self.signals.update_ui.emit(payload)
        except Exception as e:
            self.log("SOUL", f"Lỗi xử lý tương tác: {e}")

    def on_toggle_ai_chat(self):
        self.ai_chat_enabled = not bool(getattr(self, "ai_chat_enabled", True))
        save_config({"ai_chat_enabled": self.ai_chat_enabled})
        st = "BẬT (Trực tuyến)" if self.ai_chat_enabled else "TẮT (Offline)"
        self.log("AI-CHAT", f"Chế độ thoại Shiro: {st}")
        self.signals.update_ui.emit({"ai_chat_enabled": self.ai_chat_enabled, "status_text": f"☁️ AI Chat: {st}"})

    def on_toggle_chat_lang(self):
        cur = str(getattr(self, "chat_language", "en") or "en").strip().lower()
        self.chat_language = "vi" if cur == "en" else "en"
        save_config({"chat_language": self.chat_language})
        lbl = "EN (English VTuber)" if self.chat_language == "en" else "VI (Tiếng Việt)"
        self.log("AI-CHAT", f"Shiro chat_language -> {lbl}")
        self.signals.update_ui.emit({"chat_language": self.chat_language, "status_text": f"🌐 Chat: {lbl}"})

    def _lichess_make_move_decision(self, ctx: dict):
        """
        Full pipeline for Lichess Bot API Gate:
        Maia3-79M + Stockfish -> memory.db (opponent_username) -> 24 Neurons & 4 Masks -> Short-Horizon Plan.
        """
        board = ctx.get("board")
        secs_left = float(ctx.get("secs_left", 180.0) or 180.0)
        opp_name = str(ctx.get("opponent_username") or "").strip()
        is_first_move = bool(ctx.get("is_first_move", False))
        if board is None or _lichess_gate is None:
            return _lichess_gate.ShiroGateDecision(uci="") if _lichess_gate is not None else None

        best_uci = ""
        fallback_ucis: list[str] = []
        eval_cp = 0.0
        move_badge = ""
        comment = ""
        bubble_text = ""
        planned_wait = 0.0
        offer_draw = False
        facet_now = "TRICKSTER"
        plan_status_now = "NONE"
        neural_ro = None

        _t_engine_start = time.monotonic()
        try:
            # Run Stockfish + Maia3-79M analyzer pipeline (real method: analyzer.analyze)
            _w_ms = ctx.get("wtime_ms")
            _b_ms = ctx.get("btime_ms")
            _is_untimed = ctx.get("secs_left") is None or (secs_left <= 0.0 and not (_w_ms or _b_ms))
            if _is_untimed:
                secs_left = 180.0
            _tot_s = max(secs_left, float(_w_ms or _b_ms or 180000) / 1000.0) if (_w_ms or _b_ms) else 180.0
            res = self.analyzer.analyze(
                board,
                human_mode=1,
                secs_left=secs_left,
                match_total_secs=_tot_s,
            )
            if res is not None:
                bm = getattr(res, "best_move", None)
                if bm is not None:
                    best_uci = bm.uci()
                if getattr(res, "eval_score", None) is not None:
                    eval_cp = float(res.eval_score)
                pvs = getattr(res, "candidates", None) or getattr(res, "top_moves", None) or []
                for cand in pvs:
                    mv_c = getattr(cand, "move", None)
                    cu = mv_c.uci() if mv_c is not None else getattr(cand, "uci", None)
                    if callable(cu):
                        cu = cu()
                    if cu and str(cu) != best_uci:
                        fallback_ucis.append(str(cu))
        except Exception:
            best_uci = ""

        # Anti-AFK legality repair & backup candidate pool
        best_uci, _ = _lichess_gate.ensure_legal_move_uci(board, best_uci, fallback_ucis=fallback_ucis)
        if not best_uci:
            return _lichess_gate.ShiroGateDecision(uci="")

        # Feed opponent profile & 24-Neuron Core & 4 Masks & Short-Horizon Plan
        try:
            hl = self.analyzer.human_logic
            if hasattr(hl, "neural"):
                try:
                    neural_ro = hl.neural.get_readout() or {}
                    self._lichess_live_neural_readout = neural_ro
                except Exception:
                    neural_ro = None
            if opp_name:
                try:
                    self.log("LICHESS-GATE", f"Turn vs @{opp_name} · {secs_left:.1f}s -> {best_uci} (eval {eval_cp:+.2f})")
                except Exception:
                    pass
                # Record opponent weakness profile reference in memory.db
                try:
                    if hasattr(ADAPTIVE_MEM, "record_opponent_weakness"):
                        ADAPTIVE_MEM.record_opponent_weakness(opp_name, motif="opening", cp_loss=0.0)
                except Exception:
                    pass

            if _shiro_fp is not None and getattr(self, "facet_controller", None) is not None:
                nr = neural_ro or {}
                _pieces_left = sum(
                    1 for sq in chess.SQUARES
                    if (pt := board.piece_type_at(sq)) and pt not in (chess.PAWN, chess.KING)
                )
                f_state = self.facet_controller.update(
                    dopamine=float(nr.get("dopamine", 0.5)),
                    cortisol=float(nr.get("cortisol", 0.2)),
                    adrenaline=float(nr.get("adrenaline", 0.3)),
                    yandere_spike=bool(nr.get("yandere_spike", False)),
                    yandere_refractory=bool(nr.get("yandere_refractory", False)),
                    plan_status=plan_status_now,
                    is_endgame=(_pieces_left <= 6),
                    eval_abs=abs(eval_cp),
                )
                facet_now = str(f_state.get("facet", "TRICKSTER"))
                self.signals.update_ui.emit({"shiro_facet": (str(f_state.get("badge_label", facet_now)), facet_now)})
                mv_obj = chess.Move.from_uci(best_uci)
                if mv_obj in board.legal_moves:
                    hist_uci = [mv.uci() for mv in board.move_stack]
                    self.active_plan = _shiro_fp.build_greedy_short_plan(
                        board, mv_obj, max_ply=_shiro_fp.MAX_PLAN_PLY, current_eval=eval_cp, move_history_uci=hist_uci
                    )
                    plan_status_now = "SNAP"

            # Move badge indicator for Live Spectator Mirror
            try:
                mv_obj = chess.Move.from_uci(best_uci)
                if board.gives_check(mv_obj):
                    move_badge = "!"
                elif board.is_capture(mv_obj):
                    move_badge = "!!" if abs(eval_cp) >= 2.5 else "!"
            except Exception:
                move_badge = ""

            _elapsed_engine_ms = max(0.0, (time.monotonic() - _t_engine_start) * 1000.0)
            _inc_ms_raw = ctx.get("increment_ms")
            _inc_ms = 2000.0 if _inc_ms_raw is None else max(0.0, float(_inc_ms_raw))
            _rem_ms = max(0.0, secs_left * 1000.0)
            _ply_now = len(board.move_stack)
            _phase_now = "opening" if _ply_now <= 14 else ("middlegame" if _ply_now <= 38 else "endgame")
            _clk_fn = getattr(hl, "compute_human_think_clock_v46", None)
            if _clk_fn is None:
                import human_logic as _hl_mod
                _clk_fn = getattr(_hl_mod, "compute_human_think_clock_v46", None)
            if _clk_fn is not None:
                _mv_chk = chess.Move.from_uci(best_uci)
                _last_mv = board.move_stack[-1] if board.move_stack else None
                _is_recap = bool(_last_mv is not None and board.is_capture(_mv_chk) and _mv_chk.to_square == _last_mv.to_square)
                _clk_res = _clk_fn(
                    fen=board.fen(),
                    ply=_ply_now,
                    remaining_ms=_rem_ms,
                    increment_ms=_inc_ms,
                    legal_move_count=board.legal_moves.count(),
                    in_gambit_book=(_ply_now <= 10),
                    is_obvious_recapture=_is_recap,
                    top1_prob=0.85 if _is_recap else 0.45,
                    phase=_phase_now,
                    facet=facet_now,
                    tilt=float(getattr(getattr(hl, "soul", None), "tilt", 0.0)),
                    fatigue=float(getattr(getattr(hl, "soul", None), "fatigue", 0.0)),
                )
                planned_wait = max(0.0, (float(_clk_res.get("think_time_ms", 2500)) - _elapsed_engine_ms) / 1000.0)
            elif not is_first_move and secs_left >= 25.0:
                planned_wait = max(0.0, (2800.0 - _elapsed_engine_ms) / 1000.0)
            if secs_left >= 20.0 and _shiro_nim is not None and getattr(hl, "soul", None) is not None:
                comment = _shiro_nim.build_offline_shiro_reply(
                    is_move_context=True,
                    facet=facet_now,
                    plan_status=plan_status_now,
                    tilt=hl.soul.tilt,
                    confidence=hl.soul.confidence,
                    fatigue=hl.soul.fatigue,
                    chat_language=getattr(self, "chat_language", "en"),
                )
                bubble_text = comment
            if facet_now == "SLEEPY_DEREDERE" and ctx.get("draw_offered"):
                offer_draw = True
        except Exception:
            pass

        return _lichess_gate.ShiroGateDecision(
            uci=best_uci,
            comment=comment,
            planned_wait_s=planned_wait,
            offer_draw=offer_draw,
            facet=facet_now,
            plan_status=plan_status_now,
            bubble_text=bubble_text or comment,
            move_badge=move_badge,
            neural_readout=neural_ro,
            fallback_ucis=fallback_ucis,
        )

    def _lichess_make_chat_reply(self, ctx: dict) -> str:
        msg = str(ctx.get("user_message") or "").strip()
        if not msg:
            return ""
        fallback = (
            _shiro_nim.build_offline_shiro_reply(
                user_message=msg,
                chat_language=getattr(self, "chat_language", "en"),
            )
            if _shiro_nim is not None
            else "Gotcha! Watch my next move~"
        )
        try:
            return self._run_shiro_talk_stream(
                event_desc=f"Lichess chat from @{ctx.get('opponent_username', 'opponent')}",
                decided_move_desc="",
                user_message=msg,
                offline_fallback=fallback,
                secs_left=60.0,
            )
        except Exception:
            return fallback

    def on_toggle_lichess_matchmaking(self):
        self.lichess_auto_matchmaking = not bool(getattr(self, "lichess_auto_matchmaking", False))
        save_config({"lichess_auto_matchmaking": self.lichess_auto_matchmaking})
        if self._lichess_gate is not None:
            self._lichess_gate.set_auto_matchmaking(self.lichess_auto_matchmaking)
        if hasattr(self.log_drawer, "btn_lichess_auto_match"):
            on = self.lichess_auto_matchmaking
            self.log_drawer.btn_lichess_auto_match.setText("🎯 Auto-Match: ON" if on else "🎯 Auto-Match: OFF")
        state_lbl = "ON (BOT only)" if self.lichess_auto_matchmaking else "OFF"
        self.log("LICHESS-MATCH", f"Auto-Matchmaking -> {state_lbl} ({getattr(self, 'lichess_time_control', '3+2')})")

    def on_select_lichess_time_control(self, label: str):
        tc = str(label or "3+2").strip()
        if tc not in ("3+2", "5+3"):
            tc = "3+2"
        self.lichess_time_control = tc
        save_config({"lichess_time_control": tc})
        if self._lichess_gate is not None:
            self._lichess_gate.set_time_control(tc)
        self.log("LICHESS-MATCH", f"Time control -> {tc}")

    def on_challenge_lichess_user(self, username: str):
        if _lichess_gate is None:
            return
        clean = _lichess_gate.validate_lichess_username(username)
        if not clean:
            self.signals.update_ui.emit({"status_text": "⚠️ Username Lichess không hợp lệ"})
            return
        if self._lichess_gate is None or not self.lichess_gate_enabled:
            self.signals.update_ui.emit({"status_text": "⚠️ Hãy bật Lichess Bot Gate trước khi thách đấu"})
            return
        res = self._lichess_gate.challenge_player(clean, is_auto=False)
        if res.get("ok"):
            self.log("LICHESS-MATCH", f"Đã gửi lời thách đấu tới {clean} ({getattr(self, 'lichess_time_control', '3+2')})")
            self.signals.update_ui.emit({"status_text": f"⚔️ Đang thách đấu {clean}..."})
        else:
            err = str(res.get("error") or "failed")
            self.log("LICHESS-MATCH", f"Thách đấu {clean} thất bại: {err}")
            self.signals.update_ui.emit({"status_text": f"⚠️ Thách đấu {clean} lỗi: {err}"})

    def on_toggle_lichess_gate(self):
        if _lichess_gate is None:
            self.signals.update_ui.emit({
                "lichess_gate_state": {"enabled": False, "status_text": "Thiếu shiro_lichess_gate.py", "opponent_username": ""},
            })
            return
        if self.lichess_gate_enabled:
            if self._lichess_gate is not None:
                self._lichess_gate.stop()
                self._lichess_gate = None
            self.lichess_gate_enabled = False
            self._lichess_live_neural_readout = None
            self.log("LICHESS-GATE", "Đã TẮT Lichess Bot Gate.")
            self.signals.update_ui.emit({
                "lichess_gate_state": {"enabled": False, "status_text": "OFF · Auto-Click độc lập", "opponent_username": ""},
                "status_text": "♞ Lichess Bot Gate: OFF",
            })
            return

        cfg = load_config()
        token = _lichess_gate.resolve_lichess_token(cfg)
        if not token:
            self.log("LICHESS-GATE", "Thiếu LICHESS_BOT_TOKEN trong biến môi trường hoặc chess_overlay_config.json.")
            self.signals.update_ui.emit({
                "lichess_gate_state": {"enabled": False, "status_text": "Thiếu LICHESS_BOT_TOKEN", "opponent_username": ""},
                "status_text": "♞ Lichess Gate: Cần LICHESS_BOT_TOKEN",
            })
            return

        # Strict interlock: screen Auto-Click MUST stay OFF while running via Lichess API Gate
        self.auto_play = False
        self.lichess_gate_enabled = True
        def _on_lichess_status(snap):
            if isinstance(snap, dict) and snap.get("daily_limit_hit"):
                self.lichess_auto_matchmaking = False
                save_config({"lichess_auto_matchmaking": False})
            self.signals.update_ui.emit({"lichess_gate_state": snap})

        def _on_lichess_log(msg: str):
            self.log("LICHESS-MATCH", msg)
            self.signals.update_ui.emit({"status_text": msg})

        self._lichess_gate = _lichess_gate.ShiroLichessGate(
            token=token,
            chat_language=getattr(self, "chat_language", "en"),
            auto_matchmaking=bool(getattr(self, "lichess_auto_matchmaking", False)),
            time_control=str(getattr(self, "lichess_time_control", "3+2")),
            move_callback=self._lichess_make_move_decision,
            chat_callback=self._lichess_make_chat_reply,
            status_callback=_on_lichess_status,
            mirror_callback=lambda snap: self.signals.update_ui.emit({"lichess_mirror": snap}),
            log_callback=_on_lichess_log,
        )
        ok = self._lichess_gate.start()
        if not ok:
            self.lichess_gate_enabled = False
            return
        self.log("LICHESS-GATE", "Đã BẬT Lichess Bot Gate (ND-JSON + 4 Chốt Chống AFK). Auto-Click màn hình đã khóa OFF.")
        self.signals.update_ui.emit({
            "auto_play": False,
            "lichess_gate_state": {"enabled": True, "status_text": "Connecting...", "opponent_username": ""},
            "status_text": "♞ Lichess Bot Gate: ON (Auto-Click LOCKED OFF)",
        })

    def _run_shiro_talk_stream(
        self,
        *,
        event_desc: str,
        decided_move_desc: str,
        user_message: str,
        offline_fallback: str,
        secs_left: float,
        abort_check=None,
        timeout_override: float = 0.0,
        retries: int = 0,
        event_flag: str = "",
        maia_trap_prob: float = 0.0,
        eval_drop: float = 0.0,
        memory_tier: str = "NONE",
        memory_retention: float = 0.0,
        memory_motif_label: str = "",
        king_zone_summary: str = "",
        board_fact: str = "",
        milestone_tag: str = "",
        neural_tag: str = "",
        facet: str = "TRICKSTER",
        if_line: str = "",
        plan_status: str = "NONE",
        player_trigger_tag: str = "",
    ) -> str:
        """Goi Qwen4-35B-A3B stream tung chu vao o chat rieng Shiro (co Cognitive Streamer grounding + fallback Offline v4.1)."""
        if _shiro_nim is None or not getattr(self, "ai_chat_enabled", True):
            return offline_fallback
        cfg = load_config()
        api_key = _shiro_nim.resolve_nvidia_api_key(cfg)
        lang_now = _shiro_nim.normalize_chat_language(getattr(self, "chat_language", cfg.get("chat_language", "en")))
        soul = self.analyzer.human_logic.soul
        mood_lbl = (
            (soul.mood_label_en() if hasattr(soul, "mood_label_en") else "🌸 Sweet Gambit Hunter")
            if lang_now == "en"
            else soul.mood_label_vi()
        )
        if not neural_tag and hasattr(self.analyzer.human_logic, "neural"):
            try:
                nr = self.analyzer.human_logic.neural.get_readout()
                neural_tag = str(nr.get("neural_tag_en" if lang_now == "en" else "neural_tag_vi", "") or "")
            except Exception:
                neural_tag = ""
        eval_w = float(getattr(self.frame, "eval_score", 0.0) or 0.0)
        msg_id = f"shiro-{int(time.time() * 1000)}-{random.randint(100, 999)}"
        dyn_temp = float(getattr(_shiro_nim, "TEMPERATURE", 0.78))
        bond_memory_line = ""
        try:
            _opp_id = str(getattr(self, "_active_opponent_id", "") or "local_player")
            _cur_gk = str(getattr(self, "_bond_game_key", "") or f"g-{ADAPTIVE_MEM.get_total_games_count()}")
            _recalled_set = getattr(self, "_recalled_mem_ids_in_game", None)
            if not isinstance(_recalled_set, set):
                _recalled_set = set()
                self._recalled_mem_ids_in_game = _recalled_set
            _rel_now = ADAPTIVE_MEM.get_relationship(_opp_id)
            _mem_now = ADAPTIVE_MEM.get_relevant_episodic_memory(
                opponent_id=_opp_id,
                opening_tag=str(getattr(self, "_active_opening_tag", "") or ""),
                game_key=_cur_gk,
                exclude_ids=_recalled_set,
            )
            if _shiro_fp is not None:
                bond_memory_line = _shiro_fp.format_bond_memory_block(_rel_now, _mem_now)
            if _mem_now and _mem_now.get("id"):
                _mid = int(_mem_now["id"])
                _recalled_set.add(_mid)
                ADAPTIVE_MEM.mark_memory_recalled(_mid, game_key=_cur_gk)
        except Exception:
            bond_memory_line = ""
        _comm_tier = "CASUAL_PRO"
        if str(event_flag or "").strip() == "SWEET_TRAP" or abs(float(eval_drop or 0.0)) >= 3.0 or str(facet or "").upper() == "YANDERE_BERSERK":
            _comm_tier = "OVERDRIVE_HYPE"
        elif abs(float(eval_drop or 0.0)) >= 1.2 or bool(player_trigger_tag) or memory_tier != "NONE" or plan_status in ("DISRUPTED", "OPPORTUNITY_OVERRIDE"):
            _comm_tier = "SPICY_REACT"
        _angle_now = _shiro_nim.pick_next_dialogue_angle(lang=lang_now) if hasattr(_shiro_nim, "pick_next_dialogue_angle") else ""
        payload = _shiro_nim.build_shiro_payload(
            tilt=soul.tilt,
            confidence=soul.confidence,
            fatigue=soul.fatigue,
            mood_label=mood_lbl,
            event_desc=event_desc,
            event_flag=event_flag,
            maia_trap_prob=maia_trap_prob,
            eval_drop=eval_drop,
            memory_tier=memory_tier,
            memory_retention=memory_retention,
            memory_motif_label=memory_motif_label,
            king_zone_summary=king_zone_summary,
            board_fact=board_fact,
            milestone_tag=milestone_tag,
            neural_tag=neural_tag,
            decided_move_desc=decided_move_desc,
            user_message=user_message,
            eval_text=f"{eval_w:+.2f}",
            facet=facet,
            if_line=if_line,
            plan_status=plan_status,
            player_trigger_tag=player_trigger_tag,
            bond_memory_line=bond_memory_line,
            recent_history=list(getattr(self, "_shiro_chat_history", ())),
            chat_language=lang_now,
            stream=True,
            temperature=max(dyn_temp, 0.86),
            style_angle=_angle_now,
            commentary_tier=_comm_tier,
            use_few_shot_v47=True,
        )
        if self.shiro_quota is not None:
            self.shiro_quota.record()
        self.signals.update_ui.emit({
            "shiro_mood": mood_lbl,
            "shiro_status": ("⏳ Đang nghĩ...", "busy"),
        })
        eff_timeout = float(timeout_override) if timeout_override > 0 else float(_shiro_nim.HARD_TIMEOUT_SEC)
        res = _shiro_nim.stream_shiro_thought(
            api_key=api_key,
            payload=payload,
            timeout_sec=eff_timeout,
            abort_check=abort_check,
            offline_fallback_text=offline_fallback,
            retries=retries,
            config=cfg,
            facet=facet,
            log_fn=lambda msg: self.log("SHIRO-NIM", msg),
            on_delta=lambda _d, full_txt, mid=msg_id: self.signals.update_ui.emit({
                "bark_text": full_txt,
                "shiro_msg": {"role": "assistant", "text": full_txt, "meta": "đang gõ...", "id": mid},
            }),
        )
        active_model = str(res.get("active_model") or res.get("model") or _shiro_nim.SHIRO_MODEL)
        reply_txt = str(res.get("text") or offline_fallback).strip()
        used_llm = bool(res.get("used_llm"))
        elapsed = float(res.get("elapsed_sec", 0.0) or 0.0)
        # Anti-repeat guard: swap near-duplicate local LLM phrasing with a fresh v4.7 bank line
        if used_llm and hasattr(_shiro_nim, "is_near_duplicate_reply") and _shiro_nim.is_near_duplicate_reply(reply_txt, getattr(self, "_shiro_chat_history", ())):
            _alt_fb = str(offline_fallback or "").strip()
            if _alt_fb and (not _shiro_nim.is_near_duplicate_reply(_alt_fb, getattr(self, "_shiro_chat_history", ()))):
                self.log("AI-CHAT", f"Anti-repeat swap (local repeated): '{reply_txt[:42]}' -> fresh line")
                reply_txt = _alt_fb
            else:
                try:
                    _cd_mod = getattr(_shiro_nim, "_shiro_cd", None)
                    if _cd_mod is not None and hasattr(_cd_mod, "pick_bank_line"):
                        _fresh = _cd_mod.pick_bank_line(lang=lang_now, tier=_comm_tier, facet=facet)
                        if _fresh:
                            self.log("AI-CHAT", f"Anti-repeat swap (bank): '{reply_txt[:42]}' -> fresh line")
                            reply_txt = str(_fresh)
                except Exception:
                    pass
        # Safety net: neu mode EN ma model van lo tra tieng Viet -> fallback sang cau tieng Anh chuan
        if lang_now == "en" and used_llm and _shiro_nim.contains_vietnamese_text(reply_txt):
            self.log("AI-CHAT", f"Filtered Vietnamese drift in EN mode -> using EN fallback")
            if offline_fallback and not _shiro_nim.contains_vietnamese_text(offline_fallback):
                reply_txt = offline_fallback
            else:
                reply_txt = _shiro_nim.build_offline_shiro_reply(
                    user_message=user_message,
                    tilt=soul.tilt,
                    confidence=soul.confidence,
                    fatigue=soul.fatigue,
                    is_move_context=bool(decided_move_desc),
                    event_flag=event_flag,
                    memory_tier=memory_tier,
                    memory_motif_label=memory_motif_label,
                    milestone_tag=milestone_tag,
                    neural_tag=neural_tag,
                    chat_language="en",
                )
            used_llm = False
            res["fallback_reason"] = "en_lang_guard"
        if used_llm:
            if self.shiro_quota is not None:
                self.shiro_quota.record_success()
            trunc_tag = " (cắt ngắn)" if res.get("fallback_reason") == "truncated_timeout" else ""
            if reply_txt:
                self.signals.update_ui.emit({
                    "bark_text": reply_txt,
                    "shiro_msg": {"role": "assistant", "text": reply_txt, "meta": f"{elapsed:.1f}s{trunc_tag}", "id": msg_id},
                    "shiro_status": (f"● Local · {elapsed:.1f}s", "ok"),
                })
                if hasattr(self, "_shiro_chat_history"):
                    if user_message.strip():
                        self._shiro_chat_history.append({"role": "user", "content": user_message.strip()[:180]})
                    self._shiro_chat_history.append({"role": "assistant", "content": reply_txt[:180]})
            self.log("AI-CHAT", f"Shiro active_model={active_model} ({elapsed:.2f}s{trunc_tag}): {reply_txt}")
        else:
            rsn = str(res.get("fallback_reason", "local"))
            tripped_cd = False
            if self.shiro_quota is not None and rsn.startswith("net_err:"):
                tripped_cd = self.shiro_quota.record_failure()
            st_lbl = f"⏸ Cooldown {int(_shiro_nim.FAILURE_COOLDOWN_SEC)}s" if tripped_cd else f"💤 Fallback ({rsn[:14]})"
            if reply_txt:
                self.signals.update_ui.emit({
                    "bark_text": reply_txt,
                    "shiro_msg": {"role": "assistant", "text": reply_txt, "meta": f"Offline · {rsn}", "id": msg_id},
                    "shiro_status": (st_lbl, "warn"),
                })
                if hasattr(self, "_shiro_chat_history"):
                    if user_message.strip():
                        self._shiro_chat_history.append({"role": "user", "content": user_message.strip()[:180]})
                    self._shiro_chat_history.append({"role": "assistant", "content": reply_txt[:180]})
                self.log("AI-CHAT", f"Fallback Offline ({rsn}, active_model={active_model}): {reply_txt}")
            else:
                self.signals.update_ui.emit({"shiro_status": (st_lbl, "warn")})
                if tripped_cd:
                    self.log("AI-CHAT", f"Kết nối chậm ({rsn}) -> tạm nghỉ bình luận tự động {int(_shiro_nim.FAILURE_COOLDOWN_SEC)}s (chat tay vẫn gọi ngay).")
        return reply_txt

    def on_user_chat_send(self, message: str):
        """[2-WAY CHAT] Nguoi choi nhan tin trong o chat rieng -> uu tien 100% phan hoi Qwen4 (timeout 9s + 1 retry)."""
        msg = str(message or "").strip()[:240]
        if not msg:
            return
        self.signals.update_ui.emit({"shiro_msg": {"role": "user", "text": msg, "meta": ""}})
        self.log("YOU", msg)
        secs_left = float(getattr(self, "virtual_secs_left", 180.0) or 180.0)
        soul = self.analyzer.human_logic.soul
        lang_now = str(getattr(self, "chat_language", "en") or "en")
        if _shiro_nim is not None and _shiro_nim.normalize_chat_language(lang_now) == "en":
            offline_reply = _shiro_nim.build_offline_shiro_reply(
                user_message=msg,
                tilt=soul.tilt,
                confidence=soul.confidence,
                fatigue=soul.fatigue,
                chat_language="en",
            )
        else:
            offline_reply, _ = soul.pick_bark("pat_reply" if any(k in msg.lower() for k in ("khen", "giỏi", "gioi", "ngoan", "thương", "thuong")) else "teased_reply", secs_left=secs_left, force=True)

        def _chat_worker(user_msg=msg, fb=offline_reply, sl=secs_left, lang_c=lang_now):
            cfg = load_config()
            api_key = _shiro_nim.resolve_nvidia_api_key(cfg) if _shiro_nim is not None else ""
            ok_llm = False
            if _shiro_nim is not None:
                ok_llm, _rsn = _shiro_nim.should_invoke_shiro_llm(
                    ai_chat_enabled=bool(getattr(self, "ai_chat_enabled", True)),
                    has_api_key=bool(api_key),
                    secs_left=sl,
                    is_user_chat=True,
                    quota_guard=self.shiro_quota,
                )
            if ok_llm:
                is_en_c = _shiro_nim.normalize_chat_language(lang_c) == "en"
                ev_txt = (
                    "Player sent a chat message mid-game"
                    if is_en_c
                    else "Anh vừa chủ động trò chuyện với em trong lúc chơi cờ"
                )
                self._run_shiro_talk_stream(
                    event_desc=ev_txt,
                    decided_move_desc="",
                    user_message=user_msg,
                    offline_fallback=fb,
                    secs_left=sl,
                    timeout_override=_shiro_nim.USER_CHAT_TIMEOUT_SEC,
                    retries=1,
                )
            else:
                self.signals.update_ui.emit({
                    "bark_text": fb,
                    "shiro_msg": {"role": "assistant", "text": fb, "meta": "Offline"},
                })

        threading.Thread(target=_chat_worker, daemon=True).start()

    def _verify_live_vision_before_click(self, roi_now: dict) -> tuple[bool, int, str]:
        """[SAFETY LOCK 4B] Chup nhanh khung hinh ngay truoc click va doi chieu voi self.board."""
        if _phantom_bridge is None or not roi_now or roi_now.get("width", 0) < 120:
            return False, 64, "roi_invalid"
        try:
            with mss.mss() as sct_v:
                img_v = cv2.cvtColor(np.array(sct_v.grab(roi_now)), cv2.COLOR_BGRA2BGR)
            obs_v = self.vision.observe(img_v, self.flipped)
            if obs_v is None:
                return False, 64, "board_obscured"
            with self.board_lock:
                brd_snap = self.board.copy(stack=False)
            # So sanh bitboard mau trang/den voi board noi bo (lech > 4 o -> chan click)
            obs_cells = []
            for r in range(7, -1, -1):
                for f in range(8):
                    sq = r * 8 + f
                    if (obs_v.white_bb >> sq) & 1:
                        obs_cells.append("W")
                    elif (obs_v.black_bb >> sq) & 1:
                        obs_cells.append("B")
                    else:
                        obs_cells.append(".")
            brd_cells = []
            for r in range(7, -1, -1):
                for f in range(8):
                    pc = brd_snap.piece_at(r * 8 + f)
                    if pc is None:
                        brd_cells.append(".")
                    else:
                        brd_cells.append("W" if pc.color == chess.WHITE else "B")
            return _phantom_bridge.verify_vision_sanity(obs_cells, brd_cells, max_mismatch=4)
        except Exception as e:
            return False, 64, f"vision_err:{e}"

    def trigger_toggle_autoplay(self):
        if (not self.auto_play) and getattr(self, "lichess_gate_enabled", False):
            self.auto_play = False
            self.log("SAFETY", "Khóa an toàn: Không thể bật Auto-Click màn hình khi Lichess Bot Gate đang ON.")
            self.signals.update_ui.emit({
                "auto_play": False,
                "safety_alert": "Lichess Gate ON → Auto-Click LOCKED OFF",
                "status_text": "🛡️ Đang chạy Lichess Bot Gate — Auto-Click bị khóa OFF!",
            })
            return
        self.auto_play = not self.auto_play
        self.last_auto_fen = ""
        if self.auto_play:
            self.safety_paused_reason = ""
            if self.panic_monitor is not None:
                self.panic_monitor.clear_panic()
        st = "BẬT (Tự động đi quân như người thật)" if self.auto_play else "TẮT"
        self.log("AUTO-PLAY", f"Giả lập Tự đánh: {st}")
        self.signals.update_ui.emit({"auto_play": self.auto_play, "safety_alert": "", "status_text": f"Giả lập Tự đánh: {st}"})
        if self.auto_play and self.vision.is_calibrated and not self.game_finished_reported:
            self.request_analysis(self.board_snapshot.copy())

    def _sync_clock_immediate(self, sct, roi: dict, is_new_game: bool = False):
        if is_new_game:
            self._ocr_buf.clear()
            self.virtual_secs_left = self.match_total_secs
        ocr_s = self.vision.read_clock_seconds(sct, roi)
        if ocr_s is not None and ocr_s >= 5.0:
            self._ocr_buf.append(ocr_s)
            med_s = float(np.median(self._ocr_buf))
            if self.tc_presets[self.tc_idx] is None:
                if med_s > 320:
                    self.match_total_secs = 600.0
                elif med_s > 190:
                    self.match_total_secs = 300.0
                elif med_s > 68:
                    self.match_total_secs = 180.0
                elif is_new_game and 40.0 <= med_s <= 65.0:
                    self.match_total_secs = 60.0
                self.signals.update_ui.emit({"tc_label": f"⏱ Auto ({int(self.match_total_secs // 60)}p)"})
            if is_new_game or abs(med_s - self.virtual_secs_left) <= 45.0 or len(self._ocr_buf) >= 2:
                self.virtual_secs_left = med_s

    def on_select_tc_idx(self, idx: int):
        if 0 <= idx < len(self.tc_presets):
            self.tc_idx = idx
            tc_val = self.tc_presets[idx]
            if tc_val is None:
                lbl = "⏱ Auto"
                msg = "Chế độ thời gian: Tự động nhận diện qua Camera OCR"
                self.signals.update_ui.emit({"tc_label": lbl, "status_text": msg})
            else:
                self.match_total_secs = tc_val
                if self.virtual_secs_left > tc_val or self.board.fullmove_number <= 3:
                    self.virtual_secs_left = tc_val
                msg = f"Đã khóa chế độ thời gian: {int(tc_val//60)} phút"
                self.signals.update_ui.emit({"status_text": msg})
            self.log("CLOCK", msg)
            if self.vision.is_calibrated:
                self.request_analysis(self.board_snapshot.copy())

    def trigger_toggle_tc(self):
        self.on_select_tc_idx((self.tc_idx + 1) % len(self.tc_presets))

    def on_select_elo_idx(self, idx: int):
        if 0 <= idx < len(ELO_PRESETS):
            self.elo_idx = idx
            mode_val = ELO_PRESETS[idx]
            self.analyzer.set_strength(mode_val)
            if mode_val == "BOT":
                msg = "🤖 Chế độ BOT: Thuần Stockfish + Giả lập nhịp (Tắt Maia3)"
            else:
                prof_n = getattr(getattr(self.analyzer.human_logic, "style_profile", None), "name", "Shiro von Muzio")
                msg = f"🧠 Chế độ Shiro von Muzio: Maia3-79M + {prof_n} (King's/Smith-Morra & Stafford/Budapest)"
            self.log("MODE", msg)
            self.signals.update_ui.emit({"elo_idx": idx, "status_text": msg})
            if self.vision.is_calibrated:
                self.request_analysis(self.board_snapshot.copy())
    def trigger_toggle_elo(self):
        self.on_select_elo_idx((self.elo_idx + 1) % len(ELO_PRESETS))

    def _format_live_pgn(self, board: chess.Board) -> str:
        tmp = board.root()
        san_tokens = []
        for ply_i, mv in enumerate(board.move_stack):
            if mv not in tmp.legal_moves:
                break
            san_s = tmp.san(mv)
            rec = self.move_review_history.get(ply_i + 1)
            sym_s = f"{rec['sym']}" if (rec and rec.get("sym")) else ""
            if tmp.turn == chess.WHITE:
                san_tokens.append(f"{tmp.fullmove_number}. {san_s}{sym_s}")
            else:
                san_tokens.append(f"{san_s}{sym_s}")
            tmp.push(mv)
        return " ".join(san_tokens)

    def _report_game_over_history(self, board: chess.Board, reason_str: str):
        if getattr(self, "game_finished_reported", False):
            return
        self.game_finished_reported = True
        tmp = board.root()
        move_lines = []
        counts = {chess.WHITE: {}, chess.BLACK: {}}
        pair_str = ""
        for ply_i, mv in enumerate(board.move_stack):
            if mv not in tmp.legal_moves:
                break
            san_s = tmp.san(mv)
            c_side = tmp.turn
            rec = self.move_review_history.get(ply_i + 1, {})
            sym = rec.get("sym", "★")
            tag = rec.get("tag", "Tốt")
            counts[c_side][sym] = counts[c_side].get(sym, 0) + 1
            entry = f"{san_s:<7} [{tag if tag.startswith(sym) else f'{sym} {tag}'}]"
            if c_side == chess.WHITE:
                pair_str = f"  {tmp.fullmove_number:>2}. {entry:<24}"
            else:
                move_lines.append(f"{pair_str} | {entry}")
                pair_str = ""
            tmp.push(mv)
        if pair_str:
            move_lines.append(pair_str)

        my_c = chess.BLACK if self.flipped else chess.WHITE
        opp_c = not my_c
        def _fmt_cnt(d):
            return " ".join(f"{k}:{v}" for k, v in d.items() if v > 0) or "Chưa có"

        pgn_text = self._format_live_pgn(board)
        report = [
            "=" * 54,
            f"🏁 TỔNG KẾT VÁN ĐẤU: {reason_str}",
            f"   • Bạn ({'Đen' if self.flipped else 'Trắng'}): {_fmt_cnt(counts[my_c])}",
            f"   • Đối thủ    : {_fmt_cnt(counts[opp_c])}",
            "-" * 54,
            "📜 LỊCH SỬ NƯỚC ĐI CHI TIẾT:",
        ] + (move_lines if move_lines else ["  (Chưa ghi nhận danh sách nước đi)"]) + [
            "-" * 54,
            f"PGN: {pgn_text}",
            "=" * 54,
        ]
        res_code = "1-0" if "1-0" in reason_str else ("0-1" if "0-1" in reason_str else ("1/2-1/2" if "1/2" in reason_str else board.result()))
        my_side_s = "BLACK" if self.flipped else "WHITE"
        # Tinh do chinh xac THAT bang EP-based accuracy (thay vi dem ky hieu gay 100% ao!)
        my_ep_accs = []
        opp_ep_accs = []
        for ply_i in range(len(board.move_stack)):
            rec_m = self.move_review_history.get(ply_i + 1)
            if not rec_m:
                continue
            acc_v = rec_m.get("ep_acc")
            if acc_v is None:
                continue
            c_mv = chess.WHITE if (ply_i % 2 == 0) else chess.BLACK
            if c_mv == my_c:
                my_ep_accs.append(float(acc_v))
            else:
                opp_ep_accs.append(float(acc_v))
        my_good = sum(counts[my_c].get(k, 0) for k in ("!!", "!", "★", "✓", "📖", "👍", "□"))
        my_tot = max(1, sum(counts[my_c].values()))
        opp_good = sum(counts[opp_c].get(k, 0) for k in ("!!", "!", "★", "✓", "📖", "👍", "□"))
        opp_tot = max(1, sum(counts[opp_c].values()))
        my_acc_real = (sum(my_ep_accs) / len(my_ep_accs)) if my_ep_accs else (my_good * 100.0 / my_tot)
        opp_acc_real = (sum(opp_ep_accs) / len(opp_ep_accs)) if opp_ep_accs else (opp_good * 100.0 / opp_tot)
        ADAPTIVE_MEM.record_game_summary(
            my_side_s, res_code, len(board.move_stack),
            my_acc_real, opp_acc_real,
            list(self.game_opening_log.values()), note=reason_str[:40]
        )
        ADAPTIVE_MEM.record_learned_game(board, my_side_s, res_code, my_acc_real, pgn_text)
        # [BRAIN v4.1] Luu toi da 1-2 loi dat gia nhat (ep_loss >= 0.08) + cap nhat phase_feedback
        try:
            cur_gid = ADAPTIVE_MEM.get_total_games_count()
            if getattr(self, "_game_mistake_candidates", None):
                ADAPTIVE_MEM.record_game_mistakes(self._game_mistake_candidates, game_id=cur_gid)
            for ph_k, ph_d in getattr(self, "_game_phase_stats", {}).items():
                ADAPTIVE_MEM.update_phase_feedback(
                    ph_k,
                    ph_d.get("mistakes", 0),
                    ph_d.get("sum_ep_loss", 0.0),
                    moves_in_phase=ph_d.get("plays", 1),
                )
            self._game_mistake_candidates = []
            self._game_phase_stats = {}
            is_win = (res_code == "1-0" and my_side_s == "WHITE") or (res_code == "0-1" and my_side_s == "BLACK")
            is_loss = (res_code == "0-1" and my_side_s == "WHITE") or (res_code == "1-0" and my_side_s == "BLACK")
            outcome_str = "win" if is_win else ("loss" if is_loss else "draw")
            self.analyzer.human_logic.notify_game_finished(outcome_str, my_acc_real, cur_gid)
            if getattr(self.analyzer.human_logic, "neural", None) is not None:
                ADAPTIVE_MEM.save_neural_state(self.analyzer.human_logic.neural.to_dict())
            # [BOND & MEMORY v4] Cap nhat quan he dai han & ghi 1 ky niem episodic khong goi LLM
            try:
                _opp_id = str(getattr(self, "_active_opponent_id", "") or "local_player")
                _op_tag = str(getattr(self, "_active_opening_tag", "") or "")
                _out_rel = "player_win" if is_loss else ("player_loss" if is_win else "draw")
                _rel_upd = ADAPTIVE_MEM.record_game_relationship(
                    opponent_id=_opp_id,
                    outcome=_out_rel,
                    opening_tag=_op_tag,
                    gambit_played=("gambit" in _op_tag.lower()),
                )
                _ev_type = "streak_win" if int(_rel_upd.get("streak", 0)) >= 3 else ("streak_loss" if int(_rel_upd.get("streak", 0)) <= -3 else ("upset_win" if _out_rel == "player_win" else "game_end"))
                ADAPTIVE_MEM.record_episodic_memory(
                    opponent_id=_opp_id,
                    event_type=_ev_type,
                    opening_tag=_op_tag,
                    streak=int(_rel_upd.get("streak", 0)),
                    player_won=(_out_rel == "player_win"),
                )
                self._recalled_mem_ids_in_game = set()
            except Exception:
                pass
        except Exception:
            pass
        try:
            self.analyzer.human_logic.reload_personal_profile(force=True, refresh_persona=True)
        except Exception:
            pass
        self.game_opening_log.clear()
        self.signals.update_ui.emit({
            "best_move": None, "alt_move": None, "ponder_move": None,
            "threat_text": "",
            "set_pgn": pgn_text,
            "force_log_lines": report,
            "refresh_memory": True,
            "show_log_drawer": True,
            "status_text": f"🏁 KẾT THÚC ({reason_str}) • Acc ~{my_acc_real:.1f}% • Đã tự học vào DB!"
        })

    def _reset_neural_core_live(self):
        try:
            self.analyzer.human_logic.reset_neural_core()
            if getattr(self.analyzer.human_logic, "neural", None) is not None:
                ADAPTIVE_MEM.save_neural_state(self.analyzer.human_logic.neural.to_dict())
            self.log("NEURAL", "Đã reset vi mạch 24 nơ-ron về trọng số gốc.")
        except Exception:
            pass

    def _get_neural_readout_live(self) -> dict:
        if getattr(self, "lichess_gate_enabled", False) and getattr(self, "_lichess_live_neural_readout", None):
            return dict(self._lichess_live_neural_readout)
        try:
            hl = self.analyzer.human_logic
            if getattr(hl, "neural", None) is not None:
                return hl.neural.get_readout()
        except Exception:
            pass
        return {}

    def _reload_personal_profile_live(self):
        try:
            prof = self.analyzer.human_logic.reload_personal_profile(force=True, refresh_persona=True)
            pers = self.analyzer.human_logic.persona
            self.log("PERSONAL", f"🧬 Cập nhật tính cách: {pers.label_vi} ({pers.mood_label}) • {prof.name}")
            if self.vision.is_calibrated:
                self.request_analysis(self.board_snapshot.copy(), force=True)
        except Exception:
            pass

    def shutdown(self):
        self.running = False
        if getattr(self, "panic_monitor", None) is not None:
            try:
                self.panic_monitor.stop()
            except Exception:
                pass
        self.analyzer.cancel.set()
        self.analysis_event.set()
        self.analyzer.close()
        if os.name == "nt":
            try:
                ctypes.windll.winmm.timeEndPeriod(1)
            except Exception:
                pass

    def _grab_clip_fen(self):
        self.clip_fen_board = None
        try:
            txt = (QApplication.clipboard().text() or "").strip()
            if txt and len(txt) <= 120 and txt.count("/") == 7:
                b = chess.Board(txt)
                if b.is_valid():
                    self.clip_fen_board = b
        except Exception:
            pass

    def _on_click_start_or_sync(self):
        self._last_chat_sent_key = ""
        self._cached_chat_box = None
        self._pending_manual_chat = None
        self._grab_clip_fen()
        w_bb, b_bb = self.last_obs_state
        occ = w_bb | b_bb
        ranks_edge = chess.BB_RANK_1 | chess.BB_RANK_2 | chess.BB_RANK_7 | chess.BB_RANK_8
        is_fresh_start = (_popcount(occ) >= 28 and _popcount(occ & ranks_edge) >= 24)
        inverted_now = (
            _popcount(w_bb & (chess.BB_RANK_7 | chess.BB_RANK_8)) + _popcount(b_bb & (chess.BB_RANK_1 | chess.BB_RANK_2))
            >= _popcount(w_bb & (chess.BB_RANK_1 | chess.BB_RANK_2)) + _popcount(b_bb & (chess.BB_RANK_7 | chess.BB_RANK_8)) + 6
        )
        # Chỉ chạy Calibrate lại từ đầu khi chưa học bàn cờ, ván mới, hoặc bị ngược chiều.
        # Giữa ván luôn dùng Resync thông minh để bảo toàn lịch sử và các quân không di chuyển!
        if not self.vision.is_calibrated or is_fresh_start or inverted_now or _popcount(occ) < 4:
            self.need_calibrate = True
        else:
            self.need_resync = True
            self.need_force_my_turn = True
    def _on_click_force_my_turn(self):
        self._on_click_start_or_sync()

    def _adopt_clip_fen(self, obs: VisionObservation) -> bool:
        cb, self.clip_fen_board = self.clip_fen_board, None
        if cb and obs and _mismatch(_board_state(cb), obs.state) <= 2:
            self._commit_board(cb.copy(), obs, clear_hist=True)
            self.log("FEN-IMPORT", f"Nạp FEN từ Clipboard -> {self.board.fen()}")
            return True
        return False

    @staticmethod
    def _legal_cands(board: chess.Board):
        return [m for m in board.legal_moves if not m.promotion or m.promotion in (chess.QUEEN, chess.KNIGHT)]

    def _find_best_transition_from_board(self, base_board: chess.Board, obs: VisionObservation) -> list:
        # Buoc 1: Kiem tra khop Bitboard tuyet doi 1-ply (_mismatch == 0 voi CAMERA NHIN THAY)
        exact_1ply = []
        for m in self._legal_cands(base_board):
            b_test = base_board.copy(stack=False)
            b_test.push(m)
            if _mismatch(_board_state(b_test), obs.state) == 0:
                exact_1ply.append((self.vision.state_cost(b_test, obs, m), m))
        if exact_1ply:
            exact_1ply.sort(key=lambda x: x[0])
            return [exact_1ply[0][1]]

        # Buoc 2: Kiem tra khop Bitboard tuyet doi 2-ply (Minh di + Dich di hoac nguoc lai)
        cw, cb = _board_state(base_board)
        w_diff = _popcount(cw ^ obs.white_bb)
        b_diff = _popcount(cb ^ obs.black_bb)
        if (w_diff + b_diff) <= 8:
            own_vac = (cw & ~obs.white_bb) if base_board.turn == chess.WHITE else (cb & ~obs.black_bb)
            exact_2ply = []
            for m1 in self._legal_cands(base_board):
                if own_vac and not (chess.BB_SQUARES[m1.from_square] & own_vac):
                    continue
                b1 = base_board.copy(stack=False)
                b1.push(m1)
                opp_vac = (b1.occupied_co[chess.WHITE] & ~obs.white_bb) if b1.turn == chess.WHITE else (b1.occupied_co[chess.BLACK] & ~obs.black_bb)
                for m2 in self._legal_cands(b1):
                    if opp_vac and not (chess.BB_SQUARES[m2.from_square] & opp_vac):
                        continue
                    b2 = b1.copy(stack=False)
                    b2.push(m2)
                    if _mismatch(_board_state(b2), obs.state) == 0:
                        exact_2ply.append((self.vision.state_cost(b2, obs, m2), [m1, m2]))
            if exact_2ply:
                exact_2ply.sort(key=lambda x: x[0])
                return exact_2ply[0][1]

        # Buoc 3: Local Bayesian Log-Likelihood Ratio (bat nuoc di chuan ke ca khi 1 goc khac bi nhieu/che)
        best_llr = -2.2
        best_1ply_move = None
        eps = 1e-4
        for m in self._legal_cands(base_board):
            c = self.vision.score_legal_move(base_board, m, obs, self.confirmed_obs)
            if c >= 5.5:
                continue
            p_empty = max(eps, 1.0 - float(obs.occ_prob[m.from_square]))
            p_occ = max(eps, float(obs.occ_prob[m.to_square]))
            pw = float(obs.white_prob[m.to_square])
            p_col = max(eps, pw if base_board.turn == chess.WHITE else (1.0 - pw))
            llr = math.log(p_empty) + math.log(p_occ) + math.log(p_col)
            if obs.highlight_bb & chess.BB_SQUARES[m.from_square]:
                llr += 0.35
            if obs.highlight_bb & chess.BB_SQUARES[m.to_square]:
                llr += 0.45
            if llr > best_llr:
                best_llr = llr
                best_1ply_move = m
        return [best_1ply_move] if best_1ply_move is not None else None

    def _find_best_transition(self, obs: VisionObservation) -> list:
        with self.board_lock:
            cur = self.board.copy()
            beams = [bb.copy() for bb in getattr(self, "beam_boards", [])]

        if seq := self._find_best_transition_from_board(cur, obs):
            # Neu la phong cap, luu them gia thuyet phong Ma vao beam de tu sua sai o luot sau
            if len(seq) == 1 and seq[0].promotion == chess.QUEEN:
                kn_mv = chess.Move(seq[0].from_square, seq[0].to_square, promotion=chess.KNIGHT)
                if kn_mv in cur.legal_moves:
                    b_alt = cur.copy()
                    b_alt.push(kn_mv)
                    with self.board_lock:
                        self.beam_boards = [b_alt]
            else:
                with self.board_lock:
                    self.beam_boards = []
            return seq

        # Kiem tra cac gia thuyet thay the trong Beam (tu hoi phuc sau phong cap/mo ho)
        for hb in beams:
            if seq := self._find_best_transition_from_board(hb, obs):
                b_chk = hb.copy(stack=False)
                for m in seq:
                    b_chk.push(m)
                if _mismatch(_board_state(b_chk), obs.state) == 0:
                    with self.board_lock:
                        self.board = hb
                        self.beam_boards = []
                    return seq

        # Neu luot noi bo (cur.turn) dang bi lech so voi ben thuc su vua di tren man hinh,
        # thu dao luot (not cur.turn) de bat nuoc di 1-ply / 2-ply!
        cur_flip = cur.copy()
        cur_flip.turn = not cur.turn
        cur_flip.ep_square = None
        if not (cur_flip.status() & chess.STATUS_OPPOSITE_CHECK):
            if seq_f := self._find_best_transition_from_board(cur_flip, obs):
                b_chk_f = cur_flip.copy(stack=False)
                for m in seq_f:
                    b_chk_f.push(m)
                if _mismatch(_board_state(b_chk_f), obs.state) == 0:
                    with self.board_lock:
                        self.board.turn = cur_flip.turn
                        self.board.ep_square = None
                    return seq_f

        with self.board_lock:
            hist = [hb.copy() for hb in list(reversed(self.board_history))[:5]]
        for hb in hist:
            if seq := self._find_best_transition_from_board(hb, obs):
                b_chk = hb.copy(stack=False)
                for m in seq:
                    b_chk.push(m)
                if _mismatch(_board_state(b_chk), obs.state) == 0:
                    with self.board_lock:
                        self.board = hb
                    return seq
        return None

    def _manual_resync(self, obs: VisionObservation, allow_hint: bool = True):
        self.bullet_planner.reset()
        self.last_premove_fen = ""
        with self.board_lock:
            cur = self.board.copy()

        if _mismatch(START_STATE, obs.state) <= 8:
            if (m0 := self.vision._match_opening_board(obs, 6)) and _mismatch(_board_state(m0), obs.state) == 0 and m0.is_valid():
                self.vision._learn_from_board(obs, m0, is_verified=True)
                self._commit_board(m0, obs, clear_hist=True)
                return

        for hb in list(reversed(self.board_history))[:12]:
            if seq := self._find_best_transition_from_board(hb, obs):
                nb = hb.copy()
                if all(m in nb.legal_moves and (nb.push(m) or True) for m in seq) and _mismatch(_board_state(nb), obs.state) == 0:
                    self._commit_board(nb, obs)
                    return

        cur_w, cur_b = _board_state(cur)
        changed_sqs = _popcount((cur_w ^ obs.white_bb) | (cur_b ^ obs.black_bb))
        use_hint = allow_hint and (len(cur.piece_map()) >= 6 and changed_sqs <= 12)
        if not use_hint:
            self.vision.locked_inventory = None
        hint_b = cur if use_hint else None

        # Suy luận lượt đi chuẩn từ 2 ô highlight nước vừa đi (nếu có)
        inferred_turn = chess.BLACK if self.flipped else chess.WHITE
        if obs.highlight_bb:
            hw = _popcount(obs.highlight_bb & obs.white_bb)
            hb_c = _popcount(obs.highlight_bb & obs.black_bb)
            if hw != hb_c:
                inferred_turn = chess.BLACK if hw > hb_c else chess.WHITE

        # BAO TOAN DANH TINH QUAN TRUC TIEP: Neu moi ben chi co <=1 quan doi vi tri,
        # chuyen thang loai quan tu o cu sang o moi -> KHONG BAO GIO doan nham Tuong thanh Hau!
        if use_hint:
            w_vac = list(chess.scan_forward(cur_w & ~obs.white_bb))
            w_app = list(chess.scan_forward(obs.white_bb & ~cur_w))
            b_vac = list(chess.scan_forward(cur_b & ~obs.black_bb))
            b_app = list(chess.scan_forward(obs.black_bb & ~cur_b))
            if len(w_app) <= 1 and len(b_app) <= 1 and len(w_app) <= len(w_vac) and len(b_app) <= len(b_vac):
                rebuilt = chess.Board(None)
                for sq_u in chess.scan_forward((cur_w & obs.white_bb) | (cur_b & obs.black_bb)):
                    if p_old := cur.piece_at(sq_u):
                        rebuilt.set_piece_at(sq_u, p_old)
                ok_direct = True
                for color_c, vac_list, app_list in ((chess.WHITE, w_vac, w_app), (chess.BLACK, b_vac, b_app)):
                    if len(app_list) == 1:
                        to_sq = app_list[0]
                        # Chon o roi di hop ly nhat (uu tien o vac co quan co the di den to_sq)
                        chosen_p = None
                        for vsq in vac_list:
                            vp = cur.piece_at(vsq)
                            if vp is None:
                                continue
                            # Kiem tra nhanh mau o neu la Tuong
                            if vp.piece_type == chess.BISHOP and (((vsq & 7) + (vsq >> 3)) % 2 != ((to_sq & 7) + (to_sq >> 3)) % 2):
                                continue
                            chosen_p = vp
                            break
                        if chosen_p is None and vac_list:
                            chosen_p = cur.piece_at(vac_list[0])
                        if chosen_p is None:
                            ok_direct = False
                            break
                        promo_r = 7 if color_c == chess.WHITE else 0
                        if chosen_p.piece_type == chess.PAWN and (to_sq >> 3) == promo_r:
                            chosen_p = chess.Piece(chess.QUEEN, color_c)
                        rebuilt.set_piece_at(to_sq, chosen_p)
                if ok_direct:
                    rebuilt.turn = inferred_turn
                    rebuilt.castling_rights = cur.castling_rights
                    self.vision.enforce_castling_locks(rebuilt)
                    rebuilt.ep_square = None
                    rebuilt.fullmove_number = max(1, cur.fullmove_number)
                    if rebuilt.status() & chess.STATUS_OPPOSITE_CHECK:
                        rebuilt.turn = not rebuilt.turn
                    if rebuilt.is_valid() and _mismatch(_board_state(rebuilt), obs.state) == 0:
                        self._commit_board(rebuilt, obs, clear_hist=False)
                        return

        if ib := self.vision.build_board_from_image(obs, hint_b, default_turn=inferred_turn):
            if use_hint and changed_sqs <= 8:
                ib_merged = ib.copy()
                unchanged_w = cur_w & obs.white_bb
                unchanged_b = cur_b & obs.black_bb
                for sq_u in chess.scan_forward(unchanged_w | unchanged_b):
                    if p_old := cur.piece_at(sq_u):
                        ib_merged.set_piece_at(sq_u, p_old)
                # Khoa bao toan so luong Hau: chan tuyet doi viec merge tao ra Hau ao (Tuong -> Hau)!
                for color_c, cur_bb, obs_bb in ((chess.WHITE, cur_w, obs.white_bb), (chess.BLACK, cur_b, obs.black_bb)):
                    old_q_cnt = len(cur.pieces(chess.QUEEN, color_c))
                    new_q_sqs = list(ib_merged.pieces(chess.QUEEN, color_c))
                    if len(new_q_sqs) > old_q_cnt:
                        promo_r = 7 if color_c == chess.WHITE else 0
                        app_sqs = list(chess.scan_forward(obs_bb & ~cur_bb))
                        vac_sqs = list(chess.scan_forward(cur_bb & ~obs_bb))
                        pawn_promoted = (len(ib_merged.pieces(chess.PAWN, color_c)) < len(cur.pieces(chess.PAWN, color_c))) and any((sq >> 3) == promo_r for sq in app_sqs)
                        if not pawn_promoted:
                            vac_pts = [cur.piece_at(vs).piece_type for vs in vac_sqs if cur.piece_at(vs) and cur.piece_at(vs).piece_type != chess.QUEEN]
                            for qsq in new_q_sqs:
                                if qsq in app_sqs and vac_pts:
                                    # Khoi phuc dung loai quan bi bien nham thanh Hau (uu tien Tuong cung mau o)
                                    repl_pt = vac_pts.pop(0)
                                    ib_merged.set_piece_at(qsq, chess.Piece(repl_pt, color_c))
                                    if len(ib_merged.pieces(chess.QUEEN, color_c)) <= old_q_cnt:
                                        break
                ib_merged.turn = inferred_turn
                if ib_merged.status() & chess.STATUS_OPPOSITE_CHECK:
                    ib_merged.turn = not ib_merged.turn
                if ib_merged.is_valid():
                    ib = ib_merged
            if ib.is_valid():
                self._commit_board(ib, obs, clear_hist=(not use_hint))

    def _check_undo_or_new_game(self, obs: VisionObservation, frame_bgr: np.ndarray) -> bool:
        occ_all = obs.white_bb | obs.black_bb
        ranks_edge = chess.BB_RANK_1 | chess.BB_RANK_2 | chess.BB_RANK_7 | chess.BB_RANK_8
        # Kiem tra van moi ca khi doi mau quan (Trang <-> Den) giua 2 van dau!
        mm_start_normal = _mismatch(START_STATE, obs.state)
        mm_start_flipped = _mismatch((START_STATE[1], START_STATE[0]), obs.state)
        mm_start = min(mm_start_normal, mm_start_flipped)
        with self.board_lock:
            occ_cnt = _popcount(self.board.occupied)
            ply_cnt = len(self.board.move_stack)
            game_over = self.board.is_game_over()
            cur_mm_start = _mismatch(START_STATE, _board_state(self.board))

        is_new = (
            mm_start <= 2
            and _popcount(occ_all) >= 30
            and (occ_cnt <= 29 or ply_cnt >= 4 or game_over or self.game_finished_reported or mm_start_flipped <= 2 or (mm_start == 0 and cur_mm_start > 0))
        )
        if is_new:
            self.flipped = self.vision.detect_orientation_from_image(frame_bgr)
            self.vision.moved_castling_sqs = set()
            self.vision.locked_inventory = None
            obs = self.vision.observe(frame_bgr, self.flipped)
            m_b = self.vision._match_opening_board(obs, 4) if obs else None
            nb = m_b if (m_b and _mismatch(_board_state(m_b), obs.state) == 0) else chess.Board()
            self._commit_board(nb, obs, clear_hist=True)
            self.last_auto_fen = ""
            self.last_premove_fen = ""
            self.bullet_planner.reset()
            self.analyzer.clear_hash_on_new_game()
            self._eval_cache.clear()
            self.move_review_history.clear()
            self.game_opening_log.clear()
            self._game_phase_stats.clear()
            self._game_mistake_candidates.clear()
            self._ocr_buf.clear()
            self.last_clock_tick = time.perf_counter()
            self.my_turn_stuck_t0 = None
            self.auto_deadline = 0.0
            self.game_finished_reported = False
            self.resign_streak = 0
            self.virtual_secs_left = self.match_total_secs
            self._fair_play_seq += 1
            self._last_turn_change_ts = time.perf_counter()
            self._last_fp_bot_ply = -1
            self._last_fp_player_ply = -1
            _fp_snap_rst = self.fair_play_monitor.reset(f"match-{self._fair_play_seq}") if self.fair_play_monitor is not None else None
            side_s = "ĐEN" if self.flipped else "TRẮNG"
            _rst_payload = {"flipped": self.flipped, "vision_state": self.last_obs_state, "opp_last_move": None, "opp_sym": ""}
            if _fp_snap_rst is not None:
                _rst_payload["fair_play_snapshot"] = _fp_snap_rst
            self.signals.update_ui.emit(_rst_payload)
            self.request_analysis(self.board_snapshot.copy(), prefix=f"[Ván mới - Cầm {side_s}]")
            return True

        with self.board_lock:
            bc = self.board.copy()
        if bc.move_stack:
            for steps in (1, 2, 3):
                if not bc.move_stack:
                    break
                bc.pop()
                if _mismatch(_board_state(bc), obs.state) == 0:
                    self.bullet_planner.reset()
                    self.last_premove_fen = ""
                    if self.fair_play_monitor is not None:
                        _undo_fp = self.fair_play_monitor.pop_moves(steps)
                        self._last_fp_bot_ply = -1
                        self._last_fp_player_ply = -1
                        self.signals.update_ui.emit({"fair_play_snapshot": _undo_fp})
                    self._commit_board(bc, obs)
                    self.request_analysis(self.board_snapshot.copy(), prefix=f"[Lùi {steps} nước]")
                    return True
        return False

    def request_analysis(self, board_copy: chess.Board, prefix: str = None, force: bool = False):
        req_key = (board_copy.board_fen(), int(board_copy.turn), bool(self.flipped), int(self.elo_idx), bool(self.auto_play), int(self.tc_idx))
        with self.analysis_lock:
            if (not force) and prefix is None and getattr(self, "_last_req_key", None) == req_key and self.pending_board is not None:
                return
            self._last_req_key = req_key
            self.analysis_version += 1
            self.pending_board, self.pending_prefix = board_copy, prefix
            self.analyzer.cancel.set()
        self.analysis_event.set()

    def analysis_loop(self):
        last_ver = 0
        while self.running:
            self.analysis_event.wait(timeout=0.2)
            self.analysis_event.clear()
            if not self.running:
                break
            with self.analysis_lock:
                ver = self.analysis_version
                if ver == last_ver or self.pending_board is None:
                    continue
                last_ver = ver
                b_an, pref = self.pending_board.copy(), self.pending_prefix

            if not b_an.is_valid():
                self.signals.update_ui.emit({
                    "best_move": None, "alt_move": None, "ponder_move": None,
                    "status_text": "Thế cờ chưa hợp lệ! Hãy bấm [⚡ Đồng bộ]."
                })
                continue

            my_c = chess.BLACK if self.flipped else chess.WHITE
            my_turn = (b_an.turn == my_c)
            t0 = time.perf_counter()
            if my_turn and (not b_an.is_game_over()) and b_an.legal_moves.count() > 1 and (not self.analyzer.has_prefetch(b_an)) and getattr(self, "virtual_secs_left", 180.0) >= 20.0:
                fast_c = self.analyzer.sf_core.search_multipv(
                    b_an, depth=10, time_limit=0.04, multipv=1,
                    should_abort=lambda: self.analysis_version != ver or not self.running
                )
                if fast_c and self.analysis_version == ver and fast_c[0].move in b_an.legal_moves:
                    f_ev = _clamp(fast_c[0].eval_white, -10.0, 10.0)
                    self.signals.update_ui.emit({
                        "is_my_turn": True,
                        "best_move": fast_c[0].move,
                        "best_label": f"⚡ {b_an.san(fast_c[0].move)} ({f_ev:+.1f})…",
                        "best_sym": "⚡", "best_color": "#38bdf8",
                        "eval_score": f_ev,
                    })

            # Danh gia nhanh nuoc vua di cua doi thu TRUOC khi goi analyze() de Double-Take & Tilt phan ung DUNG LUOT!
            _pre_opp_done = False
            _pre_opp_tuple = ("", None, "", "", 100.0)
            if my_turn and b_an.move_stack and (not b_an.is_game_over()):
                b_prev_pre = b_an.copy()
                b_prev_pre.pop()
                prev_info_pre = self._eval_cache.get(b_prev_pre.board_fen())
                if prev_info_pre is not None and self.analyzer.sf_core.engine is not None and getattr(self, "virtual_secs_left", 180.0) >= 12.0:
                    cur_q = self.analyzer.sf_core.quick_eval_details(b_an)
                    if cur_q is not None:
                        _pre_opp_tuple = HumanMoveSelector.evaluate_opponent_last_move(b_an, prev_info_pre, cur_q[0], cur_q[3])
                        _opp_sign_pre = 1.0 if b_prev_pre.turn == chess.WHITE else -1.0
                        _opp_drop_pre = max(0.0, (float(prev_info_pre[0]) - float(cur_q[0])) * _opp_sign_pre)
                        if hasattr(self.analyzer, "set_last_opp_review"):
                            self.analyzer.set_last_opp_review(_pre_opp_tuple[2], _pre_opp_tuple[4], _opp_drop_pre)
                        _pre_opp_done = True

            try:
                res = self.analyzer.analyze(
                    b_an, human_mode=(self.human_mode if my_turn else 0),
                    secs_left=getattr(self, "virtual_secs_left", 180.0),
                    match_total_secs=getattr(self, "match_total_secs", 180.0),
                    should_abort=lambda: self.analysis_version != ver or not self.running
                )
            except Exception as e:
                self.log("WARN", f"analysis_loop recovered from error: {e}")
                continue
            bm, am, pm, ev1, ev2, mate_in, pacing, stime, is_hp = res.to_tuple()
            el_s = time.perf_counter() - t0
            if self.analysis_version != ver:
                continue

            bar_ev = res.true_best_ev
            meta = getattr(HumanMoveSelector, "last_move_meta", {})
            m_sym = meta.get("sym", "★")
            m_tag = meta.get("tag", "Tốt nhất")
            m_col = meta.get("color", "#22c55e") if my_turn else "#f87171"

            true_white_ev = res.true_best_ev
            sec_white_ev = res.true_second_ev
            top1_uci = res.true_best_uci or (bm.uci() if bm else "")
            if len(self._eval_cache) > 160:
                self._eval_cache.clear()
            self._eval_cache[b_an.board_fen()] = (true_white_ev, sec_white_ev, top1_uci, res.true_best_mate)

            opp_tag = ""
            opp_mv_obj = None
            opp_sym = ""
            opp_col = ""
            if my_turn and b_an.move_stack:
                b_prev = b_an.copy()
                b_prev.pop()
                prev_fen_k = b_prev.board_fen()
                prev_info = self._eval_cache.get(prev_fen_k)
                if prev_info is None:
                    prev_info = self.analyzer.sf_core.quick_eval_details(b_prev)
                    if prev_info is not None:
                        self._eval_cache[prev_fen_k] = prev_info
                if self.analysis_version != ver:
                    continue
                opp_tag, opp_mv_obj, opp_sym, opp_col, opp_acc = HumanMoveSelector.evaluate_opponent_last_move(
                    b_an, prev_info, true_white_ev, mate_in
                )
                _opp_sign_now = 1.0 if b_prev.turn == chess.WHITE else -1.0
                _opp_drop_now = max(0.0, (float(prev_info[0]) - float(true_white_ev)) * _opp_sign_now) if prev_info is not None else 0.0
                if hasattr(self.analyzer, "set_last_opp_review"):
                    self.analyzer.set_last_opp_review(opp_sym, opp_acc, _opp_drop_now)
                self.move_review_history[len(b_an.move_stack)] = {
                    "sym": opp_sym,
                    "tag": opp_tag.split("(")[-1].split(")")[0] if "(" in opp_tag else "Tốt",
                    "ep_acc": float(opp_acc),
                }
                if self.fair_play_monitor is not None and opp_mv_obj is not None and len(b_an.move_stack) != self._last_fp_player_ply:
                    self._last_fp_player_ply = len(b_an.move_stack)
                    _now_fp_p = time.perf_counter()
                    _p_think_ms = max(120.0, min(180000.0, (_now_fp_p - getattr(self, "_last_turn_change_ts", _now_fp_p)) * 1000.0))
                    self._last_turn_change_ts = _now_fp_p
                    _pv_cands_p = []
                    if prev_info is not None:
                        _pv_cands_p = [
                            {"uci": str(prev_info[2] or ""), "myEval": float(prev_info[0]) * _opp_sign_now},
                            {"uci": "", "myEval": float(prev_info[1]) * _opp_sign_now},
                        ]
                    _ph_fp_p = "OPENING" if len(b_an.move_stack) <= 16 else ("ENDGAME" if len(b_an.piece_map()) <= 10 else "MIDDLEGAME")
                    _ep_loss_p = max(0.0, min(1.0, (100.0 - float(opp_acc)) / 100.0))
                    _fp_sample_p = _fair_play.build_fair_play_sample_from_analysis(
                        ply=len(b_an.move_stack),
                        move_number=max(1, (len(b_an.move_stack) + 1) // 2),
                        side="player",
                        san=b_prev.san(opp_mv_obj) if opp_mv_obj in b_prev.legal_moves else opp_mv_obj.uci(),
                        uci=opp_mv_obj.uci(),
                        think_time_ms=_p_think_ms,
                        clock_secs_left=float(getattr(self, "virtual_secs_left", 180.0) or 180.0),
                        phase=_ph_fp_p,
                        legal_move_count=b_prev.legal_moves.count(),
                        tension=0.55 if b_prev.is_check() else 0.35,
                        in_check=b_prev.is_check(),
                        is_book=(opp_sym == "📖"),
                        is_recapture=bool(b_prev.is_capture(opp_mv_obj)),
                        candidates=_pv_cands_p,
                        cp_loss_pawns=_opp_drop_now,
                        ep_loss=_ep_loss_p,
                    )
                    self.fair_play_monitor.record_move(_fp_sample_p)
            elif b_an.move_stack:
                opp_tag = f"[Vừa đi: {b_an.peek().uci()}] "

            if my_turn and bm:
                _s_my = 1.0 if b_an.turn == chess.WHITE else -1.0
                _ep_b = HumanMoveSelector.expected_points(true_white_ev * _s_my, None if res.true_best_mate is None else res.true_best_mate * _s_my)
                _ep_c = HumanMoveSelector.expected_points(ev1 * _s_my, None if mate_in is None else mate_in * _s_my)
                _ep_loss_my = max(0.0, float(_ep_b) - float(_ep_c))
                _my_ep_acc = HumanMoveSelector.compute_move_accuracy(_ep_b, _ep_c)
                self.move_review_history[len(b_an.move_stack) + 1] = {"sym": m_sym, "tag": m_tag, "ep_acc": float(_my_ep_acc)}
                # [BRAIN & SOUL v4.1] Ghi nhan ung vien sai lam & thong ke giai doan
                try:
                    _ph_cog = detect_cognitive_phase(b_an, getattr(self, "virtual_secs_left", 180.0))
                    _pstat = self._game_phase_stats.setdefault(_ph_cog, {"plays": 0, "mistakes": 0, "sum_ep_loss": 0.0})
                    _pstat["plays"] += 1
                    _pstat["sum_ep_loss"] += _ep_loss_my
                    if _ep_loss_my >= 0.08:
                        _pstat["mistakes"] += 1
                        _fix_uci = res.true_best_uci or bm.uci()
                        _motif = classify_mistake_motif(b_an, bm, _ep_loss_my)
                        self._game_mistake_candidates.append({
                            "fen_key": normalize_fen_key(b_an.fen()),
                            "phase": _ph_cog,
                            "bad_move": bm.uci(),
                            "human_fix_move": _fix_uci,
                            "motif_tag": _motif,
                            "ep_loss": _ep_loss_my,
                        })
                    self.analyzer.human_logic.notify_bot_move_eval(_ep_loss_my)
                except Exception:
                    pass

            last_s = f"{pref + ' ' if pref else ''}{opp_tag}"
            if b_an.is_game_over() or not bm:
                if b_an.is_game_over():
                    res_reason = f"Chiếu hết ({b_an.result()})" if b_an.is_checkmate() else f"Hòa cờ ({b_an.result()})"
                    self._report_game_over_history(b_an, res_reason)
                else:
                    self.signals.update_ui.emit({
                        "is_my_turn": my_turn, "best_move": None, "alt_move": None, "ponder_move": None,
                        "opp_last_move": opp_mv_obj, "opp_sym": opp_sym, "opp_color": opp_col,
                        "eval_score": bar_ev, "status_text": f"{last_s}Không có nước đi."
                    })
                continue

            bsan, bdesc = b_an.san(bm), format_move_vi(b_an, bm)
            asan = b_an.san(am) if (am and am in b_an.legal_moves) else ""
            ttag = f" {'M' if mate_in * (1 if my_c == chess.WHITE else -1) > 0 else '-M'}{abs(mate_in)}" if mate_in is not None else ""
            th_s = ""
            if my_turn and (not b_an.is_check()) and getattr(self, "virtual_secs_left", 180.0) >= 25.0 and self.analysis_version == ver:
                th_s = self.analyzer.sf_core.quick_threat_san(b_an, should_abort=lambda: self.analysis_version != ver or not self.running)
            pv_hint = ""
            if res.pv_moves:
                tmp_pv = b_an.copy(stack=False)
                san_pv = []
                for pmv in res.pv_moves[:4]:
                    if pmv in tmp_pv.legal_moves:
                        san_pv.append(tmp_pv.san(pmv))
                        tmp_pv.push(pmv)
                    else:
                        break
                if len(san_pv) >= 2:
                    pv_hint = f"  |  PV: {' → '.join(san_pv)}"
            fact_vi = ChessUtils.extract_tactical_fact(b_an, bm, mate_in) if my_turn else ""
            fact_s = f" • {fact_vi}" if fact_vi else ""
            if my_turn and bm and b_an.fullmove_number <= 12:
                op_k = b_an.board_fen() + (" w" if b_an.turn == chess.WHITE else " b")
                my_ev_s = ev1 * (1.0 if my_c == chess.WHITE else -1.0)
                self.game_opening_log[op_k] = (op_k, bm.uci(), my_ev_s)
            bbadge = f"{m_sym} {bsan} ({ev1:+.1f}){ttag}{f' • {stime}' if (my_turn and stime) else ''}"
            if my_turn:
                short_txt = f"{m_sym} {bsan}{ttag} ({m_tag}{fact_s}) • {pacing}{pv_hint}"
            else:
                short_txt = f"⏳ Đợi địch • Dự đoán: {bsan} ({ev1:+.1f}){pv_hint}"
            s_left_now = getattr(self, "virtual_secs_left", 180.0)
            clk_str = f"{int(s_left_now // 60):02d}:{int(s_left_now % 60):02d}"
            _ev_my_av = float(bar_ev) * (1.0 if my_c == chess.WHITE else -1.0)
            _av_mood = ""
            _av_rx = ""
            if s_left_now > 0 and s_left_now <= 15.0:
                _av_mood, _av_rx = "shocked", "react_time_scramble_panic"
            elif mate_in is not None and (mate_in * (1 if my_c == chess.WHITE else -1)) > 0:
                _av_mood, _av_rx = "smug", "react_victory_smug"
            elif b_an.is_check() and my_turn:
                _av_mood = "shocked" if _ev_my_av < -1.0 else "pout"
            elif opp_sym in ("??", "✖"):
                _av_mood, _av_rx = "excited", "react_player_blunder_taunt"
            elif _ev_my_av >= 2.8:
                _av_mood = "smug"
            elif _ev_my_av <= -2.8:
                _av_mood = "teary"
            elif _ev_my_av <= -1.3:
                _av_mood = "confused"
            self.signals.update_ui.emit({
                "is_my_turn": my_turn, "best_move": bm, "best_label": bbadge,
                "best_sym": m_sym, "best_color": m_col,
                "opp_last_move": opp_mv_obj, "opp_sym": opp_sym, "opp_color": opp_col,
                "alt_move": am, "alt_label": f"{asan} ({ev2:+.1f})" if asan else "", "ponder_move": pm,
                "eval_score": bar_ev,
                "clock_text": clk_str,
                "threat_text": (f"⚠️ Dọa: {th_s}" if th_s else ""),
                "avatar_state": {"thinking": not my_turn, "mood": _av_mood, "reaction": _av_rx},
                "fair_play_snapshot": self.fair_play_monitor.snapshot() if self.fair_play_monitor is not None else None,
                "status_text": short_txt
            })
            if (not my_turn) and (not b_an.is_game_over()) and res.candidates:
                self.analyzer.prefetch_responses(
                    b_an, res.candidates[:2],
                    should_abort=lambda: self.analysis_version != ver or not self.running
                )

            is_bullet_1p_mode = (getattr(self, "match_total_secs", 180.0) <= 65.0)
            my_c_now = chess.BLACK if self.flipped else chess.WHITE

            # Bullet 1p (<=65s): Chi du doan truoc DUNG 1 nuoc trong RAM (KHONG dat premove do len web tranh nhieu Vision & lech ban co khi MISS!)
            if (not my_turn) and self.auto_play and is_bullet_1p_mode and (not b_an.is_game_over()) and (not self.game_finished_reported):
                pm_fkey = b_an.board_fen() + (" w" if b_an.turn == chess.WHITE else " b")
                if pm_fkey != getattr(self, "last_premove_fen", ""):
                    self.last_premove_fen = pm_fkey
                    pv_seed = list(getattr(res, "pv_moves", []) or [])
                    if not pv_seed and res.best_move:
                        pv_seed = [res.best_move] + ([res.ponder_move] if res.ponder_move else [])
                    steps_b = self.bullet_planner.plan_batch(b_an, my_c_now, pv_moves=pv_seed, desired_depth=1)
                    if steps_b:
                        st0 = steps_b[0]
                        self.log("BULLET-1P", f"Chuẩn bị sẵn 1 nước (#{self.bullet_planner.batch_id}): {st0.expected_opp_uci}→{st0.my_premove_uci} (không tô đỏ web)")

            # Premove vat ly tren web CHI cho phep khi can gio <=10s va dat chuan an toan tuyet doi (RecaptureAutoCancel / UltraLowClockSafe)
            if (not my_turn) and self.auto_play and (not b_an.is_game_over()) and (not self.game_finished_reported) and s_left_now <= 10.0 and bm and pm:
                pm_fkey_safe = "safe:" + b_an.board_fen() + (" w" if b_an.turn == chess.WHITE else " b")
                if pm_fkey_safe != getattr(self, "last_premove_fen", ""):
                    pm_mv, pm_reason = HumanLogicEngine.select_safe_premove(b_an, bm, pm, secs_left=s_left_now)
                    if pm_mv is not None:
                        self.last_premove_fen = pm_fkey_safe
                        def _do_premove(mv_p=pm_mv, opp_p=bm, rsn=pm_reason, v=ver, sl=s_left_now):
                            time.sleep(random.uniform(0.14, 0.28))
                            if not self.running or not self.auto_play or getattr(self, "is_auto_hidden", False) or self.analysis_version != v or self.game_finished_reported:
                                return
                            if not self.browser_detector.is_chess_context_active():
                                return
                            if is_left_mouse_down():
                                return
                            my_c_chk = chess.BLACK if self.flipped else chess.WHITE
                            with self.board_lock:
                                if self.board.turn == my_c_chk:
                                    return
                            roi_p = self.frame.get_board_screen_roi()
                            self.auto_moving = True
                            try:
                                ok_pm = HumanAutoPlayer.execute_premove(
                                    mv_p, roi_p, self.flipped,
                                    lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported or (not self.browser_detector.is_chess_context_active())
                                )
                                time.sleep(0.08)
                            finally:
                                self.auto_moving = False
                            if ok_pm:
                                self.log("PREMOVE", f"Cạn giờ ({sl:.1f}s) -> Đặt sẵn premove an toàn {mv_p.uci()} ({rsn}, dự đoán {opp_p.uci()})")
                        threading.Thread(target=_do_premove, daemon=True).start()

            if my_turn and self.auto_play and not b_an.is_game_over() and not self.game_finished_reported:
                fkey = b_an.board_fen() + (" w" if b_an.turn == chess.WHITE else " b")
                if fkey != self.last_auto_fen:
                    self.last_auto_fen = fkey
                    try:
                        w_s = float(stime.replace("s", "").strip())
                    except Exception:
                        w_s = 1.2
                    s_left = getattr(self, "virtual_secs_left", 180.0)
                    is_fast_reflex = bool(getattr(self.analyzer, "last_is_fast_reflex", False))
                    model_urg = float(getattr(self.analyzer, "last_mouse_urgency", 1.15))
                    base_urg = 1.62 if (s_left < 18.0 or w_s <= 0.48) else (1.32 if (w_s <= 0.95 or s_left < 45.0) else 1.08)
                    urgency = _clamp(max(model_urg, base_urg), 0.92, 1.82)
                    # Motor-Budget Subtraction using HumanThinkClock v4.6 (fixes ~0.7s collapse on desktop overlay)
                    roi_est = self.frame.get_board_screen_roi()
                    est_motor_s = HumanAutoPlayer.estimate_move_motor_sec(bm, roi_est, self.flipped, urgency=urgency)
                    _target_s = w_s
                    _clk_reason = "legacy"
                    try:
                        _hl_inst = getattr(self.analyzer, "human_logic", None)
                        _clk_fn = getattr(_hl_inst, "compute_human_think_clock_v46", None) if _hl_inst is not None else None
                        if _clk_fn is None:
                            import human_logic as _hl_mod
                            _clk_fn = getattr(_hl_mod, "compute_human_think_clock_v46", None)
                        if _clk_fn is not None and (not is_bullet_1p_mode):
                            _ply_d = len(b_an.move_stack)
                            _last_mv_d = b_an.move_stack[-1] if b_an.move_stack else None
                            _is_recap_d = bool(_last_mv_d is not None and b_an.is_capture(bm) and bm.to_square == _last_mv_d.to_square)
                            _ph_d = "opening" if _ply_d <= 14 else ("middlegame" if _ply_d <= 38 else "endgame")
                            _facet_d = str(getattr(self, "_last_shiro_facet", "TRICKSTER") or "TRICKSTER")
                            _inc_d = 2000.0 if getattr(self, "match_total_secs", 180.0) >= 120.0 else 0.0
                            _bot_kal = (
                                self.fair_play_monitor.snapshot().get("bot", {}).get("kaladin", {})
                                if self.fair_play_monitor is not None
                                else {}
                            )
                            _clk_res = _clk_fn(
                                fen=b_an.fen(),
                                ply=_ply_d,
                                remaining_ms=max(0.0, s_left * 1000.0),
                                increment_ms=_inc_d,
                                legal_move_count=b_an.legal_moves.count(),
                                in_gambit_book=(_ply_d <= 10),
                                is_obvious_recapture=_is_recap_d,
                                top1_prob=0.85 if _is_recap_d else 0.45,
                                phase=_ph_d,
                                facet=_facet_d,
                                tilt=float(getattr(getattr(_hl_inst, "soul", None), "tilt", 0.0)),
                                fatigue=float(getattr(getattr(_hl_inst, "soul", None), "fatigue", 0.0)),
                                kaladin_flat_timing_score=float(_bot_kal.get("flatTimingScore", 0.0) or 0.0),
                                kaladin_cadence_cluster_ratio=float(_bot_kal.get("cadenceClusterRatio", 0.0) or 0.0),
                            )
                            _target_s = float(_clk_res.get("think_time_ms", int(w_s * 1000))) / 1000.0
                            _clk_reason = str(_clk_res.get("reason", "log_normal"))
                            if _clk_res.get("kaladin_calibrated"):
                                _clk_reason = f"{_clk_reason}+kaladin({int(_clk_res.get('kaladin_jitter_ms', 0)):+d}ms)"
                            if self.fair_play_monitor is not None and len(b_an.move_stack) + 1 != self._last_fp_bot_ply:
                                self._last_fp_bot_ply = len(b_an.move_stack) + 1
                                _s_bot_fp = 1.0 if b_an.turn == chess.WHITE else -1.0
                                _cands_fp = [
                                    {"uci": c.move.uci(), "myEval": float(c.eval_white) * _s_bot_fp}
                                    for c in (res.candidates or [])[:5]
                                ]
                                _cp_loss_b = max(0.0, (float(res.true_best_ev) - float(ev1)) * _s_bot_fp)
                                _ep_b_fp = HumanMoveSelector.expected_points(res.true_best_ev * _s_bot_fp, None if res.true_best_mate is None else res.true_best_mate * _s_bot_fp)
                                _ep_c_fp = HumanMoveSelector.expected_points(ev1 * _s_bot_fp, None if mate_in is None else mate_in * _s_bot_fp)
                                _fp_b_snap = self.fair_play_monitor.record_move(
                                    _fair_play.build_fair_play_sample_from_analysis(
                                        ply=len(b_an.move_stack) + 1,
                                        move_number=b_an.fullmove_number,
                                        side="bot",
                                        san=bsan,
                                        uci=bm.uci(),
                                        think_time_ms=max(80.0, _target_s * 1000.0),
                                        clock_secs_left=float(s_left),
                                        phase=_ph_d.upper(),
                                        legal_move_count=b_an.legal_moves.count(),
                                        tension=0.55 if b_an.is_check() else 0.35,
                                        in_check=b_an.is_check(),
                                        is_book=(m_sym == "📖"),
                                        is_recapture=_is_recap_d,
                                        candidates=_cands_fp,
                                        cp_loss_pawns=_cp_loss_b,
                                        ep_loss=max(0.0, float(_ep_b_fp) - float(_ep_c_fp)),
                                    )
                                )
                                self._last_turn_change_ts = time.perf_counter()
                                self.signals.update_ui.emit({"fair_play_snapshot": _fp_b_snap})
                    except Exception:
                        _target_s = w_s
                    if is_fast_reflex or s_left < 15.0 or is_bullet_1p_mode:
                        _floor_rem = random.uniform(0.08, 0.22) if (s_left < 15.0 or is_bullet_1p_mode) else random.uniform(0.45, 0.85)
                    else:
                        _floor_rem = random.uniform(0.95, 1.45)
                    rem = max(_floor_rem, _target_s - el_s * random.uniform(0.75, 0.90) - est_motor_s * 0.45)
                    if not is_bullet_1p_mode:
                        self.log("CLOCK", f"HumanThinkClock v4.6: target={_target_s:.2f}s, engine={el_s:.2f}s, wait={rem:.2f}s ({_clk_reason})")

                    # Bullet 1p Resolution (1-Move Safe): khop nuoc du doan trong RAM (HIT + tu can bang)
                    # CHI dung nuoc du doan neu trung khop voi `bm` da qua Stockfish/Shield hoac nam trong Top-K an toan cua SF!
                    if is_bullet_1p_mode and opp_mv_obj is not None:
                        b_res = self.bullet_planner.resolve_opponent_move(b_an, opp_mv_obj, secs_left=s_left)
                        b_mv = b_res.get("move")
                        if b_res.get("status") == "HIT" and b_mv in b_an.legal_moves:
                            b_sign = 1.0 if b_an.turn == chess.WHITE else -1.0
                            b_cand = next((c for c in res.candidates if c.move == b_mv), None)
                            best_has_win_mate = (res.true_best_mate is not None and res.true_best_mate * b_sign > 0)
                            b_has_win_mate = (b_cand is not None and b_cand.mate is not None and b_cand.mate * b_sign > 0)
                            b_cp_loss = (
                                0.0 if (best_has_win_mate and b_has_win_mate)
                                else (99.0 if best_has_win_mate else (max(0.0, (res.true_best_ev - b_cand.eval_white) * b_sign) if b_cand else 99.0))
                            )
                            b_safe = (b_mv == bm) or (
                                b_cand is not None
                                and b_cp_loss <= 0.14
                                and (not ChessUtils.leaves_piece_hanging(b_an, b_mv))
                                and (b_cand.mate is None or b_cand.mate * b_sign > 0)
                            )
                            if b_safe:
                                bm = b_mv
                                rem = max(0.05, float(b_res["delay_s"]) - est_motor_s * 0.55)
                                urgency = _clamp(float(b_res.get("urgency", urgency)), 1.25, 1.88)
                                self.log("BULLET-1P", f"{b_res.get('log_tag', 'Khớp dự đoán')} -> {bm.uci()} ({rem:.2f}s)")
                            else:
                                self.log("BULLET-1P", f"Khớp dự đoán {b_mv.uci()} nhưng bị Khiên/SF chặn -> giữ nước chuẩn {bm.uci()}")
                        elif b_res.get("status") in ("MISS", "UNSAFE_CANCEL"):
                            rem = max(float(b_res.get("delay_s", 0.35)), min(rem, 0.85))
                            self.log("BULLET-1P", f"{b_res.get('log_tag', 'Sai dự đoán')} -> Hủy dự đoán cũ & đánh chuẩn theo thế cờ thực ({rem:.2f}s)")

                    self.auto_deadline = time.perf_counter() + rem + 2.6
                    alt_hover_now = getattr(self.analyzer, "last_alt_hover_move", None)
                    is_dbl_now = bool(getattr(self.analyzer, "last_blunder_double_take", False))
                    cursor_style_now = str(getattr(self.analyzer, "last_cursor_style", "normal") or "normal")
                    tempted_bad_now = str(getattr(self.analyzer, "last_tempted_bad_move", "") or "")
                    bark_now = str(getattr(self.analyzer, "last_bark_text", "") or "")
                    _lang_bark = (
                        _shiro_nim.normalize_chat_language(getattr(self, "chat_language", "en"))
                        if _shiro_nim is not None
                        else ("vi" if str(getattr(self, "chat_language", "en")).strip().lower() == "vi" else "en")
                    )
                    if _lang_bark == "en":
                        if bark_now and _shiro_nim is not None and not _shiro_nim.contains_vietnamese_text(bark_now):
                            self.signals.update_ui.emit({"bark_text": bark_now})
                    elif bark_now:
                        self.signals.update_ui.emit({"bark_text": bark_now})

                    def _auto(
                        fk=fkey, m=bm, v=ver, rw=rem, urg=urgency,
                        fast_rfx=is_fast_reflex, dbl_tk=is_dbl_now, alt_hm=alt_hover_now,
                        c_style=cursor_style_now, t_bad=tempted_bad_now,
                    ):
                        # [ARM v4.1] Recapture Snap nhanh; Tilted Flick chi tang toc vua phai khi con nhieu gio
                        if c_style == "recapture_snap":
                            rw = min(rw, 0.78)
                            urg = max(urg, 1.48)
                        elif c_style == "tilted_flick":
                            rw = min(rw, 1.85) if float(getattr(self, "virtual_secs_left", 180.0) or 180.0) >= 35.0 else min(rw, 0.65)
                            urg = max(urg, 1.38)
                        t_start = time.perf_counter()
                        t_mono_start = time.monotonic()
                        # [TALK-THEN-MOVE] Buoc 2: Chot cung nuoc `m` xong -> stream suy nghi Qwen4 (max 3.5s) -> moi ha quan
                        user_msg_now = str(getattr(self, "_pending_user_chat", "") or "")
                        if user_msg_now:
                            self._pending_user_chat = ""
                        secs_left_now = float(getattr(self, "virtual_secs_left", 180.0) or 180.0)
                        if _shiro_nim is not None and getattr(self, "ai_chat_enabled", True):
                            cfg_now = load_config()
                            api_k_now = _shiro_nim.resolve_nvidia_api_key(cfg_now)
                            opp_prob_now = float(getattr(self.analyzer, "_last_opp_prob", 0.0) or 0.0)
                            opp_drop_now = float(getattr(self.analyzer, "_last_opp_eval_drop", 0.0) or 0.0)
                            trap_info = _shiro_nim.detect_sweet_trap(opp_prob_now, opp_drop_now)
                            mem_ret_now = float(getattr(self.analyzer, "last_memory_retention", 0.0) or 0.0)
                            mem_motif_now = str(getattr(self.analyzer, "last_memory_motif_tag", "") or "")
                            with self.board_lock:
                                _b_cog = self.board.copy(stack=False)
                                _full_hist_uci = [mv.uci() for mv in self.board.move_stack]
                            kz_info = _shiro_nim.extract_king_zone_chunk(_b_cog)
                            mem_cue = _shiro_nim.classify_fading_memory(
                                mem_ret_now,
                                motif_label=mem_motif_now,
                                is_king_zone_chunk=bool(kz_info.get("danger_score", 0.0) >= 4.2 and mem_motif_now in ("king_safety", "back_rank")),
                            )
                            if mem_cue.get("extra_pause_s", 0.0) > 0.0:
                                rw = rw + float(mem_cue["extra_pause_s"])
                            facet_name_now = "TRICKSTER"
                            plan_status_now = "NONE"
                            if_line_now = ""
                            if _shiro_fp is not None:
                                _opp_uci_plan = _full_hist_uci[-1] if _full_hist_uci else ""
                                _prev_plan = getattr(self, "active_plan", None)
                                _fu_uci = getattr(_prev_plan, "followup_bot_uci", "") if _prev_plan is not None else ""
                                _fu_legal = False
                                if _fu_uci:
                                    try:
                                        _fu_legal = chess.Move.from_uci(_fu_uci) in _b_cog.legal_moves
                                    except Exception:
                                        _fu_legal = False
                                _eval_now = float(getattr(self.frame, "eval_score", 0.0) or 0.0)
                                _p_cont = _shiro_fp.evaluate_plan_continuity(
                                    _prev_plan,
                                    opp_move_uci=_opp_uci_plan,
                                    is_followup_legal=_fu_legal,
                                    followup_eval=_eval_now,
                                    opp_eval_jump=opp_drop_now,
                                    opp_hung_major=(opp_drop_now >= 3.0),
                                )
                                plan_status_now = str(_p_cont.get("status", "NONE"))
                                rw = max(0.18, rw * float(_p_cont.get("tempo_mult", 1.0)) + float(_p_cont.get("extra_pause_s", 0.0)))
                                _nr_f = {}
                                if hasattr(self.analyzer.human_logic, "neural"):
                                    try:
                                        _nr_f = self.analyzer.human_logic.neural.get_readout() or {}
                                    except Exception:
                                        _nr_f = {}
                                _pieces_left = sum(
                                    1 for sq in chess.SQUARES
                                    if (pt := _b_cog.piece_type_at(sq)) and pt not in (chess.PAWN, chess.KING)
                                )
                                if getattr(self, "facet_controller", None) is not None:
                                    _f_state = self.facet_controller.update(
                                        dopamine=float(_nr_f.get("dopamine", 0.5)),
                                        cortisol=float(_nr_f.get("cortisol", 0.2)),
                                        adrenaline=float(_nr_f.get("adrenaline", 0.3)),
                                        yandere_spike=bool(_nr_f.get("yandere_spike", False)),
                                        yandere_refractory=bool(_nr_f.get("yandere_refractory", False)),
                                        plan_status=plan_status_now,
                                        is_endgame=(_pieces_left <= 6),
                                        eval_abs=abs(_eval_now),
                                    )
                                    facet_name_now = str(_f_state.get("facet", "TRICKSTER"))
                                    rw = max(0.18, rw * float(_f_state.get("tempo_mult", 1.0)))
                                    self.signals.update_ui.emit({
                                        "shiro_facet": (str(_f_state.get("badge_label", facet_name_now)), facet_name_now),
                                    })
                                self.active_plan = _shiro_fp.build_greedy_short_plan(
                                    _b_cog,
                                    m,
                                    max_ply=_shiro_fp.MAX_PLAN_PLY,
                                    current_eval=_eval_now,
                                    move_history_uci=_full_hist_uci,
                                )
                            milestone_tag_now = str(getattr(self.analyzer, "last_milestone_tag", "") or "")
                            try:
                                san_now = _b_cog.san(m)
                                is_cap_now = _b_cog.is_capture(m)
                                is_chk_now = _b_cog.gives_check(m)
                                is_cst_now = _b_cog.is_castling(m)
                                cap_pc_now = _b_cog.piece_at(m.to_square) if is_cap_now else None
                                is_big_cap_now = bool(cap_pc_now is not None and cap_pc_now.piece_type >= 2)
                            except Exception:
                                san_now, is_cap_now, is_chk_now, is_cst_now, is_big_cap_now = m.uci(), False, False, False, False
                            eval_now_cog = float(getattr(self.frame, "eval_score", 0.0) or 0.0)
                            prev_eval_cog = getattr(self, "_last_shiro_eval", None)
                            eval_swing_now = (eval_now_cog - float(prev_eval_cog)) if prev_eval_cog is not None else 0.0
                            prev_facet_cog = str(getattr(self, "_last_shiro_facet", "TRICKSTER") or "TRICKSTER")
                            facet_switched_now = facet_name_now != prev_facet_cog
                            yandere_spike_now = bool(facet_name_now == "YANDERE_BERSERK" and facet_switched_now)
                            is_peak_now = bool(
                                trap_info.get("is_sweet_trap")
                                or mem_cue.get("tier") != "NONE"
                                or bool(milestone_tag_now)
                                or plan_status_now in ("DISRUPTED", "OPPORTUNITY_OVERRIDE")
                                or dbl_tk
                                or bark_now
                                or c_style in ("memory_double_take", "muscle_memory_snap", "post_blunder_shock")
                            )
                            quiet_count_now = int(getattr(self, "_quiet_moves_since_shiro_talk", 0) or 0)
                            should_talk, _talk_rsn = _shiro_nim.should_invoke_shiro_llm(
                                ai_chat_enabled=True,
                                has_api_key=bool(api_k_now),
                                secs_left=secs_left_now,
                                planned_delay_s=rw,
                                is_recapture_or_premove=(c_style == "recapture_snap" or fast_rfx),
                                is_user_chat=bool(user_msg_now),
                                is_peak_event=is_peak_now,
                                is_big_capture=is_big_cap_now,
                                gives_check=is_chk_now,
                                eval_swing=eval_swing_now,
                                facet_switched=facet_switched_now,
                                yandere_spike=yandere_spike_now,
                                quiet_moves_since_last_talk=quiet_count_now,
                                quota_guard=self.shiro_quota,
                            )
                            self._last_shiro_eval = eval_now_cog
                            self._last_shiro_facet = facet_name_now
                            if not should_talk:
                                self._quiet_moves_since_shiro_talk = quiet_count_now + 1
                            else:
                                self._quiet_moves_since_shiro_talk = 0
                                lang_now = _shiro_nim.normalize_chat_language(getattr(self, "chat_language", cfg_now.get("chat_language", "en")))
                                board_fact_now = _shiro_nim.extract_caissa_lite_fact(_b_cog, m, lang=lang_now)
                                if _shiro_fp is not None and lang_now == "en":
                                    if_line_now = _shiro_fp.translate_if_line_en(board_fact_now, getattr(self, "active_plan", None))
                                mv_desc = _shiro_nim.describe_move_natural(
                                    san=san_now,
                                    uci=m.uci(),
                                    is_capture=is_cap_now,
                                    is_check=is_chk_now,
                                    is_castling=is_cst_now,
                                    lang=lang_now,
                                )
                                if lang_now == "en":
                                    if trap_info.get("is_sweet_trap"):
                                        ev_desc = "Player fell for a natural-looking trap (SWEET_TRAP)"
                                        self.log("COGNITIVE", f"SWEET_TRAP: Maia3={opp_prob_now:.2f}, drop=-{opp_drop_now:.1f}")
                                    elif mem_cue.get("tier") == "FADING_MEMORY":
                                        ev_desc = "Fading memory of a similar trap"
                                    elif mem_cue.get("tier") == "CLEAR_MEMORY":
                                        ev_desc = "Clear memory of an old trap"
                                    else:
                                        ev_desc = "Sharp trap/blunder spotted" if (dbl_tk or c_style == "memory_double_take") else "Peak game moment"
                                    kz_sum_now = str(kz_info.get("summary_en", kz_info.get("summary_vi", "")))
                                    fb_now = _shiro_nim.build_offline_shiro_reply(
                                        user_message=user_msg_now,
                                        tilt=self.analyzer.human_logic.soul.tilt,
                                        confidence=self.analyzer.human_logic.soul.confidence,
                                        fatigue=self.analyzer.human_logic.soul.fatigue,
                                        is_move_context=True,
                                        event_flag=str(trap_info.get("event_flag", "")),
                                        memory_tier=str(mem_cue.get("tier", "NONE")),
                                        memory_motif_label=str(mem_cue.get("motif_label", "")),
                                        milestone_tag=milestone_tag_now,
                                        board_fact=board_fact_now,
                                        if_line=if_line_now,
                                        eval_text=f"{eval_now_cog:+.2f}",
                                        eval_swing=eval_swing_now,
                                        move_desc=mv_desc,
                                        facet=facet_name_now,
                                        plan_status=plan_status_now,
                                        chat_language="en",
                                    )
                                else:
                                    if trap_info.get("is_sweet_trap"):
                                        ev_desc = "Anh vừa dính bẫy tâm lý người thật (SWEET_TRAP)"
                                        self.log("COGNITIVE", f"SWEET_TRAP: Maia3={opp_prob_now:.2f}, drop=-{opp_drop_now:.1f}")
                                    elif mem_cue.get("tier") == "FADING_MEMORY":
                                        ev_desc = "Ký ức mờ nhạt về thế cờ cũ"
                                    elif mem_cue.get("tier") == "CLEAR_MEMORY":
                                        ev_desc = "Nhớ rất rõ bẫy cũ này"
                                    else:
                                        ev_desc = "Phát hiện bẫy/lỗi đắt giá" if (dbl_tk or c_style == "memory_double_take") else "Cao trào ván đấu"
                                    kz_sum_now = str(kz_info.get("summary_vi", ""))
                                    fb_now = bark_now or _shiro_nim.build_offline_shiro_reply(
                                        user_message=user_msg_now,
                                        tilt=self.analyzer.human_logic.soul.tilt,
                                        confidence=self.analyzer.human_logic.soul.confidence,
                                        fatigue=self.analyzer.human_logic.soul.fatigue,
                                        is_move_context=True,
                                        event_flag=str(trap_info.get("event_flag", "")),
                                        memory_tier=str(mem_cue.get("tier", "NONE")),
                                        memory_motif_label=str(mem_cue.get("motif_label", "")),
                                        milestone_tag=milestone_tag_now,
                                        board_fact=board_fact_now,
                                        if_line=if_line_now,
                                        eval_text=f"{eval_now_cog:+.2f}",
                                        eval_swing=eval_swing_now,
                                        move_desc=mv_desc,
                                        facet=facet_name_now,
                                        plan_status=plan_status_now,
                                        chat_language="vi",
                                    )
                                # Move-First / Talk-Async:
                                # - Dong ho >= 60s & khong phai nuoc dau: cho toi da 1.8s truoc khi di quan
                                # - Dong ho < 60s hoac qua 1.8s: di quan NGAY, thread Cloud van chay nen toi 4.5s
                                try:
                                    start_ply_now = len(_b_cog.move_stack)
                                except Exception:
                                    start_ply_now = 0
                                sync_plan = _shiro_nim.compute_talk_sync_plan(
                                    secs_left_now, is_first_move=(start_ply_now <= 1)
                                )
                                done_ev = threading.Event()
                                _bg_kwargs = dict(
                                    event_desc=ev_desc,
                                    event_flag=str(trap_info.get("event_flag", "")),
                                    maia_trap_prob=float(trap_info.get("maia_prob", 0.0)),
                                    eval_drop=float(trap_info.get("eval_drop", 0.0)),
                                    memory_tier=str(mem_cue.get("tier", "NONE")),
                                    memory_retention=float(mem_cue.get("retention", 0.0)),
                                    memory_motif_label=str(mem_cue.get("motif_label", "")),
                                    king_zone_summary=kz_sum_now,
                                    board_fact=board_fact_now,
                                    milestone_tag=milestone_tag_now,
                                    decided_move_desc=mv_desc,
                                    facet=facet_name_now,
                                    if_line=if_line_now,
                                    plan_status=plan_status_now,
                                    user_message=user_msg_now,
                                    offline_fallback=fb_now,
                                    secs_left=secs_left_now,
                                    timeout_override=float(sync_plan["async_timeout_sec"]),
                                    abort_check=lambda sp=start_ply_now: (
                                        not self.running
                                        or self.game_finished_reported
                                        or (abs(len(self.board.move_stack) - sp) > 2 if hasattr(self, "board") else False)
                                    ),
                                )

                                def _bg_talk(kw=_bg_kwargs, ev=done_ev):
                                    try:
                                        self._run_shiro_talk_stream(**kw)
                                    finally:
                                        ev.set()

                                threading.Thread(target=_bg_talk, daemon=True).start()
                                if float(sync_plan["wait_budget_sec"]) > 0.0:
                                    done_ev.wait(timeout=float(sync_plan["wait_budget_sec"]))
                                stream_elapsed_s = max(0.0, time.monotonic() - t_mono_start)
                                rem_after_stream = _shiro_nim.compute_post_stream_wait_sec(
                                    rw, stream_elapsed_s, min_natural_s=_shiro_nim.MIN_NATURAL_TIME_SEC
                                )
                                t_start = time.perf_counter()
                                # Respect HumanThinkClock v4.6 target instead of crushing every move to <= 2.2s
                                if secs_left_now < 15.0:
                                    rw = min(rem_after_stream, 0.75)
                                elif secs_left_now < 45.0:
                                    rw = min(rem_after_stream, 2.2)
                                elif secs_left_now < 90.0:
                                    rw = min(rem_after_stream, 5.5)
                                else:
                                    rw = min(rem_after_stream, 14.0)
                        te = t_start + rw
                        did_hover = False
                        did_alt_fidget = False
                        did_dbl_hover = False
                        did_mem_dt = False
                        did_sketch_arrow = False
                        sketch_at = t_start + rw * random.uniform(0.28, 0.50)
                        alt_at = t_start + rw * random.uniform(0.22, 0.44)
                        dbl_at = t_start + rw * random.uniform(0.42, 0.62)
                        hover_at = t_start + rw * random.uniform(0.55, 0.80)
                        while time.perf_counter() < te:
                            if not self.running or not self.auto_play or getattr(self, 'is_auto_hidden', False) or self.analysis_version != v or self.game_finished_reported:
                                return
                            now_t = time.perf_counter()
                            # [ARROWS] Sketch 1-2 Chess.com/Lichess intent arrows via safe right-drag when clock >= 45s
                            if (
                                (not did_sketch_arrow)
                                and (not fast_rfx)
                                and rw >= 1.65
                                and now_t >= sketch_at
                                and (not is_left_mouse_down())
                                and (not bool(getattr(self, "lichess_gate_enabled", False)))
                                and bool(load_config().get("sketch_arrows_enabled", True))
                                and float(getattr(self, "virtual_secs_left", 180.0) or 180.0) >= 45.0
                                and _phantom_bridge is not None
                                and hasattr(_phantom_bridge, "sketch_intent_arrows")
                                and self.browser_detector.is_chess_context_active()
                            ):
                                did_sketch_arrow = True
                                _arr_pairs = [(m.uci()[:2], m.uci()[2:4])]
                                if alt_hm is not None and hasattr(alt_hm, "uci") and alt_hm.uci() != m.uci():
                                    _arr_pairs.append((alt_hm.uci()[:2], alt_hm.uci()[2:4]))
                                _prev_am = getattr(self, "auto_moving", False)
                                self.auto_moving = True
                                try:
                                    _ok_a, _rsn_a, _tag_a = _phantom_bridge.sketch_intent_arrows(
                                        HumanAutoPlayer,
                                        _arr_pairs,
                                        self.frame.get_board_screen_roi(),
                                        self.flipped,
                                        secs_left=float(getattr(self, "virtual_secs_left", 180.0) or 180.0),
                                        lichess_gate_enabled=bool(getattr(self, "lichess_gate_enabled", False)),
                                        abort_check=lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported,
                                        on_safety_trip=self._trip_safety_lock,
                                    )
                                    self.log("ARROWS", f"Right-click intent arrows: ok={_ok_a} ({_rsn_a}) {_tag_a}")
                                finally:
                                    self.auto_moving = _prev_am
                            # [ARM v4.1] Memory Double-Take: re ve nuoc xau cu & khang 0.7..1.1s
                            if c_style == "memory_double_take" and t_bad and (not did_mem_dt) and now_t >= (t_start + min(0.25, rw * 0.35)) and (not is_left_mouse_down()):
                                did_mem_dt = True
                                if _phantom_bridge is not None and hasattr(_phantom_bridge, "execute_memory_double_take_hover"):
                                    _phantom_bridge.execute_memory_double_take_hover(
                                        HumanAutoPlayer, t_bad, self.frame.get_board_screen_roi(), self.flipped,
                                        pause_sec_range=(0.70, 1.10),
                                        abort_check=lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported,
                                        on_safety_trip=self._trip_safety_lock,
                                    )
                            # Chay Blunder Double-Take TRONG cua so cho (khong cong don them 0.7s sau khi cho xong!)
                            if dbl_tk and (not did_dbl_hover) and rw >= 0.55 and now_t >= dbl_at and (not is_left_mouse_down()):
                                did_dbl_hover = True
                                if _phantom_bridge is not None:
                                    _phantom_bridge.execute_blunder_double_take_hover(
                                        HumanAutoPlayer, m, self.frame.get_board_screen_roi(), self.flipped,
                                        lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported
                                    )
                            if (not fast_rfx) and (not did_alt_fidget) and rw >= 1.75 and now_t >= alt_at and (not is_left_mouse_down()):
                                did_alt_fidget = True
                                if _phantom_bridge is not None and random.random() < 0.65:
                                    _phantom_bridge.execute_thinking_micro_behaviors(
                                        HumanAutoPlayer, alt_hm, self.frame.get_board_screen_roi(), self.flipped,
                                        lambda: not self.running or not self.auto_play or self.analysis_version != v
                                    )
                            if (not fast_rfx) and (not dbl_tk) and (not did_hover) and rw >= 1.95 and now_t >= hover_at and (not is_left_mouse_down()):
                                did_hover = True
                                if random.random() < 0.38:
                                    HumanAutoPlayer.pre_hover_near_move(
                                        m, self.frame.get_board_screen_roi(), self.flipped,
                                        lambda: not self.running or not self.auto_play or self.analysis_version != v
                                    )
                            time.sleep(0.018)

                        w_mouse = time.perf_counter() + 2.5
                        while is_left_mouse_down() and time.perf_counter() < w_mouse:
                            if not self.running or not self.auto_play or self.analysis_version != v:
                                return
                            time.sleep(0.03)

                        my_c_now = chess.BLACK if self.flipped else chess.WHITE
                        with self.board_lock:
                            if self.board.turn != my_c_now or self.analysis_version != v or self.game_finished_reported:
                                return

                        # [SAFETY LOCK 4B] Vision Sanity Guard NGAY TRUOC KHI CLICK
                        roi_guard = self.frame.get_board_screen_roi()
                        ok_vis, mis_vis, rsn_vis = self._verify_live_vision_before_click(roi_guard)
                        if not ok_vis:
                            self._trip_safety_lock(f"vision_guard:{rsn_vis}({mis_vis})")
                            return

                        for attempt in range(2):
                            if not self.running or not self.auto_play or getattr(self, 'is_auto_hidden', False) or self.analysis_version != v or self.game_finished_reported:
                                return
                            roi_now = self.frame.get_board_screen_roi()
                            self.auto_moving = True
                            try:
                                # Lan thu 2 (attempt > 0) ep sang click-click giua tam o, bo overshoot de an 100%!
                                ok_mv = HumanAutoPlayer.execute_human_move(
                                    m, roi_now, self.flipped,
                                    lambda: not self.running or not self.auto_play or self.analysis_version != v or self.game_finished_reported,
                                    urgency=urg,
                                    force_click=(attempt > 0),
                                )
                                if not ok_mv:
                                    self.last_auto_fen = ""
                                    time.sleep(0.08)
                                    continue

                                moved_ok = False
                                settled_obs = None
                                try:
                                    with mss.mss() as sct_chk:
                                        for _ in range(5):
                                            time.sleep(0.055)
                                            img_chk = cv2.cvtColor(np.array(sct_chk.grab(roi_now)), cv2.COLOR_BGRA2BGR)
                                            obs_chk = self.vision.observe(img_chk, self.flipped)
                                            if obs_chk and float(obs_chk.occ_prob[m.from_square]) <= 0.48:
                                                moved_ok = True
                                                if float(obs_chk.occ_prob[m.to_square]) >= 0.48:
                                                    settled_obs = obs_chk
                                                    break
                                except Exception:
                                    pass

                                if moved_ok:
                                    self.last_auto_fen = fk
                                    with self.board_lock:
                                        if self.board.turn == my_c_now and m in self.board.legal_moves:
                                            self.board.push(m)
                                            valid_obs = settled_obs if (settled_obs and _mismatch(_board_state(self.board), settled_obs.state) == 0) else None
                                            self._commit_board(self.board, valid_obs)
                                    self.request_analysis(self.board_snapshot.copy(), prefix=f"[Auto đã đi {m.uci()}]")
                                    break
                                else:
                                    self.last_auto_fen = ""
                                    if attempt == 0:
                                        self.log("AUTO-RETRY", f"Lần 1 chưa ăn vào web -> Ép sang Click-Click khóa tâm cho {m.uci()}...")
                                    else:
                                        self.log("AUTO-RETRY", f"Lần 2 (Click-Click) chưa thấy bàn cờ đổi cho {m.uci()} -> Nhường chu kỳ quét kế tiếp.")
                                    time.sleep(0.09)
                            finally:
                                self.auto_moving = False
                    threading.Thread(target=_auto, daemon=True).start()

    def scan_loop(self):
        sct = prev_gray = cand_state = None
        stable = mis = streak = fps_c = 0
        cand_since = 0.0
        fps_t0 = last_obs_t = last_resign_chk_t = time.perf_counter()
        board_aligned_cache = True

        while self.running:
            try:
                if not getattr(self, "is_on_chess_site", False) or getattr(self, "is_auto_hidden", False):
                    prev_gray = None
                    stable = streak = mis = 0
                    time.sleep(0.12)
                    continue

                if sct is None:
                    sct = mss.mss()

                if self.need_autosnap:
                    self.need_autosnap = False
                    r = BoardVision.auto_find_chessboard_on_screen()
                    self.signals.update_ui.emit({
                        "snap_rect": r,
                        "status_text": "Đã tự bắt khung 8x8! Bấm [⚡ Đồng bộ]." if r else "Không tìm thấy bàn cờ, hãy kéo khung bằng tay."
                    })
                    time.sleep(0.1)
                    continue

                roi = self.frame.get_board_screen_roi()
                if roi["width"] < 120 or roi["height"] < 120:
                    time.sleep(0.08)
                    continue
                try:
                    frame_bgr = cv2.cvtColor(np.array(sct.grab(roi)), cv2.COLOR_BGRA2BGR)
                except Exception:
                    try:
                        if sct is not None:
                            sct.close()
                    except Exception:
                        pass
                    sct = mss.mss()
                    time.sleep(0.1)
                    continue

                gray = cv2.cvtColor(cv2.resize(frame_bgr, (256, 256), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2GRAY)
                fps_c += 1
                now = time.perf_counter()
                if now - fps_t0 >= 0.8:
                    self.current_fps, fps_c, fps_t0 = fps_c / (now - fps_t0), 0, now

                # 1. Xử lý khi người dùng bấm [⚡ Đồng bộ]
                if self.need_calibrate:
                    self.need_calibrate = self.need_resync = self.need_force_my_turn = False
                    self.is_auto_hidden = False
                    t0 = time.perf_counter()
                    ok, flip, mb, msg = self.vision.calibrate_from_board(frame_bgr)
                    self.last_vision_ms = (time.perf_counter() - t0) * 1000.0
                    if ok:
                        self.flipped = flip
                        obs = self.vision.observe(frame_bgr, self.flipped)
                        if not self._adopt_clip_fen(obs):
                            self._commit_board(mb, obs, clear_hist=True)
                        self.last_auto_fen = ""
                        self.last_premove_fen = ""
                        self.bullet_planner.reset()
                        self._last_req_key = None
                        self.analyzer.clear_hash_on_new_game()
                        self._eval_cache.clear()
                        self.move_review_history.clear()
                        self._game_phase_stats.clear()
                        self._game_mistake_candidates.clear()
                        self.last_clock_tick = time.perf_counter()
                        self.my_turn_stuck_t0 = None
                        self.auto_deadline = 0.0
                        self.game_finished_reported = False
                        self.resign_streak = 0
                        self._fair_play_seq += 1
                        self._last_turn_change_ts = time.perf_counter()
                        self._last_fp_bot_ply = -1
                        self._last_fp_player_ply = -1
                        if self.fair_play_monitor is not None:
                            _fp_sync_rst = self.fair_play_monitor.reset(f"match-{self._fair_play_seq}")
                            self.signals.update_ui.emit({"fair_play_snapshot": _fp_sync_rst})
                        self._sync_clock_immediate(sct, roi, is_new_game=True)
                        self.signals.update_ui.emit({
                            "stealth_hidden": False,
                            "flipped": self.flipped, "vision_state": self.last_obs_state,
                            "opp_last_move": None, "opp_sym": "",
                            "show_grid": False, "status_text": msg
                        })
                        self.request_analysis(self.board_snapshot.copy(), prefix="[Đã bắt đầu]")
                    else:
                        self.signals.update_ui.emit({"stealth_hidden": False, "status_text": msg})
                    prev_gray, stable, streak, mis = gray, 0, 0, 0
                    board_aligned_cache = True
                    continue

                if not self.vision.is_calibrated:
                    time.sleep(0.08)
                    continue

                # 2. Tính độ biến thiên khung hình trước để tránh chạy Vision nặng khi màn hình đứng yên
                frame_diff = float(np.mean(cv2.absdiff(gray, prev_gray))) if prev_gray is not None else 99.0
                prev_gray = gray

                if frame_diff > 0.75 or (now - last_obs_t) >= 0.8:
                    board_aligned_cache = self.vision.check_board_alignment(frame_bgr)
                if not board_aligned_cache:
                    self.my_turn_stuck_t0 = None
                    time.sleep(0.07)
                    continue

                snap_now = self.board_snapshot
                my_c = chess.BLACK if self.flipped else chess.WHITE
                is_my_turn_now = (snap_now.turn == my_c)
                is_game_over_now = snap_now.is_game_over() or self.game_finished_reported

                if not is_game_over_now and not self.auto_moving and not is_left_mouse_down():
                    if is_my_turn_now and self.auto_play:
                        if self.my_turn_stuck_t0 is None:
                            self.my_turn_stuck_t0 = now
                        elif now > max(self.my_turn_stuck_t0 + 5.5, getattr(self, "auto_deadline", 0.0) + 2.5):
                            self.my_turn_stuck_t0 = now
                            self.last_auto_fen = ""
                            self.log("AUTO-RECOVERY", "Quá hạn ở lượt mình chưa đi quân -> Tự động kích hoạt đánh lại!")
                            self.request_analysis(snap_now.copy(), prefix="[Tự đánh lại]")
                    else:
                        self.my_turn_stuck_t0 = None
                        if self.auto_play and not is_my_turn_now and getattr(self, "virtual_secs_left", 180.0) > 25.0 and not getattr(self, "_drift_busy", False) and now >= getattr(self, "next_idle_drift_t", 0.0):
                            self.next_idle_drift_t = now + random.uniform(8.0, 16.0)
                            if random.random() < 0.35:
                                self._drift_busy = True
                                def _run_drift(r_box=roi):
                                    try:
                                        HumanAutoPlayer.ambient_idle_drift(
                                            r_box,
                                            lambda: not self.running or not self.auto_play or self.auto_moving or is_left_mouse_down() or (self.board_snapshot.turn == (chess.BLACK if self.flipped else chess.WHITE))
                                        )
                                    finally:
                                        self._drift_busy = False
                                threading.Thread(target=_run_drift, daemon=True).start()

                # 3. Xử lý khi đồng bộ lại giữa ván
                if self.need_resync or self.need_force_my_turn:
                    self.need_resync = self.need_force_my_turn = False
                    obs = self.vision.observe(frame_bgr, self.flipped)
                    if obs and self.vision.is_orientation_inverted(obs):
                        self.flipped = not self.flipped
                        my_c = chess.BLACK if self.flipped else chess.WHITE
                        obs = self.vision.observe(frame_bgr, self.flipped)
                        self.signals.update_ui.emit({"flipped": self.flipped})
                    if obs:
                        if not self._adopt_clip_fen(obs):
                            with self.board_lock:
                                b_try = self.board.copy()
                                b_try.turn = not my_c
                                b_try.ep_square = None
                                seq = self._find_best_transition_from_board(b_try, obs)
                                if seq and all(m in b_try.legal_moves and (b_try.push(m) or True) for m in seq) and _mismatch(_board_state(b_try), obs.state) == 0:
                                    self.board = b_try
                                else:
                                    self._manual_resync(obs, allow_hint=True)
                                if _mismatch(START_STATE, obs.state) > 0:
                                    hw_hl = _popcount(obs.highlight_bb & obs.white_bb) if obs.highlight_bb else 0
                                    hb_hl = _popcount(obs.highlight_bb & obs.black_bb) if obs.highlight_bb else 0
                                    empty_hl = _popcount(obs.highlight_bb & ~(obs.white_bb | obs.black_bb)) if obs.highlight_bb else 0
                                    if empty_hl >= 1 and (hw_hl + hb_hl) == 1:
                                        self.board.turn = chess.BLACK if hw_hl == 1 else chess.WHITE
                                    else:
                                        self.board.turn = my_c
                                    if self.board.status() & chess.STATUS_OPPOSITE_CHECK:
                                        self.board.turn = not self.board.turn
                                    self.board.ep_square = None
                                self._commit_board(self.board, obs)
                        self._sync_clock_immediate(sct, roi, is_new_game=False)
                        self.signals.update_ui.emit({"vision_state": obs.state, "show_grid": False})
                        self.last_auto_fen = ""
                        self.last_premove_fen = ""
                        self.bullet_planner.reset()
                        self._last_req_key = None
                        self.request_analysis(self.board_snapshot.copy(), prefix="[⚡ Đã đồng bộ]")
                    streak = 0
                    continue

                if is_left_mouse_down() or self.auto_moving:
                    stable = streak = 0
                    time.sleep(0.04)
                    continue

                if frame_diff > 1.2:
                    stable = streak = 0
                    time.sleep(0.03)
                    continue
                stable += 1
                if stable < 2:
                    time.sleep(0.03)
                    continue

                # 4. Cập nhật đồng hồ (Lọc trung vị OCR + Hiển thị chế độ Auto phát hiện được)
                now_clk = time.perf_counter()
                dt_clk = max(0.0, now_clk - getattr(self, "last_clock_tick", now_clk))
                self.last_clock_tick = now_clk
                if is_my_turn_now and not is_game_over_now and len(snap_now.move_stack) >= 2:
                    self.virtual_secs_left = max(1.0, getattr(self, "virtual_secs_left", 180.0) - dt_clk)
                self._clock_roi_shared = roi

                # NGẮT MẠCH KHUNG HÌNH TĨNH: Tiết kiệm 75% CPU khi bàn cờ đang đứng yên
                if stable >= 4 and streak == 0 and frame_diff <= 0.65 and (now - last_obs_t) < 0.45:
                    time.sleep(0.045)
                    continue
                last_obs_t = now

                if not self.game_finished_reported and len(snap_now.move_stack) >= 2 and (now - last_resign_chk_t) >= 0.30:
                    last_resign_chk_t = now
                    resign_info = self.vision.detect_king_resign_or_flag_ex(frame_bgr, snap_now, self.flipped)
                    if resign_info is not None:
                        conf_lvl = resign_info.get("confidence", "medium")
                        req_streak = 1 if conf_lvl == "high" else (3 if conf_lvl == "overlay" else 2)
                        self.resign_streak += 1
                        if self.resign_streak >= req_streak:
                            self.analysis_version += 1
                            self._report_game_over_history(snap_now.copy(), resign_info["reason"])
                    else:
                        self.resign_streak = 0

                # 5. Quan sát bàn cờ (Chỉ gọi 1 lần mỗi lượt nhờ cache _grid_features)
                t_v = time.perf_counter()
                obs = self.vision.observe(frame_bgr, self.flipped)
                self.last_vision_ms = (time.perf_counter() - t_v) * 1000.0
                if not obs:
                    time.sleep(0.03)
                    continue

                if self.vision.is_orientation_inverted(obs):
                    self.flipped = not self.flipped
                    obs = self.vision.observe(frame_bgr, self.flipped)
                    self.log("ORIENT", f"Phát hiện ngược chiều bàn cờ -> Tự động lật sang cầm {'ĐEN' if self.flipped else 'TRẮNG'}!")
                    self._manual_resync(obs, allow_hint=False)
                    self.signals.update_ui.emit({"flipped": self.flipped, "vision_state": obs.state, "opp_last_move": None, "opp_sym": ""})
                    self.request_analysis(self.board_snapshot.copy(), prefix=f"[Tự lật chiều - Cầm {'ĐEN' if self.flipped else 'TRẮNG'}]")
                    streak = 0
                    continue

                if obs.state != self.last_obs_state:
                    self.last_obs_state = obs.state
                    self.signals.update_ui.emit({"vision_state": obs.state})

                cur_board_state = _board_state(snap_now)
                if _mismatch(cur_board_state, obs.state) == 0:
                    if self.confirmed_obs is None or self.confirmed_obs.state != obs.state:
                        self._commit_board(self.board, obs)
                    streak = 0
                    cand_state = obs.state
                    time.sleep(0.035)
                    continue

                if obs.state == cand_state:
                    streak += 1
                else:
                    streak = 1
                    cand_state = obs.state
                    cand_since = now
                if streak < 2 or (now - cand_since) < 0.13:
                    time.sleep(0.025)
                    continue

                if self._check_undo_or_new_game(obs, frame_bgr):
                    streak = 0
                    cand_since = now
                    time.sleep(0.03)
                    continue

                # Piece-Count Invariant Guard: Chan popup/chuot che/animation lam hong ban co noi bo
                delta_pieces = _popcount(obs.white_bb | obs.black_bb) - _popcount(snap_now.occupied)
                if delta_pieces > 0 or delta_pieces <= -3:
                    streak = 0
                    cand_since = now
                    time.sleep(0.04)
                    continue

                if _mismatch(START_STATE, obs.state) > 0 and (seq := self._find_best_transition(obs)):
                    with self.board_lock:
                        for m in seq:
                            if m in self.board.legal_moves:
                                self.board.push(m)
                        self._commit_board(self.board, obs)
                    self.my_turn_stuck_t0 = now
                    streak = 0
                    cand_since = now
                    self.log("MOVE", f"Bắt nước đi chuẩn: {' -> '.join(m.uci() for m in seq)}")
                    self.request_analysis(self.board_snapshot.copy())
                    time.sleep(0.03)
                    continue

                if streak >= 14:
                    self._manual_resync(obs, allow_hint=True)
                    if _mismatch(_board_state(self.board), obs.state) == 0:
                        streak = 0
                        self.log("AUTO-SYNC", "Tự động đồng bộ lại Bàn cờ nội bộ theo Camera!")
                        self.request_analysis(self.board_snapshot.copy())

                time.sleep(0.03)
            except Exception as e:
                self.log("ERROR", f"Lỗi quét: {e!r}")
                time.sleep(0.15)


class _LocalOllamaLifecycle:
    """Start local Ollama silently with ChessAssistant and terminate the spawned tree on exit."""

    def __init__(self):
        self._proc = None
        self._lock = threading.Lock()
        self._started_by_us = False
        self._exe_path = ""
        self._host_port = "127.0.0.1:11434"

    @staticmethod
    def _parse_local_host_port(url: str) -> tuple[str, int] | None:
        try:
            from urllib.parse import urlparse
            parsed = urlparse(str(url or "http://127.0.0.1:11434").strip())
            host = (parsed.hostname or "").lower()
            if host not in ("127.0.0.1", "localhost", "::1"):
                return None
            port = int(parsed.port or (443 if parsed.scheme == "https" else 80))
            return ("127.0.0.1" if host == "localhost" else host, port)
        except Exception:
            return None

    @staticmethod
    def _is_port_open(host: str, port: int, timeout_s: float = 0.25) -> bool:
        import socket
        try:
            with socket.create_connection((host, port), timeout=timeout_s):
                return True
        except OSError:
            return False

    @staticmethod
    def _find_ollama_exe(cfg: dict) -> str:
        cands = []
        cfg_exe = str((cfg or {}).get("ollama_exe_path") or "").strip()
        if cfg_exe:
            cands.append(cfg_exe)
        parent_dir = os.path.dirname(os.path.abspath(BASE_DIR))
        cands.append(os.path.join(parent_dir, "Ollama", "ollama.exe"))
        cands.append(os.path.join(BASE_DIR, "Ollama", "ollama.exe"))
        which_exe = shutil.which("ollama")
        if which_exe:
            cands.append(which_exe)
        for p in cands:
            if p and os.path.isfile(p):
                return os.path.abspath(p)
        return ""

    def start_if_needed(self, cfg: dict | None = None, log_fn=None) -> bool:
        cfg = cfg if isinstance(cfg, dict) else load_config()
        provider = str(os.environ.get("SHIRO_LLM_PROVIDER") or cfg.get("llm_provider") or "local").strip().lower()
        if provider != "local":
            return False
        local_url = str(os.environ.get("SHIRO_LOCAL_LLM_URL") or cfg.get("local_llm_url") or "http://127.0.0.1:11434").strip()
        hp = self._parse_local_host_port(local_url)
        if hp is None:
            return False
        host, port = hp
        self._host_port = f"{host}:{port}"

        with self._lock:
            if self._proc is not None and self._proc.poll() is None:
                return True
            if self._is_port_open(host, port):
                if log_fn:
                    try:
                        log_fn("OLLAMA", f"Local Ollama đã chạy sẵn tại {self._host_port} (không tự tắt khi thoát).")
                    except Exception:
                        pass
                return True
            exe_path = self._find_ollama_exe(cfg)
            if not exe_path:
                return False
            self._exe_path = exe_path
            env = os.environ.copy()
            env["OLLAMA_HOST"] = self._host_port
            local_models = os.path.join(os.path.dirname(exe_path), "models")
            if os.path.isdir(local_models):
                env["OLLAMA_MODELS"] = local_models
            flags = 0
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
            try:
                self._proc = subprocess.Popen(
                    [exe_path, "serve"],
                    cwd=os.path.dirname(exe_path),
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags,
                )
                self._started_by_us = True
                if log_fn:
                    try:
                        log_fn("OLLAMA", f"Đã tự bật Ollama ngầm ({exe_path}) tại {self._host_port} — sẽ tự tắt khi thoát app.")
                    except Exception:
                        pass
                return True
            except Exception as exc:
                self._proc = None
                self._started_by_us = False
                if log_fn:
                    try:
                        log_fn("OLLAMA", f"Không thể tự bật Ollama: {exc}")
                    except Exception:
                        pass
                return False

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            started_by_us = self._started_by_us
            self._proc = None
            self._started_by_us = False
        if not started_by_us or proc is None:
            return
        try:
            if proc.poll() is not None:
                return
            if os.name == "nt":
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                try:
                    subprocess.run(
                        ["taskkill", "/T", "/F", "/PID", str(proc.pid)],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=4.0,
                        creationflags=flags,
                        check=False,
                    )
                except Exception:
                    pass
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2.0)
                except Exception:
                    proc.kill()
        except Exception:
            pass


_OLLAMA_LIFECYCLE = _LocalOllamaLifecycle()


if __name__ == "__main__":
    import atexit
    cleanup_orphaned_mei_temp()
    if os.name == "nt":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("PhantomChess.Assistant.v41")
        except Exception:
            pass
    app = QApplication(sys.argv)
    canvas = BoardCanvasOverlay()
    log_drawer = LogDrawerWindow()
    frame = GlassFrameWindow(canvas, log_drawer)
    if _phantom_bridge is not None and hasattr(_phantom_bridge, "apply_phantom_app_icon"):
        _phantom_bridge.apply_phantom_app_icon(app, frame, log_drawer)
    frame.show()
    if hasattr(frame, "_toggle_log") and not log_drawer.isVisible():
        frame._toggle_log()
    controller = AssistantController(frame, log_drawer)
    atexit.register(_OLLAMA_LIFECYCLE.stop)
    _OLLAMA_LIFECYCLE.start_if_needed(load_config(), log_fn=controller.log)

    def _shutdown_all():
        try:
            controller.shutdown()
        finally:
            _OLLAMA_LIFECYCLE.stop()

    app.aboutToQuit.connect(_shutdown_all)
    sys.exit(app.exec())
