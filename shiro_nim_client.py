# -*- coding: utf-8 -*-
"""
shiro_nim_client.py — Cloud Talk-Then-Move client cho Kurogane Shiro
Su dung NVIDIA NIM (`https://integrate.api.nvidia.com/v1/chat/completions`)
voi model `qwen/qwen4-35b-a3b` (0% tai GPU/RAM may cuc bo, 0 thu vien ngoai).

Quy tac song con:
  1. LUON tat Reasoning/Thinking:
       chat_template_kwargs = {"enable_thinking": False}
       reasoning_effort = "none"
     -> chong treo 30 giay!
  2. max_tokens=90, temperature=0.75, stream=True -> phan hoi 1-2 cau (25-40 tu).
  3. 3 chot chan bao ve:
       - Smart Bypass: bo qua khi dong ho < 15s, an lai/premove < 0.4s,
         hoac nuoc chuyen tiep yen tinh (~40% tan suat tu noi; 100% uu tien khi anh chat).
       - Hard Timeout 3.5s: qua han la cat ngay, ha quan & fallback Offline v4.1.
       - Sliding rate-limit guard (~36 req/phut) giu duoi tran ~40 req/phut cua NVIDIA NIM.
  4. API key: doc tu bien moi truong `NVIDIA_API_KEY` truoc, fallback `chess_overlay_config.json["nvidia_api_key"]`.
     TUYET DOI khong hardcode key.
"""

from collections import deque
import http.client
import json
import logging
import os
import random
import re
import threading
import time
from typing import Callable, Optional
from urllib.parse import urlparse

try:
    import shiro_facets_plan as _shiro_fp  # type: ignore
except Exception:
    _shiro_fp = None

try:
    import shiro_commentary_director as _shiro_cd  # type: ignore
except Exception:
    _shiro_cd = None

_NIM_LOGGER = logging.getLogger("shiro_nim_client")

NVIDIA_NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
DEFAULT_NIM_MODELS: tuple[str, ...] = (
    "nvidia/nemotron-3.5-lightning-30b-a3b",
    "nvidia/nemotron-3.5-bolt-e4b",
    "nvidia/nemotron-3.5-super-vl-120b-a12b",
)
SHIRO_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
LOCAL_LLM_DEFAULT_URL = "http://127.0.0.1:11434"
DEFAULT_LOCAL_MODEL = "qwen3.5:4b"
LOCAL_PROBE_TIMEOUT_SEC = 0.25
LOCAL_LLM_PROBE_TIMEOUT_SEC = 1.5
LOCAL_LLM_TTFT_TIMEOUT_SEC = 5.5
LOCAL_LLM_HARD_TIMEOUT_SEC = 6.0
LOCAL_LLM_WARM_TIMEOUT_SEC = 10.0
LOCAL_LLM_COLD_TIMEOUT_SEC = 24.0
RECENT_LINES_BUFFER_SIZE = 20
LOCAL_PROMPT_RECENT_LINES_MAX = 8
_PERSISTED_RECENT_LINES_FILE = "shiro_recent_lines.json"


def load_persisted_recent_lines(base_dir: str = "", max_items: int = RECENT_LINES_BUFFER_SIZE) -> list[str]:
    """Load persisted spoken lines ring buffer so Shiro avoids repeats across games/restarts."""
    try:
        folder = base_dir or os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(folder, _PERSISTED_RECENT_LINES_FILE)
        if not os.path.isfile(path):
            return []
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            return []
        out: list[str] = []
        for item in data:
            s = re.sub(r"\s+", " ", str(item or "")).strip()[:80]
            if s and s not in out:
                out.append(s)
            if len(out) >= max(1, int(max_items)):
                break
        return out
    except Exception:
        return []


