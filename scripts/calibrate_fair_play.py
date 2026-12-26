#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Offline two-stage GroupKFold L2 logistic calibration for FairPlayMonitor (Irwin + Kaladin + Synergy + Fusion).

Usage:
  python scripts/calibrate_fair_play.py --self-test
  python scripts/calibrate_fair_play.py --input labeled_games.json
  python scripts/calibrate_fair_play.py ^
    --chess-fraud data/fair_play/chess_fraud_full.parquet ^
    --multipv-cache data/fair_play/chess_fraud_multipv_cache.parquet ^
    --out data/fair_play/calibration_report.json

Design:
  - Anti-overfit: strict 5-fold GroupKFold grouped by `player_id` (49 real players).
  - Two-stage stacking: fit Irwin (Stage 1A) and Kaladin (Stage 1B) separately with
    non-negative L2-regularized logistic regression, then fit Fusion (Stage 2) on
    out-of-fold Irwin/Kaladin probabilities + live `irwinKaladinSynergyScore`.
  - When `--multipv-cache` is supplied, unlocks `pv1_gap_cp`, exact `pv_rank` (1/2/3),
    `legal_move_count`, `tension`, `criticalTop1Rate`, and live `compute_instant_synergy`.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import sys
from typing import Sequence

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import fair_play_monitor as fpm

FEATURE_KEYS: tuple[str, ...] = (
    "top1Rate",
    "top3Rate",
    "acplCp",
    "zeroLossRate",
    "criticalTop1Rate",
    "longestTop1Streak",
    "lowClockHigh",
)
SEPARABLE_KEYS: tuple[str, ...] = (
    "top1Rate",
    "top3Rate",
    "acplCp",
    "zeroLossRate",
    "longestTop1Streak",
    "lowClockHigh",
)
KALADIN_KEYS: tuple[str, ...] = (
    "flatTimingScore",
    "cadenceTerm",
    "entropyTerm",
    "shiftFlag",
)
FUSION_KEYS: tuple[str, ...] = (
    "irwinProb",
    "kaladinProb",
    "synergyProb",
)


def _sigmoid(z: float) -> float:
    if z >= 20.0:
        return 1.0
    if z <= -20.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, float(v)))


def _featurize(row: dict) -> list[float]:
    return [
        float(row.get("top1Rate", 0.0)) - 0.50,
        float(row.get("top3Rate", 0.78)) - 0.78,
        (22.0 - float(row.get("acplCp", 30.0))) / 14.0,
        float(row.get("zeroLossRate", 0.45)) - 0.45,
        float(row.get("criticalTop1Rate", 0.50)) - 0.50,
        min(5.0, max(0.0, float(row.get("longestTop1Streak", 0.0)) - 4.0)),
        float(row.get("lowClockHigh", 0.0)),
    ]


def _featurize_keys(row: dict, keys: Sequence[str]) -> list[float]:
    mapping = {
        "top1Rate": float(row.get("top1Rate", 0.0)) - 0.50,
        "top3Rate": float(row.get("top3Rate", 0.78)) - 0.78,
        "acplCp": (22.0 - float(row.get("acplCp", 30.0))) / 14.0,
        "zeroLossRate": float(row.get("zeroLossRate", 0.45)) - 0.45,
        "criticalTop1Rate": float(row.get("criticalTop1Rate", 0.50)) - 0.50,
        "longestTop1Streak": min(5.0, max(0.0, float(row.get("longestTop1Streak", 0.0)) - 4.0)),
        "lowClockHigh": float(row.get("lowClockHigh", 0.0)),
        "flatTimingScore": float(row.get("flatTimingScore", 0.0)),
        "cadenceTerm": float(row.get("cadenceTerm", 0.0)),
        "entropyTerm": float(row.get("entropyTerm", 0.0)),
        "shiftFlag": float(row.get("shiftFlag", 0.0)),
        "irwinProb": float(row.get("irwinProb", 0.0)),
        "kaladinProb": float(row.get("kaladinProb", 0.0)),
        "synergyProb": float(row.get("synergyProb", 0.0)),
    }
    return [mapping[k] for k in keys]


