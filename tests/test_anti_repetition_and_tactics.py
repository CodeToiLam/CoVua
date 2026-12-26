# -*- coding: utf-8 -*-
import os
import unittest
import chess

import human_logic as hl


def _build_two_fold_board() -> chess.Board:
    """Create a legal position where Nf3-g1 is about to trigger a 3rd repetition (draw)."""
    b = chess.Board()
    for u in ("g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1", "f6g8"):
        b.push_uci(u)
    return b


class TestAntiRepetitionAndTactics(unittest.TestCase):
    def test_winning_position_blocks_threefold_repetition_even_without_move_stack(self):
        # Empty move_stack simulating vision recalibration reset; seen_fen_counts carries history.
        b = chess.Board()
        b.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 10")
        rep_mv = chess.Move.from_uci("g1f3")
        alt_mv = chess.Move.from_uci("e2e4")
        b_after_rep = b.copy()
        b_after_rep.push(rep_mv)
        rk_rep = f"{b_after_rep.board_fen()} {'w' if b_after_rep.turn else 'b'} {b_after_rep.castling_xfen()}"

        engine = hl.HumanLogicEngine()
        engine._rng.seed(7)
        maia_logits = {rep_mv.uci(): 5.0, alt_mv.uci(): 1.0}
        # Winning +1.8 (below old +3.0 threshold!): rep_mv is even marked highest SF eval!
        sf_eval_map = {rep_mv.uci(): (1.80, None), alt_mv.uci(): (1.50, None)}
        dec = engine.choose_move(
            b,
            maia_logits,
            maia_ev_white=1.80,
            elo=2200,
            sf_eval_map=sf_eval_map,
            seen_fen_counts={rk_rep: 2},
        )
        self.assertIsNotNone(dec)
        self.assertEqual(dec.move.uci(), alt_mv.uci())

    def test_winning_position_blocks_real_stack_threefold_repetition(self):
        b = _build_two_fold_board()
        rep_mv = chess.Move.from_uci("g1f3")
        alt_mv = chess.Move.from_uci("e2e4")
        b_chk = b.copy()
        b_chk.push(rep_mv)
        self.assertTrue(b_chk.is_repetition(3) or b_chk.can_claim_threefold_repetition())

        engine = hl.HumanLogicEngine()
        engine._rng.seed(11)
        dec = engine.choose_move(
            b,
            {rep_mv.uci(): 6.0, alt_mv.uci(): 0.5},
            maia_ev_white=1.60,
            elo=2200,
            sf_eval_map={rep_mv.uci(): (1.60, None), alt_mv.uci(): (1.40, None)},
        )
        self.assertIsNotNone(dec)
        self.assertEqual(dec.move.uci(), alt_mv.uci())

    def test_losing_position_allows_threefold_repetition_draw(self):
        b = _build_two_fold_board()
        rep_mv = chess.Move.from_uci("g1f3")
        alt_mv = chess.Move.from_uci("e2e4")

        engine = hl.HumanLogicEngine()
        engine._rng.seed(3)
        dec = engine.choose_move(
            b,
            {rep_mv.uci(): 6.0, alt_mv.uci(): 0.2},
            maia_ev_white=-2.50,
            elo=2200,
            sf_eval_map={rep_mv.uci(): (-0.10, None), alt_mv.uci(): (-2.50, None)},
        )
        self.assertIsNotNone(dec)
        self.assertEqual(dec.move.uci(), rep_mv.uci())

    def test_queen_trade_not_penalized_when_in_check(self):
        # Black Q on e2 checks White K on e1; White Q on d2 can capture e2 (Qxe2).
        b = chess.Board("rnb1kbnr/pppp1ppp/8/8/8/8/PPPQqPPP/RN2KBNR w KQkq - 0 10")
        self.assertTrue(b.is_check())
        q_trade = chess.Move.from_uci("d2e2")
        self.assertTrue(hl.is_queen_trade_move(b, q_trade))

        bonus, _, tag = hl.score_gambit_king_hunt_bias(
            b, q_trade, my_ev=0.0, best_sf_ev=0.0, is_sound_sac=False, tilt=8.0, confidence=5.0
        )
        self.assertNotEqual(tag, "Né đổi Hậu")
        self.assertGreaterEqual(bonus, 0.0)

    def test_in_check_and_hot_modulation_does_not_dodge_king_into_bad_move(self):
        # Black Q on c3 checks White K on e1 (with d2 & c2 clear); White Q on c1 captures c3 (Qxc3),
        # while White K can legally dodge to f1/d1/e2 (losing badly -3.5).
        b = chess.Board("rnb1kbnr/pppp1ppp/8/8/8/2q5/PP3PPP/RNQ1K2R w KQkq - 0 10")
        self.assertTrue(b.is_check())
        q_take = chess.Move.from_uci("c1c3")
        k_dodge = chess.Move.from_uci("e1f1")
        self.assertIn(q_take, b.legal_moves)
        self.assertIn(k_dodge, b.legal_moves)

        engine = hl.HumanLogicEngine()
        engine._rng.seed(19)
        engine._top1_streak = 5
        engine._recent_ep_losses = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
        hot_mod = {
            "active": True,
            "moveTempBump": 0.24,
            "mistakeToleranceBumpPawns": 0.14,
            "preferPracticalTopK": True,
            "deepTankBoostMult": 1.35,
            "dampingStrength": 0.9,
        }
        dec = engine.choose_move(
            b,
            {q_take.uci(): 2.2, k_dodge.uci(): 2.1},
            maia_ev_white=0.0,
            elo=2400,
            sf_eval_map={q_take.uci(): (0.0, None), k_dodge.uci(): (-3.5, None)},
            unified_modulation=hot_mod,
        )
        self.assertIsNotNone(dec)
        self.assertEqual(dec.move.uci(), q_take.uci())

    def test_chess_assistant_reads_personal_elo_for_unified_modulation(self):
        ca_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "chess_assistant.py",
        )
        with open(ca_path, "r", encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('personal_elo', src)
        self.assertNotIn('isinstance(ELO_PRESETS[self.elo_idx], (int, float))', src)


if __name__ == "__main__":
    unittest.main()