def save_persisted_recent_lines(lines: list[str], base_dir: str = "", max_items: int = RECENT_LINES_BUFFER_SIZE) -> None:
    """Persist spoken lines ring buffer safely without altering memory.db schema."""
    try:
        folder = base_dir or os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(folder, _PERSISTED_RECENT_LINES_FILE)
        clean: list[str] = []
        for item in lines:
            s = re.sub(r"\s+", " ", str(item or "")).strip()[:80]
            if s and s not in clean:
                clean.append(s)
            if len(clean) >= max(1, int(max_items)):
                break
        tmp_path = path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            json.dump(clean, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        pass
LOCAL_LLM_KEEP_ALIVE = "30m"
LOCAL_LLM_NUM_CTX = 2048
LOCAL_TOKEN_CEILING = 380
LOCAL_LLM_STREAM_TOKEN_CEILING = 960
LOCAL_CHAT_MIN_INTERVAL_SEC = 1.5
LLM_PROVIDERS: tuple[str, ...] = ("local", "offline")
MODEL_COOLDOWN_SEC = 180.0
TTFT_TIMEOUT_SEC = 2.2
FAILOVER_HTTP_STATUSES = frozenset({202, 429, 500, 502, 503, 504})
HARD_TIMEOUT_SEC = 3.5
MOVE_WAIT_BUDGET_SEC = 1.8
ASYNC_TALK_TIMEOUT_SEC = 4.5
MOVE_FIRST_CLOCK_THRESHOLD_SEC = 60.0
USER_CHAT_TIMEOUT_SEC = 9.0
MAX_ALLOWED_TIMEOUT_SEC = 12.0
FAILURE_COOLDOWN_SEC = 25.0
MIN_NATURAL_TIME_SEC = 0.8
LOW_CLOCK_BYPASS_SEC = 15.0
FAST_RECAPTURE_BYPASS_SEC = 0.4
MAX_TOKENS = 75
TEMPERATURE = 0.78
TOP_P = 0.9
FREQUENCY_PENALTY = 0.35
PRESENCE_PENALTY = 0.15
AUTO_SPEAK_PROB = 0.40
QUIET_MOVE_TALK_INTERVAL = 4
HIGH_SALIENCE_EVAL_SWING = 0.9
MAX_REQS_PER_MINUTE = 36

SWEET_TRAP_MIN_MAIA_PROB = 0.25
SWEET_TRAP_MIN_EVAL_DROP = 1.2
MEMORY_CLEAR_RETENTION = 0.55
MEMORY_FADING_MIN_RETENTION = 0.20
HESITATE_MARKER = "[HESITATE]"

DEFAULT_CHAT_LANGUAGE = "en"
DEFAULT_VOICE_ENABLED = False

_PIECE_VI = {
    "P": "Tốt",
    "N": "Mã",
    "B": "Tượng",
    "R": "Xe",
    "Q": "Hậu",
    "K": "Vua",
}

_PIECE_EN = {
    "P": "Pawn",
    "N": "Knight",
    "B": "Bishop",
    "R": "Rook",
    "Q": "Queen",
    "K": "King",
}

_PIECE_VAL = {
    1: 100,  # PAWN
    2: 320,  # KNIGHT
    3: 330,  # BISHOP
    4: 500,  # ROOK
    5: 950,  # QUEEN
    6: 20000,  # KING
}

_FILE_VI = {
    "a": "a", "b": "b", "c": "c", "d": "d",
    "e": "e", "f": "f", "g": "g", "h": "h",
}

SHIRO_SYSTEM_PROMPT = (
    "Bạn là Shiro, người chơi cờ vua nói chuyện đời thường kiểu tuyển thủ / STREAMER Việt Nam (v4.7). "
    "Đã chốt cứng nước đi (không đổi nước, không đọc mã tọa độ máy). "
    "CHỈ trả về ĐÚNG 1 CÂU NGẮN (6–18 từ), khẩu ngữ cờ vua tự nhiên (khó thở, kẹt Tượng, cấu trúc Tốt nát, đổi Hậu cho nhẹ đầu, cù nhầy). "
    "CẤM văn phong dịch thuật/tiểu thuyết/trung nhị ('kẻ phàm trần', 'định mệnh', 'hủy diệt', 'sức mạnh tối thượng', 'senpai', 'hihi~'). "
    "Nếu có [SỰ THẬT BÀN CỜ], CHỈ bám sát sự thật đó, TUYỆT ĐỐI KHÔNG tự bịa tọa độ/chiếu/ăn quân. "
    "Tầng CASUAL_PRO cấm dùng [shake]/[glitch]; chỉ OVERDRIVE_HYPE mới được dùng [shake]/[glitch]. "
    "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI. Chỉ xuất văn bản thuần, không JSON/markdown/<think>."
)

SHIRO_SYSTEM_PROMPT_EN = (
    "Shiro, natural chess STREAMER (v4.7). Move locked, no UCI. "
    "1 short sentence (6-18w), casual chess talk (cramped bishop, weak squares, pawn structure, tempo). "
    "Ban cringe/anime tropes (mortal, destiny, senpai, hihi~). "
    "[FACT]=truth (never invent squares); [IF-PLAN]=hypothetical. "
    "Only OVERDRIVE_HYPE uses [shake]/[glitch]. Plain text, no JSON/<think>."
)


_VI_STRICT_CHARS_RE = re.compile(
    r"[ăâđêôơưĂÂĐÊÔƠƯạảãấầẩẫậắằẳẵặẹẻẽếềểễệỉĩọỏốồổỗộớờởỡợụủứừửữựỳỷỹỵ"
    r"ẠẢÃẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈĨỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỶỸỴ]"
)

_VI_COMMON_WORDS_RE = re.compile(
    r"\b(?:không|chưa|mình|được|đang|nhưng|nước|chiếu|tượng|hậu|trắng|đen|thế cờ|bàn cờ|anh ơi|nha em)\b",
    re.IGNORECASE,
)

_MOOD_VI_TO_EN = {
    "yandere khô máu": "🔪 Yandere Berserk ♡",
    "trượt tay": "🥺 Oops, tiny misclick...",
    "hihi săn vua": "😈 King-Hunt Gremlin~ ♡",
    "ngọt ngào rình mồi": "🌸 Sweet Gambit Hunter",
    "bình tĩnh": "🌸 Calm & Focused",
}

_MOTIF_VI_TO_EN = {
    "hàng ngang cuối": "back rank",
    "bắt đôi": "fork",
    "ghim": "pin",
    "xuyên táo": "skewer",
    "hở vua": "king safety",
    "an toàn vua": "king safety",
    "treo quân": "hanging piece",
    "mất quân": "dropped piece",
    "tấn công mở": "discovered attack",
    "tàn cuộc": "endgame",
    "khai cuộc": "opening",
}

_NEURAL_VI_TO_EN = {
    "bùng nổ yandere": "[Brain: Yandere spike!]",
    "trơ sau xung yandere": "[Brain: Refractory cooldown]",
    "adrenaline dồn": "[Brain: Adrenaline surge]",
    "cortisol âm ỉ": "[Brain: Cortisol simmering]",
    "dopamine cao": "[Brain: Dopamine high]",
}


def contains_vietnamese_text(text: str) -> bool:
    """Detect Vietnamese text reliably without false-triggering on French/Korean loanwords (e.g. deja vu)."""
    s = str(text or "")
    if not s:
        return False
    if _VI_STRICT_CHARS_RE.search(s):
        return True
    if _VI_COMMON_WORDS_RE.search(s):
        return True
    return False


def _translate_tag_for_en(value: str, table: dict[str, str], default_en: str = "") -> str:
    raw = str(value or "").strip()
    if not raw:
        return default_en
    low = raw.lower()
    for k, v in table.items():
        if k in low:
            return v
    if contains_vietnamese_text(raw):
        return default_en
    return raw


def normalize_chat_language(lang: Optional[str]) -> str:
    """Normalize chat_language to 'en' | 'vi', defaulting safely to 'en'."""
    val = str(lang or "").strip().lower()
    if val in ("vi", "vn", "vietnamese"):
        return "vi"
    return "en"


class ShuffleBag:
    """Rút ngẫu nhiên không lặp lại cho đến khi đi hết cả bộ (chuẩn game AI / commentary bot)."""

    def __init__(self, items: list[str], seed: Optional[int] = None):
        self._items = list(items)
        self._rng = random.Random(seed)
        self._bag: list[str] = []
        self._last: str = ""

    def draw(self) -> str:
        if not self._items:
            return ""
        if not self._bag:
            self._bag = list(self._items)
            self._rng.shuffle(self._bag)
            if len(self._bag) > 1 and self._bag[-1] == self._last:
                self._bag[0], self._bag[-1] = self._bag[-1], self._bag[0]
        picked = self._bag.pop()
        self._last = picked
        return picked


_STYLE_ANGLE_SEEDS = [
    "Nói tỉnh bơ kiểu deadpan hơi phũ nhẹ, KHÔNG dùng 'hihi' hay tim.",
    "Lẩm bẩm tự nhủ như đang soi thế cờ một mình trên stream.",
    "Dùng 1 hình ảnh ví von đời thường hài hước (đồ ăn, kẹt xe, bẫy chuột, thi cử...).",
    "Giọng tsundere hơi dỗi nhưng vẫn quan tâm ngầm, câu ngắn gọn.",
    "Thì thầm kiểu kẻ săn mồi phát hiện điểm yếu, sắc bén và lạnh hơn bình thường.",
    "Kể chuyện kiểu đang quay mặt sang nói với khung chat livestream.",
    "Tự cà khịa bản thân nhẹ nhàng (hơi liều, hơi lag, hơi tham công).",
    "Nghiêm túc như bình luận viên cờ vua 2 giây rồi bẻ lái tinh nghịch.",
    "Ngắn gọn sắc lẹm 1 câu duy nhất (10-18 từ), tạo cảm giác cao thủ lạnh lùng.",
    "Giọng đàn em lém lỉnh trêu tốc độ tay hoặc sự ngập ngừng của đối thủ.",
    "Đùa nhẹ về thời gian đồng hồ hoặc áp lực tâm lý trên bàn cờ.",
    "Ngọt ngào mềm mỏng bề ngoài nhưng ẩn ý cực kỳ nguy hiểm.",
    "Chuyển nhịp bất ngờ: nhận xét bố cục bàn cờ trước rồi chốt cảm xúc cá nhân.",
    "Hơi buồn ngủ / lười biếng nhưng mắt sáng lên khi thấy cơ hội tấn công.",
    "Phong thái quý tộc kiểu 'Shiro von Muzio' — kiêu kỳ, lịch sự mà cực gắt.",
    "Tập trung kể thẳng ý đồ chiến thuật bằng ngôn từ dân dã dễ hiểu, không hoa mỹ.",
]

_STYLE_ANGLE_SEEDS_EN = [
    "Deadpan dry humor, no 'hihi' or heart emotes this line.",
    "Soft stream-of-consciousness mutter like inspecting the board live.",
    "Drop one quick playful everyday metaphor (snacks, traffic, mousetrap, exam panic).",
    "Short playful tsundere energy—acts annoyed, secretly plotting.",
    "Low-voice predator spotting a weakness, sharper and cooler than usual.",
    "Glance sideways as if talking straight to livestream chat.",
    "Tiny self-roast about being greedy, reckless, or slightly laggy.",
    "Serious chess-commentator tone for half a second, then cheeky pivot.",
    "Ultra-snappy single sentence (8-16 words), cool shark vibe.",
    "Cheeky younger-sister teasing about hand speed or hesitation.",
    "Light joke about clock pressure or psychological tension.",
    "Sweet sugary phrasing hiding a deeply suspicious threat.",
    "Comment on board vibes first, then snap to a personal reaction.",
    "Slightly sleepy cozy tone that suddenly wakes up at tactical spice.",
    "Noble 'Shiro von Muzio' poise—polite, dramatic, ruthless.",
    "Plain casual gamer talk explaining the tactical idea simply.",
]

_GLOBAL_ANGLE_BAG = ShuffleBag(_STYLE_ANGLE_SEEDS)
_GLOBAL_ANGLE_BAG_EN = ShuffleBag(_STYLE_ANGLE_SEEDS_EN)
_ANGLE_LOCK = threading.Lock()


def pick_next_dialogue_angle(lang: str = "vi") -> str:
    with _ANGLE_LOCK:
        if normalize_chat_language(lang) == "en":
            return _GLOBAL_ANGLE_BAG_EN.draw()
        return _GLOBAL_ANGLE_BAG.draw()


def extract_recent_openings(recent_history: Optional[list[dict]], max_items: int = 3) -> list[str]:
    """Trich 2-4 tu mo dau cua cac cau Shiro gan nhat de cam lap lai cau truc."""
    if not isinstance(recent_history, list):
        return []
    openings: list[str] = []
    for item in reversed(recent_history):
        if not isinstance(item, dict) or str(item.get("role", "")).strip() != "assistant":
            continue
        txt = str(item.get("content", "") or "").strip()
        if not txt:
            continue
        words = txt.split()[:3]
        op = " ".join(words).strip(".,!?~♡☆…\"'")
        if op and op not in openings:
            openings.append(op)
        if len(openings) >= max_items:
            break
    return openings


def extract_recent_assistant_lines(
    recent_history: Optional[list[dict]],
    max_items: int = 4,
    max_chars: int = 46,
    skip_vietnamese: bool = False,
) -> list[str]:
    """Lay toi da 4 cau thoai Shiro gan nhat de dua vao [RECENT_LINES_DO_NOT_REPEAT]."""
    if not isinstance(recent_history, list):
        return []
    lines: list[str] = []
    for item in reversed(recent_history):
        if not isinstance(item, dict) or str(item.get("role", "")).strip() != "assistant":
            continue
        txt = re.sub(r"\s+", " ", str(item.get("content", "") or "")).strip()
        if not txt:
            continue
        if skip_vietnamese and contains_vietnamese_text(txt):
            continue
        compact = txt[:max_chars].strip()
        if compact and compact not in lines:
            lines.append(compact)
        if len(lines) >= max_items:
            break
    return lines


_THINK_COMPLETE_RE = re.compile(r"<think\b[^>]*>.*?</think\s*>", re.IGNORECASE | re.DOTALL)
_THINK_UNCLOSED_RE = re.compile(r"<think\b[^>]*>.*$", re.IGNORECASE | re.DOTALL)
_THINK_PARTIAL_TAIL_RE = re.compile(r"<(?:t(?:h(?:i(?:n(?:k)?)?)?)?)?$", re.IGNORECASE)


def strip_thinking_blocks(text: str, *, hide_partial_tag: bool = False) -> str:
    """Loai bo sach khoi <think>...</think> (ca tag chua dong cuoi chuoi) de khong ro ra UI."""
    s = str(text or "")
    if not s:
        return ""
    s = _THINK_COMPLETE_RE.sub("", s)
    s = _THINK_UNCLOSED_RE.sub("", s)
    if hide_partial_tag:
        s = _THINK_PARTIAL_TAIL_RE.sub("", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def compute_talk_sync_plan(secs_left: float, *, is_first_move: bool = False) -> dict:
    """
    Chien luoc Move-First / Talk-Async:
      - Dong ho du da (>= 60s) va khong phai nuoc dau tien: cho stream toi da 1.8s truoc khi di quan.
      - Dong ho < 60s hoac nuoc dau tien: DI QUAN NGAY, Cloud tiep tuc chay nen toi da 4.5s de cap nhat bong bong.
    """
    sl = float(secs_left)
    if (not is_first_move) and sl >= MOVE_FIRST_CLOCK_THRESHOLD_SEC:
        return {
            "move_first_immediate": False,
            "wait_budget_sec": MOVE_WAIT_BUDGET_SEC,
            "async_timeout_sec": ASYNC_TALK_TIMEOUT_SEC,
            "reason": "wait_budget_1_8s",
        }
    return {
        "move_first_immediate": True,
        "wait_budget_sec": 0.0,
        "async_timeout_sec": ASYNC_TALK_TIMEOUT_SEC,
        "reason": "first_move_async" if is_first_move else "low_clock_move_first",
    }


def detect_sweet_trap(maia_prob: Optional[float], sf_eval_drop: Optional[float]) -> dict:
    """
    1) Human Trap Detector (CSSLab/maia3 vs Stockfish divergence):
       Maia3_prob >= 0.25 AND sf_eval_drop >= 1.2 pawns => SWEET_TRAP.
    """
    prob = max(0.0, min(1.0, float(maia_prob or 0.0)))
    drop = max(0.0, float(sf_eval_drop or 0.0))
    is_trap = (prob >= SWEET_TRAP_MIN_MAIA_PROB) and (drop >= SWEET_TRAP_MIN_EVAL_DROP)
    if not is_trap:
        return {
            "is_sweet_trap": False,
            "event_flag": "",
            "maia_prob": round(prob, 3),
            "eval_drop": round(drop, 2),
        }
    return {
        "is_sweet_trap": True,
        "event_flag": "SWEET_TRAP",
        "maia_prob": round(prob, 3),
        "eval_drop": round(drop, 2),
    }


def classify_fading_memory(
    retention: float,
    *,
    motif_label: str = "",
    is_king_zone_chunk: bool = False,
) -> dict:
    """
    2) Ebbinghaus Fading Memory cue (connected to CHREST 3x3 King-zone chunking):
       - retention >= 0.55 => CLEAR_MEMORY ("Nhớ rất rõ bẫy cũ này")
       - 0.20 <= retention < 0.55 => FADING_MEMORY ("Ký ức mờ nhạt..." + [HESITATE])
    """
    ret = max(0.0, min(1.0, float(retention or 0.0)))
    motif = str(motif_label or "").strip()
    if ret >= MEMORY_CLEAR_RETENTION:
        return {
            "tier": "CLEAR_MEMORY",
            "retention": round(ret, 3),
            "is_king_zone_chunk": bool(is_king_zone_chunk),
            "motif_label": motif,
            "extra_pause_s": 0.0,
            "requires_hesitate": False,
        }
    if ret >= MEMORY_FADING_MIN_RETENTION:
        return {
            "tier": "FADING_MEMORY",
            "retention": round(ret, 3),
            "is_king_zone_chunk": bool(is_king_zone_chunk),
            "motif_label": motif,
            "extra_pause_s": 0.75,
            "requires_hesitate": True,
        }
    return {
        "tier": "NONE",
        "retention": round(ret, 3),
        "is_king_zone_chunk": bool(is_king_zone_chunk),
        "motif_label": motif,
        "extra_pause_s": 0.0,
        "requires_hesitate": False,
    }


def extract_king_zone_chunk(board, side=None) -> dict:
    """CHREST 3x3 King-zone danger chunk summary using python-chess bitboards."""
    try:
        import chess  # type: ignore
    except Exception:
        return {}
    if board is None:
        return {}
    us = board.turn if side is None else side
    them = not us
    king_sq = board.king(us)
    if king_sq is None:
        return {}
    kz_bb = chess.BB_KING_ATTACKS[king_sq] | chess.BB_SQUARES[king_sq]
    attacked = 0
    shield_pawns = 0
    enemy_near = 0
    for sq in chess.scan_forward(int(kz_bb)):
        if board.is_attacked_by(them, sq):
            attacked += 1
        pc = board.piece_at(sq)
        if pc is not None:
            if pc.color == us and pc.piece_type == chess.PAWN:
                shield_pawns += 1
            elif pc.color == them and pc.piece_type != chess.PAWN:
                enemy_near += 1
    danger = round(min(10.0, attacked * 1.15 + enemy_near * 1.6 + max(0, 3 - shield_pawns) * 0.85), 2)
    label = "nguy hiểm" if danger >= 4.2 else "an toàn"
    label_en = "danger" if danger >= 4.2 else "safe"
    return {
        "attacked_squares": attacked,
        "shield_pawns": shield_pawns,
        "enemy_near_pieces": enemy_near,
        "danger_score": danger,
        "summary_vi": f"cụm Vua 3x3 {label} ({attacked} ô bị ép, khiên {shield_pawns} Tốt)",
        "summary_en": f"King 3x3 {label_en} ({attacked} attacked, {shield_pawns} shield pawns)",
    }


def extract_caissa_lite_fact(board, move, lang: str = "vi") -> str:
    """
    3) Caïssa-Lite Fact Grounding (python-chess, ~12 tokens single line):
       {piece & destination, capture, check, pin/fork}
    """
    try:
        import chess  # type: ignore
    except Exception:
        return ""
    if board is None or move is None:
        return ""
    is_en = normalize_chat_language(lang) == "en"
    piece_map = _PIECE_EN if is_en else _PIECE_VI
    try:
        us = board.turn
        them = not us
        pc = board.piece_at(move.from_square)
        if pc is None:
            return ""
        is_castle = board.is_castling(move)
        if is_castle:
            is_short = chess.square_file(move.to_square) > chess.square_file(move.from_square)
            if is_en:
                move_head = "O-O" if is_short else "O-O-O"
            else:
                move_head = "Nhập thành ngắn" if is_short else "Nhập thành dài"
        else:
            p_lbl = piece_map.get(pc.symbol().upper(), "Piece" if is_en else "Quân")
            move_head = f"{p_lbl}→{chess.square_name(move.to_square)}"

        is_cap = board.is_capture(move)
        if is_cap:
            if board.is_en_passant(move):
                cap_lbl = "Pawn" if is_en else "Tốt"
            else:
                cap_pc = board.piece_at(move.to_square)
                cap_lbl = (
                    piece_map.get(cap_pc.symbol().upper(), "piece" if is_en else "quân")
                    if cap_pc is not None
                    else ("piece" if is_en else "quân")
                )
        else:
            cap_lbl = "none" if is_en else "không"

        b_after = board.copy(stack=False)
        b_after.push(move)
        if b_after.is_checkmate():
            chk_lbl = "mate" if is_en else "chiếu hết"
        elif b_after.is_check():
            chk_lbl = "yes" if is_en else "có"
        else:
            chk_lbl = "none" if is_en else "không"

        # Fork detection: moved piece attacks >= 2 high-value enemy pieces (or King + piece)
        moved_pc = b_after.piece_at(move.to_square)
        mover_val = _PIECE_VAL.get(moved_pc.piece_type, 100) if moved_pc else 100
        high_targets = 0
        for sq in chess.scan_forward(int(b_after.attacks(move.to_square))):
            t_pc = b_after.piece_at(sq)
            if t_pc is None or t_pc.color != them:
                continue
            t_val = _PIECE_VAL.get(t_pc.piece_type, 100)
            if t_pc.piece_type == chess.KING or t_val > mover_val or (t_val >= 320 and not b_after.is_attacked_by(them, sq)):
                high_targets += 1
        is_fork = high_targets >= 2

        # Pin detection: moved sliding piece pins an enemy piece to King/Queen/higher piece
        is_pin = False
        if moved_pc is not None and moved_pc.piece_type in (chess.BISHOP, chess.ROOK, chess.QUEEN):
            enemy_k = b_after.king(them)
            if enemy_k is not None:
                for sq in chess.scan_forward(int(b_after.occupied_co[them])):
                    if sq == enemy_k:
                        continue
                    if b_after.is_pinned(them, sq):
                        pin_ray = chess.between(move.to_square, enemy_k)
                        if (pin_ray & chess.BB_SQUARES[sq]) and chess.ray(move.to_square, sq) == chess.ray(move.to_square, enemy_k):
                            is_pin = True
                            break
            if not is_pin:
                f0 = chess.square_file(move.to_square)
                r0 = chess.square_rank(move.to_square)
                dirs = (
                    ((1, 1), (1, -1), (-1, 1), (-1, -1))
                    if moved_pc.piece_type == chess.BISHOP
                    else ((1, 0), (-1, 0), (0, 1), (0, -1))
                    if moved_pc.piece_type == chess.ROOK
                    else ((1, 1), (1, -1), (-1, 1), (-1, -1), (1, 0), (-1, 0), (0, 1), (0, -1))
                )
                for df, dr in dirs:
                    first_val = 0
                    for step in range(1, 8):
                        nf = f0 + df * step
                        nr = r0 + dr * step
                        if not (0 <= nf <= 7 and 0 <= nr <= 7):
                            break
                        sq_r = chess.square(nf, nr)
                        p_r = b_after.piece_at(sq_r)
                        if p_r is None:
                            continue
                        if p_r.color == us:
                            break
                        if first_val == 0:
                            first_val = _PIECE_VAL.get(p_r.piece_type, 100)
                        else:
                            sec_val = _PIECE_VAL.get(p_r.piece_type, 100)
                            if sec_val > first_val and (p_r.piece_type in (chess.KING, chess.QUEEN) or sec_val >= 500):
                                is_pin = True
                            break
                    if is_pin:
                        break

        t_tags = []
        if is_pin:
            t_tags.append("pin" if is_en else "ghim")
        if is_fork:
            t_tags.append("fork" if is_en else "bắt đôi")
        if is_en:
            tac_lbl = "+".join(t_tags) if t_tags else "none"
            return f"{move_head} | cap:{cap_lbl} | check:{chk_lbl} | tactic:{tac_lbl}"
        tac_lbl = "+".join(t_tags) if t_tags else "không"
        return f"{move_head} | ăn:{cap_lbl} | chiếu:{chk_lbl} | chiến thuật:{tac_lbl}"
    except Exception:
        return ""


def extract_hesitate_marker(raw_text: str) -> tuple[str, bool]:
    """Strip [HESITATE] marker smoothly while preserving hesitation flag."""
    s = str(raw_text or "")
    has_hes = "[HESITATE]" in s.upper()
    cleaned = s.replace("[HESITATE]", " ... ").replace("[hesitate]", " ... ")
    while "  " in cleaned:
        cleaned = cleaned.replace("  ", " ")
    while "... ..." in cleaned:
        cleaned = cleaned.replace("... ...", "...")
    return cleaned.strip(), has_hes


def resolve_nvidia_api_key(config: Optional[dict] = None) -> str:
    """Doc NVIDIA_API_KEY tu bien moi truong truoc, sau do moi den chess_overlay_config.json."""
    env_k = str(os.environ.get("NVIDIA_API_KEY", "") or "").strip()
    if env_k:
        return env_k
    if isinstance(config, dict):
        cfg_k = str(config.get("nvidia_api_key", "") or "").strip()
        if cfg_k:
            return cfg_k
    return ""


def resolve_nim_models(config: Optional[dict] = None, override_model: str = "") -> list[str]:
    """Xac dinh thu tu uu tien model NVIDIA NIM (env NVIDIA_NIM_MODEL > config shiro_nim_model > DEFAULT_NIM_MODELS)."""
    candidates: list[str] = []
    raw_override = str(override_model or "").strip()
    if not raw_override:
        raw_override = str(os.environ.get("NVIDIA_NIM_MODEL", "") or "").strip()
    if not raw_override and isinstance(config, dict):
        raw_override = str(config.get("shiro_nim_model", "") or "").strip()
    if raw_override:
        candidates.append(raw_override)
    for m in DEFAULT_NIM_MODELS:
        if m not in candidates:
            candidates.append(m)
    return candidates


class NimModelCircuitBreaker:
    """Circuit-breaker theo tung model NVIDIA NIM: loi/TTFT >2.2s -> tam khoa 3 phut, het han tu mo lai #1."""

    def __init__(self, cooldown_sec: float = MODEL_COOLDOWN_SEC):
        self.cooldown_sec = max(1.0, float(cooldown_sec))
        self._lock = threading.Lock()
        self._cooldown_until: dict[str, float] = {}
        self._last_reasons: dict[str, str] = {}
        self._last_active_model: str = SHIRO_MODEL

    def _prune_unlocked(self, now_t: float) -> None:
        expired = [m for m, until in self._cooldown_until.items() if now_t >= until]
        for m in expired:
            self._cooldown_until.pop(m, None)

    def mark_failed(self, model: str, reason: str = "", now: Optional[float] = None) -> float:
        m = str(model or "").strip()
        if not m:
            return 0.0
        t = time.monotonic() if now is None else float(now)
        until = t + self.cooldown_sec
        with self._lock:
            self._cooldown_until[m] = until
            self._last_reasons[m] = str(reason or "error")[:80]
        return until

    def mark_success(self, model: str) -> None:
        m = str(model or "").strip()
        if not m:
            return
        with self._lock:
            self._cooldown_until.pop(m, None)
            self._last_reasons.pop(m, None)
            self._last_active_model = m

    def is_open(self, model: str, now: Optional[float] = None) -> bool:
        m = str(model or "").strip()
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_unlocked(t)
            return m in self._cooldown_until

    def cooldown_remaining(self, model: str, now: Optional[float] = None) -> float:
        m = str(model or "").strip()
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_unlocked(t)
            until = self._cooldown_until.get(m, 0.0)
            return max(0.0, until - t)

    def get_candidate_models(self, models: Optional[list[str]] = None, now: Optional[float] = None) -> list[str]:
        base = list(models) if models else list(DEFAULT_NIM_MODELS)
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_unlocked(t)
            return [m for m in base if m not in self._cooldown_until]

    def get_active_model(self, models: Optional[list[str]] = None, now: Optional[float] = None) -> str:
        base = list(models) if models else list(DEFAULT_NIM_MODELS)
        healthy = self.get_candidate_models(base, now=now)
        return healthy[0] if healthy else (base[0] if base else SHIRO_MODEL)

    def snapshot(self, models: Optional[list[str]] = None, now: Optional[float] = None) -> dict:
        base = list(models) if models else list(DEFAULT_NIM_MODELS)
        t = time.monotonic() if now is None else float(now)
        with self._lock:
            self._prune_unlocked(t)
            cooldowns = {m: round(max(0.0, until - t), 1) for m, until in self._cooldown_until.items() if m in base}
            healthy = [m for m in base if m not in self._cooldown_until]
            active = healthy[0] if healthy else (base[0] if base else SHIRO_MODEL)
            return {
                "active_model": active,
                "last_active_model": self._last_active_model,
                "models": base,
                "cooldowns": cooldowns,
            }

    def reset(self) -> None:
        with self._lock:
            self._cooldown_until.clear()
            self._last_reasons.clear()
            self._last_active_model = SHIRO_MODEL



def describe_move_natural_vi(
    san: str = "",
    uci: str = "",
    is_capture: bool = False,
    is_check: bool = False,
    is_castling: bool = False,
    is_gambit_sac: bool = False,
    opening_label: str = "",
) -> str:
    """Dien giai nuoc co sang tieng Viet tu nhien (tranh kieu doc may moc toa do)."""
    s = str(san or "").strip()
    if s in ("O-O", "0-0") or (is_castling and uci in ("e1g1", "e8g8")):
        base = "nhập thành ngắn cho Vua an toàn"
    elif s in ("O-O-O", "0-0-0") or (is_castling and uci in ("e1c1", "e8c8")):
        base = "nhập thành dài để dồn quân công Vua"
    elif s:
        head = s[0]
        if head in _PIECE_VI:
            p_vi = _PIECE_VI[head]
            if is_capture or "x" in s:
                base = f"xách {p_vi} chém gọn quân cản đường"
            else:
                base = f"đưa {p_vi} lên chiếm điểm nóng"
        else:
            if is_capture or "x" in s:
                base = "cho Tốt cắn ngược mở cột công kích"
            else:
                base = "đẩy Tốt mở trận xông lên"
    elif uci and len(uci) >= 4:
        to_sq = uci[2:4]
        base = f"dồn quân áp sát khu vực {_FILE_VI.get(to_sq[0], to_sq[0])}{to_sq[1]}"
    else:
        base = "tung đòn chủ động theo kế hoạch"

    tags = []
    if is_gambit_sac:
        tags.append("thí quân kiểu Gambit")
    if is_check or s.endswith("+") or s.endswith("#"):
        tags.append("chiếu thẳng mặt Vua")
    if opening_label:
        tags.append(f"bài tủ {opening_label}")
    if tags:
        return f"{base} ({', '.join(tags)})"
    return base


def describe_move_natural_en(
    san: str = "",
    uci: str = "",
    is_capture: bool = False,
    is_check: bool = False,
    is_castling: bool = False,
    is_gambit_sac: bool = False,
    opening_label: str = "",
) -> str:
    """Convert a chess move into natural English streamer intent (no robotic UCI coordinates)."""
    s = str(san or "").strip()
    if s in ("O-O", "0-0") or (is_castling and uci in ("e1g1", "e8g8")):
        base = "castling kingside to tuck the king away"
    elif s in ("O-O-O", "0-0-0") or (is_castling and uci in ("e1c1", "e8c8")):
        base = "castling queenside to launch an attack"
    elif s:
        head = s[0]
        if head in _PIECE_EN:
            p_en = _PIECE_EN[head].lower()
            base = f"snatching a blocker with the {p_en}" if (is_capture or "x" in s) else f"sending the {p_en} to a juicy square"
        else:
            base = "biting back with a pawn to crack open files" if (is_capture or "x" in s) else "pushing a pawn to grab space"
    else:
        base = "playing an active attacking move"

    tags = []
    if is_gambit_sac:
        tags.append("gambit sacrifice")
    if is_check or s.endswith("+") or s.endswith("#"):
        tags.append("check to the king")
    if opening_label:
        tags.append(f"pet line {opening_label}")
    if tags:
        return f"{base} ({', '.join(tags)})"
    return base


def describe_move_natural(
    *,
    san: str = "",
    uci: str = "",
    is_capture: bool = False,
    is_check: bool = False,
    is_castling: bool = False,
    is_gambit_sac: bool = False,
    opening_label: str = "",
    lang: str = "en",
) -> str:
    if normalize_chat_language(lang) == "vi":
        return describe_move_natural_vi(
            san=san,
            uci=uci,
            is_capture=is_capture,
            is_check=is_check,
            is_castling=is_castling,
            is_gambit_sac=is_gambit_sac,
            opening_label=opening_label,
        )
    return describe_move_natural_en(
        san=san,
        uci=uci,
        is_capture=is_capture,
        is_check=is_check,
        is_castling=is_castling,
        is_gambit_sac=is_gambit_sac,
        opening_label=opening_label,
    )


_V47_BANK = _shiro_cd.SHIRO_DIALOGUE_BANK_V47 if _shiro_cd is not None else None

OFFLINE_FALLBACK_EN: dict[str, list[str]] = {
    "gambit_offer": list(_V47_BANK["chat"]["en"]["gambit"]) if _V47_BANK else ["Giving up a pawn for fast development."],
    "sweet_trap": list(_V47_BANK["tiers"]["SPICY_REACT"]["en"]["TRICKSTER"]["sweet_trap"]) if _V47_BANK else ["Natural move, right into the tactic."],
    "queen_trade_hate": list(_V47_BANK["chat"]["en"]["queen_trade"]) if _V47_BANK else ["Too early to trade queens right now."],
    "bot_blunder": list(_V47_BANK["tiers"]["SPICY_REACT"]["en"]["SLEEPY_DEREDERE"]["bot_slip"]) if _V47_BANK else ["Blinked and played loosely last turn."],
    "memory_recall": list(_V47_BANK["tiers"]["SPICY_REACT"]["en"]["COLD_PRODIGY"]["weakness_repeat"]) if _V47_BANK else ["Same pattern as last game."],
    "memory_fading": [
        f"Wait, this position looks familiar... {HESITATE_MARKER} let me re-check the move order.",
        f"Feels like deja vu {HESITATE_MARKER} double-checking so I do not slip.",
    ],
    "yandere_tilt": list(_V47_BANK["chat"]["en"]["yandere_tilt"]) if _V47_BANK else ["Turning the pressure up now."],
    "refractory_tired": list(_V47_BANK["tiers"]["CASUAL_PRO"]["en"]["SLEEPY_DEREDERE"]["quiet"]) if _V47_BANK else ["Safe move, keeping the shape steady."],
    "pat": list(_V47_BANK["chat"]["en"]["pat"]) if _V47_BANK else ["Thanks, still playing seriously though."],
    "tease": list(_V47_BANK["chat"]["en"]["tease"]) if _V47_BANK else ["Bold talk, let us see how the next moves go."],
    "draw": list(_V47_BANK["chat"]["en"]["draw"]) if _V47_BANK else ["Not taking a draw yet."],
    "generic": list(_V47_BANK["chat"]["en"]["generic"]) if _V47_BANK else ["Got it, keeping an eye on the next move."],
}


_DYNAMIC_TEMPLATES_EN: list[str] = [
    "Locking {move_ref}—watch how sharp this {gambit_ref} pressure gets{eval_sfx}.",
    "That {move_ref} lands right on the nerve{cap_sfx}{plan_sfx}.",
    "Tempo secured with {move_ref}{eval_sfx}; your king won't breathe easily.",
    "Sneaky geometry on {move_ref}{cap_sfx}{gambit_sfx}—good luck untangling that.",
    "No bluffing here: {move_ref} keeps the initiative loud{eval_sfx}.",
    "Dropping {move_ref} straight into the mix{plan_sfx}.",
    "Your board just got cramped after {move_ref}{eval_sfx}.",
    "Sharp eyes spotted {move_ref}{cap_sfx}; keeping the attack rolling.",
    "Love the chaos on {move_ref}{gambit_sfx}{plan_sfx}.",
    "Quietly sliding {move_ref} into place{eval_sfx}—don't blink.",
    "That {move_ref} feels criminally natural{cap_sfx}.",
    "Stepping on the gas via {move_ref}{eval_sfx}{gambit_sfx}.",
    "Cutting off your counterplay right at {move_ref}{plan_sfx}.",
    "One crisp swing: {move_ref}{cap_sfx}{eval_sfx}.",
    "Adding more spice with {move_ref}{gambit_sfx}—hope chess stops here.",
    "Watch the diagonals tighten after {move_ref}{plan_sfx}.",
    "Already committed to {move_ref}{cap_sfx}; let's test your defense.",
    "Every piece wakes up after {move_ref}{eval_sfx}.",
    "Pushing the clock and the board with {move_ref}{gambit_sfx}.",
    "No free turns left once {move_ref} hits the felt{eval_sfx}.",
    "Turning the screws gently on {move_ref}{plan_sfx}.",
    "Classic VTuber greed: {move_ref}{cap_sfx} and zero regrets.",
    "Check the eval bar wobble after {move_ref}{eval_sfx}.",
    "Claiming the juicy squares with {move_ref}{gambit_sfx}.",
    "Let's see how you dodge {move_ref}{cap_sfx}{plan_sfx}.",
    "Crisp, ruthless, locked in: {move_ref}{eval_sfx}.",
    "Shiro likes the tension after {move_ref}{gambit_sfx}.",
    "Small detail, big bite—{move_ref} stays on target{eval_sfx}.",
]

_DYNAMIC_TEMPLATES_VI: list[str] = [
    "Em chốt {move_ref} nha{eval_sfx}{gambit_sfx}—thế này bắt đầu căng rồi đó.",
    "Đặt {move_ref} xuống bàn{cap_sfx}{plan_sfx}, anh xoay xở thử coi.",
    "Giữ nhịp bằng {move_ref}{eval_sfx}, đừng để Vua hở thêm đó nha.",
    "Nước {move_ref} nhìn hiền vậy thôi chứ siết thế gắt lắm{gambit_sfx}.",
    "Không nói suông đâu: {move_ref}{cap_sfx} giữ nguyên sức ép luôn.",
    "Thả nhẹ {move_ref} vào điểm nóng{plan_sfx}, anh nhớ soi kỹ nhé.",
    "Thế cờ tự dưng chật lại sau {move_ref}{eval_sfx}.",
    "Bắt trúng góc sáng với {move_ref}{cap_sfx}, em giữ đà công tiếp.",
    "Mình thích vị này ghê—{move_ref}{gambit_sfx}{plan_sfx}.",
    "Lặng lẽ gài {move_ref} vô trận{eval_sfx}, chớp mắt là trễ đó.",
    "Cảm giác tay cực thuận trên {move_ref}{cap_sfx} luôn.",
    "Đạp ga thêm chút bằng {move_ref}{eval_sfx}{gambit_sfx}.",
    "Chặn đường phản công ngay từ {move_ref}{plan_sfx}.",
    "Một nhịp gọn gàng: {move_ref}{cap_sfx}{eval_sfx}.",
    "Chêm thêm gia vị {gambit_ref} bằng {move_ref}, hết cửa cầu may nha.",
    "Các đường chéo siết dần sau {move_ref}{plan_sfx}.",
    "Em khóa cứng {move_ref}{cap_sfx} rồi, thử xem anh đỡ sao.",
    "Cả dàn quân tỉnh ngủ ngay khi {move_ref} chạm bàn{eval_sfx}.",
    "Ép cả đồng hồ lẫn thế cờ với {move_ref}{gambit_sfx}.",
    "Hết lượt nghỉ rồi kể từ {move_ref}{eval_sfx}.",
    "Vặn chặt thế trận thêm một nấc ở {move_ref}{plan_sfx}.",
    "Đúng kiểu tham công của Shiro: {move_ref}{cap_sfx} mà chẳng rén.",
    "Thanh đánh giá vừa rung nhẹ sau {move_ref}{eval_sfx} kìa.",
    "Chiếm trọn ô ngon bằng {move_ref}{gambit_sfx}.",
    "Để xem anh né {move_ref}{cap_sfx}{plan_sfx} kiểu gì đây.",
    "Gọn tay, sắc lẹm, chốt luôn {move_ref}{eval_sfx}.",
]

_GLOBAL_DYN_BAG_EN = ShuffleBag(_DYNAMIC_TEMPLATES_EN)
_GLOBAL_DYN_BAG_VI = ShuffleBag(_DYNAMIC_TEMPLATES_VI)
_DYN_BAG_LOCK = threading.Lock()


def _parse_fact_tokens(board_fact: str) -> dict[str, str]:
    """Trich piece/square/capture/check/tactic tu chuoi Caïssa-Lite."""
    out = {"move_ref": "", "captured": "", "tactic": "", "is_check": ""}
    raw = str(board_fact or "").strip()
    if not raw:
        return out
    parts = [p.strip() for p in raw.split("|")]
    if parts:
        head = parts[0]
        if "→" in head:
            piece, sq = head.split("→", 1)
            out["move_ref"] = f"{piece.strip()} to {sq.strip()}" if not contains_vietnamese_text(piece) else f"{piece.strip()} lên {sq.strip()}"
        else:
            out["move_ref"] = head
    for seg in parts[1:]:
        low = seg.lower()
        if low.startswith("cap:") or low.startswith("ăn:"):
            val = seg.split(":", 1)[1].strip()
            if val.lower() not in ("none", "không", ""):
                out["captured"] = val
        elif low.startswith("check:") or low.startswith("chiếu:"):
            val = seg.split(":", 1)[1].strip()
            if val.lower() not in ("none", "không", ""):
                out["is_check"] = val
        elif low.startswith("tactic:") or low.startswith("chiến thuật:"):
            val = seg.split(":", 1)[1].strip()
            if val.lower() not in ("none", "không", ""):
                out["tactic"] = val
    return out


def _format_dynamic_offline_line(
    *,
    is_en: bool,
    board_fact: str = "",
    if_line: str = "",
    gambit_name: str = "",
    eval_text: str = "",
    eval_swing: float = 0.0,
    move_desc: str = "",
    facet_u: str = "TRICKSTER",
    rng: Optional[random.Random] = None,
) -> str:
    parsed = _parse_fact_tokens(board_fact)
    move_ref = parsed["move_ref"] or (move_desc.strip()[:34] if move_desc else "")
    if not move_ref:
        move_ref = "this move" if is_en else "nước này"
    cap_txt = parsed["captured"]
    tac_txt = parsed["tactic"]
    g_name = str(gambit_name or "").strip()[:28]
    ev_clean = str(eval_text or "").strip()[:12]
    plan_clean = str(if_line or "").strip()
    if "If-Plan:" in plan_clean:
        plan_clean = plan_clean.split("If-Plan:", 1)[1].strip()
    plan_clean = plan_clean.rstrip(".")[:48]

    if is_en:
        cap_sfx = f" snagging the {cap_txt}" if cap_txt else (f" with a {tac_txt}" if tac_txt else "")
        gambit_ref = g_name or "tactical"
        gambit_sfx = f" in this {g_name}" if g_name else ""
        if ev_clean:
            eval_sfx = f" ({ev_clean})"
        elif abs(eval_swing) >= 0.9:
            eval_sfx = f" (swing {eval_swing:+.1f})"
        else:
            eval_sfx = ""
        plan_sfx = f" — next eye: {plan_clean}" if plan_clean and not contains_vietnamese_text(plan_clean) else ""
        if rng is not None:
            tpl = _DYNAMIC_TEMPLATES_EN[int(rng.random() * len(_DYNAMIC_TEMPLATES_EN)) % len(_DYNAMIC_TEMPLATES_EN)]
        else:
            with _DYN_BAG_LOCK:
                tpl = _GLOBAL_DYN_BAG_EN.draw()
        line = tpl.format(
            move_ref=move_ref,
            cap_sfx=cap_sfx,
            gambit_ref=gambit_ref,
            gambit_sfx=gambit_sfx,
            eval_sfx=eval_sfx,
            plan_sfx=plan_sfx,
        )
        if cap_sfx and "{cap_sfx}" not in tpl:
            line = f"{line.rstrip('.')} — {cap_sfx.strip()}."
        if eval_sfx and "{eval_sfx}" not in tpl:
            line = f"{line.rstrip('.')}{eval_sfx}."
        if facet_u == "YANDERE_BERSERK" and not parsed["captured"] and not parsed["is_check"]:
            line = f"{line} No escape."
        elif facet_u == "SLEEPY_DEREDERE":
            line = f"{line} Keeping it cozy."
        return re.sub(r"\s{2,}", " ", line).strip()

    cap_sfx = f" ăn gọn {cap_txt}" if cap_txt else (f" gài {tac_txt}" if tac_txt else "")
    gambit_ref = g_name or "Gambit"
    gambit_sfx = f" ({g_name})" if g_name else ""
    if ev_clean:
        eval_sfx = f" ({ev_clean})"
    elif abs(eval_swing) >= 0.9:
        eval_sfx = f" (lật {eval_swing:+.1f})"
    else:
        eval_sfx = ""
    plan_sfx = f" — canh tiếp {plan_clean}" if plan_clean else ""
    if rng is not None:
        tpl = _DYNAMIC_TEMPLATES_VI[int(rng.random() * len(_DYNAMIC_TEMPLATES_VI)) % len(_DYNAMIC_TEMPLATES_VI)]
    else:
        with _DYN_BAG_LOCK:
            tpl = _GLOBAL_DYN_BAG_VI.draw()
    line = tpl.format(
        move_ref=move_ref,
        cap_sfx=cap_sfx,
        gambit_ref=gambit_ref,
        gambit_sfx=gambit_sfx,
        eval_sfx=eval_sfx,
        plan_sfx=plan_sfx,
    )
    if cap_sfx and "{cap_sfx}" not in tpl:
        line = f"{line.rstrip('.')} — {cap_sfx.strip()}."
    if eval_sfx and "{eval_sfx}" not in tpl:
        line = f"{line.rstrip('.')}{eval_sfx}."
    return re.sub(r"\s{2,}", " ", line).strip()


def build_offline_shiro_reply(
    *,
    user_message: str = "",
    tilt: float = 0.0,
    confidence: float = 5.0,
    fatigue: float = 0.0,
    is_move_context: bool = False,
    is_gambit_sac: bool = False,
    event_flag: str = "",
    event_key: str = "",
    memory_tier: str = "NONE",
    memory_motif_label: str = "",
    milestone_tag: str = "",
    neural_tag: str = "",
    board_fact: str = "",
    if_line: str = "",
    gambit_name: str = "",
    eval_text: str = "",
    eval_swing: float = 0.0,
    move_desc: str = "",
    facet: str = "TRICKSTER",
    plan_status: str = "NONE",
    bond_memory_line: str = "",
    chat_language: str = DEFAULT_CHAT_LANGUAGE,
    rng: Optional[random.Random] = None,
) -> str:
    """Offline persona reply bank voi Dynamic Context Templates + ShuffleBag >=25 luot khong lap."""
    r = rng.random() if rng is not None else random.random()
    is_en = normalize_chat_language(chat_language) == "en"
    msg = str(user_message or "").lower()
    facet_u = str(facet or "TRICKSTER").strip().upper()
    plan_u = str(plan_status or "NONE").strip().upper()
    has_dyn_ctx = bool(board_fact or if_line or gambit_name or eval_text or abs(eval_swing) >= 0.9 or move_desc)

    def _finish_en(text: str) -> str:
        if _shiro_fp is not None:
            return _shiro_fp.sanitize_facet_text(text, facet_u)
        return str(text or "").strip()

    def _pick(bucket: str) -> str:
        if _shiro_fp is not None and facet_u in _shiro_fp.FACET_OFFLINE_EN:
            return _shiro_fp.pick_facet_offline_en(facet_u, bucket, rng=rng)
        arr = OFFLINE_FALLBACK_EN.get(bucket, OFFLINE_FALLBACK_EN["generic"])
        return _finish_en(arr[int(r * len(arr)) % len(arr)])

    if not is_en:
        # Vietnamese natural commentary v4.7 (single source of truth from shared JSON)
        def _vi_chat(bucket: str, fallback: str) -> str:
            if _V47_BANK:
                arr = _V47_BANK["chat"]["vi"].get(bucket, _V47_BANK["chat"]["vi"]["generic"])
                return arr[int(r * len(arr)) % len(arr)]
            return fallback

        if msg:
            if any(k in msg for k in ("khen", "giỏi", "gioi", "ngoan", "đáng yêu", "dang yeu", "xinh", "thương", "thuong")):
                return _vi_chat("pat", "Cảm ơn nhé, nhưng đánh vẫn đánh nghiêm túc đấy.")
            if any(k in msg for k in ("gà", "ga ", "yếu", "yeu", "chậm", "cham", "ngốc", "ngoc", "non", "thua", "haha")):
                if tilt >= 6.5:
                    return _vi_chat("yandere_tilt", "Khích vừa thôi nhé, giờ tôi đánh gắt thật đấy.")
                return _vi_chat("tease", "Cứ chọc đi, lát xem ai mới phải đỡ mệt.")
            if any(k in msg for k in ("hòa", "hoa", "tha", "xin", "chịu", "chiu")):
                return _vi_chat("draw", "Hòa gì giờ này, bàn cờ còn đầy cơ hội đánh tiếp.")
            return _vi_chat("generic", "Tôi nghe rồi, đang canh kỹ nước tiếp theo đây.")
        if event_flag == "SWEET_TRAP" or event_key == "sweet_trap":
            if has_dyn_ctx:
                return _format_dynamic_offline_line(
                    is_en=False, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name,
                    eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
                )
            return _V47_BANK["tiers"]["SPICY_REACT"]["vi"]["TRICKSTER"]["sweet_trap"][0] if _V47_BANK else "Nước đó tự nhiên nhưng dính bẫy thế trận."
        if event_key == "queen_trade_hate":
            return _vi_chat("queen_trade", "Đừng vội đổi Hậu, giữ lại bàn cờ còn nhiều ý hay hơn.")
        if event_key == "bot_blunder":
            return _V47_BANK["tiers"]["SPICY_REACT"]["vi"]["SLEEPY_DEREDERE"]["bot_slip"][0] if _V47_BANK else "Nước trước đi hơi ẩu mất một nhịp."
        if memory_tier == "CLEAR_MEMORY" or event_key == "memory_recall":
            return _V47_BANK["tiers"]["SPICY_REACT"]["vi"]["COLD_PRODIGY"]["weakness_repeat"][0] if _V47_BANK else "Vẫn đúng lỗi cũ từ ván trước."
        if memory_tier == "FADING_MEMORY":
            return f"Thế này quen quen nhưng quên mất nhánh sau {HESITATE_MARKER} để tôi soi lại chút."
        if is_gambit_sac or event_key == "gambit_offer":
            if has_dyn_ctx:
                return _format_dynamic_offline_line(
                    is_en=False, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name or "Gambit",
                    eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
                )
            return _vi_chat("gambit", "Thích kiểu thí Tốt mở cột cho thoáng cờ.")
        if tilt >= 7.0 or event_key == "yandere_tilt":
            return _vi_chat("yandere_tilt", "Khích vừa thôi nhé, giờ tôi đánh gắt thật đấy.")
        if event_key == "refractory_tired" or fatigue >= 7.0:
            return _V47_BANK["tiers"]["CASUAL_PRO"]["vi"]["SLEEPY_DEREDERE"]["quiet"][0] if _V47_BANK else "Tạm giữ nguyên cục diện, đi chắc tay đã."
        if is_move_context or has_dyn_ctx:
            return _format_dynamic_offline_line(
                is_en=False, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name,
                eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
            )
        return _vi_chat("generic", "Cứ tập trung đánh đi, ván này đang hay đấy.")

    # English VTuber default bank (facet-aware + dynamic ShuffleBag templates)
    if event_key in OFFLINE_FALLBACK_EN:
        return _finish_en(_pick(event_key))
    if plan_u == "OPPORTUNITY_OVERRIDE":
        return _pick("opportunity")
    if plan_u == "DISRUPTED":
        return _pick("disrupted")
    if plan_u == "SNAP" and is_move_context and not msg and not has_dyn_ctx:
        return _pick("snap")
    if msg:
        if any(k in msg for k in ("good", "cute", "smart", "nice", "proud", "love", "sweet", "headpat", "khen", "gioi", "ngoan", "xinh", "thuong")):
            return _finish_en(OFFLINE_FALLBACK_EN["pat"][int(r * len(OFFLINE_FALLBACK_EN["pat"])) % len(OFFLINE_FALLBACK_EN["pat"])])
        if any(k in msg for k in ("bad", "noob", "slow", "dumb", "weak", "ez", "lose", "haha", "lmao", "ga ", "gà", "yeu", "yếu", "ngoc", "non")):
            bucket = "yandere_tilt" if tilt >= 6.5 else "tease"
            return _finish_en(OFFLINE_FALLBACK_EN[bucket][int(r * len(OFFLINE_FALLBACK_EN[bucket])) % len(OFFLINE_FALLBACK_EN[bucket])])
        if any(k in msg for k in ("draw", "mercy", "spare", "surrender", "peace", "hoa", "hòa", "tha", "xin")):
            if facet_u == "SLEEPY_DEREDERE" or fatigue >= 6.5:
                return _finish_en("Phew, I'm kinda sleepy... maybe I'll take the draw.")
            return _finish_en(OFFLINE_FALLBACK_EN["draw"][int(r * len(OFFLINE_FALLBACK_EN["draw"])) % len(OFFLINE_FALLBACK_EN["draw"])])
        if any(k in msg for k in ("queen", "trade", "hau", "hậu")):
            return _finish_en(OFFLINE_FALLBACK_EN["queen_trade_hate"][0])
        if any(k in msg for k in ("gambit", "muzio", "stafford", "budapest", "morra", "king")):
            return _pick("gambit_offer")
        return _pick("generic")
    if event_flag == "SWEET_TRAP":
        if has_dyn_ctx:
            return _finish_en(_format_dynamic_offline_line(
                is_en=True, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name,
                eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
            ))
        return _pick("sweet_trap")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("exploit", "bắt bài")):
        return _finish_en("Read that habit from a mile away, right into the line.")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("pout", "dỗi")):
        return _finish_en("You know that gambit already, switching to a side line.")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("muscle", "phản xạ")):
        return _finish_en("Pure muscle memory there, played it on reflex.")
    if memory_tier == "CLEAR_MEMORY":
        motif = f" ({memory_motif_label})" if memory_motif_label else ""
        return _finish_en(f"Remembered that trap{motif} clearly, stepping right around it.")
    if memory_tier == "FADING_MEMORY":
        return _finish_en(OFFLINE_FALLBACK_EN["memory_fading"][int(r * len(OFFLINE_FALLBACK_EN["memory_fading"])) % len(OFFLINE_FALLBACK_EN["memory_fading"])])
    if is_gambit_sac:
        if has_dyn_ctx:
            return _finish_en(_format_dynamic_offline_line(
                is_en=True, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name or "gambit",
                eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
            ))
        return _pick("gambit_offer")
    if neural_tag and any(k in neural_tag.lower() for k in ("refractory", "trơ")):
        return _finish_en(OFFLINE_FALLBACK_EN["refractory_tired"][0])
    if (neural_tag and any(k in neural_tag.lower() for k in ("yandere", "bùng nổ"))) or tilt >= 7.0:
        return _finish_en(OFFLINE_FALLBACK_EN["yandere_tilt"][0])
    if fatigue >= 7.0:
        return _finish_en(OFFLINE_FALLBACK_EN["refractory_tired"][1])
    if is_move_context or has_dyn_ctx:
        return _finish_en(_format_dynamic_offline_line(
            is_en=True, board_fact=board_fact, if_line=if_line, gambit_name=gambit_name,
            eval_text=eval_text, eval_swing=eval_swing, move_desc=move_desc, facet_u=facet_u, rng=rng,
        ))
    bond_line = str(bond_memory_line or "").strip()
    if "Rival-Dere" in bond_line and not msg and confidence >= 5.0:
        return _finish_en("Fair play, you've earned a serious game today.")
    if confidence >= 8.0:
        return _finish_en("Clean position. Keeping the tempo rolling.")
    return _pick("generic")