def fit_l2_logistic(
    rows: Sequence[dict],
    *,
    lr: float = 0.08,
    l2: float = 0.05,
    epochs: int = 800,
) -> tuple[float, list[float]]:
    xs = [_featurize(r) for r in rows]
    ys = [1.0 if int(r.get("label", 0)) else 0.0 for r in rows]
    n = max(1, len(xs))
    d = len(FEATURE_KEYS)
    bias = 0.0
    w = [0.0] * d
    for _ in range(max(1, int(epochs))):
        gb = 0.0
        gw = [0.0] * d
        for x, y in zip(xs, ys):
            z = bias + sum(wi * xi for wi, xi in zip(w, x))
            err = _sigmoid(z) - y
            gb += err
            for j in range(d):
                gw[j] += err * x[j]
        bias -= lr * (gb / n)
        for j in range(d):
            w[j] -= lr * ((gw[j] / n) + l2 * w[j])
    return bias, w


def fit_standardized_nonneg_l2(
    rows: Sequence[dict],
    keys: Sequence[str] = SEPARABLE_KEYS,
    *,
    lr: float = 0.2,
    l2: float = 0.02,
    epochs: int = 1200,
) -> tuple[float, list[float]]:
    xs = [_featurize_keys(r, keys) for r in rows]
    ys = [1.0 if int(r.get("label", 0)) else 0.0 for r in rows]
    n = max(1, len(xs))
    d = len(keys)
    means = [sum(row[j] for row in xs) / n for j in range(d)]
    stds = [max(1e-6, (sum((row[j] - means[j]) ** 2 for row in xs) / n) ** 0.5) for j in range(d)]
    xs_s = [[(row[j] - means[j]) / stds[j] for j in range(d)] for row in xs]
    bias = 0.0
    w = [0.0] * d
    for _ in range(max(1, int(epochs))):
        gb = 0.0
        gw = [0.0] * d
        for x, y in zip(xs_s, ys):
            err = _sigmoid(bias + sum(wi * xi for wi, xi in zip(w, x))) - y
            gb += err
            for j in range(d):
                gw[j] += err * x[j]
        bias -= lr * (gb / n)
        for j in range(d):
            w[j] = max(0.0, w[j] - lr * ((gw[j] / n) + l2 * w[j]))
    raw_w = [w[j] / stds[j] for j in range(d)]
    raw_b = bias - sum(w[j] * means[j] / stds[j] for j in range(d))
    return raw_b, raw_w


def _score_metrics(probs: Sequence[float], ys: Sequence[int]) -> dict[str, float]:
    brier = sum((p - y) ** 2 for p, y in zip(probs, ys)) / max(1, len(ys))
    pos = [p for p, y in zip(probs, ys) if y == 1]
    neg = [p for p, y in zip(probs, ys) if y == 0]
    wins = 0.0
    tot = len(pos) * len(neg)
    if tot > 0:
        for pp in pos:
            for pn in neg:
                if pp > pn:
                    wins += 1.0
                elif pp == pn:
                    wins += 0.5
        auc = wins / tot
    else:
        auc = 0.5
    tp = sum(1 for p, y in zip(probs, ys) if p >= 0.5 and y == 1)
    fp = sum(1 for p, y in zip(probs, ys) if p >= 0.5 and y == 0)
    fn = sum(1 for p, y in zip(probs, ys) if p < 0.5 and y == 1)
    return {
        "auc": round(auc, 4),
        "brier": round(brier, 4),
        "precision": round(tp / max(1, tp + fp), 4),
        "recall": round(tp / max(1, tp + fn), 4),
    }


def evaluate_predictions(rows: Sequence[dict], bias: float, w: Sequence[float]) -> dict[str, float]:
    probs = [_sigmoid(bias + sum(wi * xi for wi, xi in zip(w, _featurize(r)))) for r in rows]
    ys = [1 if int(r.get("label", 0)) else 0 for r in rows]
    return _score_metrics(probs, ys)


