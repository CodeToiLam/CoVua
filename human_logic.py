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
import sys
import time
import numpy as np
import chess
import chess.pgn
import chess.polyglot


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

    # 4. Tru diem nuoc chu dong doi Hau cau an khi con nhieu quan (tru chieu het / thang lon)
    if is_queen_trade_move(board, move):
        is_winning_trade = (my_mate is not None and my_mate > 0) or my_ev >= 2.8
        if not is_winning_trade:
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
        **kwargs,
    ):
        self._rng = random.Random(seed)
        self.mode_level = mode_level
        self._db_stats_provider = db_stats_provider
        self._mistake_provider = mistake_provider
        self._phase_feedback_provider = phase_feedback_provider
        self._mood_provider = mood_provider
        self._mood_saver = mood_saver
        self._last_db_stats: dict | None = None
        self.style_profile = self._load_merged_profile(force=False)
        self.persona = self._sample_continuous_persona()
        self.soul = SoulEngine(seed=seed)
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

    def set_memory_bridges(self, mistake_provider=None, phase_feedback_provider=None, mood_provider=None, mood_saver=None):
        if mistake_provider is not None:
            self._mistake_provider = mistake_provider
        if phase_feedback_provider is not None:
            self._phase_feedback_provider = phase_feedback_provider
        if mood_provider is not None:
            self._mood_provider = mood_provider
            self._load_soul_state()
        if mood_saver is not None:
            self._mood_saver = mood_saver

    def notify_bot_move_eval(self, ep_loss: float):
        """Bao cho Soul biet nuoc vua di cua bot co bi ho/blunder hay khong de kich hoat Post-Blunder Shock."""
        ep_l = max(0.0, float(ep_loss or 0.0))
        self._last_bot_ep_loss = ep_l
        self._last_bot_blundered = (ep_l >= 0.14)
        if self._last_bot_blundered:
            self.soul.tilt = _clamp(self.soul.tilt + 1.2, 0.0, 10.0)
            self.soul.confidence = _clamp(self.soul.confidence - 1.5, 0.0, 10.0)
            self._save_soul_state()

    def notify_game_finished(self, result_outcome: str, game_accuracy: float = 84.0):
        """Cap nhat quan tinh tam ly xuyen van sau khi ket thuc 1 van dau."""
        self.soul.on_game_finished(result_outcome, game_accuracy)
        self._current_game_id += 1
        self._save_soul_state()

    def handle_player_reaction(self, action: str, eval_white: float = 0.0, my_color: chess.Color = chess.WHITE, move_num: int = 12, secs_left: float = 180.0) -> dict:
        """Xu ly 3 nut tuong tac nhanh Cute Anime: 'pat' | 'tease' | 'offer_draw' (giu compat 'hurry')."""
        act = (action or "").strip().lower()
        if act == "pat":
            text, typing_s = self.soul.on_player_pat(secs_left=secs_left)
            self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
            self._confidence = _clamp(self.soul.confidence * 10.0, 0.0, 100.0)
            self._save_soul_state()
            return {"action": "pat", "accepted": False, "autopilot": self.soul.confidence >= 8.0, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        if act == "tease":
            text, typing_s = self.soul.on_player_tease(is_after_bot_blunder=self._last_bot_blundered, secs_left=secs_left)
            self._tilt = _clamp(self.soul.tilt * 10.0, 0.0, 100.0)
            self._save_soul_state()
            return {"action": "tease", "accepted": False, "yandere": self.soul.tilt >= 7.0, "bark_text": text, "typing_s": typing_s, "mood": self.soul.to_dict()}
        if act == "hurry":
            text, typing_s = self.soul.on_player_hurry(secs_left=secs_left)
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
        book_ucis: list = None, top_p: float = 0.92,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None,
        sf_eval_map: dict = None, opp_ep_loss: float = 0.0, opp_move_sym: str = "",
        sf_primary_ucis: set[str] | None = None,
        opening_weight_fn=None,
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
        phase_caution = self._lookup_phase_caution(phase_now)
        tempted_bad_mv: chess.Move | None = None
        mem_fix_uci = ""
        mem_motif_tag = ""
        if mem_item is not None and mem_retention >= 0.18:
            try:
                _bm_cand = chess.Move.from_uci(str(mem_item.get("bad_move", "")))
                if _bm_cand in board.legal_moves:
                    tempted_bad_mv = _bm_cand
            except Exception:
                tempted_bad_mv = None
            mem_fix_uci = str(mem_item.get("human_fix_move", "") or "")
            mem_motif_tag = str(mem_item.get("motif_tag", "") or "")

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
            cur_loss_streak = max(self._lost_streak, max(0, -self.soul.win_streak))
            pivot_cands = GAMBIT_PIVOT_BOOK.get(b_key, [])
            if (
                pivot_cands
                and should_salty_pivot_opening(
                    fullmove_number=board.fullmove_number,
                    loss_streak=cur_loss_streak,
                    has_opening_memory_penalty=has_op_mem_pen,
                    opening_weight_mult=best_op_mem_mult,
                    already_pivoted=self._did_opening_pivot_this_game,
                    fatigue=self.soul.fatigue,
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

        # 2. Smooth Human Error Curve (thay the buc tuong cung ep_loss<=0.058 gay 97-100% accuracy kieu bot!)
        elo_norm = _clamp((elo + self.persona.form_elo_offset - 1200.0) / 1400.0, 0.15, 1.10)
        fatigue_f = _clamp(
            (board.fullmove_number - 28) * self.persona.fatigue_rate * 4.5 + self.soul.fatigue * 0.032,
            0.0, 0.55,
        )
        tilt_f = _clamp(self.soul.tilt / 10.0, 0.0, 0.95)
        recent_avg_ep = (sum(self._recent_ep_losses) / len(self._recent_ep_losses)) if self._recent_ep_losses else 0.04
        too_robotic = (len(self._recent_ep_losses) >= 5 and recent_avg_ep < 0.018)

        # [ANTI-SF LOCK 3]: Tran chinh xac & Chu quan tu nhien (Rolling 10-game Acc > 89%)
        ceiling_temp_bump = compute_accuracy_ceiling_temp_bump(self.soul.recent_accs)

        # Giam sat do kho: neu vi tri don gian / doi thu treo quan / bi chieu -> danh sac hon, it lo dang hon
        # Co dieu chinh nhe theo phase_feedback (bounded clamp, khong bao gio ep sai so ve 0!)
        base_ep_tol = _clamp(prof.avg_ep_tolerance * (1.22 - 0.36 * elo_norm) - phase_caution, 0.072, 0.165)
        if opp_blundered:
            human_ep_cap = 0.055 if (self._rng.random() < 0.88) else 0.115
        elif board.is_check():
            human_ep_cap = _clamp(base_ep_tol * 0.82, 0.055, 0.110)
        else:
            comp_bonus = _clamp((raw_entropy - 1.0) * 0.025, 0.0, 0.045)
            slip_roll = self._rng.random()
            slip_p = 0.12 + 0.10 * tilt_f + 0.08 * fatigue_f + (0.08 if too_robotic else 0.0)
            if slip_roll < slip_p and board.fullmove_number >= 7 and best_sf_ev > -3.5:
                human_ep_cap = _clamp(base_ep_tol + 0.075 + comp_bonus, 0.125, 0.215)
            else:
                human_ep_cap = _clamp(base_ep_tol + comp_bonus + 0.032 * tilt_f + 0.026 * fatigue_f, 0.080, 0.175)

        if secs_left < 20.0:
            human_ep_cap = max(human_ep_cap, 0.145)
        if secs_left < 8.0:
            human_ep_cap = max(human_ep_cap, 0.220)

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
        is_mate_threat = (best_sf_mate is not None and abs(best_sf_mate) <= 3)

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

            # Yandere Berserk (tilt >= 7): uu tien toi da don an quan / chieu / thi quan mao hiem trong Top-4
            if self.soul.tilt >= 6.0 and u in top4_maia_ucis and (not leaves_h or is_sound_sac):
                if board.is_capture(m) or board.gives_check(m):
                    al += 0.45 * _clamp((self.soul.tilt - 5.0) / 5.0, 0.0, 1.0)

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

            # Smooth EP Penalty (thay vi hard cliff giet sach nuoc di nguoi!)
            if not is_sf_verified:
                if leaves_h:
                    al -= 9.5
                else:
                    al -= (1.15 - min(0.75, p_h * 2.2))
            else:
                if opp_blundered:
                    pen_mult = 6.5
                elif prof.style_mode == "intuition":
                    pen_mult = 2.05
                elif prof.style_mode == "solid":
                    pen_mult = 3.65
                else:
                    pen_mult = 2.65 if allow_soft_inacc else 3.40
                al -= ep_loss * pen_mult
                if ep_loss > human_ep_cap and (my_mate is None or my_mate <= 0):
                    # Giam muot thay vi xoa so hoan toan
                    al -= 2.25 + (ep_loss - human_ep_cap) * 11.0

            if leaves_h and not is_sound_sac:
                # Chi cho phep bo sot nuoc treo nho khi cuc ky can gio (<7s), con lai tranh
                al -= (4.8 if secs_left < 7.0 else 9.5)

            if my_mate is not None and my_mate > 0:
                al += 4.2 / max(1, my_mate)
            elif my_mate is not None and my_mate < 0:
                al -= 9.8

            moves_list.append(m)
            raw_vec.append(rl)
            adj_vec.append(al)
            meta_list.append((
                is_atk_mv, st_tag, cp_loss, my_ev, my_mate,
                is_sf_verified, leaves_h, is_sound_sac, ep_loss, sector
            ))

        if not moves_list:
            return None

        p_raw = self._softmax_np(np.asarray(raw_vec, dtype=np.float64))
        entropy = float(-np.sum(p_raw * np.log(np.clip(p_raw, 1e-9, 1.0))))
        top1_prob = float(np.max(p_raw))

        # Nhiet do co tinh cach, cam xuc, met moi & [ANTI-SF LOCK 3] Tran chinh xac ~89-90%!
        temp_bump = (0.14 if too_robotic else 0.0) + 0.14 * tilt_f + 0.10 * fatigue_f + ceiling_temp_bump
        if self.soul.tilt >= 6.0:
            temp_bump += 0.06
        if opp_blundered:
            eff_temp = _clamp(0.72 + self.persona.temp_offset * 0.45 + ceiling_temp_bump * 0.5, 0.58, 0.96)
            eff_top_p = 0.85
        elif board.fullmove_number <= 6:
            eff_temp = _clamp(1.06 + self.persona.temp_offset * 0.65 + ceiling_temp_bump * 0.6, 0.90, 1.32)
            eff_top_p = 0.96
        elif is_autopilot:
            # Autopilot khi duoc xoa dau khen nhieu (confidence >= 8): giam temp, thien Top-1 Maia nhanh chu quan
            eff_temp = _clamp(0.56 + ceiling_temp_bump * 0.5, 0.48, 0.78)
            eff_top_p = 0.72
        else:
            eff_temp = _clamp(0.96 + self.persona.temp_offset * 0.80 + temp_bump, 0.78, 1.44)
            eff_top_p = 0.95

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
            # Giu luoi an toan chong treo quan/bi chieu het, NHUNG mo rong bien EP cho dung chat nguoi!
            sane_human = [
                idx for idx in order
                if idx == best_idx or (
                    (best_has_neg_mate or meta_list[idx][4] is None or meta_list[idx][4] > 0)
                    and (not meta_list[idx][6] or meta_list[idx][7] or secs_left < 6.5)
                    and (meta_list[idx][8] <= human_ep_cap or (not meta_list[idx][5] and p_raw[idx] >= 0.08))
                )
            ]
            if sane_human:
                order = sane_human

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

        # Chống đánh như Stockfish: nếu vừa đi 3+ nước quá chuẩn mà có nước người khác an toàn -> ưu tiên đổi nhịp!
        if (
            (not opp_blundered)
            and (self._top1_streak >= 3 or too_robotic)
            and len(nuc_indices) >= 2
            and meta_list[nuc_indices[1]][8] <= max(0.115, human_ep_cap)
            and (not meta_list[nuc_indices[1]][6] or meta_list[nuc_indices[1]][7])
            and self._rng.random() < 0.72
        ):
            picked_idx = nuc_indices[1]
        else:
            w_sum = sum(nuc_weights) or 1.0
            picked_idx = self._rng.choices(nuc_indices, weights=[w / w_sum for w in nuc_weights], k=1)[0]

        chosen_move = moves_list[picked_idx]
        chosen_prob = float(p_raw[picked_idx])
        is_atk_ch, st_tag_ch, ch_cp_loss, ch_my_ev, ch_my_mate, _, _, _, ch_ep_loss, ch_sector = meta_list[picked_idx]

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

        if is_post_blunder_shock:
            # Post-Blunder Shock: khung lai 2.5s - 3.5s truoc khi di nuoc tiep theo
            think_s = self._rng.uniform(2.5, 3.5)
            stime_lbl = f"{think_s:.1f}s"
            cursor_style = "post_blunder_shock"
            m_urg = min(m_urg, 0.96)
            brk = f"PostBlunderShock+{brk}"
            self._last_bot_blundered = False
        elif is_memory_avoid and secs_left >= 10.0:
            # Memory Double-Take: luot nhe ve bad_move cu, khung 0.7..1.1s roi vong sang human_fix_move
            think_s = max(think_s, self._rng.uniform(1.35, 2.25))
            stime_lbl = f"{think_s:.1f}s"
            cursor_style = "memory_double_take"
            brk = f"MemoryAvoid+{brk}"
        elif self.soul.tilt >= 7.0 or (is_obvious_recap and secs_left < 45.0):
            # Tilted / Recapture Flick: nhanh, dut khoat 0.2..0.5s
            cursor_style = "tilted_flick" if self.soul.tilt >= 7.0 else "recapture_snap"
            m_urg = max(m_urg, 1.56 if self.soul.tilt >= 7.0 else 1.40)
            if self.soul.tilt >= 7.0 and not opp_blundered:
                think_s = min(think_s, self._rng.uniform(0.32, 0.78))
                stime_lbl = f"{think_s:.1f}s"
        elif self.persona.archetype_key == "solid":
            cursor_style = "calm_solid"

        # Chon cau thoai ngu canh (Vietnamese Bark Engine — khong LLM, cooldown 15..20 van)
        bark_text, bark_typing_s = "", 0.0
        if secs_left < 20.0:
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
            "Em tặng anh con Tốt làm quà làm quen nè~ ăn đi đừng ngại hihi ♡",
            "Nè anh ơi, đồ ăn miễn phí trước mặt kia kìa~ thử ăn xem nào ☆",
            "Em nhường anh một chút xíu thôi nha... đổi lại cho em mượn Vua anh nhé hihi~",
        ],
        "gambit_pivot": [
            "Hứ, bài kia anh thuộc rồi chứ gì, nay em đổi vị xíu thôi~",
            "Biết anh soi bài em rồi nha~ nay em rẽ nhánh nhẹ một xíu cho anh bất ngờ ♡",
            "Ư~ thua bài kia hoài quê quá đi, nay em đổi vị một chút thôi nha hihi!",
        ],
        "late_night": [
            "1-3h sáng rồi anh chưa chịu ngủ hả~ thức khuya đánh với em coi chừng ngủ gật treo Hậu đó nha ♡",
            "Khuya thế này mà anh còn nhớ tới em à? Hihi thương quá nên em săn Vua nhẹ tay xíu~ ☆",
            "Cú đêm ơi, ván này xong đi ngủ nha... không thì em chiếu hết bắt anh ngủ luôn đó~",
        ],
        "long_break": [
            "Ư~ anh bỏ rơi em mấy ngày trời nay mới chịu mở lên à? Em dỗi lắm đó! {days} ngày rồi nha ㅠㅠ",
            "Lâu rồi không gặp anh ơi~ em nhớ anh muốn xỉu, nên nay em tặng anh cái bẫy siêu cay nè ♡",
            "Ủa nay anh quay lại dỗ em hả? Hihi để xem tay anh còn đỡ nổi Gambit của em không~",
        ],
        "personal_habit": [
            "Em biết tỏng anh hay {habit} rồi nha~ ván này đổi bài đi không em bắt bài đó hihi ♡",
            "Lại gặp {opening} quen thuộc của anh rồi~ em ghi hết vào sổ tay nhỏ rồi đó ☆",
            "Thống kê PGN của anh đáng yêu thật, mà thói quen {habit} là dễ bị em bóp lắm nha~",
        ],
        "predator": [
            "Hihi~ thế này thì thành Vua của anh sắp bị em lột sạch rồi đó nha ♡",
            "Anh ơi, chạy đi đâu cho thoát đây~ lưới chiếu của em xinh chưa nè? ☆",
            "Đáng yêu quá đi~ tự mở toang cửa nhà Vua đón em vào chơi luôn kìa hihi!",
            "Hơi khó thở rồi đúng không anh~ ráng gồng thêm 3 nước nữa cho em vui nhé ♡",
        ],
        "queen_trade_hate": [
            "Ư~ anh gạ đổi Hậu làm gì chứ! Nhạt nhẽo muốn khóc luôn á, em không thèm đổi đâu ㅠㅠ",
            "Phồng má rồi đó nha! Anh sợ em quá nên cứ đòi đổi Hậu cầu an hả? Không cho đâu hihi~",
            "Bê tông phòng thủ chán xỉu à~ giữ Hậu lại đánh khô máu với em đi anh ơi ♡",
        ],
        "blunder_self": [
            "Huhu trượt tay xíu thôi mà... anh đừng có cười em nha ㅠㅠ",
            "Ơ kìa... con chuột hư tự dưng nhảy bậy á! Anh nhường em nước này đi mà~",
            "Á ư~ em lag não đúng 1 giây thôi, anh bắt nạt con gái là xấu lắm nha 🥺",
            "Đừng nhìn nước vừa rồi của em nữa mà... quê muốn độn thổ luôn rồi ㅠㅠ",
        ],
        "trap_memory": [
            "Hứ~ em ghi cái bẫy {motif} này vào sổ thù vặt rồi nha! Anh tưởng lừa được em nữa hả ♡",
            "Khoan đã nào anh ơi, cái {motif} bữa trước em còn nhớ dai lắm đó~ không dính nữa đâu hihi!",
            "Chu môi rồi đó nha! Ván trước em ngã ở đây rồi, lần này anh tự chịu đi ☆",
        ],
        "yandere_tilt": [
            "Hihi... anh làm em giận rồi đó♡ em thí hết bàn cờ này để săn Vua anh cho bằng được nha~",
            "Ngoan nào anh ơi, đứng yên để em chiếu hết nhé~ em không muốn thấy Vua anh chạy nữa đâu ♡",
            "Anh cứ chọc em mãi đi~ càng cay em càng yêu... yêu cảm giác lột sạch thành Vua của anh hihi ☆",
        ],
        "time_trouble": [
            "Á gấp!",
            "Nhanh~",
            "Huhu!",
            "Chạy giờ!",
            "Úi ♡",
        ],
        "pat_reply": [
            "Hihi~ được anh xoa đầu sướng quá đi mất ♡ em tự tin bắn cờ luôn đây nè ☆",
            "Ư~ khen nữa đi anh ơi, em vui quá nên đánh nhanh khỏi thèm nghĩ sâu luôn hihi~",
            "Thích ghê á~ anh dễ thương nhất! Em hứa không săn Vua anh ác quá... chắc thế hihi ♡",
        ],
        "teased_reply": [
            "Hứ~ anh dám chọc quê em hả?! Được rồi, em hết nương tay rồi đó nha ♡",
            "Ư... anh xấu tính quá đi! Chuẩn bị đỡ đòn Gambit khô máu của em nhé hihi~",
            "Cười em hả anh? Em ghi thêm một gạch vào sổ thù vặt rồi nha, cẩn thận cái Vua đó ☆",
        ],
        "hurry_reply": [
            "Ư~ giục em hoài à, đi liền đây nè! Nhanh quá anh chóng mặt ráng chịu nha hihi~",
            "Ok thích nhanh thì em chiều anh ngay luôn đây ☆",
            "Biết rồi mà anh ơi, em đi ngay khỏi hối nữa nha~",
        ],
        "draw_accept": [
            "Ư... hôm nay em hơi mệt rồi đó ㅠㅠ thôi nể anh nên em gật đầu tha cho ván này nha ♡",
            "Buồn ngủ xíu rồi... bắt tay hòa nghỉ tí đi anh, ván sau em đòi lại cả vốn lẫn lời đó~",
        ],
        "draw_decline": [
            "Hòa á? Không đời nào đâu anh ơi~ em đang vui mà, chơi tới chiếu hết luôn đi hihi ♡",
            "Xin tha sớm thế anh? Còn lâu em mới buông nha, ngoan ngoãn ngồi đỡ đòn đi nào ☆",
            "Phồng má từ chối luôn! Đang máu săn Vua ai cho anh bỏ chạy thế hihi~",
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

        idx_pick, tmpl = self._rng.choice(fresh)
        habit = "gạ đổi Hậu sớm"
        opening_name = "tủ quen"
        if personal_profile is not None:
            if float(getattr(personal_profile, "trade_equal", 0.0)) >= 0.12:
                habit = "gạ đổi Hậu sớm"
            elif float(getattr(personal_profile, "sacrifice_affinity", 0.0)) >= 0.28:
                habit = "thí quân liều lĩnh"
            elif float(getattr(personal_profile, "flank_pawn_rate", 0.0)) >= 0.18:
                habit = "đẩy tốt cánh sớm"
            opening_name = "Evans/Jobava" if float(getattr(personal_profile, "aggression", 0.0)) >= 0.20 else "Najdorf/Benko"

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