class ShiroQuotaGuard:
    """Cua so truot 60s chong vuot tran ~40 req/phut cua NVIDIA NIM + cooldown khi mang chap chon."""

    def __init__(self, max_per_minute: int = MAX_REQS_PER_MINUTE, failure_cooldown_sec: float = FAILURE_COOLDOWN_SEC):
        self.max_per_minute = max(1, int(max_per_minute))
        self.failure_cooldown_sec = max(5.0, float(failure_cooldown_sec))
        self._hits: deque[float] = deque()
        self._consecutive_failures: int = 0
        self._cooldown_until: float = 0.0

    def can_consume(self, now: Optional[float] = None) -> bool:
        t = time.monotonic() if now is None else float(now)
        cutoff = t - 60.0
        while self._hits and self._hits[0] < cutoff:
            self._hits.popleft()
        return len(self._hits) < self.max_per_minute

    def record(self, now: Optional[float] = None) -> None:
        t = time.monotonic() if now is None else float(now)
        self._hits.append(t)

    def record_success(self) -> None:
        self._consecutive_failures = 0
        self._cooldown_until = 0.0

    def record_failure(self, now: Optional[float] = None) -> bool:
        """Tra ve True neu vua kich hoat cooldown tam nghi auto-commentary."""
        t = time.monotonic() if now is None else float(now)
        self._consecutive_failures += 1
        if self._consecutive_failures >= 2:
            self._cooldown_until = t + self.failure_cooldown_sec
            self._consecutive_failures = 0
            return True
        return False

    def cooldown_remaining(self, now: Optional[float] = None) -> float:
        t = time.monotonic() if now is None else float(now)
        return max(0.0, self._cooldown_until - t)

    def remaining(self, now: Optional[float] = None) -> int:
        t = time.monotonic() if now is None else float(now)
        cutoff = t - 60.0
        while self._hits and self._hits[0] < cutoff:
            self._hits.popleft()
        return max(0, self.max_per_minute - len(self._hits))