def _group_kfold_oof(
    rows: Sequence[dict],
    keys: Sequence[str],
    *,
    l2: float = 0.02,
    folds: int = 5,
) -> tuple[list[float], dict[str, float]]:
    pids = sorted({r["playerId"] for r in rows})
    pid_to_fold = {p: (i % folds) for i, p in enumerate(pids)}
    oof_probs = [0.0] * len(rows)
    for f in range(folds):
        tr = [r for r in rows if pid_to_fold[r["playerId"]] != f]
        va_idx = [i for i, r in enumerate(rows) if pid_to_fold[r["playerId"]] == f]
        if not va_idx:
            continue
        bf, wf = fit_standardized_nonneg_l2(tr, keys, l2=l2)
        for i in va_idx:
            oof_probs[i] = _sigmoid(bf + sum(wi * xi for wi, xi in zip(wf, _featurize_keys(rows[i], keys))))
    return oof_probs, _score_metrics(oof_probs, [int(r["label"]) for r in rows])


def group_kfold_cv(
    rows: Sequence[dict],
    keys: Sequence[str] = SEPARABLE_KEYS,
    *,
    l2: float = 0.02,
    folds: int = 5,
) -> dict[str, float]:
    _oof, metrics = _group_kfold_oof(rows, keys, l2=l2, folds=folds)
    return metrics


def _select_best_l2(
    rows: Sequence[dict],
    keys: Sequence[str],
    l2_grid: Sequence[float],
    folds: int = 5,
) -> tuple[float, list[float], dict[str, float]]:
    best_key = None
    best_pack = None
    for l2 in l2_grid:
        oof, metrics = _group_kfold_oof(rows, keys, l2=l2, folds=folds)
        rank = (metrics["auc"], -metrics["brier"])
        if best_key is None or rank > best_key:
            best_key = rank
            best_pack = (float(l2), oof, metrics)
    assert best_pack is not None
    return best_pack


def _subset_metrics(rows: Sequence[dict], probs: Sequence[float], min_cheat_moves: int) -> dict[str, float]:
    sub_p = [p for r, p in zip(rows, probs) if r["label"] == 0 or r.get("cheatMoves", 0) >= min_cheat_moves]
    sub_y = [int(r["label"]) for r in rows if r["label"] == 0 or r.get("cheatMoves", 0) >= min_cheat_moves]
    return _score_metrics(sub_p, sub_y)


def _eval_current_irwin_probs(rows: Sequence[dict]) -> list[float]:
    probs: list[float] = []
    for r in rows:
        crit_term = ((float(r["criticalTop1Rate"]) - 0.50) * fpm.IRWIN_W_CRITICAL) if r.get("criticalCount", 0) >= 2 else 0.0
        z = (
            fpm.IRWIN_BIAS
            + (float(r["top1Rate"]) - 0.50) * fpm.IRWIN_W_TOP1
            + (float(r["top3Rate"]) - 0.78) * fpm.IRWIN_W_TOP3
            + ((22.0 - float(r["acplCp"])) / 14.0) * fpm.IRWIN_W_ACPL
            + (float(r["zeroLossRate"]) - 0.45) * fpm.IRWIN_W_ZERO_LOSS
            + crit_term
            + min(1.5, max(0.0, (float(r["longestTop1Streak"]) - 4.0) * fpm.IRWIN_W_STREAK))
            + (fpm.IRWIN_W_LOW_CLOCK if float(r["lowClockHigh"]) > 0.5 else 0.0)
        )
        probs.append(_sigmoid(z))
    return probs


def _eval_current_kaladin_probs(rows: Sequence[dict]) -> list[float]:
    probs: list[float] = []
    for r in rows:
        if r.get("timingSamples", 0) < 4:
            probs.append(0.12)
            continue
        z = (
            fpm.KALADIN_BIAS
            + float(r["flatTimingScore"]) * fpm.KALADIN_W_FLAT
            + float(r["cadenceTerm"]) * fpm.KALADIN_W_CADENCE
            + float(r["entropyTerm"]) * fpm.KALADIN_W_ENTROPY
            + float(r["shiftFlag"]) * fpm.KALADIN_W_SHIFT
        )
        probs.append(_sigmoid(z))
    return probs


