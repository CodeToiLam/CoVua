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

NVIDIA_NIM_ENDPOINT = "https://integrate.api.nvidia.com/v1/chat/completions"
SHIRO_MODEL = "qwen/qwen4-35b-a3b"
HARD_TIMEOUT_SEC = 3.5
USER_CHAT_TIMEOUT_SEC = 9.0
MAX_ALLOWED_TIMEOUT_SEC = 12.0
FAILURE_COOLDOWN_SEC = 25.0
MIN_NATURAL_TIME_SEC = 0.8
LOW_CLOCK_BYPASS_SEC = 15.0
FAST_RECAPTURE_BYPASS_SEC = 0.4
MAX_TOKENS = 90
TEMPERATURE = 0.75
AUTO_SPEAK_PROB = 0.40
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
    "Bạn là Kurogane Shiro, streamer cờ vua Anime dễ thương nhưng đánh Gambit cực gắt. "
    "Xưng 'em', gọi 'anh'. Đã CHỐT CỨNG nước đi (không đổi nước, không đọc mã tọa độ robot). "
    "Nếu có [SỰ THẬT BÀN CỜ], CHỈ nói đúng sự thật đó; không bịa chiếu/ăn/ghim/bắt đôi nếu ghi 'không'. "
    "[KÝ ỨC MỜ NHẠT]: lẩm bẩm nhớ mang máng + chèn [HESITATE]. "
    "SWEET_TRAP: hào hứng bắt thóp khi anh đi nước tự nhiên mà sụp thế. "
    "Giọng STREAMER tự lẩm bẩm 1-2 câu ngắn (20-38 từ tiếng Việt). "
    "[CHỐNG LẶP]: Đổi cấu trúc câu mỗi lượt; cấm spam 'hihi~', 'nha ♡', 'anh ơi'. "
    "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI. CHỈ xuất văn bản thuần, KHÔNG dùng JSON/markdown."
)