_HIGH_SALIENCE_BADGES = frozenset({"!!", "!", "?", "??", "✖"})


def should_invoke_shiro_llm(
    *,
    ai_chat_enabled: bool,
    has_api_key: bool,
    secs_left: float,
    planned_delay_s: float = 1.0,
    is_recapture_or_premove: bool = False,
    is_user_chat: bool = False,
    is_peak_event: bool = False,
    move_badge: str = "",
    is_gambit_sac: bool = False,
    is_big_capture: bool = False,
    gives_check: bool = False,
    eval_swing: float = 0.0,
    facet_switched: bool = False,
    yandere_spike: bool = False,
    quiet_moves_since_last_talk: int = 0,
    quiet_move_interval: int = QUIET_MOVE_TALK_INTERVAL,
    quota_guard: Optional[ShiroQuotaGuard] = None,
    rng: Optional[random.Random] = None,
    auto_speak_prob: Optional[float] = None,
) -> tuple[bool, str]:
    """
    High-Salience gating cho Qwen4-35B-A3B:
      - Tat toggle / khong key / dong ho < 15s / recapture < 0.4s -> BYPASS
      - User chat -> UU TIEN 100%
      - Chi goi Cloud tai diem nhan: !! / ! / ? / ??, thi quan/gambit, an quan lon,
        gives_check, |eval_swing| >= 0.9, doi Mat na (Facet switch / Yandere spike),
        hoac dinh ky moi 4-5 nuoc yen ang.
    """
    if not ai_chat_enabled:
        return False, "ai_chat_off"
    if not has_api_key:
        return False, "missing_api_key"
    if float(secs_left) < LOW_CLOCK_BYPASS_SEC:
        return False, "low_clock_bypass"
    if quota_guard is not None and not quota_guard.can_consume():
        return False, "rate_limit_guard"
    if is_user_chat:
        return True, "user_chat_priority"
    if quota_guard is not None and quota_guard.cooldown_remaining() > 0.0:
        return False, "network_cooldown"
    if is_recapture_or_premove and float(planned_delay_s) < FAST_RECAPTURE_BYPASS_SEC:
        return False, "fast_recapture_bypass"
    if is_peak_event:
        return True, "peak_event"
    if str(move_badge or "").strip() in _HIGH_SALIENCE_BADGES:
        return True, "salience_badge"
    if is_gambit_sac:
        return True, "salience_gambit_sac"
    if is_big_capture:
        return True, "salience_big_capture"
    if gives_check:
        return True, "salience_check"
    if abs(float(eval_swing or 0.0)) >= HIGH_SALIENCE_EVAL_SWING:
        return True, "salience_eval_swing"
    if facet_switched or yandere_spike:
        return True, "salience_facet_shift"
    interval = max(4, int(quiet_move_interval or QUIET_MOVE_TALK_INTERVAL))
    if int(quiet_moves_since_last_talk or 0) >= interval:
        return True, "periodic_quiet_talk"
    if auto_speak_prob is not None:
        r = (rng.random() if rng is not None else random.random())
        if r <= max(0.0, min(1.0, float(auto_speak_prob))):
            return True, "autonomous_talk"
    return False, "calm_move_throttled"