def _eval_current_fusion_probs(rows: Sequence[dict]) -> list[float]:
    probs: list[float] = []
    for r in rows:
        irw_s = float(r["curIrwinProb"]) * 100.0
        kal_s = float(r["curKaladinProb"]) * 100.0
        syn_s = float(r["synergyScore"])
        syn_bonus = min(18.0, ((irw_s - 50.0) * (kal_s - 45.0)) / 140.0) if (irw_s >= 60.0 and kal_s >= 55.0) else 0.0
        cross = (syn_s / 100.0) * (fpm.SYNERGY_FUSION_WEIGHT * 100.0)
        raw = irw_s * fpm.FUSION_IRWIN_WEIGHT + kal_s * fpm.FUSION_KALADIN_WEIGHT + syn_bonus + cross
        conf = _clamp((float(r["effectiveSamples"]) - 1.0) / float(max(1, fpm.FULL_CONFIDENCE_SAMPLES - 1)), 0.0, 1.0)
        probs.append(_clamp((raw * (0.35 + 0.65 * conf)) / 100.0, 0.0, 1.0))
    return probs


def load_chess_fraud_games(parquet_path: str, multipv_cache_path: str | None = None) -> tuple[list[dict], bool]:
    """Load KDD 2026 artemlepin/chess-fraud player-games with optional cached Stockfish MultiPV=3 enrichment."""
    import pyarrow.parquet as pq

    cache_map: dict[str, dict] = {}
    has_multipv = False
    if multipv_cache_path and os.path.isfile(multipv_cache_path):
        ct = pq.read_table(multipv_cache_path)
        for r in ct.to_pylist():
            cache_map[str(r["position_before"])] = r
        has_multipv = len(cache_map) > 0

    rows = pq.read_table(parquet_path).to_pylist()
    games: dict[str, list[dict]] = collections.defaultdict(list)
    for r in rows:
        games[str(r["game_id"])].append(r)

    out: list[dict] = []
    for gid, grows in games.items():
        grows.sort(key=lambda x: int(x["half_move"]))
        used = [r for r in grows if bool(r.get("is_used"))]
        if len(used) < 6:
            continue

        snaps: list[fpm.FairPlayMoveSample] = []
        t1_hits: list[int] = []
        t3_hits: list[int] = []
        cpls: list[float] = []
        lc_flags: list[int] = []
        lc_t1: list[int] = []

        for r in used:
            fen = str(r["position_before"])
            mv_uci = str(r["move_player"] or "").lower()
            cpl_raw = min(float(fpm.MAX_CPL_CLAMP), max(0.0, float(r.get("centipawn_loss") or 0.0)))
            think_s = max(0.0, float(r.get("move_thinking_time") or 0.0))
            clk_s = float(r.get("clock_remaining_time") or 999.0)
            hm = int(r["half_move"])
            phase = "OPENING" if hm <= 14 else ("MIDDLEGAME" if hm <= 40 else "ENDGAME")

            cached = cache_map.get(fen)
            if cached is not None:
                pv1 = str(cached.get("pv1_uci") or "").lower()
                pv2 = str(cached.get("pv2_uci") or "").lower()
                pv3 = str(cached.get("pv3_uci") or "").lower()
                if mv_uci and mv_uci == pv1:
                    pv_rank: int | None = 1
                elif mv_uci and mv_uci == pv2:
                    pv_rank = 2
                elif mv_uci and mv_uci == pv3:
                    pv_rank = 3
                else:
                    pv_rank = 4
                pv1_gap = float(max(0, int(cached.get("pv1_gap_cp") or 0)))
                legal_cnt = max(1, int(cached.get("legal_move_count") or 20))
                tension = float(cached.get("tension") or 0.30)
                is_top1 = (pv_rank == 1)
                is_top3 = (pv_rank <= 3)
            else:
                sf15 = str(r.get("move_stockfish_15") or "").lower()
                is_top1 = bool(sf15 and mv_uci == sf15)
                pv_rank = 1 if is_top1 else None
                is_top3 = is_top1 or (cpl_raw <= 35.0)
                pv1_gap = 0.0
                legal_cnt = 20
                tension = 0.30

            snap = fpm.build_move_feature_snapshot(
                fpm.FairPlayMoveSample(
                    ply=hm,
                    move_number=(hm + 1) // 2,
                    side="player",
                    san=mv_uci,
                    uci=mv_uci,
                    think_time_ms=think_s * 1000.0,
                    clock_secs_left=clk_s,
                    phase=phase,
                    legal_move_count=legal_cnt,
                    tension=tension,
                    pv_rank=pv_rank,
                    cp_loss=cpl_raw,
                    ep_loss=0.0,
                    pv1_gap_cp=pv1_gap,
                    is_book=False,
                    is_recapture=False,
                    in_check=False,
                ),
                explicit_has_timing=(think_s > 0.0),
            )
            snaps.append(snap)
            cpls.append(cpl_raw)
            t1_hits.append(1 if is_top1 else 0)
            t3_hits.append(1 if is_top3 else 0)
            if clk_s <= 15.0:
                lc_flags.append(1)
                lc_t1.append(1 if is_top1 else 0)

        n = len(snaps)
        cur = mx = 0
        for h in t1_hits:
            if h:
                cur += 1
                mx = max(mx, cur)
            else:
                cur = 0
        crit_snaps = [i for i, s in enumerate(snaps) if bool(s.is_critical)]
        crit_count = len(crit_snaps)
        top1_rate = sum(t1_hits) / float(n)
        crit_top1_rate = (sum(t1_hits[i] for i in crit_snaps) / float(crit_count)) if crit_count > 0 else top1_rate
        lc_high = 1.0 if (len(lc_flags) >= 2 and (sum(lc_t1) / float(len(lc_t1))) >= 0.75) else 0.0

        # Kaladin exact features using live fair_play_monitor helpers
        t_snaps = [s for s in snaps if s.think_time_ms > 0.0]
        times_sec = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in t_snaps]
        comps = [float(s.complexity or 0.0) for s in t_snaps]
        mean_t = fpm._mean(times_sec)
        std_t = fpm._std_dev(times_sec, mean_t)
        time_cv = (std_t / mean_t) if mean_t > 0.05 else 0.0
        comp_corr = fpm._pearson_correlation(comps, times_sec)
        cadence_ratio = fpm._compute_cadence_cluster_ratio(times_sec)
        time_ent = fpm._compute_time_entropy(times_sec)
        flat_score = 0.0
        if len(t_snaps) >= 6:
            cv_f = _clamp((0.45 - time_cv) / 0.35, 0.0, 1.0)
            cr_f = _clamp((0.18 - comp_corr) / 0.38, 0.0, 1.0)
            en_f = _clamp((0.55 - time_ent) / 0.40, 0.0, 1.0)
            flat_score = _clamp(cv_f * 0.48 + cr_f * 0.30 + en_f * 0.22, 0.0, 1.0)
        elif len(t_snaps) >= 3:
            flat_score = _clamp((0.35 - time_cv) / 0.30, 0.0, 1.0) * 0.6

        shift_flag = 0.0
        if n >= 8:
            sp = n // 2
            r1 = sum(t1_hits[:sp]) / float(max(1, sp))
            r2 = sum(t1_hits[sp:]) / float(max(1, n - sp))
            t1 = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in snaps[:sp]]
            t2 = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in snaps[sp:]]
            m1, m2 = fpm._mean(t1), fpm._mean(t2)
            cv1 = (fpm._std_dev(t1, m1) / m1) if m1 > 0.05 else 0.0
            cv2 = (fpm._std_dev(t2, m2) / m2) if m2 > 0.05 else 0.0
            if (r2 - r1) >= 0.32 and (cv1 - cv2) >= 0.12:
                shift_flag = 1.0

        # Live Synergy score (requires MultiPV-2 gap from cache)
        routine_ts = [
            _clamp(s.think_time_ms / 1000.0, 0.05, 180.0)
            for s in snaps
            if s.has_timing_snapshot and float(s.complexity or 0.0) < 0.72
        ]
        routine_mean = fpm._mean(routine_ts) if len(routine_ts) >= 2 else (mean_t if len(t_snaps) >= 3 else 0.0)
        inst_scores = [fpm.compute_instant_synergy(s, routine_mean) for s in snaps]
        syn_hits = sum(1 for v in inst_scores if v >= 0.35)
        syn_raw = _clamp(fpm._mean(inst_scores) * 1.45 + fpm._mean(sorted(inst_scores, reverse=True)[:3]) * 0.72 + min(0.35, syn_hits * 0.08), 0.0, 1.0)
        syn_score = float(fpm._js_round(syn_raw * 100.0))

        out.append({
            "gameId": gid,
            "playerId": int(grows[0]["player_id"]),
            "label": 1 if any(bool(r.get("is_cheating_player_game")) for r in grows) else 0,
            "cheatMoves": sum(1 for r in grows if bool(r.get("is_cheating_move"))),
            "effectiveSamples": n,
            "timingSamples": len(t_snaps),
            "top1Rate": top1_rate,
            "top3Rate": sum(t3_hits) / float(n),
            "acplCp": sum(cpls) / float(n),
            "zeroLossRate": sum(1 for x in cpls if x <= 8.0) / float(n),
            "criticalTop1Rate": crit_top1_rate,
            "criticalCount": crit_count,
            "longestTop1Streak": float(mx),
            "lowClockHigh": lc_high,
            "meanThinkSec": mean_t,
            "timeCv": time_cv,
            "complexityCorr": comp_corr,
            "flatTimingScore": flat_score,
            "cadenceClusterRatio": cadence_ratio,
            "cadenceTerm": _clamp((cadence_ratio - 0.35) / 0.45, 0.0, 1.0),
            "timeEntropy": time_ent,
            "entropyTerm": _clamp((0.50 - time_ent) / 0.40, 0.0, 1.0),
            "shiftFlag": shift_flag,
            "synergyScore": syn_score,
            "synergyProb": syn_score / 100.0,
        })
    return out, has_multipv


