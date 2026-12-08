# -*- coding: utf-8 -*-
"""
human_logic.py (v3.8 — Bullet 1p Single-Move Safe Predictor + Zero-Desync Board Conservation + Shield15)
Tuong thich 100% voi chess_assistant.py + stockfish-windows-x86-64-universal + UofTCSSLab__Maia3-23M.

Cac nang cap cot loi (v3.8):
  1. Bullet 1p Single-Move Safe Predictor (Du doan chuan 1 nuoc trong RAM + Tu can bang chong lo bot):
     - Giam do sau du doan xuong dung 1 cap nuoc (2 ply) trong RAM, KHONG dat premove do ao len web
       khi doi thu chua di de tranh nhieu Camera/Vision va tranh sai ban co noi bo khi dich di lech.
     - Khop du doan (HIT): phan xa tuc thi theo nhip Bullet tu can bang (gioi han 2-3 nuoc sieu nhanh
       lien tiep roi chen nhip kiem tra mat 0.35-0.75s, giu ti le instant <= 58%).
     - Sai du doan (MISS): huy sach du doan cu, danh nuoc toi uu theo the co thuc, khong lech ban co.
  2. Khien Chuan Xac 15 Nuoc Dau (Early-Game 15-Move Precision Shield):
     - Trong 15 nuoc dau (fullmove <= 15), siet chat tran cp_loss <= 0.24 pawn (0.18 khi trung phat blunder),
       loc bo nuoc treo quan/mat the, tat random inaccuracy va giam nhiet do softmax, giu nguyen
       phong cach dien cuong + cac nuoc thi quan dung chuan.
  3. Bo Khai Cuoc Co Dinh (Deterministic Repertoire toi nuoc 12):
     - Cam Trang: Vienna Gambit (Chu dao ~82%) + Evans Gambit (Loi phu ~18%) + Ung bien co dinh.
     - Cam Den: 3 tru cot Sicilian Dragon + Benko Gambit + Marshall Attack + Ung bien co dinh.
  4. Manic Berserker Engine + Cognitive Delay v3.4 + TauntGenerator v3.4 (song ngu EN/VI).
"""

import math
import random
import time
from dataclasses import dataclass
import numpy as np
import chess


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
    """Nen muot 2 bien bang tanh -> Xoa sach cot gai don diem tren bieu do 100 van."""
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
    speed_factor: float
    temp_offset: float
    attack_bias: float
    solid_bias: float
    cruelty_bias: float
    resign_threshold: float
    peak_move: float
    peak_width: float
    sigma_s2: float
    tank_prob: float
    ar_momentum: float
    fatigue_rate: float
    typing_wpm: float = 78.0


_ARCHETYPES = (
    ("Berserker", "Cuồng sát điên cuồng",    0.79, +0.07, +0.48, -0.18, 1.65, 0.022, 96.0),
    ("Predator",  "Sát thủ Vienna & Evans",  0.84, +0.05, +0.36, -0.12, 1.50, 0.026, 90.0),
    ("Tactical",  "Cáo điên thí quân",       0.92, +0.03, +0.34, -0.06, 1.38, 0.032, 82.0),
    ("Street",    "Kỳ thủ bão táp",          0.81, +0.08, +0.42, -0.15, 1.58, 0.028, 94.0),
)