def compute_post_stream_wait_sec(
    planned_math_delay_s: float,
    stream_elapsed_s: float,
    min_natural_s: float = MIN_NATURAL_TIME_SEC,
    max_cap_s: float = 14.0,
) -> float:
    """
    Ket hop thoi gian nghi toan hoc (HumanThinkClock / Cohort pacing) voi thoi gian stream AI.
    Go tran cung 4.5s de khong bop phang CV nhip thoi gian (giu duoc pha deep tank 7-14s khi con nhieu gio).
    """
    cap = max(float(min_natural_s), float(max_cap_s))
    target_s = max(float(min_natural_s), min(cap, float(planned_math_delay_s)))
    return max(0.0, target_s - max(0.0, float(stream_elapsed_s)))


def _build_local_style_only_prompt(lang: str, tier: str, facet: str) -> str:
    """Compact zero-cliche system prompt for small local 4B models (prevents verbatim few-shot echoing)."""
    f_norm = _shiro_cd.normalize_commentary_facet(facet) if _shiro_cd is not None else str(facet or "TRICKSTER").upper()
    t_norm = str(tier or "CASUAL_PRO").strip().upper()
    tone_map_en = {
        "TRICKSTER": "playful, teasing, observant",
        "COLD_PRODIGY": "dry, calm, sharp, zero emojis",
        "SLEEPY_DEREDERE": "relaxed, unbothered, cozy",
        "YANDERE_BERSERK": "intense, locked-in, dramatic",
    }
    tone_map_vi = {
        "TRICKSTER": "tinh nghịch, trêu nhẹ, sắc bén",
        "COLD_PRODIGY": "lạnh, điềm tĩnh, ngắn gọn, không emoji",
        "SLEEPY_DEREDERE": "thư thả, nhẹ nhàng, lười biếng",
        "YANDERE_BERSERK": "căng thẳng, máu chiến, dứt khoát",
    }
    if lang == "vi":
        tone = tone_map_vi.get(f_norm, tone_map_vi["TRICKSTER"])
        fx_rule = "Được dùng [shake] hoặc [glitch] nhấn mạnh." if t_norm == "OVERDRIVE_HYPE" else "KHÔNG dùng [shake]/[glitch]."
        return (
            f"Bạn là Shiro, streamer cờ vua nói chuyện đời thường. TẦNG: {t_norm}. MẶT NẠ: {f_norm} ({tone}). "
            "Trả về ĐÚNG 1 câu ngắn (6–18 từ) phản ứng trực tiếp với sự thật [FACT] của nước đi vừa rồi. "
            "CẤM văn anime trung nhị, CẤM bịa ô cờ ngoài [FACT], CẤM lặp cụm cũ trong [RECENT_LINES_DO_NOT_REPEAT]. "
            f"{fx_rule} Chỉ xuất chữ thuần túy, không markdown, không JSON, không <think>."
        )
    tone = tone_map_en.get(f_norm, tone_map_en["TRICKSTER"])
    fx_rule = "You may wrap one peak phrase in [shake] or [glitch]." if t_norm == "OVERDRIVE_HYPE" else "Do NOT use [shake] or [glitch]."
    return (
        f"You are Shiro, a grounded chess streamer. TIER: {t_norm}. FACET: {f_norm} ({tone}). "
        "Reply with EXACTLY 1 fresh short sentence (6-18 words) reacting directly to the move in [FACT]. "
        "NO cringe anime phrasing, NO invented squares outside [FACT], NO repeating phrases from [RECENT_LINES_DO_NOT_REPEAT]. "
        f"{fx_rule} Plain text only. No markdown, no JSON, no <think>."
    )


def build_shiro_payload(
    *,
    tilt: float = 0.0,
    confidence: float = 5.0,
    fatigue: float = 0.0,
    mood_label: str = "Ngọt ngào rình mồi",
    event_desc: str = "",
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
    decided_move_desc: str = "",
    user_message: str = "",
    eval_text: str = "",
    facet: str = "TRICKSTER",
    if_line: str = "",
    plan_status: str = "NONE",
    player_trigger_tag: str = "",
    bond_memory_line: str = "",
    weakness_motif_tag: str = "",
    best_fix_move: str = "",
    recent_history: Optional[list[dict]] = None,
    chat_language: str = DEFAULT_CHAT_LANGUAGE,
    stream: bool = True,
    max_tokens: int = MAX_TOKENS,
    temperature: float = TEMPERATURE,
    top_p: float = TOP_P,
    frequency_penalty: float = FREQUENCY_PENALTY,
    presence_penalty: float = PRESENCE_PENALTY,
    style_angle: str = "",
    recent_lines: Optional[list[str]] = None,
    rotation_seed: Optional[int] = None,
    commentary_tier: str = "",
    use_few_shot_v47: bool = False,
) -> dict:
    """Tao payload chuan NVIDIA NIM qwen/qwen4-35b-a3b (chat_template_kwargs.enable_thinking=False, KHONG JSON)."""
    is_en = normalize_chat_language(chat_language) == "en"
    trig_clean = str(player_trigger_tag or "").strip()[:20]
    if is_en:
        facet_u = str(facet or "TRICKSTER").strip().upper()
        mood_en = _translate_tag_for_en(mood_label, _MOOD_VI_TO_EN, "")
        motif_en = _translate_tag_for_en(memory_motif_label, _MOTIF_VI_TO_EN, "")
        n_tag_en = _translate_tag_for_en(neural_tag, _NEURAL_VI_TO_EN, "")
        bf_raw = str(board_fact or "").strip()
        bf_en = "" if contains_vietnamese_text(bf_raw) else bf_raw[:72]
        mv_raw = str(decided_move_desc or "").strip()
        mv_en = "" if contains_vietnamese_text(mv_raw) else mv_raw[:52]
        parts = [f"F:{facet_u}(t{float(tilt):.0f},c{float(confidence):.0f},f{float(fatigue):.0f})"]
        if facet_u == "COLD_PRODIGY":
            parts.append("NO emoji/~")
        if mood_en and "sweet gambit" not in mood_en.lower():
            parts.append(f"M:{mood_en}")
        if eval_text:
            parts.append(f"E:{eval_text}")
        if str(plan_status or "").upper() in ("SNAP", "DISRUPTED", "OPPORTUNITY_OVERRIDE"):
            parts.append(f"P:{str(plan_status).upper()}")
        if trig_clean:
            parts.append(f"TRG:{trig_clean}")
        if str(event_flag or "").strip() == "SWEET_TRAP":
            pct = int(round(max(0.0, min(1.0, float(maia_trap_prob or 0.0))) * 100))
            parts.append(f"SWEET_TRAP({pct}%,-{float(eval_drop or 0.0):.1f})")
        if memory_tier == "CLEAR_MEMORY":
            pct = int(round(max(0.0, min(1.0, float(memory_retention or 0.0))) * 100))
            m_sfx = f":{motif_en}" if motif_en else ""
            parts.append(f"MEM_CLEAR({pct}%{m_sfx})")
        elif memory_tier == "FADING_MEMORY":
            pct = int(round(max(0.0, min(1.0, float(memory_retention or 0.0))) * 100))
            m_sfx = f":{motif_en}" if motif_en else ""
            parts.append(f"MEM_FADE({pct}%{m_sfx})+{HESITATE_MARKER}")
        if n_tag_en:
            parts.append(f"Brain:{n_tag_en[:32]}")
        if bf_en:
            parts.append(f"[FACT]:{bf_en}")
        if if_line:
            parts.append(f"[IF-PLAN]:{str(if_line).strip()[:96]}")
        elif mv_en:
            parts.append(f"Mv:{mv_en}")
        u_msg = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", str(user_message or "")).strip()[:140]
        if u_msg:
            parts.append(f'U:"{u_msg}"')
        angle_en = str(style_angle or "").strip() or pick_next_dialogue_angle(lang="en")
        if angle_en and not contains_vietnamese_text(angle_en):
            parts.append(f"V:{angle_en[:40]}")
        if bond_memory_line and str(bond_memory_line).strip():
            parts.append(str(bond_memory_line).strip()[:115])
        wm_en = str(weakness_motif_tag or "").strip().upper()[:28]
        bf_fix_en = str(best_fix_move or "").strip()[:12]
        if wm_en:
            parts.append(f"[WEAK:{wm_en}" + (f"|FIX:{bf_fix_en}]" if bf_fix_en else "]"))
        tier_clean = str(commentary_tier or "").strip().upper()
        if tier_clean:
            facet_norm = _shiro_cd.normalize_commentary_facet(facet_u) if _shiro_cd is not None else facet_u
            parts.append(f"[TIER:{tier_clean}|FACET:{facet_norm}]")
        if isinstance(recent_lines, list) and recent_lines:
            dedup_rl: list[str] = []
            for rl in reversed(recent_lines):
                s_rl = re.sub(r"\s+", " ", str(rl or "")).strip()[:52]
                if s_rl and (not contains_vietnamese_text(s_rl)) and s_rl not in dedup_rl:
                    dedup_rl.append(s_rl)
                if len(dedup_rl) >= LOCAL_PROMPT_RECENT_LINES_MAX:
                    break
            if dedup_rl:
                parts.append("React to THIS move freshly (do not echo example replies).")
                parts.append(f"[RECENT_LINES_DO_NOT_REPEAT]:{'|'.join(json.dumps(x, ensure_ascii=False) for x in dedup_rl)}")
        else:
            r_lines = extract_recent_assistant_lines(recent_history, max_items=4, max_chars=42, skip_vietnamese=True)
            if r_lines:
                joined = "|".join(f'"{ln}"' for ln in r_lines)
                parts.append(f"[RECENT_LINES_DO_NOT_REPEAT]:{joined}")
        if use_few_shot_v47 and _shiro_cd is not None:
            sys_prompt = _build_local_style_only_prompt("en", tier_clean or "CASUAL_PRO", facet_u)
        else:
            sys_prompt = SHIRO_SYSTEM_PROMPT_EN
    else:
        facet_u = str(facet or "TRICKSTER").strip().upper()
        parts = [
            f"Mặt nạ: {facet_u}. Tâm trạng hiện tại: {mood_label} (cay cú {float(tilt):.1f}/10, tự tin {float(confidence):.1f}/10, mệt {float(fatigue):.1f}/10)."
        ]
        if eval_text:
            parts.append(f"Thế cờ: {eval_text}.")
        if trig_clean:
            parts.append(f"Sự kiện nước đi: {trig_clean}.")
        if str(event_flag or "").strip() == "SWEET_TRAP":
            pct = int(round(max(0.0, min(1.0, float(maia_trap_prob or 0.0))) * 100))
            parts.append(
                f"[SỰ KIỆN SWEET_TRAP]: Anh vừa đi nước trông rất tự nhiên (Maia3 {pct}%) nhưng tụt mạnh -{float(eval_drop or 0.0):.1f} điểm! Hãy hào hứng kiểu streamer bắt thóp tâm lý."
            )
        if memory_tier == "CLEAR_MEMORY":
            pct = int(round(max(0.0, min(1.0, float(memory_retention or 0.0))) * 100))
            m_lbl = f" ({memory_motif_label})" if memory_motif_label else ""
            parts.append(f"[KÝ ỨC RÕ RÀNG {pct}%]: Nhớ rất rõ bẫy cũ này{m_lbl}, tự tin khoe trí nhớ và né bẫy.")
        elif memory_tier == "FADING_MEMORY":
            pct = int(round(max(0.0, min(1.0, float(memory_retention or 0.0))) * 100))
            m_lbl = f" ({memory_motif_label})" if memory_motif_label else ""
            parts.append(
                f'[KÝ ỨC MỜ NHẠT {pct}%]: Nhớ mang máng từng bị đau ở đây{m_lbl} nhưng quên chi tiết, bối rối kiểu "Ủa thế này quen quen mà quên mất nhánh sau rồi..." kèm {HESITATE_MARKER}.'
            )
        if king_zone_summary:
            parts.append(f"Vùng Vua CHREST: {king_zone_summary}.")
        m_tag = str(milestone_tag or "").strip()[:96]
        if m_tag:
            parts.append(m_tag)
        n_tag = str(neural_tag or "").strip()[:40]
        if n_tag:
            parts.append(n_tag)
        if event_desc:
            parts.append(f"Sự kiện: {event_desc}.")
        if board_fact:
            parts.append(
                f"[SỰ THẬT BÀN CỜ]: {board_fact}. (CHỈ bình luận theo sự thật này, nhắc >=1 chi tiết cụ thể)."
            )
        if if_line:
            parts.append(f"[IF-PLAN]: {str(if_line).strip()[:96]}")
        if decided_move_desc:
            parts.append(f"Nước em đã chốt cứng sắp đi: {decided_move_desc} (không đổi nước, không đọc mã tọa độ robot).")
        u_msg = re.sub(r"[\r\n\t\x00-\x1f\x7f]+", " ", str(user_message or "")).strip()[:240]
        if u_msg:
            parts.append(f"Anh vừa nhắn: \"{u_msg}\"")
        if bond_memory_line and str(bond_memory_line).strip():
            parts.append(str(bond_memory_line).strip()[:115])
        wm_vi = str(weakness_motif_tag or "").strip().upper()[:28]
        bf_fix_vi = str(best_fix_move or "").strip()[:12]
        if wm_vi:
            fix_sfx = f" (nước sửa: {bf_fix_vi})" if bf_fix_vi else ""
            parts.append(f"[ĐIỂM YẾU:{wm_vi}]{fix_sfx}")
        angle = str(style_angle or "").strip() or pick_next_dialogue_angle()
        parts.append(f"Nhịp:{angle[:48]}")
        if isinstance(recent_lines, list) and recent_lines:
            dedup_vi: list[str] = []
            for rl in reversed(recent_lines):
                s_rl = re.sub(r"\s+", " ", str(rl or "")).strip()[:64]
                if s_rl and s_rl not in dedup_vi:
                    dedup_vi.append(s_rl)
                if len(dedup_vi) >= LOCAL_PROMPT_RECENT_LINES_MAX:
                    break
            if dedup_vi:
                parts.append(f"[RECENT_LINES_DO_NOT_REPEAT]: {'|'.join(json.dumps(x, ensure_ascii=False) for x in dedup_vi)}")
        else:
            r_lines_vi = extract_recent_assistant_lines(recent_history, max_items=4, max_chars=44, skip_vietnamese=False)
            if r_lines_vi:
                joined = "|".join(f'"{ln}"' for ln in r_lines_vi)
                parts.append(f"[RECENT_LINES_DO_NOT_REPEAT]: {joined}")
        openings = extract_recent_openings(recent_history, max_items=3)
        if openings:
            banned = "|".join(f'"{o}"' for o in openings)
            parts.append(f"Tránh mở đầu:{banned}.")
        tier_clean_vi = str(commentary_tier or "").strip().upper()
        if tier_clean_vi:
            facet_norm_vi = _shiro_cd.normalize_commentary_facet(facet_u) if _shiro_cd is not None else facet_u
            parts.append(f"[TẦNG:{tier_clean_vi}|MẶT_NẠ:{facet_norm_vi}]")
        parts.append("Chỉ trả về đúng 1 câu ngắn 6–18 từ tiếng Việt cờ vua đời thường, không JSON.")
        if use_few_shot_v47 and _shiro_cd is not None:
            sys_prompt = _build_local_style_only_prompt("vi", tier_clean_vi or "CASUAL_PRO", facet_u)
        else:
            sys_prompt = SHIRO_SYSTEM_PROMPT

    messages: list[dict] = [{"role": "system", "content": sys_prompt}]
    if isinstance(recent_history, list):
        for item in recent_history[-6:]:
            if not isinstance(item, dict):
                continue
            r = str(item.get("role", "")).strip()
            c = str(item.get("content", "")).strip()[:140]
            if r not in ("user", "assistant") or not c:
                continue
            # Avoid priming English mode with older Vietnamese assistant replies
            if is_en and r == "assistant" and contains_vietnamese_text(c):
                continue
            messages.append({"role": r, "content": c})
    messages.append({"role": "user", "content": " ".join(parts)})

    payload = {
        "model": SHIRO_MODEL,
        "messages": messages,
        "max_tokens": int(max(60, min(80, max_tokens))),
        "temperature": float(temperature),
        "top_p": float(max(0.1, min(1.0, top_p))),
        "frequency_penalty": float(max(0.0, min(1.5, frequency_penalty))),
        "presence_penalty": float(max(0.0, min(1.5, presence_penalty))),
        "stream": bool(stream),
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }

    # Strictly keep English single-turn payloads with [BOND]/[MEMORY] under SINGLE_TURN_TOKEN_CEILING (220)
    ceiling = int(getattr(_shiro_fp, "SINGLE_TURN_TOKEN_CEILING", 220)) if _shiro_fp is not None else 220
    if is_en and bond_memory_line and estimate_payload_tokens(payload) >= ceiling:
        # 1) Drop oldest history messages first (preserve RECENT_LINES anti-repeat cue as long as possible)
        while len(payload["messages"]) > 2 and estimate_payload_tokens(payload) >= ceiling:
            payload["messages"].pop(1)
        # 2) Drop V: style angle cue if still tight
        if estimate_payload_tokens(payload) >= ceiling:
            u_txt = payload["messages"][-1]["content"]
            u_txt = re.sub(r"\s*V:[^\[]*", " ", u_txt).strip()
            payload["messages"][-1]["content"] = re.sub(r"\s{2,}", " ", u_txt)
        # 3) Drop RECENT_LINES block only if still over budget
        if estimate_payload_tokens(payload) >= ceiling:
            u_txt = payload["messages"][-1]["content"]
            u_txt = re.sub(r"\s*\[RECENT_LINES_DO_NOT_REPEAT\]:.*$", "", u_txt).strip()
            payload["messages"][-1]["content"] = u_txt
        # 4) Hard-trim user content only as final guardrail
        if estimate_payload_tokens(payload) >= ceiling:
            max_u = max(60, (ceiling - 1) * 3 - len(sys_prompt) - 30)
            payload["messages"][-1]["content"] = payload["messages"][-1]["content"][:max_u].strip()
    return payload


