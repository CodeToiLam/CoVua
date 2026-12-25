# -*- coding: utf-8 -*-
import ast
import math
import os
import unittest

import re
try:
    import human_logic as hl
except ModuleNotFoundError:
    class _HumanLogicFallback:
        pass

    _hl_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "human_logic.py")
    with open(_hl_path, "r", encoding="utf-8") as _f:
        _tree = ast.parse(_f.read(), filename="human_logic.py")
    _keep = {
        "_clamp", "_u32", "_imul32", "mulberry32", "box_muller_normal",
        "MAIA_CALIB_VERSION", "MAIA_MIN_HISTORY_PLIES", "MAIA_MIN_MULTIPV",
        "MAIA_BASE_TEMP", "MAIA_COMPLEX_TEMP_MIN", "MAIA_COMPLEX_TEMP_MAX",
        "MAIA_TOP_P", "WP_CP_SCALE", "WP_NATURAL_MISTAKE_MIN", "WP_NATURAL_MISTAKE_MAX",
        "WP_HARD_VETO_LOSS", "WP_HARD_VETO_MAIA_PROB", "WP_NATURAL_MAIA_PROB",
        "HORIZON_BLIND_EVAL_GAP_CP", "HORIZON_BLIND_MAIA_P1_MAX",
        "GAME_FORM_ELO_STD", "GAME_FORM_ELO_MIN", "GAME_FORM_ELO_MAX",
        "_fnv1a_uint32", "cp_to_win_prob", "compute_wp_loss",
        "compute_effective_maia_elo", "_is_valid_uci_move_token", "build_uci_history_position_cmd",
        "create_game_session_profile", "compute_calibrated_maia_temp",
        "evaluate_stockfish_veto_v48", "should_apply_horizon_blindness",
        "select_calibrated_move_v48", "run_human_likeness_benchmark_v48",
    }
    _body = []
    for _node in _tree.body:
        if isinstance(_node, ast.FunctionDef) and _node.name in _keep:
            _body.append(_node)
        elif isinstance(_node, ast.Assign):
            if any(isinstance(t, ast.Name) and t.id in _keep for t in _node.targets):
                _body.append(_node)
    _ns = {"math": math, "re": re}
    exec(compile(ast.Module(body=_body, type_ignores=[]), "human_logic.py", "exec"), _ns)
    hl = _HumanLogicFallback()
    for _k, _v in _ns.items():
        if _k not in ("math", "re"):
            setattr(hl, _k, _v)


class TestHumanLikenessDistributionV48(unittest.TestCase):
    def test_20_game_distribution_bands(self):
        bench = hl.run_human_likeness_benchmark_v48(num_games=20, target_elo=2000, moves_per_game=20)
        self.assertEqual(bench["version"], "4.8.0")
        self.assertEqual(bench["num_games"], 20)
        self.assertTrue(33.0 <= bench["top1_pct"] <= 43.0, f"top1_pct={bench['top1_pct']:.2f}")
        self.assertTrue(50.0 <= bench["top2_pct"] <= 61.0, f"top2_pct={bench['top2_pct']:.2f}")
        self.assertTrue(62.0 <= bench["top3_pct"] <= 71.0, f"top3_pct={bench['top3_pct']:.2f}")
        self.assertTrue(0.35 <= bench["avg_acpl_pawns"] <= 0.42, f"acpl={bench['avg_acpl_pawns']:.4f}")
        self.assertTrue(6.0 <= bench["consistency_std"] <= 9.5, f"std={bench['consistency_std']:.3f}")

    def test_uci_history_position_command(self):
        moves = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "a7a6", "b5a4", "g8f6"]
        cmd = hl.build_uci_history_position_cmd("startpos", moves)
        self.assertTrue(cmd.startswith("position startpos moves "))
        self.assertEqual(len(cmd.split("moves ", 1)[1].split()), 8)
        injected = hl.build_uci_history_position_cmd("8/8/4k3/8/8/4K3/4P3/8 w - - 0 1\nquit", ["e3d4", "go infinite", "e6d6"])
        self.assertNotIn("\n", injected)
        self.assertEqual(injected, "position fen 8/8/4k3/8/8/4K3/4P3/8 w - - 0 1 quit moves e3d4 e6d6")
        self.assertEqual(
            hl.build_uci_history_position_cmd("8/8/4k3/8/8/4K3/4P3/8 w - - 0 1", []),
            "position fen 8/8/4k3/8/8/4K3/4P3/8 w - - 0 1",
        )

    def test_effective_maia_elo_blitz_calibration(self):
        self.assertGreater(hl.compute_effective_maia_elo(1800, 0), 1950)
        self.assertGreater(hl.compute_effective_maia_elo(2000, 0), 2150)
        self.assertLessEqual(hl.compute_effective_maia_elo(2600, 160), 2600)

    def test_wp_loss_veto_and_natural_inaccuracy(self):
        natural = hl.evaluate_stockfish_veto_v48(0, -120, 0.14, is_time_scramble=False)
        self.assertEqual(natural["decision"], "ALLOW_NATURAL")
        self.assertFalse(natural["vetoed"])

        gross_hang = hl.evaluate_stockfish_veto_v48(0, -600, 0.01, is_time_scramble=False)
        self.assertEqual(gross_hang["decision"], "HARD_VETO")
        self.assertTrue(gross_hang["vetoed"])

        scramble_hang = hl.evaluate_stockfish_veto_v48(0, -600, 0.01, is_time_scramble=True)
        self.assertFalse(scramble_hang["vetoed"])

        # Losing 120cp when up +550cp is negligible wp_loss
        winning_slip = hl.compute_wp_loss(550, 430)
        self.assertLess(winning_slip, 0.06)

        # Winning-position guards: block stalemate, 3-fold, 50-move, mate-in-2
        self.assertTrue(hl.evaluate_stockfish_veto_v48(650, 0, 0.35, False, causes_stalemate=True)["vetoed"])
        self.assertTrue(hl.evaluate_stockfish_veto_v48(500, 0, 0.35, False, causes_threefold=True)["vetoed"])
        self.assertTrue(hl.evaluate_stockfish_veto_v48(480, 0, 0.35, False, causes_fifty_move=True)["vetoed"])
        self.assertTrue(hl.evaluate_stockfish_veto_v48(420, -900, 0.35, False, allows_mate_in_2=True)["vetoed"])

        # Elementary endgame temp taper (<=7 pieces, |eval|>=400cp -> 0.30..0.35)
        t_eg = hl.compute_calibrated_maia_temp(
            target_elo=2000, normalized_entropy=0.4, secs_left=120, total_secs=180, my_cp=620, total_pieces=5
        )
        self.assertTrue(0.30 <= t_eg <= 0.35, f"t_eg={t_eg}")

    def test_horizon_blindness_trigger(self):
        miss = hl.should_apply_horizon_blindness(180, 0, 0.08, 2000, 0.10)
        self.assertTrue(miss["triggered"])
        obvious = hl.should_apply_horizon_blindness(180, 0, 0.25, 2000, 0.10)
        self.assertFalse(obvious["triggered"])


if __name__ == "__main__":
    unittest.main()