SHIRO_SYSTEM_PROMPT_EN = (
    "You are Kurogane Shiro, English Chess VTuber (cute, sharp, teasing). "
    "Reply 100% English (even to Vietnamese). Move locked; never read UCI. "
    "Slang: juicer, hanging, hope chess, sacking the rook, tempo, dead lost, 'takes, takes, check'. "
    "Ban 'Great move!'. [FACT]=truth; [IF-PLAN]=hypothetical, never claim it happened! "
    "1-2 lines (<30 words), plain text, no JSON/markdown."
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


OFFLINE_FALLBACK_EN: dict[str, list[str]] = {
    "gambit_offer": [
        "Take the pawn, senpai~ I promise it's totally safe ♡",
        "Free material? Go ahead, take a bite~ Shiro won't bite back... probably ☆",
        "Ooh, a shiny gambit snack just for you! Totally not a trap~ ♡",
    ],
    "sweet_trap": [
        "Ooh, everyone plays that move... right into Shiro's trap~ ☆",
        "Called it! That looked super natural, and you walked right into the candy trap ♡",
        "Hihi, humans love that move—and my eval bar just threw a party~",
    ],
    "queen_trade_hate": [
        "Hey! No queen trades allowed, that's boring~ keep the chaos alive ㅠㅠ",
        "Trying to trade queens already? Boo~ let's fight properly, senpai!",
    ],
    "bot_blunder": [
        "Wait, wait—misclick!! That doesn't count ㅠㅠ",
        "E-eh?! Pretend you didn't see that one, my finger slipped~",
    ],
    "memory_recall": [
        "Nope! I remember this trap crystal clear~ not falling for it twice ☆",
        "Nice try, senpai~ Shiro memorized that exact line after last time ♡",
    ],
    "memory_fading": [
        f"Wait, this looks oddly familiar... {HESITATE_MARKER} I kinda forgot the sneaky line after this ㅠㅠ",
        f"Hmm, déjà vu hit me hard {HESITATE_MARKER} let me double-check so I don't get bonked again~",
    ],
    "yandere_tilt": [
        "Oh, you woke up the scary Shiro~ kiss your king goodbye ♡🔪",
        "Heh... no more playing nice. I'm hunting your king all game now~",
    ],
    "refractory_tired": [
        "Phew... tiny brain cooldown after that spike~ give me a sec, senpai ㅠㅠ",
        "Okay, breathing in, breathing out... even a gambit girl needs a breather~",
    ],
    "pat": [
        "E-eh, headpats mid-game? Don't make Shiro blush—I'm still taking your king ♡",
        "Hihi, flattery won't save you from a gambit... maybe just a little ☆",
    ],
    "tease": [
        "Keep laughing, senpai~ I'm quietly setting up the nastiest trap on the board ☆",
        "Bold trash talk for someone sitting inside my gambit prep~ ♡",
    ],
    "draw": [
        "A draw? Nope, no mercy while the king hunt is this spicy~ ♡",
        "Heh, asking for peace already? My brain says we're just getting started~",
    ],
    "generic": [
        "Gotcha, heard you loud and clear~ watch me handle this line cleanly ☆",
        "Ooh this game is getting spicy—just sit back and enjoy the Shiro show~ ♡",
        "Hmm~ found the move that feels best. Locking it in now!",
    ],
}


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
    facet: str = "TRICKSTER",
    plan_status: str = "NONE",
    chat_language: str = DEFAULT_CHAT_LANGUAGE,
    rng: Optional[random.Random] = None,
) -> str:
    """Offline persona reply bank supporting both default EN VTuber voice and VI backup."""
    r = rng.random() if rng is not None else random.random()
    is_en = normalize_chat_language(chat_language) == "en"
    msg = str(user_message or "").lower()
    facet_u = str(facet or "TRICKSTER").strip().upper()
    plan_u = str(plan_status or "NONE").strip().upper()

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
        # Vietnamese backup bank (kept intact)
        if msg:
            if any(k in msg for k in ("khen", "giỏi", "gioi", "ngoan", "đáng yêu", "dang yeu", "xinh", "thương", "thuong")):
                return "Ư~ anh khen làm em ngại quá đi ♡ ...nhưng em vẫn không nhường Vua cho anh đâu hihi~"
            if any(k in msg for k in ("gà", "ga ", "yếu", "yeu", "chậm", "cham", "ngốc", "ngoc", "non", "thua", "haha")):
                if tilt >= 6.5:
                    return "Thôi xong, anh chọc trúng công tắc khô máu của em rồi~ chuẩn bị đỡ đòn nhé 🔪♡"
                return "Hứ, anh cứ cười đi~ em đang lặng lẽ dồn quân rình Vua anh đó 😈"
            if any(k in msg for k in ("hòa", "hoa", "tha", "xin", "chịu", "chiu")):
                return "Đừng mơ xin hòa nha anh ơi~ đang vào mạch công Vua cực mượt luôn ♡"
            return "Ừm em nghe hết rồi nè~ cứ xem em xử lý nước này cho gọn tay nha ☆"
        if event_flag == "SWEET_TRAP" or event_key == "sweet_trap":
            return "Hihi bắt thóp được anh rồi nha~ nước đó trông tự nhiên thật mà dính đúng bẫy ngọt của em luôn ☆"
        if event_key == "queen_trade_hate":
            return "Đừng gạ đổi Hậu nữa mà~ để em công Vua cho sướng chứ ㅠㅠ"
        if event_key == "bot_blunder":
            return "Ối, em trượt tay thôi!! Nước đó không tính đâu ㅠㅠ"
        if memory_tier == "CLEAR_MEMORY" or event_key == "memory_recall":
            return "Hứ, em nhớ rất rõ bẫy cũ này rồi nha~ không sập lần hai đâu hihi ♡"
        if memory_tier == "FADING_MEMORY":
            return f"Ủa thế này quen quen mà quên mất nhánh sau rồi {HESITATE_MARKER} để em dò lại xíu nha ㅠㅠ"
        if is_gambit_sac or event_key == "gambit_offer":
            return "Nhìn thấy đường mở cột rồi~ em tặng anh thêm quân này luôn cho máu ♡"
        if tilt >= 7.0 or event_key == "yandere_tilt":
            return "Hứ, nay em không hiền nữa đâu... Vua anh tới số rồi đó~ 🔪"
        if event_key == "refractory_tired" or fatigue >= 7.0:
            return "Phù... em hơi mỏi não chút rồi, chờ em lấy lại nhịp nhé ㅠㅠ"
        return "Hmm~ thấy nước này hợp phom nhất, em chốt luôn nhé ♡" if is_move_context else "Em đang ngọt ngào rình mồi nè~ ☆"

    # English VTuber default bank (facet-aware + Hikaru/Levy streamer cadence)
    if event_key in OFFLINE_FALLBACK_EN:
        return _finish_en(_pick(event_key))
    if plan_u == "OPPORTUNITY_OVERRIDE":
        return _pick("opportunity")
    if plan_u == "DISRUPTED":
        return _pick("disrupted")
    if plan_u == "SNAP" and is_move_context and not msg:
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
        return _pick("sweet_trap")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("exploit", "bắt bài")):
        return _finish_en("Ooh, I read your habits now~ straight into my trap again ☆")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("pout", "dỗi")):
        return _finish_en("Hmph, you memorized that gambit already? Switching flavors~ ♡")
    if milestone_tag and any(k in milestone_tag.lower() for k in ("muscle", "phản xạ")):
        return _finish_en("Pure reflex now~ my hand snapped that move in before blinking ☆")
    if memory_tier == "CLEAR_MEMORY":
        motif = f" ({memory_motif_label})" if memory_motif_label else ""
        return _finish_en(f"Nope! I remember this trap{motif} crystal clear~ not falling for it twice ☆")
    if memory_tier == "FADING_MEMORY":
        return _finish_en(OFFLINE_FALLBACK_EN["memory_fading"][int(r * len(OFFLINE_FALLBACK_EN["memory_fading"])) % len(OFFLINE_FALLBACK_EN["memory_fading"])])
    if is_gambit_sac:
        return _pick("gambit_offer")
    if neural_tag and any(k in neural_tag.lower() for k in ("refractory", "trơ")):
        return _finish_en(OFFLINE_FALLBACK_EN["refractory_tired"][0])
    if (neural_tag and any(k in neural_tag.lower() for k in ("yandere", "bùng nổ"))) or tilt >= 7.0:
        return _finish_en(OFFLINE_FALLBACK_EN["yandere_tilt"][0])
    if fatigue >= 7.0:
        return _finish_en(OFFLINE_FALLBACK_EN["refractory_tired"][1])
    if confidence >= 8.0:
        return _finish_en("Clean position. Keeping the tempo rolling.")
    if is_move_context and _shiro_fp is not None:
        return _shiro_fp.pick_facet_quiet_line_en(facet_u, rng=rng)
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