def parse_sse_delta_line(raw_line: str) -> tuple[Optional[str], bool]:
    """
    Phan tich 1 dong SSE tu NVIDIA NIM.
    Tra ve (delta_text_or_None, is_done).
    """
    line = str(raw_line or "").strip()
    if not line or not line.startswith("data:"):
        return None, False
    data_str = line[5:].strip()
    if data_str == "[DONE]":
        return None, True
    try:
        obj = json.loads(data_str)
    except Exception:
        return None, False
    if not isinstance(obj, dict):
        return None, False
    choices = obj.get("choices")
    if isinstance(choices, list) and choices:
        c0 = choices[0] or {}
        delta = c0.get("delta")
        if isinstance(delta, dict):
            content = delta.get("content")
            if isinstance(content, str) and content:
                return content, False
        msg = c0.get("message")
        if isinstance(msg, dict):
            content = msg.get("content")
            if isinstance(content, str) and content:
                return content, False
    return None, False


def estimate_payload_tokens(payload: dict) -> int:
    """Uoc luong so token dau vao (~3.2 ky tu/token cho tieng Viet) de kiem soat tran tiet kiem quota."""
    msgs = payload.get("messages") if isinstance(payload, dict) else []
    total_chars = 0
    if isinstance(msgs, list):
        for m in msgs:
            if isinstance(m, dict):
                total_chars += len(str(m.get("content", "") or "")) + 12
    return max(1, (total_chars + 2) // 3)


class HttpNimError(OSError):
    """HTTP error tu NVIDIA NIM kem status va trich doan body an toan (khong lo API key)."""

    def __init__(self, status: int, body_snippet: str = ""):
        self.status = int(status)
        self.body_snippet = str(body_snippet or "")[:240]
        super().__init__(f"HTTP_{self.status}")


def _sanitize_error_snippet(raw: str, api_key: str = "") -> str:
    txt = re.sub(r"\s+", " ", str(raw or "")).strip()
    if api_key:
        txt = txt.replace(api_key, "[REDACTED]")
    txt = re.sub(r"nvapi-[A-Za-z0-9_\-]+", "[REDACTED]", txt)
    txt = re.sub(r"Bearer\s+\S+", "Bearer [REDACTED]", txt, flags=re.IGNORECASE)
    return txt[:180]


def _should_drop_reasoning_effort(status: int, body_snippet: str) -> bool:
    if status not in (400, 422):
        return False
    low = str(body_snippet or "").lower()
    if not low:
        return False
    return any(
        k in low
        for k in (
            "reasoning_effort",
            "extra inputs are not permitted",
            "unknown field",
            "unexpected keyword",
            "unrecognized",
            "not supported",
        )
    )


class _NimKeepAliveClient:
    """Thread-safe HTTP/1.1 Keep-Alive connection pool cho NVIDIA NIM (giam do tre TLS handshake)."""

    def __init__(
        self,
        endpoint: str = NVIDIA_NIM_ENDPOINT,
        connection_factory: Optional[Callable[[str, int, float], object]] = None,
    ):
        parsed = urlparse(endpoint)
        self.scheme = parsed.scheme or "https"
        self.host = parsed.hostname or "integrate.api.nvidia.com"
        self.port = parsed.port or (443 if self.scheme == "https" else 80)
        self.path = parsed.path or "/v1/chat/completions"
        if parsed.query:
            self.path = f"{self.path}?{parsed.query}"
        self._factory = connection_factory
        self._lock = threading.Lock()
        self._conn = None
        self.created_connections = 0
        self.requests_sent = 0

    def _new_conn(self, timeout_sec: float):
        self.created_connections += 1
        if callable(self._factory):
            return self._factory(self.host, self.port, timeout_sec)
        if self.scheme == "http":
            return http.client.HTTPConnection(self.host, self.port, timeout=timeout_sec)
        return http.client.HTTPSConnection(self.host, self.port, timeout=timeout_sec)

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

    def post_sse_lines(
        self,
        headers: dict,
        body_bytes: bytes,
        timeout_sec: float,
        ttft_timeout_sec: Optional[float] = None,
    ) -> tuple[list[bytes], bool]:
        """Gui POST voi Connection: keep-alive; bat HTTP 202/4xx/5xx va TTFT timeout."""
        req_headers = dict(headers)
        req_headers["Host"] = self.host
        req_headers["Connection"] = "keep-alive"
        req_headers["Content-Length"] = str(len(body_bytes))
        reused = False
        first_byte_budget = (
            max(0.25, min(float(timeout_sec), float(ttft_timeout_sec)))
            if ttft_timeout_sec is not None
            else float(timeout_sec)
        )
        with self._lock:
            for retry_stale in range(2):
                if self._conn is None:
                    self._conn = self._new_conn(first_byte_budget)
                    reused = False
                else:
                    reused = True
                    sock = getattr(self._conn, "sock", None)
                    if sock is not None and hasattr(sock, "settimeout"):
                        try:
                            sock.settimeout(first_byte_budget)
                        except Exception:
                            pass
                    elif hasattr(self._conn, "timeout"):
                        try:
                            self._conn.timeout = first_byte_budget
                        except Exception:
                            pass
                try:
                    req_t0 = time.monotonic()
                    self.requests_sent += 1
                    self._conn.request("POST", self.path, body=body_bytes, headers=req_headers)
                    resp = self._conn.getresponse()
                    status = int(getattr(resp, "status", 200))
                    if status == 202 or status >= 400:
                        snippet = ""
                        try:
                            err_b = resp.read()
                            if isinstance(err_b, (bytes, bytearray)):
                                snippet = err_b.decode("utf-8", errors="ignore")
                            else:
                                snippet = str(err_b or "")
                        except Exception:
                            snippet = ""
                        try:
                            self._conn.close()
                        except Exception:
                            pass
                        self._conn = None
                        raise HttpNimError(status, snippet)
                    lines: list[bytes] = []
                    got_first_data = False
                    for raw_b in resp:
                        if not got_first_data:
                            raw_s = raw_b.decode("utf-8", errors="ignore") if isinstance(raw_b, (bytes, bytearray)) else str(raw_b or "")
                            if ttft_timeout_sec is not None and (time.monotonic() - req_t0) > float(ttft_timeout_sec):
                                try:
                                    self._conn.close()
                                except Exception:
                                    pass
                                self._conn = None
                                raise TimeoutError(f"ttft_timeout>{float(ttft_timeout_sec):.1f}s")
                            delta_chk, done_chk = parse_sse_delta_line(raw_s)
                            if delta_chk or done_chk:
                                got_first_data = True
                                rem = max(0.4, float(timeout_sec) - (time.monotonic() - req_t0))
                                sock = getattr(self._conn, "sock", None)
                                if sock is not None and hasattr(sock, "settimeout"):
                                    try:
                                        sock.settimeout(rem)
                                    except Exception:
                                        pass
                        lines.append(raw_b)
                    if not got_first_data and ttft_timeout_sec is not None and (time.monotonic() - req_t0) > float(ttft_timeout_sec):
                        try:
                            self._conn.close()
                        except Exception:
                            pass
                        self._conn = None
                        raise TimeoutError(f"ttft_timeout>{float(ttft_timeout_sec):.1f}s")
                    will_close = bool(getattr(resp, "will_close", False))
                    if will_close:
                        try:
                            self._conn.close()
                        except Exception:
                            pass
                        self._conn = None
                    return lines, reused
                except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError, http.client.CannotSendRequest):
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                    if retry_stale == 0 and reused:
                        continue
                    raise
                except HttpNimError:
                    raise
                except Exception:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                    raise
        return [], reused


_DEFAULT_NIM_CLIENT = _NimKeepAliveClient()
_DEFAULT_CIRCUIT_BREAKER = NimModelCircuitBreaker()


def get_nim_status_snapshot(config: Optional[dict] = None) -> dict:
    """Trang thai model NIM active + danh sach model dang cooldown cho log/diagnostics."""
    models = resolve_nim_models(config)
    return _DEFAULT_CIRCUIT_BREAKER.snapshot(models)


