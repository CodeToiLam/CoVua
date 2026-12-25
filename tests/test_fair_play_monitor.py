# -*- coding: utf-8 -*-
import unittest

import fair_play_monitor as fpm


def _make_sample(**kwargs) -> fpm.FairPlayMoveSample:
    defaults = dict(
        ply=1,
        move_number=1,
        side="player",
        san="Nf3",
        uci="g1f3",
        think_time_ms=3000.0,
        clock_secs_left=150.0,
        phase="MIDDLEGAME",
        legal_move_count=28,
        tension=0.4,
        pv_rank=2,
        cp_loss=35.0,
        ep_loss=0.04,
        pv1_gap_cp=30.0,
        is_book=False,
        is_recapture=False,
        in_check=False,
    )
    defaults.update(kwargs)
    return fpm.FairPlayMoveSample(**defaults)


class TestFairPlayMonitor(unittest.TestCase):
    def test_low_suspicion_for_organic_human_play(self):
        mon = fpm.FairPlayMonitor("human-match")
        seq = [
            (1100, 48, 2, 0.25, 18, 25, True),
            (7400, 18, 1, 0.65, 34, 60, False),
            (2300, 62, 3, 0.30, 20, 20, False),
            (12200, 35, 2, 0.78, 38, 85, False),
            (850, 5, 1, 0.20, 12, 15, True),
            (5400, 95, 4, 0.55, 31, 55, False),
            (9800, 28, 2, 0.72, 36, 90, False),
            (1900, 40, 3, 0.32, 21, 18, False),
            (14500, 14, 1, 0.85, 40, 110, False),
            (3100, 72, 4, 0.36, 24, 35, False),
            (6200, 42, 2, 0.52, 29, 45, False),
            (1300, 54, 3, 0.28, 19, 22, False),
        ]
        for i, (t, cpl, rank, ten, leg, gap, recap) in enumerate(seq):
            mon.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    think_time_ms=t,
                    cp_loss=cpl,
                    ep_loss=cpl / 1200.0,
                    pv_rank=rank,
                    tension=ten,
                    legal_move_count=leg,
                    pv1_gap_cp=gap,
                    is_recapture=recap,
                )
            )
        rep = mon.snapshot()["player"]
        self.assertEqual(rep["riskLevel"], "LOW")
        self.assertGreaterEqual(rep["humanLikenessScore"], 65)
        self.assertGreater(rep["kaladin"]["complexityCorrelation"], 0.5)

    def test_high_suspicion_for_engine_like_flat_timing(self):
        mon = fpm.FairPlayMonitor("bot-match")
        for i in range(14):
            mon.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    think_time_ms=2400 + (i % 3) * 120,
                    clock_secs_left=160 - i * 3,
                    phase="OPENING" if i < 4 else "MIDDLEGAME",
                    legal_move_count=14 if i % 2 == 0 else 38,
                    tension=0.25 if i % 2 == 0 else 0.85,
                    pv_rank=1,
                    cp_loss=4 if i % 5 == 0 else 0,
                    ep_loss=0.002,
                    pv1_gap_cp=45 if i % 2 == 0 else 130,
                )
            )
        rep = mon.snapshot()["player"]
        self.assertEqual(rep["riskLevel"], "HIGH")
        self.assertGreaterEqual(rep["suspicionScore"], 72)
        self.assertGreaterEqual(rep["irwin"]["score"], 75)
        self.assertGreaterEqual(rep["kaladin"]["score"], 55)
        codes = {fl["code"] for fl in rep["flags"]}
        self.assertIn("HIGH_TOP1_MATCH", codes)
        self.assertIn("LOW_ACPL", codes)
        self.assertIn("FLAT_TIME_USAGE", codes)

    def test_excludes_book_and_forced_moves(self):
        mon = fpm.FairPlayMonitor("book-only")
        for i in range(8):
            mon.record_move(
                _make_sample(
                    ply=i + 1,
                    move_number=(i // 2) + 1,
                    is_book=(i < 6),
                    legal_move_count=1 if i >= 6 else 28,
                    pv_rank=1,
                    cp_loss=0,
                    ep_loss=0,
                    think_time_ms=500,
                )
            )
        rep = mon.snapshot()["player"]
        self.assertEqual(rep["effectiveSamples"], 0)
        self.assertEqual(rep["riskLevel"], "INSUFFICIENT_DATA")
        self.assertEqual(rep["suspicionScore"], 0)

    def test_midgame_shift_pop_and_reset_isolation(self):
        mon = fpm.FairPlayMonitor("toggle-match")
        first_half = [
            (1800, 85, 4),
            (8900, 45, 2),
            (2200, 110, 5),
            (12400, 60, 3),
            (3100, 75, 3),
            (6800, 55, 2),
        ]
        for i, (t, cpl, rank) in enumerate(first_half):
            mon.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    think_time_ms=t,
                    cp_loss=cpl,
                    ep_loss=cpl / 900.0,
                    pv_rank=rank,
                    tension=0.55,
                )
            )
        for j in range(6):
            i = len(first_half) + j
            mon.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    think_time_ms=2600 + (j % 2) * 80,
                    cp_loss=0,
                    ep_loss=0,
                    pv_rank=1,
                    pv1_gap_cp=95,
                    tension=0.65,
                )
            )
        rep_before = mon.snapshot()["player"]
        self.assertGreaterEqual(rep_before["kaladin"]["midGameAccuracyJump"], 0.5)
        self.assertTrue(any(f["code"] == "MIDGAME_ENGINE_SHIFT" for f in rep_before["flags"]))

        popped = mon.pop_moves(2)["player"]
        self.assertEqual(popped["totalMoves"], 10)

        reset_snap = mon.reset("fresh-match-2")
        self.assertEqual(reset_snap["matchId"], "fresh-match-2")
        self.assertEqual(reset_snap["player"]["totalMoves"], 0)
        self.assertEqual(reset_snap["player"]["riskLevel"], "INSUFFICIENT_DATA")
        self.assertEqual(reset_snap["bot"]["totalMoves"], 0)

        built = fpm.build_fair_play_sample_from_analysis(
            ply=1,
            move_number=1,
            side="bot",
            san="e4",
            uci="e2e4",
            think_time_ms=1200,
            clock_secs_left=178,
            phase="OPENING",
            legal_move_count=20,
            tension=0.1,
            in_check=False,
            is_book=False,
            is_recapture=False,
            candidates=[
                {"uci": "e2e4", "myEval": 0.4},
                {"uci": "d2d4", "myEval": -0.5},
            ],
            cp_loss_pawns=0.0,
            ep_loss=0.0,
        )
        self.assertEqual(built.pv_rank, 1)
        self.assertEqual(built.pv1_gap_cp, 90.0)


if __name__ == "__main__":
    unittest.main()
