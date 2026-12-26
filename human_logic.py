# -*- coding: utf-8 -*-
"""
human_logic.py (v4.1 — Shiro von Muzio + Brain-Soul-Arm + Maia3-79M + 4 Fixed Gambits + PGN Profiler)
Tuong thich voi chess_assistant.py + stockfish-windows-x86-64-universal + Maia3-79M.

Cac nang cap cot loi (v4.1):
  1. Loai bo hoan toan che do Si Nhuc / Auto-Taunt (HUMILIATE & TauntGenerator).
  2. Che do Shiro von Muzio (Maia3-79M + Brain-Soul-Arm + Style Fingerprint + PGN Profiler):
     - Ho tro hoc phong cach tu file .pgn (personal.pgn / pgn/*.pgn) theo huong
       CSSLab/maia-individual & Maia4All: trich xuat khai cuoc, do ho bao, xu huong
       doi quan, thien huong thi quan, va nhip do tan cong vs phong thu.
     - Bo 4 the tu Gambit co dinh (GAMBIT_BOOK) + doi vi nhe khi thua lien tiep (GAMBIT_PIVOT_BOOK):
       * Cam Trang (1.e4): King's Gambit (bien Muzio khi Yandere) & Smith-Morra Gambit (+ nhanh phu Caro-Kann/French).
       * Cam Den        : Stafford Gambit (ne -> Rousseau ...f5) & Budapest Gambit (+ bay Fajarowicz ...Ne4).
     - Ho tro Polyglot Opening Book (.bin) neu nguoi dung dat file .bin canh tool.
  3. Expected-Points Guardrail (ΔEP) + KL-bounded Style Bias + Attack/Defense Tempo Coupling:
     - Giu phan phoi nuoc di tu nhien cua Maia3-79M, khong ep cp_loss kieu may 2700.
     - Khi dang tan cong / ap dao -> danh dut khoat & nhanh hon (attack_tempo_mult);
       khi phong thu / bi chieu -> cham lai tinh ky hon (defense_tempo_mult).
  4. Bullet 1p Single-Move Safe Predictor + Self-Balancing Anti-Detection.
"""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
import json
import math
import os
import random
import re
import sys
import time
import numpy as np
import chess
import chess.pgn
import chess.polyglot

try:
    from shiro_neural_core import ShiroNeuralCore, build_sensory_vector
except Exception:
    ShiroNeuralCore = None
    build_sensory_vector = None


PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 950,
    chess.KING: 20000,
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _soft_bound(val: float, lo: float, hi: float) -> float:
    """Nen muot 2 bien bang tanh -> Xoa sach cot gai don diem tren bieu do."""
    if val < lo:
        span = max(0.05, lo * 0.32)
        return max(0.14, lo - span * math.tanh((lo - val) / span))
    if val > hi:
        span = max(0.35, hi * 0.16)
        return hi + span * math.tanh((val - hi) / span)
    return val


@dataclass
class BotPersona:
    name: str
    label_vi: str
    archetype_key: str
    speed_factor: float
    temp_offset: float
    attack_bias: float
    solid_bias: float
    trade_bias: float
    piece_pref: float          # >0 thich Ma (outpost/phuc tap), <0 thich Tuong (cap Tuong/duong cheo)
    flank_storm_bias: float    # >0 thich day tot canh (g/h hoac a/b) tan cong
    complexity_seeking: float  # >0 thich giu the co phuc tap, tranh hoa nhat
    resign_threshold: float
    peak_move: float
    peak_width: float
    sigma_s2: float
    tank_prob: float
    ar_momentum: float
    fatigue_rate: float
    form_elo_offset: float = 0.0
    mood_label: str = "Bình tĩnh"


# 5 tinh cach ro rang, khac biet thuc su ve cach chon nuoc, doi quan, tempo & sai so:
# (key, name, label_vi, speed, temp_off, atk, solid, trade, piece_pref, flank, complex, resign)
_PERSONAL_ARCHETYPES = (
    ("attacker",  "ShiroAttacker",  "Sát thủ · Tấn công",   0.86, +0.08, +0.62, -0.22, -0.32, +0.10, +0.42, +0.34, 0.022),
    ("tactician", "ShiroTactician", "Chiến thuật · Gài bẫy", 0.94, +0.04, +0.36, -0.05, -0.18, +0.34, +0.18, +0.42, 0.025),
    ("solid",     "ShiroSolid",     "Điềm tĩnh · Vững",      1.08, -0.04, -0.18, +0.46, +0.26, -0.28, -0.12, -0.20, 0.032),
    ("intuition", "ShiroIntuition", "Trực giác · Tự do",     0.90, +0.15, +0.24, -0.10, -0.10, +0.05, +0.22, +0.28, 0.024),
    ("flow",      "ShiroFlow",      "Linh hoạt · Tự nhiên",  0.98, +0.02, +0.20, +0.06, -0.06, +0.00, +0.12, +0.14, 0.027),
)


@dataclass
class PersonalStyleProfile:
    """Ho so phong cach Shiro von Muzio (hoc tu memory.db + file PGN, co the tinh chinh bang preset)."""
    name: str = "Shiro von Muzio (Tự học + King's/Smith-Morra · Stafford/Budapest)"
    player_name: str = ""
    source_games: int = 0
    source_moves: int = 0
    pgn_games: int = 0
    db_games: int = 0
    aggression: float = 0.28
    sacrifice_affinity: float = 0.22
    trade_equal: float = -0.20
    trade_ahead: float = 0.28
    castling_urgency: float = 0.20
    flank_pawn_rate: float = 0.14
    piece_pref: float = 0.04          # >0 nghieng Ma, <0 nghieng Tuong
    complexity_seeking: float = 0.18
    attack_tempo_mult: float = 0.82
    defense_tempo_mult: float = 1.24
    speed_factor: float = 1.00
    avg_ep_tolerance: float = 0.098
    avg_accuracy: float = 84.5
    win_rate: float = 0.50
    recent_form: float = 0.0          # [-1.0..+1.0] tu chuoi thang/thua gan day
    style_mode: str = "auto"          # auto | attacker | tactician | solid | intuition
    style_strength: float = 1.00      # 0.30..1.50
    pgn_book: dict[str, list[tuple[str, float]]] = field(default_factory=dict)
    db_book: dict[str, list[tuple[str, float, float]]] = field(default_factory=dict)  # fen -> [(uci, plays, wr)]


def _build_gambit_book() -> dict[str, list[tuple[str, float, str]]]:
    """
    GAMBIT_BOOK — Bo 4 the tu co dinh chuan 1 nguoi choi that ("Cute Brutal Gambit Girl"):
      - Cam Trang (luon mo 1.e4):
          1. King's Gambit (1.e4 e5 2.f4 — giu bien Muzio thi Ma khi mau chien / Yandere)
          2. Smith-Morra Gambit (vs 1...c5: 2.d4 cxd4 3.c3)
          (+ nhanh phu nho Fantasy/Hillbilly khi doi thu ep Caro-Kann / French)
      - Cam Den:
          3. Stafford Gambit (vs 1.e4: 1...e5 2.Nf3 Nf6 3.Nxe5 Nc6; ne thi chuyen muot sang Rousseau ...f5)
          4. Budapest Gambit (vs 1.d4: 1...Nf6 2.c4 e5, kem bay Fajarowicz ...Ne4)
    Da bo han Jobava London, Evans, Danish, Scotch, Englund, Najdorf, Benko, Modern Benoni khoi mac dinh.
    Luu danh sach (uci, weight, gambit_label_vi).
    """
    raw_map: dict[str, dict[str, tuple[float, str]]] = {}

    def _add(side: chess.Color, lines: list[tuple[str, float, str]]):
        for san_seq, w, label in lines:
            b = chess.Board()
            tokens = san_seq.split()
            for idx, san in enumerate(tokens):
                try:
                    mv = b.parse_san(san)
                except Exception:
                    break
                if b.turn == side:
                    k = b.board_fen() + (" w" if b.turn == chess.WHITE else " b")
                    u = mv.uci()
                    slot = raw_map.setdefault(k, {})
                    if idx == len(tokens) - 1 or u not in slot:
                        slot[u] = (float(w), label)
                b.push(mv)

    white_gambits = [
        # Trang LUON mo 1.e4
        ("e4", 1.00, "1.e4 Tủ Gambit"),
        # 1. King's Gambit (1.e4 e5 2.f4)
        ("e4 e5 f4", 1.00, "King's Gambit"),
        ("e4 e5 f4 exf4 Nf3 g5 Bc4 g4 O-O gxf3 Qxf3", 1.00, "King's Gambit · Muzio"),
        ("e4 e5 f4 exf4 Nf3 g5 h4 g4 Ne5", 0.55, "King's Gambit · Kieseritzky"),
        ("e4 e5 f4 exf4 Nf3 d6 Bc4 h6 d4", 1.00, "King's Gambit Accepted"),
        ("e4 e5 f4 exf4 Bc4 Qh4+ Kf1", 0.42, "King's Gambit · Bishop"),
        ("e4 e5 f4 Bc5 Nf3 d6 c3", 1.00, "King's Gambit Declined"),
        ("e4 e5 f4 d5 exd5 e4 d3 Nf6", 1.00, "King's Gambit · Falkbeer"),
        # 2. Smith-Morra Gambit (vs 1...c5)
        ("e4 c5 d4 cxd4 c3 dxc3 Nxc3 Nc6 Nf3 d6 Bc4", 1.00, "Smith-Morra Gambit"),
        ("e4 c5 d4 cxd4 c3 Nf6 e5 Nd5 cxd4", 0.95, "Smith-Morra Gambit"),
        ("e4 c5 d4 cxd4 c3 d3 Bxd3", 0.85, "Smith-Morra Declined"),
        # Nhanh phu nho khi doi thu ep Caro-Kann (1...c6) / French (1...e6)
        ("e4 c6 d4 d5 f3 dxe4 fxe4 e5 Nf3", 0.68, "Caro-Kann Fantasy"),
        ("e4 c6 Bc4 d5 exd5 cxd5 Bb3", 0.32, "Caro-Kann Hillbilly"),
        ("e4 e6 d4 d5 Nc3 Bb4 e5 c5 a3", 0.90, "French Sharp"),
        ("e4 e6 d4 d5 Nc3 Nf6 Bg5", 0.72, "French Sharp"),
    ]
    black_gambits = [
        # 3. Stafford Gambit (vs 1.e4) — neu Trang ne khong an e5 thi chuyen muot sang Rousseau ...f5
        ("e4 e5", 1.00, "Stafford Gambit Setup"),
        ("e4 e5 Nf3 Nf6", 0.82, "Stafford Gambit Setup"),
        ("e4 e5 Nf3 Nf6 Nxe5 Nc6 Nxc6 dxc6 d3 Bc5", 1.00, "Stafford Gambit"),
        ("e4 e5 Nf3 Nf6 Nxe5 Nc6 Nxc6 dxc6 e5 Ne4", 1.00, "Stafford Gambit"),
        # Trang ne an e5 -> chuyen muot sang Rousseau (...f5) hoac giu phom tan cong
        ("e4 e5 Nf3 Nc6", 0.18, "Rousseau Gambit Setup"),
        ("e4 e5 Nf3 Nc6 Bc4 f5 d3 Nf6", 1.00, "Rousseau Gambit"),
        ("e4 e5 Nf3 Nc6 Bc4 f5 d4 fxe4 Nxe5", 1.00, "Rousseau Gambit"),
        ("e4 e5 Nf3 Nf6 Bc4 Nxe4 Nc3 Nxc3", 0.92, "Stafford Declined · Nxe4"),
        ("e4 e5 Nf3 Nf6 Bc4 Nc6", 0.72, "Two Knights · Chờ bẫy"),
        ("e4 e5 Nf3 Nf6 d3 Bc5", 0.80, "Stafford Declined · Bc5"),
        ("e4 e5 Nf3 Nf6 Nc3 Nc6", 0.82, "Stafford Declined"),
        ("e4 e5 Bc4 Nc6 Nf3 f5", 0.96, "Rousseau Gambit"),
        ("e4 e5 Nc3 Nf6 f4 d5", 0.90, "Counter-Gambit vs Vienna"),
        # 4. Budapest Gambit (vs 1.d4, kem bay Fajarowicz ...Ne4)
        ("d4 Nf6", 1.00, "Budapest Gambit Setup"),
        ("d4 Nf6 c4 e5", 1.00, "Budapest Gambit"),
        ("d4 Nf6 c4 e5 dxe5 Ng4 Bf4 Nc6 Nf3 Bb4+ Nbd2 Qe7", 0.72, "Budapest Gambit"),
        ("d4 Nf6 c4 e5 dxe5 Ne4", 0.45, "Budapest · Fajarowicz"),
        ("d4 Nf6 c4 e5 dxe5 Ne4 Qc2 d5", 0.85, "Budapest · Fajarowicz"),
        # Khi Trang ne 2.c4 (vi du London / Colle / Torre)
        ("d4 Nf6 Nf3 c5", 0.86, "Counter vs d4+Nf3"),
        ("d4 Nf6 Bf4 c5", 0.86, "Counter vs London"),
    ]
    _add(chess.WHITE, white_gambits)
    _add(chess.BLACK, black_gambits)
    return {
        k: sorted(((u, w, lbl) for u, (w, lbl) in v.items()), key=lambda x: x[1], reverse=True)
        for k, v in raw_map.items()
    }


def _build_gambit_pivot_book() -> dict[str, list[tuple[str, str]]]:
    """
    Nhanh phu doi vi nhe o nuoc 3-4 CHI kich hoat khi bot vua thua lien tiep
    va bi mistake_memory phat nang o dung the Gambit nay.
    """
    raw: dict[str, dict[str, str]] = {}

    def _add(side: chess.Color, lines: list[tuple[str, str]]):
        for san_seq, label in lines:
            b = chess.Board()
            tokens = san_seq.split()
            for idx, san in enumerate(tokens):
                try:
                    mv = b.parse_san(san)
                except Exception:
                    break
                if b.turn == side and idx == len(tokens) - 1:
                    k = b.board_fen() + (" w" if b.turn == chess.WHITE else " b")
                    raw.setdefault(k, {})[mv.uci()] = label
                b.push(mv)

    # White salty pivots (move 3-4 sidelines)
    _add(chess.WHITE, [
        ("e4 e5 f4 exf4 Bc4", "King's Gambit · Bishop (đổi vị)"),
        ("e4 e5 f4 exf4 Nf3 g5 h4", "King's Gambit · h4 (đổi vị)"),
        ("e4 e5 f4 d5 exd5 c6", "King's Gambit · đổi vị"),
        ("e4 c5 d4 cxd4 Nf3", "Sicilian · đổi vị nhẹ"),
        ("e4 c5 d4 cxd4 c3 Nf6 e5", "Morra · đổi vị"),
        ("e4 c6 d4 d5 e5", "Caro-Kann · đổi vị nhẹ"),
    ])
    # Black salty pivots (move 3-4 sidelines)
    _add(chess.BLACK, [
        ("e4 e5 Nf3 Nf6 Nxe5 d6", "Petrov (đổi vị né bẫy)"),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5", "Italian · Bc5 (đổi vị)"),
        ("d4 Nf6 c4 e5 dxe5 Ne4", "Fajarowicz (đổi vị bẫy)"),
        ("d4 Nf6 c4 e5 d5 Bc5", "Budapest Declined (đổi vị)"),
    ])
    return {k: list(v.items()) for k, v in raw.items()}


GAMBIT_BOOK: dict[str, list[tuple[str, float, str]]] = _build_gambit_book()
GAMBIT_PIVOT_BOOK: dict[str, list[tuple[str, str]]] = _build_gambit_pivot_book()


def _build_personal_repertoire_book() -> dict[str, list[tuple[str, float]]]:
    """
    Dong bo nen khai cuoc mac dinh ve dung 4 the tu Gambit chu dao (tat Jobava London,
    Evans, Danish, Scotch, Englund, Najdorf, Benko, Modern Benoni khoi mac dinh).
    Neu nguoi dung co personal.pgn / .bin rieng thi van duoc tron hai hoa o choose_move().
    """
    return {k: [(u, w) for u, w, _lbl in entries] for k, entries in GAMBIT_BOOK.items()}


PERSONAL_OPENING_BOOK: dict[str, list[tuple[str, float]]] = _build_personal_repertoire_book()
OPENING_REPERTOIRE_BOOK = PERSONAL_OPENING_BOOK


def should_salty_pivot_opening(
    *,
    fullmove_number: int,
    loss_streak: int,
    has_opening_memory_penalty: bool,
    opening_weight_mult: float = 1.0,
    already_pivoted: bool = False,
    fatigue: float = 0.0,
) -> bool:
    """
    Chi khi bot vua thua lien tiep (>=2 van) VA bi mistake_memory phat nang o khai cuoc
    thi moi thinh thoang doi nhe bien phu o nuoc 3-4. Binh thuong trung thanh dung bo tu!
    """
    if already_pivoted or fullmove_number not in (3, 4):
        return False
    is_scared_from_losses = (loss_streak >= 2) or (loss_streak >= 1 and fatigue >= 5.5)
    is_heavily_penalized = has_opening_memory_penalty or (opening_weight_mult < 0.72)
    return bool(is_scared_from_losses and is_heavily_penalized)


def is_queen_trade_move(board: chess.Board, move: chess.Move) -> bool:
    """Phat hien nuoc chu dong doi Hau khi ban co van con nhieu quan."""
    mover = board.piece_at(move.from_square)
    victim = board.piece_at(move.to_square)
    if not mover or not victim:
        return False
    if mover.piece_type != chess.QUEEN or victim.piece_type != chess.QUEEN:
        return False
    other_pieces = 0
    for sq in chess.SQUARES:
        pt = board.piece_type_at(sq)
        if pt and pt not in (chess.PAWN, chess.KING, chess.QUEEN):
            other_pieces += 1
    return other_pieces >= 4


def score_gambit_king_hunt_bias(
    board: chess.Board,
    move: chess.Move,
    my_ev: float,
    best_sf_ev: float,
    is_sound_sac: bool,
    tilt: float = 0.0,
    confidence: float = 5.0,
    my_mate: int | None = None,
) -> tuple[float, bool, str]:
    """
    Bo loc Gambit & King-Hunt Bias tren Top-4 Maia3-79M (0% LLM, <0.2ms):
      - Thuong manh nuoc thi Tot/quan nho mo cot & phat trien, chieu Vua, bat doi, ghim, day Tot pha thanh Vua.
      - Tru diem doi Hau cau an (tru khi ep doi de chieu het / thang lon).
      - Tilt cao (Yandere Berserk >= 7): cang uu tien thi quan mao hiem san Vua.
      - Confidence qua cao (>= 8): Autopilot tu man -> it ne bay sau, di nhanh Top-1.
    Tra ve (bonus, is_gambit_or_hunt, tag_vi).
    """
    bonus = 0.0
    is_hunt = False
    tag = ""
    us = board.turn
    enemy = not us
    mover = board.piece_at(move.from_square)
    if mover is None:
        return 0.0, False, ""

    # 1. Phat hien chieu Vua / tan cong Vua doi thu
    gives_chk = board.gives_check(move)
    if gives_chk:
        bonus += 0.38
        is_hunt = True
        tag = "Chiếu Săn Vua"

    # 2. Phat trien / Mo cot / Thi Tot o Khai cuoc (<=12) chap nhan giam eval SF nhe neu tao suc ep
    ev_dip = max(0.0, best_sf_ev - my_ev)
    if is_sound_sac:
        bonus += 0.62 if tilt >= 7.0 else 0.44
        is_hunt = True
        tag = "Thí quân Yandere" if tilt >= 7.0 else "Gambit Thí quân"
    elif board.fullmove_number <= 12 and mover.piece_type == chess.PAWN:
        f_to = chess.square_file(move.to_square)
        r_to = chess.square_rank(move.to_square)
        rel_r = r_to if us == chess.WHITE else (7 - r_to)
        # Day tot trung tam/canh mo cot tan cong (f4/d4/c3/b4/g4/h4...)
        if rel_r in (3, 4) and f_to in (1, 2, 3, 4, 5, 6, 7) and ev_dip <= 1.25:
            if board.is_attacked_by(enemy, move.to_square) and not board.is_attacked_by(us, move.to_square):
                bonus += 0.48
                is_hunt = True
                tag = "Tặng Tốt Gambit"
            elif f_to in (5, 6, 7) and rel_r >= 3:
                bonus += 0.22

    # 3. Day tot pha thanh Vua doi thu (Pawn Storm)
    e_king = board.king(enemy)
    if e_king is not None:
        ek_f = chess.square_file(e_king)
        ek_r = chess.square_rank(e_king)
        m_f = chess.square_file(move.to_square)
        m_r = chess.square_rank(move.to_square)
        dist_k = max(abs(m_f - ek_f), abs(m_r - ek_r))
        if mover.piece_type == chess.PAWN and abs(m_f - ek_f) <= 2 and dist_k <= 4 and board.fullmove_number >= 5:
            bonus += 0.24
            is_hunt = True
            if not tag:
                tag = "Phá thành Vua"
        elif dist_k <= 2 and mover.piece_type in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            bonus += 0.26
            is_hunt = True
            if not tag:
                tag = "Áp sát Vua"

    # 4. Tru diem nuoc chu dong doi Hau cau an khi con nhieu quan (tru chieu het / thang lon / dang bi chieu / bat lai Hau vua di)
    if is_queen_trade_move(board, move):
        is_winning_trade = (my_mate is not None and my_mate > 0) or my_ev >= 2.8
        is_in_check = False
        if hasattr(board, "is_check"):
            try:
                is_in_check = bool(board.is_check())
            except Exception:
                is_in_check = False
        just_moved_queen_capture = bool(board.move_stack and board.peek().to_square == move.to_square)
        if not is_winning_trade and not is_in_check and not just_moved_queen_capture:
            bonus -= 0.72 if tilt >= 6.0 else 0.52
            if not tag:
                tag = "Né đổi Hậu"

    # 5. Yandere Berserk (tilt >= 7): nhan manh don mao hiem/an quan/chieu Vua
    if tilt >= 7.0:
        if board.is_capture(move) or gives_chk or is_sound_sac:
            bonus += 0.35
            is_hunt = True
            tag = "Yandere Khô Máu"

    # 6. Autopilot khi confidence qua cao (>= 8.0): ha nhe do tham thiet tinh toan san Vua
    if confidence >= 8.0:
        bonus *= 0.65

    return _clamp(bonus, -0.95, 1.35), is_hunt, tag