def stream_shiro_thought(
    *,
    api_key: str,
    payload: dict,
    on_delta: Optional[Callable[[str, str], None]] = None,
    timeout_sec: float = HARD_TIMEOUT_SEC,
    ttft_timeout_sec: float = TTFT_TIMEOUT_SEC,
    abort_check: Optional[Callable[[], bool]] = None,
    offline_fallback_text: str = "",
    retries: int = 0,
    keep_alive_client: Optional[_NimKeepAliveClient] = None,
    models: Optional[list[str]] = None,
    circuit_breaker: Optional[NimModelCircuitBreaker] = None,
    config: Optional[dict] = None,
    facet: str = "TRICKSTER",
    log_fn: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Stream SSE truc tiep tu NVIDIA NIM voi Multi-Model Auto-Failover & Circuit-Breaker:
    - Thu lan luot cac model trong DEFAULT_NIM_MODELS (hoac override NVIDIA_NIM_MODEL / shiro_nim_model).
    - Dat dung chuan vLLM: chat_template_kwargs={"enable_thinking": False}, reasoning_effort="none".
    - Neu model nao bao 400/422 vi truong la `reasoning_effort`, tu bo truong do va retry model do 1 lan sach.
    - Neu model gap HTTP 202/429/500/502/503/504, loi mang, empty stream, hoac TTFT > 2.2s ->
      danh dau cooldown 3 phut va lap tuc failover sang model ke tiep. Chi ve Offline khi ca 3 model deu loi.
    """
    t0 = time.monotonic()
    hard_limit = max(0.6, min(MAX_ALLOWED_TIMEOUT_SEC, float(timeout_sec)))
    ttft_limit = max(0.25, min(6.0, float(ttft_timeout_sec)))
    key = str(api_key or "").strip()
    breaker = circuit_breaker if circuit_breaker is not None else _DEFAULT_CIRCUIT_BREAKER
    model_list = [str(m).strip() for m in models if str(m).strip()] if models else resolve_nim_models(config)
    if not model_list:
        model_list = list(DEFAULT_NIM_MODELS)

    def _warn(msg: str) -> None:
        safe_msg = f"[SHIRO-NIM] {_sanitize_error_snippet(msg, key)}"
        _NIM_LOGGER.warning(safe_msg)
        if log_fn is not None:
            try:
                log_fn(safe_msg)
            except Exception:
                pass

    fb_clean_early, fb_hes_early = extract_hesitate_marker(strip_thinking_blocks(offline_fallback_text))
    if _shiro_fp is not None:
        fb_clean_early = _shiro_fp.sanitize_facet_text(fb_clean_early, facet)

    if not key:
        return {
            "text": fb_clean_early,
            "used_llm": False,
            "has_hesitate": fb_hes_early,
            "fallback_reason": "missing_api_key",
            "model": model_list[0],
            "active_model": breaker.get_active_model(model_list),
            "attempted_models": [],
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }

    candidates = breaker.get_candidate_models(model_list)
    if not candidates:
        _warn("Tat ca model Cloud dang trong cooldown 3 phut -> dung Dynamic Offline Fallback")
        return {
            "text": fb_clean_early,
            "used_llm": False,
            "has_hesitate": fb_hes_early,
            "fallback_reason": "all_models_cooldown",
            "model": model_list[0],
            "active_model": breaker.get_active_model(model_list),
            "attempted_models": [],
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }

    # Chuan hoa payload nen: KHONG dat enable_thinking o top-level, giu chat_template_kwargs + reasoning_effort
    base_payload = dict(payload)
    base_payload.pop("enable_thinking", None)
    base_payload["stream"] = True
    base_payload["chat_template_kwargs"] = {"enable_thinking": False}
    base_payload.setdefault("reasoning_effort", "none")
    base_payload["max_tokens"] = max(60, min(80, int(base_payload.get("max_tokens", MAX_TOKENS) or MAX_TOKENS)))
    base_payload.setdefault("temperature", TEMPERATURE)
    base_payload.setdefault("top_p", TOP_P)

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    client = keep_alive_client or _DEFAULT_NIM_CLIENT
    extra_retries = max(0, min(2, int(retries)))
    attempted_models: list[str] = []
    last_reason = ""
    last_model_tried = candidates[0]

    for idx, candidate_model in enumerate(candidates):
        if abort_check is not None and abort_check():
            last_reason = "aborted"
            break
        remaining_budget = hard_limit - (time.monotonic() - t0)
        if idx > 0 and remaining_budget <= 0.35:
            last_reason = last_reason or "timeout_deadline"
            _warn(f"Het ngan sach thoi gian ({round(time.monotonic() - t0, 2)}s/{hard_limit:.1f}s) truoc khi thu {candidate_model}")
            break
        if idx == 0 and remaining_budget <= 0.35:
            last_reason = "timeout_deadline"
            break

        last_model_tried = candidate_model
        attempted_models.append(candidate_model)
        safe_payload = dict(base_payload)
        safe_payload["model"] = candidate_model
        max_attempts = 1 + (extra_retries if len(candidates) == 1 else 0)
        dropped_reasoning_effort = False
        acc_parts: list[str] = []
        last_emitted_clean = ""
        model_reason = ""
        should_failover = False

        attempt = 0
        while attempt < max_attempts:
            attempt += 1
            if abort_check is not None and abort_check():
                model_reason = "aborted"
                break
            rem_now = hard_limit - (time.monotonic() - t0)
            if rem_now <= 0.3:
                model_reason = "timeout_deadline"
                should_failover = True
                _warn(f"[{candidate_model}] Timeout sau {round(time.monotonic() - t0, 2)}s (deadline {hard_limit:.1f}s)")
                break
            acc_parts = []
            last_emitted_clean = ""
            model_reason = ""
            should_failover = False
            body_bytes = json.dumps(safe_payload, ensure_ascii=False).encode("utf-8")
            try:
                per_model_ttft = max(0.25, min(ttft_limit, rem_now))
                raw_lines, _reused = client.post_sse_lines(
                    headers,
                    body_bytes,
                    rem_now,
                    ttft_timeout_sec=per_model_ttft,
                )
                for raw_b in raw_lines:
                    if abort_check is not None and abort_check():
                        model_reason = "aborted"
                        break
                    if (time.monotonic() - t0) >= hard_limit:
                        model_reason = "timeout_deadline"
                        _warn(f"[{candidate_model}] Stream timeout sau {round(time.monotonic() - t0, 2)}s")
                        break
                    try:
                        line = raw_b.decode("utf-8", errors="ignore")
                    except Exception:
                        continue
                    delta, is_done = parse_sse_delta_line(line)
                    if delta:
                        acc_parts.append(delta)
                        stripped = strip_thinking_blocks("".join(acc_parts), hide_partial_tag=True)
                        clean_so_far, _ = extract_hesitate_marker(stripped)
                        if _shiro_fp is not None:
                            clean_so_far = _shiro_fp.sanitize_facet_text(clean_so_far, facet)
                        if on_delta is not None and clean_so_far and clean_so_far != last_emitted_clean:
                            last_emitted_clean = clean_so_far
                            try:
                                on_delta(delta, clean_so_far)
                            except Exception:
                                pass
                    if is_done:
                        break
            except HttpNimError as exc:
                snippet = _sanitize_error_snippet(exc.body_snippet, key)
                model_reason = f"http_{exc.status}"
                _warn(f"[{candidate_model}] HTTP {exc.status}: {snippet or 'request rejected'}")
                if (
                    (not dropped_reasoning_effort)
                    and ("reasoning_effort" in safe_payload)
                    and _should_drop_reasoning_effort(exc.status, snippet)
                ):
                    dropped_reasoning_effort = True
                    safe_payload.pop("reasoning_effort", None)
                    _warn(f"[{candidate_model}] Bo truong reasoning_effort va thu lai sach 1 lan")
                    if (hard_limit - (time.monotonic() - t0)) > 0.35:
                        attempt -= 1
                        continue
                if exc.status in (401, 403):
                    should_failover = False
                else:
                    should_failover = True
            except (TimeoutError, OSError, http.client.HTTPException) as exc:
                exc_msg = _sanitize_error_snippet(str(exc), key)
                model_reason = f"ttft_timeout" if "ttft_timeout" in exc_msg.lower() else f"net_err:{type(exc).__name__}"
                should_failover = True
                _warn(f"[{candidate_model}] {type(exc).__name__}: {exc_msg or 'connection error'}")
            except Exception as exc:
                exc_msg = _sanitize_error_snippet(str(exc), key)
                model_reason = f"err:{type(exc).__name__}"
                should_failover = True
                _warn(f"[{candidate_model}] {type(exc).__name__}: {exc_msg or 'unexpected error'}")

            cleaned_candidate = strip_thinking_blocks("".join(acc_parts)).strip()
            if cleaned_candidate or model_reason == "aborted":
                break
            if attempt < max_attempts and not should_failover and (hard_limit - (time.monotonic() - t0)) > 1.8:
                time.sleep(0.15)
                continue
            break

        final_stripped = strip_thinking_blocks("".join(acc_parts))
        full_text, has_hesitate = extract_hesitate_marker(final_stripped)
        if _shiro_fp is not None:
            full_text = _shiro_fp.sanitize_facet_text(full_text, facet)

        if full_text and not model_reason:
            breaker.mark_success(candidate_model)
            return {
                "text": full_text,
                "used_llm": True,
                "has_hesitate": has_hesitate,
                "fallback_reason": "",
                "model": candidate_model,
                "active_model": candidate_model,
                "attempted_models": attempted_models,
                "elapsed_sec": round(time.monotonic() - t0, 3),
            }
        if full_text and model_reason in ("timeout_deadline", "timeout_3_5s"):
            breaker.mark_success(candidate_model)
            return {
                "text": full_text,
                "used_llm": True,
                "has_hesitate": has_hesitate,
                "fallback_reason": "truncated_timeout",
                "model": candidate_model,
                "active_model": candidate_model,
                "attempted_models": attempted_models,
                "elapsed_sec": round(time.monotonic() - t0, 3),
            }

        last_reason = model_reason or "empty_stream"
        if last_reason in ("aborted", "http_401", "http_403"):
            break
        breaker.mark_failed(candidate_model, last_reason)
        if idx + 1 < len(candidates):
            _warn(f"Cooldown 3m cho {candidate_model} ({last_reason}) -> failover sang {candidates[idx + 1]}")
        else:
            _warn(f"Cooldown 3m cho {candidate_model} ({last_reason}) -> het model Cloud, ve Offline")

    return {
        "text": fb_clean_early,
        "used_llm": False,
        "has_hesitate": fb_hes_early,
        "fallback_reason": last_reason or "empty_stream",
        "model": last_model_tried,
        "active_model": breaker.get_active_model(model_list),
        "attempted_models": attempted_models,
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


def normalize_llm_provider(raw: object) -> str:
    val = str(raw or "local").strip().lower()
    if val in ("offline", "off", "none", "nim_cloud", "cloud", "nim"):
        return "offline"
    return "local"


def resolve_llm_provider(config: Optional[dict] = None) -> str:
    env_p = str(os.environ.get("SHIRO_LLM_PROVIDER", "") or "").strip()
    if env_p:
        return normalize_llm_provider(env_p)
    if isinstance(config, dict):
        return normalize_llm_provider(config.get("llm_provider", "local"))
    return "local"


def resolve_local_llm_url(config: Optional[dict] = None) -> str:
    env_u = str(os.environ.get("SHIRO_LOCAL_LLM_URL", "") or "").strip()
    if env_u:
        return env_u.rstrip("/")
    if isinstance(config, dict):
        cfg_u = str(config.get("local_llm_url", "") or "").strip()
        if cfg_u:
            return cfg_u.rstrip("/")
    return LOCAL_LLM_DEFAULT_URL


def resolve_local_llm_model(config: Optional[dict] = None) -> str:
    env_m = str(os.environ.get("SHIRO_LOCAL_LLM_MODEL", "") or "").strip()
    if env_m:
        return env_m
    if isinstance(config, dict):
        cfg_m = str(config.get("local_llm_model", "") or "").strip()
        if cfg_m:
            return cfg_m
    return DEFAULT_LOCAL_MODEL


def _is_lm_studio_url(base_url: str) -> bool:
    low = str(base_url or "").lower()
    return ":1234" in low or low.endswith("/v1")


def _validate_local_llm_url(base_url: str) -> tuple[bool, str]:
    url_clean = str(base_url or LOCAL_LLM_DEFAULT_URL).strip().rstrip("/")
    parsed = urlparse(url_clean)
    if parsed.scheme not in ("http", "https") or parsed.username or parsed.password:
        return False, "invalid_local_url"
    host = (parsed.hostname or "").lower().strip("[]")
    if not host:
        return False, "invalid_local_url"
    allowed = {"127.0.0.1", "localhost", "::1"}
    env_u = str(os.environ.get("SHIRO_LOCAL_LLM_URL", "") or "").strip()
    if env_u:
        try:
            env_host = (urlparse(env_u).hostname or "").lower().strip("[]")
            if env_host:
                allowed.add(env_host)
        except Exception:
            pass
    if host not in allowed:
        return False, "invalid_local_url"
    return True, url_clean


_EMBED_MODEL_RE = re.compile(r"embed|bge-|e5-|nomic-|mxbai-|whisper|tts", re.IGNORECASE)


def _pick_lightweight_local_model(available: list[str], preferred: str) -> str:
    if not available:
        return preferred
    chat_models = [m for m in available if not _EMBED_MODEL_RE.search(m)]
    pool = chat_models if chat_models else available
    pref_low = str(preferred or "").strip().lower()
    for m in pool:
        if m.lower() == pref_low or m.lower().startswith(pref_low):
            return m
    # Prefer installed chat model families (qwen3/qwen2.5/qwen/llama3/gemma/mistral/phi/deepseek)
    for fam in ("qwen3", "qwen2.5", "qwen", "llama3", "gemma", "mistral", "phi", "deepseek"):
        for m in pool:
            if fam in m.lower():
                return m
    # Fallback: prefer small quantized sizes for smooth laptop performance
    small_hints = ("3b", "4b", "e4b", "2b", "1.5b", "1b", "mini", "7b", "8b")
    for hint in small_hints:
        for m in pool:
            if hint in m.lower():
                return m
    return pool[0]


class _LocalKeepAlivePool:
    """Thread-safe persistent HTTP keep-alive pool for local Ollama/LM Studio (zero extra deps)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._idle: dict[tuple[str, str, int, str], list[http.client.HTTPConnection]] = {}

    def acquire(self, scheme: str, host: str, port: int, role: str, timeout_sec: float) -> tuple[http.client.HTTPConnection, bool]:
        key = (scheme, host, int(port), role)
        with self._lock:
            bucket = self._idle.get(key)
            if bucket:
                conn = bucket.pop()
                conn.timeout = timeout_sec
                sock = getattr(conn, "sock", None)
                if sock is not None:
                    try:
                        sock.settimeout(timeout_sec)
                    except OSError:
                        pass
                return conn, True
        conn = (
            http.client.HTTPSConnection(host, port, timeout=timeout_sec)
            if scheme == "https"
            else http.client.HTTPConnection(host, port, timeout=timeout_sec)
        )
        return conn, False

    def release(self, scheme: str, host: str, port: int, role: str, conn: http.client.HTTPConnection, *, reusable: bool) -> None:
        if not reusable:
            try:
                conn.close()
            except Exception:
                pass
            return
        key = (scheme, host, int(port), role)
        with self._lock:
            bucket = self._idle.setdefault(key, [])
            if len(bucket) < 2:
                bucket.append(conn)
                return
        try:
            conn.close()
        except Exception:
            pass

    def close_all(self) -> None:
        with self._lock:
            buckets = list(self._idle.values())
            self._idle.clear()
        for bucket in buckets:
            for conn in bucket:
                try:
                    conn.close()
                except Exception:
                    pass


_LOCAL_HTTP_POOL = _LocalKeepAlivePool()
_LOCAL_TRANSIENT_ERR_TAGS = (
    "local_empty",
    "local_err:RemoteDisconnected",
    "local_err:ConnectionResetError",
    "local_err:BrokenPipeError",
    "local_err:CannotSendRequest",
)


def probe_local_llm(
    base_url: str = LOCAL_LLM_DEFAULT_URL,
    preferred_model: str = DEFAULT_LOCAL_MODEL,
    timeout_sec: float = LOCAL_PROBE_TIMEOUT_SEC,
) -> dict:
    """
    Probe local Ollama (/api/tags) or LM Studio (/v1/models) using a pooled keep-alive connection.
    Retries once automatically if a reused keep-alive socket was closed by the server.
    """
    ok_url, url_or_err = _validate_local_llm_url(base_url)
    if not ok_url:
        return {
            "ok": False,
            "engine": "ollama",
            "url": "",
            "model": "",
            "latency_ms": 0.0,
            "reason": url_or_err,
        }
    url_clean = url_or_err
    is_lm = _is_lm_studio_url(url_clean)
    parsed = urlparse(url_clean)
    scheme = parsed.scheme or "http"
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if scheme == "https" else 80)
    prefix = parsed.path.rstrip("/")
    probe_path = f"{prefix}/models" if (is_lm and prefix.endswith("/v1")) else (f"{prefix}/v1/models" if is_lm else f"{prefix}/api/tags")
    t0 = time.monotonic()
    t_out = max(0.05, min(5.0, float(timeout_sec)))
    last_exc: Optional[BaseException] = None
    for attempt in range(2):
        conn = None
        reused = False
        reusable = False
        try:
            conn, reused = _LOCAL_HTTP_POOL.acquire(scheme, host, port, "probe", t_out)
            conn.request(
                "GET",
                probe_path,
                headers={"Host": host, "Accept": "application/json", "Connection": "keep-alive"},
            )
            resp = conn.getresponse()
            status = int(getattr(resp, "status", 0))
            body_raw = resp.read().decode("utf-8", errors="ignore")
            conn_hdr = str(resp.getheader("Connection") or "").lower()
            reusable = (conn_hdr != "close") and (not getattr(resp, "will_close", False))
            if status < 200 or status >= 300:
                return {
                    "ok": False,
                    "engine": "lmstudio" if is_lm else "ollama",
                    "url": url_clean,
                    "model": "",
                    "latency_ms": round((time.monotonic() - t0) * 1000.0, 1),
                    "reason": f"http_{status}",
                }
            data = json.loads(body_raw)
            names: list[str] = []
            if is_lm:
                for item in data.get("data", []) if isinstance(data, dict) else []:
                    if isinstance(item, dict) and item.get("id"):
                        names.append(str(item["id"]))
            else:
                for item in data.get("models", []) if isinstance(data, dict) else []:
                    if isinstance(item, dict) and item.get("name"):
                        names.append(str(item["name"]))
            chosen = _pick_lightweight_local_model(names, preferred_model)
            return {
                "ok": bool(names),
                "engine": "lmstudio" if is_lm else "ollama",
                "url": url_clean,
                "model": chosen if names else "",
                "available_count": len(names),
                "latency_ms": round((time.monotonic() - t0) * 1000.0, 1),
                "reason": "" if names else "no_models_pulled",
            }
        except Exception as exc:
            last_exc = exc
            if reused and attempt == 0 and isinstance(exc, (http.client.HTTPException, OSError)):
                continue
            break
        finally:
            if conn is not None:
                _LOCAL_HTTP_POOL.release(scheme, host, port, "probe", conn, reusable=reusable)
    return {
        "ok": False,
        "engine": "lmstudio" if is_lm else "ollama",
        "url": url_clean,
        "model": "",
        "latency_ms": round((time.monotonic() - t0) * 1000.0, 1),
        "reason": type(last_exc).__name__ if last_exc is not None else "probe_failed",
    }


def trim_payload_to_ceiling(payload: dict, ceiling_tokens: int) -> dict:
    """Drop oldest history, then oldest RECENT_LINES entries one-by-one before hard-trimming."""
    p = dict(payload)
    msgs = [dict(m) for m in (payload.get("messages") or []) if isinstance(m, dict)]
    p["messages"] = msgs
    cap = max(64, int(ceiling_tokens))
    while len(msgs) > 2 and estimate_payload_tokens(p) >= cap:
        msgs.pop(1)
    if msgs and estimate_payload_tokens(p) >= cap:
        last = msgs[-1]
        content = str(last.get("content", ""))
        marker = "[RECENT_LINES_DO_NOT_REPEAT]:"
        idx = content.find(marker)
        if idx >= 0:
            head = content[:idx].rstrip()
            tail = content[idx + len(marker):].strip()
            # Drop oldest pipe-delimited anti-repeat entries one at a time
            entries = [seg for seg in tail.split("|") if seg.strip()]
            while entries and estimate_payload_tokens(p) >= cap:
                entries.pop()
                if entries:
                    last["content"] = f"{head} {marker}{'|'.join(entries)}".strip()
                else:
                    last["content"] = head
    if msgs and estimate_payload_tokens(p) >= cap:
        sys_len = len(str(msgs[0].get("content", ""))) if len(msgs) > 1 else 0
        max_u = max(60, (cap - 1) * 3 - sys_len - 30)
        msgs[-1]["content"] = str(msgs[-1].get("content", ""))[:max_u].strip()
    return p


def is_near_duplicate_reply(
    candidate: str,
    recent_history: Optional[list],
    threshold: float = 0.62,
    recent_lines: Optional[list[str]] = None,
) -> bool:
    """Detect when a small local LLM repeats recent chat history OR the persisted 20-line ring buffer."""
    c_clean = re.sub(r"\[[^\]]+\]", " ", str(candidate or "").lower())
    c_clean = re.sub(r"[^a-z0-9\u00c0-\u024f\u1e00-\u1eff\s]", " ", c_clean)
    c_toks = [t for t in c_clean.split() if len(t) >= 2]
    if not c_toks:
        return False
    c_set = set(c_toks)
    c_norm = " ".join(c_toks)

    prior_texts: list[str] = []
    for item in list(recent_history or [])[-8:]:
        if isinstance(item, dict) and item.get("role") == "assistant":
            prior_texts.append(str(item.get("content", "")))
    for ln in list(recent_lines or [])[:RECENT_LINES_BUFFER_SIZE]:
        if isinstance(ln, str) and ln.strip():
            prior_texts.append(ln)
    # Also guard against echoing literal few-shot example replies from shared bank v4.7
    if _V47_BANK and isinstance(_V47_BANK.get("fewShot"), dict):
        for ex_list in _V47_BANK["fewShot"].values():
            if isinstance(ex_list, list):
                for ex in ex_list:
                    if isinstance(ex, dict) and ex.get("reply"):
                        prior_texts.append(str(ex["reply"]))

    for raw_prev in prior_texts:
        p_clean = re.sub(r"\[[^\]]+\]", " ", str(raw_prev or "").lower())
        p_clean = re.sub(r"[^a-z0-9\u00c0-\u024f\u1e00-\u1eff\s]", " ", p_clean)
        p_toks = [t for t in p_clean.split() if len(t) >= 2]
        if not p_toks:
            continue
        if " ".join(p_toks) == c_norm:
            return True
        if len(c_toks) >= 3 and len(p_toks) >= 3 and c_toks[:3] == p_toks[:3]:
            return True
        p_set = set(p_toks)
        jacc = len(c_set & p_set) / max(1, len(c_set | p_set))
        if jacc >= threshold:
            return True
    return False


