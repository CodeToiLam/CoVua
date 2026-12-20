# -*- coding: utf-8 -*-
"""
Unit tests for Phantom Chess v4.1 Brain-Soul-Arm + 4-Layer Safety Locks.
Runs cleanly in environments without python-chess / numpy by installing minimal stubs.
"""

import math
import os
import sqlite3
import sys
import tempfile
import types
import unittest


def _install_stubs():
    if "numpy" not in sys.modules:
        np = types.ModuleType("numpy")
        np.ndarray = list
        np.float32 = float
        np.median = lambda arr: sorted(arr)[len(arr) // 2] if arr else 0.0
        np.array = lambda x, dtype=None: list(x)
        sys.modules["numpy"] = np

    if "chess" not in sys.modules:
        chess = types.ModuleType("chess")
        chess.WHITE = True
        chess.BLACK = False
        chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING = 1, 2, 3, 4, 5, 6
        chess.BB_RANK_1 = 0xFF
        chess.BB_RANK_2 = 0xFF << 8
        chess.BB_RANK_7 = 0xFF << 48
        chess.BB_RANK_8 = 0xFF << 56
        chess.SQUARES = list(range(64))
        chess.STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
        chess.Color = bool

        class _Move:
            def __init__(self, from_sq, to_sq, promotion=None):
                self.from_square = from_sq
                self.to_square = to_sq
                self.promotion = promotion

            def uci(self):
                files = "abcdefgh"
                return (
                    f"{files[self.from_square % 8]}{self.from_square // 8 + 1}"
                    f"{files[self.to_square % 8]}{self.to_square // 8 + 1}"
                )

            @classmethod
            def from_uci(cls, u):
                files = "abcdefgh"
                f1 = files.index(u[0])
                r1 = int(u[1]) - 1
                f2 = files.index(u[2])
                r2 = int(u[3]) - 1
                return cls(r1 * 8 + f1, r2 * 8 + f2)

            def __eq__(self, other):
                return isinstance(other, _Move) and self.uci() == other.uci()

            def __hash__(self):
                return hash(self.uci())

        class _Board:
            def __init__(self, fen=None):
                self._fen = fen or chess.STARTING_FEN
                self.turn = chess.WHITE
                self.fullmove_number = 12
                self.occupied = 0xFFFF
                self.move_stack = []

            def fen(self):
                return self._fen

            def board_fen(self):
                return self._fen.split(" ")[0]

            def is_capture(self, _m):
                return False

            def gives_check(self, _m):
                return False

            def piece_at(self, _sq):
                return None

        chess.Move = _Move
        chess.Board = _Board
        chess.square_rank = lambda sq: sq // 8
        chess.square_file = lambda sq: sq % 8
        chess.__path__ = []
        eng = types.ModuleType("chess.engine")
        pgn = types.ModuleType("chess.pgn")
        polyglot = types.ModuleType("chess.polyglot")
        chess.engine = eng
        chess.pgn = pgn
        chess.polyglot = polyglot
        sys.modules["chess"] = chess
        sys.modules["chess.engine"] = eng
        sys.modules["chess.pgn"] = pgn
        sys.modules["chess.polyglot"] = polyglot


_install_stubs()
import human_logic as hl  # noqa: E402
import local_upgrade_bridge as lub  # noqa: E402


class TestBrainAntiStockfishLocks(unittest.TestCase):
    def test_normalize_fen_key_strips_clocks(self):
        fen = "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4"
        self.assertEqual(
            hl.normalize_fen_key(fen),
            "r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq -",
        )

    def test_ebbinghaus_decay_and_rehit_stability(self):
        r0 = hl.ebbinghaus_retention(0, 6.0)
        r6 = hl.ebbinghaus_retention(6, 6.0)
        r20 = hl.ebbinghaus_retention(20, 6.0)
        self.assertAlmostEqual(r0, 1.0, places=4)
        self.assertAlmostEqual(r6, math.exp(-1.0), places=4)
        self.assertLess(r20, r6)
        s2 = hl.update_stability_on_rehit(6.0)
        self.assertGreater(s2, 6.0)
        self.assertGreater(hl.ebbinghaus_retention(6, s2), r6)

    def test_select_worst_mistakes_caps_at_2_and_min_ep_loss(self):
        cands = [
            {"fen_key": "a w - -", "bad_move": "e2e4", "ep_loss": 0.05},
            {"fen_key": "b w - -", "bad_move": "f3g5", "ep_loss": 0.14},
            {"fen_key": "c w - -", "bad_move": "d1h5", "ep_loss": 0.22},
            {"fen_key": "d w - -", "bad_move": "a2a3", "ep_loss": 0.09},
        ]
        picked = hl.select_worst_mistakes(cands, max_per_game=2, min_ep_loss=0.08)
        self.assertEqual(len(picked), 2)
        self.assertEqual(picked[0]["bad_move"], "d1h5")
        self.assertEqual(picked[1]["bad_move"], "f3g5")

    def test_maia_top_k_filter_rejects_low_prob_engine_move(self):
        chess_mod = sys.modules["chess"]
        b = chess_mod.Board()
        legal_ucis = ["d2d3", "b1c3", "e1g1", "f3g5", "h2h3", "a2a4"]
        b.legal_moves = [chess_mod.Move.from_uci(u) for u in legal_ucis]

        maia_logits = {
            "d2d3": 2.4,
            "b1c3": 2.1,
            "e1g1": 1.8,
            "f3g5": 1.2,
            "h2h3": 0.5,
            "a2a4": -4.5,  # ultra-low Maia prob engine-only move
        }
        sf_eval_map = {
            "d2d3": (0.15, None),
            "b1c3": (0.12, None),
            "e1g1": (0.10, None),
            "f3g5": (-0.45, None),
            "h2h3": (0.04, None),
            "a2a4": (4.50, None),  # much higher SF eval, but must NOT be chosen
        }
        orig_hanging = hl._leaves_piece_hanging
        hl._leaves_piece_hanging = lambda _b, _m: False
        try:
            fix, prob = hl.select_human_fix_move(b, "f3g5", maia_logits, sf_eval_map, top_k=5)
        finally:
            hl._leaves_piece_hanging = orig_hanging
        self.assertIn(fix, ("d2d3", "b1c3", "e1g1"))
        self.assertNotEqual(fix, "a2a4")
        self.assertGreaterEqual(prob, 0.05)

    def test_accuracy_ceiling_relaxes_temperature_above_threshold(self):
        self.assertEqual(hl.compute_accuracy_ceiling_temp_bump([82, 85, 84, 86]), 0.0)
        bump = hl.compute_accuracy_ceiling_temp_bump([92, 94, 93, 95, 91])
        self.assertGreater(bump, 0.0)
        self.assertLessEqual(bump, 0.22)

    def test_attention_tradeoff_fatigue_cost(self):
        c_mid = hl.compute_attention_fatigue_cost(0.9, "middlegame")
        c_end = hl.compute_attention_fatigue_cost(0.9, "endgame")
        c_faded = hl.compute_attention_fatigue_cost(0.3, "middlegame")
        self.assertGreater(c_mid, c_end)
        self.assertGreater(c_mid, c_faded)
        self.assertGreaterEqual(c_faded, 0.08)


class TestSoulEngineAndReactions(unittest.TestCase):
    def test_three_quick_buttons_and_cooldown(self):
        soul = hl.SoulEngine(seed=42)
        base_tilt = soul.tilt
        base_conf = soul.confidence

        # 1. [🍬 Xoa dau khen]: reduces tilt (-2.0), boosts confidence (+2.2)
        bark_p, _ = soul.on_player_pat(secs_left=120.0)
        self.assertAlmostEqual(soul.tilt, max(0.0, base_tilt - 2.0), places=3)
        self.assertAlmostEqual(soul.confidence, min(10.0, base_conf + 2.2), places=3)
        self.assertTrue(bool(bark_p))

        # 2. [😜 Choc que be]: +2.0 base + 0.5 after bot blunder
        t_before = soul.tilt
        bark_t, _ = soul.on_player_tease(is_after_bot_blunder=True, secs_left=120.0)
        self.assertAlmostEqual(soul.tilt, min(10.0, t_before + 2.5), places=3)
        self.assertTrue(bool(bark_t))

        # Push tilt >= 7.0 -> switches to yandere_tilt bark & mood
        soul.tilt = 6.2
        bark_y, _ = soul.on_player_tease(is_after_bot_blunder=False, secs_left=120.0)
        self.assertGreaterEqual(soul.tilt, 7.0)
        self.assertTrue(bool(bark_y))
        self.assertEqual(soul.mood_label_vi(), "🔪 Yandere Khô Máu ♡")

        # Backwards-compat hurry button
        tilt_before_hurry = soul.tilt
        bark_h, _ = soul.on_player_hurry(secs_left=120.0)
        self.assertTrue(soul.rush_next_move)
        self.assertGreater(soul.tilt, tilt_before_hurry)
        self.assertTrue(bool(bark_h))

        # 3. [🏳️ Xin be tha (Hoa)]
        # High tilt (Yandere) refuses draw unless hopelessly losing
        soul.tilt = 8.5
        soul.fatigue = 1.0
        acc_no, _, _ = soul.on_player_offer_draw(eval_white=-0.8, my_color=True, move_num=20, secs_left=120.0)
        self.assertFalse(acc_no)

        # Winning refuses draw
        soul.tilt = 1.0
        soul.fatigue = 8.0
        acc_win_no, _, _ = soul.on_player_offer_draw(eval_white=1.5, my_color=True, move_num=24, secs_left=120.0)
        self.assertFalse(acc_win_no)

        # High fatigue & slightly worse accepts draw
        soul.tilt = 1.0
        soul.fatigue = 8.0
        acc_yes, _, _ = soul.on_player_offer_draw(eval_white=-1.2, my_color=True, move_num=20, secs_left=120.0)
        self.assertTrue(acc_yes)

        # <20s time trouble rule: ultra-short bark only
        short_bark, typing_s = soul.pick_bark("blunder_punish", secs_left=12.0, game_index=12, force=True)
        self.assertLessEqual(len(short_bark), 16)
        self.assertLessEqual(typing_s, 1.25)

        # Cooldown check: non-forced same bark doesn't exhaust budget beyond limit
        soul.reset_for_new_game()
        self.assertGreaterEqual(soul.game_bark_budget, 2)
        self.assertLessEqual(soul.game_bark_budget, 4)

    def test_four_cute_anime_mood_labels(self):
        soul = hl.SoulEngine(seed=7)
        soul.tilt = 1.0
        self.assertEqual(soul.mood_label_vi(), "🌸 Ngọt ngào rình mồi")
        self.assertEqual(soul.mood_label_vi(is_gambit_hunt=True), "😈 Hihi Săn Vua~ ♡")
        self.assertEqual(soul.mood_label_vi(is_after_blunder=True), "🥺 Trượt tay xíu thôi mà...")
        soul.tilt = 7.5
        self.assertEqual(soul.mood_label_vi(is_after_blunder=True), "🔪 Yandere Khô Máu ♡")

    def test_cute_anime_bark_bank_keys_present(self):
        for key in (
            "gambit_offer",
            "gambit_pivot",
            "queen_trade_hate",
            "yandere_tilt",
            "pat_reply",
            "teased_reply",
            "draw_accept",
            "draw_decline",
            "time_trouble",
        ):
            self.assertIn(key, hl.SoulEngine.BARK_BANK)
            self.assertGreaterEqual(len(hl.SoulEngine.BARK_BANK[key]), 2)
        self.assertIn("đổi vị xíu thôi~", hl.SoulEngine.BARK_BANK["gambit_pivot"][0])


class TestCuteBrutalGambitGirl(unittest.TestCase):
    def test_gambit_book_symbol_exists(self):
        self.assertIsInstance(hl.GAMBIT_BOOK, dict)
        self.assertIsInstance(hl.GAMBIT_PIVOT_BOOK, dict)

    def test_salty_pivot_only_when_scared_and_penalized(self):
        # Normally loyal (no losses / no penalty)
        self.assertFalse(hl.should_salty_pivot_opening(fullmove_number=3, loss_streak=0, has_opening_memory_penalty=True))
        self.assertFalse(hl.should_salty_pivot_opening(fullmove_number=3, loss_streak=3, has_opening_memory_penalty=False))
        self.assertFalse(hl.should_salty_pivot_opening(fullmove_number=1, loss_streak=3, has_opening_memory_penalty=True))
        self.assertFalse(hl.should_salty_pivot_opening(fullmove_number=3, loss_streak=2, has_opening_memory_penalty=True, already_pivoted=True))
        # Triggers only at moves 3-4 when losing streak >= 2 AND opening penalty active
        self.assertTrue(hl.should_salty_pivot_opening(fullmove_number=3, loss_streak=2, has_opening_memory_penalty=True))
        self.assertTrue(hl.should_salty_pivot_opening(fullmove_number=4, loss_streak=2, has_opening_memory_penalty=False, opening_weight_mult=0.5))

    def test_queen_trade_detection_and_bias_scoring(self):
        chess_mod = sys.modules["chess"]

        class _Piece:
            def __init__(self, pt):
                self.piece_type = pt

        class _RichBoard(chess_mod.Board):
            def __init__(self):
                super().__init__()
                self.pieces = {
                    3: _Piece(chess_mod.QUEEN),
                    59: _Piece(chess_mod.QUEEN),
                    0: _Piece(chess_mod.ROOK),
                    7: _Piece(chess_mod.ROOK),
                    56: _Piece(chess_mod.ROOK),
                    63: _Piece(chess_mod.ROOK),
                }

            def piece_at(self, sq):
                return self.pieces.get(sq)

            def piece_type_at(self, sq):
                p = self.pieces.get(sq)
                return p.piece_type if p else None

            def gives_check(self, _m):
                return False

            def is_capture(self, m):
                return m.to_square in self.pieces

            def king(self, _color):
                return 60

            def is_attacked_by(self, _color, _sq):
                return False

            def attackers(self, _color, _sq):
                return []

        b = _RichBoard()
        q_trade_mv = chess_mod.Move(3, 59)  # d1d8
        self.assertTrue(hl.is_queen_trade_move(b, q_trade_mv))

        pen_bonus, _, _ = hl.score_gambit_king_hunt_bias(
            b, q_trade_mv, my_ev=0.2, best_sf_ev=0.2, is_sound_sac=False, tilt=2.0, confidence=5.0
        )
        self.assertLess(pen_bonus, 0.0)

        sac_bonus, is_hunt, _ = hl.score_gambit_king_hunt_bias(
            b, chess_mod.Move(0, 8), my_ev=0.1, best_sf_ev=0.3, is_sound_sac=True, tilt=8.0, confidence=5.0
        )
        self.assertTrue(is_hunt)
        self.assertGreater(sac_bonus, 0.5)

        calm_sac_bonus, _, _ = hl.score_gambit_king_hunt_bias(
            b, chess_mod.Move(0, 8), my_ev=0.1, best_sf_ev=0.3, is_sound_sac=True, tilt=2.0, confidence=9.0
        )
        self.assertLess(calm_sac_bonus, sac_bonus)



class TestFourLayerSafetyLocks(unittest.TestCase):
    def test_default_auto_play_off_on_boot(self):
        self.assertFalse(lub.DEFAULT_AUTO_PLAY_ON_BOOT)
        self.assertTrue(lub.FAILSAFE)

    def test_failsafe_corner_and_25px_drift(self):
        self.assertTrue(lub.is_failsafe_corner(0, 0))
        self.assertTrue(lub.is_failsafe_corner(3, 4))
        self.assertFalse(lub.is_failsafe_corner(100, 100))

        self.assertFalse(lub.detect_human_touch_drift((110, 100), (100, 100), 25.0))
        self.assertTrue(lub.detect_human_touch_drift((126, 100), (100, 100), 25.0))

    def test_board_bbox_guard(self):
        roi = {"left": 100, "top": 100, "width": 512, "height": 512}
        self.assertTrue(lub.is_point_in_board_bbox(250, 300, roi))
        self.assertFalse(lub.is_point_in_board_bbox(50, 300, roi))
        self.assertFalse(lub.is_point_in_board_bbox(700, 300, roi))

    def test_vision_sanity_guard(self):
        base = ["."] * 64
        base[0] = "r"
        base[63] = "R"
        ok, mis, _ = lub.verify_vision_sanity(list(base), list(base), max_mismatch=4)
        self.assertTrue(ok)
        self.assertEqual(mis, 0)

        bad = list(base)
        for i in range(10, 16):
            bad[i] = "P"
        ok2, mis2, rsn = lub.verify_vision_sanity(bad, base, max_mismatch=4)
        self.assertFalse(ok2)
        self.assertEqual(mis2, 6)
        self.assertIn("vision_mismatch", rsn)

        ok3, _, _ = lub.verify_vision_sanity(None, base, max_mismatch=4)
        self.assertFalse(ok3)

    def test_panic_kill_switch_monitor(self):
        reasons = []
        pressed = {lub.VK_ESCAPE: False, lub.VK_F12: False}
        cursor = [(200, 200)]

        mon = lub.PanicKillSwitchMonitor(
            on_panic=lambda r: reasons.append(r),
            key_probe=lambda vk: pressed.get(vk, False),
            cursor_probe=lambda: cursor[0],
        )
        self.assertIsNone(mon.poll_once())
        pressed[lub.VK_F12] = True
        self.assertEqual(mon.poll_once(), "panic_hotkey_F12")
        self.assertTrue(mon.panic_event.is_set())
        pressed[lub.VK_F12] = False
        mon.clear_panic()
        cursor[0] = (0, 0)
        self.assertEqual(mon.poll_once(), "panic_failsafe_corner_0_0")
        self.assertEqual(len(reasons), 2)


class TestSQLiteSchemaCompatibility(unittest.TestCase):
    def test_mistake_memory_lru_500_schema(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "memory.db")
            conn = sqlite3.connect(db_path)
            conn.execute(
                "CREATE TABLE mistake_memory ("
                "fen_key TEXT PRIMARY KEY, phase TEXT, bad_move TEXT, human_fix_move TEXT, "
                "motif_tag TEXT, ep_loss REAL, hit_count INTEGER, stability REAL, "
                "last_seen_game_id INTEGER, last_ts REAL)"
            )
            for i in range(520):
                conn.execute(
                    "INSERT INTO mistake_memory VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (f"fen_{i} w - -", "middlegame", "e2e4", "d2d4", "piece_hang", 0.12, 1, 6.0, i, float(i)),
                )
            conn.execute(
                "DELETE FROM mistake_memory WHERE fen_key NOT IN ("
                "SELECT fen_key FROM mistake_memory ORDER BY last_ts DESC LIMIT 500)"
            )
            conn.commit()
            cnt = conn.execute("SELECT COUNT(*) FROM mistake_memory").fetchone()[0]
            conn.close()
            self.assertEqual(cnt, 500)


if __name__ == "__main__":
    unittest.main()