class PersonalPGNProfiler:
    """
    Trich xuat ho so phong cach ca nhan tu file PGN (hoc tu CSSLab/maia-individual & Maia4All):
      - Tu dong tim `personal_pgn_path` trong chess_overlay_config.json, hoac `personal.pgn`,
        `my_games.pgn`, hay thu muc `pgn/*.pgn` canh tool.
      - Phan tich toi da 250 van gan nhat: tinh do ho bao (aggression), ty le thi quan/gambit,
        xu huong doi Hau khi can bang/thang, nhip nhap thanh va cay khai cuoc ca nhan.
    """
    _cached_sig: tuple[str, float, str] | None = None
    _cached_profile: PersonalStyleProfile | None = None

    @staticmethod
    def _read_config() -> dict:
        base_d = os.path.dirname(os.path.abspath(sys.argv[0]))
        for root_d in (base_d, os.getcwd()):
            cfg_p = os.path.join(root_d, "chess_overlay_config.json")
            if os.path.isfile(cfg_p):
                try:
                    with open(cfg_p, "r", encoding="utf-8") as f:
                        return json.load(f) or {}
                except Exception:
                    pass
        return {}

    @staticmethod
    def _find_pgn_and_target() -> tuple[str, str]:
        base_d = os.path.dirname(os.path.abspath(sys.argv[0]))
        cfg = PersonalPGNProfiler._read_config()
        custom_pgn = str(cfg.get("personal_pgn_path", "") or "").strip()
        target_player = str(cfg.get("personal_player_name", "") or "").strip()
        if custom_pgn and os.path.isfile(custom_pgn):
            return custom_pgn, target_player

        for root_d in (base_d, os.getcwd(), os.path.join(base_d, "pgn")):
            for fn in ("personal.pgn", "my_games.pgn", "games.pgn"):
                cand = os.path.join(root_d, fn)
                if os.path.isfile(cand):
                    return cand, target_player
        pgn_dir = os.path.join(base_d, "pgn")
        if os.path.isdir(pgn_dir):
            try:
                for fn in sorted(os.listdir(pgn_dir)):
                    if fn.lower().endswith(".pgn"):
                        return os.path.join(pgn_dir, fn), target_player
            except Exception:
                pass
        return "", target_player

    @classmethod
    def get_profile(cls, force_reload: bool = False, db_stats: dict | None = None) -> PersonalStyleProfile:
        cfg = cls._read_config()
        style_mode = str(cfg.get("personal_style_mode", "auto") or "auto").strip().lower()
        if style_mode not in ("auto", "attacker", "tactician", "solid", "intuition", "flow"):
            style_mode = "auto"
        try:
            style_strength = _clamp(float(cfg.get("personal_style_strength", 1.0)), 0.30, 1.50)
        except Exception:
            style_strength = 1.0

        pgn_path, target_name = cls._find_pgn_and_target()
        if pgn_path and os.path.isfile(pgn_path):
            try:
                mtime = os.path.getmtime(pgn_path)
            except Exception:
                mtime = 0.0
            sig = (pgn_path, mtime, target_name.lower())
            if (not force_reload) and cls._cached_sig == sig and cls._cached_profile is not None:
                base_prof = cls._cached_profile
            else:
                base_prof = cls._parse_pgn_file(pgn_path, target_name)
                cls._cached_sig = sig
                cls._cached_profile = base_prof
        else:
            base_prof = PersonalStyleProfile()

        merged = PersonalStyleProfile(
            name=base_prof.name,
            player_name=base_prof.player_name,
            source_games=base_prof.pgn_games or base_prof.source_games,
            source_moves=base_prof.source_moves,
            pgn_games=base_prof.pgn_games or base_prof.source_games,
            db_games=0,
            aggression=base_prof.aggression,
            sacrifice_affinity=base_prof.sacrifice_affinity,
            trade_equal=base_prof.trade_equal,
            trade_ahead=base_prof.trade_ahead,
            castling_urgency=base_prof.castling_urgency,
            flank_pawn_rate=base_prof.flank_pawn_rate,
            piece_pref=base_prof.piece_pref,
            complexity_seeking=base_prof.complexity_seeking,
            attack_tempo_mult=base_prof.attack_tempo_mult,
            defense_tempo_mult=base_prof.defense_tempo_mult,
            speed_factor=base_prof.speed_factor,
            avg_ep_tolerance=base_prof.avg_ep_tolerance,
            avg_accuracy=base_prof.avg_accuracy,
            win_rate=base_prof.win_rate,
            recent_form=0.0,
            style_mode=style_mode,
            style_strength=style_strength,
            pgn_book=dict(base_prof.pgn_book) if base_prof.pgn_book else {},
            db_book={},
        )

        # Tron du lieu TU HOC thuc te tu memory.db (neu co) de bot tien hoa sau moi van dau!
        if db_stats and isinstance(db_stats, dict):
            db_g = int(db_stats.get("games_learned", 0) or 0)
            db_m = int(db_stats.get("moves_learned", 0) or 0)
            total_db_g = int(db_stats.get("total_db_games", db_g) or db_g)
            merged.db_games = total_db_g
            merged.win_rate = float(db_stats.get("win_rate", merged.win_rate))
            merged.recent_form = _clamp(float(db_stats.get("recent_form", 0.0)), -1.0, 1.0)
            if db_stats.get("db_book"):
                merged.db_book = dict(db_stats["db_book"])
            if db_g > 0 and db_m >= 10:
                pgn_w = min(0.55, merged.pgn_games / max(1.0, merged.pgn_games + db_g)) if merged.pgn_games > 0 else 0.0
                db_w = min(0.85, (db_g / (db_g + 4.0))) * (1.0 - pgn_w)
                def _blend(base_v: float, key: str, lo: float, hi: float) -> float:
                    if key not in db_stats or db_stats[key] is None:
                        return base_v
                    return _clamp(base_v * (1.0 - db_w) + float(db_stats[key]) * db_w, lo, hi)
                merged.aggression = _blend(merged.aggression, "aggression", -0.45, 0.78)
                merged.sacrifice_affinity = _blend(merged.sacrifice_affinity, "sacrifice_affinity", -0.25, 0.65)
                merged.trade_equal = _blend(merged.trade_equal, "trade_equal", -0.45, 0.45)
                merged.trade_ahead = _blend(merged.trade_ahead, "trade_ahead", -0.10, 0.55)
                merged.castling_urgency = _blend(merged.castling_urgency, "castling_urgency", 0.02, 0.42)
                merged.flank_pawn_rate = _blend(merged.flank_pawn_rate, "flank_pawn_rate", 0.02, 0.40)
                merged.piece_pref = _blend(merged.piece_pref, "piece_pref", -0.45, 0.45)
                merged.complexity_seeking = _blend(merged.complexity_seeking, "complexity_seeking", -0.35, 0.55)
                merged.attack_tempo_mult = _blend(merged.attack_tempo_mult, "attack_tempo_mult", 0.70, 1.05)
                merged.defense_tempo_mult = _blend(merged.defense_tempo_mult, "defense_tempo_mult", 1.05, 1.42)
                merged.avg_accuracy = _blend(merged.avg_accuracy, "avg_accuracy", 58.0, 96.0)
                merged.source_games = merged.pgn_games + db_g
                merged.source_moves = merged.source_moves + db_m
                if merged.pgn_games > 0:
                    merged.name = f"{base_prof.name} + Tự học ({total_db_g} ván)"
                else:
                    merged.name = f"Tự học từ DB ({total_db_g} ván)"
            elif total_db_g > 0:
                merged.name = f"Khởi đầu từ DB ({total_db_g} ván)"

        # Ap dung Style Preset ro rang neu nguoi dung chon tinh cach co dinh
        if style_mode == "attacker":
            merged.aggression = _clamp(max(merged.aggression, 0.56), 0.45, 0.80)
            merged.sacrifice_affinity = _clamp(max(merged.sacrifice_affinity, 0.42), 0.30, 0.65)
            merged.trade_equal = min(merged.trade_equal, -0.32)
            merged.flank_pawn_rate = max(merged.flank_pawn_rate, 0.24)
            merged.attack_tempo_mult = min(merged.attack_tempo_mult, 0.76)
            merged.avg_ep_tolerance = 0.115
        elif style_mode == "tactician":
            merged.aggression = _clamp(max(merged.aggression, 0.38), 0.28, 0.65)
            merged.sacrifice_affinity = _clamp(max(merged.sacrifice_affinity, 0.36), 0.25, 0.60)
            merged.complexity_seeking = max(merged.complexity_seeking, 0.40)
            merged.piece_pref = max(merged.piece_pref, 0.22)
            merged.trade_equal = min(merged.trade_equal, -0.22)
            merged.avg_ep_tolerance = 0.102
        elif style_mode == "solid":
            merged.aggression = _clamp(min(merged.aggression, -0.10), -0.35, 0.05)
            merged.sacrifice_affinity = _clamp(min(merged.sacrifice_affinity, -0.10), -0.25, 0.05)
            merged.trade_equal = max(merged.trade_equal, 0.20)
            merged.trade_ahead = max(merged.trade_ahead, 0.38)
            merged.piece_pref = min(merged.piece_pref, -0.20)
            merged.complexity_seeking = min(merged.complexity_seeking, -0.15)
            merged.attack_tempo_mult = max(merged.attack_tempo_mult, 0.94)
            merged.avg_ep_tolerance = 0.082
        elif style_mode == "intuition":
            merged.avg_ep_tolerance = 0.132
            merged.complexity_seeking = max(merged.complexity_seeking, 0.26)
        else:
            # Tu hoc (auto): ep tolerance thuc te nhu nguoi choi that thay vi 0.058 kieu bot!
            merged.avg_ep_tolerance = _clamp(0.125 - (merged.avg_accuracy - 75.0) * 0.0018, 0.082, 0.138)

        return merged

    @staticmethod
    def _parse_pgn_file(pgn_path: str, target_name: str = "", max_games: int = 250) -> PersonalStyleProfile:
        games_raw = []
        name_counts: Counter[str] = Counter()
        try:
            with open(pgn_path, "r", encoding="utf-8", errors="ignore") as f:
                while len(games_raw) < max_games:
                    g = chess.pgn.read_game(f)
                    if g is None:
                        break
                    games_raw.append(g)
                    w_n = str(g.headers.get("White", "") or "").strip()
                    b_n = str(g.headers.get("Black", "") or "").strip()
                    if w_n and w_n != "?":
                        name_counts[w_n] += 1
                    if b_n and b_n != "?":
                        name_counts[b_n] += 1
        except Exception:
            return PersonalStyleProfile()

        if not games_raw:
            return PersonalStyleProfile()

        if not target_name and name_counts:
            top_n, top_c = name_counts.most_common(1)[0]
            if top_c >= max(2, len(games_raw) // 3):
                target_name = top_n

        t_low = target_name.lower()
        open_counts: dict[str, Counter[str]] = {}
        total_moves = 0
        forward_moves = 0
        check_moves = 0
        capture_moves = 0
        sac_candidates = 0
        castle_moves = 0
        flank_pawn_moves = 0
        knight_moves = 0
        bishop_moves = 0
        q_trade_opps = 0
        q_trade_taken = 0
        used_games = 0
        wins = 0
        draws = 0

        for g in games_raw:
            w_n = str(g.headers.get("White", "") or "").strip().lower()
            b_n = str(g.headers.get("Black", "") or "").strip().lower()
            res_s = str(g.headers.get("Result", "") or "").strip()
            track_sides = set()
            if t_low:
                if t_low in w_n:
                    track_sides.add(chess.WHITE)
                if t_low in b_n:
                    track_sides.add(chess.BLACK)
                if not track_sides:
                    continue
            else:
                track_sides = {chess.WHITE, chess.BLACK}

            used_games += 1
            if len(track_sides) == 1:
                sd = next(iter(track_sides))
                if (sd == chess.WHITE and res_s == "1-0") or (sd == chess.BLACK and res_s == "0-1"):
                    wins += 1
                elif res_s == "1/2-1/2":
                    draws += 1
            b = g.board()
            for ply_i, mv in enumerate(g.mainline_moves()):
                if mv not in b.legal_moves:
                    break
                if b.turn in track_sides:
                    total_moves += 1
                    if ply_i < 24:
                        fk = b.board_fen() + (" w" if b.turn == chess.WHITE else " b")
                        open_counts.setdefault(fk, Counter())[mv.uci()] += 1

                    r1, r2 = chess.square_rank(mv.from_square), chess.square_rank(mv.to_square)
                    f2 = chess.square_file(mv.to_square)
                    adv = (r2 - r1) if b.turn == chess.WHITE else (r1 - r2)
                    if adv > 0:
                        forward_moves += 1
                    if b.gives_check(mv):
                        check_moves += 1
                    if b.is_capture(mv):
                        capture_moves += 1
                    if b.is_castling(mv):
                        castle_moves += 1

                    mp_m = b.piece_at(mv.from_square)
                    vp_m = b.piece_at(mv.to_square)
                    if mp_m:
                        if mp_m.piece_type == chess.KNIGHT:
                            knight_moves += 1
                        elif mp_m.piece_type == chess.BISHOP:
                            bishop_moves += 1
                        elif mp_m.piece_type == chess.PAWN and adv > 0 and f2 in (0, 1, 6, 7) and b.fullmove_number >= 4:
                            flank_pawn_moves += 1

                    # Theo doi ty le doi Hau khi co co hoi doi Hau
                    q_caps = [
                        lm for lm in b.legal_moves
                        if b.is_capture(lm)
                        and (mp := b.piece_at(lm.from_square)) and mp.piece_type == chess.QUEEN
                        and (vp := b.piece_at(lm.to_square)) and vp.piece_type == chess.QUEEN
                    ]
                    if q_caps:
                        q_trade_opps += 1
                        if mv in q_caps:
                            q_trade_taken += 1

                    # Phat hien nuoc thi quan / gambit (di quan gia tri cao vao o bi quan nho hon kiem soat)
                    if mp_m and mp_m.piece_type != chess.KING:
                        mv_v = PIECE_VALUES.get(mp_m.piece_type, 100)
                        vc_v = PIECE_VALUES.get(vp_m.piece_type, 0) if vp_m else 0
                        if mv_v - vc_v >= 180 and b.is_attacked_by(not b.turn, mv.to_square):
                            sac_candidates += 1
                b.push(mv)

        if total_moves < 10:
            return PersonalStyleProfile()

        fwd_rate = forward_moves / total_moves
        chk_rate = check_moves / total_moves
        cap_rate = capture_moves / total_moves
        sac_rate = sac_candidates / total_moves
        flank_rate = flank_pawn_moves / total_moves
        minor_tot = max(1, knight_moves + bishop_moves)
        piece_pref = _clamp((knight_moves - bishop_moves) / minor_tot * 1.4, -0.45, 0.45)
        q_trade_rate = (q_trade_taken / q_trade_opps) if q_trade_opps >= 3 else 0.40

        aggression = _clamp((fwd_rate - 0.41) * 1.8 + (chk_rate - 0.055) * 2.8 + (cap_rate - 0.18) * 0.9 + (flank_rate - 0.08) * 1.4 + 0.16, -0.40, 0.72)
        sac_aff = _clamp((sac_rate - 0.022) * 5.2 + 0.14, -0.22, 0.58)
        trade_eq = _clamp((q_trade_rate - 0.48) * 1.15, -0.45, 0.45)
        complexity_seek = _clamp(-trade_eq * 0.55 + aggression * 0.35 + sac_aff * 0.25, -0.35, 0.55)
        atk_tempo = _clamp(0.92 - aggression * 0.28, 0.72, 0.98)
        def_tempo = _clamp(1.16 + aggression * 0.18, 1.08, 1.38)
        wr = (wins + 0.5 * draws) / max(1, used_games) if t_low else 0.50

        pgn_book: dict[str, list[tuple[str, float]]] = {}
        for fk, cnt in open_counts.items():
            tot_c = sum(cnt.values())
            if tot_c >= 2:
                pgn_book[fk] = [(u, float(c)) for u, c in cnt.most_common(6)]

        disp_name = f"PGN: {target_name}" if target_name else f"PGN ({os.path.basename(pgn_path)})"
        return PersonalStyleProfile(
            name=disp_name,
            player_name=target_name,
            source_games=used_games,
            source_moves=total_moves,
            pgn_games=used_games,
            db_games=0,
            aggression=aggression,
            sacrifice_affinity=sac_aff,
            trade_equal=trade_eq,
            trade_ahead=0.28,
            castling_urgency=_clamp((castle_moves / max(1, used_games)) * 0.24, 0.05, 0.36),
            flank_pawn_rate=flank_rate,
            piece_pref=piece_pref,
            complexity_seeking=complexity_seek,
            attack_tempo_mult=atk_tempo,
            defense_tempo_mult=def_tempo,
            speed_factor=1.0,
            avg_ep_tolerance=0.098,
            win_rate=wr,
            pgn_book=pgn_book,
        )


_POLYGLOT_CANDIDATES_CACHE: tuple[float, str] | None = None


def _resolve_polyglot_book_path() -> str:
    """Tim file Polyglot Opening Book (.bin) neu nguoi dung dat canh tool hoac trong chess_overlay_config.json."""
    global _POLYGLOT_CANDIDATES_CACHE
    now = time.monotonic()
    if _POLYGLOT_CANDIDATES_CACHE is not None and (now - _POLYGLOT_CANDIDATES_CACHE[0]) < 15.0:
        return _POLYGLOT_CANDIDATES_CACHE[1]

    base_d = os.path.dirname(os.path.abspath(sys.argv[0]))
    found = ""
    cfg_p = os.path.join(base_d, "chess_overlay_config.json")
    if os.path.isfile(cfg_p):
        try:
            with open(cfg_p, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            custom_p = str(cfg.get("polyglot_book_path", "") or "").strip()
            if custom_p and os.path.isfile(custom_p):
                found = custom_p
        except Exception:
            pass

    if not found:
        for fname in ("opening_book.bin", "book.bin", "lichess_book.bin", "human_book.bin"):
            for root_d in (base_d, os.getcwd(), os.path.join(base_d, "books")):
                cand = os.path.join(root_d, fname)
                if os.path.isfile(cand):
                    found = cand
                    break
            if found:
                break

    if not found:
        books_dir = os.path.join(base_d, "books")
        if os.path.isdir(books_dir):
            try:
                for fn in sorted(os.listdir(books_dir)):
                    if fn.lower().endswith(".bin"):
                        found = os.path.join(books_dir, fn)
                        break
            except Exception:
                pass

    _POLYGLOT_CANDIDATES_CACHE = (now, found)
    return found


def lookup_polyglot_book_moves(board: chess.Board, max_entries: int = 8) -> list[tuple[str, float]]:
    """Tra cuu tan suat nuoc khai cuoc tu Polyglot .bin (loc theo du lieu nguoi that)."""
    book_path = _resolve_polyglot_book_path()
    if not book_path or not os.path.isfile(book_path):
        return []
    try:
        with chess.polyglot.open_reader(book_path) as reader:
            entries = list(reader.find_all(board))
    except Exception:
        return []
    if not entries:
        return []
    entries.sort(key=lambda e: e.weight, reverse=True)
    out: list[tuple[str, float]] = []
    for entry in entries[:max_entries]:
        if entry.move in board.legal_moves:
            out.append((entry.move.uci(), float(max(1, entry.weight))))
    return out


def _is_square_threatened(board: chess.Board, sq: int, color: chess.Color) -> bool:
    p = board.piece_at(sq)
    if not p or p.piece_type == chess.KING:
        return False
    atks = board.attackers(not color, sq)
    if not atks:
        return False
    if not board.attackers(color, sq):
        return True
    min_atk = min(
        (PIECE_VALUES.get(board.piece_at(a).piece_type, 100) for a in atks if board.piece_at(a)),
        default=100,
    )
    return min_atk < PIECE_VALUES.get(p.piece_type, 100)


def _see_capture_gain(board: chess.Board, move: chess.Move) -> int:
    if not board.is_capture(move):
        return 0
    to_sq = move.to_square
    vp = board.piece_at(to_sq)
    gain0 = PIECE_VALUES.get(vp.piece_type, 100) if vp else (100 if board.is_en_passant(move) else 0)
    if move.promotion:
        gain0 += PIECE_VALUES.get(move.promotion, 900) - 100

    b_sim = board.copy(stack=False)
    b_sim.push(move)
    recaps = [m for m in b_sim.legal_moves if m.to_square == to_sq and b_sim.is_capture(m)]
    if not recaps:
        return gain0
    recaps.sort(
        key=lambda m: PIECE_VALUES.get(b_sim.piece_at(m.from_square).piece_type, 100)
        if b_sim.piece_at(m.from_square)
        else 100
    )
    return gain0 - max(0, _see_capture_gain(b_sim, recaps[0]))


def _leaves_piece_hanging(board: chess.Board, move: chess.Move) -> bool:
    """Kiem tra nuoc di co lam mat quan >= Ma/Tuong (320) vo ich hay khong (da tru quan vua an duoc)."""
    us = board.turn
    mover_p = board.piece_at(move.from_square)
    mover_val = PIECE_VALUES.get(mover_p.piece_type, 100) if mover_p else 100
    cap_p = board.piece_at(move.to_square)
    captured_val = PIECE_VALUES.get(cap_p.piece_type, 0) if cap_p else (100 if board.is_en_passant(move) else 0)

    before = {
        sq for sq in chess.SQUARES
        if board.color_at(sq) == us and PIECE_VALUES.get(board.piece_type_at(sq), 0) >= 320 and _is_square_threatened(board, sq, us)
    }
    b_sim = board.copy(stack=False)
    b_sim.push(move)
    if b_sim.is_check():
        for opp_m in b_sim.legal_moves:
            if b_sim.is_capture(opp_m):
                victim = b_sim.piece_at(opp_m.to_square)
                attacker = b_sim.piece_at(opp_m.from_square)
                if victim and victim.color == us:
                    v_val = PIECE_VALUES.get(victim.piece_type, 0)
                    a_val = PIECE_VALUES.get(attacker.piece_type, 100) if attacker else 100
                    is_king_cap = bool(attacker and attacker.piece_type == chess.KING)
                    if (v_val - captured_val >= 180) and (
                        is_king_cap
                        or (not b_sim.is_attacked_by(us, opp_m.to_square))
                        or (v_val - a_val >= 180)
                    ):
                        return True
        return False

    if mover_val - captured_val >= 180:
        if _is_square_threatened(b_sim, move.to_square, us):
            return True
        for opp_m in b_sim.legal_moves:
            if opp_m.to_square == move.to_square and b_sim.is_capture(opp_m):
                if _see_capture_gain(b_sim, opp_m) - captured_val >= 180:
                    return True

    after = {
        sq for sq in chess.SQUARES
        if sq != move.to_square and b_sim.color_at(sq) == us
        and (PIECE_VALUES.get(b_sim.piece_type_at(sq), 0) - captured_val >= 180)
        and _is_square_threatened(b_sim, sq, us)
    }
    return bool(after - before)


def _is_true_sacrifice(board: chess.Board, move: chess.Move) -> bool:
    mover_p = board.piece_at(move.from_square)
    if not mover_p or mover_p.piece_type == chess.KING:
        return False
    cap_p = board.piece_at(move.to_square)
    captured_val = PIECE_VALUES.get(cap_p.piece_type, 0) if cap_p else (100 if board.is_en_passant(move) else 0)
    b_sim = board.copy(stack=False)
    b_sim.push(move)
    max_opp_see = 0
    for opp_m in b_sim.legal_moves:
        if not b_sim.is_capture(opp_m):
            continue
        victim = b_sim.piece_at(opp_m.to_square)
        if not victim or PIECE_VALUES.get(victim.piece_type, 0) < 320:
            continue
        see_g = _see_capture_gain(b_sim, opp_m)
        if see_g > max_opp_see:
            max_opp_see = see_g
    return (max_opp_see - captured_val) >= 180


def _expected_points(ev_pawns: float, mate: int | None = None) -> float:
    if mate is not None:
        if mate > 0:
            return max(0.960, 1.0 - 0.002 * min(15, abs(mate)))
        return min(0.040, 0.002 * min(15, abs(mate)))
    return 1.0 / (1.0 + math.exp(-0.368208 * _clamp(ev_pawns, -15.0, 15.0)))


@dataclass
class ArmCommand:
    """Goi lenh chuan truyen tu Bo Nao + Tinh Cach -> Canh Tay (Arm + Safety Locks)."""
    move: chess.Move
    tempted_bad_move: chess.Move | None = None
    pre_delay_sec: float = 0.8
    cursor_style: str = "normal"  # normal | post_blunder_shock | memory_double_take | tilted_flick | recapture_snap | calm_solid
    bark_text: str = ""
    bark_typing_sec: float = 0.0
    double_take_pause_sec: float = 0.0
    mouse_urgency: float = 1.15
    is_memory_avoid: bool = False
    is_post_blunder_shock: bool = False
    cursor_velocity_mult: float = 1.0
    cursor_tremor_mult: float = 1.0

    def to_dict(self) -> dict:
        return {
            "move": self.move.uci() if self.move else "",
            "tempted_bad_move": self.tempted_bad_move.uci() if self.tempted_bad_move else "",
            "pre_delay_sec": round(float(self.pre_delay_sec), 3),
            "cursor_style": self.cursor_style,
            "bark_text": self.bark_text,
            "bark_typing_sec": round(float(self.bark_typing_sec), 3),
            "double_take_pause_sec": round(float(self.double_take_pause_sec), 3),
            "mouse_urgency": round(float(self.mouse_urgency), 3),
            "is_memory_avoid": bool(self.is_memory_avoid),
            "is_post_blunder_shock": bool(self.is_post_blunder_shock),
            "cursor_velocity_mult": round(float(self.cursor_velocity_mult), 3),
            "cursor_tremor_mult": round(float(self.cursor_tremor_mult), 3),
        }


@dataclass
class HumanDecision:
    move: chess.Move
    chosen_prob: float
    entropy: float
    think_secs: float
    pacing_label: str
    stime_label: str
    persona_name: str
    should_resign: bool = False
    can_accept_draw: bool = False
    is_book_bias: bool = False
    style_tag: str = ""
    emotion_label: str = "Điềm tĩnh"
    alt_hover_move: chess.Move | None = None
    delay_breakdown: str = ""
    is_fast_reflex: bool = False
    mouse_urgency: float = 1.15
    is_attacking_flow: bool = False
    is_blunder_double_take: bool = False
    plan_label: str = ""
    # v4.1 Brain-Soul-Arm contract fields
    tempted_bad_move: chess.Move | None = None
    cursor_style: str = "normal"
    bark_text: str = ""
    bark_typing_s: float = 0.0
    is_memory_avoid: bool = False
    is_post_blunder_shock: bool = False
    memory_retention: float = 0.0
    memory_motif_tag: str = ""
    arm_command: dict | None = None
    offer_draw: bool = False
    # v4.2 Unified Cognitive Loop fields
    milestone_tag: str = ""
    muscle_memory_tier: str = "NONE"
    exploit_bias_applied: float = 0.0
    exploit_motif: str = ""
    # v4.3 Safe Flavor + Bounded Tempo Agency fields
    flavor_label_vi: str = ""
    tempo_label_vi: str = ""
    tempo_multiplier: float = 1.0
    # v4.4 Hybrid Liquid-Spiking 24-Neuron Micro-Circuit fields
    neural_tag_vi: str = ""
    neural_yandere_spike: bool = False
    neural_yandere_refractory: bool = False
    cursor_velocity_mult: float = 1.0
    cursor_tremor_mult: float = 1.0

    def to_arm_command(self) -> ArmCommand:
        pause_s = 0.0
        if self.cursor_style == "memory_double_take":
            pause_s = 0.85
        return ArmCommand(
            move=self.move,
            tempted_bad_move=self.tempted_bad_move,
            pre_delay_sec=self.think_secs,
            cursor_style=self.cursor_style,
            bark_text=self.bark_text,
            bark_typing_sec=self.bark_typing_s,
            double_take_pause_sec=pause_s,
            mouse_urgency=self.mouse_urgency,
            is_memory_avoid=self.is_memory_avoid,
            is_post_blunder_shock=self.is_post_blunder_shock,
            cursor_velocity_mult=self.cursor_velocity_mult,
            cursor_tremor_mult=self.cursor_tremor_mult,
        )


class HumanLogicEngine:
    """
    Personal Chess Mind (v5.0):
      - Hoc that tu ca memory.db (van da danh) lan file .pgn (tu dong tron & cap nhat).
      - Tinh cach ro rang, khong bien mat giua cac van (Auto / Attacker / Tactician / Solid / Intuition).
      - Đanh nhu nguoi that: Smooth Human Error Curve, Plan Momentum, Mood/Form/Tilt/Fatigue,
        Anti-Engine-Weirdness, Opening Anti-Spam Balance.
    """

    def __init__(
        self,
        seed: int = None,
        mode_level: str = "personal",
        db_stats_provider=None,
        mistake_provider=None,
        phase_feedback_provider=None,
        mood_provider=None,
        mood_saver=None,
        opponent_weakness_provider=None,
        gambit_weight_provider=None,
        **kwargs,
    ):
        self._rng = random.Random(seed)
        self.mode_level = mode_level
        self._db_stats_provider = db_stats_provider
        self._mistake_provider = mistake_provider
        self._phase_feedback_provider = phase_feedback_provider
        self._mood_provider = mood_provider
        self._mood_saver = mood_saver
        self._opponent_weakness_provider = opponent_weakness_provider
        self._gambit_weight_provider = gambit_weight_provider
        self._last_db_stats: dict | None = None
        self.style_profile = self._load_merged_profile(force=False)
        self.persona = self._sample_continuous_persona()
        self.soul = SoulEngine(seed=seed)
        self.neural = ShiroNeuralCore() if ShiroNeuralCore is not None else None
        self._neural_reward_pulse = 0.0
        self._neural_provoke_pulse = 0.0
        self._neural_last_turn_ts = time.time()
        self._last_neural_readout: dict | None = None
        self._load_soul_state()
        self._prev_think_s = self._rng.uniform(0.8, 1.5)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
        self._confidence = 50.0 + self.style_profile.recent_form * 14.0
        self._tilt = max(0.0, -self.style_profile.recent_form * 18.0)
        self._top1_streak = 0
        self._recent_ep_losses: list[float] = []
        self._current_plan_sector = ""   # KINGSIDE | QUEENSIDE | CENTER | DEFENSE | ""
        self._plan_ttl = 0
        self._last_moved_pt = 0
        self._total_moves = 0
        self._last_bot_blundered = False
        self._last_bot_ep_loss = 0.0
        self._current_game_id = int(self.style_profile.db_games or 0) + 1
        self._opening_bark_done = False
        self._did_opening_pivot_this_game = False
        self.game_session_profile = create_game_session_profile(f"game-{self._current_game_id}", 2000)

    def _load_soul_state(self):
        if callable(self._mood_provider):
            try:
                data = self._mood_provider()
                if data:
                    self.soul.load_dict(data)
            except Exception:
                pass

    def _save_soul_state(self):
        if callable(self._mood_saver):
            try:
                self._mood_saver(self.soul.to_dict())
            except Exception:
                pass

    def set_memory_bridges(
        self,
        mistake_provider=None,
        phase_feedback_provider=None,
        mood_provider=None,
        mood_saver=None,
        opponent_weakness_provider=None,
        gambit_weight_provider=None,
    ):
        if mistake_provider is not None:
            self._mistake_provider = mistake_provider
        if phase_feedback_provider is not None:
            self._phase_feedback_provider = phase_feedback_provider
        if mood_provider is not None:
            self._mood_provider = mood_provider
            self._load_soul_state()
        if mood_saver is not None:
            self._mood_saver = mood_saver
        if opponent_weakness_provider is not None:
            self._opponent_weakness_provider = opponent_weakness_provider
        if gambit_weight_provider is not None:
            self._gambit_weight_provider = gambit_weight_provider

    def notify_bot_move_eval(self, ep_loss: float):
        """Bao cho Soul biet nuoc vua di cua bot co bi ho/blunder hay khong de kich hoat Post-Blunder Shock."""
        ep_l = max(0.0, float(ep_loss or 0.0))
        self._last_bot_ep_loss = ep_l
        self._last_bot_blundered = (ep_l >= 0.14)
        if self._last_bot_blundered:
            self.soul.tilt = _clamp(self.soul.tilt + 1.2, 0.0, 10.0)
            self.soul.confidence = _clamp(self.soul.confidence - 1.5, 0.0, 10.0)
            self._save_soul_state()

    def notify_game_finished(self, result_outcome: str, game_accuracy: float = 84.0, game_id: int = None):
        """Cap nhat quan tinh tam ly xuyen van + Oja's rule sau khi ket thuc 1 van dau."""
        self.soul.on_game_finished(result_outcome, game_accuracy)
        if self.neural is not None:
            out_l = str(result_outcome or "").strip().lower()
            r_mod = 1.0 if out_l == "win" else (-0.7 if out_l == "loss" else 0.2)
            self.neural.apply_oja_plasticity(r_mod)
            self._last_neural_readout = self.neural.get_readout()
        self._current_game_id += 1
        self._save_soul_state()

    def reset_neural_core(self) -> dict:
        if self.neural is None:
            return {}
        self.neural.reset_factory()
        self._neural_reward_pulse = 0.0
        self._neural_provoke_pulse = 0.0
        self._last_neural_readout = self.neural.get_readout()
        return self._last_neural_readout

    def handle_player_reaction(self, action: str, eval_white: float = 0.0, my_color: chess.Color = chess.WHITE, move_num: int = 12, secs_left: float = 180.0) -> dict:
        """Xu ly 3 nut tuong tac nhanh Cute Anime: 'pat' | 'tease' | 'offer_draw' (giu compat 'hurry')."""
        act = (action or "").strip().lower()
        if act == "pat":
            text, typing_s = self.soul.on_player_pat(secs_left=secs_left)
            self._neural_reward_pulse = max(self._neural_reward_pulse, 1.0)
            if self.neural is not None:
                self._last_neural_readout = self.neural.step(
                    build_sensory_vector(secs_left=secs_left, reward_pulse=1.0), dt_seconds=1.2
                )
                self.neural.apply_oja_plasticity(0.6)
            self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
            self._confidence = _clamp(self.soul.confidence * 10.0, 0.0, 100.0)
            self._save_soul_state()
            return {"action": "pat", "accepted": False, "autopilot": self.soul.confidence >= 8.0, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        if act == "tease":
            text, typing_s = self.soul.on_player_tease(is_after_bot_blunder=self._last_bot_blundered, secs_left=secs_left)
            self._neural_provoke_pulse = max(self._neural_provoke_pulse, 1.0)
            if self.neural is not None:
                self._last_neural_readout = self.neural.step(
                    build_sensory_vector(secs_left=secs_left, provoke_pulse=1.0), dt_seconds=1.2
                )
                self.neural.apply_oja_plasticity(-0.35)
            self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
            self._save_soul_state()
            return {"action": "tease", "accepted": False, "yandere": self.soul.tilt >= 7.0, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        if act == "hurry":
            text, typing_s = self.soul.on_player_hurry(secs_left=secs_left)
            self._neural_provoke_pulse = max(self._neural_provoke_pulse, 0.65)
            self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
            self._save_soul_state()
            return {"action": "hurry", "accepted": False, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        if act == "offer_draw":
            acc, text, typing_s = self.soul.on_player_offer_draw(eval_white, my_color, move_num, secs_left=secs_left)
            self._save_soul_state()
            return {"action": "offer_draw", "accepted": acc, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        return {"action": act, "accepted": False, "bark_text": "", "typing_s": 0.0, "mood": self.soul.to_dict()}

    def _lookup_mistake_memory(self, board: chess.Board) -> tuple[dict | None, float]:
        if not callable(self._mistake_provider):
            return None, 0.0
        fk = normalize_fen_key(board)
        try:
            row = self._mistake_provider(fk)
        except Exception:
            row = None
        if not row:
            return None, 0.0
        # [ANTI-SF LOCK 1]: Duong cong quen Ebbinghaus theo so van khong gap lai
        delta_g = max(0, self._current_game_id - int(row.get("last_seen_game_id", self._current_game_id) or 0))
        stability = max(2.0, float(row.get("stability", 5.0) or 5.0))
        retention = ebbinghaus_retention(delta_g, stability)
        if retention < 0.12:
            return None, 0.0
        return row, retention

    def _lookup_phase_caution(self, phase: str) -> float:
        if not callable(self._phase_feedback_provider):
            return 0.0
        try:
            fb = self._phase_feedback_provider(phase)
            if isinstance(fb, dict):
                return _clamp(float(fb.get("caution_adj", 0.0) or 0.0), -0.025, 0.035)
        except Exception:
            pass
        return 0.0

    def set_db_stats_provider(self, provider):
        self._db_stats_provider = provider
        self.reload_personal_profile(force=True)

    def _load_merged_profile(self, force: bool = False) -> PersonalStyleProfile:
        db_stats = None
        if callable(self._db_stats_provider):
            try:
                db_stats = self._db_stats_provider()
                self._last_db_stats = db_stats
            except Exception:
                db_stats = self._last_db_stats
        return PersonalPGNProfiler.get_profile(force_reload=force, db_stats=db_stats)

    def reload_personal_profile(self, force: bool = True, refresh_persona: bool = True) -> PersonalStyleProfile:
        self.style_profile = self._load_merged_profile(force=force)
        if refresh_persona:
            self.persona = self._sample_continuous_persona()
        return self.style_profile

    def _sample_continuous_persona(self, persona_name: str = None) -> BotPersona:
        prof = self.style_profile
        mode_k = (persona_name or prof.style_mode or "auto").strip().lower()
        found = [a for a in _PERSONAL_ARCHETYPES if a[0] == mode_k or a[1].lower() == mode_k]
        if found:
            arch = found[0]
        elif mode_k == "auto":
            # Suy ra tinh cach gan nhat voi DNA DA HOC cua nguoi choi (khong tung xuc xac ngau nhien nua!)
            if prof.aggression >= 0.42 or prof.sacrifice_affinity >= 0.34:
                arch = _PERSONAL_ARCHETYPES[0]  # attacker
            elif prof.complexity_seeking >= 0.28 and prof.piece_pref >= 0.08:
                arch = _PERSONAL_ARCHETYPES[1]  # tactician
            elif prof.aggression <= 0.02 and prof.trade_equal >= 0.05:
                arch = _PERSONAL_ARCHETYPES[2]  # solid
            elif prof.avg_accuracy < 80.0:
                arch = _PERSONAL_ARCHETYPES[3]  # intuition
            else:
                arch = _PERSONAL_ARCHETYPES[4]  # flow
        else:
            arch = _PERSONAL_ARCHETYPES[4]

        a_key, name, lbl, b_spd, b_tmp, b_atk, b_sol, b_trd, b_pcp, b_flk, b_cpx, b_res = arch
        st = prof.style_strength
        # Phong do (form) tu nhien giua cac van (co chuoi thang/thua tu DB)
        form_noise = self._rng.gauss(prof.recent_form * 28.0, 38.0)
        form_elo = _clamp(form_noise, -110.0, 85.0)
        if form_elo >= 35.0:
            mood_lbl = "Vào form"
        elif form_elo <= -45.0:
            mood_lbl = "Hơi mệt"
        elif prof.recent_form <= -0.45:
            mood_lbl = "Cay cú"
        else:
            mood_lbl = "Bình tĩnh"

        spd = _soft_bound(b_spd * prof.speed_factor * self._rng.lognormvariate(0.0, 0.11), 0.70, 1.35)
        # Tron 60% archetype + 40% DNA hoc duoc khi auto, nguoc lai 78% archetype + 22% DNA
        w_dna = 0.45 if mode_k == "auto" else 0.22
        w_arc = 1.0 - w_dna
        return BotPersona(
            name=name,
            label_vi=lbl,
            archetype_key=a_key,
            speed_factor=spd,
            temp_offset=_clamp(b_tmp + self._rng.gauss(0.0, 0.03) + (-0.04 if mood_lbl == "Vào form" else (0.06 if mood_lbl == "Hơi mệt" else 0.0)), -0.08, 0.24),
            attack_bias=_clamp((b_atk * w_arc + prof.aggression * w_dna) * st + self._rng.gauss(0.0, 0.03), -0.35, 0.90),
            solid_bias=_clamp((b_sol * w_arc - prof.aggression * 0.35 * w_dna) * st + self._rng.gauss(0.0, 0.03), -0.35, 0.70),
            trade_bias=_clamp((b_trd * w_arc + prof.trade_equal * w_dna) * st, -0.55, 0.55),
            piece_pref=_clamp((b_pcp * w_arc + prof.piece_pref * w_dna) * st, -0.55, 0.55),
            flank_storm_bias=_clamp((b_flk * w_arc + (prof.flank_pawn_rate - 0.10) * 1.8 * w_dna) * st, -0.35, 0.65),
            complexity_seeking=_clamp((b_cpx * w_arc + prof.complexity_seeking * w_dna) * st, -0.45, 0.70),
            resign_threshold=_clamp(b_res + self._rng.gauss(0.0, 0.005), 0.015, 0.055),
            peak_move=self._rng.uniform(11.5, 20.5),
            peak_width=self._rng.uniform(11.0, 17.5),
            sigma_s2=self._rng.uniform(0.38, 0.58),
            tank_prob=self._rng.uniform(0.14, 0.30),
            ar_momentum=self._rng.uniform(0.07, 0.17),
            fatigue_rate=self._rng.uniform(0.0012, 0.0042),
            form_elo_offset=form_elo,
            mood_label=mood_lbl,
        )

    def reset_for_new_game(self, persona_name: str = None):
        self.style_profile = self._load_merged_profile(force=False)
        self.persona = self._sample_continuous_persona(persona_name)
        self._prev_think_s = self._rng.uniform(0.75, 1.45)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
        self._confidence = 50.0 + self.style_profile.recent_form * 14.0
        self._tilt = max(0.0, -self.style_profile.recent_form * 18.0)
        self._top1_streak = 0
        self._recent_ep_losses = []
        self._current_plan_sector = ""
        self._plan_ttl = 0
        self._last_moved_pt = 0
        self._total_moves = 0
        self._last_bot_blundered = False
        self._last_bot_ep_loss = 0.0
        self._opening_bark_done = False
        self._current_game_id = int(self.style_profile.db_games or 0) + 1
        self.game_session_profile = create_game_session_profile(f"game-{self._current_game_id}", 2000)
        self.soul.reset_for_new_game()
        # Synchronize internal 0..100 mirrors from persistent 0..10 SoulState
        self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
        self._confidence = _clamp(self.soul.confidence * 10.0, 0.0, 100.0)

    def register_tactical_shield(self, sym: str, pos_key: str = ""):
        """Giu tuong thich API cu; che do Personal khong khoa cung bang Shield may."""
        return None

    def export_tactical_shield_state(self) -> tuple[int, str]:
        return 0, ""

    def sync_tactical_shield_state(self, left: int, source: str):
        return None

    @staticmethod
    def _expected_score_from_ev(maia_ev_white: float | None, turn: chess.Color) -> float:
        if maia_ev_white is None:
            return 0.5
        ws = 1.0 / (1.0 + math.exp(-_clamp(float(maia_ev_white), -9.5, 9.5) / 2.6))
        return ws if turn == chess.WHITE else (1.0 - ws)

    @staticmethod
    def _softmax_np(arr: np.ndarray) -> np.ndarray:
        shifted = arr - float(np.max(arr))
        exps = np.exp(np.clip(shifted, -30.0, 0.0))
        z = float(np.sum(exps))
        return exps / (z if z > 1e-12 else 1.0)

    def _sample_exgauss(self, mean_s: float, sd_frac: float = 0.24, tail_frac: float = 0.28) -> float:
        g_mu = max(0.14, mean_s * (1.0 - tail_frac))
        g_sd = max(0.04, g_mu * sd_frac)
        tau = max(0.05, mean_s * tail_frac)
        return max(0.16, self._rng.gauss(g_mu, g_sd) + self._rng.expovariate(1.0 / tau))

    def _sample_lognorm(self, mean_s: float, sigma: float) -> float:
        m = max(0.18, mean_s)
        mu = math.log(m) - 0.5 * (sigma ** 2)
        return self._rng.lognormvariate(mu, sigma)

    def _move_geometry_cost(self, board: chess.Board, move: chess.Move) -> float:
        f1, r1 = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        f2, r2 = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        cheb = max(abs(f2 - f1), abs(r2 - r1))
        is_backward = (r2 < r1) if board.turn == chess.WHITE else (r2 > r1)
        is_cap = board.is_capture(move)
        extra = 0.0
        if cheb >= 5 and not is_cap:
            extra += self._rng.uniform(0.14, 0.38)
        elif is_backward and not is_cap and not board.is_check():
            extra += self._rng.uniform(0.12, 0.32)
        return extra

    @staticmethod
    def _classify_move_sector(board: chess.Board, move: chess.Move) -> str:
        """Phan loai y do / canh ban co cua nuoc di de tao mach ke hoach (Plan Momentum)."""
        us = board.turn
        f2 = chess.square_file(move.to_square)
        r2 = chess.square_rank(move.to_square)
        ek_sq = board.king(not us)
        if board.is_check():
            return "DEFENSE"
        if ek_sq is not None:
            ek_f = chess.square_file(ek_sq)
            if abs(f2 - ek_f) <= 2 and ((us == chess.WHITE and r2 >= 4) or (us == chess.BLACK and r2 <= 3)):
                return "KINGSIDE" if ek_f >= 4 else "QUEENSIDE"
        if f2 >= 5:
            return "KINGSIDE"
        if f2 <= 2:
            return "QUEENSIDE"
        return "CENTER"

    @staticmethod
    def _plan_label_vi(sector: str) -> str:
        return {
            "KINGSIDE": "Đánh cánh Vua",
            "QUEENSIDE": "Đánh cánh Hậu",
            "CENTER": "Kiểm soát trung tâm",
            "DEFENSE": "Củng cố phòng thủ",
        }.get(sector, "")

    def _score_personal_style_delta(
        self,
        board: chess.Board,
        move: chess.Move,
        best_sf_ev: float,
        my_ev: float,
        ep_loss: float,
        is_sound_sac: bool,
    ) -> tuple[float, bool, str, str]:
        """
        Tinh logit bias theo ĐÚNG tính cách nhân vật (self.persona) + DNA tự học (self.style_profile)
        + mach ke hoach (Plan Momentum) + trang thai cam xuc (Confidence/Tilt).
        Gioi han KL rong hon [-1.15, +1.15] de tinh cach THUC SU doi duoc nuoc di!
        Tra ve (delta_logit, is_attacking_move, style_tag, sector).
        """
        prof = self.style_profile
        pers = self.persona
        us, them = board.turn, not board.turn
        mover = board.piece_at(move.from_square)
        victim = board.piece_at(move.to_square)
        if not mover:
            return 0.0, False, "", ""

        delta = 0.0
        is_atk = False
        tags: list[str] = []
        sector = self._classify_move_sector(board, move)

        f1, r1 = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        f2, r2 = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        adv = (r2 - r1) if us == chess.WHITE else (r1 - r2)
        in_check = board.is_check()

        b_next = board.copy(stack=False)
        b_next.push(move)

        # Cam xuc trong van anh huong truc tiep den phong cach:
        conf_boost = _clamp((self._confidence - 50.0) / 50.0, -0.5, 1.0)
        tilt_push = _clamp((self._tilt - 20.0) / 60.0, 0.0, 1.0)
        eff_atk = pers.attack_bias + 0.14 * conf_boost + 0.18 * tilt_push
        eff_sol = pers.solid_bias - 0.16 * tilt_push

        # 1. Nhap thanh / An toan Vua (Solid uu tien som; Attacker linh hoat nhap thanh doi ben hoac tan cong ngay)
        if board.is_castling(move):
            is_q_castle = (f2 == 2)
            c_bonus = prof.castling_urgency * (0.8 + 0.7 * max(0.0, eff_sol))
            if is_q_castle and eff_atk >= 0.35:
                c_bonus += 0.24
                tags.append("Nhập thành dài tấn công")
                is_atk = True
            delta += c_bonus

        # 2. Chieu Vua / Gay ap luc
        if b_next.is_check() and ep_loss <= 0.11:
            delta += 0.18 + 0.34 * max(-0.2, eff_atk)
            is_atk = True
            if eff_atk >= 0.42:
                tags.append("Gây áp lực chiếu")

        # 3. Thi quan chu dong (Sound Sac + gan dung phong cach Attacker/Tactician)
        if is_sound_sac:
            sac_b = 0.28 + 0.45 * max(0.0, prof.sacrifice_affinity) + 0.22 * max(0.0, eff_atk)
            if eff_sol >= 0.30:
                sac_b *= 0.45
            delta += sac_b
            is_atk = True
            tags.append("Thí quân chủ động")

        # 4. Ap sat vung Vua dich (Ringing / King Hunt)
        ek_sq = b_next.king(them)
        if ek_sq is not None and mover.piece_type != chess.KING and ep_loss <= 0.11:
            ek_f, ek_r = chess.square_file(ek_sq), chess.square_rank(ek_sq)
            d_before = max(abs(f1 - ek_f), abs(r1 - ek_r))
            d_after = max(abs(f2 - ek_f), abs(r2 - ek_r))
            if d_after <= 2 and d_after < d_before:
                delta += 0.24 * max(-0.15, eff_atk)
                is_atk = True
                if eff_atk >= 0.40 and not tags:
                    tags.append("Áp sát Vua")
            elif d_after <= 3 and d_after < d_before and eff_atk >= 0.35:
                delta += 0.12 * eff_atk
                is_atk = True

        # 5. Day tot canh (Pawn Storm / Flank Attack)
        if mover.piece_type == chess.PAWN and adv > 0 and f2 in (0, 1, 6, 7) and board.fullmove_number >= 5 and ep_loss <= 0.10:
            flank_b = 0.22 * pers.flank_storm_bias + 0.14 * max(0.0, eff_atk)
            delta += flank_b
            if flank_b >= 0.14 and ((r2 >= 3 and us == chess.WHITE) or (r2 <= 4 and us == chess.BLACK)):
                is_atk = True
                if not tags and pers.flank_storm_bias >= 0.22:
                    tags.append("Bão tốt cánh")

        # 6. Trung tam & Phat trien quan (Solid uu tien kiem soat an toan)
        if board.fullmove_number <= 14 and mover.piece_type in (chess.KNIGHT, chess.BISHOP) and adv > 0:
            if eff_sol > 0.15:
                delta += 0.16 * eff_sol
        if mover.piece_type == chess.PAWN and f2 in (3, 4) and r2 in (3, 4) and eff_sol > 0.15 and ep_loss <= 0.08:
            delta += 0.12 * eff_sol

        # 7. Thien huong dung quan: Ma vs Tuong (Piece Preference!)
        if mover.piece_type == chess.KNIGHT and not victim:
            delta += 0.22 * pers.piece_pref
            if pers.piece_pref >= 0.18 and ((us == chess.WHITE and r2 in (4, 5)) or (us == chess.BLACK and r2 in (2, 3))) and f2 in (2, 3, 4, 5):
                delta += 0.14 * pers.piece_pref
                if not tags:
                    tags.append("Outpost Mã")
        elif mover.piece_type == chess.BISHOP and not victim:
            delta += -0.22 * pers.piece_pref

        # 8. Xu ly doi Hau / doi quan (Complexity Seeking vs Solid Simplification!)
        if mover.piece_type == chess.QUEEN and victim and victim.piece_type == chess.QUEEN:
            if best_sf_ev >= 1.8 and ep_loss <= 0.07:
                delta += max(0.18, prof.trade_ahead + 0.18 * max(0.0, eff_sol))
                if not tags:
                    tags.append("Đơn giản hóa thắng")
            elif -1.3 <= best_sf_ev <= 1.3:
                delta += pers.trade_bias * 1.15 - 0.18 * pers.complexity_seeking
                if pers.trade_bias <= -0.18 and not tags:
                    tags.append("Tránh đổi Hậu")
        elif victim and mover.piece_type == victim.piece_type:
            if best_sf_ev >= 2.2 and ep_loss <= 0.07:
                delta += prof.trade_ahead * 0.72
            elif -1.2 <= best_sf_ev <= 1.2:
                delta += (pers.trade_bias - 0.12 * pers.complexity_seeking) * 0.55

        # 9. Lui quan thu dong vs Tien quan chu dong
        if adv < 0 and (not victim) and (not b_next.is_check()) and (not in_check):
            if eff_atk > 0.25:
                delta -= 0.18 * eff_atk
            elif eff_sol > 0.20:
                delta += 0.12 * eff_sol

        # 10. Mach ke hoach (Plan Momentum): duy tri y do 2-4 nuoc lien tiep nhu nguoi that!
        if self._plan_ttl > 0 and self._current_plan_sector and (not in_check) and board.fullmove_number >= 7:
            if sector == self._current_plan_sector:
                delta += 0.24
                if not tags:
                    tags.append(self._plan_label_vi(sector))
            elif sector == "CENTER" and self._current_plan_sector in ("KINGSIDE", "QUEENSIDE"):
                delta += 0.06
            else:
                delta -= 0.08
            if mover.piece_type == self._last_moved_pt and mover.piece_type not in (chess.KING, chess.PAWN):
                delta += 0.08

        # 11. Giu phuc tap / tranh hoa som neu Complexity Seeking > 0
        if victim and -0.8 <= best_sf_ev <= 0.8 and pers.complexity_seeking >= 0.22:
            if mover.piece_type != victim.piece_type:
                delta += 0.06 * pers.complexity_seeking

        return _clamp(delta, -1.15, 1.15), is_atk, (tags[0] if tags else ""), sector

    @staticmethod
    def _compute_board_complexity(
        board: chess.Board,
        p_raw: np.ndarray | None = None,
        best_sf_ev: float = 0.0,
        sec_sf_ev: float = -0.30,
    ) -> tuple[float, str]:
        """Tinh he so do phuc tap the co (0.62 -> 2.20) tu branching, an/chieu, bi chieu & do phan van Top-2."""
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None

        n_caps = 0
        n_checks = 0
        n_recaps = 0
        for lm in board.legal_moves:
            if board.is_capture(lm):
                n_caps += 1
                if last_m and lm.to_square == last_m.to_square:
                    n_recaps += 1
            if board.gives_check(lm):
                n_checks += 1

        in_check = board.is_check()
        branch_f = _clamp(n_legal / 34.0, 0.15, 1.25)
        tact_f = _clamp((n_caps * 0.14 + n_checks * 0.18), 0.0, 0.85)

        p_gap = 1.0
        if p_raw is not None and len(p_raw) >= 2:
            sp = np.sort(p_raw)[::-1]
            p_gap = float(sp[0] - sp[1])
        ambig_maia = _clamp((0.26 - p_gap) / 0.26, 0.0, 1.0) * 0.42 if p_gap < 0.26 else 0.0

        ev_gap = abs(float(best_sf_ev) - float(sec_sf_ev))
        ambig_sf = 0.28 if (abs(best_sf_ev) < 4.5 and ev_gap <= 0.38 and n_legal >= 4) else 0.0

        comp = 0.72 + 0.34 * branch_f + 0.45 * tact_f + ambig_maia + ambig_sf
        reason = "Suy nghĩ"

        if in_check:
            if n_legal >= 3:
                comp += 0.42
                reason = "Gỡ chiếu phức tạp"
            elif n_legal == 2:
                comp += 0.12
                reason = "Gỡ chiếu"
        elif n_recaps >= 2:
            comp += 0.25
            reason = "Tính ăn lại"
        elif ambig_maia >= 0.26 and ambig_sf > 0.0:
            reason = "Cân nhắc 2 hướng"
        elif tact_f >= 0.48:
            reason = "Tính chiến thuật"

        if n_occ >= 28 and board.fullmove_number <= 6:
            comp *= 0.72
        elif n_occ <= 10:
            comp *= 1.14

        return _clamp(comp, 0.62, 2.20), reason

    def _estimate_cognitive_pacing(
        self, board: chess.Board, chosen_move: chess.Move,
        entropy: float, top1_prob: float, secs_left: float,
        match_total_secs: float, inc_secs: float = 0.0,
        is_book_bias: bool = False, opp_move_prob: float | None = None,
        opp_think_s: float | None = None, score_swing: float = 0.0,
        opp_blundered: bool = False, my_eval: float = 0.0, my_mate: int | None = None,
        p_raw: np.ndarray | None = None, best_sf_ev: float = 0.0, sec_sf_ev: float = -0.30,
        is_attacking_move: bool = False,
    ) -> tuple[float, str, str, bool, str, bool, float]:
        p = self.persona
        prof = self.style_profile
        mv_num = board.fullmove_number
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))
        recap_opts = sum(1 for lm in board.legal_moves if last_m and lm.to_square == last_m.to_square and board.is_capture(lm)) if last_m else 0
        is_castle = bool(board.is_castling(chosen_move))

        est_tc_total = max(30.0, float(match_total_secs)) + 40.0 * max(0.0, float(inc_secs))
        is_bullet = (est_tc_total < 120.0)
        is_rapid = (est_tc_total >= 480.0)

        if opp_think_s is not None and 0.15 <= opp_think_s <= 60.0:
            self._opp_tempo_ema = 0.65 * self._opp_tempo_ema + 0.35 * opp_think_s
        entrainment_mult = 1.0
        if self._opp_tempo_ema < 1.35:
            entrainment_mult = self._rng.uniform(0.86, 0.95)
        elif self._opp_tempo_ema > 6.5:
            entrainment_mult = self._rng.uniform(1.05, 1.18)

        wakeup_s = 0.0
        if opp_think_s is not None and opp_think_s >= 12.0 and (opp_move_prob is None or opp_move_prob < 0.38):
            wakeup_s = self._rng.uniform(0.28, 0.85)

        s_left = max(0.5, float(secs_left))
        t_tot = max(30.0, float(match_total_secs))
        eff_secs = s_left + inc_secs * 6.0
        n_rem = max(7.0, min(38.0, (44.0 - mv_num) if n_occ > 10 else (5.5 + n_occ * 1.4)))
        budget = (s_left + n_rem * inc_secs) / n_rem

        pressure_mult = 0.10 + 0.90 / (1.0 + math.exp(-(eff_secs - 18.0) / 8.0))
        ratio_mult = _clamp((s_left / t_tot) ** 0.25, 0.45, 1.12)
        tc_scale = _clamp(budget / 4.2, 0.22, 2.50) * (0.45 + 0.55 * pressure_mult) * ratio_mult

        comp_mult, comp_reason = self._compute_board_complexity(board, p_raw, best_sf_ev, sec_sf_ev)

        # Attack vs Defense Tempo Coupling (Personal Style):
        # Dang tan cong/nam the chu dong -> danh nhanh va dut khoat hon; dang bi ep/phong thu -> cham lai tinh ky
        is_attack_state = is_attacking_move or (my_eval >= 0.90 and not board.is_check())
        is_defense_state = board.is_check() or (my_eval <= -0.90)
        if is_attack_state and not is_defense_state:
            style_tempo_mult = prof.attack_tempo_mult
        elif is_defense_state:
            style_tempo_mult = prof.defense_tempo_mult
        else:
            style_tempo_mult = 1.0

        is_surprise = bool(opp_move_prob is not None and opp_move_prob < 0.08 and mv_num >= 4)
        is_ponder_hit = bool(opp_move_prob is not None and opp_move_prob >= 0.42 and (opp_think_s is not None and opp_think_s >= 3.8))
        is_eval_shock = (score_swing >= 0.16 and mv_num >= 4)
        is_double_take = False
        is_fast_reflex = False
        mouse_urgency = 1.12
        factors = []

        is_out_of_book_cliff = False
        if mv_num <= 9 and (is_book_bias or mv_num <= 2):
            self._was_in_opening_flow = True
        elif self._was_in_opening_flow and (not self._did_out_of_book_pause) and (4 <= mv_num <= 12) and (not is_book_bias) and (not is_recap) and (not is_castle):
            self._was_in_opening_flow = False
            self._did_out_of_book_pause = True
            if eff_secs >= 25.0 and n_legal >= 6 and (not is_bullet):
                is_out_of_book_cliff = True

        is_opening_phase = (mv_num <= 6 and not board.is_check() and not opp_blundered)
        is_opening_book_fast = (mv_num <= 9 and is_book_bias and not is_surprise and not opp_blundered)
        is_mate_in_1 = (my_mate is not None and my_mate == 1)
        is_obvious_recap = (is_recap and recap_opts <= 1 and top1_prob >= 0.55 and not is_surprise and not opp_blundered)
        is_obvious_castle = (is_castle and mv_num <= 10 and not is_surprise and not opp_blundered and not board.is_check())
        is_obvious_top1 = (top1_prob >= 0.86 and entropy < 0.36 and not is_surprise and not opp_blundered)

        if opp_blundered and n_legal > 1 and eff_secs >= 15.0 and not is_mate_in_1:
            shock_mean = 1.75 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(shock_mean, 0.30), 0.95, 3.80)
            tag = "Kiểm tra bẫy"
            is_double_take = True
            mouse_urgency = 1.08
            factors.append("DoubleCheck")
        elif eff_secs < 7.0:
            mean_s = _clamp(0.15 + 0.042 * eff_secs, 0.15, 0.48) * (0.85 + 0.26 * p.speed_factor)
            raw_s = self._sample_exgauss(mean_s, sd_frac=0.22, tail_frac=0.22)
            if board.is_check() and n_legal >= 2 and self._rng.random() < 0.30:
                raw_s += self._rng.uniform(0.16, 0.42)
                factors.append("CheckScramble")
            tag = "Cạn giờ"
            is_fast_reflex = True
            mouse_urgency = 1.78
        elif n_legal == 1:
            base_forced = 0.26 if is_bullet else (0.44 if not is_rapid else 0.62)
            raw_s = self._sample_exgauss(base_forced * max(0.72, p.speed_factor) * entrainment_mult, sd_frac=0.24, tail_frac=0.24)
            tag = "Bắt buộc"
            is_fast_reflex = is_bullet
            mouse_urgency = 1.55 if is_bullet else 1.28
            factors.append("ForcedFast")
        elif is_mate_in_1:
            base_m1 = 0.34 if is_bullet else (0.55 if not is_rapid else 0.78)
            raw_s = self._sample_exgauss(base_m1 * max(0.75, p.speed_factor), sd_frac=0.24, tail_frac=0.24)
            tag = "Chiếu hết ngay"
            is_fast_reflex = is_bullet
            mouse_urgency = 1.48
            factors.append("Mate1Snap")
        elif is_opening_phase or is_opening_book_fast:
            if is_bullet:
                base_open = 0.36 if mv_num <= 2 else 0.48
            elif is_rapid:
                base_open = (1.05 if mv_num <= 2 else 1.55) * (0.86 if is_book_bias else 1.0)
            else:
                base_open = (0.72 if mv_num <= 2 else 1.05) * (0.86 if is_book_bias else 1.0)
            if is_surprise:
                base_open *= self._rng.uniform(1.35, 1.85)
            elif is_ponder_hit:
                base_open *= 0.80
                factors.append("PonderHit")
            base_open *= (0.72 + 0.28 * comp_mult) * max(0.60, tc_scale ** 0.30) * p.speed_factor * entrainment_mult
            raw_s = self._sample_lognorm(base_open, 0.32)
            tag = "Sách tủ" if is_book_bias else "Khai cuộc"
            is_fast_reflex = is_bullet
            mouse_urgency = 1.32 if is_bullet else 1.12
            factors.append("OpeningFlow")
        elif is_obvious_recap or is_obvious_castle or is_obvious_top1:
            if is_bullet:
                base_obv = 0.34 if is_obvious_recap else 0.42
            elif is_rapid:
                base_obv = 0.85 if is_obvious_recap else (1.05 if is_obvious_castle else 1.25)
            else:
                base_obv = 0.58 if is_obvious_recap else (0.74 if is_obvious_castle else 0.88)
            base_obv *= max(0.55, tc_scale ** 0.40) * p.speed_factor * entrainment_mult
            if is_ponder_hit:
                base_obv *= 0.78
                factors.append("PonderHit")
            raw_s = self._sample_exgauss(base_obv, sd_frac=0.25, tail_frac=0.26)
            tag = "Ăn lại nhanh" if is_obvious_recap else ("Nhập thành" if is_obvious_castle else "Nước hiển nhiên")
            is_fast_reflex = is_bullet or (is_obvious_recap and s_left < 25.0)
            mouse_urgency = 1.35 if is_obvious_recap else 1.18
            factors.append("ObviousReflex")
        elif is_out_of_book_cliff:
            cliff_mean = (2.15 if not is_rapid else 3.20) * p.speed_factor * max(0.65, tc_scale ** 0.65)
            raw_s = _clamp(self._sample_lognorm(cliff_mean, 0.34), 1.25, 6.20 if not is_rapid else 9.50)
            tag = "Rời sách · Đọc thế"
            mouse_urgency = 1.05
            factors.append("OutOfBookCliff")
        elif self._plan_chain_left > 0 and (not board.is_check()) and (not is_surprise) and (not is_eval_shock) and comp_mult < 1.35:
            self._plan_chain_left -= 1
            chain_base = 0.48 if is_bullet else (0.85 if not is_rapid else 1.25)
            raw_s = self._sample_exgauss(chain_base * max(0.50, tc_scale ** 0.50) * p.speed_factor * entrainment_mult * style_tempo_mult)
            tag = "Theo kế hoạch"
            is_fast_reflex = is_bullet
            mouse_urgency = 1.24 if style_tempo_mult < 0.95 else 1.16
            factors.append("PlanChain")
        else:
            phase_curve = 0.78 + 1.05 * math.exp(-((mv_num - p.peak_move) ** 2) / (2.0 * (p.peak_width ** 2)))
            ent_mult = _clamp(0.56 + 0.52 * entropy, 0.58, 2.15)
            fatigue_mult = 1.0 + min(0.22, p.fatigue_rate * max(0, mv_num - 18))
            ctx_mult = style_tempo_mult
            tag = "Nhịp tấn công" if style_tempo_mult < 0.92 else ("Tính phòng thủ" if style_tempo_mult > 1.12 else comp_reason)

            if is_surprise:
                ctx_mult *= self._rng.uniform(1.25, 1.68)
                tag = "Kiểm tra bẫy"
                factors.append("Surprise")
            elif is_eval_shock:
                ctx_mult *= self._rng.uniform(1.18, 1.48)
                tag = "Đánh giá lại"
                factors.append("EvalShock")
            elif is_ponder_hit:
                ctx_mult *= self._rng.uniform(0.65, 0.82)
                tag = "Đã tính trước"
                mouse_urgency = 1.24
                factors.append("PonderHit")

            if self._tilt >= 45.0:
                if is_eval_shock:
                    ctx_mult *= self._rng.uniform(1.15, 1.34)
                    factors.append("TiltShock")
                else:
                    ctx_mult *= self._rng.uniform(0.78, 0.90)
                    mouse_urgency = max(mouse_urgency, 1.22)
                    factors.append("TiltRush")
            elif style_tempo_mult < 0.92:
                mouse_urgency = max(mouse_urgency, 1.24)
                factors.append("AttackFlow")
            elif style_tempo_mult > 1.12:
                factors.append("DefenseCalc")

            tier_base = 0.78 if is_bullet else (1.42 if not is_rapid else 2.25)
            mean_s2 = tier_base * phase_curve * (0.55 * ent_mult + 0.55 * comp_mult) * tc_scale * p.speed_factor * fatigue_mult * ctx_mult * entrainment_mult
            raw_s = self._sample_lognorm(mean_s2, p.sigma_s2)

            tank_gate = (comp_mult >= 1.18 or entropy >= 1.15)
            tank_p = p.tank_prob * (0.45 if is_bullet else 0.72)
            if tank_gate and eff_secs >= 35.0 and (not is_ponder_hit) and self._rng.random() < tank_p:
                raw_s *= self._rng.uniform(1.55, 2.55)
                self._plan_chain_left = self._rng.randint(1, 3)
                tag = f"Nghĩ sâu · {comp_reason}"
                mouse_urgency = 1.02
                factors.append("DeepTank")

        if eff_secs >= 12.0 and not is_fast_reflex:
            geo_s = self._move_geometry_cost(board, chosen_move)
            if geo_s > 0.0:
                raw_s += geo_s
                factors.append("ScanGeo")
            if board.is_check() and n_legal >= 2 and not is_double_take:
                raw_s += self._rng.uniform(0.22, 0.58)
                factors.append("CheckVerify")
            if (my_eval >= 6.5 or (my_mate is not None and 1 <= my_mate <= 2)) and n_occ <= 10 and self._rng.random() < 0.40:
                raw_s += self._rng.uniform(0.40, 1.05)
                factors.append("AntiStalemateCheck")
            if wakeup_s > 0.0:
                raw_s += wakeup_s
                factors.append(f"WakeUp+{wakeup_s:.1f}s")
        elif is_fast_reflex and wakeup_s > 0.0 and mv_num > 4:
            w_lite = wakeup_s * 0.25
            raw_s += w_lite
            factors.append(f"WakeLite+{w_lite:.1f}s")

        if entrainment_mult < 0.96:
            factors.append("TempoFast")
        elif entrainment_mult > 1.04:
            factors.append("TempoCalm")

        ar_eff = 0.04 if is_fast_reflex else p.ar_momentum
        if eff_secs < 10.0 or is_fast_reflex:
            lo_soft = (0.16 if is_bullet else 0.34) + self._rng.uniform(0.0, 0.08)
        elif is_rapid:
            lo_soft = 0.72 + self._rng.uniform(0.0, 0.18)
        else:
            lo_soft = 0.45 + self._rng.uniform(0.0, 0.14)
        hi_soft = min(16.0 if not is_rapid else 24.0, max(1.0, s_left * 0.14 + inc_secs * 0.8))
        blended = ar_eff * self._prev_think_s + (1.0 - ar_eff) * raw_s
        s = _soft_bound(blended, lo_soft, hi_soft)
        self._prev_think_s = s
        breakdown = "+".join(factors[:4]) if factors else "NaturalFlow"
        return s, f"{tag} {s:.1f}s", f"{s:.1f}s", is_double_take, breakdown, is_fast_reflex, mouse_urgency

    def choose_move(
        self, board: chess.Board, maia_logits: dict, maia_ev_white: float | None = None,
        elo: int = 2050, secs_left: float = 180.0, match_total_secs: float = 180.0,
        book_ucis: list = None, top_p: float = 0.94,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None,
        sf_eval_map: dict = None, opp_ep_loss: float = 0.0, opp_move_sym: str = "",
        sf_primary_ucis: set[str] | None = None,
        opening_weight_fn=None,
        shiro_agency_enabled: bool = True,
        shiro_flavor: str = "NONE",
        shiro_flavor_from_chat: bool = False,
        chat_tempo_intent: str = "NONE",
        is_sweet_trap: bool = False,
        has_hesitate: bool = False,
        unified_modulation: dict | None = None,
        seen_fen_counts: dict[str, int] | None = None,
        **kwargs,
    ) -> HumanDecision | None:
        """
        Che do PERSONAL:
          1. Uu tien Personal PGN Book -> Polyglot .bin -> Bo khai cuoc chu dao (Evans/Jobava & Najdorf/Benko)
             co tu can bang theo memory.db + 22% xac suat tha cho Maia3-79M tu bien hoa cho het mui bot.
          2. Trung cuoc / Tan cuoc: Maia3-79M lam goc + KL-bounded Personal Style Bias + Expected-Points guardrail.
        """
        legal = list(board.legal_moves)
        if not legal:
            return None
        sf_eval_map = sf_eval_map or {}
        primary_set = set(sf_primary_ucis) if sf_primary_ucis is not None else set(sf_eval_map.keys())
        prof = self.style_profile

        my_score = self._expected_score_from_ev(maia_ev_white, board.turn)
        pos_key = f"{board.board_fen()}_{int(board.turn)}"
        score_swing = 0.0
        if pos_key != self._last_pos_key:
            score_swing = abs(my_score - self._prev_my_score)
            self._prev_my_score = my_score
            self._last_pos_key = pos_key
            if elo >= 1400 and board.fullmove_number >= 16 and my_score < self.persona.resign_threshold and not board.is_check():
                self._lost_streak += 1
            else:
                self._lost_streak = 0

        opp_blundered = (opp_ep_loss >= 0.085) or (opp_move_sym in ("??", "?", "✖"))
        # Sync SoulEngine (0..10) & internal mirrors (0..100)
        self.soul.on_move_feedback(
            bot_ep_loss=self._last_bot_ep_loss if self._last_bot_blundered else 0.0,
            opp_blundered=opp_blundered,
            score_swing=score_swing,
            my_score=my_score,
        )
        self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
        self._confidence = _clamp(self.soul.confidence * 10.0, 0.0, 100.0)

        # Look up mistake memory (Ebbinghaus retention) and phase feedback
        phase_now = detect_cognitive_phase(board, secs_left)
        mem_item, mem_retention = self._lookup_mistake_memory(board)

        # [24-NEURON HYBRID LIQUID-SPIKING MICRO-CIRCUIT] Step ODE + LIF with real dt_seconds
        neural_ro: dict | None = None
        if self.neural is not None and build_sensory_vector is not None:
            now_turn_ts = time.time()
            dt_turn = max(0.1, float(opp_think_s) if (opp_think_s is not None and opp_think_s > 0) else (now_turn_ts - self._neural_last_turn_ts))
            self._neural_last_turn_ts = now_turn_ts
            delta_ev_now = (my_score - 0.5) * 4.0
            opp_tempo_sc = _clamp((3.0 - float(opp_think_s or 3.0)) / 3.0, -1.0, 1.0)
            boredom_sc = 0.85 if (board.fullmove_number <= 16 and any(is_queen_trade_move(board, m) for m in legal)) else 0.0
            sens_vec = build_sensory_vector(
                delta_eval=delta_ev_now,
                secs_left=float(secs_left),
                memory_hit_retention=float(mem_retention),
                sweet_trap_score=1.0 if is_sweet_trap else 0.0,
                reward_pulse=self._neural_reward_pulse,
                provoke_pulse=max(self._neural_provoke_pulse, 0.75 if self._last_bot_blundered else 0.0),
                boredom_score=boredom_sc,
                opp_tempo_score=opp_tempo_sc,
            )
            self._neural_reward_pulse *= 0.25
            self._neural_provoke_pulse *= 0.25
            neural_ro = self.neural.step(sens_vec, dt_seconds=dt_turn, clamp_dt=True, now_ts=now_turn_ts)
            self._last_neural_readout = neural_ro
            # Smooth coupling from LTC neurochemicals back to Soul mirrors
            self.soul.confidence = _clamp(0.70 * self.soul.confidence + 0.30 * (neural_ro["dopamine"] * 10.0), 0.0, 10.0)
            self.soul.tilt = _clamp(0.78 * self.soul.tilt + 0.22 * (neural_ro["cortisol"] * 10.0), 0.0, 10.0)
            if neural_ro["yandere_spike"]:
                self.soul.tilt = _clamp(max(self.soul.tilt, 7.6), 0.0, 10.0)
        phase_caution = self._lookup_phase_caution(phase_now)
        tempted_bad_mv: chess.Move | None = None
        mem_fix_uci = ""
        mem_motif_tag = ""
        mem_hit_count = 0
        mem_stability = 6.0
        if mem_item is not None and mem_retention >= 0.18:
            try:
                _bm_cand = chess.Move.from_uci(str(mem_item.get("bad_move", "")))
                if _bm_cand in board.legal_moves:
                    tempted_bad_mv = _bm_cand
            except Exception:
                tempted_bad_mv = None
            mem_fix_uci = str(mem_item.get("human_fix_move", "") or "")
            mem_motif_tag = str(mem_item.get("motif_tag", "") or "")
            mem_hit_count = int(mem_item.get("hit_count", 1) or 1)
            mem_stability = float(mem_item.get("stability", 6.0) or 6.0)

        opp_weak_profile = None
        if callable(self._opponent_weakness_provider):
            try:
                opp_weak_profile = self._opponent_weakness_provider()
            except Exception:
                opp_weak_profile = None
        gambit_weights_map = None
        if callable(self._gambit_weight_provider):
            try:
                gambit_weights_map = self._gambit_weight_provider()
            except Exception:
                gambit_weights_map = None

        emo_lbl = self.soul.mood_label_vi(self.persona.mood_label)
        if len(legal) == 1:
            s, pl, st, dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
                board, legal[0], 0.0, 1.0, secs_left, match_total_secs, inc_secs,
                False, opp_move_prob, opp_think_s, score_swing, opp_blundered,
            )
            return HumanDecision(
                legal[0], 1.0, 0.0, s, f"{self.persona.label_vi} • {pl}", st,
                self.persona.label_vi, emotion_label=emo_lbl, delay_breakdown=brk,
                is_fast_reflex=fast_ref, mouse_urgency=m_urg,
                plan_label=self._plan_label_vi(self._current_plan_sector),
            )

        if not maia_logits:
            return None

        best_sf_ev = max((v[0] for v in sf_eval_map.values()), default=0.0)
        best_sf_mate = next(
            (v[1] for v in sorted(sf_eval_map.values(), key=lambda x: (999.0 if (x[1] is not None and x[1] > 0) else (-999.0 if (x[1] is not None and x[1] < 0) else x[0])), reverse=True)),
            None,
        ) if sf_eval_map else None
        sec_sf_vals = sorted(
            sf_eval_map.values(),
            key=lambda x: (999.0 if (x[1] is not None and x[1] > 0) else (-999.0 if (x[1] is not None and x[1] < 0) else x[0])),
            reverse=True,
        )
        sec_sf_ev, _ = sec_sf_vals[1] if len(sec_sf_vals) > 1 else (best_sf_ev - 0.22, None)
        worst_sf_ev = min((v[0] for v in sf_eval_map.values()), default=0.0) if sf_eval_map else 0.0
        has_sf_map = bool(sf_eval_map)
        ep_best_sf = _expected_points(best_sf_ev, best_sf_mate)

        b_key = board.board_fen() + (" w" if board.turn == chess.WHITE else " b")
        legal_map = {m.uci(): m for m in legal}

        # 1. Khai cuoc GAMBIT_BOOK (<= nuoc 10) — trung thanh tuyet doi bo 4 the tu (chi doi vi nhe khi thua lien tiep + bi phat o mistake_memory)
        if board.fullmove_number <= 10 and not opp_blundered and not board.is_check():
            src_entries: list[tuple[str, float]] = []
            src_tag = ""
            is_gambit_line = False
            gambit_line_lbl = ""
            is_salty_pivot = False
            src_adherence = 0.94 if board.fullmove_number <= 6 else 0.86

            # Kiem tra xem the khai cuoc nay co dang bi mistake_memory phat nang hay khong
            mem_row_op, mem_ret_op = self._lookup_mistake_memory(board)
            has_op_mem_pen = bool(
                mem_row_op
                and str(mem_row_op.get("phase", "")) == "opening"
                and mem_ret_op >= 0.35
            )
            op_bad_move = str(mem_row_op.get("bad_move", "")) if has_op_mem_pen else ""
            gambit_hits = [(u, w, lbl) for u, w, lbl in GAMBIT_BOOK.get(b_key, [])]
            if gambit_hits:
                is_gambit_line = True
                gambit_line_lbl = gambit_hits[0][2]
                # Khi Yandere (tilt >= 7) trong King's Gambit -> day manh bien Muzio thi Ma!
                if self.soul.tilt >= 7.0:
                    gambit_hits = [
                        (u, w * (2.4 if "Muzio" in lbl else 1.0), lbl)
                        for u, w, lbl in gambit_hits
                    ]

            best_op_mem_mult = min(
                (float(opening_weight_fn(b_key, u_b)) for u_b, _w_b, _l_b in gambit_hits),
                default=1.0,
            ) if (opening_weight_fn and gambit_hits) else 1.0
            g_branch_key = infer_gambit_branch_key(gambit_line_lbl)
            g_branch_info = get_effective_gambit_weight(gambit_weights_map, g_branch_key, self._current_game_id)
            if gambit_hits and g_branch_info.get("weightMult", 1.0) != 1.0:
                gw_mult = float(g_branch_info["weightMult"])
                gambit_hits = [(u, w * gw_mult, lbl) for u, w, lbl in gambit_hits]
                best_op_mem_mult = min(best_op_mem_mult, gw_mult)
            gambit_pout_pivot = bool(
                g_branch_info.get("isPouting")
                and 3 <= board.fullmove_number <= 5
                and int(g_branch_info.get("consecutiveHeavyLosses", 0)) >= GAMBIT_POUT_LOSS_THRESHOLD
            )
            cur_loss_streak = max(self._lost_streak, max(0, -self.soul.win_streak))
            pivot_cands = GAMBIT_PIVOT_BOOK.get(b_key, [])
            if (
                pivot_cands
                and (
                    gambit_pout_pivot
                    or should_salty_pivot_opening(
                        fullmove_number=board.fullmove_number,
                        loss_streak=cur_loss_streak,
                        has_opening_memory_penalty=has_op_mem_pen,
                        opening_weight_mult=best_op_mem_mult,
                        already_pivoted=self._did_opening_pivot_this_game,
                        fatigue=self.soul.fatigue,
                    )
                )
            ):
                safe_pivots = [(u_p, lbl_p) for u_p, lbl_p in pivot_cands if u_p != op_bad_move and u_p in legal_map]
                if safe_pivots:
                    src_entries = [(u_p, 1.0) for u_p, _lbl_p in safe_pivots]
                    src_tag = safe_pivots[0][1]
                    is_salty_pivot = True
                    src_adherence = 1.0

            if not is_salty_pivot:
                if prof.pgn_book and b_key in prof.pgn_book:
                    merged_map: dict[str, float] = {u: float(w) for u, w in prof.pgn_book[b_key]}
                    for ug, wg, _lg in gambit_hits:
                        merged_map[ug] = merged_map.get(ug, 0.0) + float(wg) * 0.85
                    src_entries = sorted(merged_map.items(), key=lambda x: x[1], reverse=True)
                    src_tag = f"PGN+{gambit_line_lbl}" if gambit_line_lbl else "PGN Cá nhân"
                    src_adherence = 0.88
                elif (poly_e := lookup_polyglot_book_moves(board)):
                    merged_map = {u: float(w) for u, w in poly_e}
                    for ug, wg, _lg in gambit_hits:
                        merged_map[ug] = merged_map.get(ug, 0.0) + float(wg) * 0.90
                    src_entries = sorted(merged_map.items(), key=lambda x: x[1], reverse=True)
                    src_tag = f".bin+{gambit_line_lbl}" if gambit_line_lbl else "Sách .bin"
                    src_adherence = 0.88
                elif gambit_hits:
                    src_entries = [(u, w) for u, w, _l in gambit_hits]
                    src_tag = gambit_line_lbl or "Gambit"
                    # Luon mo 1.e4 khi cam Trang + trung thanh bo tu
                    src_adherence = 1.0 if (board.fullmove_number == 1 and board.turn == chess.WHITE) else (0.94 if board.fullmove_number <= 6 else 0.86)
                elif prof.db_book and b_key in prof.db_book:
                    src_entries = [(u, max(1.0, pl)) for u, pl, _wr in prof.db_book[b_key] if pl >= 2]
                    src_tag = "Quen tay DB"
                    src_adherence = 0.66

            # Thong ke tan suat da choi tai the co nay (chi ap dung cho bien trung lap, khong pha gu co dinh)
            db_play_map = {u: (float(pl), float(wr)) for u, pl, wr in prof.db_book.get(b_key, [])} if prof.db_book else {}
            tot_db_plays = sum(v[0] for v in db_play_map.values())

            if src_entries and self._rng.random() < src_adherence:
                valid_bk = []
                for u_b, w_b in src_entries:
                    mv_b = legal_map.get(u_b)
                    if mv_b is None:
                        continue
                    if u_b in sf_eval_map:
                        ev_b, mate_b = sf_eval_map[u_b]
                        if (mate_b is not None and mate_b < 0) or (_expected_points(ev_b, mate_b) < ep_best_sf - 0.125):
                            continue
                    mem_mult = float(opening_weight_fn(b_key, u_b)) if opening_weight_fn else 1.0
                    valid_bk.append((mv_b, max(0.05, float(w_b) * mem_mult)))
                if valid_bk:
                    w_tot = sum(w for _, w in valid_bk) or 1.0
                    chosen_move = self._rng.choices([m for m, _ in valid_bk], weights=[w / w_tot for _, w in valid_bk], k=1)[0]
                    ch_my_ev, ch_my_mate = sf_eval_map.get(chosen_move.uci(), (best_sf_ev, None))
                    self._total_moves += 1
                    self._top1_streak = 0
                    think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
                        board, chosen_move, 0.42, 0.75, secs_left, match_total_secs,
                        inc_secs=inc_secs, is_book_bias=True, opp_move_prob=opp_move_prob,
                        opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=False,
                        my_eval=ch_my_ev, my_mate=ch_my_mate, best_sf_ev=best_sf_ev, sec_sf_ev=sec_sf_ev,
                    )
                    gambit_bark, gambit_typing = ("", 0.0)
                    if is_salty_pivot:
                        self._did_opening_pivot_this_game = True
                        self._opening_bark_done = True
                        gambit_bark, gambit_typing = self.soul.pick_bark(
                            "gambit_pivot", secs_left=secs_left, game_index=self._current_game_id, force=True
                        )
                    elif is_gambit_line and not self._opening_bark_done and board.fullmove_number >= 2:
                        self._opening_bark_done = True
                        gambit_bark, gambit_typing = self.soul.pick_bark(
                            "gambit_offer", secs_left=secs_left, game_index=self._current_game_id
                        )
                    return HumanDecision(
                        move=chosen_move,
                        chosen_prob=float(maia_logits.get(chosen_move.uci(), 0.5)),
                        entropy=0.42,
                        think_secs=think_s,
                        pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
                        stime_label=stime_lbl,
                        persona_name=self.persona.label_vi,
                        should_resign=False,
                        can_accept_draw=False,
                        is_book_bias=True,
                        style_tag=src_tag,
                        emotion_label=self.soul.mood_label_vi(emo_lbl, is_gambit_hunt=is_gambit_line, is_after_blunder=self._last_bot_blundered),
                        delay_breakdown=f"{brk}+{src_tag}",
                        is_fast_reflex=fast_ref,
                        mouse_urgency=m_urg,
                        is_blunder_double_take=is_dbl,
                        plan_label="",
                        bark_text=gambit_bark,
                        bark_typing_s=gambit_typing,
                        milestone_tag=(build_milestone_tag("GAMBIT_POUT_PIVOT") if is_salty_pivot else ""),
                    )

        # Soft book set (neu bo qua nhanh o tren, van giu uu tien nhe cho nhanh tu + memory.db trong logits)
        rep_entries = PERSONAL_OPENING_BOOK.get(b_key, []) if board.fullmove_number <= 10 else []
        rep_weight_map = {u: float(w) for u, w in rep_entries}
        book_set = set(book_ucis or []) | set(rep_weight_map.keys())
        db_map_here = {u: (float(pl), float(wr)) for u, pl, wr in prof.db_book.get(b_key, [])} if (prof.db_book and board.fullmove_number <= 12) else {}

        # Tinh truoc phan phoi Maia tho (p_raw_map) de biet nuoc nao LA NGUOI, nuoc nao LA MAY MOC!
        raw_pairs = [(m, float(maia_logits[m.uci()])) for m in legal if m.uci() in maia_logits]
        if not raw_pairs:
            return None
        p_raw_all = self._softmax_np(np.asarray([x[1] for x in raw_pairs], dtype=np.float64))
        p_raw_map = {raw_pairs[i][0].uci(): float(p_raw_all[i]) for i in range(len(raw_pairs))}
        raw_entropy = float(-np.sum(p_raw_all * np.log(np.clip(p_raw_all, 1e-9, 1.0))))
        raw_top1_p = float(np.max(p_raw_all))

        # 2. Shiro Human Calibration v4.8: GameSessionProfile + WDL wp_loss + Horizon Blindness
        sess_prof = getattr(self, "game_session_profile", None) or create_game_session_profile(
            f"game-{self._current_game_id}", int(elo)
        )
        form_elo_off = float(sess_prof.get("form_elo_offset", 0.0))
        focus_drift = str(sess_prof.get("focus_drift", "NORMAL_HUMAN"))
        mistake_budget_mult = float(sess_prof.get("mistake_budget_mult", 1.0))
        eff_maia_elo = compute_effective_maia_elo(elo, form_elo_off)
        elo_norm = _clamp((eff_maia_elo - 1200.0) / 1400.0, 0.15, 1.15)
        post50_fatigue = _clamp((board.fullmove_number * 2 - 50) / 40.0, 0.0, 1.0)
        fatigue_f = _clamp(
            post50_fatigue * 0.45 + (board.fullmove_number - 28) * self.persona.fatigue_rate * 4.5 + self.soul.fatigue * 0.032,
            0.0, 0.70,
        )
        tilt_f = _clamp(self.soul.tilt / 10.0, 0.0, 0.95)
        recent_avg_ep = (sum(self._recent_ep_losses) / len(self._recent_ep_losses)) if self._recent_ep_losses else 0.04
        too_robotic = (len(self._recent_ep_losses) >= 5 and recent_avg_ep < 0.018)

        # [ANTI-SF LOCK 3]: Tran chinh xac & Chu quan tu nhien (Rolling 10-game Acc > 89%)
        ceiling_temp_bump = compute_accuracy_ceiling_temp_bump(self.soul.recent_accs)

        # Win-Probability Loss budget (never forces Stockfish top moves on won/equal positions!)
        base_ep_tol = _clamp(
            prof.avg_ep_tolerance * (1.28 - 0.32 * elo_norm) * mistake_budget_mult - phase_caution,
            0.085, 0.220,
        )
        if opp_blundered:
            human_ep_cap = 0.085 if (self._rng.random() < 0.78) else 0.165
        elif board.is_check():
            human_ep_cap = _clamp(base_ep_tol * 0.90, 0.075, 0.165)
        else:
            comp_bonus = _clamp((raw_entropy - 0.95) * 0.032, 0.0, 0.065)
            overconf_bonus = 0.045 if best_sf_ev >= 2.50 else 0.0
            slip_roll = self._rng.random()
            slip_p = 0.16 + 0.10 * tilt_f + 0.10 * fatigue_f + (0.08 if too_robotic else 0.0)
            if slip_roll < slip_p and board.fullmove_number >= 7 and best_sf_ev > -3.5:
                human_ep_cap = _clamp(base_ep_tol + 0.085 + comp_bonus + overconf_bonus, 0.155, 0.240)
            else:
                human_ep_cap = _clamp(base_ep_tol + comp_bonus + overconf_bonus + 0.032 * tilt_f + 0.028 * fatigue_f, 0.095, 0.220)

        if secs_left < 20.0:
            human_ep_cap = max(human_ep_cap, 0.185)
        if secs_left < 8.0:
            human_ep_cap = max(human_ep_cap, 0.260)

        # Tactical Horizon Blindness check (engine-only tactic gap >= 140cp while P_maia(1) < 0.15)
        # Never blind ourselves when in check, after opponent blunder, on huge >=3.5 pawn blunder/tactic, or when clearly winning
        sf_sorted_ev_pairs = sorted(sf_eval_map.items(), key=lambda kv: kv[1][0], reverse=True) if has_sf_map else []
        sf_top1_uci = sf_sorted_ev_pairs[0][0] if sf_sorted_ev_pairs else ""
        horizon_blind_active = False
        if (
            len(sf_sorted_ev_pairs) >= 2
            and sf_top1_uci in p_raw_map
            and best_sf_ev < 3.0
            and (best_sf_mate is None or best_sf_mate <= 0)
            and (not board.is_check())
            and (not opp_blundered)
        ):
            ev1_cp = float(sf_sorted_ev_pairs[0][1][0]) * 100.0
            ev2_cp = float(sf_sorted_ev_pairs[1][1][0]) * 100.0
            if (ev1_cp - ev2_cp) < 350.0:
                hb_res = should_apply_horizon_blindness(
                    ev1_cp, ev2_cp, float(p_raw_map.get(sf_top1_uci, 0.0)), eff_maia_elo, self._rng.random()
                )
                horizon_blind_active = bool(hb_res["triggered"])

        # Maia Top-4 / Top-5 set de rang buoc human_fix_move va Gambit & King-Hunt Bias
        sorted_maia_ucis = [u for u, _p in sorted(p_raw_map.items(), key=lambda x: x[1], reverse=True)]
        top5_maia_ucis = set(sorted_maia_ucis[:5])
        top4_maia_ucis = set(sorted_maia_ucis[:4])
        top3_maia_ucis = set(sorted_maia_ucis[:3])
        is_autopilot = (self.soul.confidence >= 8.0 and self.soul.tilt < 7.0 and not opp_blundered)
        last_opp_mv = board.peek() if board.move_stack else None
        opp_offered_q_trade = bool(
            last_opp_mv
            and board.piece_at(last_opp_mv.to_square)
            and board.piece_at(last_opp_mv.to_square).piece_type == chess.QUEEN
            and any(is_queen_trade_move(board, lm) for lm in legal)
        )
        gambit_hunt_seen = False

        allow_soft_inacc = (human_ep_cap >= 0.115)
        moves_list, raw_vec, adj_vec, meta_list = [], [], [], []
        rep_meta_list: list[tuple[int, bool, bool, bool]] = []
        is_mate_threat = (best_sf_mate is not None and abs(best_sf_mate) <= 3)
        is_winning_guard = (best_sf_ev >= 1.2) or (best_sf_mate is not None and best_sf_mate > 0)
        is_equal_guard = (-0.8 < best_sf_ev < 1.2) and (best_sf_mate is None or best_sf_mate >= 0)
        _seen_fens = seen_fen_counts if isinstance(seen_fen_counts, dict) else None

        def _eval_rep_flags(mv_obj: chess.Move) -> tuple[int, bool, bool, bool]:
            b_chk = board.copy()
            b_chk.push(mv_obj)
            rk = f"{b_chk.board_fen()} {'w' if b_chk.turn else 'b'} {b_chk.castling_xfen()}"
            seen_rep = (int(_seen_fens.get(rk, 0)) + 1) if _seen_fens is not None else 1
            stack_rep = (
                3
                if (b_chk.is_repetition(3) or (hasattr(b_chk, "can_claim_threefold_repetition") and b_chk.can_claim_threefold_repetition()))
                else (2 if b_chk.is_repetition(2) else 1)
            )
            r_cnt = max(seen_rep, stack_rep)
            sm = bool(b_chk.is_stalemate())
            f50 = bool(b_chk.is_fifty_moves())
            return r_cnt, sm, f50, (r_cnt >= 3 or sm or f50)

        for m, rl in raw_pairs:
            u = m.uci()
            al = rl
            p_h = p_raw_map.get(u, 0.0)

            # Uu tien nhe cho sach + du lieu tu hoc memory.db o khai cuoc (ca ngoai nhanh book!)
            if board.fullmove_number <= 12 and not opp_blundered:
                if u in book_set:
                    al += 0.42 + 0.30 * rep_weight_map.get(u, 0.4)
                if u in db_map_here:
                    _pl, _wr = db_map_here[u]
                    if _pl >= 2:
                        al += _clamp((_wr - 0.50) * 0.90, -0.35, 0.45)
                if opening_weight_fn and u in book_set:
                    try:
                        _mm = float(opening_weight_fn(b_key, u))
                        al += _clamp((_mm - 1.0) * 0.65, -0.30, 0.35)
                    except Exception:
                        pass

            is_sf_verified = (not has_sf_map) or (u in sf_eval_map)
            is_primary_sf = has_sf_map and (u in primary_set)
            if u in sf_eval_map:
                my_ev, my_mate = sf_eval_map[u]
            elif has_sf_map:
                # Khong "giet chet" nuoc Maia chi vi nam ngoai Top-5 SF!
                # Neu Maia rat tin (p_h cao) va khong treo quan -> chi tru nhe do chua chac chan!
                my_ev = best_sf_ev - _clamp(0.62 - p_h * 0.95, 0.22, 0.72)
                my_mate = None
            else:
                my_ev, my_mate = (best_sf_ev, None)
            cp_loss = max(0.0, best_sf_ev - my_ev)
            ep_c = _expected_points(my_ev, my_mate)
            ep_loss = max(0.0, ep_best_sf - ep_c)

            leaves_h = _leaves_piece_hanging(board, m)
            mover_p = board.piece_at(m.from_square)
            victim_p = board.piece_at(m.to_square)
            v_val_m = PIECE_VALUES.get(victim_p.piece_type, 100) if victim_p else 0
            is_q_sac_m = bool(mover_p and mover_p.piece_type == chess.QUEEN and v_val_m < 500)
            sac_cap_m = 0.14 if (best_sf_ev >= 2.5 or is_q_sac_m) else 0.28
            is_sound_sac = (
                has_sf_map
                and is_sf_verified
                and is_primary_sf
                and leaves_h
                and (my_ev >= -0.4 or (my_mate is not None and my_mate > 0))
                and (cp_loss <= sac_cap_m or (my_mate is not None and my_mate > 0))
                and _is_true_sacrifice(board, m)
            )

            style_delta, is_atk_mv, st_tag, sector = self._score_personal_style_delta(
                board, m, best_sf_ev, my_ev, ep_loss, is_sound_sac
            )
            al += style_delta

            # [ANTI-SF LOCK 1 & 2]: Ap dung ky uc Ebbinghaus phai dan + Maia Top-K human_fix_move
            if tempted_bad_mv is not None and m == tempted_bad_mv:
                al -= 2.60 * mem_retention
            if mem_fix_uci and u == mem_fix_uci and u in top5_maia_ucis and not leaves_h:
                al += 0.85 * mem_retention

            # Soul -> Brain feedback: Gambit & King-Hunt Bias tren Top-4 ung vien tu nhien cua Maia3-79M
            cand_exploit_bias = 0.0
            cand_exploit_motif = ""
            if u in top4_maia_ucis and (not leaves_h or is_sound_sac):
                g_bonus, g_hunt, g_tag = score_gambit_king_hunt_bias(
                    board, m, my_ev, best_sf_ev, is_sound_sac,
                    tilt=self.soul.tilt, confidence=self.soul.confidence, my_mate=my_mate,
                )
                al += g_bonus
                if g_hunt:
                    gambit_hunt_seen = True
                    is_atk_mv = True
                    if not st_tag:
                        st_tag = g_tag
                # [LINK 1] +exploit_bias kep tran <= 0.28 theo ho so diem yeu nguoi choi
                if opp_weak_profile:
                    cand_tags = []
                    if board.gives_check(m):
                        cand_tags.append("king_safety")
                    if st_tag:
                        cand_tags.append(st_tag)
                    if is_atk_mv:
                        cand_tags.append("king_safety")
                    if mem_motif_tag:
                        cand_tags.append(mem_motif_tag)
                    eb, em = compute_opponent_exploit_bias(opp_weak_profile, cand_tags)
                    if eb > 0.0:
                        al += eb
                        cand_exploit_bias = eb
                        cand_exploit_motif = em

            # Yandere Berserk (tilt >= 7 hoac xung m0 Spike): uu tien toi da don an quan / chieu / thi quan mao hiem trong Top-4
            yandere_spike_active = bool(neural_ro and neural_ro.get("yandere_spike"))
            yandere_ref_active = bool(neural_ro and neural_ro.get("yandere_refractory"))
            if (self.soul.tilt >= 6.0 or yandere_spike_active) and not yandere_ref_active and u in top4_maia_ucis and (not leaves_h or is_sound_sac):
                if board.is_capture(m) or board.gives_check(m):
                    boost_y = 0.65 if yandere_spike_active else 0.45 * _clamp((self.soul.tilt - 5.0) / 5.0, 0.0, 1.0)
                    al += boost_y

            # Anti-Engine-Weirdness: tru nhe nuoc di kieu may moc ma Maia cuc ky khong thich (p_h < 2.5%)
            if (
                has_sf_map
                and p_h < 0.025
                and not is_mate_threat
                and not board.is_check()
                and not board.is_capture(m)
                and not board.gives_check(m)
                and not board.is_castling(m)
                and (my_mate is None or my_mate <= 0)
            ):
                al -= 0.42

            # v4.8 Win-Probability Loss (WDL) penalty — never erases natural human inaccuracies!
            wp_l = compute_wp_loss(best_sf_ev * 100.0, my_ev * 100.0) if has_sf_map else ep_loss
            veto_res = evaluate_stockfish_veto_v48(
                best_sf_ev * 100.0, my_ev * 100.0, p_h, is_time_scramble=(secs_left < 10.0)
            )
            if horizon_blind_active and u == sf_top1_uci and not board.is_check():
                al -= 2.40
            if not is_sf_verified:
                if veto_res["decision"] == "HARD_VETO":
                    al -= 9.5
                else:
                    al -= (0.85 - min(0.65, p_h * 2.1))
            else:
                if opp_blundered:
                    pen_mult = 4.2
                elif prof.style_mode == "intuition":
                    pen_mult = 1.45
                elif prof.style_mode == "solid":
                    pen_mult = 2.65
                else:
                    pen_mult = 1.85 if allow_soft_inacc else 2.40
                if veto_res["decision"] == "ALLOW_NATURAL":
                    # Preserve natural human inaccuracies (P_maia >= 0.08 and 0.05 <= wp_loss <= 0.22)
                    al -= wp_l * (pen_mult * 0.55)
                else:
                    al -= wp_l * pen_mult
                if veto_res["decision"] == "HARD_VETO" and (my_mate is None or my_mate <= 0):
                    al -= 9.5
                elif wp_l > human_ep_cap and p_h < WP_NATURAL_MAIA_PROB and (my_mate is None or my_mate <= 0):
                    al -= 1.65 + (wp_l - human_ep_cap) * 7.5

            if leaves_h and not is_sound_sac and veto_res["decision"] == "HARD_VETO":
                al -= (4.5 if secs_left < 7.0 else 9.5)

            if my_mate is not None and my_mate > 0:
                al += 4.2 / max(1, my_mate)
            elif my_mate is not None and my_mate < 0:
                al -= 9.8

            r_cnt, r_sm, r_50, r_draw = _eval_rep_flags(m) if (is_winning_guard or is_equal_guard or _seen_fens) else (1, False, False, False)
            if is_winning_guard:
                if r_draw:
                    al -= 12.0
                elif r_cnt == 2:
                    al -= 3.2
                elif board.halfmove_clock >= 80:
                    al -= 1.5
            elif is_equal_guard:
                if r_draw:
                    al -= 0.90
                elif r_cnt == 2:
                    al -= 0.45

            moves_list.append(m)
            raw_vec.append(rl)
            adj_vec.append(al)
            rep_meta_list.append((r_cnt, r_sm, r_50, r_draw))
            meta_list.append((
                is_atk_mv, st_tag, cp_loss, my_ev, my_mate,
                is_sf_verified, leaves_h, is_sound_sac, ep_loss, sector,
                cand_exploit_bias, cand_exploit_motif
            ))

        if not moves_list:
            return None

        p_raw = self._softmax_np(np.asarray(raw_vec, dtype=np.float64))
        entropy = float(-np.sum(p_raw * np.log(np.clip(p_raw, 1e-9, 1.0))))
        top1_prob = float(np.max(p_raw))

        # v4.8.1 Dynamic rating-calibrated temperature + elementary endgame conversion taper (<=7 pieces & |eval|>=400cp -> 0.32)
        total_pieces_now = len(board.piece_map())
        is_winning_endgame_taper = (total_pieces_now <= 7) and (abs(float(best_sf_ev) * 100.0) >= 400.0)
        norm_ent = _clamp(entropy / 2.2, 0.0, 1.0)
        eff_temp = compute_calibrated_maia_temp(
            target_elo=elo,
            normalized_entropy=norm_ent,
            secs_left=float(secs_left),
            total_secs=float(match_total_secs),
            focus_drift=focus_drift,
            tilt=float(self.soul.tilt),
            ply=int(board.fullmove_number * 2),
            my_cp=float(best_sf_ev * 100.0),
            form_elo_offset=form_elo_off,
            total_pieces=total_pieces_now,
        )
        _u_temp_bump = 0.0
        _clear_single_best = has_sf_map and ((best_sf_ev - sec_sf_ev) >= 1.5)
        if (
            isinstance(unified_modulation, dict)
            and unified_modulation.get("active")
            and (not board.is_check())
            and (not opp_blundered)
            and (best_sf_mate is None)
            and (not _clear_single_best)
        ):
            _u_temp_bump = _clamp(float(unified_modulation.get("moveTempBump", unified_modulation.get("move_temp_bump", 0.0)) or 0.0), 0.0, 0.14)
        if not is_winning_endgame_taper:
            eff_temp = _clamp(eff_temp + ceiling_temp_bump * 0.45 + (0.08 if too_robotic else 0.0) + _u_temp_bump, 0.88, 1.42)
        eff_top_p = max(float(top_p or MAIA_TOP_P), MAIA_TOP_P) if not opp_blundered else 0.90

        p_adj = self._softmax_np(np.asarray(adj_vec, dtype=np.float64) / eff_temp)

        order = [int(i) for i in np.argsort(p_adj)[::-1]]
        best_idx = min(
            range(len(moves_list)),
            key=lambda idx: (
                0 if meta_list[idx][5] else 1,
                -1 if (meta_list[idx][4] is not None and meta_list[idx][4] > 0) else (1 if (meta_list[idx][4] is not None and meta_list[idx][4] < 0) else 0),
                meta_list[idx][2],
            ),
        )
        best_has_neg_mate = (meta_list[best_idx][4] is not None and meta_list[best_idx][4] < 0)

        if has_sf_map:
            # v4.8.1 Hard veto for unprovoked gross hangs, winning-position draw/mate-throw guard (>= +1.2), and check-dodge blunders
            is_scramble_now = secs_left < 10.0
            has_non_draw_alt = any(not rep_meta_list[i][3] for i in order)
            sane_human = []
            for idx in order:
                r_cnt_c, causes_sm, causes_50, r_draw_c = rep_meta_list[idx]
                causes_3f = (r_cnt_c >= 3)
                if is_winning_guard and r_draw_c and has_non_draw_alt:
                    continue
                if idx == best_idx:
                    if not (horizon_blind_active and moves_list[idx].uci() == sf_top1_uci and len(order) > 1):
                        sane_human.append(idx)
                    continue
                if not (best_has_neg_mate or meta_list[idx][4] is None or meta_list[idx][4] > 0):
                    continue
                allows_m2 = bool(meta_list[idx][4] is not None and meta_list[idx][4] in (-1, -2))
                wp_c = compute_wp_loss(best_sf_ev * 100.0, meta_list[idx][3] * 100.0)
                if board.is_check() and wp_c > 0.16 and (best_sf_ev - meta_list[idx][3]) >= 1.2:
                    continue
                pm_c = float(p_raw[idx])
                v_c = evaluate_stockfish_veto_v48(
                    best_sf_ev * 100.0,
                    meta_list[idx][3] * 100.0,
                    pm_c,
                    is_scramble_now,
                    causes_stalemate=(causes_sm if is_winning_guard else False),
                    causes_threefold=(causes_3f if is_winning_guard else False),
                    causes_fifty_move=(causes_50 if is_winning_guard else False),
                    allows_mate_in_2=allows_m2,
                )
                if v_c["decision"] == "HARD_VETO":
                    continue
                if v_c["decision"] == "ALLOW_NATURAL" or wp_c <= max(human_ep_cap, WP_NATURAL_MISTAKE_MAX) or pm_c >= WP_NATURAL_MAIA_PROB:
                    sane_human.append(idx)
            if sane_human:
                order = sane_human
            elif is_winning_guard and has_non_draw_alt:
                order = [idx for idx in order if not rep_meta_list[idx][3]] or order

        pool_sum = sum(float(p_adj[idx]) for idx in order) or 1.0
        nuc_indices, nuc_weights, cum = [], [], 0.0
        for idx in order:
            pr = float(p_adj[idx]) / pool_sum
            if nuc_indices and pr < 0.020:
                break
            nuc_indices.append(int(idx))
            nuc_weights.append(pr)
            cum += pr
            if cum >= eff_top_p:
                break

        # Chống đánh như Stockfish: chỉ đổi sang Top-2 an toàn (không áp dụng khi bị chiếu, có mate, đang thắng lặp 2+, hoặc làm tụt >75cp / >0.085 EP)
        if (
            (not opp_blundered)
            and (not board.is_check())
            and (best_sf_mate is None)
            and (self._top1_streak >= 3 or too_robotic)
            and len(nuc_indices) >= 2
            and meta_list[nuc_indices[1]][8] <= min(0.085, human_ep_cap)
            and meta_list[nuc_indices[1]][2] <= 0.75
            and (not is_winning_guard or rep_meta_list[nuc_indices[1]][0] < 2)
            and (not meta_list[nuc_indices[1]][6] or meta_list[nuc_indices[1]][7])
            and self._rng.random() < 0.72
        ):
            picked_idx = nuc_indices[1]
        else:
            w_sum = sum(nuc_weights) or 1.0
            picked_idx = self._rng.choices(nuc_indices, weights=[w / w_sum for w in nuc_weights], k=1)[0]

        chosen_move = moves_list[picked_idx]
        chosen_prob = float(p_raw[picked_idx])

        # [SAFE FLAVOR OVERRIDE] Only swap among equal-eval safe Top-3 candidates (0 LLM tokens)
        is_bk_pre = (chosen_move.uci() in book_set and board.fullmove_number <= 10)
        flavor_label_vi = ""
        eff_flavor = str(shiro_flavor or "NONE").upper()
        if eff_flavor == "NONE":
            eff_flavor = infer_natural_shiro_flavor(
                tilt=self.soul.tilt,
                confidence=self.soul.confidence,
                fatigue=self.soul.fatigue,
                has_sweet_trap=bool(is_sweet_trap),
            )
        if shiro_agency_enabled and eff_flavor != "NONE" and not is_bk_pre and not board.is_check() and len(nuc_indices) >= 2:
            top_flavor_cands = []
            turn_color = "w" if board.turn == chess.WHITE else "b"
            for f_idx in nuc_indices[:3]:
                f_mv = moves_list[f_idx]
                f_mp = board.piece_at(f_mv.from_square)
                f_cap = board.piece_at(f_mv.to_square)
                f_san = board.san(f_mv) if f_mv in board.legal_moves else f_mv.uci()
                top_flavor_cands.append({
                    "uci": f_mv.uci(),
                    "san": f_san,
                    "piece": f_mp.symbol().lower() if f_mp else "p",
                    "from_square": chess.square_name(f_mv.from_square),
                    "to_square": chess.square_name(f_mv.to_square),
                    "my_eval": float(meta_list[f_idx][3]),
                    "my_mate": meta_list[f_idx][4],
                    "ep_loss": float(meta_list[f_idx][8]),
                    "leaves_hanging": bool(meta_list[f_idx][6]),
                    "is_capture": board.is_capture(f_mv),
                    "is_check": ("+" in f_san or "#" in f_san),
                    "is_castling": board.is_castling(f_mv),
                    "is_queen_trade": bool(f_mp and f_mp.piece_type == chess.QUEEN and f_cap and f_cap.piece_type == chess.QUEEN),
                    "color": turn_color,
                    "_idx": f_idx,
                })
            f_res = select_shiro_flavor_move(
                top_candidates=top_flavor_cands,
                best_eval=float(meta_list[best_idx][3]),
                current_chosen_uci=chosen_move.uci(),
                secs_left=float(secs_left),
                in_check=board.is_check(),
                is_mate_threat=bool(best_has_neg_mate),
                is_book_move=bool(is_bk_pre),
                flavor=eff_flavor,
                from_chat=bool(shiro_flavor_from_chat),
            )
            if f_res.get("applied") and f_res.get("selected_uci"):
                for fc in top_flavor_cands:
                    if fc["uci"] == f_res["selected_uci"]:
                        picked_idx = int(fc["_idx"])
                        chosen_move = moves_list[picked_idx]
                        chosen_prob = float(p_raw[picked_idx])
                        flavor_label_vi = str(f_res.get("label_vi", ""))
                        break

        # Final Layer-3 Anti-Draw Guard: never throw a winning game (>= +1.2 / mate) via 3-fold, stalemate, or 50-move draw
        if is_winning_guard and rep_meta_list[picked_idx][3]:
            non_draw_all = [i for i in order if not rep_meta_list[i][3]] or [i for i in range(len(moves_list)) if not rep_meta_list[i][3]]
            if non_draw_all:
                picked_idx = max(non_draw_all, key=lambda i: (float(meta_list[i][3]), float(p_raw[i])))
                chosen_move = moves_list[picked_idx]
                chosen_prob = float(p_raw[picked_idx])
                flavor_label_vi = ""

        is_atk_ch, st_tag_ch, ch_cp_loss, ch_my_ev, ch_my_mate, _, _, _, ch_ep_loss, ch_sector, ch_exploit_bias, ch_exploit_motif = meta_list[picked_idx]

        # Cap nhat Mach Ke Hoach (Plan Momentum) de nuoc tiep theo danh lien mach co y do!
        if board.fullmove_number >= 6 and not board.is_check():
            if ch_sector == self._current_plan_sector and self._plan_ttl > 0:
                self._plan_ttl = max(1, self._plan_ttl - 1)
            else:
                self._current_plan_sector = ch_sector
                self._plan_ttl = self._rng.randint(2, 4)
            mp_ch = board.piece_at(chosen_move.from_square)
            self._last_moved_pt = mp_ch.piece_type if mp_ch else 0

        alt_hover_move = None
        for idx in nuc_indices:
            if idx != picked_idx and moves_list[idx].from_square != chosen_move.from_square:
                alt_hover_move = moves_list[idx]
                break

        self._total_moves += 1
        self._top1_streak = (self._top1_streak + 1) if (ch_ep_loss <= 0.015) else 0
        self._recent_ep_losses.append(float(ch_ep_loss))
        if len(self._recent_ep_losses) > 8:
            self._recent_ep_losses.pop(0)

        is_memory_avoid = bool(tempted_bad_mv is not None and chosen_move != tempted_bad_mv and mem_retention >= 0.18)
        if is_memory_avoid:
            # [ANTI-SF LOCK 4]: Danh doi su chu y (Attention Trade-off) -> gong minh ne bay lam tang met moi ve cuoi van!
            self.soul.fatigue = _clamp(
                self.soul.fatigue + compute_attention_fatigue_cost(mem_retention, phase_now),
                0.0, 10.0,
            )

        plan_vi = self._plan_label_vi(self._current_plan_sector) if self._plan_ttl > 0 else ""
        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 10)
        think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk, opp_move_prob=opp_move_prob,
            opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=opp_blundered,
            my_eval=ch_my_ev, my_mate=ch_my_mate, p_raw=p_raw,
            best_sf_ev=best_sf_ev, sec_sf_ev=sec_sf_ev, is_attacking_move=is_atk_ch,
        )

        # Dong bo Soul -> Tempo & Cursor Style cho Canh Tay (Arm)
        last_m = board.peek() if board.move_stack else None
        is_obvious_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))
        is_post_blunder_shock = bool(self._last_bot_blundered and secs_left >= 10.0)
        cursor_style = "normal"

        if self.soul.confidence >= 7.5 and not is_post_blunder_shock and not is_memory_avoid:
            think_s = max(0.28, think_s * 0.88)
            brk = f"{brk}+ConfFast"
        if self.soul.rush_next_move:
            self.soul.rush_next_move = False
            think_s = max(0.22, think_s * 0.72)
            m_urg = max(m_urg, 1.38)
            brk = f"{brk}+HurryRush"

        mm_profile = classify_muscle_memory(mem_hit_count, mem_stability, mem_retention) if is_memory_avoid else {
            "tier": "NONE",
            "cursor_style": "normal",
            "urgency_mult": 1.0,
            "pullback_pause_s": 0.0,
        }
        milestone_tag_now = ""
        if is_post_blunder_shock:
            # Post-Blunder Shock: khung lai 2.5s - 3.5s truoc khi di nuoc tiep theo
            think_s = self._rng.uniform(2.5, 3.5)
            stime_lbl = f"{think_s:.1f}s"
            cursor_style = "post_blunder_shock"
            m_urg = min(m_urg, 0.96)
            brk = f"PostBlunderShock+{brk}"
            self._last_bot_blundered = False
        elif is_memory_avoid and mm_profile["tier"] == "MASTERED":
            # [LINK 4] Muscle Memory Snap: da thuoc nam long bay cu -> luot muot, nhanh, tu tin!
            think_s = min(think_s, self._rng.uniform(0.30, 0.55))
            stime_lbl = f"{think_s:.1f}s"
            cursor_style = "muscle_memory_snap"
            m_urg = max(m_urg, 1.48)
            brk = f"MuscleMemorySnap+{brk}"
            milestone_tag_now = build_milestone_tag("MUSCLE_MEMORY_SNAP")
        elif is_memory_avoid and secs_left >= 10.0:
            # Memory Double-Take: luot nhe ve bad_move cu, khung 0.7..1.1s roi vong sang human_fix_move
            think_s = max(think_s, self._rng.uniform(1.35, 2.25))
            stime_lbl = f"{think_s:.1f}s"
            cursor_style = "memory_double_take"
            brk = f"MemoryAvoid+{brk}"
            milestone_tag_now = build_milestone_tag("DODGED_OLD_TRAP", is_first_dodge=(mem_hit_count <= 1))
        elif self.soul.tilt >= 7.0 or (is_obvious_recap and secs_left < 45.0):
            # Tilted / Recapture Flick: nhanh, dut khoat 0.2..0.5s
            cursor_style = "tilted_flick" if self.soul.tilt >= 7.0 else "recapture_snap"
            m_urg = max(m_urg, 1.56 if self.soul.tilt >= 7.0 else 1.40)
            if self.soul.tilt >= 7.0 and not opp_blundered:
                think_s = min(think_s, self._rng.uniform(0.32, 0.78))
                stime_lbl = f"{think_s:.1f}s"
        elif self.persona.archetype_key == "solid":
            cursor_style = "calm_solid"

        if not milestone_tag_now and ch_exploit_bias > 0.0 and ch_exploit_motif:
            milestone_tag_now = build_milestone_tag("EXPLOITED_WEAKNESS", motif=ch_exploit_motif)

        # [BOUNDED TEMPO OVERRIDE] Modulate thinking rhythm within strict safety locks (0 LLM tokens)
        tempo_label_vi = ""
        tempo_multiplier = 1.0
        if shiro_agency_enabled:
            is_bullet_clock = float(match_total_secs or 180.0) <= 90.0
            t_res = compute_shiro_tempo_override(
                base_delay_sec=think_s,
                secs_left=float(secs_left),
                is_bullet=is_bullet_clock,
                tilt=self.soul.tilt,
                confidence=self.soul.confidence,
                is_sweet_trap=bool(is_sweet_trap),
                has_hesitate=bool(has_hesitate or cursor_style == "memory_double_take"),
                chat_tempo_intent=str(chat_tempo_intent or "NONE"),
                cursor_style=cursor_style,
                rng=self._rng.random,
            )
            think_s = float(t_res["adjusted_delay_sec"])
            stime_lbl = f"{think_s:.1f}s"
            tempo_multiplier = float(t_res["multiplier"])
            tempo_label_vi = str(t_res["label_vi"])
            if tempo_label_vi:
                brk = f"{brk}+Tempo({tempo_multiplier:.2f}x)"
        if flavor_label_vi:
            brk = f"{brk}+Flavor"

        # [24-NEURON] Ky tro sau xung Yandere -> kiet suc cam xuc, di cham & im lang hon
        neural_tag_vi = str(neural_ro.get("neural_tag_vi", "")) if neural_ro else ""
        neural_y_spike = bool(neural_ro.get("yandere_spike")) if neural_ro else False
        neural_y_ref = bool(neural_ro.get("yandere_refractory")) if neural_ro else False
        c_vel_mult = float(neural_ro.get("cursor_velocity_mult", 1.0)) if neural_ro else 1.0
        c_trm_mult = float(neural_ro.get("cursor_tremor_mult", 1.0)) if neural_ro else 1.0
        if neural_y_ref and float(secs_left) >= 20.0:
            think_s = min(4.5, think_s * 1.22)
            stime_lbl = f"{think_s:.1f}s"
            m_urg = min(m_urg, 0.92)
            brk = f"{brk}+Refractory"
        elif neural_y_spike:
            m_urg = max(m_urg, 1.46)
            brk = f"{brk}+YandereSpike"
        else:
            m_urg = _clamp(m_urg * c_vel_mult, 0.78, 1.65)

        # Chon cau thoai ngu canh (Vietnamese Bark Engine — tam im khi dang o ky tro Yandere)
        bark_text, bark_typing_s = "", 0.0
        if neural_y_ref and float(secs_left) >= 20.0:
            bark_text, bark_typing_s = "", 0.0
        elif secs_left < 20.0:
            bark_text, bark_typing_s = self.soul.pick_bark(
                "time_trouble", secs_left=secs_left, game_index=self._current_game_id
            )
        elif is_memory_avoid:
            bark_text, bark_typing_s = self.soul.pick_bark(
                "trap_memory", secs_left=secs_left, motif_tag=mem_motif_tag, game_index=self._current_game_id
            )
        elif is_post_blunder_shock:
            bark_text, bark_typing_s = self.soul.pick_bark(
                "blunder_self", secs_left=secs_left, game_index=self._current_game_id
            )
        elif self.soul.tilt >= 7.0:
            bark_text, bark_typing_s = self.soul.pick_bark(
                "yandere_tilt", secs_left=secs_left, game_index=self._current_game_id
            )
        elif opp_offered_q_trade and not is_queen_trade_move(board, chosen_move):
            bark_text, bark_typing_s = self.soul.pick_bark(
                "queen_trade_hate", secs_left=secs_left, game_index=self._current_game_id
            )
        elif not self._opening_bark_done and board.fullmove_number <= 3:
            self._opening_bark_done = True
            now_dt = datetime.now()
            days_abs = max(0.0, (time.time() - float(self.soul.last_played_at or time.time())) / 86400.0)
            if days_abs >= 2.0:
                bark_text, bark_typing_s = self.soul.pick_bark(
                    "long_break", secs_left=secs_left, days_absent=days_abs, game_index=self._current_game_id
                )
            elif 1 <= now_dt.hour <= 3:
                bark_text, bark_typing_s = self.soul.pick_bark(
                    "late_night", secs_left=secs_left, now_dt=now_dt, game_index=self._current_game_id
                )
            elif prof.source_games >= 1:
                bark_text, bark_typing_s = self.soul.pick_bark(
                    "personal_habit", secs_left=secs_left, personal_profile=prof, game_index=self._current_game_id
                )
        elif ch_my_ev >= 2.6 or opp_blundered:
            bark_text, bark_typing_s = self.soul.pick_bark(
                "predator", secs_left=secs_left, game_index=self._current_game_id
            )
        emo_lbl = self.soul.mood_label_vi(
            emo_lbl,
            is_gambit_hunt=(gambit_hunt_seen or ch_my_ev >= 2.2),
            is_after_blunder=is_post_blunder_shock,
        )

        # Meta-behavior theo "Cai toi": Tilt cao danh li, Fatigue cao de buong co / ga hoa
        resign_now, accept_draw_now, offer_draw_now, _meta_lbl = self.soul.evaluate_meta_behavior(
            base_resign_threshold=self.persona.resign_threshold,
            my_score=my_score,
            lost_streak=self._lost_streak,
            fullmove_num=board.fullmove_number,
            halfmove_clock=board.halfmove_clock,
        )

        self._save_soul_state()
        decision = HumanDecision(
            move=chosen_move,
            chosen_prob=chosen_prob,
            entropy=entropy,
            think_secs=think_s,
            pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
            stime_label=stime_lbl,
            persona_name=self.persona.label_vi,
            should_resign=resign_now,
            can_accept_draw=accept_draw_now,
            is_book_bias=is_bk,
            style_tag=("Né bẫy cũ" if is_memory_avoid else st_tag_ch),
            emotion_label=emo_lbl,
            alt_hover_move=alt_hover_move if (think_s >= 2.8 and not fast_ref) else None,
            delay_breakdown=brk,
            is_fast_reflex=fast_ref,
            mouse_urgency=m_urg,
            is_attacking_flow=is_atk_ch,
            is_blunder_double_take=is_dbl,
            plan_label=plan_vi,
            tempted_bad_move=tempted_bad_mv if is_memory_avoid else None,
            cursor_style=cursor_style,
            bark_text=bark_text,
            bark_typing_s=bark_typing_s,
            is_memory_avoid=is_memory_avoid,
            is_post_blunder_shock=is_post_blunder_shock,
            memory_retention=round(mem_retention, 4) if is_memory_avoid else 0.0,
            memory_motif_tag=mem_motif_tag if is_memory_avoid else "",
            offer_draw=offer_draw_now,
            milestone_tag=milestone_tag_now,
            muscle_memory_tier=str(mm_profile["tier"]),
            exploit_bias_applied=round(float(ch_exploit_bias), 3),
            exploit_motif=str(ch_exploit_motif or ""),
            flavor_label_vi=flavor_label_vi,
            tempo_label_vi=tempo_label_vi,
            tempo_multiplier=tempo_multiplier,
            neural_tag_vi=neural_tag_vi,
            neural_yandere_spike=neural_y_spike,
            neural_yandere_refractory=neural_y_ref,
            cursor_velocity_mult=c_vel_mult,
            cursor_tremor_mult=c_trm_mult,
        )
        decision.arm_command = decision.to_arm_command().to_dict()
        return decision

    @staticmethod
    def select_safe_premove(
        board: chess.Board,
        opp_predicted_move: chess.Move | None,
        my_reply_move: chess.Move | None,
        secs_left: float,
    ) -> tuple[chess.Move | None, str]:
        if secs_left > 10.0 or opp_predicted_move is None or my_reply_move is None:
            return None, ""
        if opp_predicted_move not in board.legal_moves or my_reply_move.promotion:
            return None, ""

        us = not board.turn
        them = board.turn
        b_after = board.copy(stack=False)
        b_after.push(opp_predicted_move)
        if b_after.is_game_over() or my_reply_move not in b_after.legal_moves:
            return None, ""

        victim_before = board.piece_at(opp_predicted_move.to_square)
        if (
            victim_before is not None
            and victim_before.color == us
            and my_reply_move.to_square == opp_predicted_move.to_square
        ):
            return my_reply_move, "RecaptureAutoCancel"

        if secs_left <= 6.0:
            mover = board.piece_at(my_reply_move.from_square)
            if mover is None or mover.color != us or my_reply_move.from_square == opp_predicted_move.to_square:
                return None, ""
            target_sq = my_reply_move.to_square
            if board.is_attacked_by(them, target_sq) or b_after.is_attacked_by(them, target_sq):
                return None, ""
            if mover.piece_type in (chess.KING, chess.PAWN):
                return my_reply_move, "UltraLowClockSafe"
            if board.is_attacked_by(us, target_sq):
                return my_reply_move, "UltraLowClockDefended"

        return None, ""


