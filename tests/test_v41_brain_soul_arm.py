# -*- coding: utf-8 -*-
"""
Unit tests for Phantom Chess v4.1 Brain-Soul-Arm + 4-Layer Safety Locks.
Runs cleanly in environments without python-chess / numpy by installing minimal stubs.
"""

import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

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

            def is_check(self):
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
        legal_ucis = ["d2d3", "b1c3", "e1g1", "f3g5", "h2h3", "a2a4"]

        class _MockBoard:
            def __init__(self, moves):
                self.legal_moves = moves
                self.turn = True
                self.move_stack = []

            def copy(self, stack=False):
                return _MockBoard(list(self.legal_moves))

        b = _MockBoard([chess_mod.Move.from_uci(u) for u in legal_ucis])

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

            def is_check(self):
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


class TestUnifiedCognitiveLoopAndAutoMigration(unittest.TestCase):
    def test_four_neural_links_helpers(self):
        # Link 1: opponent_weakness_profile exploit bias capped <= 0.28
        weak = {"motifs": {"fork": 2, "pin": 5, "back_rank": 0, "king_safety": 1, "time_trouble_blunder": 0}}
        bias_pin, motif_pin = hl.compute_opponent_exploit_bias(weak, ["đòn ghim"])
        self.assertEqual(motif_pin, "pin")
        self.assertGreater(bias_pin, 0.0)
        self.assertLessEqual(bias_pin, hl.EXPLOIT_BIAS_MAX_CAP)
        bias_zero, motif_zero = hl.compute_opponent_exploit_bias(weak, ["back_rank"])
        self.assertEqual((bias_zero, motif_zero), (0.0, ""))

        # Link 2: Adaptive Gambit Weight drops & pouts after >= 3 consecutive heavy losses, then decays back
        st = {"wins": 0, "draws": 0, "losses": 0, "consecutiveHeavyLosses": 0, "weightMult": 1.0, "isPouting": False}
        for gid in (1, 2, 3):
            st = hl.update_adaptive_gambit_weight(st, "loss", game_id=gid, heavy_loss=True)
        self.assertTrue(st["isPouting"])
        self.assertLessEqual(st["weightMult"], 0.45)
        self.assertGreaterEqual(st["weightMult"], 0.35)
        recovered = hl.decay_gambit_weight(st, current_game_id=25)
        self.assertGreater(recovered["weightMult"], 0.85)
        self.assertFalse(recovered["isPouting"])

        # Link 3: Milestone Tag ultra-short (~8-12 tokens)
        t_dodge = hl.build_milestone_tag("DODGED_OLD_TRAP", is_first_dodge=False)
        t_exploit = hl.build_milestone_tag("EXPLOITED_WEAKNESS", motif="pin")
        self.assertIn("Vừa né được bẫy cũ", t_dodge)
        self.assertIn("đòn ghim", t_exploit)
        self.assertLessEqual(len(t_exploit), 64)

        # Link 4: Muscle Memory tier classification
        m_learn = hl.classify_muscle_memory(hit_count=1, stability=6.0, retention=0.40)
        self.assertEqual(m_learn["tier"], "LEARNING")
        self.assertEqual(m_learn["cursor_style"], "memory_double_take")
        m_master = hl.classify_muscle_memory(hit_count=4, stability=15.0, retention=0.72)
        self.assertEqual(m_master["tier"], "MASTERED")
        self.assertEqual(m_master["cursor_style"], "muscle_memory_snap")

    def test_execute_arm_command_muscle_memory_snap_vs_double_take(self):
        calls = []

        class _FakeAutoPlayer:
            @staticmethod
            def square_to_screen_xy(sq, roi, flipped, jitter=0.0):
                f, r = sq % 8, sq // 8
                return roi["left"] + 32 + f * 64, roi["top"] + 32 + r * 64

            @staticmethod
            def execute_human_move(mv, roi, flipped, urgency=1.0, abort_check=None):
                calls.append(("move", mv.uci(), urgency))
                return True

        roi = {"left": 100, "top": 100, "width": 512, "height": 512}
        orig_dt = lub.execute_memory_double_take_hover
        lub.execute_memory_double_take_hover = lambda **kw: calls.append(("double_take", kw.get("bad_move"))) or True
        try:
            ok1, rsn1 = lub.execute_arm_command(
                _FakeAutoPlayer,
                {"move": "e2e4", "tempted_bad_move": "f3g5", "pre_delay_sec": 0.01, "cursor_style": "muscle_memory_snap"},
                roi,
                False,
            )
            self.assertTrue(ok1)
            self.assertEqual(rsn1, "executed")
            self.assertFalse(any(c[0] == "double_take" for c in calls))
            self.assertAlmostEqual(calls[-1][2], 1.50, places=2)

            calls.clear()
            ok2, rsn2 = lub.execute_arm_command(
                _FakeAutoPlayer,
                {"move": "d2d3", "tempted_bad_move": "f3g5", "pre_delay_sec": 0.01, "cursor_style": "memory_double_take"},
                roi,
                False,
            )
            self.assertTrue(ok2)
            self.assertEqual(rsn2, "executed")
            self.assertTrue(any(c[0] == "double_take" for c in calls))
        finally:
            lub.execute_memory_double_take_hover = orig_dt

    def test_adaptive_memory_v0_to_v2_wal_auto_migration_preserves_rows(self):
        import ast
        import shutil
        import threading
        import time

        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "memory.db")
            legacy = sqlite3.connect(db_path)
            legacy.execute("CREATE TABLE game_history (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, side TEXT, result TEXT, moves_cnt INTEGER, my_acc REAL, opp_acc REAL, note TEXT)")
            legacy.execute("INSERT INTO game_history (ts, side, result, moves_cnt, my_acc, opp_acc, note) VALUES (1.0,'w','1-0',32,86.0,74.0,'legacy')")
            legacy.execute("CREATE TABLE mistake_memory (fen_key TEXT PRIMARY KEY, phase TEXT, bad_move TEXT, human_fix_move TEXT, motif_tag TEXT, ep_loss REAL, last_ts REAL)")
            legacy.execute("INSERT INTO mistake_memory VALUES ('legacy_fen w - -','middlegame','f3g5','d2d3','pin',0.15,10.0)")
            legacy.commit()
            legacy.close()

            # Load AdaptiveMemory class AST directly from chess_assistant.py (avoids GUI/cv2 imports)
            with open(os.path.join(_ROOT, "chess_assistant.py"), "r", encoding="utf-8") as f:
                tree = ast.parse(f.read(), filename="chess_assistant.py")
            am_node = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "AdaptiveMemory")
            mod = ast.Module(body=[am_node], type_ignores=[])
            import json
            import shiro_facets_plan as _sfp_test
            ns = {
                "os": os,
                "json": json,
                "shutil": shutil,
                "sqlite3": sqlite3,
                "threading": threading,
                "time": time,
                "BASE_DIR": td,
                "chess": sys.modules["chess"],
                "_shiro_fp": _sfp_test,
            }
            exec(compile(mod, "chess_assistant.py", "exec"), ns)
            AdaptiveMemory = ns["AdaptiveMemory"]

            mem = AdaptiveMemory(db_path=db_path)
            try:
                self.assertTrue(os.path.exists(f"{db_path}.bak"))
                cur_ver = mem.conn.execute("PRAGMA user_version;").fetchone()[0]
                self.assertEqual(cur_ver, 5)
                jmode = str(mem.conn.execute("PRAGMA journal_mode;").fetchone()[0]).lower()
                self.assertEqual(jmode, "wal")
                # Legacy rows preserved intact
                g_row = mem.conn.execute("SELECT note FROM game_history").fetchone()
                self.assertEqual(g_row[0], "legacy")
                # Legacy mistake_memory gained missing columns safely
                cols = {r[1] for r in mem.conn.execute("PRAGMA table_info(mistake_memory)").fetchall()}
                self.assertTrue({"hit_count", "stability", "last_seen_game_id"}.issubset(cols))
                v5_tables = {r[0] for r in mem.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                self.assertTrue({"player_relationships", "episodic_memories", "weakness_puzzles"}.issubset(v5_tables))
                # New v4.2 tables functional
                mem.record_opponent_weakness("pin", "kings_gambit", 5)
                prof = mem.get_opponent_weakness_profile()
                self.assertEqual(prof["motifs"]["pin"], 1)
                for gid in (1, 2, 3):
                    mem.update_gambit_branch_result("kings_gambit", "loss", gid, heavy_loss=True)
                gw = mem.get_gambit_branch_weights()
                self.assertTrue(gw["kings_gambit"]["isPouting"])
                # New v4.4 neural_state table + sleep consolidation functional
                mem.save_neural_state({"version": 1, "total_steps": 7, "v_liquid": [0.1] * 12})
                loaded_ns = mem.load_neural_state()
                self.assertEqual(loaded_ns.get("total_steps"), 7)
                sleep_res = mem.consolidate_sleep_memory(100.0, now_ts=100.0 + 7 * 3600.0)
                self.assertTrue(sleep_res["consolidated"])
            finally:
                if mem.conn:
                    mem.conn.close()

    def test_v43_shiro_flavor_and_tempo_overrides(self):
        intent = hl.detect_shiro_intent_from_chat("đánh hổ báo nhanh lên em ơi")
        self.assertEqual(intent["flavor"], "AGGRESSIVE")
        self.assertEqual(intent["tempo_intent"], "TAUNT_OR_RUSH")

        cands = [
            {"uci": "e1g1", "san": "O-O", "piece": "k", "from_square": "e1", "to_square": "g1", "my_eval": 0.40, "my_mate": None, "ep_loss": 0.0, "leaves_hanging": False, "is_capture": False, "is_check": False, "is_castling": True, "is_queen_trade": False, "color": "w"},
            {"uci": "h2h4", "san": "h4", "piece": "p", "from_square": "h2", "to_square": "h4", "my_eval": 0.30, "my_mate": None, "ep_loss": 0.012, "leaves_hanging": False, "is_capture": False, "is_check": False, "is_castling": False, "is_queen_trade": False, "color": "w"},
        ]
        res = hl.select_shiro_flavor_move(cands, 0.40, "e1g1", 90.0, False, False, False, "AGGRESSIVE", from_chat=True)
        self.assertTrue(res["applied"])
        self.assertEqual(res["selected_uci"], "h2h4")
        self.assertLessEqual(res["eval_gap"], hl.SHIRO_FLAVOR_MAX_EVAL_GAP)

        # Blocked under check, book, or low clock
        self.assertFalse(hl.select_shiro_flavor_move(cands, 0.40, "e1g1", 15.0, False, False, False, "AGGRESSIVE")["applied"])
        self.assertFalse(hl.select_shiro_flavor_move(cands, 0.40, "e1g1", 90.0, True, False, False, "AGGRESSIVE")["applied"])
        self.assertFalse(hl.select_shiro_flavor_move(cands, 0.40, "e1g1", 90.0, False, False, True, "AGGRESSIVE")["applied"])

        # Tempo modes & hard clock locks
        taunt = hl.compute_shiro_tempo_override(1.2, 120.0, False, 2.0, 5.0, chat_tempo_intent="TAUNT_OR_RUSH", rng=lambda: 0.5)
        self.assertEqual(taunt["mode"], "TAUNT_PAUSE")
        self.assertGreater(taunt["multiplier"], 1.0)

        rush = hl.compute_shiro_tempo_override(1.2, 120.0, False, 6.5, 5.0, chat_tempo_intent="TAUNT_OR_RUSH", rng=lambda: 0.5)
        self.assertEqual(rush["mode"], "RUSH_SNAP")
        self.assertLess(rush["multiplier"], 1.0)

        bullet_lock = hl.compute_shiro_tempo_override(1.0, 25.0, True, 2.0, 5.0, is_sweet_trap=True)
        self.assertTrue(bullet_lock["blocked_by_clock"])
        self.assertEqual(bullet_lock["adjusted_delay_sec"], 1.0)

        capped = hl.compute_shiro_tempo_override(4.0, 180.0, False, 2.0, 5.0, has_hesitate=True)
        self.assertLessEqual(capped["adjusted_delay_sec"], hl.SHIRO_TEMPO_MAX_WAIT_SEC)

    def test_v44_hybrid_liquid_spiking_24_neuron_core(self):
        import math
        import shiro_neural_core as snc

        self.assertEqual(snc.N_SENSORY + snc.N_LIQUID + snc.N_MOTOR, 24)
        core = snc.ShiroNeuralCore()
        dts = [0.05, 0.25, 1.2, 8.5, 35.0, 120.0, 300.0]

        # 1) 1,000-step extreme ODE stress test (raw un-clamped dt up to 300s)
        for i in range(1000):
            dt = dts[i % len(dts)]
            s = snc.build_sensory_vector(
                delta_eval=math.sin(i * 0.37) * 6.0,
                secs_left=5.0 if i % 3 == 0 else 180.0,
                memory_hit_retention=(i % 5) * 0.25,
                sweet_trap_score=1.0 if i % 7 == 0 else 0.0,
                reward_pulse=1.0 if i % 11 == 0 else 0.0,
                provoke_pulse=1.0 if i % 4 == 0 else 0.0,
                boredom_score=1.0 if i % 9 == 0 else 0.0,
                opp_tempo_score=(i % 6) / 5.0,
            )
            ro = core.step(s, dt_seconds=dt, clamp_dt=False, now_ts=1000.0 + i * dt)
            for k in ("dopamine", "cortisol", "adrenaline"):
                self.assertTrue(math.isfinite(ro[k]) and 0.0 <= ro[k] <= 1.0)
            for v in ro["liquid"]:
                self.assertTrue(math.isfinite(v) and -1.0001 <= v <= 1.0001)
            for u in ro["motor_u"]:
                self.assertTrue(math.isfinite(u) and 0.0 <= u <= 3.0001)

        # 2) LIF 2-step refractory lockout after Yandere spike
        core.reset_factory()
        prov = snc.build_sensory_vector(delta_eval=-3.5, secs_left=8.0, provoke_pulse=1.0, opp_tempo_score=0.9)
        fired = False
        for i in range(40):
            ro = core.step(prov, dt_seconds=1.5, clamp_dt=True, now_ts=100.0 + i * 1.5)
            if ro["yandere_spike"]:
                fired = True
                self.assertEqual(ro["motor_u"][0], 0.0)
                self.assertEqual(ro["yandere_refractory_left"], snc.REFRACTORY_STEPS)
                r1 = core.step(prov, dt_seconds=1.5, clamp_dt=True, now_ts=100.0 + (i + 1) * 1.5)
                self.assertFalse(r1["yandere_spike"])
                self.assertTrue(r1["yandere_refractory"])
                self.assertEqual(r1["motor_u"][0], 0.0)
                self.assertEqual(r1["yandere_refractory_left"], 1)
                r2 = core.step(prov, dt_seconds=1.5, clamp_dt=True, now_ts=100.0 + (i + 2) * 1.5)
                self.assertFalse(r2["yandere_spike"])
                self.assertTrue(r2["yandere_refractory"])
                self.assertEqual(r2["motor_u"][0], 0.0)
                self.assertEqual(r2["yandere_refractory_left"], 0)
                break
        self.assertTrue(fired)

        # 3) 200-game Oja plasticity convergence/boundedness
        core.reset_factory()
        s_win = snc.build_sensory_vector(delta_eval=3.0, reward_pulse=1.0, sweet_trap_score=1.0)
        s_loss = snc.build_sensory_vector(delta_eval=-3.0, provoke_pulse=1.0, secs_left=12.0)
        for game in range(200):
            is_win = (game % 3 != 0)
            s = s_win if is_win else s_loss
            for ply in range(4):
                core.step(s, dt_seconds=2.5, clamp_dt=True, now_ts=1000.0 + game * 60 + ply * 2.5)
            core.apply_oja_plasticity(1.0 if is_win else -0.7)
        snap = core.to_dict()
        self.assertEqual(snap["oja_updates"], 200)
        for w in snap["w_in"]:
            self.assertTrue(math.isfinite(w) and abs(w) <= snc.WEIGHT_CLIP)
        for w in snap["w_out"]:
            self.assertTrue(math.isfinite(w) and abs(w) <= snc.WEIGHT_CLIP)

        # 4) Offline Sleep Consolidation (>= 6h)
        short_r = core.apply_sleep_consolidation(5000.0, now_ts=5000.0 + 3600.0)
        self.assertFalse(short_r["consolidated"])
        deep_r = core.apply_sleep_consolidation(5000.0, now_ts=5000.0 + 22000.0)
        self.assertTrue(deep_r["consolidated"])
        ro_after = core.get_readout()
        self.assertEqual(ro_after["motor_u"], [0.0, 0.0, 0.0, 0.0])
        self.assertEqual(ro_after["refractory"], [0, 0, 0, 0])


if __name__ == "__main__":
    unittest.main()
