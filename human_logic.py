# -*- coding: utf-8 -*-
"""
human_logic.py (v4.0 — Personal Mode + Maia3-79M + Evans/Jobava & Najdorf/Benko + PGN Profiler)
Tuong thich voi chess_assistant.py + stockfish-windows-x86-64-universal + Maia3-79M.

Cac nang cap cot loi (v4.0):
  1. Loai bo hoan toan che do Si Nhuc / Auto-Taunt (HUMILIATE & TauntGenerator).
  2. Che do PERSONAL (Maia3-79M + Personal Style Fingerprint + Personal PGN Profiler):
     - Ho tro hoc phong cach ca nhan tu file .pgn (personal.pgn / pgn/*.pgn) theo huong
       CSSLab/maia-individual & Maia4All: trich xuat khai cuoc ca nhan, do ho bao, xu huong
       doi quan, thien huong thi quan, va nhip do tan cong vs phong thu.
     - Bo khai cuoc chu dao Personal tu can bang (78% theo tu + 22% Maia3 tu bien doi + memory.db):
       * Cam Trang: Evans Gambit (1.e4 -> Bc4/b4) & Jobava London (1.d4 -> Nc3/Bf4) + ung bien.
       * Cam Den  : Sicilian Najdorf (1.e4 c5 -> ...a6) & Benko Gambit / Modern Benoni (1.d4 Nf6 c4 c5 d5 b5/e6).
     - Ho tro Polyglot Opening Book (.bin) neu nguoi dung dat file .bin canh tool.
  3. Expected-Points Guardrail (ΔEP) + KL-bounded Style Bias + Attack/Defense Tempo Coupling:
     - Giu phan phoi nuoc di tu nhien cua Maia3-79M, khong ep cp_loss kieu may 2700.
     - Khi dang tan cong / ap dao -> danh dut khoat & nhanh hon (attack_tempo_mult);
       khi phong thu / bi chieu -> cham lai tinh ky hon (defense_tempo_mult).
  4. Bullet 1p Single-Move Safe Predictor + Self-Balancing Anti-Detection.
"""

from collections import Counter
from dataclasses import dataclass, field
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
    ("attacker",  "PersonalAttacker",  "Sát thủ · Tấn công",   0.86, +0.08, +0.62, -0.22, -0.32, +0.10, +0.42, +0.34, 0.022),
    ("tactician", "PersonalTactician", "Chiến thuật · Gài bẫy", 0.94, +0.04, +0.36, -0.05, -0.18, +0.34, +0.18, +0.42, 0.025),
    ("solid",     "PersonalSolid",     "Điềm tĩnh · Vững",      1.08, -0.04, -0.18, +0.46, +0.26, -0.28, -0.12, -0.20, 0.032),
    ("intuition", "PersonalIntuition", "Trực giác · Tự do",     0.90, +0.15, +0.24, -0.10, -0.10, +0.05, +0.22, +0.28, 0.024),
    ("flow",      "PersonalFlow",      "Linh hoạt · Tự nhiên",  0.98, +0.02, +0.20, +0.06, -0.06, +0.00, +0.12, +0.14, 0.027),
)


@dataclass
class PersonalStyleProfile:
    """Ho so phong cach ca nhan (hoc tu memory.db + file PGN, co the tinh chinh bang preset)."""
    name: str = "Personal (Tự học + Evans/Jobava · Najdorf/Benko)"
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