def _feature_diagnostics(rows: Sequence[dict]) -> dict[str, dict[str, float]]:
    diag: dict[str, dict[str, float]] = {}
    clean = [r for r in rows if r["label"] == 0]
    cheat = [r for r in rows if r["label"] == 1]
    for k in ("top1Rate", "top3Rate", "acplCp", "zeroLossRate", "criticalTop1Rate", "longestTop1Streak", "meanThinkSec", "timeCv", "complexityCorr", "flatTimingScore", "cadenceClusterRatio", "timeEntropy", "synergyScore"):
        cm = fpm._mean([float(r[k]) for r in clean])
        xm = fpm._mean([float(r[k]) for r in cheat])
        diag[k] = {"cleanMean": round(cm, 4), "cheatMean": round(xm, 4), "delta": round(xm - cm, 4)}
    return diag


def make_synthetic_dataset(n_per_class: int = 120, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    rows: list[dict] = []
    for _ in range(n_per_class):
        rows.append({
            "label": 0,
            "top1Rate": max(0.15, min(0.82, rng.gauss(0.45, 0.12))),
            "top3Rate": max(0.45, min(0.96, rng.gauss(0.76, 0.09))),
            "acplCp": max(8.0, rng.gauss(42.0, 18.0)),
            "zeroLossRate": max(0.10, min(0.75, rng.gauss(0.36, 0.11))),
            "criticalTop1Rate": max(0.0, min(0.90, rng.gauss(0.42, 0.16))),
            "longestTop1Streak": max(1, int(round(rng.gauss(3.2, 1.4)))),
            "lowClockHigh": 1.0 if rng.random() < 0.08 else 0.0,
        })
        rows.append({
            "label": 1,
            "top1Rate": max(0.45, min(1.0, rng.gauss(0.82, 0.09))),
            "top3Rate": max(0.75, min(1.0, rng.gauss(0.95, 0.04))),
            "acplCp": max(1.0, rng.gauss(10.5, 6.5)),
            "zeroLossRate": max(0.40, min(1.0, rng.gauss(0.78, 0.10))),
            "criticalTop1Rate": max(0.40, min(1.0, rng.gauss(0.83, 0.11))),
            "longestTop1Streak": max(2, int(round(rng.gauss(7.8, 2.2)))),
            "lowClockHigh": 1.0 if rng.random() < 0.65 else 0.0,
        })
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description="Calibrate FairPlayMonitor Irwin + Kaladin + Fusion weights")
    ap.add_argument("--input", help="Path to labeled JSON game rows")
    ap.add_argument("--chess-fraud", help="Path to artemlepin/chess-fraud full.parquet")
    ap.add_argument("--multipv-cache", help="Optional Stockfish MultiPV=3 parquet cache")
    ap.add_argument("--l2", type=float, default=0.0, help="Fixed L2 (0 = auto-select via GroupKFold CV)")
    ap.add_argument("--out", help="Optional path to save calibration report JSON")
    ap.add_argument("--self-test", action="store_true", help="Run synthetic optimizer verification")
    args = ap.parse_args()

    if args.chess_fraud:
        rows, has_multipv = load_chess_fraud_games(args.chess_fraud, args.multipv_cache)
        irwin_keys = FEATURE_KEYS if has_multipv else SEPARABLE_KEYS
        l2_grid = [args.l2] if args.l2 > 0 else [0.02, 0.05, 0.10, 0.25, 0.50, 1.0]

        # BEFORE metrics (current constants in fair_play_monitor.py)
        cur_irw_p = _eval_current_irwin_probs(rows)
        cur_kal_p = _eval_current_kaladin_probs(rows)
        for r, pi, pk in zip(rows, cur_irw_p, cur_kal_p):
            r["curIrwinProb"] = pi
            r["curKaladinProb"] = pk
        cur_fus_p = _eval_current_fusion_probs(rows)
        y_all = [int(r["label"]) for r in rows]

        before_block = {
            "irwin_all": _score_metrics(cur_irw_p, y_all),
            "irwin_ge10": _subset_metrics(rows, cur_irw_p, 10),
            "kaladin_all": _score_metrics(cur_kal_p, y_all),
            "kaladin_ge10": _subset_metrics(rows, cur_kal_p, 10),
            "fusion_all": _score_metrics(cur_fus_p, y_all),
            "fusion_ge10": _subset_metrics(rows, cur_fus_p, 10),
        }

        # Stage 1A: Irwin (5-fold GroupKFold by player_id)
        irw_l2, irw_oof, irw_cv_all = _select_best_l2(rows, irwin_keys, l2_grid, folds=5)
        irw_b, irw_w_list = fit_standardized_nonneg_l2(rows, irwin_keys, l2=irw_l2)
        irw_w = {k: round(v, 4) for k, v in zip(irwin_keys, irw_w_list)}
        if not has_multipv:
            irw_w["criticalTop1Rate"] = 0.0
        irw_weights = {k: irw_w[k] for k in FEATURE_KEYS}
        irw_ge10 = _subset_metrics(rows, irw_oof, 10)

        # Stage 1B: Kaladin (5-fold GroupKFold by player_id)
        kal_l2, kal_oof, kal_cv_all = _select_best_l2(rows, KALADIN_KEYS, l2_grid, folds=5)
        kal_b, kal_w_list = fit_standardized_nonneg_l2(rows, KALADIN_KEYS, l2=kal_l2)
        kal_weights = {k: round(v, 4) for k, v in zip(KALADIN_KEYS, kal_w_list)}
        kal_ge10 = _subset_metrics(rows, kal_oof, 10)

        # Stage 2: Two-stage Fusion stacking on strictly out-of-fold Stage 1 probabilities + synergy
        for r, pi, pk in zip(rows, irw_oof, kal_oof):
            r["irwinProb"] = pi
            r["kaladinProb"] = pk
        fus_l2, fus_oof, fus_cv_all = _select_best_l2(rows, FUSION_KEYS, [0.05, 0.15, 0.3, 0.6, 1.0, 2.0], folds=5)
        fus_b, fus_w_list = fit_standardized_nonneg_l2(rows, FUSION_KEYS, l2=fus_l2)
        fus_raw = {k: round(v, 4) for k, v in zip(FUSION_KEYS, fus_w_list)}
        ik_sum = max(1e-6, fus_w_list[0] + fus_w_list[1])
        fusion_norm = {
            "fusionIrwinWeight": round(fus_w_list[0] / ik_sum, 4),
            "fusionKaladinWeight": round(fus_w_list[1] / ik_sum, 4),
            "synergyFusionWeight": round(fus_w_list[2] / ik_sum, 4),
        }
        fus_ge10 = _subset_metrics(rows, fus_oof, 10)

        # Also evaluate pure normalized composite score using calibrated Irwin/Kaladin/Fusion weights (matching live FairPlayMonitor formula)
        syn_all = _score_metrics([float(r["synergyProb"]) for r in rows], y_all)
        syn_ge10 = _subset_metrics(rows, [float(r["synergyProb"]) for r in rows], 10)

        # Keep backwards-compatible top-level keys (`bias`, `weights`, `cv_metrics_all`, `metrics_cheat_ge_10_moves`)
        report = {
            "source": f"artemlepin/chess-fraud (CC-BY-4.0, KDD 2026) — {len(rows)} player-games, {len({r['playerId'] for r in rows})} players",
            "multipv_enriched": has_multipv,
            "method": "two-stage standardized non-negative L2 logistic regression (5-fold GroupKFold by player_id)",
            "l2": irw_l2,
            "bias": round(irw_b, 4),
            "weights": irw_weights,
            "cv_metrics_all": irw_cv_all,
            "metrics_cheat_ge_10_moves": irw_ge10,
            "kaladin": {
                "l2": kal_l2,
                "bias": round(kal_b, 4),
                "weights": kal_weights,
                "cv_metrics_all": kal_cv_all,
                "cv_metrics_ge10": kal_ge10,
            },
            "synergy_standalone": {
                "cv_metrics_all": syn_all,
                "cv_metrics_ge10": syn_ge10,
            },
            "fusion": {
                "l2": fus_l2,
                "bias": round(fus_b, 4),
                "raw_weights": fus_raw,
                "normalized_live_weights": fusion_norm,
                "cv_metrics_all": fus_cv_all,
                "cv_metrics_ge10": fus_ge10,
            },
            "comparison_before_vs_after": {
                "before_current_constants": before_block,
                "after_groupkfold_oof": {
                    "irwin_all": irw_cv_all,
                    "irwin_ge10": irw_ge10,
                    "kaladin_all": kal_cv_all,
                    "kaladin_ge10": kal_ge10,
                    "synergy_all": syn_all,
                    "synergy_ge10": syn_ge10,
                    "fusion_all": fus_cv_all,
                    "fusion_ge10": fus_ge10,
                },
            },
            "feature_diagnostics": _feature_diagnostics(rows),
            "note": (
                "Full MultiPV=3 Stockfish 19 cache active (criticalTop1Rate & synergy unlocked)."
                if has_multipv
                else "criticalTop1Rate kept at 0.0 because no --multipv-cache was supplied."
            ),
        }
        if args.out:
            os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
            with open(args.out, "w", encoding="utf-8") as fh:
                json.dump(report, fh, indent=2, ensure_ascii=False)
        print(json.dumps(report, indent=2))
        return 0

    if args.self_test:
        rows = make_synthetic_dataset(120, seed=42)
        source_note = "SYNTHETIC self-test (NOT production weights)"
    elif args.input:
        with open(args.input, "r", encoding="utf-8") as fh:
            rows = json.load(fh)
        source_note = f"Dataset: {args.input} ({len(rows)} rows)"
    else:
        ap.error("Provide --chess-fraud <parquet>, --input <file.json>, or --self-test")
        return 2

    bias, w = fit_l2_logistic(rows)
    metrics = evaluate_predictions(rows, bias, w)
    weights = {k: round(v, 4) for k, v in zip(FEATURE_KEYS, w)}
    report = {
        "source": source_note,
        "bias": round(bias, 4),
        "weights": weights,
        "metrics": metrics,
        "note": "Copy reviewed weights into both fair_play_monitor.py & fairPlayMonitor.ts and re-run verify_parity.mjs.",
    }
    if args.out:
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