@dataclass
class BulletPremoveStep:
    step_index: int
    expected_opp_uci: str
    my_premove_uci: str
    safety_tag: str
    is_book_step: bool = False


class BulletPredictionPlanner:
    """
    He thong Bullet 1 phut — Du doan chuan 1 cap nuoc trong RAM + Tu can bang chong lo bot.
    """

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self.batch_id = 0
        self.my_color: bool | None = None
        self.steps: list[BulletPremoveStep] = []
        self.cursor = 0
        self.hits = 0
        self.misses = 0
        self.replans = 0
        self._fast_streak = 0
        self._max_fast_streak = 2 if self._rng.random() < 0.62 else 3
        self._recent_flags: list[str] = []

    def reset(self):
        self.batch_id = 0
        self.my_color = None
        self.steps = []
        self.cursor = 0
        self.hits = 0
        self.misses = 0
        self.replans = 0
        self._fast_streak = 0
        self._max_fast_streak = 2 if self._rng.random() < 0.62 else 3
        self._recent_flags = []

    def _roll_streak_budget(self):
        self._max_fast_streak = 2 if self._rng.random() < 0.62 else 3

    def _record_flag(self, flag: str):
        self._recent_flags.append(flag)
        if len(self._recent_flags) > 14:
            self._recent_flags.pop(0)

    @staticmethod
    def _is_risky_hanging(board_before: chess.Board, move: chess.Move, is_book: bool) -> bool:
        if is_book:
            return False
        if move.promotion:
            return True
        return _leaves_piece_hanging(board_before, move)

    def peek_next_step(self) -> BulletPremoveStep | None:
        if self.cursor >= len(self.steps):
            return None
        return self.steps[self.cursor]

    def should_allow_instant_prequeue(self, secs_left: float) -> bool:
        if secs_left <= 9.0:
            return True
        if self._fast_streak >= self._max_fast_streak:
            return False
        if len(self._recent_flags) >= 4:
            ratio = sum(1 for f in self._recent_flags if f == "fast_pm") / len(self._recent_flags)
            if ratio > 0.58:
                return False
        return True

    def plan_batch(
        self,
        board: chess.Board,
        my_color: bool,
        pv_moves: list[chess.Move] | None = None,
        desired_depth: int | None = None,
        is_replan: bool = False,
    ) -> list[BulletPremoveStep]:
        if board.is_game_over() or board.turn == my_color:
            return []

        depth = 1
        sim = board.copy(stack=False)
        pv_list = list(pv_moves or [])
        pv_idx = 0
        out_steps: list[BulletPremoveStep] = []

        for s_idx in range(depth):
            if sim.is_game_over():
                break

            opp_mv = None
            if pv_idx < len(pv_list) and pv_list[pv_idx] in sim.legal_moves:
                opp_mv = pv_list[pv_idx]
                pv_idx += 1
            else:
                bkey = sim.board_fen() + (" w" if sim.turn == chess.WHITE else " b")
                rep_opp = PERSONAL_OPENING_BOOK.get(bkey)
                if rep_opp and sim.fullmove_number <= 10:
                    try:
                        cand_o = chess.Move.from_uci(rep_opp[0][0])
                        if cand_o in sim.legal_moves:
                            opp_mv = cand_o
                    except Exception:
                        pass
                if opp_mv is None:
                    opp_mv = self._pick_fast_tactical_move(sim)
            if opp_mv is None:
                break

            opp_captured = sim.is_capture(opp_mv)
            sim.push(opp_mv)
            if sim.is_game_over():
                break

            my_mv = None
            is_book = False
            bkey_my = sim.board_fen() + (" w" if sim.turn == chess.WHITE else " b")
            rep_my = PERSONAL_OPENING_BOOK.get(bkey_my)
            if rep_my and sim.fullmove_number <= 10:
                valid_r = []
                for u_r, w_r in rep_my:
                    try:
                        m_r = chess.Move.from_uci(u_r)
                        if m_r in sim.legal_moves:
                            valid_r.append((m_r, float(w_r)))
                    except Exception:
                        pass
                if valid_r:
                    w_tot = sum(w for _, w in valid_r) or 1.0
                    my_mv = self._rng.choices([m for m, _ in valid_r], weights=[w / w_tot for _, w in valid_r], k=1)[0]
                    is_book = True

            if my_mv is None and pv_idx < len(pv_list) and pv_list[pv_idx] in sim.legal_moves:
                my_mv = pv_list[pv_idx]
                pv_idx += 1
            elif is_book and pv_idx < len(pv_list) and pv_list[pv_idx] == my_mv:
                pv_idx += 1

            if my_mv is None:
                my_mv = self._pick_fast_tactical_move(sim, avoid_hanging=True)
            if my_mv is None:
                break

            if self._is_risky_hanging(sim, my_mv, is_book):
                alt_safe = self._pick_fast_tactical_move(sim, avoid_hanging=True)
                if alt_safe is not None and not self._is_risky_hanging(sim, alt_safe, False):
                    my_mv = alt_safe
                    is_book = False
                elif out_steps:
                    break

            tag = (
                "BOOK_THEORY"
                if is_book
                else ("RECAPTURE_ZERO_RISK" if (opp_captured and my_mv.to_square == opp_mv.to_square) else "SAFE_BULLET")
            )
            sim.push(my_mv)
            out_steps.append(
                BulletPremoveStep(
                    step_index=s_idx + 1,
                    expected_opp_uci=opp_mv.uci(),
                    my_premove_uci=my_mv.uci(),
                    safety_tag=tag,
                    is_book_step=is_book,
                )
            )

        self.steps = out_steps
        self.cursor = 0
        self.my_color = my_color
        if out_steps:
            self.batch_id += 1
            if is_replan:
                self.replans += 1
        return out_steps

    def resolve_opponent_move(
        self,
        board_after_opp: chess.Board,
        opp_move: chess.Move | None,
        secs_left: float,
    ) -> dict:
        if not self.steps or self.cursor >= len(self.steps) or opp_move is None:
            return {"status": "EMPTY", "move": None, "delay_s": self._rng.uniform(0.28, 0.55), "balance_adjusted": False, "remaining": 0}

        step = self.steps[self.cursor]
        if opp_move.uci()[:4] != step.expected_opp_uci[:4]:
            self.misses += 1
            self._fast_streak = 0
            self._roll_streak_budget()
            self.steps = []
            self.cursor = 0
            self._record_flag("normal")
            surprise_s = (
                self._rng.uniform(0.26, 0.48)
                if secs_left <= 10.0
                else self._rng.uniform(0.42, 0.98)
            )
            return {
                "status": "MISS",
                "move": None,
                "delay_s": surprise_s,
                "urgency": 1.60 if secs_left <= 12.0 else 1.32,
                "balance_adjusted": True,
                "log_tag": f"Lệch dự đoán ({step.expected_opp_uci} ≠ {opp_move.uci()})",
                "remaining": 0,
            }

        try:
            my_mv = chess.Move.from_uci(step.my_premove_uci)
        except Exception:
            my_mv = None

        if my_mv is None or my_mv not in board_after_opp.legal_moves or self._is_risky_hanging(board_after_opp, my_mv, step.is_book_step):
            self.misses += 1
            self._fast_streak = 0
            self.steps = []
            self.cursor = 0
            self._record_flag("normal")
            return {
                "status": "UNSAFE_CANCEL",
                "move": None,
                "delay_s": self._rng.uniform(0.38, 0.78),
                "urgency": 1.36,
                "balance_adjusted": True,
                "log_tag": "Hủy premove không an toàn",
                "remaining": 0,
            }

        self.hits += 1
        self.cursor += 1
        remaining = max(0, len(self.steps) - self.cursor)
        ratio = (sum(1 for f in self._recent_flags if f == "fast_pm") / len(self._recent_flags)) if len(self._recent_flags) >= 4 else 0.0
        needs_balance_beat = secs_left > 9.0 and (self._fast_streak >= self._max_fast_streak or (ratio > 0.58 and self._rng.random() < 0.72))

        if needs_balance_beat:
            self._fast_streak = 0
            self._roll_streak_budget()
            self._record_flag("balanced_pm")
            delay_s = self._rng.uniform(0.32, 0.58) if secs_left <= 20.0 else self._rng.uniform(0.38, 0.78)
            return {
                "status": "HIT",
                "move": my_mv,
                "delay_s": delay_s,
                "urgency": self._rng.uniform(1.30, 1.54),
                "balance_adjusted": True,
                "log_tag": f"Khớp #{step.step_index} + Cân bằng",
                "remaining": remaining,
            }

        self._fast_streak += 1
        self._record_flag("fast_pm")
        if secs_left <= 10.0:
            delay_s = _clamp(0.11 * math.exp(self._rng.gauss(0.0, 0.25)), 0.08, 0.24)
            urg = self._rng.uniform(1.72, 1.86)
        else:
            delay_s = _clamp(0.17 * math.exp(self._rng.gauss(0.0, 0.28)), 0.11, 0.34)
            urg = self._rng.uniform(1.52, 1.76)

        return {
            "status": "HIT",
            "move": my_mv,
            "delay_s": delay_s,
            "urgency": urg,
            "balance_adjusted": False,
            "log_tag": f"Khớp dự đoán #{step.step_index}/{len(self.steps)}",
            "remaining": remaining,
        }

    def _pick_fast_tactical_move(self, board: chess.Board, avoid_hanging: bool = False) -> chess.Move | None:
        legal = list(board.legal_moves)
        if not legal:
            return None
        best_mv = legal[0]
        best_sc = -1e9
        for m in legal:
            sc = 0.0
            if avoid_hanging and self._is_risky_hanging(board, m, False):
                sc -= 6.0
            if board.is_capture(m):
                vic = board.piece_at(m.to_square)
                mov = board.piece_at(m.from_square)
                v_v = PIECE_VALUES.get(vic.piece_type, 100) if vic else 100
                m_v = PIECE_VALUES.get(mov.piece_type, 100) if mov else 100
                sc += 1.2 + (v_v - m_v * 0.4) / 300.0
            if board.gives_check(m):
                sc += 0.85
            if board.is_castling(m):
                sc += 0.95
            f2, r2 = chess.square_file(m.to_square), chess.square_rank(m.to_square)
            if f2 in (2, 3, 4, 5) and r2 in (2, 3, 4, 5):
                sc += 0.35
            if sc > best_sc:
                best_sc = sc
                best_mv = m
        return best_mv


