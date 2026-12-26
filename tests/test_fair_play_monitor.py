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
        self.assertTrue(built.has_timing_snapshot)

    def test_synergy_cross_interaction_and_unified_self_modulation(self):
        import human_logic as hl

        mon = fpm.FairPlayMonitor("synergy-test")
        # Honest fast recaptures, low-complexity opening, book & mate-in-1 -> synergy MUST stay 0
        for s in (
            _make_sample(ply=1, move_number=1, side="player", san="Nxd4", think_time_ms=420, tension=0.25, legal_move_count=22, pv_rank=1, cp_loss=0, ep_loss=0, pv1_gap_cp=120, is_recapture=True),
            _make_sample(ply=3, move_number=2, side="player", san="Nf3", phase="OPENING", think_time_ms=650, tension=0.12, legal_move_count=16, pv_rank=1, cp_loss=0, ep_loss=0, pv1_gap_cp=10),
            _make_sample(ply=5, move_number=3, side="player", san="e4", phase="OPENING", think_time_ms=500, tension=0.15, legal_move_count=20, pv_rank=1, cp_loss=0, ep_loss=0, pv1_gap_cp=90, is_book=True),
            _make_sample(ply=7, move_number=4, side="player", san="Qh7#", think_time_ms=380, tension=0.9, legal_move_count=28, pv_rank=1, cp_loss=0, ep_loss=0, pv1_gap_cp=999, in_check=True, is_mate_in_1=True),
        ):
            mon.record_move(fpm.build_move_feature_snapshot(s, explicit_has_timing=True))
        # Suspicious fast unique Top-1 critical snipes
        for i in range(6):
            mon.record_move(
                fpm.build_move_feature_snapshot(
                    _make_sample(
                        ply=i * 2 + 2,
                        move_number=i + 1,
                        side="bot",
                        san="Bxf7+",
                        uci="c4f7",
                        think_time_ms=520 + (i % 2) * 80,
                        clock_secs_left=150 - i * 2,
                        phase="MIDDLEGAME",
                        legal_move_count=36,
                        tension=0.88,
                        pv_rank=1,
                        cp_loss=0,
                        ep_loss=0,
                        pv1_gap_cp=165,
                    ),
                    explicit_has_timing=True,
                )
            )
        snap = mon.snapshot()
        self.assertEqual(snap["player"]["irwinKaladinSynergyScore"], 0)
        self.assertFalse(snap["player"]["synergyTriggered"])
        self.assertGreaterEqual(snap["bot"]["irwinKaladinSynergyScore"], 40)
        self.assertTrue(snap["bot"]["synergyTriggered"])
        self.assertTrue(any(f["code"] == "CRITICAL_SPEED_SYNERGY" for f in snap["bot"]["flags"]))

        hot_rep = {
            "effectiveSamples": 14,
            "suspicionScore": 86,
            "irwin": {"score": 84},
            "kaladin": {"score": 72, "flatTimingScore": 0.82, "cadenceClusterRatio": 0.78},
            "irwinKaladinSynergyScore": 76,
        }
        warm = hl.compute_unified_self_modulation({**hot_rep, "effectiveSamples": 4}, 2000, 120, tension=0.8)
        self.assertFalse(warm["active"])
        self.assertEqual(warm["reason"], "warmup")

        scr = hl.compute_unified_self_modulation(hot_rep, 2000, 12, tension=0.8)
        self.assertFalse(scr["active"])
        self.assertEqual(scr["reason"], "time_scramble")
        self.assertEqual(scr["moveTempBump"], 0.0)
        self.assertEqual(scr["deepTankBoostMult"], 1.0)

        forced = hl.compute_unified_self_modulation(hot_rep, 2000, 120, is_forced_recapture=True, tension=0.8)
        self.assertFalse(forced["active"])
        self.assertEqual(forced["reason"], "forced_or_mate")

        hot = hl.compute_unified_self_modulation(hot_rep, 2000, 120, tension=0.75)
        self.assertTrue(hot["active"])
        self.assertTrue(hot["preferPracticalTopK"])
        self.assertTrue(hot["forceHesitationEmote"])
        self.assertTrue(0.0 < hot["moveTempBump"] <= 0.24)
        self.assertTrue(0.0 < hot["mistakeToleranceBumpPawns"] <= 0.14)
        self.assertTrue(1.0 < hot["deepTankBoostMult"] <= 1.38)

        # Clock boost deepens critical deep-tank latency without exceeding caps
        fen = "r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7"
        base_clk = hl.compute_human_think_clock_v46(
            fen=fen, ply=18, remaining_ms=140000, increment_ms=2000, phase="middlegame",
            maia_probs_top5=[0.3, 0.25, 0.2, 0.15, 0.1], deep_tank_boost_mult=1.0,
        )
        boost_clk = hl.compute_human_think_clock_v46(
            fen=fen, ply=18, remaining_ms=140000, increment_ms=2000, phase="middlegame",
            maia_probs_top5=[0.3, 0.25, 0.2, 0.15, 0.1], deep_tank_boost_mult=hot["deepTankBoostMult"],
        )
        self.assertGreaterEqual(boost_clk["think_time_ms"], base_clk["think_time_ms"])

    def test_explicit_is_critical_and_is_forced_overrides(self):
        # 1. Explicit is_critical=False overrides high tension/gap; is_critical=True overrides quiet position
        mon_crit = fpm.FairPlayMonitor("crit-override")
        for i in range(6):
            # High-tension moves where Top-1 is missed (pv_rank=3), BUT explicitly marked non-critical
            mon_crit.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    tension=0.90,
                    pv1_gap_cp=150.0,
                    pv_rank=3,
                    cp_loss=60.0,
                    ep_loss=0.06,
                    is_critical=False,
                )
            )
        for j in range(2):
            # Quiet moves where Top-1 is matched, explicitly marked critical
            i = 6 + j
            mon_crit.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    tension=0.10,
                    pv1_gap_cp=5.0,
                    pv_rank=1,
                    cp_loss=0.0,
                    ep_loss=0.0,
                    is_critical=True,
                )
            )
        rep_crit = mon_crit.snapshot()["player"]
        self.assertAlmostEqual(rep_crit["irwin"]["criticalTop1Rate"], 1.0, places=4)

        # 2. Explicit is_forced=True excludes even with many legal moves; is_forced=False includes even with 1 legal move
        mon_forced = fpm.FairPlayMonitor("forced-override")
        mon_forced.record_move(_make_sample(ply=1, move_number=1, legal_move_count=30, is_forced=True))
        mon_forced.record_move(_make_sample(ply=3, move_number=2, legal_move_count=1, is_forced=False))
        rep_forced = mon_forced.snapshot()["player"]
        self.assertEqual(rep_forced["totalMoves"], 2)
        self.assertEqual(rep_forced["effectiveSamples"], 1)

    def test_baseline_store_atomic_persistence_and_anomaly(self):
        import os
        import tempfile
        import fair_play_baseline as fpb

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, fpb.BASELINE_FILENAME)
            store = fpb.FairPlayBaselineStore(path)
            for idx in range(4):
                snap = {
                    "matchId": f"hist-{idx}",
                    "player": {
                        "effectiveSamples": 16,
                        "irwin": {"top1Rate": 0.42 + idx * 0.01, "acplCp": 38.0 + idx * 2.0},
                        "kaladin": {"timeCv": 0.62, "flatTimingScore": 0.15},
                        "suspicionScore": 18,
                    },
                }
                store.record_match_report(snap)
            self.assertTrue(os.path.isfile(path))
            # Duplicate matchId ignored
            store.record_match_report({
                "matchId": "hist-0",
                "player": {
                    "effectiveSamples": 16,
                    "irwin": {"top1Rate": 0.99, "acplCp": 1.0},
                    "kaladin": {"timeCv": 0.1, "flatTimingScore": 0.9},
                    "suspicionScore": 95,
                },
            })
            # Out-of-sample spike flagged
            spike = store.compare_report(
                "player",
                {"irwin": {"top1Rate": 0.90, "acplCp": 8.0}},
            )
            self.assertTrue(spike["ready"])
            self.assertEqual(spike["games"], 4)
            self.assertTrue(spike["anomaly"])
            self.assertIn("VƯỢT BASELINE", spike["summary"])

            # Normal game not flagged
            normal = store.compare_report(
                "player",
                {"irwin": {"top1Rate": 0.44, "acplCp": 40.0}},
            )
            self.assertTrue(normal["ready"])
            self.assertFalse(normal["anomaly"])

    def test_calibrate_fair_play_script_self_test_auc(self):
        import importlib.util
        import os

        script_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "scripts",
            "calibrate_fair_play.py",
        )
        spec = importlib.util.spec_from_file_location("calibrate_fair_play", script_path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        rows = mod.make_synthetic_dataset(120, seed=42)
        bias, w = mod.fit_l2_logistic(rows)
        metrics = mod.evaluate_predictions(rows, bias, w)
        self.assertGreater(metrics["auc"], 0.90)
        self.assertLess(metrics["brier"], 0.15)

    def test_is_top1_does_not_inflate_when_pv_rank_known(self):
        # Clipped/equal positions may have cp_loss=0 while NOT being exact PV1 (pv_rank=2)
        mon = fpm.FairPlayMonitor("no-top1-inflation")
        for i in range(6):
            mon.record_move(
                _make_sample(ply=i * 2 + 1, move_number=i + 1, pv_rank=2, cp_loss=0.0, ep_loss=0.0)
            )
        rep = mon.snapshot()["player"]
        self.assertEqual(rep["irwin"]["top1Rate"], 0.0)
        # When pv_rank is None (outside MultiPV), cp_loss <= 3.0 fallback still counts as Top-1
        mon_fb = fpm.FairPlayMonitor("top1-fallback")
        mon_fb.record_move(
            _make_sample(ply=1, move_number=1, pv_rank=None, cp_loss=0.0, ep_loss=0.0)
        )
        self.assertEqual(mon_fb.snapshot()["player"]["irwin"]["top1Rate"], 1.0)

    def test_calibrated_monitor_on_chess_fraud_dataset(self):
        import collections
        import os

        pq_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "fair_play",
            "chess_fraud_full.parquet",
        )
        cache_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "data",
            "fair_play",
            "chess_fraud_multipv_cache.parquet",
        )
        if not os.path.isfile(pq_path):
            self.skipTest("chess_fraud_full.parquet not present")
        import pyarrow.parquet as pq

        cache_map = {}
        if os.path.isfile(cache_path):
            for cr in pq.read_table(cache_path).to_pylist():
                cache_map[str(cr["position_before"])] = cr

        rows = pq.read_table(pq_path).to_pylist()
        games = collections.defaultdict(list)
        for r in rows:
            games[r["game_id"]].append(r)

        def _eval_auc(use_cache: bool) -> float:
            pos, neg = [], []
            for gid, grows in games.items():
                grows.sort(key=lambda x: x["half_move"])
                used = [r for r in grows if r["is_used"]]
                if len(used) < 6:
                    continue
                y = 1 if any(r["is_cheating_player_game"] for r in grows) else 0
                mon = fpm.FairPlayMonitor(gid)
                for r in used:
                    mv_uci = str(r["move_player"] or "").lower()
                    cpl = float(r["centipawn_loss"] or 0.0)
                    cached = cache_map.get(str(r["position_before"])) if use_cache else None
                    if cached is not None:
                        if mv_uci == str(cached.get("pv1_uci") or "").lower():
                            pv_rank = 1
                        elif mv_uci == str(cached.get("pv2_uci") or "").lower():
                            pv_rank = 2
                        elif mv_uci == str(cached.get("pv3_uci") or "").lower():
                            pv_rank = 3
                        else:
                            pv_rank = 4
                        pv1_gap = float(max(0, int(cached.get("pv1_gap_cp") or 0)))
                        legal_cnt = max(1, int(cached.get("legal_move_count") or 20))
                        tension = float(cached.get("tension") or 0.30)
                    else:
                        sf15 = r["move_stockfish_15"]
                        pv_rank = 1 if (sf15 and mv_uci == sf15) else (2 if cpl <= 18 else (3 if cpl <= 35 else (4 if cpl <= 80 else 5)))
                        pv1_gap = 0.0
                        legal_cnt = 20
                        tension = 0.30
                    mon.record_move(
                        fpm.build_move_feature_snapshot(
                            _make_sample(
                                ply=int(r["half_move"]),
                                move_number=(int(r["half_move"]) + 1) // 2,
                                uci=mv_uci,
                                san=mv_uci,
                                think_time_ms=max(50.0, float(r["move_thinking_time"] or 0.0) * 1000.0),
                                clock_secs_left=max(0.0, float(r["clock_remaining_time"] or 0.0)),
                                legal_move_count=legal_cnt,
                                tension=tension,
                                pv_rank=pv_rank,
                                cp_loss=cpl,
                                ep_loss=float(r["normalized_centipawn_loss"] or 0.0),
                                pv1_gap_cp=pv1_gap,
                                has_timing_snapshot=True,
                            ),
                            explicit_has_timing=True,
                        )
                    )
                sc = mon.snapshot()["player"]["irwin"]["score"]
                (pos if y == 1 else neg).append(sc)
            return sum(1.0 if p > n else (0.5 if p == n else 0.0) for p in pos for n in neg) / (len(pos) * len(neg))

        if cache_map:
            auc_mp = _eval_auc(True)
            self.assertGreaterEqual(auc_mp, 0.76, f"Expected MultiPV=3 calibrated Irwin AUC >= 0.76, got {auc_mp:.4f}")
        auc_fb = _eval_auc(False)
        self.assertGreaterEqual(auc_fb, 0.70, f"Expected no-MultiPV fallback Irwin AUC >= 0.70, got {auc_fb:.4f}")

    def test_kaladin_high_confidence_linear_ramp_and_cohort_store(self):
        import json
        import tempfile
        import fair_play_baseline as fpb

        # Flat-timed weak-engine/sandbagging bot (~55% Irwin, ~90% Kaladin) triggers ramp > 0.15
        mon = fpm.FairPlayMonitor("sandbag-bot")
        for i in range(18):
            mon.record_move(
                _make_sample(
                    ply=i * 2 + 1,
                    move_number=i + 1,
                    think_time_ms=5000 + (i % 2) * 80,
                    cp_loss=0 if i % 2 == 0 else 28,
                    pv_rank=1 if i % 2 == 0 else 3,
                    legal_move_count=32,
                    tension=0.65,
                    pv1_gap_cp=60,
                )
            )
        rep = mon.snapshot()["player"]
        self.assertGreaterEqual(rep["kaladin"]["score"], 75)
        linear_damp = (rep["irwin"]["score"] * fpm.FUSION_IRWIN_WEIGHT + rep["kaladin"]["score"] * fpm.FUSION_KALADIN_WEIGHT) * (0.35 + 0.65 * rep["confidence"])
        self.assertGreater(rep["suspicionScore"], int(linear_damp))

        with tempfile.TemporaryDirectory() as td:
            p = f"{td}/base.json"
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({
                    "player": [],
                    "bot": [],
                    "cohorts": {"buckets": {"blitz:1800-2099": {"samples": 1000, "metrics": {
                        "acplCp": {"median": 60.0, "madStd": 20.0},
                        "timeCv": {"median": 0.99, "madStd": 0.25},
                        "flatTimingScore": {"median": 0.25, "madStd": 0.10},
                        "meanThinkSec": {"median": 4.7, "madStd": 1.5},
                    }}}},
                }, fh)
            st = fpb.FairPlayBaselineStore(p)
            c = st.get_cohort_entry(1950, 300.0)
            self.assertIsNotNone(c)
            self.assertEqual(c["label"], "Blitz 1800-2099")
            st.record_match_report(mon.snapshot())
            with open(p, encoding="utf-8") as fh_after:
                after = json.load(fh_after)
            self.assertIn("cohorts", after)
            cmp_res = st.compare_with_cohort(1950, 300.0, rep)
            self.assertTrue(cmp_res["ready"])
            self.assertIn("blitz:1800-2099", cmp_res["cohort"])

    def test_decisions_filter_cohort_adjusted_and_rolling_summary(self):
        import json
        import tempfile
        import fair_play_baseline as fpb

        cohort = {
            "cohort": "rapid:1800-2099",
            "label": "Rapid 1800-2099",
            "medianAcplCp": 58.0,
            "madAcplCp": 30.0,
            "p10AcplCp": 21.0,
            "medianTop3ProxyRate": 0.66,
            "madTop3ProxyRate": 0.14,
            "medianZeroLossRate": 0.44,
            "madZeroLossRate": 0.13,
            "medianFlatTiming": 0.26,
            "madFlatTiming": 0.08,
            "medianTimeCv": 1.04,
        }
        mon = fpm.FairPlayMonitor("dec-cohort-test")
        mon.set_cohort_baseline(cohort)
        # 4 non-decision moves (book, recapture, mate-in-1, garbage time) MUST be excluded from decisions
        for s in (
            _make_sample(ply=1, move_number=1, is_book=True, pv_rank=1, cp_loss=0, ep_loss=0.0),
            _make_sample(ply=3, move_number=2, is_recapture=True, pv_rank=1, cp_loss=0, ep_loss=0.0),
            _make_sample(ply=5, move_number=3, is_mate_in_1=True, pv_rank=1, cp_loss=0, ep_loss=0.0),
            _make_sample(ply=7, move_number=4, abs_eval_cp=720.0, pv_rank=1, cp_loss=0, ep_loss=0.0),
        ):
            mon.record_move(s)
        # 8 real decision moves matching ordinary 1800-2099 Rapid play
        dec_seq = [
            (1400, 42, 0.04, 2),
            (6200, 12, 0.01, 1),
            (2500, 68, 0.07, 4),
            (9400, 28, 0.03, 2),
            (1800, 55, 0.06, 3),
            (11500, 15, 0.015, 1),
            (3200, 80, 0.08, 4),
            (5100, 32, 0.035, 2),
        ]
        for i, (t_ms, cpl, epl, rnk) in enumerate(dec_seq):
            mon.record_move(
                _make_sample(
                    ply=9 + i * 2,
                    move_number=5 + i,
                    think_time_ms=t_ms,
                    cp_loss=cpl,
                    ep_loss=epl,
                    pv_rank=rnk,
                    abs_eval_cp=80.0,
                )
            )
        rep = mon.snapshot()["player"]
        self.assertEqual(rep["decisions"]["count"], 8)
        self.assertAlmostEqual(rep["decisions"]["top1Rate"], 0.25, places=3)
        self.assertIsNotNone(rep["cohortAdjusted"])
        self.assertEqual(rep["cohortAdjusted"]["verdict"], "NORMAL")
        self.assertLess(rep["cohortAdjusted"]["unusualness"], 1.5)

        # Flat engine-like play vs weaker 1200-1499 cohort MUST flag UNUSUAL
        mon_bot = fpm.FairPlayMonitor("cohort-bot-test")
        mon_bot.set_cohort_baseline({
            "cohort": "rapid:1200-1499",
            "label": "Rapid 1200-1499",
            "medianAcplCp": 82.0,
            "madAcplCp": 36.0,
            "p10AcplCp": 34.0,
            "medianTop3ProxyRate": 0.59,
            "madTop3ProxyRate": 0.14,
            "medianZeroLossRate": 0.40,
            "madZeroLossRate": 0.12,
            "medianFlatTiming": 0.28,
            "madFlatTiming": 0.08,
        })
        for i in range(10):
            mon_bot.record_move(
                _make_sample(
                    ply=1 + i * 2,
                    move_number=1 + i,
                    think_time_ms=4200 + (i % 2) * 80,
                    cp_loss=0,
                    ep_loss=0.0,
                    pv_rank=1,
                    abs_eval_cp=50.0,
                )
            )
        rep_bot = mon_bot.snapshot()["player"]
        self.assertEqual(rep_bot["cohortAdjusted"]["verdict"], "UNUSUAL")
        self.assertGreaterEqual(rep_bot["cohortAdjusted"]["unusualness"], 2.2)

        with tempfile.TemporaryDirectory() as td:
            p = f"{td}/base.json"
            with open(p, "w", encoding="utf-8") as fh:
                json.dump({
                    "player": [],
                    "bot": [],
                    "cohorts": {"buckets": {"rapid:1800-2099": {"samples": 1000, "metrics": {
                        "acplCp": {"median": 58.0, "madStd": 30.0, "p10": 21.0},
                        "top3ProxyRate": {"median": 0.66, "madStd": 0.14},
                        "zeroLossRate": {"median": 0.44, "madStd": 0.13},
                        "timeCv": {"median": 1.04, "madStd": 0.28},
                        "flatTimingScore": {"median": 0.26, "madStd": 0.08},
                        "meanThinkSec": {"median": 11.0, "madStd": 5.0},
                    }}}},
                }, fh)
            st = fpb.FairPlayBaselineStore(p)
            st.record_match_report(mon.snapshot())
            snap2 = mon.snapshot()
            snap2["matchId"] = "dec-cohort-test-2"
            snap2["player"]["decisions"]["acplCp"] = 14.0
            snap2["player"]["decisions"]["lichessAccuracy"] = 96.5
            st.record_match_report(snap2)
            snap3 = mon.snapshot()
            snap3["matchId"] = "dec-cohort-test-3"
            snap3["player"]["decisions"]["acplCp"] = 78.0
            snap3["player"]["decisions"]["lichessAccuracy"] = 76.0
            st.record_match_report(snap3)
            roll = st.get_rolling_summary("player", window=10, elo=1950, base_secs=600.0)
            self.assertTrue(roll["ready"])
            self.assertEqual(roll["games"], 3)
            self.assertEqual(roll["eligibleStandoutGames"], 3)
            self.assertGreaterEqual(roll["standoutGames"], 1)
            self.assertGreater(roll["consistencyStd"], 4.0)
            self.assertEqual(roll["cohortLabel"], "Rapid 1800-2099")


if __name__ == "__main__":
    unittest.main()
