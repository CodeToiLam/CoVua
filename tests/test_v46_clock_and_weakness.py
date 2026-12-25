# -*- coding: utf-8 -*-
import ast
import math
import os
import sqlite3
import tempfile
import unittest

try:
    import chess  # type: ignore
except ModuleNotFoundError:
    chess = None

import shiro_facets_plan as sfp
import shiro_nim_client as snc

try:
    import human_logic as hl
except ModuleNotFoundError:
    class _HumanLogicFallback:
        pass

    _hl_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "human_logic.py")
    with open(_hl_path, "r", encoding="utf-8") as _f:
        _tree = ast.parse(_f.read(), filename="human_logic.py")
    _keep = {
        "_clamp",
        "EXPLOIT_BIAS_MAX_CAP",
        "WEAKNESS_MOTIFS",
        "THINK_CLOCK_DEFAULT_REMAINING_MS", "THINK_CLOCK_DEFAULT_INCREMENT_MS",
        "THINK_CLOCK_SNAP_MIN_MS", "THINK_CLOCK_SNAP_MAX_MS",
        "THINK_CLOCK_RECAPTURE_PROB_MIN", "THINK_CLOCK_RECAPTURE_PLY_MIN",
        "THINK_CLOCK_FIRST_MOVE_MIN_MS", "THINK_CLOCK_FIRST_MOVE_MAX_MS",
        "THINK_CLOCK_OPENING_MIN_MS", "THINK_CLOCK_OPENING_MAX_MS",
        "THINK_CLOCK_OPENING_PLY_MAX", "THINK_CLOCK_NORMAL_MIN_MS",
        "THINK_CLOCK_NORMAL_MAX_MS", "THINK_CLOCK_DEEP_TANK_MIN_MS",
        "THINK_CLOCK_DEEP_TANK_MAX_MS", "THINK_CLOCK_NORMAL_CLOCK_MIN_MS",
        "THINK_CLOCK_DEEP_TANK_ENTROPY_MIN",
        "THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP", "THINK_CLOCK_DEEP_TANK_MULT_MIN",
        "THINK_CLOCK_DEEP_TANK_MULT_MAX", "THINK_CLOCK_BASE_MIN_MS",
        "THINK_CLOCK_BASE_MAX_MS", "THINK_CLOCK_BASE_DIVISOR",
        "THINK_CLOCK_INC_WEIGHT", "THINK_CLOCK_TIME_SCRAMBLE_MS",
        "THINK_CLOCK_TIME_SCRAMBLE_CAP_MS", "THINK_CLOCK_TIME_SCRAMBLE_FRAC",
        "THINK_CLOCK_SAFETY_RESERVE_MS",
        "THINK_CLOCK_IDLE_CHATTER_MIN_MS", "THINK_CLOCK_DAYDREAM_PROB",
        "THINK_CLOCK_DAYDREAM_MIN_MS", "THINK_CLOCK_DAYDREAM_MAX_MS",
        "THINK_CLOCK_YANDERE_MULT", "THINK_CLOCK_TRICKSTER_TRAP_MULT",
        "THINK_CLOCK_COLD_PRODIGY_MULT", "THINK_CLOCK_COLD_PRODIGY_SIGMA",
        "THINK_CLOCK_DEFAULT_SIGMA", "THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN",
        "THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX", "THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX",
        "THINK_CLOCK_KALADIN_FLAT_THRESHOLD", "THINK_CLOCK_KALADIN_CLUSTER_THRESHOLD",
        "THINK_CLOCK_KALADIN_SIGMA_BOOST_MAX", "THINK_CLOCK_KALADIN_JITTER_MS_MAX",
        "_u32", "_imul32", "normalize_fen_for_seed", "compute_clock_bucket",
        "hash_seed_uint32", "mulberry32", "box_muller_normal",
        "compute_normalized_entropy", "compute_human_think_clock_v46",
        "should_capture_weakness_puzzle", "compute_weakness_exploit_bias_v46",
    }
    _body = []
    for _node in _tree.body:
        if isinstance(_node, ast.FunctionDef) and _node.name in _keep:
            _body.append(_node)
        elif isinstance(_node, ast.Assign):
            if any(isinstance(_t, ast.Name) and _t.id in _keep for _t in _node.targets):
                _body.append(_node)
        elif isinstance(_node, ast.AnnAssign) and isinstance(_node.target, ast.Name) and _node.target.id in _keep:
            _body.append(_node)
    _ns = {"math": math}
    exec(compile(ast.Module(body=_body, type_ignores=[]), "human_logic.py", "exec"), _ns)
    hl = _HumanLogicFallback()
    for _k, _v in _ns.items():
        if not _k.startswith("__"):
            setattr(hl, _k, _v)