# ==============================================================================
# v4.1 PHAN 1 & PHAN 2: BO NAO (MISTAKE MEMORY + 4 CHOT CHONG HOA STOCKFISH)
# & LINH HON (SOUL ENGINE + KHO THOAI TIENG VIET + 3 NUT TUONG TAC NHANH)
# ==============================================================================

def normalize_fen_key(board_or_fen: chess.Board | str) -> str:
    """Chuan hoa FEN bo bo dem 50 nuoc & so thu tu nuoc de nhan dien lai dung the co cu."""
    raw = board_or_fen.fen() if isinstance(board_or_fen, chess.Board) else str(board_or_fen or "")
    parts = raw.strip().split()
    if len(parts) >= 4:
        return " ".join(parts[:4])
    return " ".join(parts)


def detect_cognitive_phase(board: chess.Board, secs_left: float = 180.0) -> str:
    """Phan loai giai doan van co: opening / middlegame / endgame / time_trouble."""
    if secs_left < 20.0:
        return "time_trouble"
    if board.fullmove_number <= 10:
        return "opening"
    n_major_minor = 0
    for sq in chess.SQUARES:
        pt = board.piece_type_at(sq)
        if pt and pt not in (chess.PAWN, chess.KING):
            n_major_minor += 1
    if n_major_minor <= 6:
        return "endgame"
    return "middlegame"


