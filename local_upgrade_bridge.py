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
import random
import chess
import chess.engine
from human_logic import HumanLogicEngine, HumanDecision

BASE_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))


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