def warmup_local_llm(
    base_url: str = LOCAL_LLM_DEFAULT_URL,
    model: str = DEFAULT_LOCAL_MODEL,
    lang: str = "en",
    facet: str = "TRICKSTER",
    timeout_sec: float = LOCAL_LLM_COLD_TIMEOUT_SEC,
) -> dict:
    """Pre-load Ollama weights & warm the static system-prompt KV-cache in VRAM (prevents 17-35s first-move timeouts)."""
    t0 = time.monotonic()
    ok_url, url_or_err = _validate_local_llm_url(base_url)
    if not ok_url:
        return {"ok": False, "reason": url_or_err, "elapsed_sec": 0.0}
    url_clean = url_or_err
    if _is_lm_studio_url(url_clean):
        return {"ok": True, "reason": "lm_studio_skip", "elapsed_sec": 0.0}
    parsed = urlparse(url_clean)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    prefix = parsed.path.rstrip("/")
    chat_path = f"{prefix}/api/chat"
    l_key = "vi" if normalize_chat_language(lang) == "vi" else "en"
    if _shiro_cd is not None:
        sys_prompt = _shiro_cd.build_v47_system_prompt(
            lang=l_key, tier="CASUAL_PRO", facet=facet, rotation_seed=None
        )
    else:
        sys_prompt = SHIRO_SYSTEM_PROMPT if l_key == "vi" else SHIRO_SYSTEM_PROMPT_EN
    req_obj = {
        "model": model or DEFAULT_LOCAL_MODEL,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": "Ready?"},
        ],
        "stream": False,
        "think": False,
        "keep_alive": LOCAL_LLM_KEEP_ALIVE,
        "options": {"num_ctx": LOCAL_LLM_NUM_CTX, "num_predict": 2, "temperature": 0.1},
    }
    conn = None
    try:
        t_out = max(5.0, min(60.0, float(timeout_sec)))
        conn = (
            http.client.HTTPSConnection(host, port, timeout=t_out)
            if parsed.scheme == "https"
            else http.client.HTTPConnection(host, port, timeout=t_out)
        )
        conn.request(
            "POST",
            chat_path,
            body=json.dumps(req_obj, ensure_ascii=False).encode("utf-8"),
            headers={"Host": host, "Content-Type": "application/json"},
        )
        resp = conn.getresponse()
        resp.read()
        ok = 200 <= int(getattr(resp, "status", 0)) < 300
        return {"ok": ok, "reason": "" if ok else f"http_{resp.status}", "elapsed_sec": round(time.monotonic() - t0, 3)}
    except Exception as exc:
        return {"ok": False, "reason": f"warmup_err:{type(exc).__name__}", "elapsed_sec": round(time.monotonic() - t0, 3)}
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass


def stream_local_llm_thought(
    *,
    base_url: str = LOCAL_LLM_DEFAULT_URL,
    model: str = DEFAULT_LOCAL_MODEL,
    payload: dict,
    on_delta: Optional[Callable[[str, str], None]] = None,
    timeout_sec: float = HARD_TIMEOUT_SEC,
    offline_fallback_text: str = "",
    facet: str = "TRICKSTER",
    abort_check: Optional[Callable[[], bool]] = None,
) -> dict:
    """Stream from local Ollama (/api/chat) or LM Studio (/v1/chat/completions) with cool laptop options."""
    t0 = time.monotonic()
    ok_url, url_or_err = _validate_local_llm_url(base_url)
    if not ok_url:
        fb_clean, fb_hes = extract_hesitate_marker(strip_thinking_blocks(offline_fallback_text))
        if _shiro_fp is not None:
            fb_clean = _shiro_fp.sanitize_facet_text(fb_clean, facet)
        return {
            "ok": False,
            "text": fb_clean,
            "fallback": True,
            "reason": url_or_err,
            "hesitate": fb_hes,
            "latency_ms": 0.0,
        }
    url_clean = url_or_err
    is_lm = _is_lm_studio_url(url_clean)
    parsed = urlparse(url_clean)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    prefix = parsed.path.rstrip("/")
    chat_path = f"{prefix}/chat/completions" if (is_lm and prefix.endswith("/v1")) else (f"{prefix}/v1/chat/completions" if is_lm else f"{prefix}/api/chat")

    trimmed = trim_payload_to_ceiling(payload, LOCAL_LLM_STREAM_TOKEN_CEILING)
    fb_clean, fb_hes = extract_hesitate_marker(strip_thinking_blocks(offline_fallback_text))
    if _shiro_fp is not None:
        fb_clean = _shiro_fp.sanitize_facet_text(fb_clean, facet)

    max_tok = max(48, min(80, int(trimmed.get("max_tokens", MAX_TOKENS) or MAX_TOKENS)))
    temp = max(0.84, min(1.02, float(trimmed.get("temperature", TEMPERATURE))))
    freq_p = max(0.40, min(1.2, float(trimmed.get("frequency_penalty", FREQUENCY_PENALTY))))
    pres_p = max(0.45, min(1.2, float(trimmed.get("presence_penalty", PRESENCE_PENALTY))))
    if is_lm:
        req_obj = {
            "model": model or DEFAULT_LOCAL_MODEL,
            "messages": trimmed.get("messages", []),
            "max_tokens": max_tok,
            "temperature": temp,
            "frequency_penalty": freq_p,
            "presence_penalty": pres_p,
            "stream": True,
            "chat_template_kwargs": {"enable_thinking": False},
        }
    else:
        req_obj = {
            "model": model or DEFAULT_LOCAL_MODEL,
            "messages": trimmed.get("messages", []),
            "stream": True,
            "think": False,
            "keep_alive": LOCAL_LLM_KEEP_ALIVE,
            "options": {
                "num_ctx": LOCAL_LLM_NUM_CTX,
                "num_predict": max(48, min(80, max_tok)),
                "temperature": temp,
                "top_p": TOP_P,
                # Qwen 3.5 / Ollama docs: moderate repeat_penalty avoids mid-word truncation
                "repeat_penalty": 1.08,
                "repeat_last_n": 64,
                "frequency_penalty": min(0.25, freq_p),
                "presence_penalty": min(0.25, pres_p),
            },
        }

    scheme = parsed.scheme or "http"
    t_out = max(0.5, min(24.0, float(timeout_sec)))
    body_bytes = json.dumps(req_obj, ensure_ascii=False).encode("utf-8")
    acc_parts: list[str] = []
    last_clean = ""
    api_error = ""
    done_reason = ""
    thinking_seen = False

    for attempt in range(2):
        conn = None
        reused = False
        reusable = False
        stream_done = False
        acc_parts = []
        last_clean = ""
        api_error = ""
        done_reason = ""
        thinking_seen = False
        try:
            conn, reused = _LOCAL_HTTP_POOL.acquire(scheme, host, port, "chat", t_out)
            conn.request(
                "POST",
                chat_path,
                body=body_bytes,
                headers={
                    "Host": host,
                    "Content-Type": "application/json",
                    "Accept": "application/x-ndjson, text/event-stream",
                    "Connection": "keep-alive",
                },
            )
            resp = conn.getresponse()
            status = int(getattr(resp, "status", 0))
            conn_hdr = str(resp.getheader("Connection") or "").lower()
            if status < 200 or status >= 300:
                try:
                    resp.read()
                    reusable = (conn_hdr != "close") and (not getattr(resp, "will_close", False))
                except Exception:
                    reusable = False
                return {
                    "text": fb_clean,
                    "used_llm": False,
                    "provider": "local",
                    "has_hesitate": fb_hes,
                    "fallback_reason": f"local_http_{status}",
                    "model": model,
                    "elapsed_sec": round(time.monotonic() - t0, 3),
                }
            for raw_b in resp:
                if abort_check is not None and abort_check():
                    break
                if (time.monotonic() - t0) >= t_out:
                    break
                line = raw_b.decode("utf-8", errors="ignore").strip() if isinstance(raw_b, (bytes, bytearray)) else str(raw_b or "").strip()
                if not line:
                    continue
                delta = None
                is_done = False
                if is_lm:
                    delta, is_done = parse_sse_delta_line(line)
                else:
                    try:
                        obj = json.loads(line)
                        if isinstance(obj, dict):
                            if obj.get("error"):
                                api_error = str(obj.get("error") or "").strip()[:80]
                                is_done = True
                            else:
                                msg = obj.get("message") or {}
                                if isinstance(msg, dict):
                                    c = msg.get("content")
                                    if isinstance(c, str) and c:
                                        delta = c
                                    if msg.get("thinking"):
                                        thinking_seen = True
                                if obj.get("done_reason"):
                                    done_reason = str(obj.get("done_reason") or "").strip()
                                is_done = bool(obj.get("done"))
                    except Exception:
                        continue
                if delta:
                    acc_parts.append(delta)
                    stripped = strip_thinking_blocks("".join(acc_parts), hide_partial_tag=True)
                    clean_now, _ = extract_hesitate_marker(stripped)
                    if _shiro_fp is not None:
                        clean_now = _shiro_fp.sanitize_facet_text(clean_now, facet)
                    if on_delta is not None and clean_now and clean_now != last_clean:
                        last_clean = clean_now
                        try:
                            on_delta(delta, clean_now)
                        except Exception:
                            pass
                if is_done:
                    stream_done = True
                    break
            # Only return connection to keep-alive pool when stream completed cleanly
            reusable = stream_done and (conn_hdr != "close") and (not getattr(resp, "will_close", False))
            break
        except Exception as exc:
            reusable = False
            if reused and attempt == 0 and (not acc_parts) and isinstance(exc, (http.client.HTTPException, OSError)):
                continue
            return {
                "text": fb_clean,
                "used_llm": False,
                "provider": "local",
                "has_hesitate": fb_hes,
                "fallback_reason": f"local_err:{type(exc).__name__}",
                "model": model,
                "elapsed_sec": round(time.monotonic() - t0, 3),
            }
        finally:
            if conn is not None:
                _LOCAL_HTTP_POOL.release(scheme, host, port, "chat", conn, reusable=reusable)

    if api_error and not acc_parts:
        return {
            "text": fb_clean,
            "used_llm": False,
            "provider": "local",
            "has_hesitate": fb_hes,
            "fallback_reason": f"local_api_err:{api_error}",
            "model": model,
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }

    full_raw = strip_thinking_blocks("".join(acc_parts))
    full_text, has_hes = extract_hesitate_marker(full_raw)
    if _shiro_fp is not None:
        full_text = _shiro_fp.sanitize_facet_text(full_text, facet)
    if full_text:
        return {
            "text": full_text,
            "used_llm": True,
            "provider": "local",
            "has_hesitate": has_hes,
            "fallback_reason": "",
            "model": model,
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
    empty_reason = (
        "local_thinking_only"
        if thinking_seen
        else ("local_load_only" if done_reason == "load" else "local_empty")
    )
    return {
        "text": fb_clean,
        "used_llm": False,
        "provider": "local",
        "has_hesitate": fb_hes,
        "fallback_reason": empty_reason,
        "model": model,
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


def stream_hybrid_shiro_thought(
    *,
    api_key: str,
    payload: dict,
    config: Optional[dict] = None,
    provider: Optional[str] = None,
    local_url: Optional[str] = None,
    local_model: Optional[str] = None,
    on_delta: Optional[Callable[[str, str], None]] = None,
    timeout_sec: float = HARD_TIMEOUT_SEC,
    offline_fallback_text: str = "",
    facet: str = "TRICKSTER",
    abort_check: Optional[Callable[[], bool]] = None,
    probe_fn: Optional[Callable[[str, str, float], dict]] = None,
    local_stream_fn: Optional[Callable[..., dict]] = None,
    cloud_stream_fn: Optional[Callable[..., dict]] = None,
    log_fn: Optional[Callable[[str], None]] = None,
) -> dict:
    """
    Pure Local GPU LLM Router (Ollama / LM Studio -> Dynamic Offline Fallback):
      - 'offline': immediate Dynamic Offline Fallback (0 network calls).
      - 'local' (default, legacy 'auto' maps here): probe local daemon (250ms) -> stream local -> offline fallback.
      Zero Cloud NVIDIA NIM calls are made at runtime.
    """
    mode = normalize_llm_provider(provider) if provider is not None else resolve_llm_provider(config)
    u_local = str(local_url or resolve_local_llm_url(config)).strip().rstrip("/")
    m_local = str(local_model or resolve_local_llm_model(config)).strip()
    fb_clean, fb_hes = extract_hesitate_marker(strip_thinking_blocks(offline_fallback_text))
    if _shiro_fp is not None:
        fb_clean = _shiro_fp.sanitize_facet_text(fb_clean, facet)

    if mode == "offline":
        return {
            "text": fb_clean,
            "used_llm": False,
            "provider": "offline",
            "has_hesitate": fb_hes,
            "fallback_reason": "provider_offline",
            "model": "",
            "elapsed_sec": 0.0,
        }

    _probe = probe_fn or probe_local_llm
    _local_stream = local_stream_fn or stream_local_llm_thought

    pr = _probe(u_local, m_local, LOCAL_LLM_PROBE_TIMEOUT_SEC)
    if pr.get("ok") and pr.get("model"):
        loc_budget = max(float(timeout_sec), LOCAL_LLM_WARM_TIMEOUT_SEC)
        res_loc = _local_stream(
            base_url=u_local,
            model=str(pr["model"]),
            payload=payload,
            on_delta=on_delta,
            timeout_sec=loc_budget,
            offline_fallback_text=offline_fallback_text,
            facet=facet,
            abort_check=abort_check,
        )
        if res_loc.get("used_llm"):
            return res_loc
        # Prioritize Local AI over canned bank: retry once on empty/transient socket disconnect
        _rsn_loc = str(res_loc.get("fallback_reason") or "")
        if _rsn_loc in _LOCAL_TRANSIENT_ERR_TAGS and not (abort_check and abort_check()):
            if log_fn is not None:
                try:
                    log_fn(f"Retry local stream after {_rsn_loc} ({res_loc.get('elapsed_sec', 0):.2f}s)")
                except Exception:
                    pass
            res_retry = _local_stream(
                base_url=u_local,
                model=str(pr["model"]),
                payload=payload,
                on_delta=on_delta,
                timeout_sec=loc_budget,
                offline_fallback_text=offline_fallback_text,
                facet=facet,
                abort_check=abort_check,
            )
            if res_retry.get("used_llm"):
                return res_retry
            res_loc = res_retry
        if log_fn is not None:
            try:
                log_fn(f"Local stream failed: {res_loc.get('fallback_reason') or 'local_empty'} ({res_loc.get('elapsed_sec', 0):.2f}s)")
            except Exception:
                pass
        return {
            "text": fb_clean,
            "used_llm": False,
            "provider": "offline",
            "has_hesitate": fb_hes,
            "fallback_reason": str(res_loc.get("fallback_reason") or "local_empty"),
            "model": str(pr["model"]),
            "elapsed_sec": float(res_loc.get("elapsed_sec", 0.0)),
        }

    if log_fn is not None:
        try:
            log_fn(f"Local probe failed: {pr.get('reason') or 'local_unreachable'} ({pr.get('latency_ms', 0):.0f}ms)")
        except Exception:
            pass
    return {
        "text": fb_clean,
        "used_llm": False,
        "provider": "offline",
        "has_hesitate": fb_hes,
        "fallback_reason": str(pr.get("reason") or "local_unreachable"),
        "model": "",
        "elapsed_sec": round(float(pr.get("latency_ms", 0.0)) / 1000.0, 3),
    }


def wait_for_min_natural_time(t_start_monotonic: float, min_sec: float = MIN_NATURAL_TIME_SEC, abort_check: Optional[Callable[[], bool]] = None) -> None:
    """Dam bao thoi gian nghi toi thieu ~0.8s truoc khi canh tay ha quan."""
    target = float(t_start_monotonic) + max(0.0, float(min_sec))
    while time.monotonic() < target:
        if abort_check is not None and abort_check():
            return
        time.sleep(0.02)