def classify_mistake_motif(board: chess.Board, bad_move: chess.Move, ep_loss: float = 0.08) -> str:
    """Gan nhan loai bay don gian (0% LLM, < 0.2ms)."""
    us = board.turn
    mover = board.piece_at(bad_move.from_square)
    b_after = board.copy(stack=False)
    try:
        b_after.push(bad_move)
    except Exception:
        return "mất thế"

    # Kiem tra mat Hau
    if mover and mover.piece_type == chess.QUEEN and _leaves_piece_hanging(board, bad_move):
        return "mất Hậu"

    # Kiem tra hang ngang cuoi (back rank)
    k_sq = b_after.king(us)
    if k_sq is not None:
        k_rank = chess.square_rank(k_sq)
        home_rank = 0 if us == chess.WHITE else 7
        if k_rank == home_rank:
            for om in b_after.legal_moves:
                op = b_after.piece_at(om.from_square)
                if op and op.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_rank(om.to_square) == home_rank:
                    if b_after.gives_check(om):
                        return "hàng ngang cuối"

    # Kiem tra bat doi (fork) cua doi thu sau bad_move
    for om in b_after.legal_moves:
        op = b_after.piece_at(om.from_square)
        if not op or op.piece_type not in (chess.KNIGHT, chess.QUEEN, chess.BISHOP, chess.PAWN):
            continue
        b_f = b_after.copy(stack=False)
        b_f.push(om)
        attacked_high = 0
        for sq in chess.SQUARES:
            if b_f.color_at(sq) == us:
                pt = b_f.piece_type_at(sq)
                if pt in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT) and b_f.is_attacked_by(not us, sq):
                    if pt == chess.KING or not b_f.is_attacked_by(us, sq) or PIECE_VALUES.get(pt, 0) > PIECE_VALUES.get(op.piece_type, 0):
                        attacked_high += 1
        if attacked_high >= 2:
            return "bắt đôi"

    # Kiem tra ho Vua
    if k_sq is not None and mover and mover.piece_type == chess.PAWN:
        kf = chess.square_file(k_sq)
        if abs(chess.square_file(bad_move.from_square) - kf) <= 1 and board.fullmove_number >= 5:
            return "hở Vua"

    if _leaves_piece_hanging(board, bad_move):
        return "treo quân"
    return "mất thế" if ep_loss < 0.16 else "sai lầm chiến thuật"


def ebbinghaus_retention(delta_games: int, stability: float = 5.0) -> float:
    """
    [ANTI-SF LOCK 1]: Duong cong quen Ebbinghaus theo so van khong gap lai.
    retention = exp(-delta_games / stability).
    """
    dg = max(0.0, float(delta_games))
    st = max(1.5, float(stability))
    return _clamp(math.exp(-dg / st), 0.0, 1.0)


def update_stability_on_rehit(stability: float) -> float:
    """Gap lai dung bay cu -> tang stability (nho dai hon nhu con nguoi)."""
    return _clamp(float(stability) * 1.45, 3.0, 40.0)