class TestV46HumanThinkClock(unittest.TestCase):
    def test_prng_determinism_and_box_muller(self):
        s1 = hl.hash_seed_uint32("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1", 1, 600000)
        s2 = hl.hash_seed_uint32("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 99 42", 1, 600400)
        self.assertEqual(s1, s2, "Seed must normalize FEN 4-fields and 1s clock bucket")
        r1 = hl.mulberry32(s1)
        r2 = hl.mulberry32(s2)
        seq1 = [r1() for _ in range(5)]
        seq2 = [r2() for _ in range(5)]
        self.assertEqual(seq1, seq2)
        for v in seq1:
            self.assertGreaterEqual(v, 0.0)
            self.assertLess(v, 1.0)
        z = hl.box_muller_normal(seq1[0], seq1[1])
        self.assertTrue(abs(z) < 10.0)

    def test_snap_move_and_deep_tank(self):
        fen = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        opening = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=5,
            remaining_ms=300000,
            in_gambit_book=True,
            phase="opening",
        )
        self.assertEqual(opening["mode"], "LOG_NORMAL")
        self.assertGreaterEqual(opening["think_time_ms"], 1200)
        self.assertLessEqual(opening["think_time_ms"], 3200)

        recap = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=6,
            remaining_ms=300000,
            is_obvious_recapture=True,
            top1_prob=0.88,
            phase="middlegame",
        )
        self.assertEqual(recap["mode"], "SNAP_MOVE")
        self.assertGreaterEqual(recap["think_time_ms"], 450)
        self.assertLessEqual(recap["think_time_ms"], 950)

    def test_kaladin_closed_loop_calibration_and_scramble_guard(self):
        fen = "r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7"
        base = hl.compute_human_think_clock_v46(
            fen=fen, ply=18, remaining_ms=140000, increment_ms=2000, phase="middlegame", facet="TRICKSTER"
        )
        cal1 = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=18,
            remaining_ms=140000,
            increment_ms=2000,
            phase="middlegame",
            facet="TRICKSTER",
            kaladin_flat_timing_score=0.85,
            kaladin_cadence_cluster_ratio=0.80,
        )
        cal2 = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=18,
            remaining_ms=140000,
            increment_ms=2000,
            phase="middlegame",
            facet="TRICKSTER",
            kaladin_flat_timing_score=0.85,
            kaladin_cadence_cluster_ratio=0.80,
        )
        self.assertFalse(base["kaladin_calibrated"])
        self.assertEqual(base["kaladin_jitter_ms"], 0)
        self.assertTrue(cal1["kaladin_calibrated"])
        self.assertEqual(cal1["think_time_ms"], cal2["think_time_ms"])
        self.assertEqual(cal1["kaladin_jitter_ms"], cal2["kaladin_jitter_ms"])
        self.assertNotEqual(cal1["think_time_ms"], base["think_time_ms"])

        scramble = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=24,
            remaining_ms=11000,
            increment_ms=0,
            phase="middlegame",
            facet="YANDERE_BERSERK",
            kaladin_flat_timing_score=0.95,
            kaladin_cadence_cluster_ratio=0.95,
        )
        self.assertEqual(scramble["mode"], "TIME_SCRAMBLE")
        self.assertFalse(scramble["kaladin_calibrated"])
        self.assertEqual(scramble["kaladin_jitter_ms"], 0)
        self.assertLessEqual(scramble["think_time_ms"], 900)

        forced = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=10,
            remaining_ms=300000,
            legal_move_count=1,
            phase="middlegame",
        )
        self.assertEqual(forced["mode"], "SNAP_MOVE")

        untimed = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=18,
            remaining_ms=None,
            phase="middlegame",
        )
        self.assertFalse(untimed["time_scramble"])
        self.assertGreaterEqual(untimed["think_time_ms"], 2500)
        self.assertLessEqual(untimed["think_time_ms"], 6500)

        tank = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=22,
            remaining_ms=300000,
            maia_probs_top5=[0.24, 0.22, 0.20, 0.18, 0.16],
            multipv_evals_cp=[40, 22, 18, 10, 5],
            phase="middlegame",
        )
        self.assertEqual(tank["mode"], "CRITICAL_DEEP_TANK")
        self.assertGreater(tank["entropy"], 0.72)
        self.assertGreaterEqual(tank["think_time_ms"], 7000)
        self.assertLessEqual(tank["think_time_ms"], 14000)

    def test_50_move_3plus2_distribution(self):
        times = []
        rem = 180000
        for ply in range(1, 51):
            phase = "opening" if ply <= 14 else ("middlegame" if ply <= 38 else "endgame")
            is_tank = (ply % 9 == 0) and (phase == "middlegame")
            is_recap = ply in (12, 24)
            res = hl.compute_human_think_clock_v46(
                fen=f"r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - {ply} {(ply + 1) // 2}",
                ply=ply,
                remaining_ms=rem,
                increment_ms=2000,
                in_gambit_book=(ply <= 10),
                is_obvious_recapture=is_recap,
                top1_prob=0.88 if is_recap else 0.42,
                maia_probs_top5=[0.24, 0.22, 0.20, 0.18, 0.16] if is_tank else [0.45, 0.25, 0.15, 0.10, 0.05],
                eval_gap_cp=18 if is_tank else 65,
                phase=phase,
                facet="TRICKSTER",
            )
            times.append(res["think_time_ms"])
            rem = max(65000, rem - min(res["think_time_ms"], 3500) + 2000)
        ge_1800 = sum(1 for t in times if t >= 1800)
        self.assertGreaterEqual(ge_1800, 38, f"Expected >=38/50 moves >=1800ms, got {ge_1800}")

    def test_time_scramble_and_lichess_guards(self):
        fen = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
        for rem in (14000, 9000, 3000, 1200):
            res = hl.compute_human_think_clock_v46(
                fen=fen,
                ply=30,
                remaining_ms=rem,
                phase="middlegame",
            )
            self.assertTrue(res["time_scramble"])
            self.assertEqual(res["mode"], "TIME_SCRAMBLE")
            self.assertLessEqual(res["think_time_ms"], min(900, int(rem * 0.08 + 1)))
            self.assertGreaterEqual(res["accuracy_penalty_pct"], 8.0)
            self.assertLessEqual(res["accuracy_penalty_pct"], 18.0)
            self.assertGreater(res["maia_temp_bump"], 0.0)

        first = hl.compute_human_think_clock_v46(
            fen=fen,
            ply=1,
            remaining_ms=600000,
            maia_probs_top5=[0.22, 0.21, 0.20, 0.19, 0.18],
            eval_gap_cp=10,
            phase="middlegame",
        )
        self.assertGreaterEqual(first["think_time_ms"], 900)
        self.assertLessEqual(first["think_time_ms"], 1700)

    def test_soul_facet_multipliers(self):
        fen = "r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7"
        yandere = hl.compute_human_think_clock_v46(
            fen=fen, ply=14, remaining_ms=300000, facet="YANDERE_BERSERK", tilt=8.0, phase="middlegame"
        )
        prodigy = hl.compute_human_think_clock_v46(
            fen=fen, ply=14, remaining_ms=300000, facet="COLD_PRODIGY", phase="middlegame"
        )
        trickster_sac = hl.compute_human_think_clock_v46(
            fen=fen, ply=14, remaining_ms=300000, facet="TRICKSTER", is_trap_sacrifice=True, phase="middlegame"
        )
        self.assertAlmostEqual(yandere["soul_mult"], 0.65, places=6)
        self.assertAlmostEqual(prodigy["soul_mult"], 1.15, places=6)
        self.assertAlmostEqual(trickster_sac["soul_mult"], 0.75, places=6)
        self.assertLess(yandere["think_time_ms"], prodigy["think_time_ms"])