def _build_personal_repertoire_book() -> dict[str, list[tuple[str, float]]]:
    """
    Xay dung bo khai cuoc chu dao Personal bang python-chess tu danh sach bien chuan:
      - Quan Trang: Can bang ~50% Evans Gambit (1.e4) / ~50% Jobava London (1.d4) + ung bien Sicilian/French/Caro/Scandi.
      - Quan Den  : Sicilian Najdorf (vs 1.e4) + Benko Gambit (~65%) / Modern Benoni (~35%) (vs 1.d4).
    """
    raw_map: dict[str, dict[str, float]] = {}

    def _add_lines(side: chess.Color, lines: list[tuple[str, float]]):
        for san_seq, w in lines:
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
                    # Chi giu trong so cua nhanh chia ro rang tai diem re nhanh cuoi cung cua line ngan
                    if idx == len(tokens) - 1 or u not in slot:
                        slot[u] = float(w)
                b.push(mv)

    # 1. WHITE REPERTOIRE: Evans Gambit + Jobava London (can bang 50/50)
    white_branch_points = [
        ("e4", 0.50),
        ("d4", 0.50),
        ("e4 e5 Nf3 Nc6 Bc4 Nf6 d3", 0.65),
        ("e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5", 0.35),
        ("e4 c5 Nf3", 0.72),
        ("e4 c5 Nc3", 0.28),
        ("e4 e6 d4 d5 Nc3", 0.62),
        ("e4 e6 d4 d5 e5", 0.38),
        ("e4 c6 d4 d5 Nc3", 0.58),
        ("e4 c6 d4 d5 e5", 0.42),
        ("d4 d5 Nc3 Nf6 Bf4 Bf5 f3", 0.62),
        ("d4 d5 Nc3 Nf6 Bf4 Bf5 e3", 0.38),
        ("d4 Nf6 Nc3 g6 e4", 0.64),
        ("d4 Nf6 Nc3 g6 Bf4", 0.36),
        ("d4 Nf6 Nc3 e6 e4", 0.52),
        ("d4 Nf6 Nc3 e6 Bf4", 0.48),
    ]
    white_lines = [
        # Evans Gambit (1.e4 e5 2.Nf3 Nc6 3.Bc4 Bc5 4.b4)
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 exd4 O-O dxc3 Qb3", 1.0),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Ba5 d4 d6 Qb3 Qd7 dxe5", 0.85),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Bc5 d4 exd4 cxd4 Bb4+ Bd2", 1.0),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bxb4 c3 Be7 d4 Na5 Nxe5", 1.0),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 Bb6 a4 a6 Nc3", 1.0),
        ("e4 e5 Nf3 Nc6 Bc4 Bc5 b4 d5 exd5 Nxb4 O-O", 1.0),
        ("e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Be7 O-O", 0.65),
        ("e4 e5 Nf3 Nc6 Bc4 Nf6 Ng5 d5 exd5 Na5 Bb5+ c6 dxc6 bxc6 Be2", 0.35),
        ("e4 e5 Nf3 Nf6 Nxe5 d6 Nf3 Nxe4 d4", 1.0),
        # Active responses to Black 1...c5 / e6 / c6 / d5 / d6
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3", 1.0),
        ("e4 c5 Nf3 Nc6 d4 cxd4 Nxd4", 1.0),
        ("e4 c5 Nf3 e6 d4 cxd4 Nxd4", 1.0),
        ("e4 c5 Nc3 Nc6 f4 g6 Nf3", 1.0),
        ("e4 e6 d4 d5 Nc3 Nf6 Bg5", 1.0),
        ("e4 e6 d4 d5 e5 c5 c3", 1.0),
        ("e4 c6 d4 d5 Nc3 dxe4 Nxe4", 1.0),
        ("e4 c6 d4 d5 e5 Bf5 Nf3", 1.0),
        ("e4 d5 exd5 Qxd5 Nc3 Qa5 d4", 1.0),
        ("e4 d6 d4 Nf6 Nc3 g6 Be3", 1.0),
        # Jobava London (1.d4 ... 2.Nc3 ... 3.Bf4)
        ("d4 d5 Nc3 Nf6 Bf4 c5 e3 cxd4 exd4 a6 Bd3", 1.0),
        ("d4 d5 Nc3 Nf6 Bf4 c5 e3 Nc6 Nb5", 1.0),
        ("d4 d5 Nc3 Nf6 Bf4 e6 Nb5 Na6 e3 c6 Nc3", 1.0),
        ("d4 d5 Nc3 Nf6 Bf4 Bf5 f3 e6 g4 Bg6 h4", 1.0),
        ("d4 d5 Nc3 Nf6 Bf4 Bf5 e3 e6 Nf3", 1.0),
        ("d4 d5 Nc3 Nf6 Bf4 g6 e3 Bg7 Qd2 O-O O-O-O", 1.0),
        ("d4 d5 Nc3 Bf5 Bf4 e6 e3", 1.0),
        ("d4 d5 Nc3 c6 Bf4 Bf5 e3 e6 f3", 1.0),
        ("d4 d5 Nc3 e6 Bf4 Nf6 e3", 1.0),
        ("d4 Nf6 Nc3 d5 Bf4 c5 e3", 1.0),
        ("d4 Nf6 Nc3 g6 e4 d6 Be3 Bg7 Qd2", 1.0),
        ("d4 Nf6 Nc3 g6 Bf4 Bg7 e4", 1.0),
        ("d4 Nf6 Nc3 e6 e4 d5 Bg5", 1.0),
        ("d4 Nf6 Nc3 e6 Bf4 d5 e3", 1.0),
        ("d4 Nf6 Nc3 c5 d5 e6 e4", 1.0),
        ("d4 e6 Nc3 d5 Bf4 Nf6 e3", 1.0),
        ("d4 f5 Nc3 Nf6 Bg5 d5 Bxf6", 1.0),
    ]
    _add_lines(chess.WHITE, white_lines)
    _add_lines(chess.WHITE, white_branch_points)

    # 2. BLACK REPERTOIRE: Sicilian Najdorf (vs 1.e4) + Benko Gambit / Modern Benoni (vs 1.d4)
    black_branch_points = [
        ("e4 c5", 0.86),
        ("e4 e5", 0.14),
        ("d4 Nf6", 0.86),
        ("d4 d5", 0.14),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5", 0.68),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e6", 0.32),
        ("d4 Nf6 c4 c5 d5 b5", 0.65),
        ("d4 Nf6 c4 c5 d5 e6", 0.35),
        ("d4 Nf6 Nf3 c5 d5 b5", 0.65),
        ("d4 Nf6 Nf3 c5 d5 e6", 0.35),
    ]
    black_lines = [
        # Sicilian Najdorf (1.e4 c5 2.Nf3 d6 3.d4 cxd4 4.Nxd4 Nf6 5.Nc3 a6)
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Bg5 e6 f4 Be7 Qf3 Qc7 O-O-O Nbd7", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e5 Nb3 Be6 f3 Be7 Qd2 O-O", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be3 e6 f3 b5 Qd2 Bb7", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Be2 e5 Nb3 Be7 O-O O-O", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 Bc4 e6 Bb3 b5 O-O Be7", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 f3 e5 Nb3 Be6", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 a4 e5 Nf3 Be7", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 g3 e5 Nde2 Be7", 1.0),
        ("e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6 h3 e5 Nb3 Be6", 1.0),
        # Anti-Sicilians
        ("e4 c5 Nc3 Nc6 f4 g6 Nf3 Bg7", 1.0),
        ("e4 c5 Nc3 Nc6 Bb5 g6", 1.0),
        ("e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7", 1.0),
        ("e4 c5 c3 Nf6 e5 Nd5 d4 cxd4", 1.0),
        ("e4 c5 d4 cxd4 c3 dxc3 Nxc3 Nc6 Nf3 d6", 1.0),
        ("e4 c5 Nf3 d6 Bb5+ Bd7 Bxd7+ Qxd7", 1.0),
        ("e4 c5 f4 d5 exd5 Nf6", 1.0),
        # Benko Gambit (1.d4 Nf6 2.c4 c5 3.d5 b5)
        ("d4 Nf6 c4 c5 d5 b5 cxb5 a6 bxa6 Bxa6 Nc3 d6 e4 Bxf1 Kxf1 g6", 1.0),
        ("d4 Nf6 c4 c5 d5 b5 cxb5 a6 Nc3 axb5 e4 b4", 1.0),
        ("d4 Nf6 c4 c5 d5 b5 Nf3 g6 cxb5 a6", 1.0),
        ("d4 Nf6 c4 c5 d5 b5 a4 b4", 1.0),
        ("d4 Nf6 c4 c5 d5 b5 Qc2 bxc4 e4 e6", 1.0),
        # Modern Benoni (1.d4 Nf6 2.c4 c5 3.d5 e6 4.Nc3 exd5 5.cxd5 d6)
        ("d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6 e4 g6 Nf3 Bg7", 1.0),
        ("d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6 e4 g6 f4 Bg7", 1.0),
        ("d4 Nf6 c4 c5 d5 e6 Nc3 exd5 cxd5 d6 Nf3 g6 Bf4 Bg7", 1.0),
        # Counters to London / Reti / English
        ("d4 Nf6 Nf3 c5 d5 b5", 1.0),
        ("d4 Nf6 Nf3 c5 d5 e6", 1.0),
        ("d4 Nf6 Nf3 c5 e3 e6", 1.0),
        ("d4 Nf6 Bf4 c5 e3 Qb6 Nc3 cxd4", 1.0),
        ("d4 Nf6 Bf4 c5 d5 b5", 1.0),
        ("d4 Nf6 c4 c5 Nf3 cxd4 Nxd4 e6", 1.0),
        ("c4 c5 Nc3 Nc6 g3 g6", 1.0),
        ("Nf3 Nf6 c4 c5 Nc3 Nc6", 1.0),
    ]
    _add_lines(chess.BLACK, black_lines)
    _add_lines(chess.BLACK, black_branch_points)

    return {k: sorted(v.items(), key=lambda x: x[1], reverse=True) for k, v in raw_map.items()}