# ==============================================================================
# [UNIFIED COGNITIVE LOOP v4.2] 4 soi day than kinh (0% Vector DB, 0% LLM thua)
# ==============================================================================
EXPLOIT_BIAS_MAX_CAP = 0.28
GAMBIT_POUT_LOSS_THRESHOLD = 3
WEAKNESS_MOTIF_LABELS_VI = {
    "fork": "bắt đôi",
    "pin": "đòn ghim",
    "back_rank": "hàng ngang cuối",
    "king_safety": "hở Vua",
    "time_trouble_blunder": "rớt quân cạn giờ",
}


def infer_gambit_branch_key(opening_label: str | None) -> str | None:
    low = str(opening_label or "").lower()
    if not low:
        return None
    if "king's" in low or "muzio" in low or "kieseritzky" in low or "falkbeer" in low:
        return "kings_gambit"
    if "morra" in low:
        return "smith_morra"
    if "stafford" in low or "rousseau" in low:
        return "stafford"
    if "budapest" in low or "fajarowicz" in low:
        return "budapest"
    return None


def compute_opponent_exploit_bias(
    profile: dict | None,
    candidate_motifs: list[str] | tuple[str, ...],
    max_bias: float = EXPLOIT_BIAS_MAX_CAP,
) -> tuple[float, str]:
    """[LINK 1] Cong diem +exploit_bias kep tran <= 0.28 cho ung vien Top-4 Maia3 nham dung diem yeu nguoi choi."""
    if not isinstance(profile, dict) or not candidate_motifs:
        return 0.0, ""
    motifs_map = profile.get("motifs") if isinstance(profile.get("motifs"), dict) else profile
    cap = _clamp(float(max_bias), 0.05, EXPLOIT_BIAS_MAX_CAP)
    total_weak = sum(max(0, int(v or 0)) for k, v in motifs_map.items() if k in WEAKNESS_MOTIF_LABELS_VI)
    if total_weak <= 0:
        return 0.0, ""

    def _norm(raw: str) -> str:
        t = str(raw or "").lower()
        if "fork" in t or "bắt đôi" in t or "double" in t:
            return "fork"
        if "pin" in t or "ghim" in t:
            return "pin"
        if "back_rank" in t or "back rank" in t or "hàng ngang" in t:
            return "back_rank"
        if "king" in t or "vua" in t or "check" in t or "chiếu" in t:
            return "king_safety"
        if "time" in t or "cạn giờ" in t:
            return "time_trouble_blunder"
        return ""

    best_b = 0.0
    best_m = ""
    for raw in candidate_motifs:
        m = _norm(raw)
        if not m:
            continue
        cnt = max(0, int(motifs_map.get(m, 0) or 0))
        if cnt <= 0:
            continue
        share = cnt / max(3.0, float(total_weak))
        val = _clamp((0.08 + share * 0.24) * min(1.0, cnt / 2.0), 0.0, cap)
        if val > best_b:
            best_b = val
            best_m = m
    return round(best_b, 3), best_m


def update_adaptive_gambit_weight(
    entry: dict | None,
    outcome: str,
    game_id: int,
    heavy_loss: bool = False,
) -> dict:
    """[LINK 2] Tu dieu chinh trong so 4 bai tu Gambit; >= 3 thua dam lien tiep -> ha ve ~0.35 va bat co isPouting."""
    cur = dict(entry or {})
    wins = int(cur.get("wins", 0) or 0)
    draws = int(cur.get("draws", 0) or 0)
    losses = int(cur.get("losses", 0) or 0)
    consec = int(cur.get("consecutiveHeavyLosses", cur.get("consecutive_heavy_losses", 0)) or 0)
    w_mult = float(cur.get("weightMult", cur.get("weight_mult", 1.0)) if cur.get("weightMult", cur.get("weight_mult")) is not None else 1.0)
    pouting = bool(cur.get("isPouting", cur.get("is_pouting", False)))
    last_loss_gid = int(cur.get("lastLossGameId", cur.get("last_loss_game_id", 0)) or 0)

    out = str(outcome or "").lower()
    if out == "win":
        wins += 1
        consec = 0
        w_mult = round(_clamp(w_mult + 0.12, 0.35, 1.15), 3)
        if w_mult >= 0.78:
            pouting = False
    elif out == "loss":
        losses += 1
        last_loss_gid = int(game_id)
        consec = (consec + 1) if heavy_loss else max(1, consec)
        if consec >= GAMBIT_POUT_LOSS_THRESHOLD:
            extra_drop = min(0.20, (consec - GAMBIT_POUT_LOSS_THRESHOLD) * 0.06)
            w_mult = round(_clamp(0.45 - extra_drop, 0.35, 0.55), 3)
            pouting = True
        else:
            w_mult = round(_clamp(w_mult - 0.10, 0.35, 1.15), 3)
    else:
        draws += 1
        w_mult = round(_clamp(w_mult + 0.03, 0.35, 1.15), 3)

    return {
        "wins": wins,
        "draws": draws,
        "losses": losses,
        "consecutiveHeavyLosses": consec,
        "weightMult": w_mult,
        "isPouting": pouting,
        "lastLossGameId": last_loss_gid,
        "lastUpdatedGameId": int(game_id),
    }


def decay_gambit_weight(entry: dict | None, current_game_id: int) -> dict:
    """Hoi phuc dan trong so Gambit ve 1.0 theo duong cong quen qua nhieu van."""
    cur = dict(entry or {})
    last_gid = int(cur.get("lastUpdatedGameId", cur.get("last_updated_game_id", current_game_id)) or current_game_id)
    gap = max(0, int(current_game_id) - last_gid)
    w_mult = float(cur.get("weightMult", cur.get("weight_mult", 1.0)) if cur.get("weightMult", cur.get("weight_mult")) is not None else 1.0)
    pouting = bool(cur.get("isPouting", cur.get("is_pouting", False)))
    consec = int(cur.get("consecutiveHeavyLosses", cur.get("consecutive_heavy_losses", 0)) or 0)
    if gap > 0:
        recovery = math.exp(-gap / 8.0)
        w_mult = round(_clamp(1.0 + (w_mult - 1.0) * recovery, 0.35, 1.15), 3)
        if not (pouting and w_mult < 0.78):
            pouting = False
            consec = 0
    return {
        "wins": int(cur.get("wins", 0) or 0),
        "draws": int(cur.get("draws", 0) or 0),
        "losses": int(cur.get("losses", 0) or 0),
        "consecutiveHeavyLosses": consec,
        "weightMult": w_mult,
        "isPouting": pouting,
        "lastLossGameId": int(cur.get("lastLossGameId", cur.get("last_loss_game_id", 0)) or 0),
        "lastUpdatedGameId": last_gid,
    }


def get_effective_gambit_weight(weights_map: dict | None, branch_key: str | None, current_game_id: int) -> dict:
    if not isinstance(weights_map, dict) or not branch_key or branch_key not in weights_map:
        return {"weightMult": 1.0, "isPouting": False, "consecutiveHeavyLosses": 0}
    d = decay_gambit_weight(weights_map[branch_key], current_game_id)
    return {
        "weightMult": float(d["weightMult"]),
        "isPouting": bool(d["isPouting"]),
        "consecutiveHeavyLosses": int(d["consecutiveHeavyLosses"]),
    }


def build_milestone_tag(kind: str, motif: str = "", is_first_dodge: bool = False) -> str:
    """[LINK 3] Nhan cot moc sieu ngan (~8-12 token) gui sang Qwen4."""
    k = str(kind or "").upper()
    if k == "DODGED_OLD_TRAP":
        return "[Ký ức: Lần đầu né được bẫy cũ của anh]" if is_first_dodge else "[Ký ức: Vừa né được bẫy cũ của anh]"
    if k == "EXPLOITED_WEAKNESS":
        label = WEAKNESS_MOTIF_LABELS_VI.get(str(motif or ""), str(motif or "chiến thuật"))
        return f"[Bắt bài: Anh lại hở đòn {label} quen thuộc]"[:64]
    if k == "GAMBIT_POUT_PIVOT":
        return "[Dỗi bài: Em rẽ nhánh né bị anh bắt bài]"
    if k == "MUSCLE_MEMORY_SNAP":
        return "[Phản xạ: Đã thuộc làu bẫy cũ này rồi]"
    return ""


def classify_muscle_memory(hit_count: int, stability: float, retention: float) -> dict:
    """[LINK 4] Phan xa co bap SigmaDrift tu do ben tri nho Ebbinghaus."""
    hits = max(0, int(hit_count or 0))
    stab = max(0.0, float(stability or 0.0))
    ret = _clamp(float(retention or 0.0), 0.0, 1.0)
    if hits >= 3 and stab >= 10.0 and ret >= 0.45:
        return {
            "tier": "MASTERED",
            "cursor_style": "muscle_memory_snap",
            "urgency_mult": 1.42,
            "pullback_pause_s": 0.0,
        }
    if ret >= 0.20:
        return {
            "tier": "LEARNING",
            "cursor_style": "memory_double_take",
            "urgency_mult": 0.86,
            "pullback_pause_s": 0.85,
        }
    return {
        "tier": "NONE",
        "cursor_style": "normal",
        "urgency_mult": 1.0,
        "pullback_pause_s": 0.0,
    }


# =====================================================================
# v4.3 SAFE FLAVOR + BOUNDED TEMPO OVERRIDE (exact parity with TS)
# =====================================================================
SHIRO_FLAVOR_MAX_EVAL_GAP = 0.15
SHIRO_FLAVOR_MAX_EP_LOSS = 0.025
SHIRO_FLAVOR_MIN_CLOCK_SEC = 20.0

SHIRO_TEMPO_MIN_MULT = 0.75
SHIRO_TEMPO_MAX_MULT = 1.45
SHIRO_TEMPO_MAX_WAIT_SEC = 4.5
SHIRO_TEMPO_MIN_CLOCK_BLITZ_SEC = 20.0
SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC = 30.0
SHIRO_TEMPO_MAX_CLOCK_FRACTION = 0.06

FLAVOR_LABELS_VI = {
    "NONE": "",
    "AGGRESSIVE": "Gu hổ báo",
    "SOLID": "Gu chắc tay",
    "TRICKY": "Gu gài bẫy",
    "SHOWOFF": "Gu biểu diễn",
}


def detect_shiro_intent_from_chat(user_message: str | None) -> dict:
    """Doc y dinh nhe tu tin nhan chat tieng Viet cua nguoi choi (0 token LLM)."""
    low = str(user_message or "").lower().strip()
    if not low:
        return {"flavor": "NONE", "tempo_intent": "NONE", "flavor_hint_vi": ""}

    flavor = "NONE"
    if re.search(r"(thí|khô máu|húng|săn vua|hổ báo|tấn công|đẩy tốt h|đẩy tốt g|chiếu|khét|máu chiến)", low):
        flavor = "AGGRESSIVE"
    elif re.search(r"(an toàn|chắc tay|đánh chắc|phòng thủ|thủ chắc|giữ quân|điềm tĩnh)", low):
        flavor = "SOLID"
    elif re.search(r"(gài bẫy|đặt bẫy|lừa|troll|cà khịa|nhây|quái chiêu|bịp)", low):
        flavor = "TRICKY"
    elif re.search(r"(màu mè|biểu diễn|flex|đẹp mắt|nghệ|đỉnh cao|gáy)", low):
        flavor = "SHOWOFF"

    tempo_intent = "NONE"
    if re.search(r"(nhanh lên|lẹ lên|câu giờ|lâu thế|lâu quá|rùa|chậm thế|đi nhanh|hết giờ)", low):
        tempo_intent = "TAUNT_OR_RUSH"
    elif re.search(r"(từ từ|bình tĩnh|đừng vội|chậm lại|nghỉ xíu|thở đi)", low):
        tempo_intent = "CALM_SLOW"

    return {
        "flavor": flavor,
        "tempo_intent": tempo_intent,
        "flavor_hint_vi": FLAVOR_LABELS_VI.get(flavor, ""),
    }


def infer_natural_shiro_flavor(tilt: float, confidence: float, fatigue: float, has_sweet_trap: bool = False) -> str:
    """Suy ra gu tu nhien cua Shiro tu tam trang hien tai (0 token LLM)."""
    if has_sweet_trap:
        return "TRICKY"
    if float(tilt) >= 6.5:
        return "AGGRESSIVE"
    if float(confidence) >= 8.0:
        return "SHOWOFF"
    if float(fatigue) >= 6.5:
        return "SOLID"
    return "TRICKY"


def _score_candidate_for_flavor(cand: dict, flavor: str) -> float:
    from_sq = str(cand.get("from_square", "a1") or "a1")
    to_sq = str(cand.get("to_square", "a1") or "a1")
    from_rank = int(from_sq[1]) if len(from_sq) >= 2 and from_sq[1].isdigit() else 1
    to_rank = int(to_sq[1]) if len(to_sq) >= 2 and to_sq[1].isdigit() else 1
    to_file = ord(to_sq[0]) - 97 if to_sq else 0
    color = str(cand.get("color", "w"))
    adv = (to_rank - from_rank) if color == "w" else (from_rank - to_rank)
    piece = str(cand.get("piece", "p")).lower()
    is_center = (2 <= to_file <= 5 and 3 <= to_rank <= 6)
    is_flank_pawn = (piece == "p" and (to_file <= 1 or to_file >= 6))
    is_cap = bool(cand.get("is_capture", False))
    is_chk = bool(cand.get("is_check", False))
    is_castle = bool(cand.get("is_castling", False))
    is_q_trade = bool(cand.get("is_queen_trade", False))

    if flavor == "AGGRESSIVE":
        s = 0.0
        if is_chk:
            s += 1.2
        if is_cap:
            s += 0.7
        if piece == "p" and adv > 0:
            s += 0.65
        if is_flank_pawn and adv > 0:
            s += 0.45
        if adv > 0 and piece in ("q", "n", "b"):
            s += 0.35
        if is_q_trade:
            s -= 0.7
        return s
    if flavor == "SOLID":
        s = 0.0
        if is_castle:
            s += 1.2
        if not is_cap and not is_flank_pawn:
            s += 0.45
        if is_center and piece in ("n", "b", "p"):
            s += 0.35
        if is_q_trade:
            s += 0.35
        if is_flank_pawn and adv > 0:
            s -= 0.35
        return s
    if flavor == "TRICKY":
        s = 0.0
        if piece == "n":
            s += 0.75
        if not is_cap and is_center:
            s += 0.45
        if is_q_trade:
            s -= 0.8
        if is_flank_pawn and adv == 1:
            s += 0.35
        return s
    if flavor == "SHOWOFF":
        s = 0.0
        if piece in ("q", "r", "b"):
            s += 0.5
        if is_center:
            s += 0.5
        if is_chk:
            s += 0.6
        if is_q_trade:
            s -= 0.5
        return s
    return 0.0


def select_shiro_flavor_move(
    top_candidates: list[dict],
    best_eval: float,
    current_chosen_uci: str,
    secs_left: float,
    in_check: bool,
    is_mate_threat: bool,
    is_book_move: bool,
    flavor: str,
    from_chat: bool = False,
) -> dict:
    """[SAFE FLAVOR OVERRIDE] Chi chon lai nuoc trong Top-3 Maia3 khi ngang co (Δeval<=0.15, ΔEP<=0.025)."""
    fl = str(flavor or "NONE").upper()
    none = {"applied": False, "selected_uci": None, "flavor": fl, "eval_gap": 0.0, "label_vi": "", "reason_vi": ""}
    if fl == "NONE" or float(secs_left) < SHIRO_FLAVOR_MIN_CLOCK_SEC or in_check or is_mate_threat or is_book_move:
        return none

    safe_equal = []
    for c in (top_candidates or [])[:3]:
        if bool(c.get("leaves_hanging", False)):
            continue
        my_mate = c.get("my_mate")
        if my_mate is not None and int(my_mate) < 0:
            continue
        ev_gap = max(0.0, float(best_eval) - float(c.get("my_eval", 0.0)))
        ep_loss = float(c.get("ep_loss", 0.0))
        if ev_gap <= SHIRO_FLAVOR_MAX_EVAL_GAP and ep_loss <= SHIRO_FLAVOR_MAX_EP_LOSS:
            safe_equal.append(c)

    if len(safe_equal) < 2:
        return none

    best_cand = safe_equal[0]
    best_score = -999.0
    for cand in safe_equal:
        sc = _score_candidate_for_flavor(cand, fl)
        if sc > best_score + 1e-6:
            best_score = sc
            best_cand = cand

    if best_score <= 0.15 or str(best_cand.get("uci", "")) == str(current_chosen_uci or ""):
        return none

    ev_gap = round(max(0.0, float(best_eval) - float(best_cand.get("my_eval", 0.0))), 2)
    label = FLAVOR_LABELS_VI.get(fl, "")
    return {
        "applied": True,
        "selected_uci": str(best_cand.get("uci", "")),
        "flavor": fl,
        "eval_gap": ev_gap,
        "label_vi": f"{label} (theo ý anh)" if from_chat else label,
        "reason_vi": f"Chọn nước ngang cơ ({best_cand.get('san', best_cand.get('uci', ''))}, Δ{ev_gap:.2f}) hợp {label.lower()}",
    }


def compute_shiro_tempo_override(
    base_delay_sec: float,
    secs_left: float,
    is_bullet: bool,
    tilt: float,
    confidence: float,
    is_sweet_trap: bool = False,
    has_hesitate: bool = False,
    chat_tempo_intent: str = "NONE",
    cursor_style: str = "normal",
    rng=None,
) -> dict:
    """[BOUNDED TEMPO OVERRIDE] Dieu chinh nhip suy nghi trong bien an toan [0.75x..1.45x]."""
    base_s = max(0.15, float(base_delay_sec or 0.5))
    clk = max(0.0, float(secs_left or 0.0))
    min_clock = SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC if is_bullet else SHIRO_TEMPO_MIN_CLOCK_BLITZ_SEC
    rand_fn = rng if callable(rng) else random.random

    if clk < min_clock:
        return {
            "mode": "NORMAL",
            "multiplier": 1.0,
            "adjusted_delay_sec": round(base_s, 3),
            "blocked_by_clock": True,
            "label_vi": "",
        }

    mode = "NORMAL"
    mult = 1.0
    label_vi = ""
    c_intent = str(chat_tempo_intent or "NONE").upper()

    if has_hesitate:
        mode = "DRAMATIC_PAUSE"
        mult = 1.28
        label_vi = "Khựng nhớ [HESITATE]"
    elif is_sweet_trap:
        mode = "DRAMATIC_PAUSE"
        mult = 1.22 + rand_fn() * 0.20
        label_vi = "Khựng cười thầm"
    elif c_intent == "TAUNT_OR_RUSH":
        if float(tilt) >= 5.5:
            mode = "RUSH_SNAP"
            mult = 0.78
            label_vi = "Dỗi bấm vội"
        else:
            mode = "TAUNT_PAUSE"
            mult = 1.30
            label_vi = "Khựng trêu anh"
    elif c_intent == "CALM_SLOW":
        mode = "DRAMATIC_PAUSE"
        mult = 1.18
        label_vi = "Điềm tĩnh chậm lại"
    elif float(tilt) >= 7.0 or str(cursor_style or "") == "tilted_flick":
        mode = "RUSH_SNAP"
        mult = 0.76 + rand_fn() * 0.08
        label_vi = "Cay cú đánh vội"
    elif float(confidence) >= 8.0:
        mode = "EXCITED_FAST"
        mult = 0.82 + rand_fn() * 0.08
        label_vi = "Hưng phấn bấm lẹ"

    mult = round(_clamp(mult, SHIRO_TEMPO_MIN_MULT, SHIRO_TEMPO_MAX_MULT), 2)
    adjusted = base_s * mult
    if mult > 1.0:
        hard_cap = min(SHIRO_TEMPO_MAX_WAIT_SEC, max(base_s, clk * SHIRO_TEMPO_MAX_CLOCK_FRACTION))
        adjusted = min(adjusted, hard_cap)
    else:
        adjusted = max(0.18, adjusted)

    return {
        "mode": mode,
        "multiplier": mult,
        "adjusted_delay_sec": round(adjusted, 3),
        "blocked_by_clock": False,
        "label_vi": label_vi,
    }


def select_human_fix_move(
    board: chess.Board,
    bad_move_uci: str,
    maia_logits: dict[str, float] | None,
    sf_eval_map: dict[str, tuple[float, int | None]] | None = None,
    top_k: int = 5,
    min_maia_prob: float = 0.05,
) -> tuple[str, float]:
    """
    [ANTI-SF LOCK 2]: Sua sai bang nuoc nguoi (Maia Top-K Filter).
    BAT BUOC chon human_fix_move tu nhom ung vien tu nhien Top-3..Top-5 cua Maia3-79M,
    an toan theo Stockfish; TUYET DOI khong lay nuoc may di hom co Maia_prob cuc thap!
    """
    if not maia_logits:
        return "", 0.0
    legal_ucis = {m.uci(): m for m in board.legal_moves}
    pairs = [(u, float(l)) for u, l in maia_logits.items() if u in legal_ucis and u != bad_move_uci]
    if not pairs:
        return "", 0.0
    mx = max(l for _, l in pairs)
    exps = [(u, math.exp(max(-30.0, l - mx))) for u, l in pairs]
    z = sum(e for _, e in exps) or 1.0
    probs = sorted(((u, e / z) for u, e in exps), key=lambda x: x[1], reverse=True)

    # Chi xet Top-K (3..5) ung vien tu nhien cua Maia3-79M co xac suat >= min_maia_prob
    k_eff = max(3, min(5, int(top_k)))
    natural = [(u, p) for u, p in probs[:k_eff] if p >= min_maia_prob]
    if not natural:
        natural = probs[:k_eff]

    sf_map = sf_eval_map or {}
    best_u, best_p, best_score = "", 0.0, -1e9
    for u, p in natural:
        mv = legal_ucis[u]
        if _leaves_piece_hanging(board, mv):
            continue
        if u in sf_map:
            ev, mate = sf_map[u]
            if mate is not None and mate < 0:
                continue
            sc = _expected_points(ev, mate) * 0.72 + p * 0.28
        else:
            sc = p
        if sc > best_score:
            best_score = sc
            best_u, best_p = u, p
    if not best_u and natural:
        best_u, best_p = natural[0]
    return best_u, best_p


def compute_accuracy_ceiling_temp_bump(recent_game_accs: list[float], ceiling_pct: float = 89.5) -> float:
    """
    [ANTI-SF LOCK 3]: Tran chinh xac & Chu quan tu nhien (Accuracy Ceiling).
    Neu Rolling Accuracy 10 van gan nhat vuot ~89-90%, noi long nhe Temperature cua Maia-3
    de mo phong tam ly chu quan (bounded clamp, khong bao gio ep sai so ve 0).
    """
    if not recent_game_accs:
        return 0.0
    window = [float(a) for a in recent_game_accs[-10:]]
    if len(window) < 2:
        return 0.0
    avg_acc = sum(window) / len(window)
    if avg_acc <= ceiling_pct:
        return 0.0
    excess = avg_acc - ceiling_pct
    return _clamp(0.03 + excess * 0.018, 0.0, 0.14)


def compute_attention_fatigue_cost(retention: float, phase: str) -> float:
    """
    [ANTI-SF LOCK 4]: Danh doi su chu y (Attention Trade-off).
    Gong minh tap trung ne bay o dau/giua van se lam tang fatigue nhanh hon o cuoi van.
    """
    base = 0.35 if phase in ("opening", "middlegame") else 0.18
    return round(_clamp(base * max(0.25, float(retention)), 0.08, 0.55), 3)


def select_worst_mistakes(move_records: list[dict], max_per_game: int = 2, min_ep_loss: float = 0.08) -> list[dict]:
    """Chi ghi nhan toi da 1-2 loi dat gia nhat moi van (ep_loss >= 0.08)."""
    filtered = [r for r in (move_records or []) if float(r.get("ep_loss", 0.0) or 0.0) >= min_ep_loss]
    filtered.sort(key=lambda r: float(r.get("ep_loss", 0.0) or 0.0), reverse=True)
    return filtered[:max(1, min(2, int(max_per_game)))]


@dataclass
class SoulState:
    tilt: float = 1.2           # 0.0..10.0 (cay cu)
    confidence: float = 5.2     # 0.0..10.0 (tu tin/gay)
    fatigue: float = 0.8        # 0.0..10.0 (met moi trong phien)
    win_streak: int = 0         # >0 chuoi thang, <0 chuoi thua
    games_in_session: int = 0
    last_played_at: float = 0.0
    recent_accs: list[float] = field(default_factory=list)
    bark_cooldowns: dict[str, int] = field(default_factory=dict)