class TestV46WeaknessAndGrudgePuzzlesV5(unittest.TestCase):
    @unittest.skipIf(chess is None, "python-chess not installed in container")
    def test_six_motif_classifier(self):
        # 1) TIME_SCRAMBLE_BLUNDER
        b = chess.Board()
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b, chess.Move.from_uci("e2e4"), 250, player_clock_ms=10000),
            "TIME_SCRAMBLE_BLUNDER",
        )
        # 2) BACK_RANK_WEAKNESS
        b_br = chess.Board("6k1/5ppp/8/8/8/8/5PPP/r3R1K1 b - - 0 1")
        # White back rank weakness when playing a non-luft move allowing Re8#
        b_br_w = chess.Board("4r1k1/5ppp/8/8/8/8/5PPP/4R1K1 w - - 0 1")
        # Dummy position where Black rook gives mate on back rank
        b_br_mate = chess.Board("6k1/5ppp/8/8/8/8/5PPP/3r2K1 w - - 0 1")
        b_br_setup = chess.Board("3r2k1/5ppp/8/8/8/1B6/5PPP/6K1 w - - 0 1")
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b_br_setup, chess.Move.from_uci("b3c4"), 900, player_clock_ms=60000),
            "BACK_RANK_WEAKNESS",
        )
        self.assertIsNotNone(b_br)
        self.assertIsNotNone(b_br_w)
        self.assertIsNotNone(b_br_mate)

        # 3) GREEDY_PAWN_GRAB in opening
        b_grab = chess.Board("rnbqkbnr/ppp2ppp/8/3pp3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3")
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b_grab, chess.Move.from_uci("f3e5"), 260, player_clock_ms=60000),
            "GREEDY_PAWN_GRAB",
        )

        # 4) MISSED_FORK_OR_PIN (allows legal Nf2 royal fork of Kd1 and Qh1)
        b_fork = chess.Board("6k1/8/8/8/6n1/8/P7/3K3Q w - - 0 1")
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b_fork, chess.Move.from_uci("a2a3"), 900, player_clock_ms=60000),
            "MISSED_FORK_OR_PIN",
        )

        # 5) KING_SAFETY_COLLAPSE (uncastled after move 12 with open center)
        b_ks = chess.Board("rnbq1rk1/pp3ppp/2p2n2/8/2B5/5N2/PPP2PPP/RNBQK2R w KQ - 0 13")
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b_ks, chess.Move.from_uci("b1c3"), 300, player_clock_ms=60000),
            "KING_SAFETY_COLLAPSE",
        )

        # 6) HUNG_PIECE
        b_hung = chess.Board("6k1/8/8/8/3q4/8/4N3/4K3 w - - 0 1")
        self.assertEqual(
            hl.TacticalMotifClassifier.classify(b_hung, chess.Move.from_uci("e2d4"), 320, player_clock_ms=60000),
            "GREEDY_PAWN_GRAB" if False else "HUNG_PIECE",
        )

    def test_sqlite_v4_to_v5_migration_ebbinghaus_and_lru(self):
        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "memory.db")
            conn = sqlite3.connect(db_path)
            sfp.ensure_relational_schema_v4(conn.cursor())
            conn.execute("PRAGMA user_version = 4;")
            conn.execute(
                "INSERT INTO player_relationships (opponent_id, games_played, wins, affinity, respect) VALUES ('local_player', 7, 3, 12.0, 40.0)"
            )
            conn.commit()

            # Migrate to v5
            sfp.ensure_relational_schema_v5(conn.cursor())
            conn.execute("PRAGMA user_version = 5;")
            conn.commit()

            ver = conn.execute("PRAGMA user_version;").fetchone()[0]
            self.assertEqual(ver, 5)
            rel = sfp.db_get_relationship(conn, "local_player")
            self.assertEqual(rel["games_played"], 7)
            self.assertEqual(rel["wins"], 3)

            # Record 125 puzzles -> verify LRU cap at 120
            for i in range(125):
                sfp.db_record_weakness_puzzle(
                    conn,
                    player_id="local_player",
                    fen_before=f"8/8/8/8/8/8/4K3/4k3 w - - 0 {i+1}",
                    player_blunder_uci="e2d2",
                    best_solution_pv="e2e3",
                    motif_tag="HUNG_PIECE" if i % 2 == 0 else "BACK_RANK_WEAKNESS",
                    eval_drop_cp=200 + i,
                    now_ts=1000 + i,
                )
            cnt = conn.execute("SELECT COUNT(*) FROM weakness_puzzles").fetchone()[0]
            self.assertEqual(cnt, 120)

            prof = sfp.db_get_weakness_profile(conn, "local_player")
            self.assertEqual(prof["HUNG_PIECE"] + prof["BACK_RANK_WEAKNESS"], 125)

            # Ebbinghaus schedule progression & reset
            due = sfp.db_list_due_weakness_puzzles(conn, "local_player", now_ts=2000, limit=1)
            self.assertEqual(len(due), 1)
            pid = due[0]["id"]
            g1 = sfp.db_grade_weakness_puzzle(conn, pid, True, now_ts=2000)
            self.assertEqual(g1["ebbinghaus_stage"], 1)
            self.assertEqual(g1["next_due_ts"], 2000 + 1 * 86400)
            g2 = sfp.db_grade_weakness_puzzle(conn, pid, True, now_ts=2000)
            self.assertEqual(g2["ebbinghaus_stage"], 2)
            self.assertEqual(g2["next_due_ts"], 2000 + 3 * 86400)
            g3 = sfp.db_grade_weakness_puzzle(conn, pid, True, now_ts=2000)
            self.assertEqual(g3["ebbinghaus_stage"], 3)
            self.assertEqual(g3["next_due_ts"], 2000 + 7 * 86400)
            g4 = sfp.db_grade_weakness_puzzle(conn, pid, True, now_ts=2000)
            self.assertEqual(g4["ebbinghaus_stage"], 4)
            self.assertEqual(g4["next_due_ts"], 2000 + 14 * 86400)
            g_fail = sfp.db_grade_weakness_puzzle(conn, pid, False, now_ts=3000, lang="vi")
            self.assertEqual(g_fail["ebbinghaus_stage"], 0)
            self.assertGreaterEqual(len(g_fail["roast"].strip()), 8)
            self.assertFalse(any(ch in g_fail["roast"] for ch in ("♡", "☆", "ㅠㅠ")))
            conn.close()

    def test_weakness_prompt_injection_and_exploit_bias(self):
        payload_vi = snc.build_shiro_payload(
            mood_label="ngọt ngào",
            tilt=2.0,
            confidence=6.0,
            fatigue=1.0,
            weakness_motif_tag="BACK_RANK_WEAKNESS",
            best_fix_move="h3",
            chat_language="vi",
        )
        self.assertIn("BACK_RANK_WEAKNESS", payload_vi["messages"][-1]["content"])
        self.assertIn("h3", payload_vi["messages"][-1]["content"])

        payload_en = snc.build_shiro_payload(
            mood_label="calm",
            tilt=1.0,
            confidence=6.0,
            fatigue=1.0,
            weakness_motif_tag="HUNG_PIECE",
            best_fix_move="Nf3",
            chat_language="en",
        )
        self.assertIn("WEAK:HUNG_PIECE|FIX:Nf3", payload_en["messages"][-1]["content"])

        bonus, matched = hl.compute_weakness_exploit_bias_v46(
            {"BACK_RANK_WEAKNESS": 4, "HUNG_PIECE": 1},
            ["BACK_RANK_WEAKNESS"],
            20.0,
        )
        self.assertGreater(bonus, 0.0)
        self.assertLessEqual(bonus, hl.EXPLOIT_BIAS_MAX_CAP)
        self.assertEqual(matched, "BACK_RANK_WEAKNESS")

        zero_b, zero_m = hl.compute_weakness_exploit_bias_v46(
            {"BACK_RANK_WEAKNESS": 4},
            ["BACK_RANK_WEAKNESS"],
            80.0,
        )
        self.assertEqual(zero_b, 0.0)
        self.assertEqual(zero_m, "")


if __name__ == "__main__":
    unittest.main()