PERSONAL_OPENING_BOOK: dict[str, list[tuple[str, float]]] = _build_personal_repertoire_book()
OPENING_REPERTOIRE_BOOK = PERSONAL_OPENING_BOOK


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


class HumanLogicEngine:
    """
    Personal Chess Mind (v5.0):
      - Hoc that tu ca memory.db (van da danh) lan file .pgn (tu dong tron & cap nhat).
      - Tinh cach ro rang, khong bien mat giua cac van (Auto / Attacker / Tactician / Solid / Intuition).
      - Đanh nhu nguoi that: Smooth Human Error Curve, Plan Momentum, Mood/Form/Tilt/Fatigue,
        Anti-Engine-Weirdness, Opening Anti-Spam Balance.
    """

    def __init__(self, seed: int = None, mode_level: str = "personal", db_stats_provider=None, **kwargs):
        self._rng = random.Random(seed)
        self.mode_level = mode_level
        self._db_stats_provider = db_stats_provider
        self._last_db_stats: dict | None = None
        self.style_profile = self._load_merged_profile(force=False)
        self.persona = self._sample_continuous_persona()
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
        if opp_blundered:
            self._confidence = _clamp(self._confidence + 18.0, 0.0, 100.0)
            self._tilt = _clamp(self._tilt - 15.0, 0.0, 100.0)
        elif score_swing >= 0.16 and my_score < 0.42:
            self._tilt = _clamp(self._tilt + 22.0, 0.0, 100.0)
            self._confidence = _clamp(self._confidence - 16.0, 0.0, 100.0)
        else:
            self._tilt *= 0.85

        emo_lbl = "Tự tin" if self._confidence >= 68 else ("Căng thẳng" if self._tilt >= 45 else self.persona.mood_label)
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

        # 1. Khai cuoc Personal (<= nuoc 10): PGN ca nhan -> Polyglot .bin -> Bo doi Evans/Jobava & Najdorf/Benko
        #    Tron bo nho tu hoc (db_book) + CHONG SPAM 1 khai cuoc (can bang e4 vs d4, khong spam 24 vs 2!)
        if board.fullmove_number <= 10 and not opp_blundered and not board.is_check():
            src_entries: list[tuple[str, float]] = []
            src_tag = ""
            src_adherence = 0.72 if prof.style_mode == "intuition" else 0.78
            if prof.pgn_book and b_key in prof.pgn_book:
                src_entries = list(prof.pgn_book[b_key])
                src_tag = "PGN Cá nhân"
                src_adherence = 0.80
            elif (poly_e := lookup_polyglot_book_moves(board)):
                src_entries = list(poly_e)
                src_tag = "Sách .bin"
                src_adherence = 0.80
            elif b_key in PERSONAL_OPENING_BOOK:
                src_entries = list(PERSONAL_OPENING_BOOK[b_key])
                src_tag = "Tủ Personal"
                src_adherence = 0.76 if board.fullmove_number <= 6 else 0.68
            elif prof.db_book and b_key in prof.db_book:
                src_entries = [(u, max(1.0, pl)) for u, pl, _wr in prof.db_book[b_key] if pl >= 2]
                src_tag = "Quen tay DB"
                src_adherence = 0.66

            # Thong ke tan suat da choi tai the co nay de Chong Spam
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
                        if (mate_b is not None and mate_b < 0) or (_expected_points(ev_b, mate_b) < ep_best_sf - 0.115):
                            continue
                    mem_mult = float(opening_weight_fn(b_key, u_b)) if opening_weight_fn else 1.0
                    # Anti-Spam diversity: neu 1 nuoc chiem >65% so van va co >= 6 van -> giam nhe de doi gio (tranh dao nguoc qua manh!)
                    anti_spam = 1.0
                    if tot_db_plays >= 6 and len(src_entries) >= 2:
                        u_plays = db_play_map.get(u_b, (0.0, 0.5))[0]
                        share = u_plays / max(1.0, tot_db_plays)
                        if share > 0.65:
                            anti_spam = _clamp(1.0 - (share - 0.60) * 1.15, 0.56, 1.0)
                        elif share < 0.25:
                            anti_spam = 1.22
                    valid_bk.append((mv_b, max(0.05, float(w_b) * mem_mult * anti_spam)))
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
                        emotion_label=emo_lbl,
                        delay_breakdown=f"{brk}+{src_tag}",
                        is_fast_reflex=fast_ref,
                        mouse_urgency=m_urg,
                        is_blunder_double_take=is_dbl,
                        plan_label="",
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
        fatigue_f = _clamp((board.fullmove_number - 28) * self.persona.fatigue_rate * 4.5, 0.0, 0.45)
        tilt_f = _clamp(self._tilt / 100.0, 0.0, 0.85)
        recent_avg_ep = (sum(self._recent_ep_losses) / len(self._recent_ep_losses)) if self._recent_ep_losses else 0.04
        too_robotic = (len(self._recent_ep_losses) >= 5 and recent_avg_ep < 0.018)

        # Giam sat do kho: neu vi tri don gian / doi thu treo quan / bi chieu -> danh sac hon, it lo dang hon
        base_ep_tol = prof.avg_ep_tolerance * (1.22 - 0.36 * elo_norm)
        if opp_blundered:
            # Van co ~88% co hoi trung phat sac; nhung 12% khong nhan ra het mui may thi sai so nhe hon!
            human_ep_cap = 0.055 if (self._rng.random() < 0.88) else 0.115
        elif board.is_check():
            human_ep_cap = _clamp(base_ep_tol * 0.82, 0.055, 0.110)
        else:
            comp_bonus = _clamp((raw_entropy - 1.0) * 0.025, 0.0, 0.045)
            slip_roll = self._rng.random()
            # ~10-18% co hoi xuat hien nuoc ?! / ? tu nhien cua con nguoi trong trung/tan cuoc phuc tap
            slip_p = 0.12 + 0.10 * tilt_f + 0.08 * fatigue_f + (0.08 if too_robotic else 0.0)
            if slip_roll < slip_p and board.fullmove_number >= 7 and best_sf_ev > -3.5:
                human_ep_cap = _clamp(base_ep_tol + 0.075 + comp_bonus, 0.125, 0.215)
            else:
                human_ep_cap = _clamp(base_ep_tol + comp_bonus + 0.032 * tilt_f + 0.026 * fatigue_f, 0.080, 0.175)

        if secs_left < 20.0:
            human_ep_cap = max(human_ep_cap, 0.145)
        if secs_left < 8.0:
            human_ep_cap = max(human_ep_cap, 0.220)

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

        # Nhiet do co tinh cach, cam xuc, met moi & chong chuoi hoan hao may moc!
        temp_bump = (0.14 if too_robotic else 0.0) + 0.14 * tilt_f + 0.10 * fatigue_f
        if opp_blundered:
            eff_temp = _clamp(0.72 + self.persona.temp_offset * 0.45, 0.58, 0.92)
            eff_top_p = 0.85
        elif board.fullmove_number <= 6:
            eff_temp = _clamp(1.06 + self.persona.temp_offset * 0.65, 0.90, 1.28)
            eff_top_p = 0.96
        else:
            eff_temp = _clamp(0.96 + self.persona.temp_offset * 0.80 + temp_bump, 0.78, 1.38)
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

        plan_vi = self._plan_label_vi(self._current_plan_sector) if self._plan_ttl > 0 else ""
        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 10)
        think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk, opp_move_prob=opp_move_prob,
            opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=opp_blundered,
            my_eval=ch_my_ev, my_mate=ch_my_mate, p_raw=p_raw,
            best_sf_ev=best_sf_ev, sec_sf_ev=sec_sf_ev, is_attacking_move=is_atk_ch,
        )

        return HumanDecision(
            move=chosen_move,
            chosen_prob=chosen_prob,
            entropy=entropy,
            think_secs=think_s,
            pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
            stime_label=stime_lbl,
            persona_name=self.persona.label_vi,
            should_resign=(self._lost_streak >= 4),
            can_accept_draw=(board.fullmove_number >= 28 and 0.44 <= my_score <= 0.56 and board.halfmove_clock >= 12),
            is_book_bias=is_bk,
            style_tag=st_tag_ch,
            emotion_label=emo_lbl,
            alt_hover_move=alt_hover_move if (think_s >= 2.8 and not fast_ref) else None,
            delay_breakdown=brk,
            is_fast_reflex=fast_ref,
            mouse_urgency=m_urg,
            is_attacking_flow=is_atk_ch,
            is_blunder_double_take=is_dbl,
            plan_label=plan_vi,
        )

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