# AUTO-GENERATED DETERMINISTIC OPENING REPERTOIRE (synced from src/engine/openingRepertoire.ts)
# BEGIN_OPENING_REPERTOIRE_BOOK
OPENING_REPERTOIRE_BOOK: dict[str, list[tuple[str, float]]] = {
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w": [("e2e4", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w": [("b1c3", 0.82), ("g1f3", 0.18)],
    "rnbqkb1r/pppp1ppp/5n2/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkb1r/pppp1ppp/5n2/8/4Pp2/2N5/PPPP2PP/R1BQKBNR w": [("e4e5", 1)],
    "rnb1kb1r/ppppqppp/5n2/4P3/5p2/2N5/PPPP2PP/R1BQKBNR w": [("d1e2", 1)],
    "rnbqkbnr/pppp1ppp/8/4P3/5p2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 0.78), ("d2d4", 0.22)],
    "rnbqkb1r/ppp2ppp/5n2/3pp3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("f4e5", 1)],
    "rnbqkb1r/ppp2ppp/8/3pP3/4n3/2N5/PPPP2PP/R1BQKBNR w": [("d1f3", 0.72), ("g1f3", 0.28)],
    "r1bqkb1r/ppp2ppp/2n5/3pP3/4n3/2N2Q2/PPPP2PP/R1B1KBNR w": [("f1b5", 1)],
    "rnbqkb1r/ppp3pp/8/3pPp2/4n3/2N2Q2/PPPP2PP/R1B1KBNR w": [("d2d3", 1)],
    "rnbqk2r/ppp1bppp/8/3pP3/4n3/2N2N2/PPPP2PP/R1BQKB1R w": [("d2d4", 1)],
    "rnbqk2r/ppp2ppp/8/2bpP3/4n3/2N2N2/PPPP2PP/R1BQKB1R w": [("d2d4", 1)],
    "rn1qkb1r/ppp2ppp/8/3pP3/4n1b1/2N2N2/PPPP2PP/R1BQKB1R w": [("d1e2", 1)],
    "r1bqkb1r/pppp1ppp/2n2n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("f4e5", 1)],
    "r1bqkb1r/pppp1ppp/5n2/4n3/4P3/2N5/PPPP2PP/R1BQKBNR w": [("d2d4", 1)],
    "rnbqk2r/pppp1ppp/5n2/2b1p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("f4e5", 1)],
    "rnbqkb1r/ppp2ppp/3p1n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 0.86), ("f1c4", 0.14)],
    "r1bqkbnr/pppp1ppp/2n5/8/4Pp2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "r1bqkbnr/pppp1p1p/2n5/6p1/4Pp2/2N2N2/PPPP2PP/R1BQKB1R w": [("f1c4", 0.68), ("h2h4", 0.32)],
    "r1bqkbnr/pppp1p1p/2n5/8/2B1Ppp1/2N2N2/PPPP2PP/R1BQK2R w": [("e1g1", 1)],
    "r1bqk1nr/pppp1pbp/2n5/6p1/2B1Pp2/2N2N2/PPPP2PP/R1BQK2R w": [("d2d4", 1)],
    "r1bqkbnr/ppp2ppp/2np4/8/4Pp2/2N2N2/PPPP2PP/R1BQKB1R w": [("d2d4", 1)],
    "r1bqk1nr/ppppbppp/2n5/8/4Pp2/2N2N2/PPPP2PP/R1BQKB1R w": [("f1c4", 1)],
    "r1bqk1nr/pppp1ppp/2n5/2b1p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "r1bqkbnr/ppp2ppp/2np4/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/2N5/PPPP1PPP/R1BQK1NR w": [("d1g4", 1)],
    "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/2N5/PPPP1PPP/R1BQK1NR w": [("f2f4", 0.78), ("d2d3", 0.22)],
    "rnbqk1nr/pppp1ppp/8/2b1p3/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqk1nr/ppp2ppp/3p4/2b1p3/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "rnbqk1nr/pppp1ppp/8/2b5/4Pp2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/2N5/PPPP1PPP/R1BQKBNR w": [("d1g4", 0.85), ("f2f4", 0.15)],
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w": [("f1c4", 1)],
    "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w": [("b2b4", 1)],
    "r1bqk1nr/pppp1ppp/2n5/4p3/1bB1P3/5N2/P1PP1PPP/RNBQK2R w": [("c2c3", 1)],
    "r1bqk1nr/pppp1ppp/2n5/b3p3/2B1P3/2P2N2/P2P1PPP/RNBQK2R w": [("d2d4", 1)],
    "r1bqk1nr/pppp1ppp/2n5/b7/2BpP3/2P2N2/P4PPP/RNBQK2R w": [("e1g1", 1)],
    "r1bqk1nr/pppp1ppp/2n5/2b1p3/2B1P3/2P2N2/P2P1PPP/RNBQK2R w": [("d2d4", 1)],
    "r1bqk1nr/ppppbppp/2n5/4p3/2B1P3/2P2N2/P2P1PPP/RNBQK2R w": [("d2d4", 1)],
    "r1bqk1nr/pppp1ppp/2nb4/4p3/2B1P3/2P2N2/P2P1PPP/RNBQK2R w": [("d2d4", 1)],
    "r1bqk1nr/pppp1ppp/1bn5/4p3/1PB1P3/5N2/P1PP1PPP/RNBQK2R w": [("a2a4", 0.8), ("b4b5", 0.2)],
    "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w": [("f3g5", 1)],
    "r1bqkb1r/ppp2ppp/2n2n2/3pp1N1/2B1P3/8/PPPP1PPP/RNBQK2R w": [("e4d5", 1)],
    "r1bqkb1r/ppp2ppp/2n5/3np1N1/2B5/8/PPPP1PPP/RNBQK2R w": [("g5f7", 1)],
    "r1bqkb1r/ppp2ppp/5n2/n2Pp1N1/2B5/8/PPPP1PPP/RNBQK2R w": [("c4b5", 1)],
    "rnbqkb1r/pppp1ppp/5n2/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w": [("b1c3", 0.85), ("f3e5", 0.15)],
    "rnbqkbnr/ppp2ppp/3p4/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w": [("d2d4", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w": [("b1c3", 1)],
    "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkbnr/pp2pppp/3p4/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkbnr/pp1p1ppp/4p3/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkbnr/pp1ppp1p/6p1/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR w": [("f2f4", 1)],
    "r1bqkbnr/pp1ppp1p/2n3p1/2p5/4PP2/2N5/PPPP2PP/R1BQKBNR w": [("g1f3", 1)],
    "r1bqk1nr/pp1pppbp/2n3p1/2p5/4PP2/2N2N2/PPPP2PP/R1BQKB1R w": [("f1b5", 0.72), ("f1c4", 0.28)],
    "rnbqkbnr/pp1ppppp/2p5/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqkbnr/pp2pppp/2p5/3p4/3PP3/8/PPP2PPP/RNBQKBNR w": [("f2f3", 1)],
    "rnbqkbnr/pp2pppp/2p5/8/3Pp3/5P2/PPP3PP/RNBQKBNR w": [("f3e4", 1)],
    "rnbqkbnr/pp3ppp/2p1p3/3p4/3PP3/5P2/PPP3PP/RNBQKBNR w": [("b1c3", 1)],
    "rnbqkbnr/pppp1ppp/4p3/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqkbnr/ppp2ppp/4p3/3p4/3PP3/8/PPP2PPP/RNBQKBNR w": [("b1c3", 1)],
    "rnbqkb1r/ppp2ppp/4pn2/3p4/3PP3/2N5/PPP2PPP/R1BQKBNR w": [("e4e5", 0.78), ("c1g5", 0.22)],
    "rnbqkb1r/pppn1ppp/4p3/3pP3/3P4/2N5/PPP2PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqk1nr/ppp2ppp/4p3/3p4/1b1PP3/2N5/PPP2PPP/R1BQKBNR w": [("e4e5", 1)],
    "rnbqkbnr/ppp2ppp/4p3/8/3Pp3/2N5/PPP2PPP/R1BQKBNR w": [("c3e4", 1)],
    "rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w": [("e4d5", 1)],
    "rnb1kbnr/ppp1pppp/8/3q4/8/8/PPPP1PPP/RNBQKBNR w": [("b1c3", 1)],
    "rnbqkb1r/ppp1pppp/5n2/3P4/8/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 0.85), ("c2c4", 0.15)],
    "rnbqkbnr/ppp1pppp/3p4/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqkb1r/ppp1pppp/3p1n2/8/3PP3/8/PPP2PPP/RNBQKBNR w": [("b1c3", 1)],
    "rnbqkb1r/ppp1pp1p/3p1np1/8/3PP3/2N5/PPP2PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkbnr/pppppp1p/6p1/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqk1nr/ppppppbp/6p1/8/3PP3/8/PPP2PPP/RNBQKBNR w": [("b1c3", 1)],
    "rnbqk1nr/ppp1ppbp/3p2p1/8/3PP3/2N5/PPP2PPP/R1BQKBNR w": [("f2f4", 1)],
    "rnbqkb1r/pppppppp/5n2/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("e4e5", 1)],
    "rnbqkb1r/pppppppp/8/3nP3/8/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqkb1r/ppp1pppp/3p4/3nP3/3P4/8/PPP2PPP/RNBQKBNR w": [("c2c4", 1)],
    "rnbqkb1r/ppp1pppp/1n1p4/4P3/2PP4/8/PP3PPP/RNBQKBNR w": [("f2f4", 1)],
    "rnbqkbnr/p1pppppp/1p6/8/4P3/8/PPPP1PPP/RNBQKBNR w": [("d2d4", 1)],
    "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b": [("c7c5", 0.62), ("e7e5", 0.38)],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b": [("d7d6", 1)],
    "rnbqkbnr/pp2pppp/3p4/2p5/3PP3/5N2/PPP2PPP/RNBQKB1R b": [("c5d4", 1)],
    "rnbqkbnr/pp2pppp/3p4/8/3NP3/8/PPP2PPP/RNBQKB1R b": [("g8f6", 1)],
    "rnbqkb1r/pp2pppp/3p1n2/8/3NP3/2N5/PPP2PPP/R1BQKB1R b": [("g7g6", 1)],
    "rnbqkb1r/pp2pp1p/3p1np1/8/3NP3/2N1B3/PPP2PPP/R2QKB1R b": [("f8g7", 1)],
    "rnbqk2r/pp2ppbp/3p1np1/8/3NP3/2N1BP2/PPP3PP/R2QKB1R b": [("e8g8", 1)],
    "rnbq1rk1/pp2ppbp/3p1np1/8/3NP3/2N1BP2/PPPQ2PP/R3KB1R b": [("b8c6", 1)],
    "r1bq1rk1/pp2ppbp/2np1np1/8/3NP3/2N1BP2/PPPQ2PP/2KR1B1R b": [("d6d5", 0.9), ("c6d4", 0.1)],
    "r1bq1rk1/pp2ppbp/2np1np1/8/2BNP3/2N1BP2/PPPQ2PP/R3K2R b": [("c8d7", 0.78), ("c6d4", 0.22)],
    "rnbqkb1r/pp2pp1p/3p1np1/8/3NP3/2N5/PPP1BPPP/R1BQK2R b": [("f8g7", 1)],
    "rnbqkb1r/pp2pp1p/3p1np1/8/2BNP3/2N5/PPP2PPP/R1BQK2R b": [("f8g7", 1)],
    "rnbqkb1r/pp2pp1p/3p1np1/8/3NPP2/2N5/PPP3PP/R1BQKB1R b": [("f8g7", 0.85), ("b8c6", 0.15)],
    "rnbqkb1r/pp2pp1p/3p1np1/8/3NP3/2N3P1/PPP2P1P/R1BQKB1R b": [("f8g7", 1)],
    "rnbqkbnr/pp2pppp/3p4/1Bp5/4P3/5N2/PPPP1PPP/RNBQK2R b": [("c8d7", 1)],
    "rnbqkbnr/pp2pppp/3p4/2p5/2B1P3/5N2/PPPP1PPP/RNBQK2R b": [("g8f6", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/2N5/PPPP1PPP/R1BQKBNR b": [("b8c6", 1)],
    "r1bqkbnr/pp1ppppp/2n5/2p5/4PP2/2N5/PPPP2PP/R1BQKBNR b": [("g7g6", 1)],
    "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/2N3P1/PPPP1P1P/R1BQKBNR b": [("g7g6", 1)],
    "r1bqkbnr/pp1ppppp/2n5/2p5/4P3/2N2N2/PPPP1PPP/R1BQKB1R b": [("g7g6", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/4P3/2P5/PP1P1PPP/RNBQKBNR b": [("g8f6", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2p1P3/8/2P5/PP1P1PPP/RNBQKBNR b": [("f6d5", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/4PP2/8/PPPP2PP/RNBQKBNR b": [("d7d5", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/2B1P3/8/PPPP1PPP/RNBQK1NR b": [("e7e6", 1)],
    "rnbqkbnr/pp1ppppp/8/2p5/3PP3/8/PPP2PPP/RNBQKBNR b": [("c5d4", 1)],
    "rnbqkbnr/pp1ppppp/8/8/3pP3/2P5/PP3PPP/RNBQKBNR b": [("d4c3", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b": [("b8c6", 1)],
    "r1bqkbnr/pppp1ppp/2n5/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R b": [("a7a6", 1)],
    "r1bqkbnr/1ppp1ppp/p1n5/4p3/B3P3/5N2/PPPP1PPP/RNBQK2R b": [("g8f6", 1)],
    "r1bqkb1r/1ppp1ppp/p1n2n2/4p3/B3P3/5N2/PPPP1PPP/RNBQ1RK1 b": [("f8e7", 1)],
    "r1bqk2r/1pppbppp/p1n2n2/4p3/B3P3/5N2/PPPP1PPP/RNBQR1K1 b": [("b7b5", 1)],
    "r1bqk2r/2ppbppp/p1n2n2/1p2p3/4P3/1B3N2/PPPP1PPP/RNBQR1K1 b": [("e8g8", 1)],
    "r1bq1rk1/2ppbppp/p1n2n2/1p2p3/4P3/1BP2N2/PP1P1PPP/RNBQR1K1 b": [("d7d5", 1)],
    "r1bq1rk1/2p1bppp/p1n2n2/1p1Pp3/8/1BP2N2/PP1P1PPP/RNBQR1K1 b": [("f6d5", 1)],
    "r1bq1rk1/2p1bppp/p1n5/1p1nN3/8/1BP5/PP1P1PPP/RNBQR1K1 b": [("c6e5", 1)],
    "r1bq1rk1/2p1bppp/p7/1p1nR3/8/1BP5/PP1P1PPP/RNBQ2K1 b": [("c7c6", 1)],
    "r1bq1rk1/4bppp/p1p5/1p1nR3/3P4/1BP5/PP3PPP/RNBQ2K1 b": [("e7d6", 1)],
    "r1bq1rk1/2ppbppp/p1n2n2/1p2p3/P3P3/1B3N2/1PPP1PPP/RNBQR1K1 b": [("c8b7", 1)],
    "r1bq1rk1/2ppbppp/p1n2n2/1p2p3/4P3/1B3N1P/PPPP1PP1/RNBQR1K1 b": [("c8b7", 1)],
    "r1bq1rk1/2ppbppp/p1n2n2/1p2p3/3PP3/1B3N2/PPP2PPP/RNBQR1K1 b": [("d7d6", 1)],
    "r1bqkbnr/1ppp1ppp/p1B5/4p3/4P3/5N2/PPPP1PPP/RNBQK2R b": [("d7c6", 1)],
    "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b": [("g8f6", 1)],
    "r1bqkb1r/pppp1ppp/2n2n2/4p1N1/2B1P3/8/PPPP1PPP/RNBQK2R b": [("d7d5", 1)],
    "r1bqkb1r/ppp2ppp/2n2n2/3Pp1N1/2B5/8/PPPP1PPP/RNBQK2R b": [("c6a5", 0.78), ("b7b5", 0.22)],
    "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R b": [("f6e4", 1)],
    "r1bqkbnr/pppp1ppp/2n5/4p3/3PP3/5N2/PPP2PPP/RNBQKB1R b": [("e5d4", 1)],
    "r1bqkbnr/pppp1ppp/2n5/8/3NP3/8/PPP2PPP/RNBQKB1R b": [("g8f6", 1)],
    "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/2N2N2/PPPP1PPP/R1BQKB1R b": [("g8f6", 1)],
    "r1bqkb1r/pppp1ppp/2n2n2/1B2p3/4P3/2N2N2/PPPP1PPP/R1BQK2R b": [("c6d4", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/4P3/2N5/PPPP1PPP/R1BQKBNR b": [("g8f6", 1)],
    "rnbqkb1r/pppp1ppp/5n2/4p3/4PP2/2N5/PPPP2PP/R1BQKBNR b": [("d7d5", 1)],
    "rnbqkb1r/ppp2ppp/5n2/3pP3/4P3/2N5/PPPP2PP/R1BQKBNR b": [("f6e4", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/2B1P3/8/PPPP1PPP/RNBQK1NR b": [("g8f6", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/4PP2/8/PPPP2PP/RNBQKBNR b": [("e5f4", 1)],
    "rnbqkbnr/pppp1ppp/8/8/4Pp2/5N2/PPPP2PP/RNBQKB1R b": [("g7g5", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/3PP3/8/PPP2PPP/RNBQKBNR b": [("e5d4", 1)],
    "rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b": [("g8f6", 1)],
    "rnbqkb1r/pppppppp/5n2/8/2PP4/8/PP2PPPP/RNBQKBNR b": [("c7c5", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2pP4/2P5/8/PP2PPPP/RNBQKBNR b": [("b7b5", 1)],
    "rnbqkb1r/p2ppppp/5n2/1PpP4/8/8/PP2PPPP/RNBQKBNR b": [("a7a6", 1)],
    "rnbqkb1r/3ppppp/P4n2/2pP4/8/8/PP2PPPP/RNBQKBNR b": [("g7g6", 0.65), ("c8a6", 0.35)],
    "rnbqkb1r/3ppp1p/P4np1/2pP4/8/2N5/PP2PPPP/R1BQKBNR b": [("c8a6", 1)],
    "rnbqkb1r/3ppppp/pP3n2/2pP4/8/8/PP2PPPP/RNBQKBNR b": [("d7d6", 0.65), ("d8b6", 0.35)],
    "rnbqkb1r/3ppppp/p4n2/1PpP4/8/4P3/PP3PPP/RNBQKBNR b": [("g7g6", 1)],
    "rnbqkb1r/3ppppp/p4n2/1PpP4/8/5P2/PP2P1PP/RNBQKBNR b": [("e7e6", 1)],
    "rnbqkb1r/3ppppp/p4n2/1PpP4/8/2N5/PP2PPPP/R1BQKBNR b": [("a6b5", 1)],
    "rnbqkb1r/p2ppppp/5n2/1ppP4/2P5/5N2/PP2PPPP/RNBQKB1R b": [("g7g6", 0.78), ("b5c4", 0.22)],
    "rnbqkb1r/p2ppppp/5n2/1ppP4/P1P5/8/1P2PPPP/RNBQKBNR b": [("b5b4", 1)],
    "rnbqkb1r/p2ppppp/5n2/1ppP4/2P5/8/PPQ1PPPP/RNB1KBNR b": [("b5c4", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2p5/2PP4/5N2/PP2PPPP/RNBQKB1R b": [("c5d4", 1)],
    "rnbqkb1r/pp1ppppp/5n2/8/2PN4/8/PP2PPPP/RNBQKB1R b": [("e7e5", 0.8), ("g7g6", 0.2)],
    "rnbqkb1r/pp1ppppp/5n2/2p5/2PP4/4P3/PP3PPP/RNBQKBNR b": [("c5d4", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2P5/2P5/8/PP2PPPP/RNBQKBNR b": [("e7e6", 1)],
    "rnbqkb1r/pppppppp/5n2/8/3P1B2/8/PPP1PPPP/RN1QKBNR b": [("c7c5", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2p5/3P1B2/4P3/PPP2PPP/RN1QKBNR b": [("d8b6", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2p5/3P1B2/2P5/PP2PPPP/RN1QKBNR b": [("d8b6", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2pP4/5B2/8/PPP1PPPP/RN1QKBNR b": [("d8b6", 1)],
    "rnbqkb1r/pppppppp/5n2/6B1/3P4/8/PPP1PPPP/RN1QKBNR b": [("f6e4", 1)],
    "rnbqkb1r/pppppppp/8/8/3PnB2/8/PPP1PPPP/RN1QKBNR b": [("c7c5", 1)],
    "rnbqkb1r/pppppppp/5n2/8/3P4/2N5/PPP1PPPP/R1BQKBNR b": [("d7d5", 1)],
    "rnbqkb1r/ppp1pppp/5n2/3p4/3P1B2/2N5/PPP1PPPP/R2QKBNR b": [("c7c5", 1)],
    "rnbqkb1r/pppppppp/5n2/8/3P4/5N2/PPP1PPPP/RNBQKB1R b": [("c7c5", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2pP4/8/5N2/PPP1PPPP/RNBQKB1R b": [("b7b5", 1)],
    "rnbqkb1r/pp1ppppp/5n2/2p5/3P4/4PN2/PPP2PPP/RNBQKB1R b": [("g7g6", 1)],
    "rnbqkb1r/pppppppp/5n2/8/3P4/4P3/PPP2PPP/RNBQKBNR b": [("c7c5", 1)],
    "rnbqkbnr/pppppppp/8/8/2P5/8/PP1PPPPP/RNBQKBNR b": [("e7e5", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/2P5/2N5/PP1PPPPP/R1BQKBNR b": [("g8f6", 1)],
    "rnbqkb1r/pppp1ppp/5n2/4p3/2P5/2N3P1/PP1PPP1P/R1BQKBNR b": [("d7d5", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/2P5/6P1/PP1PPP1P/RNBQKBNR b": [("g8f6", 1)],
    "rnbqkbnr/pppppppp/8/8/8/5N2/PPPPPPPP/RNBQKB1R b": [("g8f6", 1)],
    "rnbqkb1r/pppppppp/5n2/8/2P5/5N2/PP1PPPPP/RNBQKB1R b": [("c7c5", 1)],
    "rnbqkb1r/pppppppp/5n2/8/8/5NP1/PPPPPP1P/RNBQKB1R b": [("d7d5", 1)],
    "rnbqkbnr/pppppppp/8/8/5P2/8/PPPPP1PP/RNBQKBNR b": [("e7e5", 1)],
    "rnbqkbnr/pppp1ppp/8/4P3/8/8/PPPPP1PP/RNBQKBNR b": [("d7d6", 1)],
    "rnbqkbnr/ppp2ppp/3P4/8/8/8/PPPPP1PP/RNBQKBNR b": [("f8d6", 1)],
    "rnbqkbnr/pppppppp/8/8/8/1P6/P1PPPPPP/RNBQKBNR b": [("e7e5", 1)],
    "rnbqkbnr/pppp1ppp/8/4p3/8/1P6/PBPPPPPP/RN1QKBNR b": [("b8c6", 1)],
    "rnbqkbnr/pppppppp/8/8/8/6P1/PPPPPP1P/RNBQKBNR b": [("d7d5", 1)],
    "rnbqkbnr/ppp1pppp/8/3p4/8/6P1/PPPPPPBP/RNBQK1NR b": [("e7e5", 1)],
    "rnbqkbnr/pppppppp/8/8/8/2N5/PPPPPPPP/R1BQKBNR b": [("d7d5", 1)],
}
# END_OPENING_REPERTOIRE_BOOK


EARLY_SHIELD_MAX_MOVE = 15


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
    predator_active: bool = False
    is_blunder_double_take: bool = False
    cruelty_tag: str = ""
    taunt_text: str = ""
    taunt_followup: str = ""
    taunt_typing_s: float = 0.0
    emotion_label: str = "Điềm tĩnh"
    alt_hover_move: chess.Move | None = None
    delay_breakdown: str = ""
    is_fast_reflex: bool = False
    mouse_urgency: float = 1.15
    is_manic_mode: bool = False
    early_shield_active: bool = False


class TauntGenerator:
    """
    He thong chat gia lap nguoi that tren Chess.com/Lichess (v3.4):
      - Ngan sach chat moi van (Per-game budget: 0..3 tin giua van + 1 slot gg cuoi van)
      - Cooldown kep: Move-gap ngau nhien (5..14 nuoc) + Wall-clock thuc (26..52 giay)
      - Im lang tuyet doi khi can gio (< 18s) tranh mat tap trung nhu nguoi that
      - Pha tron 3 tang do dai tu nhien: ~48% micro ("?", "ty", "oof", "ủa?"),
        ~37% cau ngan doi thuong ("misclick?", "tặng hậu à"), ~15% cau ca khia manh.
    """

    MICRO_EN = {
        "HANG_QUEEN": ["??", "ty", "free queen?", "oops", "rip queen", "wait?", "misclick?"],
        "OPP_SLOW_BLUNDER": ["??", "all that time?", "oof", "wild", "bruh"],
        "HANG_PIECE": ["ty", "free", "oops", "?", "yoink"],
        "FORK_OR_PIN": ["fork", "oof", "rip", "pick one"],
        "UNDERPROMOTE": ["flex", "no queen needed", "lol"],
        "MISSED_MATE": ["phew", "u had it", "whew", "lucky me"],
        "KING_HUNT": ["run", "nowhere to hide", "oof"],
        "OPENING_SUS": ["?", "interesting", "bold"],
        "BLUNDER_GENERAL": ["?", "??", "oof", "bro?", "hmm"],
        "CRUSHING": ["gg?", "rip", "tough"],
        "CHECKMATE": ["gg", "gg wp", "gg!", "ggs"],
        "OPENING_GL": ["gl hf", "gl", "hf", "glhf"],
    }

    MICRO_VI = {
        "HANG_QUEEN": ["??", "ủa?", "xin nhé", "trượt tay à?", "toang hậu", "hả??"],
        "OPP_SLOW_BLUNDER": ["ngâm lâu thế?", "ủa??", "toang", "ảo thế"],
        "HANG_PIECE": ["xin nhé", "free à", "ủa?", "nhầm ô rồi"],
        "FORK_OR_PIN": ["bắt đôi nhé", "toang rồi", "chọn đi bạn"],
        "UNDERPROMOTE": ["khỏi hậu luôn", "flex nhẹ"],
        "MISSED_MATE": ["hú hồn", "suýt chết", "may quá"],
        "KING_HUNT": ["chạy đâu đây", "vua lạnh gáy"],
        "OPENING_SUS": ["lạ nhỉ", "?", "khai cuộc gì thế"],
        "BLUNDER_GENERAL": ["?", "??", "toang", "hơi lỗi rồi"],
        "CRUSHING": ["gg chưa?", "căng rồi đấy"],
        "CHECKMATE": ["gg", "gg wp", "hay lắm gg"],
        "OPENING_GL": ["gl hf", "chào bạn", "chơi vui nhé", "gl"],
    }

    CASUAL_EN = {
        "HANG_QUEEN": [
            "ty for the queen lol",
            "wait did u misclick the queen?",
            "free queen ill take it",
            "botez gambit?",
        ],
        "OPP_SLOW_BLUNDER": [
            "thought for {opp_sec}s just for that?",
            "all that clock for that move oof",
            "{opp_sec}s and still blundered ngl",
        ],
        "HANG_PIECE": [
            "think u left that hanging",
            "free piece ty",
            "that piece was wide open ngl",
        ],
        "FORK_OR_PIN": [
            "tough fork, pick one",
            "classic fork ngl",
            "two for one",
        ],
        "UNDERPROMOTE": [
            "dont even need a queen here",
            "queen is overkill tbh",
        ],
        "MISSED_MATE": [
            "thought i was dead there ngl",
            "u had the win right there",
        ],
        "KING_HUNT": [
            "king going for a walk",
            "bold king walk ngl",
        ],
        "OPENING_SUS": [
            "interesting opening ngl",
            "what opening is this lol",
        ],
        "BLUNDER_GENERAL": [
            "u sure about that move?",
            "kinda sus move ngl",
            "tough slip right there",
        ],
        "CRUSHING": [
            "looks pretty gg from here",
            "tough position to hold ngl",
        ],
        "CHECKMATE": [
            "gg wp",
            "gg go next",
            "checkmate gg",
        ],
    }

    CASUAL_VI = {
        "HANG_QUEEN": [
            "tặng hậu luôn hả",
            "trượt tay nhầm ô rồi đúng không",
            "cảm ơn con hậu nhé",
        ],
        "OPP_SLOW_BLUNDER": [
            "nghĩ tận {opp_sec}s mà đi nước đó hơi phí",
            "ngâm {opp_sec}s vẫn sót à bạn",
        ],
        "HANG_PIECE": [
            "quân đó treo rồi mình xin nhé",
            "quên bảo vệ ô đó rồi",
        ],
        "FORK_OR_PIN": [
            "bắt đôi rồi chọn giữ con nào đây",
            "dính bắt đôi ngọt quá",
        ],
        "UNDERPROMOTE": [
            "không cần hậu đâu con này đủ rồi",
        ],
        "MISSED_MATE": [
            "suýt nữa mình xong phim may bạn bỏ qua",
        ],
        "KING_HUNT": [
            "vua đi dạo hơi xa nhà rồi",
        ],
        "OPENING_SUS": [
            "khai cuộc lạ đấy",
        ],
        "BLUNDER_GENERAL": [
            "nước vừa rồi hơi mạo hiểm đấy",
            "sai một ly đi cả ván rồi",
        ],
        "CRUSHING": [
            "thế này có vẻ ngã ngũ rồi nhỉ",
            "gồng tiếp hả bạn",
        ],
        "CHECKMATE": [
            "chiếu hết, gg wp",
            "gg ván sau làm lại nhé",
        ],
    }

    PUNCHLINE_EN = {
        "HANG_QUEEN": [
            "nah bro aint no way you just dropped the queen like that",
            "mouse slipped or brain slipped? free queen either way",
            "free queen?? appreciate the charity tbh",
        ],
        "OPP_SLOW_BLUNDER": [
            "bro sat there for {opp_sec}s calculating just to blunder??",
            "{opp_sec}s on the clock straight into a blunder is wild",
        ],
        "HANG_PIECE": [
            "bro handing out free pieces like candy",
            "caught in 4k hanging a whole piece",
        ],
        "FORK_OR_PIN": [
            "diabolical fork, pick your poison",
            "lined up like bowling pins ngl",
        ],
        "UNDERPROMOTE": [
            "no queen needed, hitting u with the underpromote",
        ],
        "MISSED_MATE": [
            "had it on a silver platter and walked right past it",
        ],
        "KING_HUNT": [
            "why is your king going on a road trip mid board lol",
        ],
        "OPENING_SUS": [
            "bro invented a brand new losing opening on move 4",
        ],
        "BLUNDER_GENERAL": [
            "nah what on earth was that move",
            "one slip and the whole board collapsed oof",
        ],
        "CRUSHING": [
            "resign button is right there bro, save the elo",
            "gg go next, tough spot",
        ],
        "CHECKMATE": [
            "gg ez, thanks for the game",
            "checkmate, gg go next",
        ],
    }

    PUNCHLINE_VI = {
        "HANG_QUEEN": [
            "ủa tặng hậu luôn hả, chơi cờ hay làm từ thiện vậy",
            "thả hậu kiểu này tay bấm nhanh hơn não rồi",
        ],
        "OPP_SLOW_BLUNDER": [
            "ngâm tận {opp_sec}s rồi chốt hạ quả blunder để đời luôn??",
            "tốn {opp_sec}s đồng hồ chỉ để tự bóp á",
        ],
        "HANG_PIECE": [
            "tặng quân đều tay quá, nhà còn dư con nào không",
        ],
        "FORK_OR_PIN": [
            "hai quân đứng chụp ảnh chung đẹp quá, xin một con nhé",
        ],
        "UNDERPROMOTE": [
            "chấp luôn không thèm phong hậu cho nhớ đời nhé",
        ],
        "MISSED_MATE": [
            "cơ hội dâng tận miệng còn hất đi, giờ tới lượt tôi",
        ],
        "KING_HUNT": [
            "vua đi phượt giữa bàn cờ luôn hả, để tôi tiễn đoạn",
        ],
        "OPENING_SUS": [
            "khai cuộc tự chế hả, sách nào dạy nước này vậy",
        ],
        "BLUNDER_GENERAL": [
            "nước đó đi bằng chuột hay đi bằng cảm xúc vậy",
        ],
        "CRUSHING": [
            "nút đầu hàng ngay góc kìa đỡ tốn thời gian bạn ơi",
        ],
        "CHECKMATE": [
            "chiếu hết, gg ez hẹn ván sau nhé",
        ],
    }

    BURST_OPENERS_EN = ("wait...", "hold on...", "bro??")
    BURST_OPENERS_VI = ("ủa khoan...", "ơ kìa...", "thật luôn á...")

    def __init__(self, rng: random.Random, chat_lang: str = "en"):
        self._rng = rng
        self.chat_lang = chat_lang if chat_lang in ("en", "vi", "mix") else "en"
        self._used = set()
        self._last_taunt_mv = -20
        self._last_taunt_ts = 0.0
        self._next_min_mv_gap = 5
        self._next_min_sec_gap = 28.0
        self._midgame_sent = 0
        self._midgame_budget = 2
        self._did_opening_gl = False
        self._did_endgame_gg = False
        self._sample_game_chattiness()

    def _sample_game_chattiness(self, level: str = "humiliate"):
        """Moi van dau nguoi that co muc do it noi / noi nhieu khac nhau (0..3 tin giua van)."""
        if level == "subtle":
            self._midgame_budget = self._rng.choices([0, 1], weights=[0.48, 0.52], k=1)[0]
        elif level == "ruthless":
            self._midgame_budget = self._rng.choices([1, 2], weights=[0.55, 0.45], k=1)[0]
        else:
            self._midgame_budget = self._rng.choices([1, 2, 3], weights=[0.24, 0.52, 0.24], k=1)[0]
        self._next_min_mv_gap = self._rng.randint(5, 8)
        self._next_min_sec_gap = self._rng.uniform(26.0, 46.0)

    def reset(self, level: str = "humiliate"):
        self._used.clear()
        self._last_taunt_mv = -20
        self._last_taunt_ts = 0.0
        self._midgame_sent = 0
        self._did_opening_gl = False
        self._did_endgame_gg = False
        self._sample_game_chattiness(level)

    def _humanize_surface(self, text: str, lang: str) -> str:
        """Them bien thien tu nhien (bo dau cham cuoi, chu thuong kieu go nhanh blitz)."""
        s = text.strip()
        if not s:
            return s
        if s.endswith(".") and not s.endswith("...") and self._rng.random() < 0.72:
            s = s[:-1]
        if lang == "vi" and len(s) > 4 and s[0].isupper() and self._rng.random() < 0.45:
            s = s[0].lower() + s[1:]
        return s

    def maybe_taunt(
        self,
        trigger: str | None,
        level: str,
        move_num: int,
        opp_think_s: float | None = None,
        chat_lang: str | None = None,
        secs_left: float = 180.0,
        now_ts: float | None = None,
    ) -> tuple[str, str, float]:
        """Tra ve (line_1, optional_followup_line, typing_s) voi tan suat giong nguoi that 100%."""
        lang = (chat_lang or self.chat_lang or "en").lower()
        if lang == "mix":
            lang = "en" if self._rng.random() < 0.72 else "vi"
        now = time.monotonic() if now_ts is None else float(now_ts)

        # 0. Loi chao mo van hiem hoi (~12% o nuoc 1..2 khi du gio, khong ton ngan sach giua van)
        if not trigger and move_num <= 2 and (not self._did_opening_gl) and secs_left >= 60.0:
            self._did_opening_gl = True
            if self._rng.random() < 0.12:
                gl_pool = self.MICRO_VI["OPENING_GL"] if lang == "vi" else self.MICRO_EN["OPENING_GL"]
                gl_line = self._rng.choice(gl_pool)
                self._last_taunt_ts = now
                return gl_line, "", _clamp(0.45 + len(gl_line) * 0.04, 0.55, 1.35)
            return "", "", 0.0

        if not trigger:
            return "", "", 0.0

        is_checkmate = (trigger == "CHECKMATE")
        is_peak_shock = trigger in ("HANG_QUEEN", "UNDERPROMOTE", "MISSED_MATE")

        # 1. Im lang tuyet doi khi can gio (< 18s) — nguoi that KHONG bao gio go chat luc time scramble!
        if (not is_checkmate) and secs_left < 18.0:
            return "", "", 0.0

        # 2. Kiem soat ngan sach moi van (Per-game budget)
        if is_checkmate:
            if self._did_endgame_gg:
                return "", "", 0.0
            gg_prob = 0.65 if level == "humiliate" else (0.55 if level == "ruthless" else 0.45)
            if self._rng.random() > gg_prob:
                return "", "", 0.0
        else:
            # Cap nhat tran ngan sach neu user doi level giua van
            max_cap = 3 if level == "humiliate" else (2 if level == "ruthless" else 1)
            eff_budget = min(self._midgame_budget, max_cap)
            if self._midgame_sent >= eff_budget:
                return "", "", 0.0

            # 3. Cooldown kep: Move-gap + Wall-clock thuc (chong spam lien tiep)
            mv_gap_req = 3 if is_peak_shock else self._next_min_mv_gap
            if (move_num - self._last_taunt_mv) < mv_gap_req:
                return "", "", 0.0
            sec_gap_req = 16.0 if is_peak_shock else self._next_min_sec_gap
            if self._last_taunt_ts > 0.0 and (now - self._last_taunt_ts) < sec_gap_req:
                return "", "", 0.0

            # 4. Xac suat noi tu nhien theo muc do su kien (khong bao gio noi 92% moi sai lam!)
            if is_peak_shock:
                prob = 0.68 if level == "humiliate" else (0.44 if level == "ruthless" else 0.24)
            elif trigger in ("OPP_SLOW_BLUNDER", "FORK_OR_PIN", "HANG_PIECE"):
                prob = 0.42 if level == "humiliate" else (0.26 if level == "ruthless" else 0.14)
            else:
                prob = 0.22 if level == "humiliate" else (0.13 if level == "ruthless" else 0.06)
            if self._rng.random() > prob:
                return "", "", 0.0

        # 5. Chon tang do dai tu nhien kieu Chess.com/Lichess (~48% micro, ~37% casual, ~15% punchline)
        micro_bank = self.MICRO_VI if lang == "vi" else self.MICRO_EN
        casual_bank = self.CASUAL_VI if lang == "vi" else self.CASUAL_EN
        punch_bank = self.PUNCHLINE_VI if lang == "vi" else self.PUNCHLINE_EN

        if level == "subtle":
            tier = self._rng.choices(["micro", "casual"], weights=[0.65, 0.35], k=1)[0]
        elif level == "ruthless":
            tier = self._rng.choices(["micro", "casual", "punch"], weights=[0.50, 0.38, 0.12], k=1)[0]
        else:
            w_punch = 0.26 if (is_peak_shock or trigger == "OPP_SLOW_BLUNDER") else 0.14
            w_micro = 0.42 if (is_peak_shock or trigger == "OPP_SLOW_BLUNDER") else 0.50
            w_casual = max(0.20, 1.0 - w_punch - w_micro)
            tier = self._rng.choices(["micro", "casual", "punch"], weights=[w_micro, w_casual, w_punch], k=1)[0]

        bank = micro_bank if tier == "micro" else (casual_bank if tier == "casual" else punch_bank)
        pool = bank.get(trigger) or casual_bank.get(trigger) or micro_bank.get(trigger) or []
        if not pool:
            return "", "", 0.0

        fresh = [s for s in pool if s not in self._used] or pool
        line = self._rng.choice(fresh)
        self._used.add(line)

        sec_txt = str(max(6, int(round(opp_think_s or 9.0))))
        line = self._humanize_surface(line.replace("{opp_sec}", sec_txt), lang)

        # Tin nhan 2 nhip hiem (14%) chi khi gap cu soc lon va KHONG dung o tang micro
        followup = ""
        if tier != "micro" and level == "humiliate" and trigger in ("HANG_QUEEN", "OPP_SLOW_BLUNDER") and self._rng.random() < 0.14:
            opener = self._rng.choice(self.BURST_OPENERS_VI if lang == "vi" else self.BURST_OPENERS_EN)
            followup = line
            line = opener

        if is_checkmate:
            self._did_endgame_gg = True
        else:
            self._midgame_sent += 1
            self._last_taunt_mv = move_num
            self._last_taunt_ts = now
            # Randomize lai cooldown tiep theo de khong bao gio co chu ky deu nhu may!
            if level == "humiliate":
                self._next_min_mv_gap = self._rng.randint(5, 8)
                self._next_min_sec_gap = self._rng.uniform(26.0, 48.0)
            elif level == "ruthless":
                self._next_min_mv_gap = self._rng.randint(7, 11)
                self._next_min_sec_gap = self._rng.uniform(34.0, 56.0)
            else:
                self._next_min_mv_gap = self._rng.randint(9, 14)
                self._next_min_sec_gap = self._rng.uniform(42.0, 68.0)

        typing_s = _clamp(0.55 + (len(line) + len(followup)) * self._rng.uniform(0.032, 0.052), 0.70, 3.8)
        return line, followup, typing_s


class HumiliationStyleEngine:
    """
    Cham diem phong cach dien cuong (Manic Berserker) + do tan nhan (Predator Cruelty).
      - Part A (Manic Chaos): Luon bat o moi the co khong thua sau (>= -2.5), uu tien thi quan,
        lao quan ap sat o Vua dich, bao tot canh (f/g/h hoac a/b), tu choi doi Hau nham chan,
        va trừng phạt nuoc lui thu dong — nhung luon giu van khoa chong blunder.
      - Part B (Predator Punishment): Kich hoat cuc manh khi doi thu blunder hoac ta dang ap dao.
    """

    @staticmethod
    def score_cruelty(
        board: chess.Board,
        move: chess.Move,
        my_eval: float,
        best_eval: float,
        my_mate: int | None,
        intensity: str = "humiliate",
        opp_blundered: bool = False,
        opp_think_s: float | None = None,
        opp_move_sym: str = "",
    ) -> tuple[float, str, str | None]:
        early_shield = board.fullmove_number <= EARLY_SHIELD_MAX_MOVE
        crushing = (my_eval >= 3.2) or (my_mate is not None and my_mate > 0)
        predator_active = opp_blundered or crushing
        cp_loss = max(0.0, best_eval - my_eval)
        scale = 1.55 if intensity == "humiliate" else (1.15 if intensity == "ruthless" else 0.72)

        # Van khoa chong blunder + Khien chuan xac <= 15 nuoc dau (han che sai lam trong 15 nuoc dau)
        if early_shield:
            max_loss = 0.36 if crushing else (0.18 if opp_blundered else 0.24)
        else:
            max_loss = 0.65 if crushing else (0.30 if opp_blundered else (0.72 if intensity == "humiliate" else 0.45))
        if cp_loss > max_loss and (my_mate is None or my_mate <= 0):
            return (-3.2 if early_shield else -2.1), "", None

        us, them = board.turn, not board.turn
        mover = board.piece_at(move.from_square)
        victim = board.piece_at(move.to_square)
        bonus = 0.0
        tag = ""
        taunt_trigger = None

        b2 = board.copy(stack=False)
        b2.push(move)

        if b2.is_checkmate():
            return 5.0 * scale, "Chiếu hết cuồng sát!", "CHECKMATE"

        # ------------------------------------------------------------------
        # PART A: MANIC BERSERKER CHAOS ENGINE (Hoat dong xuyen suot van dau)
        # ------------------------------------------------------------------
        if my_eval > -2.5 or (my_mate is not None and my_mate > 0):
            f1, r1 = chess.square_file(move.from_square), chess.square_rank(move.from_square)
            f2, r2 = chess.square_file(move.to_square), chess.square_rank(move.to_square)
            adv = (r2 - r1) if us == chess.WHITE else (r1 - r2)
            deep_enemy = (r2 >= 4) if us == chess.WHITE else (r2 <= 3)

            # A1. Thi quan kieu Mikhail Tal (speculative / tactical sacrifice van giu eval tot)
            if mover and mover.piece_type != chess.KING and b2.is_attacked_by(them, move.to_square):
                m_val = PIECE_VALUES.get(mover.piece_type, 100)
                v_val = PIECE_VALUES.get(victim.piece_type, 100) if victim else 0
                sac_cap = 0.34 if early_shield else 0.65
                if m_val >= 300 and (m_val - v_val) >= 180 and cp_loss <= sac_cap:
                    bonus += 1.65 * scale
                    tag = tag or "Thí quân điên cuồng!"

            # A2. Lao quan / tan cong vong Vua doi phuong
            ek_sq = b2.king(them)
            if ek_sq is not None and mover:
                ek_f, ek_r = chess.square_file(ek_sq), chess.square_rank(ek_sq)
                k_dist_before = max(abs(f1 - ek_f), abs(r1 - ek_r))
                k_dist_after = max(abs(f2 - ek_f), abs(r2 - ek_r))
                if mover.piece_type != chess.KING and k_dist_after <= 2 and k_dist_after < k_dist_before:
                    bonus += 0.78 * scale
                    tag = tag or "Đổ quân vây Vua"
                elif mover.piece_type in (chess.QUEEN, chess.ROOK, chess.KNIGHT, chess.BISHOP):
                    # Dem so o trong vong Vua dich bi quan nay khong che
                    ring_hits = 0
                    for sq_a in b2.attacks(move.to_square):
                        if max(abs(chess.square_file(sq_a) - ek_f), abs(chess.square_rank(sq_a) - ek_r)) <= 1:
                            ring_hits += 1
                    if ring_hits >= 2:
                        bonus += 0.58 * scale
                        tag = tag or "Khóa họng Vua địch"

            # A3. Bao tot canh (f/g/h hoac a/b pawn storm kieu Vienna/Dragon/Benko)
            if mover and mover.piece_type == chess.PAWN and adv > 0:
                if f2 in (0, 1, 5, 6, 7) and board.fullmove_number >= 3:
                    bonus += (0.58 if deep_enemy else 0.36) * scale
                    if deep_enemy and not tag:
                        tag = "Bão tốt xé cánh!"

            # A4. Nuoc chieu / an quan ep buoc & tien cong sau sang san dich
            if b2.is_check():
                bonus += 0.72 * scale
                tag = tag or "Chiếu ép nghẹt thở"
            elif victim and mover:
                v_val = PIECE_VALUES.get(victim.piece_type, 100)
                if not (mover.piece_type == chess.QUEEN and victim.piece_type == chess.QUEEN):
                    bonus += (0.48 if v_val >= 300 else 0.24) * scale
            elif mover and mover.piece_type != chess.KING and adv >= 2 and deep_enemy:
                bonus += 0.34 * scale

            # A5. Phạt nuoc lui thu dong o trung cuoc
            if mover and mover.piece_type != chess.KING and adv < 0 and (not victim) and (not b2.is_check()) and (not board.is_check()):
                bonus -= 0.38 * scale

            # A6. Tu choi doi Hau nham chan o trung cuoc can bang/sac net (tru khi dang an Hau free)
            if intensity != "subtle" and mover and victim and mover.piece_type == chess.QUEEN and victim.piece_type == chess.QUEEN:
                if -1.2 <= best_eval <= 7.5 and b2.is_attacked_by(them, move.to_square):
                    bonus -= 0.85 * scale

        # ------------------------------------------------------------------
        # PART B: PREDATOR PUNISHMENT (Khi doi thu blunder hoac dang ap dao)
        # ------------------------------------------------------------------
        if not predator_active:
            if board.fullmove_number <= 6 and opp_move_sym in ("?!", "?"):
                return _clamp(bonus, -2.5, 5.5), tag, "OPENING_SUS"
            return _clamp(bonus, -2.5, 5.5), tag, None

        # 1. Calculated Disrespect Underpromotion (Chi dung khi thang tuyet doi >= +6.5 hoac ep Mate)
        if intensity == "humiliate" and move.promotion and move.promotion != chess.QUEEN:
            if my_eval >= 6.5 or (my_mate is not None and my_mate > 0):
                return 2.9, "Phong cấp thiếu sỉ nhục!", "UNDERPROMOTE"

        # 2. Fork detection (Bat doi)
        if mover:
            m_val = PIECE_VALUES.get(move.promotion or mover.piece_type, 100)
            fork_hits = 0
            for sq_t in b2.attacks(move.to_square):
                tp = b2.piece_at(sq_t)
                if tp and tp.color == them:
                    t_val = PIECE_VALUES.get(tp.piece_type, 100)
                    if tp.piece_type == chess.KING or t_val > m_val or (t_val >= 320 and not b2.is_attacked_by(them, sq_t)):
                        fork_hits += 1
            if fork_hits >= 2:
                bonus += 1.65 * scale
                tag = "Trừng phạt bắt đôi"
                taunt_trigger = "FORK_OR_PIN"

        # 3. Capture hanging Queen / Piece
        if victim:
            v_val = PIECE_VALUES.get(victim.piece_type, 100)
            if victim.piece_type == chess.QUEEN and cp_loss <= 0.15:
                bonus += 1.80 * scale
                tag = "Hốt trọn Hậu miễn phí"
                taunt_trigger = "HANG_QUEEN"
            elif v_val >= 320 and not b2.is_attacked_by(them, move.to_square):
                bonus += 1.25 * scale
                if not tag:
                    tag = "Bắt gọn quân treo"
                    taunt_trigger = "HANG_PIECE"

        # 4. Discovered check / King Hunt
        if b2.is_check():
            if move.to_square not in b2.checkers():
                bonus += 1.65 * scale
                tag = "Chiếu mở chí mạng"
            elif my_eval >= 2.2:
                bonus += 1.05 * scale
                tag = tag or "Săn Vua không khoan nhượng"
                if not taunt_trigger and my_eval >= 3.0:
                    taunt_trigger = "KING_HUNT"

        # 5. Siet co (Zugzwang) khi doi thu con <= 5 nuoc hop le
        if crushing and cp_loss <= 0.25:
            opp_mob = b2.legal_moves.count()
            if 0 < opp_mob <= 5:
                bonus += 0.80 * scale
                tag = tag or "Siết cổ (Zugzwang)"

        if opp_move_sym == "✖" and not taunt_trigger:
            taunt_trigger = "MISSED_MATE"
        elif opp_blundered and opp_think_s is not None and opp_think_s >= 7.5 and taunt_trigger not in ("HANG_QUEEN", "UNDERPROMOTE", "CHECKMATE"):
            taunt_trigger = "OPP_SLOW_BLUNDER"
        elif opp_blundered and not taunt_trigger:
            taunt_trigger = "BLUNDER_GENERAL"
        elif my_eval >= 5.8 and not taunt_trigger:
            taunt_trigger = "CRUSHING"

        return _clamp(bonus, -2.5, 5.8), tag, taunt_trigger


class HumanLogicEngine:
    """
    Cognitive Move-Time v3.1 + Ruthless Humiliate + Pure Maia3-23M Engine.
    """

    def __init__(self, seed: int = None, humiliation_level: str = "humiliate", chat_lang: str = "en"):
        self._rng = random.Random(seed)
        self.humiliation_level = humiliation_level
        self.chat_lang = chat_lang
        self.taunt_gen = TauntGenerator(self._rng, chat_lang=chat_lang)
        self.persona = self._sample_continuous_persona()
        self._prev_think_s = self._rng.uniform(0.8, 1.5)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
        # Emotion & Anti-detection state
        self._smugness = 20.0
        self._tilt = 0.0
        self._top1_streak = 0
        self._total_moves = 0

    def _sample_continuous_persona(self, persona_name: str = None) -> BotPersona:
        if persona_name:
            found = [a for a in _ARCHETYPES if a[0].lower() == persona_name.lower()]
            arch = found[0] if found else _ARCHETYPES[0]
        else:
            arch = self._rng.choices(_ARCHETYPES, weights=[0.42, 0.24, 0.16, 0.18], k=1)[0]
        name, lbl, b_spd, b_tmp, b_atk, b_sol, b_cruel, b_res, b_wpm = arch
        spd = _soft_bound(b_spd * self._rng.lognormvariate(0.0, 0.15), 0.64, 1.42)
        return BotPersona(
            name=name,
            label_vi=lbl,
            speed_factor=spd,
            temp_offset=_clamp(b_tmp + self._rng.gauss(0.0, 0.035), -0.08, 0.15),
            attack_bias=_clamp(b_atk + self._rng.gauss(0.0, 0.04), 0.12, 0.56),
            solid_bias=_clamp(b_sol + self._rng.gauss(0.0, 0.03), -0.24, 0.14),
            cruelty_bias=_clamp(b_cruel + self._rng.gauss(0.0, 0.12), 0.95, 1.85),
            resign_threshold=_clamp(b_res + self._rng.gauss(0.0, 0.006), 0.015, 0.055),
            peak_move=self._rng.uniform(10.5, 19.5),
            peak_width=self._rng.uniform(11.0, 18.0),
            sigma_s2=self._rng.uniform(0.40, 0.62),
            tank_prob=self._rng.uniform(0.16, 0.38),
            ar_momentum=self._rng.uniform(0.06, 0.16),
            fatigue_rate=self._rng.uniform(0.0005, 0.0040),
            typing_wpm=_clamp(b_wpm + self._rng.gauss(0.0, 9.0), 54.0, 118.0),
        )

    def reset_for_new_game(self, persona_name: str = None):
        self.persona = self._sample_continuous_persona(persona_name)
        self.taunt_gen.reset(self.humiliation_level)
        self._prev_think_s = self._rng.uniform(0.75, 1.55)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
        self._smugness = 20.0
        self._tilt = 0.0
        self._top1_streak = 0
        self._total_moves = 0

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
        """Chi phi quet mat cua nguoi that cho nuoc truot xa hoac di lui yen tinh."""
        f1, r1 = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        f2, r2 = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        cheb = max(abs(f2 - f1), abs(r2 - r1))
        is_backward = (r2 < r1) if board.turn == chess.WHITE else (r2 > r1)
        is_cap = board.is_capture(move)
        extra = 0.0
        if cheb >= 5 and not is_cap:
            extra += self._rng.uniform(0.16, 0.42)
        elif is_backward and not is_cap and not board.is_check():
            extra += self._rng.uniform(0.14, 0.36)
        return extra

    def _estimate_cognitive_pacing(
        self, board: chess.Board, chosen_move: chess.Move,
        entropy: float, top1_prob: float, secs_left: float,
        match_total_secs: float, inc_secs: float = 0.0,
        is_book_bias: bool = False, opp_move_prob: float | None = None,
        opp_think_s: float | None = None, score_swing: float = 0.0,
        opp_blundered: bool = False, my_eval: float = 0.0, my_mate: int | None = None
    ) -> tuple[float, str, str, bool, str, bool, float]:
        p = self.persona
        mv_num = board.fullmove_number
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))
        is_castle = bool(board.is_castling(chosen_move))

        # Cap nhat Opponent Tempo Entrainment (Hieu ung dong bo nhip voi doi thu)
        if opp_think_s is not None and 0.15 <= opp_think_s <= 60.0:
            self._opp_tempo_ema = 0.65 * self._opp_tempo_ema + 0.35 * opp_think_s
        entrainment_mult = 1.0
        if self._opp_tempo_ema < 1.35:
            entrainment_mult = self._rng.uniform(0.84, 0.93)
        elif self._opp_tempo_ema > 6.5:
            entrainment_mult = self._rng.uniform(1.06, 1.18)

        # Attention Drift / Wake-Up Latency khi doi thu ngam qua lau (>= 11s)
        wakeup_s = 0.0
        if opp_think_s is not None and opp_think_s >= 11.0 and (opp_move_prob is None or opp_move_prob < 0.38):
            wakeup_s = self._rng.uniform(0.32, 0.95)

        s_left = max(0.5, float(secs_left))
        t_tot = max(30.0, float(match_total_secs))
        eff_secs = s_left + inc_secs * 6.0
        n_rem = max(7.0, min(38.0, (44.0 - mv_num) if n_occ > 10 else (5.5 + n_occ * 1.4)))
        budget = (s_left + n_rem * inc_secs) / n_rem

        pressure_mult = 0.10 + 0.90 / (1.0 + math.exp(-(eff_secs - 18.0) / 8.0))
        ratio_mult = _clamp((s_left / t_tot) ** 0.25, 0.45, 1.12)
        tc_scale = _clamp(budget / 4.2, 0.18, 2.40) * (0.45 + 0.55 * pressure_mult) * ratio_mult

        is_surprise = bool(opp_move_prob is not None and opp_move_prob < 0.08 and mv_num >= 4)
        is_ponder_hit = bool(opp_move_prob is not None and opp_move_prob >= 0.42 and (opp_think_s is not None and opp_think_s >= 3.8))
        is_eval_shock = (score_swing >= 0.16 and mv_num >= 4)
        is_double_take = False
        is_fast_reflex = False
        mouse_urgency = 1.15
        factors = []

        # Out-of-Book Cognitive Cliff (Lan dau tien roi khoi ly thuyet khai cuoc, toi nuoc 12)
        is_out_of_book_cliff = False
        if mv_num <= 12 and (is_book_bias or mv_num <= 2):
            self._was_in_opening_flow = True
        elif self._was_in_opening_flow and (not self._did_out_of_book_pause) and (4 <= mv_num <= 14) and (not is_book_bias) and (not is_recap) and (not is_castle):
            self._was_in_opening_flow = False
            self._did_out_of_book_pause = True
            if eff_secs >= 25.0 and n_legal >= 6:
                is_out_of_book_cliff = True

        # Fast-Path classifiers cho cac nuoc mo dau va nuoc hien nhien!
        is_opening_instant = (mv_num <= 2 and not board.is_check())
        is_opening_book_fast = (mv_num <= 12 and is_book_bias and not is_surprise and not opp_blundered)
        is_mate_in_1 = (my_mate is not None and my_mate == 1)
        is_obvious_recap = (is_recap and top1_prob >= 0.58 and not is_surprise and not opp_blundered)
        is_obvious_castle = (is_castle and mv_num <= 10 and not is_surprise and not opp_blundered and not board.is_check())
        is_obvious_top1 = (top1_prob >= 0.85 and entropy < 0.38 and not is_surprise and not opp_blundered)

        # 0. BLUNDER DOUBLE-TAKE ("O kia? Quan mien phi hay bay?"):
        if opp_blundered and n_legal > 1 and eff_secs >= 15.0 and not is_mate_in_1:
            shock_mean = 1.65 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(shock_mean, 0.28), 1.05, 3.30)
            tag = "Ơ kìa? Kiểm tra bẫy"
            is_double_take = True
            mouse_urgency = 1.12
            factors.append("DoubleTake")
        elif eff_secs < 7.0:
            mean_s = _clamp(0.14 + 0.038 * eff_secs, 0.14, 0.46) * (0.85 + 0.26 * p.speed_factor)
            raw_s = self._sample_exgauss(mean_s, sd_frac=0.22, tail_frac=0.22)
            if board.is_check() and n_legal >= 2 and self._rng.random() < 0.30:
                raw_s += self._rng.uniform(0.16, 0.42)
                factors.append("CheckScramble")
            tag = "Cạn giờ"
            is_fast_reflex = True
            mouse_urgency = 1.80
        elif n_legal == 1:
            # Nuoc duy nhat -> phan xa cuc nhanh
            raw_s = self._sample_exgauss(0.24 * max(0.70, p.speed_factor) * entrainment_mult, sd_frac=0.22, tail_frac=0.22)
            tag = "Bắt buộc"
            is_fast_reflex = True
            mouse_urgency = 1.65
            factors.append("ForcedFast")
        elif is_mate_in_1:
            # Chieu het 1 nuoc -> dut diem gon gang
            raw_s = self._sample_exgauss(0.32 * max(0.72, p.speed_factor), sd_frac=0.22, tail_frac=0.24)
            tag = "Chiếu hết ngay"
            is_fast_reflex = True
            mouse_urgency = 1.58
            factors.append("Mate1Snap")
        elif is_opening_instant or is_opening_book_fast:
            # Toi uu cho nuoc mo dau (nuoc 1..6): tay quen nhip, khong bi keo cham
            book_flow_mult = max(0.68, 1.02 - 0.07 * mv_num)
            base_open = (0.28 if is_opening_instant else 0.38) * book_flow_mult * max(0.50, tc_scale ** 0.35) * p.speed_factor * entrainment_mult
            if is_ponder_hit:
                base_open *= 0.78
                factors.append("PonderHit")
            raw_s = self._sample_exgauss(base_open, sd_frac=0.22, tail_frac=0.24)
            tag = "Mở đầu quen tay" if is_opening_instant else "Sách khai cuộc"
            is_fast_reflex = True
            mouse_urgency = 1.52 if is_opening_instant else 1.42
            factors.append("FastOpening")
        elif is_obvious_recap or is_obvious_castle or is_obvious_top1:
            # Cac nuoc hien nhien (an lai, nhap thanh som, 1 lua chon ro rang)
            base_obv = (0.34 if is_obvious_recap else (0.40 if is_obvious_castle else 0.44)) * max(0.45, tc_scale ** 0.42) * p.speed_factor * entrainment_mult
            if is_ponder_hit:
                base_obv *= 0.75
                factors.append("PonderHit")
            raw_s = self._sample_exgauss(base_obv, sd_frac=0.24, tail_frac=0.24)
            tag = "Ăn lại nhanh" if is_obvious_recap else ("Nhập thành" if is_obvious_castle else "Nước hiển nhiên")
            is_fast_reflex = True
            mouse_urgency = 1.48 if is_obvious_recap else 1.36
            factors.append("ObviousReflex")
        elif is_out_of_book_cliff:
            cliff_mean = 1.90 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(cliff_mean, 0.32), 1.15, 3.80)
            tag = "Rời sách · Đọc thế"
            mouse_urgency = 1.10
            factors.append("OutOfBookCliff")
        elif self._plan_chain_left > 0 and (not board.is_check()) and (not is_surprise) and (not is_eval_shock) and entropy < 1.25:
            self._plan_chain_left -= 1
            raw_s = self._sample_exgauss(0.62 * max(0.40, tc_scale ** 0.55) * p.speed_factor * entrainment_mult)
            tag = "Theo kế hoạch"
            is_fast_reflex = True
            mouse_urgency = 1.32
            factors.append("PlanChain")
        else:
            phase_curve = 0.72 + 1.18 * math.exp(-((mv_num - p.peak_move) ** 2) / (2.0 * (p.peak_width ** 2)))
            ent_mult = _clamp(0.50 + 0.72 * entropy, 0.52, 2.55)
            fatigue_mult = 1.0 + min(0.20, p.fatigue_rate * max(0, mv_num - 18))
            ctx_mult = 1.0
            tag = "Suy nghĩ"
            if is_surprise:
                ctx_mult *= self._rng.uniform(1.28, 1.75)
                tag = "Kiểm tra bẫy"
                factors.append("Surprise")
            elif is_eval_shock:
                ctx_mult *= self._rng.uniform(1.20, 1.52)
                tag = "Đánh giá lại"
                factors.append("EvalShock")
            elif is_ponder_hit:
                ctx_mult *= self._rng.uniform(0.60, 0.78)
                tag = "Đã tính trước"
                mouse_urgency = 1.30
                factors.append("PonderHit")

            if self._tilt >= 45.0:
                if is_eval_shock:
                    ctx_mult *= self._rng.uniform(1.16, 1.36)
                    factors.append("TiltShock")
                else:
                    ctx_mult *= self._rng.uniform(0.76, 0.88)
                    mouse_urgency = max(mouse_urgency, 1.28)
                    factors.append("TiltRush")
            elif self._smugness >= 68.0 and (not board.is_check()):
                ctx_mult *= self._rng.uniform(1.04, 1.15)
                factors.append("Swagger")

            mean_s2 = 1.36 * phase_curve * ent_mult * tc_scale * p.speed_factor * fatigue_mult * ctx_mult * entrainment_mult
            raw_s = self._sample_lognorm(mean_s2, p.sigma_s2)
            if entropy >= 1.20 and eff_secs >= 35.0 and (not is_ponder_hit) and self._rng.random() < p.tank_prob:
                raw_s *= self._rng.uniform(1.38, 2.15)
                self._plan_chain_left = self._rng.randint(1, 3)
                tag = "Nghĩ sâu"
                mouse_urgency = 1.05
                factors.append("DeepTank")

        # Chi cong chi phi quet mat / chong hoa Pat / tinh tao khi KHONG phai nuoc hien nhien/mo dau!
        if eff_secs >= 12.0 and not is_fast_reflex:
            geo_s = self._move_geometry_cost(board, chosen_move)
            if geo_s > 0.0:
                raw_s += geo_s
                factors.append("ScanGeo")
            if board.is_check() and n_legal >= 2 and not is_double_take:
                raw_s += self._rng.uniform(0.24, 0.64)
                factors.append("CheckVerify")
            if (my_eval >= 6.5 or (my_mate is not None and 1 <= my_mate <= 2)) and n_occ <= 10 and self._rng.random() < 0.42:
                raw_s += self._rng.uniform(0.45, 1.15)
                factors.append("AntiStalemateCheck")
            if wakeup_s > 0.0:
                raw_s += wakeup_s
                factors.append(f"WakeUp+{wakeup_s:.1f}s")
        elif is_fast_reflex and wakeup_s > 0.0 and mv_num > 4:
            # Nuoc hien nhien sau khi doi thu nghi qua lau chi dinh than nhe ~0.18s
            w_lite = wakeup_s * 0.25
            raw_s += w_lite
            factors.append(f"WakeLite+{w_lite:.1f}s")

        if entrainment_mult < 0.96:
            factors.append("TempoFast")
        elif entrainment_mult > 1.04:
            factors.append("TempoCalm")

        # Giam AR(1) momentum leak tren nuoc phan xa de nuoc nghi lau truoc do khong keo cham nuoc hien nhien!
        ar_eff = 0.03 if is_fast_reflex else p.ar_momentum
        lo_soft = (0.14 + self._rng.uniform(0.0, 0.07)) if (is_fast_reflex or eff_secs < 10.0) else ((0.28 + self._rng.uniform(0.0, 0.08)) if t_tot <= 195.0 else (0.42 + self._rng.uniform(0.0, 0.12)))
        hi_soft = min(20.0, max(1.0, s_left * 0.14 + inc_secs * 0.8))
        blended = ar_eff * self._prev_think_s + (1.0 - ar_eff) * raw_s
        s = _soft_bound(blended, lo_soft, hi_soft)
        self._prev_think_s = s
        breakdown = "+".join(factors[:4]) if factors else "NaturalFlow"
        return s, f"{tag} {s:.1f}s", f"{s:.1f}s", is_double_take, breakdown, is_fast_reflex, mouse_urgency

    def choose_move(
        self, board: chess.Board, maia_logits: dict, maia_ev_white: float | None = None,
        elo: int = 2300, secs_left: float = 180.0, match_total_secs: float = 180.0,
        book_ucis: list = None, top_p: float = 0.88,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None,
        sf_eval_map: dict = None, opp_ep_loss: float = 0.0, opp_move_sym: str = "",
        humiliation_level: str = None, chat_lang: str = None
    ) -> HumanDecision | None:
        """
        sf_eval_map: dict[uci -> (my_ev_pawns, my_mate)] tu Stockfish MultiPV.
        opp_ep_loss / opp_move_sym: muc do sai lam nuoc vua roi cua doi thu de kich hoat che do Humiliate!
        """
        legal = list(board.legal_moves)
        if not legal:
            return None
        level = humiliation_level or self.humiliation_level
        lang = chat_lang or self.chat_lang
        sf_eval_map = sf_eval_map or {}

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
            self._smugness = _clamp(self._smugness + 26.0, 0.0, 100.0)
            self._tilt = _clamp(self._tilt - 15.0, 0.0, 100.0)
        elif score_swing >= 0.16 and my_score < 0.42:
            self._tilt = _clamp(self._tilt + 24.0, 0.0, 100.0)
            self._smugness = _clamp(self._smugness - 20.0, 0.0, 100.0)
        else:
            self._tilt *= 0.85

        emo_lbl = "Săn mồi" if opp_blundered else ("Hưng phấn" if self._smugness >= 68 else ("Cay cú" if self._tilt >= 45 else "Điềm tĩnh"))
        if len(legal) == 1:
            s, pl, st, dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
                board, legal[0], 0.0, 1.0, secs_left, match_total_secs, inc_secs,
                False, opp_move_prob, opp_think_s, score_swing, opp_blundered
            )
            return HumanDecision(
                legal[0], 1.0, 0.0, s, f"{self.persona.label_vi} • {pl}", st,
                self.persona.label_vi, emotion_label=emo_lbl, delay_breakdown=brk,
                is_fast_reflex=fast_ref, mouse_urgency=m_urg
            )

        if not maia_logits:
            return None

        best_sf_ev = max((v[0] for v in sf_eval_map.values()), default=0.0)
        b_key = board.board_fen() + (" w" if board.turn == chess.WHITE else " b")
        rep_entries = OPENING_REPERTOIRE_BOOK.get(b_key, []) if board.fullmove_number <= 12 else []
        rep_weight_map = {u: float(w) for u, w in rep_entries}
        book_set = set(book_ucis or []) | set(rep_weight_map.keys())

        # Deterministic Repertoire Fast-Select (Vienna/Evans cho Trang, Dragon/Benko/Marshall + Fixed Counters cho Den)
        if rep_entries and board.fullmove_number <= 12 and not opp_blundered:
            legal_map = {m.uci(): m for m in legal}
            valid_rep = []
            for u_rep, w_rep in rep_entries:
                mv_rep = legal_map.get(u_rep)
                if mv_rep is None:
                    continue
                if u_rep in sf_eval_map:
                    ev_r, mate_r = sf_eval_map[u_rep]
                    if (mate_r is not None and mate_r < 0) or (best_sf_ev - ev_r > 1.05):
                        continue
                valid_rep.append((mv_rep, float(w_rep)))
            if valid_rep:
                w_tot = sum(w for _, w in valid_rep) or 1.0
                chosen_move = self._rng.choices([m for m, _ in valid_rep], weights=[w / w_tot for _, w in valid_rep], k=1)[0]
                ch_my_ev, ch_my_mate = sf_eval_map.get(chosen_move.uci(), (best_sf_ev, None))
                self._total_moves += 1
                self._top1_streak = 0
                think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
                    board, chosen_move, 0.35, 0.85, secs_left, match_total_secs,
                    inc_secs=inc_secs, is_book_bias=True, opp_move_prob=opp_move_prob,
                    opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=False,
                    my_eval=ch_my_ev, my_mate=ch_my_mate
                )
                return HumanDecision(
                    move=chosen_move,
                    chosen_prob=0.85,
                    entropy=0.35,
                    think_secs=think_s,
                    pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
                    stime_label=stime_lbl,
                    persona_name=self.persona.label_vi,
                    should_resign=False,
                    can_accept_draw=False,
                    is_book_bias=True,
                    predator_active=False,
                    is_blunder_double_take=is_dbl,
                    cruelty_tag="Khai cuộc tủ",
                    emotion_label=emo_lbl,
                    delay_breakdown=brk,
                    is_fast_reflex=fast_ref,
                    mouse_urgency=m_urg,
                    is_manic_mode=True,
                    early_shield_active=(board.fullmove_number <= EARLY_SHIELD_MAX_MOVE),
                )

        early_shield = (board.fullmove_number <= EARLY_SHIELD_MAX_MOVE)
        early_cap = 0.36 if best_sf_ev >= 3.2 else (0.18 if opp_blundered else 0.24)
        moves_list, raw_vec, adj_vec, meta_list = [], [], [], []

        for m in legal:
            u = m.uci()
            if u not in maia_logits:
                continue
            rl = float(maia_logits[u])
            al = rl
            if u in book_set and board.fullmove_number <= 12 and not opp_blundered:
                al += 0.65 + 0.65 * rep_weight_map.get(u, 0.4)

            my_ev, my_mate = sf_eval_map.get(u, (best_sf_ev - 0.40, None))
            cp_loss = max(0.0, best_sf_ev - my_ev)

            cruel_sc, cruel_tag, taunt_trig = HumiliationStyleEngine.score_cruelty(
                board, m, my_ev, best_sf_ev, my_mate,
                intensity=level, opp_blundered=opp_blundered,
                opp_think_s=opp_think_s, opp_move_sym=opp_move_sym
            )
            al += cruel_sc * self.persona.cruelty_bias

            if early_shield and u in sf_eval_map:
                al -= cp_loss * 5.2
                if cp_loss > early_cap and (my_mate is None or my_mate <= 0):
                    al -= 6.5
            elif opp_blundered and u in sf_eval_map:
                al -= cp_loss * 4.4
            elif u in sf_eval_map and cp_loss >= 1.15:
                al -= (cp_loss - 0.85) * 2.4

            if my_mate is not None and my_mate > 0:
                al += 6.5 / max(1, my_mate)
            elif my_mate is not None and my_mate < 0:
                al -= (10.5 if early_shield else 7.0)

            moves_list.append(m)
            raw_vec.append(rl)
            adj_vec.append(al)
            meta_list.append((cruel_sc > 0.45, cruel_tag, taunt_trig, cp_loss, my_ev, my_mate))

        if not moves_list:
            return None

        p_raw = self._softmax_np(np.asarray(raw_vec, dtype=np.float64))
        entropy = float(-np.sum(p_raw * np.log(np.clip(p_raw, 1e-9, 1.0))))
        top1_prob = float(np.max(p_raw))

        base_temp = 0.34 if opp_blundered else _clamp((0.88 if board.fullmove_number <= 8 else 0.74) + self.persona.temp_offset, 0.32, 1.28)
        eff_temp = _clamp(base_temp * 0.68, 0.24, 0.58) if early_shield else base_temp
        p_adj = self._softmax_np(np.asarray(adj_vec, dtype=np.float64) / eff_temp)

        order = [int(i) for i in np.argsort(p_adj)[::-1]]
        if early_shield and sf_eval_map:
            best_idx = min(range(len(moves_list)), key=lambda idx: meta_list[idx][3])
            shielded_order = [
                idx for idx in order
                if idx == best_idx or (
                    meta_list[idx][3] <= early_cap
                    and (meta_list[idx][5] is None or meta_list[idx][5] > 0)
                )
            ]
            if shielded_order:
                order = shielded_order

        pool_sum = sum(float(p_adj[idx]) for idx in order) or 1.0
        nuc_indices, nuc_weights, cum = [], [], 0.0
        for idx in order:
            pr = float(p_adj[idx]) / pool_sum
            if nuc_indices and pr < 0.018:
                break
            nuc_indices.append(int(idx))
            nuc_weights.append(pr)
            cum += pr
            if cum >= top_p:
                break

        # Anti-Detection Streak Breaker (siet chat <= 0.14 pawn trong 15 nuoc dau)
        streak_cap = 0.14 if early_shield else 0.35
        if (not opp_blundered) and self._top1_streak >= 5 and len(nuc_indices) >= 2 and meta_list[nuc_indices[1]][3] <= streak_cap and self._rng.random() < 0.55:
            picked_idx = nuc_indices[1]
        else:
            w_sum = sum(nuc_weights) or 1.0
            picked_idx = self._rng.choices(nuc_indices, weights=[w / w_sum for w in nuc_weights], k=1)[0]

        chosen_move = moves_list[picked_idx]
        chosen_prob = float(p_raw[picked_idx])
        pred_active, cruel_tag, taunt_trig, ch_cp_loss, ch_my_ev, ch_my_mate = meta_list[picked_idx]

        # Chon nuoc #2 de gia lap re chuot can nhac (Candidate Comparison Hover) khi nghi lau
        alt_hover_move = None
        for idx in nuc_indices:
            if idx != picked_idx and moves_list[idx].from_square != chosen_move.from_square:
                alt_hover_move = moves_list[idx]
                break

        self._total_moves += 1
        self._top1_streak = (self._top1_streak + 1) if (ch_cp_loss <= 0.05) else 0

        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 12)
        think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk, opp_move_prob=opp_move_prob,
            opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=opp_blundered,
            my_eval=ch_my_ev, my_mate=ch_my_mate
        )
        final_brk = (f"{brk} + Shield15" if brk else "Shield15") if (early_shield and not is_bk) else brk

        taunt_txt, taunt_follow, taunt_typ = self.taunt_gen.maybe_taunt(
            taunt_trig, level, board.fullmove_number,
            opp_think_s=opp_think_s, chat_lang=lang, secs_left=secs_left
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
            predator_active=pred_active,
            is_blunder_double_take=is_dbl,
            cruelty_tag=cruel_tag,
            taunt_text=taunt_txt,
            taunt_followup=taunt_follow,
            taunt_typing_s=taunt_typ,
            emotion_label=emo_lbl,
            alt_hover_move=alt_hover_move if (think_s >= 2.3 and not fast_ref) else None,
            delay_breakdown=final_brk,
            is_fast_reflex=fast_ref,
            mouse_urgency=m_urg,
            is_manic_mode=(ch_my_ev > -2.5),
            early_shield_active=early_shield,
        )

    @staticmethod
    def select_safe_premove(
        board: chess.Board,
        opp_predicted_move: chess.Move | None,
        my_reply_move: chess.Move | None,
        secs_left: float,
    ) -> tuple[chess.Move | None, str]:
        """
        Bo loc Premove an toan khi can gio (<= 10s) chong treo quan 100%:
          1. RecaptureAutoCancel (<= 10s): Doi thu du doan an quan minh tai o S, minh an lai dung o S.
             Neu doi thu KHONG an tai S, quan minh van o S -> Chess.com/Lichess tu huy premove, 0% rui ro!
          2. UltraLowClockSafe (<= 6s): Khi cuc can gio, cho phep premove Vua tranh chieu / day Tot /
             di quan toi o an toan khong bi doi thu kiem soat.
        """
        if secs_left > 10.0 or opp_predicted_move is None or my_reply_move is None:
            return None, ""
        if opp_predicted_move not in board.legal_moves:
            return None, ""
        if my_reply_move.promotion:
            return None, ""

        us = not board.turn
        them = board.turn
        b_after = board.copy(stack=False)
        b_after.push(opp_predicted_move)
        if b_after.is_game_over() or my_reply_move not in b_after.legal_moves:
            return None, ""

        # Case 1: Zero-Risk Auto-Cancel Recapture Premove
        victim_before = board.piece_at(opp_predicted_move.to_square)
        if (
            victim_before is not None
            and victim_before.color == us
            and my_reply_move.to_square == opp_predicted_move.to_square
        ):
            return my_reply_move, "RecaptureAutoCancel"

        # Case 2: Ultra-Low-Clock Safe Premove (<= 6.0s)
        if secs_left <= 6.0:
            mover = board.piece_at(my_reply_move.from_square)
            if mover is None or mover.color != us:
                return None, ""
            if my_reply_move.from_square == opp_predicted_move.to_square:
                return None, ""
            target_sq = my_reply_move.to_square
            # Khong premove quan vao o dang bi doi thu tan cong!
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
    He thong Bullet 1 phut (v3.7) — Du doan truoc 4-5 cap nuoc + Huy/du doan lai khi sai
    + Tu can bang nhip de KHONG lo ro la bot tren Chess.com / Lichess:
      - Lap 1 loat 4-5 cap nuoc (expected_opp -> my_premove) tu Book + PV Stockfish + loc treo quan.
      - Khi doi thu di khop (HIT): di truoc nhanh voi bien thien log-normal, gioi han chuoi sieu nhanh
        toi da 2-3 nuoc lien tiep roi tu chen nhip kiem tra mat (0.36..0.78s), giu ti le instant <= 58%.
      - Khi doi thu di khac (MISS): huy sach chuoi cu, chen tre giat minh nguoi that (0.40..1.05s)
        va tinh lai 1 loat 4-5 nuoc moi ngay lap tuc.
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
        mover = board_before.piece_at(move.from_square)
        victim = board_before.piece_at(move.to_square)
        m_val = PIECE_VALUES.get(mover.piece_type, 100) if mover else 100
        v_val = PIECE_VALUES.get(victim.piece_type, 100) if victim else 0
        if victim and v_val >= m_val - 30:
            return False
        b2 = board_before.copy(stack=False)
        b2.push(move)
        them = b2.turn
        us = not them
        if b2.is_attacked_by(them, move.to_square) and not b2.is_attacked_by(us, move.to_square):
            return True
        return False

    def peek_next_step(self) -> BulletPremoveStep | None:
        if self.cursor >= len(self.steps):
            return None
        return self.steps[self.cursor]

    def should_allow_instant_prequeue(self, secs_left: float) -> bool:
        """Tu can bang: chi dat premove san tren ban co khi chua cham tran chuoi nhanh lien tiep."""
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
        """Du doan chuan dung 1 cap nuoc (2 ply) trong RAM khi dang la luot doi thu."""
        if board.is_game_over() or board.turn == my_color:
            return []

        # Giam cung do sau xuong dung 1 nuoc de loai bo hoan toan lech ban co noi bo & nhieu premove
        depth = 1
        sim = board.copy(stack=False)
        pv_list = list(pv_moves or [])
        pv_idx = 0
        out_steps: list[BulletPremoveStep] = []

        for s_idx in range(depth):
            if sim.is_game_over():
                break

            # 1. Du doan nuoc doi thu (PV -> Opening Book -> Capture/Center)
            opp_mv = None
            if pv_idx < len(pv_list) and pv_list[pv_idx] in sim.legal_moves:
                opp_mv = pv_list[pv_idx]
                pv_idx += 1
            else:
                bkey = sim.board_fen() + (" w" if sim.turn == chess.WHITE else " b")
                rep_opp = OPENING_REPERTOIRE_BOOK.get(bkey)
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

            # 2. Chon nuoc dap tra (Opening Book -> PV -> Fast Safe Tactical)
            my_mv = None
            is_book = False
            bkey_my = sim.board_fen() + (" w" if sim.turn == chess.WHITE else " b")
            rep_my = OPENING_REPERTOIRE_BOOK.get(bkey_my)
            if rep_my and sim.fullmove_number <= 12:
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
        """Kiem tra nuoc doi thu vua di: HIT (di truoc can bang) hay MISS (huy chuoi + tinh lai)."""
        if not self.steps or self.cursor >= len(self.steps) or opp_move is None:
            return {"status": "EMPTY", "move": None, "delay_s": self._rng.uniform(0.28, 0.55), "balance_adjusted": False, "remaining": 0}

        step = self.steps[self.cursor]
        if opp_move.uci()[:4] != step.expected_opp_uci[:4]:
            # Sai du doan -> Huy sach chuoi cu + nhip giat minh tu nhien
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

        # HIT! Ap dung Tu Can Bang chong lo bot (Anti-Detection Self-Balancing)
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
                "log_tag": f"Khớp #{step.step_index} + Cân bằng chống lộ bot",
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


