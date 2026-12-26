# -*- coding: utf-8 -*-
"""Extracted chess engine core: StockfishCore, MaiaPolicy, HybridReranker, HumanMoveSelector & ChessBrain."""

from __future__ import annotations

import json
import math
import os
import random
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict, deque, namedtuple
from concurrent.futures import ThreadPoolExecutor

import chess
import chess.engine
import numpy as np

from human_logic import HumanLogicEngine, PERSONAL_OPENING_BOOK

try:
    import local_upgrade_bridge as _phantom_bridge
except Exception:
    _phantom_bridge = None

CENTER_SQUARES = {chess.D4, chess.E4, chess.D5, chess.E5}
EXTENDED_CENTER = CENTER_SQUARES | {
    chess.C3, chess.D3, chess.E3, chess.F3, chess.C4, chess.F4,
    chess.C5, chess.F5, chess.C6, chess.D6, chess.E6, chess.F6,
}
PIECE_VALUES = {
    chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
    chess.ROOK: 500, chess.QUEEN: 950, chess.KING: 20000,
}
_popcount = int.bit_count

# Runtime dependencies injected by chess_assistant.py after AdaptiveMemory initialization
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
ADAPTIVE_MEM = None


def _default_load_config():
    return {}


def _default_save_config(_data):
    return False


load_config = _default_load_config
save_config = _default_save_config


def configure_engine_core(*, base_dir=None, adaptive_mem=None, load_config_fn=None, save_config_fn=None):
    """Inject runtime paths, AdaptiveMemory instance, and config store hooks from chess_assistant.py."""
    global BASE_DIR, ADAPTIVE_MEM, load_config, save_config
    if base_dir is not None:
        BASE_DIR = str(base_dir)
    if adaptive_mem is not None:
        ADAPTIVE_MEM = adaptive_mem
    if callable(load_config_fn):
        load_config = load_config_fn
    if callable(save_config_fn):
        save_config = save_config_fn


EngineCandidate = namedtuple("EngineCandidate", "move ponder eval_white mate")
_Cand = namedtuple("_Cand", "move ponder clamped_ev mate my_raw_ev my_mate human_prob matilda_prob")


class AnalysisResult:
    """Chuẩn hóa kết quả đầu ra của Bộ não (Best move, Evaluation, PV, Mate, Candidates)."""
    __slots__ = (
        "best_move", "alt_move", "ponder_move", "eval_white", "alt_eval_white",
        "mate", "candidates", "maia_probs", "maia_logits", "matilda_probs",
        "pacing", "stime", "is_human_sub",
        "pv_moves", "true_best_ev", "true_second_ev", "true_best_uci", "true_best_mate",
        "move_meta",
    )

    def __init__(self, best_move=None, alt_move=None, ponder_move=None,
                 eval_white=0.0, alt_eval_white=0.0, mate=None,
                 candidates=None, maia_probs=None, maia_logits=None, matilda_probs=None,
                 pacing="", stime="", is_human_sub=False,
                 pv_moves=None, true_best_ev=None, true_second_ev=None,
                 true_best_uci="", true_best_mate=None, move_meta=None):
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
        self.move_meta = dict(move_meta) if isinstance(move_meta, dict) else {}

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
            _pred_meta = {"sym": "★", "tag": "Dự đoán", "color": "#f87171"}
            HumanMoveSelector.last_move_meta = dict(_pred_meta)
            return AnalysisResult(
                best_move=t_best.move, alt_move=(t_sec.move if t_sec.move != t_best.move else None),
                ponder_move=t_best.ponder, eval_white=ev1, alt_eval_white=ev2,
                mate=t_best.mate, candidates=sorted_true, pv_moves=pv_moves,
                true_best_ev=t_best_ev, true_second_ev=t_sec_ev,
                true_best_uci=t_best_uci, true_best_mate=t_best_mate,
                move_meta=_pred_meta,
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
                unified_modulation=getattr(self, "_unified_modulation", None),
                seen_fen_counts=getattr(self, "_seen_fen_counts", None),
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
                _h_meta = {"sym": sym, "tag": tag_vi, "color": hex_col}
                HumanMoveSelector.last_move_meta = dict(_h_meta)
                return AnalysisResult(
                    best_move=h_dec.move, alt_move=alt_mv, ponder_move=pm,
                    eval_white=ev1, alt_eval_white=ev2, mate=mate_in,
                    candidates=sorted_true, maia_probs=maia_probs, maia_logits=maia_logits,
                    matilda_probs=maia_probs, pacing=h_dec.pacing_label, stime=h_dec.stime_label,
                    is_human_sub=is_sub, pv_moves=(pv_moves if not is_sub else []),
                    true_best_ev=t_best_ev, true_second_ev=t_sec_ev,
                    true_best_uci=t_best_uci, true_best_mate=t_best_mate,
                    move_meta=_h_meta,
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
            true_best_uci=t_best_uci, true_best_mate=t_best_mate,
            move_meta=dict(getattr(HumanMoveSelector, "last_move_meta", {}) or {}),
        )

    def analyze_position(self, board: chess.Board, human_mode: int = 0,
                         secs_left: float = 180.0, match_total_secs: float = 180.0, should_abort=None):
        return self.analyze(board, human_mode, secs_left, match_total_secs, should_abort).to_tuple()

    def close(self):
        self.sf_core.close()
        self.maia.close()
StockfishAnalyzer = ChessBrain