def should_invoke_shiro_llm(
    *,
    ai_chat_enabled: bool,
    has_api_key: bool,
    secs_left: float,
    planned_delay_s: float = 1.0,
    is_recapture_or_premove: bool = False,
    is_user_chat: bool = False,
    is_peak_event: bool = False,
    quota_guard: Optional[ShiroQuotaGuard] = None,
    rng: Optional[random.Random] = None,
    auto_speak_prob: float = AUTO_SPEAK_PROB,
) -> tuple[bool, str]:
    """
    Quyet dinh co goi Qwen4-35B-A3B hay Smart Bypass ve Offline v4.1:
      - Tat toggle / khong key / dong ho < 15s / recapture < 0.4s -> BYPASS
      - Nguoi choi chu dong nhan tin hoac bam nut -> UU TIEN 100%
      - Su kien cao trao (Gambit, san Vua, bay cu, blunder) -> goi thuong xuyen
      - Nuoc chuyen tiep yen tinh -> ~40% de giu nhip tu nhien & tiet kiem quota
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
    r = (rng.random() if rng is not None else random.random())
    if r <= max(0.0, min(1.0, float(auto_speak_prob))):
        return True, "autonomous_talk"
    return False, "calm_move_throttled"


def compute_post_stream_wait_sec(
    planned_math_delay_s: float,
    stream_elapsed_s: float,
    min_natural_s: float = MIN_NATURAL_TIME_SEC,
) -> float:
    """
    Ket hop thoi gian nghi tinh bang ham toan hoc (Ex-Gauss/DoubleTake/WakeUp)
    voi thoi gian stream AI: neu AI noi nhanh hon muc toan hoc thi cho not cho tu nhien,
    con neu AI noi lau hon (toi da 3.5s) thi danh luon khi noi dut cau.
    """
    target_s = max(float(min_natural_s), min(4.5, float(planned_math_delay_s)))
    return max(0.0, target_s - max(0.0, float(stream_elapsed_s)))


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
    recent_history: Optional[list[dict]] = None,
    chat_language: str = DEFAULT_CHAT_LANGUAGE,
    stream: bool = True,
    max_tokens: int = MAX_TOKENS,
    temperature: float = TEMPERATURE,
    frequency_penalty: float = 0.55,
    presence_penalty: float = 0.35,
    style_angle: str = "",
) -> dict:
    """Tao payload chuan NVIDIA NIM qwen/qwen4-35b-a3b (BAT BUOC tat reasoning/thinking, KHONG JSON)."""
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
        u_msg = str(user_message or "").strip()[:140]
        if u_msg:
            parts.append(f'U:"{u_msg}"')
        if style_angle:
            angle = str(style_angle).strip()
            if not contains_vietnamese_text(angle):
                parts.append(f"V:{angle[:40]}")
        openings = [
            o for o in extract_recent_openings(recent_history, max_items=4)
            if not contains_vietnamese_text(o)
        ][:2]
        if openings:
            banned = "|".join(f'"{o}"' for o in openings)
            parts.append(f"NoRepeat:{banned}")
        sys_prompt = SHIRO_SYSTEM_PROMPT_EN
    else:
        parts = [
            f"Tâm trạng hiện tại: {mood_label} (cay cú {float(tilt):.1f}/10, tự tin {float(confidence):.1f}/10, mệt {float(fatigue):.1f}/10)."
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
                f"[SỰ THẬT BÀN CỜ]: {board_fact}. (CHỈ bình luận theo sự thật này, tuyệt đối không bịa chiếu/ăn quân/ghim/bắt đôi)."
            )
        if decided_move_desc:
            parts.append(f"Nước em đã chốt cứng sắp đi: {decided_move_desc} (không đổi nước, không đọc mã tọa độ robot).")
        u_msg = str(user_message or "").strip()[:240]
        if u_msg:
            parts.append(f"Anh vừa nhắn: \"{u_msg}\"")
        angle = str(style_angle or "").strip() or pick_next_dialogue_angle()
        parts.append(f"Nhịp:{angle[:48]}")
        openings = extract_recent_openings(recent_history, max_items=2)
        if openings:
            banned = "|".join(f'"{o}"' for o in openings)
            parts.append(f"Tránh mở đầu:{banned}.")
        parts.append("1-2 câu streamer VI tự nhiên, không JSON, 20-35 từ.")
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

    return {
        "model": SHIRO_MODEL,
        "messages": messages,
        "max_tokens": int(max(30, min(120, max_tokens))),
        "temperature": float(temperature),
        "frequency_penalty": float(max(0.0, min(1.5, frequency_penalty))),
        "presence_penalty": float(max(0.0, min(1.5, presence_penalty))),
        "stream": bool(stream),
        "reasoning_effort": "none",
        "chat_template_kwargs": {"enable_thinking": False},
    }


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

    def post_sse_lines(self, headers: dict, body_bytes: bytes, timeout_sec: float) -> tuple[list[bytes], bool]:
        """Gui POST voi Connection: keep-alive; tu mo lai socket neu ket noi cu bi ngat."""
        req_headers = dict(headers)
        req_headers["Host"] = self.host
        req_headers["Connection"] = "keep-alive"
        req_headers["Content-Length"] = str(len(body_bytes))
        reused = False
        with self._lock:
            for retry_stale in range(2):
                if self._conn is None:
                    self._conn = self._new_conn(timeout_sec)
                    reused = False
                else:
                    reused = True
                    sock = getattr(self._conn, "sock", None)
                    if sock is not None and hasattr(sock, "settimeout"):
                        try:
                            sock.settimeout(timeout_sec)
                        except Exception:
                            pass
                    elif hasattr(self._conn, "timeout"):
                        try:
                            self._conn.timeout = timeout_sec
                        except Exception:
                            pass
                try:
                    self.requests_sent += 1
                    self._conn.request("POST", self.path, body=body_bytes, headers=req_headers)
                    resp = self._conn.getresponse()
                    status = int(getattr(resp, "status", 200))
                    if status >= 400:
                        try:
                            resp.read()
                        except Exception:
                            pass
                        raise OSError(f"HTTP_{status}")
                    lines: list[bytes] = []
                    for raw_b in resp:
                        lines.append(raw_b)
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
                except Exception:
                    try:
                        self._conn.close()
                    except Exception:
                        pass
                    self._conn = None
                    raise
        return [], reused


_DEFAULT_NIM_CLIENT = _NimKeepAliveClient()


def stream_shiro_thought(
    *,
    api_key: str,
    payload: dict,
    on_delta: Optional[Callable[[str, str], None]] = None,
    timeout_sec: float = HARD_TIMEOUT_SEC,
    abort_check: Optional[Callable[[], bool]] = None,
    offline_fallback_text: str = "",
    retries: int = 0,
    keep_alive_client: Optional[_NimKeepAliveClient] = None,
    facet: str = "TRICKSTER",
) -> dict:
    """
    Stream SSE truc tiep tu NVIDIA NIM voi HTTP Keep-Alive & Hard Deadline `timeout_sec` (mac dinh 3.5s, toi da 12s).
    Co tuy chon `retries` cho chat truc tiep cua nguoi dung; neu thieu key / loi mang / qua han
    -> huy cho ngay & tra ve offline_fallback_text.
    """
    t0 = time.monotonic()
    hard_limit = max(0.6, min(MAX_ALLOWED_TIMEOUT_SEC, float(timeout_sec)))
    key = str(api_key or "").strip()
    if not key:
        return {
            "text": offline_fallback_text,
            "used_llm": False,
            "fallback_reason": "missing_api_key",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }

    # Dam bao bat buoc tat thinking ngay ca khi caller truyen payload thu cong
    safe_payload = dict(payload)
    safe_payload["model"] = SHIRO_MODEL
    safe_payload["stream"] = True
    safe_payload["reasoning_effort"] = "none"
    safe_payload["chat_template_kwargs"] = {"enable_thinking": False}
    safe_payload["max_tokens"] = min(120, int(safe_payload.get("max_tokens", MAX_TOKENS) or MAX_TOKENS))

    body_bytes = json.dumps(safe_payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream",
    }
    client = keep_alive_client or _DEFAULT_NIM_CLIENT
    max_attempts = 1 + max(0, min(2, int(retries)))
    acc_parts: list[str] = []
    reason = ""
    reused_conn = False

    for attempt in range(max_attempts):
        if abort_check is not None and abort_check():
            reason = "aborted"
            break
        remaining_budget = hard_limit - (time.monotonic() - t0)
        if remaining_budget <= 0.4:
            if not reason:
                reason = "timeout_deadline"
            break
        acc_parts = []
        reason = ""
        try:
            sock_timeout = max(0.6, min(remaining_budget, 6.0 if max_attempts > 1 else remaining_budget))
            raw_lines, reused_conn = client.post_sse_lines(headers, body_bytes, sock_timeout)
            for raw_b in raw_lines:
                if abort_check is not None and abort_check():
                    reason = "aborted"
                    break
                if (time.monotonic() - t0) >= hard_limit:
                    reason = "timeout_deadline"
                    break
                try:
                    line = raw_b.decode("utf-8", errors="ignore")
                except Exception:
                    continue
                delta, is_done = parse_sse_delta_line(line)
                if delta:
                    acc_parts.append(delta)
                    clean_so_far, _ = extract_hesitate_marker("".join(acc_parts))
                    if _shiro_fp is not None:
                        clean_so_far = _shiro_fp.sanitize_facet_text(clean_so_far, facet)
                    if on_delta is not None:
                        try:
                            on_delta(delta, clean_so_far)
                        except Exception:
                            pass
                if is_done:
                    break
        except (TimeoutError, OSError, http.client.HTTPException) as exc:
            reason = f"net_err:{type(exc).__name__}"
        except Exception as exc:
            reason = f"err:{type(exc).__name__}"

        if "".join(acc_parts).strip() or reason == "aborted":
            break
        # Chi thu lai khi chua co chunk nao & con ngan sach thoi gian
        if attempt + 1 < max_attempts and (hard_limit - (time.monotonic() - t0)) > 1.8:
            time.sleep(0.15)
            continue
        break

    full_text, has_hesitate = extract_hesitate_marker("".join(acc_parts))
    fb_clean, fb_hes = extract_hesitate_marker(offline_fallback_text)
    if _shiro_fp is not None:
        full_text = _shiro_fp.sanitize_facet_text(full_text, facet)
        fb_clean = _shiro_fp.sanitize_facet_text(fb_clean, facet)
    if full_text and not reason:
        return {
            "text": full_text,
            "used_llm": True,
            "has_hesitate": has_hesitate,
            "fallback_reason": "",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
    if full_text and reason in ("timeout_deadline", "timeout_3_5s"):
        return {
            "text": full_text,
            "used_llm": True,
            "has_hesitate": has_hesitate,
            "fallback_reason": "truncated_timeout",
            "elapsed_sec": round(time.monotonic() - t0, 3),
        }
    return {
        "text": fb_clean,
        "used_llm": False,
        "has_hesitate": fb_hes,
        "fallback_reason": reason or "empty_stream",
        "elapsed_sec": round(time.monotonic() - t0, 3),
    }


def wait_for_min_natural_time(t_start_monotonic: float, min_sec: float = MIN_NATURAL_TIME_SEC, abort_check: Optional[Callable[[], bool]] = None) -> None:
    """Dam bao thoi gian nghi toi thieu ~0.8s truoc khi canh tay ha quan."""
    target = float(t_start_monotonic) + max(0.0, float(min_sec))
    while time.monotonic() < target:
        if abort_check is not None and abort_check():
            return
        time.sleep(0.02)