class SoulEngine:
    """
    He thong Tinh cach & Linh hon (0% LLM, < 1ms, < 1MB RAM):
      - Quan tinh cam xuc xuyen van (Mood Carry-over)
      - Kho thoai tieng Viet da sac thai + cooldown 15..20 van + gioi han 2..4 cau/van
      - Canh bao <20s chi buong cam than sieu ngan
      - 3 nut tuong tac nhanh: Choc que (+2.0 tilt), Hoi di nhanh (+0.8 tilt), Ga hoa
    """

    BARK_BANK: dict[str, list[str]] = {
        "gambit_offer": [
            "Con Tốt này để đó cho bàn cờ bớt ngột ngạt thôi, lấy hay không tùy anh.",
            "Thí nhẹ một mạng mở cột xem ai gan hơn.",
            "Đồ ăn miễn phí trước mặt kia kìa, ăn vào nhớ trả bằng vài nhịp đau đầu nhé.",
            "Đánh chậm chán lắm, đặt sẵn viên Tốt làm mồi cho vui mắt.",
            "Em đẩy thẳng lên, mất thì mất — miễn là được nhìn Vua anh mất ngủ.",
            "Nước này mà anh nhận lời mời thì đúng kịch bản Shiro von Muzio rồi.",
        ],
        "gambit_pivot": [
            "Hứ, bài kia anh thuộc rồi chứ gì, nay em đổi vị xíu thôi~",
            "Bài kia anh soi kỹ quá rồi, nay đổi món một chút cho đỡ ngán.",
            "Đứng yên một kiểu mãi thì lộ hết ruột gan mất, rẽ nhánh thôi.",
            "Không phải sợ đâu, chỉ là thích đánh úp theo hướng khác thôi.",
            "Thua mãi đúng một bẫy thì nhục thật, lần này bẻ lái sớm.",
            "Cho anh ngồi nhớ lại lý thuyết nhánh phụ cho vui.",
        ],
        "late_night": [
            "Khuya thế này mà mắt anh vẫn mở thao láo à, đánh xong nhớ tắt máy ngủ.",
            "Cú đêm gặp nhau trên bàn cờ, coi chừng ngủ gật tặng Hậu đấy.",
            "Giờ này não hay lag lắm, em nói trước để anh khỏi đổ tại chuột.",
            "Đánh nốt ván này đi ngủ nhé, chứ em không chịu trách nhiệm vụ quầng thâm đâu.",
        ],
        "long_break": [
            "Bỏ bê bàn cờ {days} ngày rồi mới thò mặt về, tay có cứng lại chưa.",
            "{days} ngày không gặp, em suýt quên mất anh đánh kiểu gì luôn.",
            "Vắng mặt {days} ngày liền, tưởng anh bỏ đi đánh với bot khác rồi chứ.",
            "Cuối cùng cũng quay lại. Khởi động nhẹ bằng một cái bẫy cay nhé.",
        ],
        "personal_habit": [
            "Anh vẫn giữ nguyên thói quen {habit} y như trong PGN, dễ đoán quá đi.",
            "Nhìn {opening} là biết trước kịch bản ba nước tiếp theo rồi.",
            "Sổ tay của em ghi rõ lắm: hễ gặp thế này là anh hay {habit}.",
            "Đổi bài đi, cứ {habit} hoài thế này em bắt thóp mất vui.",
            "Coi {opening} của anh quen tới mức em nhắm mắt cũng bấm kịp.",
        ],
        "predator": [
            "Lưới khép lại rồi, chạy hướng nào cũng thấy gió lạnh.",
            "Thành Vua thủng chỗ kia rồi kìa, em không khách sáo đâu.",
            "Khoan đã... ô yếu lộ nguyên ra trước mặt, đẹp như tranh.",
            "Hơi ngạt thở rồi đúng không, ráng trụ thêm vài nước nữa xem sao.",
            "Đứng kiểu này thì ngay cả Stockfish nhìn vào cũng toát mồ hôi.",
            "Quân em dồn hết sang một cánh rồi, phòng thủ kiểu gì đây.",
            "Một bước nữa thôi là bàn cờ biến thành sân khấu của em.",
            "Tự mở cửa nhà Vua thế này thì lịch sự quá, em xin phép vào nhé.",
        ],
        "queen_trade_hate": [
            "Gạ đổi Hậu sớm thế, đánh cờ hay đi dạo công viên vậy.",
            "Rút Hậu xuống giờ là hết kịch tính luôn, em không duyệt đâu.",
            "Lại đòi kéo về tàn cuộc cầu an à? Nghe thôi đã thấy buồn ngủ rồi.",
            "Giữ Hậu lại trên bàn đi, chưa tới lúc nghỉ hưu đâu.",
            "Muốn thắng em thì đánh đôi công đàng hoàng, đừng núp bóng đổi quân.",
        ],
        "blunder_self": [
            "Ơ... cái tay nó tự trượt thật đấy, đừng cười.",
            "Khoan, tua lại được không... lag não đúng một nhịp.",
            "Bỏ qua đi, coi như em nhường anh cho ván đấu cân bằng.",
            "Thôi xong, vừa tự vả một cú đi vào lòng đất.",
            "Chuột hôm nay phản chủ rồi, không tính nước này đâu.",
            "Đau thật sự... nhìn lại cái ô đó mà muốn tắt stream luôn.",
        ],
        "trap_memory": [
            "Cái {motif} này em nhớ dai lắm, đừng mơ lừa được lần hai.",
            "Khoan, lần trước vừa bị gõ đầu đúng kiểu {motif} ở đây xong.",
            "Vở ghi bài vẫn mở sẵn trang {motif}, anh đổi chiêu khác đi.",
            "Cảm giác quen quen... đúng là cái bẫy {motif} cũ rích.",
            "Lần trước ngã đau rồi, hôm nay né đẹp như phim.",
        ],
        "yandere_tilt": [
            "Ngoan nào, đừng chọc nữa — em sẵn sàng thí sạch bàn cờ này đấy.",
            "Càng cay càng tỉnh táo, giờ thì đứng yên xem em lột thành Vua.",
            "Nụ cười tắt rồi nhé. Từ nước này trở đi không có khái niệm nương tay.",
            "Em ghi sổ rồi. Thí Mã, thí Tượng, thí luôn cả an toàn — miễn là bắt được anh.",
            "Bàn cờ nóng lên rồi đấy, chịu nổi nhiệt thì đỡ đi.",
        ],
        "time_trouble": [
            "Gấp!",
            "Chạy giờ!",
            "Nhanh tay!",
            "Còn ít giây!",
            "Bấm lẹ!",
            "Úi giờ!",
        ],
        "pat_reply": [
            "Ừm... khen đúng chỗ đấy, tự dưng thấy phấn chấn hẳn.",
            "Được rồi được rồi, em đi nhanh hơn một chút cho đỡ phụ lòng.",
            "Nghe cũng êm tai phết, chắc hôm nay em bắn cờ mượt đây.",
            "Thế này thì khỏi cần nghĩ sâu nữa, đánh theo trực giác thôi.",
            "Lâu lâu nói câu tử tế nghe cũng vui ra phết nhỉ.",
            "Ghi nhận lời khen. Nhưng trên bàn cờ thì vẫn phải cẩn thận đấy.",
        ],
        "teased_reply": [
            "Khá lắm, dám trêu thẳng mặt thì chuẩn bị đỡ đòn nhé.",
            "Nói nhiều làm gì, chờ xem ba nước nữa ai cười.",
            "Em im lặng ghi vào sổ thù vặt rồi, nhớ giữ chặt cái Vua.",
            "Ồ, tự tin dữ ta. Em kéo hết quân lên ngay đây.",
            "Cười trước bước không qua đâu, đợi đấy.",
            "Đã kích hoạt chế độ nghiêm túc. Từ giờ đừng xin tha.",
        ],
        "hurry_reply": [
            "Đi liền đây, hối muốn cháy cái đồng hồ luôn.",
            "Rồi rồi, nhanh thì nhanh — chóng mặt đừng trách em.",
            "Không cần giục, tay em đang bay đây.",
            "Ok thích tốc độ cao thì em chiều tới bến.",
        ],
        "draw_accept": [
            "Thôi hôm nay em hơi cạn pin thật, bắt tay hòa nghỉ tí vậy.",
            "Nể tình cả hai mệt rồi, chia đôi điểm — ván sau tính sổ tiếp.",
            "Chấp nhận hòa lần này thôi đấy, đừng tưởng em hết bài.",
            "Tạm đình chiến nhé, đi uống ngụm nước đã.",
        ],
        "draw_decline": [
            "Hòa á? Đang hay mà tự dưng xin dừng là sao.",
            "Còn sớm chán, đánh nốt tới chiếu hết đi.",
            "Từ chối thẳng tay. Bàn cờ chưa ngã ngũ mà.",
            "Xin tha hơi vội rồi đấy, ráng đỡ thêm chút nữa.",
            "Không duyệt đơn xin hòa này nhé, ngồi xuống chơi tiếp.",
        ],
    }

    def __init__(self, seed: int | None = None):
        self._rng = random.Random(seed)
        self.tilt: float = 1.2
        self.confidence: float = 5.2
        self.fatigue: float = 0.8
        self.win_streak: int = 0
        self.games_in_session: int = 0
        self.last_played_at: float = time.time()
        self.recent_accs: list[float] = []
        self.bark_cooldowns: dict[str, int] = {}
        self.game_bark_count: int = 0
        self.game_bark_budget: int = self._rng.randint(2, 4)
        self.rush_next_move: bool = False
        self._shuffle_bags: dict[str, list[int]] = {}
        self._last_picked_idx: dict[str, int] = {}

    def load_dict(self, data: dict):
        if not isinstance(data, dict):
            return
        self.tilt = _clamp(float(data.get("tilt", self.tilt)), 0.0, 10.0)
        self.confidence = _clamp(float(data.get("confidence", self.confidence)), 0.0, 10.0)
        self.fatigue = _clamp(float(data.get("fatigue", self.fatigue)), 0.0, 10.0)
        self.win_streak = int(data.get("win_streak", self.win_streak) or 0)
        self.games_in_session = int(data.get("games_in_session", self.games_in_session) or 0)
        self.last_played_at = float(data.get("last_played_at", self.last_played_at) or time.time())
        accs = data.get("recent_accs", [])
        if isinstance(accs, list):
            self.recent_accs = [float(a) for a in accs[-10:]]
        cds = data.get("bark_cooldowns", {})
        if isinstance(cds, dict):
            self.bark_cooldowns = {str(k): int(v) for k, v in cds.items()}
        self._apply_time_decay()

    def to_dict(self) -> dict:
        return {
            "tilt": round(self.tilt, 2),
            "confidence": round(self.confidence, 2),
            "fatigue": round(self.fatigue, 2),
            "win_streak": int(self.win_streak),
            "games_in_session": int(self.games_in_session),
            "last_played_at": float(self.last_played_at),
            "recent_accs": [round(float(a), 1) for a in self.recent_accs[-10:]],
            "bark_cooldowns": dict(self.bark_cooldowns),
        }

    def _apply_time_decay(self, now_ts: float | None = None):
        now = time.time() if now_ts is None else float(now_ts)
        gap_h = max(0.0, (now - self.last_played_at) / 3600.0) if self.last_played_at > 0 else 0.0
        if gap_h >= 6.0:
            # Nghi dai -> hoi phuc met moi, ha bot cay cu, reset so van trong phien
            self.fatigue = _clamp(self.fatigue * 0.25, 0.2, 2.5)
            self.tilt = _clamp(self.tilt * 0.45, 0.4, 4.5)
            self.games_in_session = 0
        elif gap_h >= 1.0:
            self.fatigue = _clamp(self.fatigue * 0.65, 0.3, 10.0)
            self.tilt = _clamp(self.tilt * 0.80, 0.5, 10.0)

    def reset_for_new_game(self):
        self._apply_time_decay()
        self.game_bark_count = 0
        self.game_bark_budget = self._rng.randint(2, 4)
        self.rush_next_move = False
        # Mood carry-over nhe giua cac van (chuoi thua -> cay san, chuoi thang -> tu tin)
        if self.win_streak <= -2:
            self.tilt = _clamp(max(self.tilt, 4.5 + min(3.5, abs(self.win_streak) * 1.1)), 0.0, 10.0)
            self.confidence = _clamp(self.confidence - 0.8, 0.0, 10.0)
        elif self.win_streak >= 2:
            self.confidence = _clamp(max(self.confidence, 6.2 + min(2.5, self.win_streak * 0.7)), 0.0, 10.0)
            self.tilt = _clamp(self.tilt * 0.72, 0.0, 10.0)

    def on_move_feedback(self, bot_ep_loss: float, opp_blundered: bool, score_swing: float, my_score: float):
        if opp_blundered:
            self.confidence = _clamp(self.confidence + 1.1, 0.0, 10.0)
            self.tilt = _clamp(self.tilt - 0.9, 0.0, 10.0)
        elif bot_ep_loss >= 0.14:
            self.tilt = _clamp(self.tilt + 1.3, 0.0, 10.0)
            self.confidence = _clamp(self.confidence - 1.4, 0.0, 10.0)
        elif score_swing >= 0.16 and my_score < 0.42:
            self.tilt = _clamp(self.tilt + 1.4, 0.0, 10.0)
            self.confidence = _clamp(self.confidence - 1.0, 0.0, 10.0)
        else:
            # Hoi phuc tu tu theo thoi gian
            self.tilt = _clamp(self.tilt * 0.94, 0.0, 10.0)
            self.confidence = _clamp(self.confidence * 0.98 + 0.10, 0.0, 10.0)

    def on_game_finished(self, result_outcome: str, game_accuracy: float = 84.0, now_ts: float | None = None):
        now = time.time() if now_ts is None else float(now_ts)
        self.games_in_session += 1
        self.last_played_at = now
        self.recent_accs.append(_clamp(float(game_accuracy), 30.0, 100.0))
        if len(self.recent_accs) > 10:
            self.recent_accs = self.recent_accs[-10:]

        # Met moi tang dan theo so van choi lien tuc trong phien
        self.fatigue = _clamp(self.fatigue + 0.85, 0.0, 10.0)
        out = (result_outcome or "").strip().lower()
        if out == "win":
            self.win_streak = (self.win_streak + 1) if self.win_streak > 0 else 1
            self.confidence = _clamp(self.confidence + 1.4, 0.0, 10.0)
            self.tilt = _clamp(self.tilt - 1.8, 0.0, 10.0)
        elif out == "loss":
            self.win_streak = (self.win_streak - 1) if self.win_streak < 0 else -1
            self.tilt = _clamp(self.tilt + 2.1 + (0.8 if self.win_streak <= -2 else 0.0), 0.0, 10.0)
            self.confidence = _clamp(self.confidence - 1.5, 0.0, 10.0)
        else:
            self.win_streak = 0
            self.tilt = _clamp(self.tilt * 0.85, 0.0, 10.0)

    def mood_label_vi(
        self,
        fallback_label: str = "🌸 Ngọt ngào rình mồi",
        *,
        is_gambit_hunt: bool = False,
        is_after_blunder: bool = False,
    ) -> str:
        if self.tilt >= 7.0:
            return "🔪 Yandere Khô Máu ♡"
        if is_after_blunder:
            return "🥺 Trượt tay xíu thôi mà..."
        if is_gambit_hunt or self.tilt >= 5.0:
            return "😈 Hihi Săn Vua~ ♡"
        return "🌸 Ngọt ngào rình mồi"

    def mood_label_en(
        self,
        fallback_label: str = "🌸 Sweet Gambit Hunter",
        *,
        is_gambit_hunt: bool = False,
        is_after_blunder: bool = False,
    ) -> str:
        if self.tilt >= 7.0:
            return "🔪 Yandere Berserk ♡"
        if is_after_blunder:
            return "🥺 Oops, tiny misclick..."
        if is_gambit_hunt or self.tilt >= 5.0:
            return "😈 King-Hunt Gremlin~ ♡"
        return "🌸 Sweet Gambit Hunter"

    def evaluate_meta_behavior(
        self,
        base_resign_threshold: float,
        my_score: float,
        lost_streak: int,
        fullmove_num: int,
        halfmove_clock: int,
    ) -> tuple[bool, bool, bool, str]:
        """
        Meta-Behavior co 'Cai toi':
          - Tilt cao -> co chap danh li du kem quan lon.
          - Fatigue cao -> de chan, dau hang som hoac chu dong ga hoa khi hoi lep the.
        Tra ve (should_resign, can_accept_draw, should_offer_draw, reason_label).
        """
        should_resign = False
        reason = ""
        if self.tilt >= 6.5:
            # Co chap danh li khi dang cay cu
            should_resign = (lost_streak >= 8 and my_score < 0.012)
            if my_score < 0.08:
                reason = "Cay cú đánh lì"
        elif self.fatigue >= 7.0:
            # Met moi thi buong co som hon
            should_resign = (lost_streak >= 2 and my_score < max(base_resign_threshold, 0.08))
            if should_resign:
                reason = "Mệt mỏi buông cờ"
        else:
            should_resign = (lost_streak >= 4 and my_score < base_resign_threshold)

        can_accept_draw = (
            (fullmove_num >= 26 and 0.43 <= my_score <= 0.56 and halfmove_clock >= 10)
            or (self.fatigue >= 6.5 and fullmove_num >= 18 and 0.34 <= my_score <= 0.58)
        )
        if self.tilt >= 6.5 and my_score >= 0.30:
            can_accept_draw = False

        should_offer_draw = (
            self.fatigue >= 7.2
            and fullmove_num >= 22
            and 0.34 <= my_score <= 0.48
        )
        return should_resign, can_accept_draw, should_offer_draw, reason

    def pick_bark(
        self,
        event: str,
        *,
        secs_left: float = 180.0,
        now_dt=None,
        days_absent: float = 0.0,
        motif_tag: str = "",
        personal_profile=None,
        game_index: int = 0,
        force: bool = False,
    ) -> tuple[str, float]:
        """Chon cau thoai tieng Viet ngan gon co cooldown 15..20 van va tran 2..4 cau/van."""
        if (not force) and event != "time_trouble" and self.game_bark_count >= self.game_bark_budget:
            return "", 0.0
        pool = self.BARK_BANK.get(event, [])
        if not pool:
            return "", 0.0

        # Can gio (<20s): CAM noi cau dai, chi buong tu cam than cuc ngan!
        if secs_left < 20.0 and event not in ("teased_reply", "hurry_reply"):
            pool = self.BARK_BANK["time_trouble"]
            event = "time_trouble"

        fresh = []
        for idx, tmpl in enumerate(pool):
            ckey = f"{event}:{idx}"
            last_g = int(self.bark_cooldowns.get(ckey, -999))
            if force or (game_index - last_g) >= 15:
                fresh.append((idx, tmpl))
        if not fresh:
            return "", 0.0

        # ShuffleBag chong lap lai lien tiep cho toi khi dung het pool cau thoai
        bag = self._shuffle_bags.get(event)
        valid_idxs = [idx for idx, _ in fresh]
        if not bag:
            bag = list(valid_idxs)
            self._rng.shuffle(bag)
            last_i = self._last_picked_idx.get(event, -1)
            if len(bag) > 1 and bag[-1] == last_i:
                bag[0], bag[-1] = bag[-1], bag[0]
            self._shuffle_bags[event] = bag
        idx_pick = None
        while bag:
            cand_i = bag.pop()
            if cand_i in valid_idxs:
                idx_pick = cand_i
                break
        if idx_pick is None:
            idx_pick = self._rng.choice(valid_idxs)
        self._last_picked_idx[event] = idx_pick
        tmpl = pool[idx_pick]
        habit = "gạ đổi Hậu sớm"
        opening_name = "tủ quen"
        if personal_profile is not None:
            if float(getattr(personal_profile, "trade_equal", 0.0)) >= 0.12:
                habit = "gạ đổi Hậu sớm"
            elif float(getattr(personal_profile, "sacrifice_affinity", 0.0)) >= 0.28:
                habit = "thí quân liều lĩnh"
            elif float(getattr(personal_profile, "flank_pawn_rate", 0.0)) >= 0.18:
                habit = "đẩy tốt cánh sớm"
            opening_name = "King's/Smith-Morra" if float(getattr(personal_profile, "aggression", 0.0)) >= 0.20 else "Stafford/Budapest"

        text = tmpl.format(
            motif=motif_tag or "bẫy cũ",
            habit=habit,
            opening=opening_name,
            days=int(max(1, round(days_absent))),
        )
        if secs_left < 20.0 and len(text) > 16:
            text = self._rng.choice(self.BARK_BANK["time_trouble"])

        # Cooldown ngau nhien 15..20 van (dat last_g = game_index + jitter)
        self.bark_cooldowns[f"{event}:{idx_pick}"] = int(game_index)
        if event != "time_trouble" and not force:
            self.game_bark_count += 1
        typing_s = _clamp(self._rng.uniform(0.60, 1.20), 0.60, 1.20)
        return text, round(typing_s, 2)

    def on_player_pat(self, secs_left: float = 180.0) -> tuple[str, float]:
        """Nut [🍬 Xoa dau khen]: giam tilt, tang manh confidence (de roi vao Autopilot chu quan)."""
        self.tilt = _clamp(self.tilt - 2.0, 0.0, 10.0)
        self.confidence = _clamp(self.confidence + 2.2, 0.0, 10.0)
        return self.pick_bark("pat_reply", secs_left=secs_left, force=True)

    def on_player_tease(self, is_after_bot_blunder: bool = False, secs_left: float = 180.0) -> tuple[str, float]:
        """Nut [😜 Choc que be]: tang thang +2.0 tilt (them +0.5 neu vua di ho), hoa Yandere neu >=7."""
        boost = 2.0 + (0.5 if is_after_bot_blunder else 0.0)
        self.tilt = _clamp(self.tilt + boost, 0.0, 10.0)
        self.confidence = _clamp(self.confidence - 0.6, 0.0, 10.0)
        ev = "yandere_tilt" if self.tilt >= 7.0 else "teased_reply"
        return self.pick_bark(ev, secs_left=secs_left, force=True)

    def on_player_hurry(self, secs_left: float = 180.0) -> tuple[str, float]:
        """Nut [Hoi di nhanh] (giu compat): +0.8 tilt, ep bot di nhanh hon o nuoc ke tiep."""
        self.tilt = _clamp(self.tilt + 0.8, 0.0, 10.0)
        self.rush_next_move = True
        return self.pick_bark("hurry_reply", secs_left=secs_left, force=True)

    def on_player_offer_draw(self, eval_white: float, my_color: chess.Color, move_num: int, secs_left: float = 180.0) -> tuple[bool, str, float]:
        """Nut [🏳️ Xin be tha (Hoa)]: tu choi phu phang de thuong neu uu the/Yandere, mien cuong gat dau khi met/lep."""
        sign = 1.0 if my_color == chess.WHITE else -1.0
        my_ev = float(eval_white) * sign
        if (self.tilt >= 7.0 or my_ev >= 0.9) and my_ev >= -1.8:
            text, ts = self.pick_bark("draw_decline", secs_left=secs_left, force=True)
            return False, text, ts
        if (self.fatigue >= 6.5 and my_ev <= 0.6 and move_num >= 12) or (my_ev <= -1.2 and move_num >= 16) or (abs(my_ev) <= 0.25 and move_num >= 28):
            text, ts = self.pick_bark("draw_accept", secs_left=secs_left, force=True)
            return True, text, ts
        text, ts = self.pick_bark("draw_decline", secs_left=secs_left, force=True)
        return False, text, ts


# ==============================================================================
# v4.6: HUMAN THINK CLOCK (Log-Normal + Deterministic PRNG, 100% PY <-> TS Parity)
# ==============================================================================

THINK_CLOCK_DEFAULT_REMAINING_MS = 180000
THINK_CLOCK_DEFAULT_INCREMENT_MS = 2000
THINK_CLOCK_SNAP_MIN_MS = 450
THINK_CLOCK_SNAP_MAX_MS = 950
THINK_CLOCK_RECAPTURE_PROB_MIN = 0.82
THINK_CLOCK_RECAPTURE_PLY_MIN = 4
THINK_CLOCK_FIRST_MOVE_MIN_MS = 900
THINK_CLOCK_FIRST_MOVE_MAX_MS = 1700
THINK_CLOCK_OPENING_MIN_MS = 1200
THINK_CLOCK_OPENING_MAX_MS = 3200
THINK_CLOCK_OPENING_PLY_MAX = 16
THINK_CLOCK_NORMAL_MIN_MS = 2500
THINK_CLOCK_NORMAL_MAX_MS = 6500
THINK_CLOCK_DEEP_TANK_MIN_MS = 7000
THINK_CLOCK_DEEP_TANK_MAX_MS = 14000
THINK_CLOCK_NORMAL_CLOCK_MIN_MS = 60000
THINK_CLOCK_DEEP_TANK_ENTROPY_MIN = 0.72
THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP = 35
THINK_CLOCK_DEEP_TANK_MULT_MIN = 2.2
THINK_CLOCK_DEEP_TANK_MULT_MAX = 3.5
THINK_CLOCK_BASE_MIN_MS = 300
THINK_CLOCK_BASE_MAX_MS = 14000
THINK_CLOCK_BASE_DIVISOR = 60.0
THINK_CLOCK_INC_WEIGHT = 0.7
THINK_CLOCK_TIME_SCRAMBLE_MS = 15000
THINK_CLOCK_TIME_SCRAMBLE_CAP_MS = 900
THINK_CLOCK_TIME_SCRAMBLE_FRAC = 0.08
THINK_CLOCK_SAFETY_RESERVE_MS = 1500
THINK_CLOCK_IDLE_CHATTER_MIN_MS = 45000
THINK_CLOCK_DAYDREAM_PROB = 0.15
THINK_CLOCK_DAYDREAM_MIN_MS = 1500
THINK_CLOCK_DAYDREAM_MAX_MS = 2800
THINK_CLOCK_YANDERE_MULT = 0.65
THINK_CLOCK_TRICKSTER_TRAP_MULT = 0.75
THINK_CLOCK_COLD_PRODIGY_MULT = 1.15
THINK_CLOCK_COLD_PRODIGY_SIGMA = 0.14
THINK_CLOCK_DEFAULT_SIGMA = 0.28
THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN = 8.0
THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX = 18.0
THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX = 0.35
THINK_CLOCK_KALADIN_FLAT_THRESHOLD = 0.45
THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD = 0.50
THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX = 0.28
THINK_CLOCK_KALADIN_JITTER_MS_MAX = 950
UNIFIED_MOD_MIN_SAMPLES = 6
UNIFIED_MOD_SCRAMBLE_SEC = 15
UNIFIED_MOD_TEMP_BUMP_MAX = 0.24
UNIFIED_MOD_MISTAKE_CAP_PAWNS = 0.14
UNIFIED_MOD_DEEP_TANK_BOOST_MAX = 1.38


def _round_to_mod(x: float, decimals: int) -> float:
    scale = 10.0 ** decimals
    v = math.floor(float(x) * scale + 0.5) / scale
    return 0.0 if v == 0.0 else v


def compute_unified_self_modulation(
    bot_fair_play_report: dict | None,
    target_elo: float,
    clock_secs_left: float,
    *,
    is_forced_recapture: bool = False,
    is_mate_in_1: bool = False,
    tension: float = 0.0,
) -> dict:
    """
    Pure, deterministic 1-Core -> 3-Outputs closed-loop self-modulation helper.
    ZERO RNG calls; exact 1:1 parity with TS computeUnifiedSelfModulation().
    """
    elo = _clamp(float(target_elo) if math.isfinite(float(target_elo)) else 2000.0, 800.0, 3000.0)
    clk = max(0.0, float(clock_secs_left)) if math.isfinite(float(clock_secs_left)) else 180.0
    rep = bot_fair_play_report if isinstance(bot_fair_play_report, dict) else {}
    eff_samples = max(0, int(math.floor(float(rep.get("effectiveSamples", 0) or 0) + 0.5)))
    irw = rep.get("irwin") if isinstance(rep.get("irwin"), dict) else {}
    kal = rep.get("kaladin") if isinstance(rep.get("kaladin"), dict) else {}
    irwin_score = _clamp(float(irw.get("score", 0.0) or 0.0), 0.0, 100.0)
    susp_score = _clamp(float(rep.get("suspicionScore", 0.0) or 0.0), 0.0, 100.0)
    kal_score = _clamp(float(kal.get("score", 0.0) or 0.0), 0.0, 100.0)
    k_flat = _clamp(float(kal.get("flatTimingScore", 0.0) or 0.0), 0.0, 1.0)
    k_cluster = _clamp(float(kal.get("cadenceClusterRatio", 0.0) or 0.0), 0.0, 1.0)
    syn_score = _clamp(float(rep.get("irwinKaladinSynergyScore", 0.0) or 0.0), 0.0, 100.0)
    expected_irwin_band = _round_to_mod(_clamp(24.0 + ((elo - 1200.0) / 1400.0) * 32.0, 22.0, 62.0), 3)

    def _neutral(reason: str) -> dict:
        return {
            "active": False,
            "reason": reason,
            "targetElo": int(math.floor(elo + 0.5)),
            "effectiveSamples": eff_samples,
            "expectedIrwinBand": expected_irwin_band,
            "irwinExcess": 0.0,
            "kaladinPressure": 0.0,
            "synergyPressure": 0.0,
            "moveTempBump": 0.0,
            "mistakeToleranceBumpPawns": 0.0,
            "preferPracticalTopK": False,
            "deepTankBoostMult": 1.0,
            "kaladinFlatInput": k_flat,
            "kaladinClusterInput": k_cluster,
            "forceHesitationEmote": False,
            "dampingStrength": 0.0,
        }

    if clk < UNIFIED_MOD_SCRAMBLE_SEC:
        return _neutral("time_scramble")
    if is_forced_recapture or is_mate_in_1:
        return _neutral("forced_or_mate")
    if eff_samples < UNIFIED_MOD_MIN_SAMPLES:
        return _neutral("warmup")

    irwin_excess = _round_to_mod(max(0.0, irwin_score - expected_irwin_band), 3)
    susp_excess = max(0.0, susp_score - (expected_irwin_band + 6.0))
    quality_hot = _clamp((irwin_excess * 0.65 + susp_excess * 0.55) / 36.0, 0.0, 1.0)
    kaladin_pressure = _round_to_mod(
        _clamp(
            max(
                _clamp((k_flat - THINK_CLOCK_KALADIN_FLAT_THRESHOLD) / (1.0 - THINK_CLOCK_KALADIN_FLAT_THRESHOLD), 0.0, 1.0),
                _clamp((k_cluster - THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD) / (1.0 - THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD), 0.0, 1.0),
                _clamp((kal_score - 48.0) / 42.0, 0.0, 1.0),
            ),
            0.0,
            1.0,
        ),
        3,
    )
    synergy_pressure = _round_to_mod(_clamp(syn_score / 75.0, 0.0, 1.0), 3)
    if quality_hot <= 0.0 and kaladin_pressure <= 0.0 and synergy_pressure <= 0.0:
        return _neutral("within_band")

    damping_strength = _round_to_mod(
        _clamp(max(quality_hot, synergy_pressure * 0.85) * 0.72 + kaladin_pressure * 0.28, 0.0, 1.0),
        3,
    )
    move_temp_bump = _round_to_mod(
        _clamp(quality_hot * 0.20 + synergy_pressure * 0.06, 0.0, UNIFIED_MOD_TEMP_BUMP_MAX),
        3,
    )
    mistake_tol_bump = _round_to_mod(
        _clamp(quality_hot * 0.12 + synergy_pressure * 0.03, 0.0, UNIFIED_MOD_MISTAKE_CAP_PAWNS),
        3,
    )
    prefer_practical = (irwin_excess >= 8.0) or (synergy_pressure >= 0.45)
    deep_tank_boost = _round_to_mod(
        _clamp(1.0 + kaladin_pressure * 0.16 + synergy_pressure * 0.24, 1.0, UNIFIED_MOD_DEEP_TANK_BOOST_MAX),
        3,
    )
    ten = _clamp(float(tension or 0.0), 0.0, 1.0)
    force_hes = (damping_strength >= 0.35) and (ten >= 0.42 or synergy_pressure >= 0.35)

    return {
        "active": True,
        "reason": "ok",
        "targetElo": int(math.floor(elo + 0.5)),
        "effectiveSamples": eff_samples,
        "expectedIrwinBand": expected_irwin_band,
        "irwinExcess": irwin_excess,
        "kaladinPressure": kaladin_pressure,
        "synergyPressure": synergy_pressure,
        "moveTempBump": move_temp_bump,
        "mistakeToleranceBumpPawns": mistake_tol_bump,
        "preferPracticalTopK": prefer_practical,
        "deepTankBoostMult": deep_tank_boost,
        "kaladinFlatInput": k_flat,
        "kaladinClusterInput": k_cluster,
        "forceHesitationEmote": force_hes,
        "dampingStrength": damping_strength,
    }

WEAKNESS_MOTIFS: tuple[str, ...] = (
    "HUNG_PIECE",
    "MISSED_FORK_OR_PIN",
    "BACK_RANK_WEAKNESS",
    "GREEDY_PAWN_GRAB",
    "KING_SAFETY_COLLAPSE",
    "TIME_SCRAMBLE_BLUNDER",
)
WEAKNESS_EVAL_DROP_MIN_CP = 180
WEAKNESS_EVAL_BEFORE_MIN_CP = -250
WEAKNESS_EVAL_BEFORE_MAX_CP = 400
WEAKNESS_PUZZLES_MAX_LRU = 120
EBBINGHAUS_STAGES_DAYS: tuple[int, ...] = (1, 3, 7, 14)


def _u32(x: int) -> int:
    return int(x) & 0xFFFFFFFF


def _imul32(a: int, b: int) -> int:
    return (_u32(a) * _u32(b)) & 0xFFFFFFFF


def normalize_fen_for_seed(fen: str) -> str:
    parts = [p for p in str(fen or "").strip().split() if p]
    return " ".join(parts[:4]) if len(parts) >= 4 else " ".join(parts)


def compute_clock_bucket(remaining_ms: float) -> int:
    return int(max(0.0, float(remaining_ms or 0.0)) // 1000)


def hash_seed_uint32(fen: str, ply: int, remaining_ms: float) -> int:
    """FNV-1a 32-bit hash over UTF-8 bytes of f'{norm_fen}|{ply}|{clock_bucket}'."""
    raw = f"{normalize_fen_for_seed(fen)}|{int(ply or 0)}|{compute_clock_bucket(remaining_ms)}"
    h = 2166136261
    for b in raw.encode("utf-8"):
        h ^= b
        h = _imul32(h, 16777619)
    return _u32(h)


def mulberry32(seed: int):
    state = [_u32(seed)]

    def _next() -> float:
        state[0] = _u32(state[0] + 0x6D2B79F5)
        a = state[0]
        t = _imul32(a ^ (a >> 15), a | 1)
        t = _u32((t + _imul32(t ^ (t >> 7), t | 61)) ^ t)
        return _u32(t ^ (t >> 14)) / 4294967296.0

    return _next


def box_muller_normal(u1: float, u2: float) -> float:
    safe_u1 = max(1e-12, min(1.0, float(u1 or 0.0)))
    safe_u2 = max(0.0, min(1.0, float(u2 or 0.0)))
    return math.sqrt(-2.0 * math.log(safe_u1)) * math.cos(2.0 * math.pi * safe_u2)


def compute_normalized_entropy(
    maia_probs_top5: list[float] | tuple[float, ...] | None = None,
    multipv_evals_cp: list[float] | tuple[float, ...] | None = None,
) -> float:
    probs: list[float] = []
    if maia_probs_top5:
        probs = sorted(
            [float(p) for p in maia_probs_top5 if p is not None and math.isfinite(float(p)) and float(p) > 0.0],
            reverse=True,
        )[:5]
    if not probs and multipv_evals_cp:
        evals = sorted(
            [float(v) for v in multipv_evals_cp if v is not None and math.isfinite(float(v))],
            reverse=True,
        )[:5]
        if evals:
            mx = evals[0]
            probs = [math.exp(max(-30.0, (cp - mx) / 60.0)) for cp in evals]
    if not probs:
        return 0.5
    if len(probs) == 1:
        return 0.0
    total = sum(probs)
    if total <= 0.0:
        return 0.0
    norm = [p / total for p in probs]
    h = 0.0
    for p in norm:
        if p > 1e-12:
            h -= p * math.log(p)
    return _clamp(h / math.log(len(norm)), 0.0, 1.0)


def compute_human_think_clock_v46(
    *,
    fen: str,
    ply: int,
    remaining_ms: float | None = None,
    increment_ms: float | None = 0.0,
    untimed: bool = False,
    legal_move_count: int = 20,
    in_gambit_book: bool = False,
    is_obvious_recapture: bool = False,
    top1_prob: float = 0.0,
    maia_probs_top5: list[float] | None = None,
    multipv_evals_cp: list[float] | None = None,
    eval_gap_cp: float | None = None,
    phase: str = "middlegame",
    facet: str = "TRICKSTER",
    tilt: float = 0.0,
    fatigue: float = 0.0,
    is_trap_sacrifice: bool = False,
    is_quiet_position: bool = False,
    kaladin_flat_timing_score: float = 0.0,
    kaladin_cadence_cluster_ratio: float = 0.0,
    deep_tank_boost_mult: float = 1.0,
) -> dict:
    """HumanThinkClock v4.6 — 4-tier Log-Normal + Deterministic PRNG, 100% parity with TS."""
    try:
        _rem_raw = float(remaining_ms) if remaining_ms is not None else float("nan")
    except (TypeError, ValueError):
        _rem_raw = float("nan")
    is_untimed = bool(untimed) or (not math.isfinite(_rem_raw))
    rem_ms = float(THINK_CLOCK_DEFAULT_REMAINING_MS) if is_untimed else max(0.0, _rem_raw)
    try:
        _inc_raw = float(increment_ms) if increment_ms is not None else float("nan")
    except (TypeError, ValueError):
        _inc_raw = float("nan")
    if is_untimed or (not math.isfinite(_inc_raw)):
        inc_ms = float(THINK_CLOCK_DEFAULT_INCREMENT_MS) if is_untimed else 0.0
    else:
        inc_ms = max(0.0, _inc_raw)
    try:
        _ply_raw = float(ply) if ply is not None else 0.0
        ply_i = max(0, int(_ply_raw)) if math.isfinite(_ply_raw) else 0
    except (TypeError, ValueError):
        ply_i = 0
    try:
        _lc_raw = float(legal_move_count) if legal_move_count is not None else 20.0
        legal_cnt = max(1, int(_lc_raw)) if math.isfinite(_lc_raw) else 20
    except (TypeError, ValueError):
        legal_cnt = 20
    try:
        _t1_raw = float(top1_prob) if top1_prob is not None else 0.0
        top1_p = _t1_raw if math.isfinite(_t1_raw) else 0.0
    except (TypeError, ValueError):
        top1_p = 0.0
    phase_s = str(phase or "middlegame").strip().lower()
    facet_u = str(facet or "TRICKSTER").strip().upper()
    try:
        _tilt_raw = float(tilt) if tilt is not None else 0.0
        tilt_f = _tilt_raw if math.isfinite(_tilt_raw) else 0.0
    except (TypeError, ValueError):
        tilt_f = 0.0
    try:
        _fat_raw = float(fatigue) if fatigue is not None else 0.0
        fatigue_f = _fat_raw if math.isfinite(_fat_raw) else 0.0
    except (TypeError, ValueError):
        fatigue_f = 0.0

    seed_u32 = hash_seed_uint32(fen, ply_i, rem_ms)
    rng = mulberry32(seed_u32)
    z_normal = box_muller_normal(rng(), rng())
    u_snap = rng()
    u_tank = rng()
    u_daydream = rng()
    u_daydream_amt = rng()
    u_kaladin = rng()

    try:
        _kf_raw = float(kaladin_flat_timing_score) if kaladin_flat_timing_score is not None else 0.0
        k_flat = _clamp(_kf_raw, 0.0, 1.0) if math.isfinite(_kf_raw) else 0.0
    except (TypeError, ValueError):
        k_flat = 0.0
    try:
        _kc_raw = float(kaladin_cadence_cluster_ratio) if kaladin_cadence_cluster_ratio is not None else 0.0
        k_cluster = _clamp(_kc_raw, 0.0, 1.0) if math.isfinite(_kc_raw) else 0.0
    except (TypeError, ValueError):
        k_cluster = 0.0
    flat_ex = _clamp(
        (k_flat - THINK_CLOCK_KALADIN_FLAT_THRESHOLD) / (1.0 - THINK_CLOCK_KALADIN_FLAT_THRESHOLD),
        0.0,
        1.0,
    )
    cluster_ex = _clamp(
        (k_cluster - THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD) / (1.0 - THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD),
        0.0,
        1.0,
    )
    kaladin_pressure = _clamp(max(flat_ex, cluster_ex), 0.0, 1.0)

    base_ms = _clamp(
        rem_ms / THINK_CLOCK_BASE_DIVISOR + THINK_CLOCK_INC_WEIGHT * inc_ms,
        THINK_CLOCK_BASE_MIN_MS,
        THINK_CLOCK_BASE_MAX_MS,
    )
    time_scramble = rem_ms < THINK_CLOCK_TIME_SCRAMBLE_MS
    accuracy_penalty_pct = 0.0
    maia_temp_bump = 0.0
    if time_scramble:
        urgency = _clamp((THINK_CLOCK_TIME_SCRAMBLE_MS - rem_ms) / THINK_CLOCK_TIME_SCRAMBLE_MS, 0.0, 1.0)
        accuracy_penalty_pct = round(
            THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN
            + urgency * (THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX - THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN),
            2,
        )
        maia_temp_bump = round(0.10 + urgency * (THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX - 0.10), 3)

    entropy = compute_normalized_entropy(maia_probs_top5, multipv_evals_cp)
    gap_cp = 999.0
    if eval_gap_cp is not None and math.isfinite(float(eval_gap_cp)):
        gap_cp = abs(float(eval_gap_cp))
    elif multipv_evals_cp and len(multipv_evals_cp) >= 2:
        sorted_ev = sorted([float(v) for v in multipv_evals_cp], reverse=True)
        gap_cp = abs(sorted_ev[0] - sorted_ev[1])

    is_snap = bool(
        legal_cnt == 1
        or (
            is_obvious_recapture
            and ply_i >= THINK_CLOCK_RECAPTURE_PLY_MIN
            and top1_p >= THINK_CLOCK_RECAPTURE_PROB_MIN
        )
    )
    is_first_move = (not is_snap) and (ply_i <= 1)
    is_opening_book_move = (
        (not is_snap)
        and (not is_first_move)
        and (ply_i <= THINK_CLOCK_OPENING_PLY_MAX)
        and (bool(in_gambit_book) or phase_s == "opening")
    )
    is_deep_tank = (
        (not is_snap)
        and (not is_first_move)
        and (not is_opening_book_move)
        and phase_s == "middlegame"
        and entropy > THINK_CLOCK_DEEP_TANK_ENTROPY_MIN
        and gap_cp <= THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP
    )

    kaladin_calibrated = False
    kaladin_jitter_ms = 0

    mode = "LOG_NORMAL"
    tier_ms = base_ms
    if is_snap:
        mode = "SNAP_MOVE"
        tier_ms = THINK_CLOCK_SNAP_MIN_MS + u_snap * (THINK_CLOCK_SNAP_MAX_MS - THINK_CLOCK_SNAP_MIN_MS)
    elif is_first_move:
        mode = "LOG_NORMAL"
        tier_ms = THINK_CLOCK_FIRST_MOVE_MIN_MS + u_snap * (
            THINK_CLOCK_FIRST_MOVE_MAX_MS - THINK_CLOCK_FIRST_MOVE_MIN_MS
        )
    elif is_opening_book_move:
        mode = "LOG_NORMAL"
        tier_ms = THINK_CLOCK_OPENING_MIN_MS + u_snap * (
            THINK_CLOCK_OPENING_MAX_MS - THINK_CLOCK_OPENING_MIN_MS
        )
    else:
        base_sigma = THINK_CLOCK_COLD_PRODIGY_SIGMA if facet_u == "COLD_PRODIGY" else THINK_CLOCK_DEFAULT_SIGMA
        sigma = (
            base_sigma + kaladin_pressure * THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX
            if ((not time_scramble) and kaladin_pressure > 0.0)
            else base_sigma
        )
        if is_deep_tank:
            mode = "CRITICAL_DEEP_TANK"
            try:
                _b_raw = float(deep_tank_boost_mult)
                _deep_boost = _clamp(_b_raw, 1.0, UNIFIED_MOD_DEEP_TANK_BOOST_MAX) if math.isfinite(_b_raw) else 1.0
            except (TypeError, ValueError):
                _deep_boost = 1.0
            tank_mult = THINK_CLOCK_DEEP_TANK_MULT_MIN + u_tank * (
                THINK_CLOCK_DEEP_TANK_MULT_MAX - THINK_CLOCK_DEEP_TANK_MULT_MIN
            )
            jitter = _clamp(math.exp(z_normal * (sigma * 0.45)), 0.85, 1.2)
            tier_ms = base_ms * tank_mult * jitter * (1.0 if time_scramble else _deep_boost)
            if rem_ms > THINK_CLOCK_NORMAL_CLOCK_MIN_MS:
                tier_ms = _clamp(tier_ms, THINK_CLOCK_DEEP_TANK_MIN_MS, THINK_CLOCK_DEEP_TANK_MAX_MS)
        else:
            log_norm_mult = _clamp(math.exp(z_normal * sigma), 0.55, 1.95)
            tier_ms = base_ms * log_norm_mult
            if rem_ms > THINK_CLOCK_NORMAL_CLOCK_MIN_MS:
                tier_ms = _clamp(tier_ms, THINK_CLOCK_NORMAL_MIN_MS, THINK_CLOCK_NORMAL_MAX_MS)

    soul_mult = 1.0
    daydream_added_ms = 0
    trigger_idle_chatter = False
    if (not is_snap) and (not is_first_move) and (not is_opening_book_move):
        if facet_u == "YANDERE_BERSERK" or tilt_f >= 7.0:
            soul_mult = THINK_CLOCK_YANDERE_MULT
        elif facet_u == "TRICKSTER" and is_trap_sacrifice:
            soul_mult = THINK_CLOCK_TRICKSTER_TRAP_MULT
        elif facet_u == "COLD_PRODIGY":
            soul_mult = THINK_CLOCK_COLD_PRODIGY_MULT
        elif facet_u == "SLEEPY_DEREDERE" or fatigue_f >= 6.0:
            if is_quiet_position and u_daydream < THINK_CLOCK_DAYDREAM_PROB:
                daydream_added_ms = int(
                    math.floor(
                        THINK_CLOCK_DAYDREAM_MIN_MS
                        + u_daydream_amt * (THINK_CLOCK_DAYDREAM_MAX_MS - THINK_CLOCK_DAYDREAM_MIN_MS)
                        + 0.5
                    )
                )
                if rem_ms > THINK_CLOCK_IDLE_CHATTER_MIN_MS:
                    trigger_idle_chatter = True

    ms = tier_ms * soul_mult + daydream_added_ms

    if (
        (not time_scramble)
        and (not is_snap)
        and (not is_first_move)
        and kaladin_pressure > 0.0
        and rem_ms >= THINK_CLOCK_TIME_SCRAMBLE_MS
    ):
        kaladin_calibrated = True
        kaladin_jitter_ms = int(math.floor((u_kaladin * 2.0 - 1.0) * kaladin_pressure * THINK_CLOCK_KALADIN_JITTER_MS_MAX + 0.5))
        min_floor_ms = (
            THINK_CLOCK_OPENING_MIN_MS
            if is_opening_book_move
            else int(math.floor(THINK_CLOCK_NORMAL_MIN_MS * 0.72 + 0.5))
        )
        ms = max(float(min_floor_ms), ms + float(kaladin_jitter_ms))

    if rem_ms > THINK_CLOCK_NORMAL_CLOCK_MIN_MS and is_deep_tank:
        ms = _clamp(ms, THINK_CLOCK_DEEP_TANK_MIN_MS, THINK_CLOCK_DEEP_TANK_MAX_MS)

    if time_scramble:
        scramble_cap = min(THINK_CLOCK_TIME_SCRAMBLE_CAP_MS, rem_ms * THINK_CLOCK_TIME_SCRAMBLE_FRAC)
        ms = min(ms, scramble_cap)
        mode = "TIME_SCRAMBLE"

    if ply_i <= 1:
        ms = min(ms, THINK_CLOCK_FIRST_MOVE_MAX_MS)

    if rem_ms > THINK_CLOCK_SAFETY_RESERVE_MS:
        ms = min(ms, rem_ms - THINK_CLOCK_SAFETY_RESERVE_MS)
    else:
        ms = min(ms, rem_ms * THINK_CLOCK_TIME_SCRAMBLE_FRAC)

    think_time_ms = max(0, int(math.floor(ms + 0.5)))

    return {
        "think_time_ms": think_time_ms,
        "base_ms": int(math.floor(base_ms + 0.5)),
        "mode": mode,
        "entropy": entropy,
        "seed_uint32": seed_u32,
        "z_normal": z_normal,
        "soul_mult": soul_mult,
        "daydream_added_ms": daydream_added_ms,
        "trigger_idle_chatter": trigger_idle_chatter,
        "time_scramble": time_scramble,
        "accuracy_penalty_pct": accuracy_penalty_pct,
        "maia_temp_bump": maia_temp_bump,
        "kaladin_calibrated": kaladin_calibrated,
        "kaladin_jitter_ms": kaladin_jitter_ms,
    }


def should_capture_weakness_puzzle(eval_before_cp: float, eval_drop_cp: float) -> bool:
    return (
        float(eval_drop_cp) >= WEAKNESS_EVAL_DROP_MIN_CP
        and WEAKNESS_EVAL_BEFORE_MIN_CP <= float(eval_before_cp) <= WEAKNESS_EVAL_BEFORE_MAX_CP
    )


class TacticalMotifClassifier:
    """Zero-LLM deterministic 6-motif tactical blunder classifier (python-chess)."""

    @staticmethod
    def classify(
        board: chess.Board,
        blunder_move: chess.Move,
        eval_drop_cp: float,
        *,
        player_clock_ms: float | None = None,
    ) -> str:
        # 1. Time scramble blunder
        if (
            float(eval_drop_cp) >= WEAKNESS_EVAL_DROP_MIN_CP
            and player_clock_ms is not None
            and float(player_clock_ms) < THINK_CLOCK_TIME_SCRAMBLE_MS
        ):
            return "TIME_SCRAMBLE_BLUNDER"

        us = board.turn
        enemy = not us
        mover = board.piece_at(blunder_move.from_square)
        captured_before = board.piece_at(blunder_move.to_square)
        is_pinned_before = board.is_pinned(us, blunder_move.from_square)

        b_after = board.copy(stack=False)
        try:
            b_after.push(blunder_move)
        except Exception:
            return "HUNG_PIECE"

        # 2. Back-rank weakness
        k_sq = b_after.king(us)
        home_rank = 0 if us == chess.WHITE else 7
        if k_sq is not None and chess.square_rank(k_sq) == home_rank:
            for om in b_after.legal_moves:
                op = b_after.piece_at(om.from_square)
                if op and op.piece_type in (chess.ROOK, chess.QUEEN) and chess.square_rank(om.to_square) == home_rank:
                    if b_after.gives_check(om):
                        b_chk = b_after.copy(stack=False)
                        b_chk.push(om)
                        if b_chk.is_checkmate():
                            return "BACK_RANK_WEAKNESS"
                        # Also detect classic pawn-trapped king on home rank
                        kf = chess.square_file(k_sq)
                        esc_rank = 1 if us == chess.WHITE else 6
                        blocked = 0
                        checked_files = 0
                        for df in (-1, 0, 1):
                            nf = kf + df
                            if 0 <= nf <= 7:
                                checked_files += 1
                                p_esc = b_after.piece_at(chess.square(nf, esc_rank))
                                if p_esc is not None and p_esc.color == us and p_esc.piece_type == chess.PAWN:
                                    blocked += 1
                        if blocked >= max(2, checked_files - 1):
                            return "BACK_RANK_WEAKNESS"

        # 3. Greedy pawn grab in opening
        if (
            board.fullmove_number <= 12
            and captured_before is not None
            and captured_before.piece_type == chess.PAWN
        ):
            return "GREEDY_PAWN_GRAB"

        # 4. Missed fork or moved pinned piece
        if is_pinned_before:
            return "MISSED_FORK_OR_PIN"
        for om in b_after.legal_moves:
            op = b_after.piece_at(om.from_square)
            if not op or op.piece_type not in (chess.KNIGHT, chess.QUEEN, chess.BISHOP, chess.PAWN):
                continue
            b_f = b_after.copy(stack=False)
            b_f.push(om)
            attacked_high = 0
            for sq in chess.SQUARES:
                if b_f.color_at(sq) == us:
                    pt = b_f.piece_type_at(sq)
                    if pt in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT) and (om.to_square in b_f.attackers(enemy, sq)):
                        if (
                            pt == chess.KING
                            or not b_f.is_attacked_by(us, sq)
                            or PIECE_VALUES.get(pt, 0) > PIECE_VALUES.get(op.piece_type, 0)
                        ):
                            attacked_high += 1
            if attacked_high >= 2:
                return "MISSED_FORK_OR_PIN"

        # 5. King safety collapse (uncastled after move 12 with open center or weakened pawn shield)
        if k_sq is not None:
            kf = chess.square_file(k_sq)
            uncastled_late = (
                board.fullmove_number >= 12
                and chess.square_rank(k_sq) == home_rank
                and kf in (3, 4, 5)
            )
            if uncastled_late:
                e_open = not any(
                    (pc := board.piece_at(chess.square(4, r))) is not None and pc.color == us and pc.piece_type == chess.PAWN
                    for r in range(8)
                )
                d_open = not any(
                    (pc := board.piece_at(chess.square(3, r))) is not None and pc.color == us and pc.piece_type == chess.PAWN
                    for r in range(8)
                )
                if e_open or d_open:
                    return "KING_SAFETY_COLLAPSE"
            if mover is not None and mover.piece_type == chess.PAWN and board.fullmove_number >= 5:
                if abs(chess.square_file(blunder_move.from_square) - kf) <= 1 and any(b_after.gives_check(om) for om in b_after.legal_moves):
                    return "KING_SAFETY_COLLAPSE"

        # 6. Hung piece (or default material blunder)
        if _leaves_piece_hanging(board, blunder_move):
            return "HUNG_PIECE"
        return "HUNG_PIECE"


def compute_weakness_exploit_bias_v46(
    weakness_profile: dict | None,
    candidate_motif_tags: list[str] | tuple[str, ...],
    eval_gap_cp: float,
) -> tuple[float, str]:
    """Boost candidate among Top-3 Maia moves (<= 35cp SF gap) matching opponent's top weakness motif_tag."""
    if not isinstance(weakness_profile, dict) or not candidate_motif_tags or abs(float(eval_gap_cp)) > 35.0:
        return 0.0, ""
    top_motif = ""
    top_count = 0
    total = 0
    for m in WEAKNESS_MOTIFS:
        c = max(0, int(weakness_profile.get(m, 0) or 0))
        total += c
        if c > top_count:
            top_count = c
            top_motif = m
    if total <= 0:
        return 0.0, ""

    best_bonus = 0.0
    best_motif = ""
    for raw in candidate_motif_tags:
        key = str(raw or "").strip().upper()
        count = max(0, int(weakness_profile.get(key, 0) or 0))
        if count <= 0:
            continue
        is_top = key == top_motif
        share = count / max(3.0, float(total))
        val = _clamp((0.14 if is_top else 0.08) + share * 0.14, 0.0, EXPLOIT_BIAS_MAX_CAP)
        if val > best_bonus:
            best_bonus = val
            best_motif = key
    return round(best_bonus, 3), best_motif


# ====================================================================
# SHIRO HUMAN CALIBRATION v4.8 (100% Parity with src/engine/humanMimicry.ts)
# ====================================================================

MAIA_CALIB_VERSION = "4.8.0"
MAIA_MIN_HISTORY_PLIES = 7
MAIA_MIN_MULTIPV = 8
MAIA_BASE_TEMP = 1.05
MAIA_COMPLEX_TEMP_MIN = 1.18
MAIA_COMPLEX_TEMP_MAX = 1.30
MAIA_TOP_P = 0.94
WP_CP_SCALE = 0.00368208
WP_NATURAL_MISTAKE_MIN = 0.05
WP_NATURAL_MISTAKE_MAX = 0.22
WP_HARD_VETO_LOSS = 0.38
WP_HARD_VETO_MAIA_PROB = 0.04
WP_NATURAL_MAIA_PROB = 0.08
HORIZON_BLIND_EVAL_GAP_CP = 140
HORIZON_BLIND_MAIA_P1_MAX = 0.15
GAME_FORM_ELO_STD = 165
GAME_FORM_ELO_MIN = -280
GAME_FORM_ELO_MAX = 160


def _fnv1a_uint32(text: str) -> int:
    h = 2166136261
    for b in str(text or "").encode("utf-8"):
        h ^= b
        h = _imul32(h, 16777619)
    return _u32(h)


def cp_to_win_prob(cp: float) -> float:
    safe_cp = _clamp(float(cp or 0.0), -2500.0, 2500.0)
    return 1.0 / (1.0 + math.exp(-WP_CP_SCALE * safe_cp))


def compute_wp_loss(best_cp: float, cand_cp: float) -> float:
    return max(0.0, cp_to_win_prob(best_cp) - cp_to_win_prob(cand_cp))


def compute_effective_maia_elo(target_elo: float, form_elo_offset: float = 0.0) -> int:
    t = _clamp(float(target_elo or 2000.0), 800.0, 2600.0)
    if t < 2200.0:
        ramp = _clamp((2200.0 - t) / 1000.0, 0.0, 1.0)
        shift = 150.0 + 100.0 * ramp
    else:
        shift = max(0.0, 150.0 * (1.0 - (t - 2200.0) / 400.0))
    return int(round(_clamp(t + shift + float(form_elo_offset or 0.0), 1100.0, 2600.0)))


def _is_valid_uci_move_token(token: str) -> bool:
    s = str(token or "").strip()
    if len(s) not in (4, 5):
        return False
    if s[0] not in "abcdefgh" or s[2] not in "abcdefgh":
        return False
    if s[1] not in "12345678" or s[3] not in "12345678":
        return False
    if len(s) == 5 and s[4].lower() not in "qrbn":
        return False
    return True


def build_uci_history_position_cmd(initial_fen: str, moves_uci: list[str] | tuple[str, ...]) -> str:
    clean_fen = str(initial_fen or "startpos").replace("\r", " ").replace("\n", " ").strip()
    moves = [str(m).strip().lower() for m in (moves_uci or []) if _is_valid_uci_move_token(str(m))]
    base = "position startpos" if clean_fen.lower() in ("", "startpos", "rnbqkbnr/pppppppp/8/8/8/8/pppppppp/rnbqkbnr w kqkq - 0 1") else f"position fen {clean_fen}"
    if moves:
        return f"{base} moves {' '.join(moves)}"
    return base


def create_game_session_profile(game_id: str, target_elo: float = 2000.0) -> dict:
    seed_u32 = _fnv1a_uint32(f"shiro-v48-form|{game_id}|{int(target_elo)}")
    rng = mulberry32(seed_u32)
    z = box_muller_normal(rng(), rng())
    form_elo_offset = int(round(_clamp(z * float(GAME_FORM_ELO_STD), float(GAME_FORM_ELO_MIN), float(GAME_FORM_ELO_MAX))))
    u_focus = rng()
    if u_focus < 0.20:
        focus_drift = "SHARP_FOCUS"
        temp_mult = 0.90
        mistake_budget_mult = 0.72
    elif u_focus < 0.75:
        focus_drift = "NORMAL_HUMAN"
        temp_mult = 1.00
        mistake_budget_mult = 1.00
    else:
        focus_drift = "SLOPPY_FATIGUED"
        temp_mult = 1.22
        mistake_budget_mult = 1.65
    return {
        "game_id": str(game_id),
        "seed_uint32": seed_u32,
        "form_elo_offset": form_elo_offset,
        "focus_drift": focus_drift,
        "temp_mult": temp_mult,
        "mistake_budget_mult": mistake_budget_mult,
        "effective_maia_elo": compute_effective_maia_elo(target_elo, form_elo_offset),
    }


def compute_calibrated_maia_temp(
    target_elo: float = 2000.0,
    normalized_entropy: float = 0.5,
    secs_left: float = 180.0,
    total_secs: float = 180.0,
    focus_drift: str = "NORMAL_HUMAN",
    tilt: float = 0.0,
    ply: int = 16,
    my_cp: float = 0.0,
    form_elo_offset: float = 0.0,
    total_pieces: int = 32,
) -> float:
    pieces_n = int(total_pieces) if total_pieces is not None else 32
    cp_val = float(my_cp or 0.0)
    if pieces_n <= 7 and abs(cp_val) >= 400.0:
        # Clean conversion taper for elementary winning/decided endgames (0.30-0.35)
        ent_eg = _clamp(float(normalized_entropy or 0.0), 0.0, 1.0)
        return round(_clamp(0.30 + 0.05 * ent_eg, 0.30, 0.35), 6)
    ent = _clamp(float(normalized_entropy or 0.0), 0.0, 1.0)
    tot = max(10.0, float(total_secs or 180.0))
    left = max(0.0, float(secs_left or 0.0))
    low_clock = left < 25.0 or (left / tot) < 0.14
    fatigue = _clamp((float(ply or 0) - 50.0) / 40.0, 0.0, 1.0)
    overconf = 1.0 if cp_val > 250.0 else 0.0
    tilt_n = _clamp(float(tilt or 0.0) / 10.0, 0.0, 1.0)
    drift_mult = 0.90 if focus_drift == "SHARP_FOCUS" else (1.22 if focus_drift == "SLOPPY_FATIGUED" else 1.00)
    elo_shift = _clamp((2150.0 - float(compute_effective_maia_elo(target_elo, form_elo_offset))) / 2600.0, -0.05, 0.12)
    t_eff = (
        MAIA_BASE_TEMP
        + elo_shift
        + 0.18 * max(0.0, ent - 0.50)
        + 0.12 * tilt_n
        + 0.09 * fatigue
        + 0.06 * overconf
        + (0.11 if low_clock else 0.0)
    )
    if ent >= 0.72 or low_clock:
        t_eff = max(t_eff, MAIA_COMPLEX_TEMP_MIN)
    return _clamp(t_eff * drift_mult, 0.88, 1.38)


def evaluate_stockfish_veto_v48(
    best_cp: float,
    cand_cp: float,
    maia_prob: float,
    is_time_scramble: bool = False,
    causes_stalemate: bool = False,
    causes_threefold: bool = False,
    causes_fifty_move: bool = False,
    allows_mate_in_2: bool = False,
) -> dict:
    wpl = compute_wp_loss(best_cp, cand_cp)
    mp = max(0.0, float(maia_prob or 0.0))
    if float(best_cp or 0.0) >= 300.0 and (causes_stalemate or causes_threefold or causes_fifty_move or allows_mate_in_2):
        return {"decision": "HARD_VETO", "wp_loss": wpl, "vetoed": True}
    if (not is_time_scramble) and wpl > WP_HARD_VETO_LOSS and mp < WP_HARD_VETO_MAIA_PROB:
        return {"decision": "HARD_VETO", "wp_loss": wpl, "vetoed": True}
    if mp >= WP_NATURAL_MAIA_PROB and WP_NATURAL_MISTAKE_MIN <= wpl <= WP_NATURAL_MISTAKE_MAX:
        return {"decision": "ALLOW_NATURAL", "wp_loss": wpl, "vetoed": False}
    return {"decision": "ALLOW_SOFT", "wp_loss": wpl, "vetoed": False}


def should_apply_horizon_blindness(
    eval1_cp: float,
    eval2_cp: float,
    maia_p1: float,
    effective_elo: float,
    rng_u: float,
) -> dict:
    gap = abs(float(eval1_cp or 0.0) - float(eval2_cp or 0.0))
    if gap < float(HORIZON_BLIND_EVAL_GAP_CP) or float(maia_p1 or 0.0) >= HORIZON_BLIND_MAIA_P1_MAX:
        return {"triggered": False, "miss_prob": 0.0, "gap_cp": gap}
    miss_prob = _clamp(0.72 - (float(effective_elo or 2000.0) - 1400.0) / 2200.0, 0.22, 0.68)
    return {"triggered": float(rng_u) < miss_prob, "miss_prob": miss_prob, "gap_cp": gap}


def select_calibrated_move_v48(
    candidates: list[dict],
    target_elo: float = 2000.0,
    game_id: str = "g-1",
    ply: int = 16,
    secs_left: float = 180.0,
    total_secs: float = 180.0,
    normalized_entropy: float = 0.70,
    tilt: float = 0.0,
    my_cp: float = 0.0,
    form_profile: dict | None = None,
    rng_fn=None,
) -> dict:
    prof = form_profile if isinstance(form_profile, dict) else create_game_session_profile(game_id, target_elo)
    rng = rng_fn if callable(rng_fn) else mulberry32(_fnv1a_uint32(f"shiro-v48-mv|{game_id}|{int(ply)}"))
    focus_drift = str(prof.get("focus_drift", "NORMAL_HUMAN"))
    form_off = float(prof.get("form_elo_offset", 0.0))
    elo_eff = compute_effective_maia_elo(target_elo, form_off)
    is_scramble = float(secs_left or 0.0) < 10.0
    temp_eff = compute_calibrated_maia_temp(
        target_elo=target_elo,
        normalized_entropy=normalized_entropy,
        secs_left=secs_left,
        total_secs=total_secs,
        focus_drift=focus_drift,
        tilt=tilt,
        ply=ply,
        my_cp=my_cp,
        form_elo_offset=form_off,
    )
    best_cp = max((float(c.get("cp", 0.0)) for c in candidates), default=0.0)
    sorted_by_cp = sorted(range(len(candidates)), key=lambda i: float(candidates[i].get("cp", 0.0)), reverse=True)
    top1_i = sorted_by_cp[0]
    top2_i = sorted_by_cp[1] if len(sorted_by_cp) > 1 else top1_i
    hb_res = should_apply_horizon_blindness(
        float(candidates[top1_i].get("cp", 0.0)),
        float(candidates[top2_i].get("cp", 0.0)),
        float(candidates[top1_i].get("maia_prob", 0.0)),
        elo_eff,
        rng(),
    )
    skill_n = _clamp((float(elo_eff) - 1400.0) / 1100.0, 0.0, 1.1)
    drift_pen = 6.4 if focus_drift == "SHARP_FOCUS" else (0.0 if focus_drift == "SLOPPY_FATIGUED" else 1.2)
    pen = max(0.0, (0.30 + 1.20 * skill_n) * drift_pen * 6.0)

    kept = []
    vetoed_count = 0
    for i, c in enumerate(candidates):
        cp_i = float(c.get("cp", 0.0))
        mp_i = max(1e-6, float(c.get("maia_prob", 0.0)))
        v = evaluate_stockfish_veto_v48(best_cp, cp_i, mp_i, is_scramble)
        if i != top1_i and v["vetoed"]:
            vetoed_count += 1
            continue
        if hb_res["triggered"] and i == top1_i and len(candidates) > 1:
            continue
        wpl = float(v["wp_loss"])
        score = math.log(mp_i) - wpl * pen
        kept.append((i, cp_i, wpl, math.exp(_clamp(score / temp_eff, -30.0, 30.0))))
    if not kept:
        kept = [(top1_i, float(candidates[top1_i].get("cp", 0.0)), 0.0, 1.0)]
    kept.sort(key=lambda x: x[3], reverse=True)
    z = sum(x[3] for x in kept) or 1.0
    nuc = []
    cum = 0.0
    for item in kept:
        pr = item[3] / z
        nuc.append((item[0], item[1], item[2], pr))
        cum += pr
        if cum >= MAIA_TOP_P:
            break
    nz = sum(x[3] for x in nuc) or 1.0
    r = rng() * nz
    picked = nuc[0]
    for item in nuc:
        r -= item[3]
        if r <= 0.0:
            picked = item
            break
    p_idx, p_cp, p_wpl, _ = picked
    rank_by_cp = sorted_by_cp.index(p_idx)
    return {
        "uci": str(candidates[p_idx].get("uci", "")),
        "index": p_idx,
        "wp_loss": p_wpl,
        "acpl_cp": max(0.0, best_cp - p_cp),
        "is_top1": rank_by_cp == 0,
        "is_top2": rank_by_cp <= 1,
        "is_top3": rank_by_cp <= 2,
        "temp_eff": temp_eff,
        "top_p": MAIA_TOP_P,
        "vetoed_count": vetoed_count,
        "horizon_blind_triggered": bool(hb_res["triggered"]),
        "effective_maia_elo": elo_eff,
        "form_elo_offset": int(prof.get("form_elo_offset", 0)),
        "focus_drift": focus_drift,
    }


def run_human_likeness_benchmark_v48(
    num_games: int = 20,
    target_elo: float = 2000.0,
    moves_per_game: int = 20,
) -> dict:
    templates = (
        ([0, -10, -22, -40, -64, -95, -135, -205], [0.34, 0.19, 0.13, 0.10, 0.08, 0.06, 0.05, 0.05], 0.68, 16, 15),
        ([0, -16, -34, -58, -88, -125, -172, -255], [0.27, 0.17, 0.14, 0.12, 0.10, 0.08, 0.06, 0.06], 0.78, 22, -10),
        ([0, -145, -165, -190, -220, -255, -305, -430], [0.12, 0.25, 0.19, 0.14, 0.10, 0.08, 0.06, 0.06], 0.86, 28, 35),
        ([0, -6, -15, -30, -50, -78, -118, -180], [0.38, 0.18, 0.13, 0.10, 0.08, 0.05, 0.04, 0.04], 0.58, 12, 20),
        ([310, 282, 245, 208, 172, 130, 82, -25], [0.29, 0.17, 0.14, 0.12, 0.10, 0.08, 0.06, 0.04], 0.74, 36, 310),
        ([0, -18, -38, -65, -98, -138, -190, -290], [0.26, 0.17, 0.14, 0.12, 0.10, 0.08, 0.07, 0.06], 0.85, 54, -15),
        ([0, -14, -30, -52, -78, -110, -155, -225], [0.21, 0.20, 0.16, 0.13, 0.11, 0.08, 0.06, 0.05], 0.76, 24, 0),
        ([0, -12, -25, -45, -72, -108, -150, -230], [0.31, 0.18, 0.14, 0.11, 0.09, 0.07, 0.05, 0.05], 0.70, 30, 25),
    )
    t1 = 0
    t2 = 0
    t3 = 0
    total_moves = 0
    acpl_sum_cp = 0.0
    game_accs: list[float] = []
    profile_counts = {"SHARP_FOCUS": 0, "NORMAL_HUMAN": 0, "SLOPPY_FATIGUED": 0}
    n_games = max(1, int(num_games))
    n_moves = max(1, int(moves_per_game))
    for g in range(1, n_games + 1):
        gid = f"shiro-g-{g}"
        prof = create_game_session_profile(gid, target_elo)
        profile_counts[prof["focus_drift"]] = profile_counts.get(prof["focus_drift"], 0) + 1
        rng = mulberry32(_fnv1a_uint32(f"shiro-bench-mv|{g}|{int(target_elo)}"))
        tilt = 5.0 if prof["focus_drift"] == "SLOPPY_FATIGUED" else 0.0
        g_wpls: list[float] = []
        for m in range(n_moves):
            evals, probs, ent, ply, my_cp = templates[(m * 3 + g * 5) % len(templates)]
            adj_evals = [evals[0]] + [evals[0] + int(round((e - evals[0]) * 0.80)) for e in evals[1:]]
            adj_probs = [p if i <= 2 else p * 1.40 for i, p in enumerate(probs)]
            cands = [{"uci": f"m{i}", "cp": adj_evals[i], "maia_prob": adj_probs[i]} for i in range(len(adj_evals))]
            res = select_calibrated_move_v48(
                candidates=cands,
                target_elo=target_elo,
                game_id=gid,
                ply=ply,
                secs_left=180.0,
                total_secs=180.0,
                normalized_entropy=ent,
                tilt=tilt,
                my_cp=my_cp,
                form_profile=prof,
                rng_fn=rng,
            )
            if res["is_top1"]:
                t1 += 1
            if res["is_top2"]:
                t2 += 1
            if res["is_top3"]:
                t3 += 1
            total_moves += 1
            acpl_sum_cp += float(res["acpl_cp"])
            g_wpls.append(float(res["wp_loss"]))
            if res["wp_loss"] >= 0.08:
                tilt = _clamp(tilt + 1.5, 0.0, 10.0)
        accs = [_clamp(103.1668 * math.exp(-0.04354 * (w * 100.0)) - 3.1669, 0.0, 100.0) for w in g_wpls]
        game_accs.append(round(sum(accs) / len(accs), 6))
    mean_acc = round(sum(game_accs) / len(game_accs), 6)
    var_acc = sum((a - mean_acc) ** 2 for a in game_accs) / len(game_accs)
    consistency_std = round(math.sqrt(var_acc), 6)
    return {
        "version": MAIA_CALIB_VERSION,
        "num_games": n_games,
        "moves_per_game": n_moves,
        "target_elo": int(target_elo),
        "top1_pct": (100.0 * t1) / total_moves,
        "top2_pct": (100.0 * t2) / total_moves,
        "top3_pct": (100.0 * t3) / total_moves,
        "avg_acpl_pawns": (acpl_sum_cp / total_moves) / 100.0,
        "mean_game_accuracy": mean_acc,
        "consistency_std": consistency_std,
        "min_game_accuracy": min(game_accs),
        "max_game_accuracy": max(game_accs),
        "game_accuracies": game_accs,
        "profile_counts": profile_counts,
    }



