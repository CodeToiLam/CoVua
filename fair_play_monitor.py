# -*- coding: utf-8 -*-
"""
fair_play_monitor.py — Real-Time Automated Suspicion / Fair-Play Scoring Engine

Exact 1:1 Python stdlib port paired with src/engine/fairPlayMonitor.ts:
  1. clarkerubber/irwin  — Multi-PV rank matching, centipawn loss distribution,
                           critical-position precision, and logistic meta-scoring.
  2. lichess-org/kaladin — Engine-independent behavioral/timing insights: time-usage
                           flatness (CV & entropy), complexity-vs-time correlation,
                           mechanical cadence clustering, and mid-game shift detection.

Zero third-party dependencies, O(1) incremental updates, strictly isolated per match
via `reset(match_id)` and synchronized with undo via `pop_moves(count)`.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

MIN_SAMPLES_FOR_VERDICT = 6
FULL_CONFIDENCE_SAMPLES = 18
MAX_CPL_CLAMP = 600
TIME_BUCKET_EDGES_SEC: tuple[float, ...] = (0.6, 1.2, 2.0, 3.2, 5.0, 8.0, 14.0, 25.0)

IRWIN_BIAS = -0.4801
IRWIN_W_TOP1 = 1.3317
IRWIN_W_TOP3 = 2.3826
IRWIN_W_ACPL = 0.0339
IRWIN_W_ZERO_LOSS = 0.0452
IRWIN_W_CRITICAL = 0.5144
IRWIN_W_STREAK = 0.1316
IRWIN_W_LOW_CLOCK = 0.2645

KALADIN_BIAS = -2.35
KALADIN_W_FLAT = 3.1
KALADIN_W_CADENCE = 1.9
KALADIN_W_ENTROPY = 1.0
KALADIN_W_SHIFT = 1.35

FUSION_IRWIN_WEIGHT = 0.85
FUSION_KALADIN_WEIGHT = 0.15
FUSION_KALADIN_WEIGHT_MAX = 0.30
KALADIN_GATE_LOW = 65
KALADIN_GATE_HIGH = 85
SYNERGY_MIN_COMPLEXITY = 0.42
SYNERGY_MIN_GAP_CP = 35
SYNERGY_GAP_SCALE_CP = 120
SYNERGY_FAST_THRESHOLD_SEC = 2.8
SYNERGY_SPEED_RATIO_REF = 0.72
SYNERGY_FUSION_WEIGHT = 0.18
SYNERGY_ALERT_THRESHOLD = 40
RISK_HIGH_THRESHOLD = 72
RISK_ELEVATED_THRESHOLD = 54
RISK_MODERATE_THRESHOLD = 36

DECISION_MIN_LEGAL_MOVES = 4
DECISION_MAX_ABS_EVAL_CP = 600
LICHESS_ACC_A = 103.1668
LICHESS_ACC_K = 0.04354
LICHESS_ACC_B = 3.1669
UNUSUALNESS_NORMAL_MAX = 1.5
UNUSUALNESS_UNUSUAL_MIN = 2.2
UNUSUALNESS_W_ACPL = 0.45
UNUSUALNESS_W_TOP3 = 0.25
UNUSUALNESS_W_ZERO_LOSS = 0.15
UNUSUALNESS_W_FLAT = 0.35


def _clamp(v: float, lo: float, hi: float) -> float:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return lo
    if not math.isfinite(x):
        return lo
    return max(lo, min(hi, x))


def _js_round(x: float) -> int:
    """Match JavaScript Math.round() (half toward +Infinity) for exact TS <-> PY parity."""
    return int(math.floor(float(x) + 0.5))


def _round_to(x: float, decimals: int) -> float:
    scale = 10.0 ** decimals
    v = math.floor(float(x) * scale + 0.5) / scale
    return 0.0 if v == 0.0 else v


def _sigmoid(z: float) -> float:
    if z >= 20.0:
        return 1.0
    if z <= -20.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def _mean(arr: Sequence[float]) -> float:
    if not arr:
        return 0.0
    return sum(arr) / float(len(arr))


def _std_dev(arr: Sequence[float], mu: float) -> float:
    n = len(arr)
    if n < 2:
        return 0.0
    s = 0.0
    for x in arr:
        d = x - mu
        s += d * d
    return math.sqrt(s / float(n))


def _median(arr: Sequence[float]) -> float:
    n = len(arr)
    if n == 0:
        return 0.0
    s = sorted(arr)
    mid = n >> 1
    return float(s[mid]) if (n % 2 == 1) else (float(s[mid - 1]) + float(s[mid])) * 0.5


def _pearson_correlation(xs: Sequence[float], ys: Sequence[float]) -> float:
    n = min(len(xs), len(ys))
    if n < 4:
        return 0.0
    mx = _mean(xs[:n])
    my = _mean(ys[:n])
    num = 0.0
    dx2 = 0.0
    dy2 = 0.0
    for i in range(n):
        dx = xs[i] - mx
        dy = ys[i] - my
        num += dx * dy
        dx2 += dx * dx
        dy2 += dy * dy
    denom = math.sqrt(dx2 * dy2)
    if denom < 1e-6:
        return 0.0
    return _clamp(num / denom, -1.0, 1.0)


@dataclass
class FairPlayMoveSample:
    ply: int
    move_number: int
    side: str  # "player" | "bot"
    san: str
    uci: str
    think_time_ms: float
    clock_secs_left: float
    phase: str  # "OPENING" | "MIDDLEGAME" | "ENDGAME"
    legal_move_count: int
    tension: float
    pv_rank: int | None
    cp_loss: float
    ep_loss: float
    pv1_gap_cp: float
    is_book: bool = False
    is_recapture: bool = False
    in_check: bool = False
    complexity: float | None = None
    is_critical: bool | None = None
    is_forced: bool | None = None
    is_mate_in_1: bool = False
    top1_uniqueness: float | None = None
    has_timing_snapshot: bool = False
    abs_eval_cp: float | None = None


MoveFeatureSnapshot = FairPlayMoveSample


def is_decision_sample(sample: FairPlayMoveSample) -> bool:
    """True when the move represents a real decision (non-book, non-recapture, non-forced, non-garbage)."""
    legal_cnt = int(sample.legal_move_count or 0)
    is_forced = bool(sample.is_forced) if sample.is_forced is not None else (legal_cnt <= 1)
    if sample.is_book or is_forced or sample.is_recapture or sample.is_mate_in_1:
        return False
    if legal_cnt < DECISION_MIN_LEGAL_MOVES:
        return False
    if sample.abs_eval_cp is not None and math.isfinite(sample.abs_eval_cp) and abs(float(sample.abs_eval_cp)) >= DECISION_MAX_ABS_EVAL_CP:
        return False
    return True


def _compute_position_complexity(sample: FairPlayMoveSample) -> float:
    c = 0.25
    c += _clamp((sample.legal_move_count - 6) / 38.0, 0.0, 1.0) * 0.35
    c += _clamp(sample.tension, 0.0, 1.0) * 0.35
    ph = str(sample.phase or "MIDDLEGAME").upper()
    if ph == "MIDDLEGAME":
        c += 0.18
    elif ph == "ENDGAME":
        c += 0.08
    if sample.pv1_gap_cp >= 75:
        c += 0.16
    if sample.in_check:
        c += 0.08
    if sample.is_recapture:
        c *= 0.28
    if sample.is_book:
        c *= 0.2
    return _clamp(c, 0.0, 1.25)


def _is_critical_sample(sample: FairPlayMoveSample) -> bool:
    if sample.is_book or sample.is_recapture or sample.legal_move_count < 5:
        return False
    ph = str(sample.phase or "MIDDLEGAME").upper()
    return sample.pv1_gap_cp >= 70 or (sample.tension >= 0.45 and ph != "OPENING")


def _compute_top1_uniqueness(sample: FairPlayMoveSample, is_forced: bool) -> float:
    if sample.is_book or sample.is_recapture or is_forced or sample.legal_move_count < 4:
        return 0.0
    is_top1 = (
        (sample.pv_rank == 1)
        if sample.pv_rank is not None
        else (_clamp(sample.cp_loss, 0.0, float(MAX_CPL_CLAMP)) <= 3.0)
    )
    if not is_top1:
        return 0.0
    gap_norm = _clamp((sample.pv1_gap_cp - 15.0) / float(SYNERGY_GAP_SCALE_CP), 0.0, 1.0)
    ten_norm = _clamp((sample.tension - 0.35) / 0.55, 0.0, 1.0) if sample.tension >= 0.55 else 0.0
    return _round_to(_clamp(max(gap_norm, ten_norm), 0.0, 1.0), 4)


def build_move_feature_snapshot(
    sample: FairPlayMoveSample,
    explicit_has_timing: bool | None = None,
) -> FairPlayMoveSample:
    """Phase 1: Single-pass O(1) MoveFeatureSnapshot extractor matching TS 1:1."""
    legal_cnt = max(1, _js_round(sample.legal_move_count or 1))
    tension = _clamp(sample.tension, 0.0, 1.0)
    cp_loss = _clamp(sample.cp_loss, 0.0, float(MAX_CPL_CLAMP))
    ep_loss = _clamp(sample.ep_loss, 0.0, 1.0)
    pv1_gap = float(max(0.0, sample.pv1_gap_cp)) if math.isfinite(sample.pv1_gap_cp) else 0.0
    think_ms = _clamp(sample.think_time_ms, 0.0, 180000.0) if math.isfinite(sample.think_time_ms) else 0.0
    clk_left = _clamp(sample.clock_secs_left, 0.0, 36000.0) if math.isfinite(sample.clock_secs_left) else 180.0
    is_forced = bool(sample.is_forced) if sample.is_forced is not None else (legal_cnt <= 1)
    is_mate_1 = bool(sample.is_mate_in_1) or (str(sample.san or "").endswith("#") and cp_loss <= 1.0)
    norm = FairPlayMoveSample(
        ply=int(sample.ply),
        move_number=int(sample.move_number),
        side=str(sample.side),
        san=str(sample.san),
        uci=str(sample.uci),
        think_time_ms=think_ms,
        clock_secs_left=clk_left,
        phase=str(sample.phase or "MIDDLEGAME").upper(),
        legal_move_count=legal_cnt,
        tension=tension,
        pv_rank=sample.pv_rank,
        cp_loss=cp_loss,
        ep_loss=ep_loss,
        pv1_gap_cp=pv1_gap,
        is_book=bool(sample.is_book),
        is_recapture=bool(sample.is_recapture),
        in_check=bool(sample.in_check),
        is_forced=is_forced,
        is_mate_in_1=is_mate_1,
    )
    comp = (
        _round_to(_clamp(sample.complexity, 0.0, 1.25), 4)
        if (sample.complexity is not None and math.isfinite(sample.complexity))
        else _round_to(_compute_position_complexity(norm), 4)
    )
    is_crit = bool(sample.is_critical) if sample.is_critical is not None else _is_critical_sample(norm)
    has_tim = (
        (bool(explicit_has_timing) and think_ms > 0.0)
        if explicit_has_timing is not None
        else (bool(sample.has_timing_snapshot) and think_ms > 0.0)
    )
    t1_uniq = (
        _round_to(_clamp(sample.top1_uniqueness, 0.0, 1.0), 4)
        if (sample.top1_uniqueness is not None and math.isfinite(sample.top1_uniqueness))
        else _compute_top1_uniqueness(norm, is_forced)
    )
    norm.complexity = comp
    norm.is_critical = is_crit
    norm.has_timing_snapshot = has_tim
    norm.top1_uniqueness = t1_uniq
    return norm


def compute_instant_synergy(snap: FairPlayMoveSample, routine_mean_sec: float) -> float:
    """Instantaneous complexity x top1_uniqueness x speed_anomaly score [0..1]."""
    if (
        (not snap.has_timing_snapshot)
        or snap.is_book
        or snap.is_recapture
        or bool(snap.is_forced)
        or bool(snap.is_mate_in_1)
        or snap.legal_move_count < 4
    ):
        return 0.0
    comp = float(snap.complexity or 0.0)
    if comp < SYNERGY_MIN_COMPLEXITY:
        return 0.0
    _snap_is_top1 = (snap.pv_rank == 1) if snap.pv_rank is not None else (snap.cp_loss <= 3.0)
    if (not _snap_is_top1) or snap.cp_loss > 12.0:
        return 0.0
    if snap.pv1_gap_cp < SYNERGY_MIN_GAP_CP and snap.tension < 0.55:
        return 0.0

    comp_norm = _clamp((comp - SYNERGY_MIN_COMPLEXITY) / (1.05 - SYNERGY_MIN_COMPLEXITY), 0.0, 1.0)
    uniq_norm = _clamp(float(snap.top1_uniqueness or 0.0), 0.0, 1.0)
    if comp_norm <= 0.0 or uniq_norm <= 0.0:
        return 0.0

    think_sec = _clamp(snap.think_time_ms / 1000.0, 0.05, 180.0)
    abs_speed = _clamp((SYNERGY_FAST_THRESHOLD_SEC - think_sec) / (SYNERGY_FAST_THRESHOLD_SEC - 0.35), 0.0, 1.0)
    rel_speed = _clamp((SYNERGY_SPEED_RATIO_REF - think_sec / routine_mean_sec) / 0.55, 0.0, 1.0) if routine_mean_sec > 0.25 else 0.0
    flat_crit = 0.55 if (routine_mean_sec >= 1.5 and abs(think_sec - routine_mean_sec) <= 0.45 and comp >= 0.72) else 0.0
    speed_anom = _clamp(max(abs_speed, rel_speed, flat_crit), 0.0, 1.0)
    return _round_to(_clamp(comp_norm * uniq_norm * speed_anom, 0.0, 1.0), 4)


def _compute_cadence_cluster_ratio(times_sec: Sequence[float]) -> float:
    n = len(times_sec)
    if n < 4:
        return 0.0
    half_window = 0.45
    best_count = 0
    for i in range(n):
        center = times_sec[i]
        cnt = 0
        for j in range(n):
            if abs(times_sec[j] - center) <= half_window:
                cnt += 1
        if cnt > best_count:
            best_count = cnt
    return best_count / float(n)


def _compute_time_entropy(times_sec: Sequence[float]) -> float:
    n = len(times_sec)
    if n < 3:
        return 1.0
    num_buckets = len(TIME_BUCKET_EDGES_SEC) + 1
    counts = [0] * num_buckets
    for t in times_sec:
        b = len(TIME_BUCKET_EDGES_SEC)
        for i, edge in enumerate(TIME_BUCKET_EDGES_SEC):
            if t < edge:
                b = i
                break
        counts[b] += 1
    h = 0.0
    for c in counts:
        if c == 0:
            continue
        p = c / float(n)
        h -= p * math.log2(p)
    max_h = math.log2(float(num_buckets))
    return _clamp(h / max_h, 0.0, 1.0) if max_h > 0 else 1.0


@dataclass
class _SideAccumulator:
    all: list[FairPlayMoveSample] = field(default_factory=list)
    effective: list[FairPlayMoveSample] = field(default_factory=list)
    timing_samples: list[FairPlayMoveSample] = field(default_factory=list)


def _compute_decision_metrics(eff: Sequence[FairPlayMoveSample]) -> dict[str, Any]:
    dec = [s for s in eff if is_decision_sample(s)]
    n = len(dec)
    if n == 0:
        return {
            "count": 0,
            "top1Rate": 0.0,
            "top2Rate": 0.0,
            "top3Rate": 0.0,
            "acplCp": 0.0,
            "lichessAccuracy": 0.0,
        }
    t1 = 0
    t2 = 0
    t3 = 0
    cpls: list[float] = []
    accs: list[float] = []
    for s in dec:
        cpl = _clamp(s.cp_loss, 0.0, float(MAX_CPL_CLAMP))
        cpls.append(cpl)
        if (s.pv_rank == 1) if s.pv_rank is not None else (cpl <= 3.0):
            t1 += 1
        if (s.pv_rank <= 2) if s.pv_rank is not None else (cpl <= 18.0):
            t2 += 1
        if (s.pv_rank <= 3) if s.pv_rank is not None else (cpl <= 35.0):
            t3 += 1
        wl_pct = _clamp(s.ep_loss * 100.0, 0.0, 100.0)
        accs.append(_clamp(LICHESS_ACC_A * math.exp(-LICHESS_ACC_K * wl_pct) - LICHESS_ACC_B, 0.0, 100.0))
    return {
        "count": n,
        "top1Rate": _round_to(t1 / float(n), 3),
        "top2Rate": _round_to(t2 / float(n), 3),
        "top3Rate": _round_to(t3 / float(n), 3),
        "acplCp": _round_to(_mean(cpls), 1),
        "lichessAccuracy": _round_to(_mean(accs), 1),
    }


def _compute_cohort_adjusted(
    *,
    cohort_baseline: dict[str, Any] | None,
    eff_count: int,
    confidence: float,
    acpl_cp: float,
    top3_rate: float,
    zero_loss_rate: float,
    flat_timing_score: float,
    decisions: dict[str, Any],
) -> dict[str, Any] | None:
    if not isinstance(cohort_baseline, dict):
        return None
    c_key = str(cohort_baseline.get("cohort", "") or "")
    c_label = str(cohort_baseline.get("label", c_key) or c_key)
    if not c_key and not c_label:
        return None
    if eff_count == 0:
        return {
            "cohort": c_key,
            "label": c_label,
            "usedDecisions": False,
            "zAcpl": 0.0,
            "zTop3": 0.0,
            "zZeroLoss": 0.0,
            "zFlatTiming": 0.0,
            "unusualness": 0.0,
            "suspicionScore": 0,
            "verdict": "INSUFFICIENT_DATA",
        }
    use_dec = int(decisions.get("count", 0) or 0) >= MIN_SAMPLES_FOR_VERDICT
    eval_acpl = float(decisions["acplCp"]) if use_dec else float(acpl_cp)
    eval_top3 = float(decisions["top3Rate"]) if use_dec else float(top3_rate)
    c_acpl_med = float(cohort_baseline.get("medianAcplCp", 55.0) or 55.0)
    c_acpl_sd = max(8.0, float(cohort_baseline.get("madAcplCp", 25.0) or 25.0))
    c_t3_med = float(cohort_baseline.get("medianTop3ProxyRate", 0.65) or 0.65)
    c_t3_sd = max(0.06, float(cohort_baseline.get("madTop3ProxyRate", 0.13) or 0.13))
    c_zl_med = float(cohort_baseline.get("medianZeroLossRate", 0.43) or 0.43)
    c_zl_sd = max(0.06, float(cohort_baseline.get("madZeroLossRate", 0.12) or 0.12))
    c_fl_med = float(cohort_baseline.get("medianFlatTiming", 0.26) or 0.26)
    c_fl_sd = max(0.08, float(cohort_baseline.get("madFlatTiming", 0.10) or 0.10))
    z_acpl = (c_acpl_med - eval_acpl) / c_acpl_sd
    z_top3 = (eval_top3 - c_t3_med) / c_t3_sd
    z_zero = (float(zero_loss_rate) - c_zl_med) / c_zl_sd
    z_flat = (float(flat_timing_score) - c_fl_med) / c_fl_sd
    raw_u = max(
        0.0,
        z_acpl * UNUSUALNESS_W_ACPL
        + z_top3 * UNUSUALNESS_W_TOP3
        + z_zero * UNUSUALNESS_W_ZERO_LOSS
        + max(0.0, z_flat) * UNUSUALNESS_W_FLAT,
    )
    unusualness = _round_to(_clamp(raw_u, 0.0, 8.0), 2)
    c_susp = _js_round(_clamp(_sigmoid((unusualness - 1.85) * 1.45) * 100.0 * (0.35 + 0.65 * confidence), 0.0, 100.0))
    if eff_count < MIN_SAMPLES_FOR_VERDICT:
        verdict = "INSUFFICIENT_DATA"
    elif unusualness >= UNUSUALNESS_UNUSUAL_MIN:
        verdict = "UNUSUAL"
    elif unusualness >= UNUSUALNESS_NORMAL_MAX:
        verdict = "WATCH"
    else:
        verdict = "NORMAL"
    return {
        "cohort": c_key,
        "label": c_label,
        "usedDecisions": bool(use_dec),
        "zAcpl": _round_to(z_acpl, 2),
        "zTop3": _round_to(z_top3, 2),
        "zZeroLoss": _round_to(z_zero, 2),
        "zFlatTiming": _round_to(z_flat, 2),
        "unusualness": unusualness,
        "suspicionScore": c_susp,
        "verdict": verdict,
    }


def _evaluate_side(
    side: str,
    acc: _SideAccumulator,
    cohort_baseline: dict[str, Any] | None = None,
) -> dict[str, Any]:
    total_moves = len(acc.all)
    eff = acc.effective
    eff_count = len(eff)
    confidence = _clamp(
        0.0 if eff_count < 2 else (eff_count - 1) / float(max(1, FULL_CONFIDENCE_SAMPLES - 1)),
        0.0,
        1.0,
    )

    if eff_count == 0:
        return {
            "side": side,
            "totalMoves": total_moves,
            "effectiveSamples": 0,
            "confidence": 0.0,
            "suspicionScore": 0,
            "humanLikenessScore": 100,
            "riskLevel": "INSUFFICIENT_DATA",
            "irwin": {
                "score": 0,
                "top1Rate": 0.0,
                "top2Rate": 0.0,
                "top3Rate": 0.0,
                "acplCp": 0.0,
                "medianCplCp": 0.0,
                "cplStdCp": 0.0,
                "zeroLossRate": 0.0,
                "avgEpLoss": 0.0,
                "criticalTop1Rate": 0.0,
                "criticalSampleCount": 0,
                "longestTop1Streak": 0,
                "lowClockTop1Rate": None,
            },
            "kaladin": {
                "score": 0,
                "meanThinkSec": 0.0,
                "thinkStdSec": 0.0,
                "timeCv": 0.0,
                "complexityCorrelation": 0.0,
                "flatTimingScore": 0.0,
                "cadenceClusterRatio": 0.0,
                "timeEntropy": 1.0,
                "midGameAccuracyJump": 0.0,
                "midGameTempoDrop": 0.0,
            },
            "irwinKaladinSynergyScore": 0,
            "synergyHits": 0,
            "synergyTriggered": False,
            "hasSnapshotData": False,
            "decisions": _compute_decision_metrics(()),
            "cohortAdjusted": _compute_cohort_adjusted(
                cohort_baseline=cohort_baseline,
                eff_count=0,
                confidence=0.0,
                acpl_cp=0.0,
                top3_rate=0.0,
                zero_loss_rate=0.0,
                flat_timing_score=0.0,
                decisions={"count": 0},
            ),
            "flags": [],
            "summary": "Chưa đủ nước đi ngoài khai cuộc để đánh giá Fair-Play.",
        }

    # 1. Irwin-inspired Engine Quality & Multi-PV Feature Vector
    top1_hits = 0
    top2_hits = 0
    top3_hits = 0
    zero_loss_hits = 0
    crit_total = 0
    crit_top1 = 0
    cur_streak = 0
    longest_streak = 0
    low_clock_total = 0
    low_clock_top1 = 0

    cpls: list[float] = []
    ep_losses: list[float] = []

    for s in eff:
        cpl = _clamp(s.cp_loss, 0.0, float(MAX_CPL_CLAMP))
        cpls.append(cpl)
        ep_losses.append(_clamp(s.ep_loss, 0.0, 1.0))
        is_top1 = (s.pv_rank == 1) if s.pv_rank is not None else (cpl <= 3.0)
        is_top2 = (s.pv_rank <= 2) if s.pv_rank is not None else (cpl <= 18.0)
        is_top3 = (s.pv_rank <= 3) if s.pv_rank is not None else (cpl <= 35.0)

        if is_top1:
            top1_hits += 1
            cur_streak += 1
            if cur_streak > longest_streak:
                longest_streak = cur_streak
        else:
            cur_streak = 0
        if is_top2:
            top2_hits += 1
        if is_top3:
            top3_hits += 1
        if cpl <= 8.0:
            zero_loss_hits += 1

        if bool(s.is_critical) if s.is_critical is not None else _is_critical_sample(s):
            crit_total += 1
            if is_top1:
                crit_top1 += 1
        if math.isfinite(s.clock_secs_left) and s.clock_secs_left <= 15.0:
            low_clock_total += 1
            if is_top1:
                low_clock_top1 += 1

    top1_rate = top1_hits / float(eff_count)
    top2_rate = top2_hits / float(eff_count)
    top3_rate = top3_hits / float(eff_count)
    zero_loss_rate = zero_loss_hits / float(eff_count)
    acpl_cp = _mean(cpls)
    median_cpl_cp = _median(cpls)
    cpl_std_cp = _std_dev(cpls, acpl_cp)
    avg_ep_loss = _mean(ep_losses)
    critical_top1_rate = (crit_top1 / float(crit_total)) if crit_total > 0 else top1_rate
    low_clock_top1_rate = (low_clock_top1 / float(low_clock_total)) if low_clock_total >= 2 else None

    irwin_logit = (
        IRWIN_BIAS
        + (top1_rate - 0.50) * IRWIN_W_TOP1
        + (top3_rate - 0.78) * IRWIN_W_TOP3
        + ((22.0 - acpl_cp) / 14.0) * IRWIN_W_ACPL
        + (zero_loss_rate - 0.45) * IRWIN_W_ZERO_LOSS
        + ((critical_top1_rate - 0.50) * IRWIN_W_CRITICAL if crit_total >= 2 else 0.0)
        + min(1.5, max(0.0, (longest_streak - 4) * IRWIN_W_STREAK))
        + (IRWIN_W_LOW_CLOCK if (low_clock_top1_rate is not None and low_clock_top1_rate >= 0.75) else 0.0)
    )
    irwin_score = _js_round(_clamp(_sigmoid(irwin_logit) * 100.0, 0.0, 100.0))

    # 2. Kaladin-inspired Behavioral / Time-Usage Anomaly Vector
    t_samples = acc.timing_samples
    times_sec = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in t_samples]
    complexities = [_compute_position_complexity(s) for s in t_samples]
    mean_think_sec = _mean(times_sec)
    think_std_sec = _std_dev(times_sec, mean_think_sec)
    time_cv = (think_std_sec / mean_think_sec) if mean_think_sec > 0.05 else 0.0
    complexity_corr = _pearson_correlation(complexities, times_sec)
    cadence_cluster_ratio = _compute_cadence_cluster_ratio(times_sec)
    time_entropy = _compute_time_entropy(times_sec)

    flat_timing_score = 0.0
    if len(t_samples) >= 6:
        cv_flat = _clamp((0.45 - time_cv) / 0.35, 0.0, 1.0)
        corr_flat = _clamp((0.18 - complexity_corr) / 0.38, 0.0, 1.0)
        ent_flat = _clamp((0.55 - time_entropy) / 0.40, 0.0, 1.0)
        flat_timing_score = _clamp(cv_flat * 0.48 + corr_flat * 0.30 + ent_flat * 0.22, 0.0, 1.0)
    elif len(t_samples) >= 3:
        flat_timing_score = _clamp((0.35 - time_cv) / 0.30, 0.0, 1.0) * 0.6

    mid_game_acc_jump = 0.0
    mid_game_tempo_drop = 0.0
    if eff_count >= 8:
        split = eff_count // 2
        first = eff[:split]
        second = eff[split:]
        r1 = sum(1 for s in first if ((s.pv_rank == 1) if s.pv_rank is not None else (s.cp_loss <= 3.0))) / float(max(1, len(first)))
        r2 = sum(1 for s in second if ((s.pv_rank == 1) if s.pv_rank is not None else (s.cp_loss <= 3.0))) / float(max(1, len(second)))
        mid_game_acc_jump = r2 - r1

        t1 = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in first]
        t2 = [_clamp(s.think_time_ms / 1000.0, 0.05, 180.0) for s in second]
        m1 = _mean(t1)
        m2 = _mean(t2)
        cv1 = (_std_dev(t1, m1) / m1) if m1 > 0.05 else 0.0
        cv2 = (_std_dev(t2, m2) / m2) if m2 > 0.05 else 0.0
        mid_game_tempo_drop = max(0.0, cv1 - cv2)

    kaladin_logit = (
        KALADIN_BIAS
        + flat_timing_score * KALADIN_W_FLAT
        + _clamp((cadence_cluster_ratio - 0.35) / 0.45, 0.0, 1.0) * KALADIN_W_CADENCE
        + _clamp((0.50 - time_entropy) / 0.40, 0.0, 1.0) * KALADIN_W_ENTROPY
        + (KALADIN_W_SHIFT if (mid_game_acc_jump >= 0.32 and mid_game_tempo_drop >= 0.12) else 0.0)
    )
    kaladin_score = (
        _js_round(_clamp(_sigmoid(kaladin_logit) * 100.0, 0.0, 100.0))
        if len(t_samples) >= 4
        else 12
    )

    # 3. Joint Non-Linear Irwin x Kaladin Cross-Interaction & Meta-Fusion
    snap_eff = [
        s if (s.complexity is not None and s.top1_uniqueness is not None) else build_move_feature_snapshot(s)
        for s in eff
    ]
    routine_times = [
        _clamp(s.think_time_ms / 1000.0, 0.05, 180.0)
        for s in snap_eff
        if s.has_timing_snapshot and float(s.complexity or 0.0) < 0.72
    ]
    routine_mean_sec = _mean(routine_times) if len(routine_times) >= 2 else (mean_think_sec if len(t_samples) >= 3 else 0.0)
    has_snapshot_data = any(s.has_timing_snapshot for s in snap_eff)
    synergy_score = 0
    synergy_hits = 0
    if has_snapshot_data:
        inst_scores = [compute_instant_synergy(s, routine_mean_sec) for s in snap_eff]
        synergy_hits = sum(1 for v in inst_scores if v >= 0.35)
        mean_inst = _mean(inst_scores)
        top3_mean = _mean(sorted(inst_scores, reverse=True)[:3])
        raw_syn = _clamp(mean_inst * 1.45 + top3_mean * 0.72 + min(0.35, synergy_hits * 0.08), 0.0, 1.0)
        synergy_score = _js_round(raw_syn * 100.0)
    synergy_triggered = has_snapshot_data and synergy_score >= SYNERGY_ALERT_THRESHOLD

    synergy_bonus = (
        min(18.0, ((irwin_score - 50) * (kaladin_score - 45)) / 140.0)
        if (irwin_score >= 60 and kaladin_score >= 55)
        else 0.0
    )
    cross_term = (synergy_score / 100.0) * (SYNERGY_FUSION_WEIGHT * 100.0) if has_snapshot_data else 0.0
    # Smooth linear ramp: Kaladin 65 -> 85 slides weight 0.15 -> 0.30 (catches flat Alt-Tab bots without dragging humans)
    kal_ramp = _clamp((kaladin_score - KALADIN_GATE_LOW) / float(KALADIN_GATE_HIGH - KALADIN_GATE_LOW), 0.0, 1.0)
    w_kal = FUSION_KALADIN_WEIGHT + (FUSION_KALADIN_WEIGHT_MAX - FUSION_KALADIN_WEIGHT) * kal_ramp
    w_irw = 1.0 - w_kal
    raw_composite = irwin_score * w_irw + kaladin_score * w_kal + synergy_bonus + cross_term
    dampened = raw_composite * (0.35 + 0.65 * confidence)
    suspicion_score = _js_round(_clamp(dampened, 0.0, 100.0))
    human_likeness_score = 100 - suspicion_score

    if eff_count < MIN_SAMPLES_FOR_VERDICT:
        risk_level = "INSUFFICIENT_DATA"
    elif suspicion_score >= RISK_HIGH_THRESHOLD:
        risk_level = "HIGH"
    elif suspicion_score >= RISK_ELEVATED_THRESHOLD:
        risk_level = "ELEVATED"
    elif suspicion_score >= RISK_MODERATE_THRESHOLD:
        risk_level = "MODERATE"
    else:
        risk_level = "LOW"

    # 4. Explainable Breakdown Flags
    flags: list[dict[str, str]] = []
    if eff_count >= MIN_SAMPLES_FOR_VERDICT and top1_rate >= 0.78:
        flags.append({
            "code": "HIGH_TOP1_MATCH",
            "source": "irwin",
            "severity": "high" if top1_rate >= 0.88 else "warn",
            "label": "Top-1 PV match cao",
            "detail": f"{_js_round(top1_rate * 100)}% nước trùng lựa chọn số 1 của engine.",
        })
    if eff_count >= MIN_SAMPLES_FOR_VERDICT and acpl_cp <= 16.0:
        flags.append({
            "code": "LOW_ACPL",
            "source": "irwin",
            "severity": "high" if acpl_cp <= 10.0 else "warn",
            "label": "ACPL cực thấp",
            "detail": f"Tổn thất trung bình chỉ {acpl_cp:.1f} cp/nước.",
        })
    if crit_total >= 3 and critical_top1_rate >= 0.80:
        flags.append({
            "code": "CRITICAL_PRECISION",
            "source": "irwin",
            "severity": "high",
            "label": "Chính xác ở thế cờ nút thắt",
            "detail": f"{crit_top1}/{crit_total} vị trí quan trọng đi đúng nước duy nhất.",
        })
    if longest_streak >= 6:
        flags.append({
            "code": "LONG_ENGINE_STREAK",
            "source": "irwin",
            "severity": "high" if longest_streak >= 9 else "warn",
            "label": "Chuỗi khớp PV1 dài",
            "detail": f"{longest_streak} nước liên tiếp khớp tuyệt đối engine.",
        })
    if len(t_samples) >= 6 and time_cv <= 0.24:
        flags.append({
            "code": "FLAT_TIME_USAGE",
            "source": "kaladin",
            "severity": "high" if time_cv <= 0.14 else "warn",
            "label": "Nhịp thời gian phẳng",
            "detail": f"CV {time_cv:.2f} — thời gian đi đều bất thường giữa thế dễ và khó.",
        })
    if len(t_samples) >= 8 and complexity_corr <= 0.05:
        flags.append({
            "code": "ZERO_COMPLEXITY_SCALING",
            "source": "kaladin",
            "severity": "warn",
            "label": "Không tỷ lệ với độ phức tạp",
            "detail": f"Hệ số tương quan r = {complexity_corr:.2f}.",
        })
    if len(t_samples) >= 6 and cadence_cluster_ratio >= 0.65:
        flags.append({
            "code": "CADENCE_CLUSTERING",
            "source": "kaladin",
            "severity": "high" if cadence_cluster_ratio >= 0.80 else "warn",
            "label": "Cụm nhịp cơ học",
            "detail": f"{_js_round(cadence_cluster_ratio * 100)}% nước dồn trong cửa sổ ±0.45s.",
        })
    if eff_count >= 8 and mid_game_acc_jump >= 0.35:
        flags.append({
            "code": "MIDGAME_ENGINE_SHIFT",
            "source": "hybrid",
            "severity": "high",
            "label": "Nhảy vọt độ chính xác giữa ván",
            "detail": f"Tỷ lệ Top-1 tăng +{_js_round(mid_game_acc_jump * 100)}% ở nửa sau ván đấu.",
        })
    if low_clock_top1_rate is not None and low_clock_top1_rate >= 0.82 and low_clock_total >= 3:
        flags.append({
            "code": "LOW_CLOCK_PRECISION",
            "source": "hybrid",
            "severity": "warn",
            "label": "Quá chính xác khi cạn giờ (<15s)",
            "detail": f"{_js_round(low_clock_top1_rate * 100)}% Top-1 trong áp lực đồng hồ.",
        })
    if synergy_triggered:
        flags.append({
            "code": "CRITICAL_SPEED_SYNERGY",
            "source": "hybrid",
            "severity": "high" if synergy_score >= 65 else "warn",
            "label": "Tương tác PV1 × Tốc độ bất thường",
            "detail": f"Synergy {synergy_score}/100 ({synergy_hits} nước phức tạp đi đúng duy nhất quá nhanh).",
        })

    if risk_level == "INSUFFICIENT_DATA":
        summary = f"Đang thu thập mẫu ({eff_count}/{MIN_SAMPLES_FOR_VERDICT} nước ngoài khai cuộc)."
    elif risk_level == "HIGH":
        summary = f"Nghi vấn cao ({suspicion_score}%) — khớp cả chất lượng PV kiểu Irwin lẫn nhịp thời gian kiểu Kaladin."
    elif risk_level == "ELEVATED":
        summary = f"Cảnh báo tăng cao ({suspicion_score}%) — xuất hiện nhiều chỉ dấu vượt ngưỡng người thật."
    elif risk_level == "MODERATE":
        summary = f"Theo dõi ({suspicion_score}%) — có một vài chuỗi đi chuẩn hoặc nhịp thời gian khá đều."
    else:
        summary = f"Chơi tự nhiên ({human_likeness_score}% giống người) — biến thiên CPL và nhịp thời gian hợp lý."

    decisions = _compute_decision_metrics(eff)
    cohort_adjusted = _compute_cohort_adjusted(
        cohort_baseline=cohort_baseline,
        eff_count=eff_count,
        confidence=confidence,
        acpl_cp=acpl_cp,
        top3_rate=top3_rate,
        zero_loss_rate=zero_loss_rate,
        flat_timing_score=flat_timing_score,
        decisions=decisions,
    )

    return {
        "side": side,
        "totalMoves": total_moves,
        "effectiveSamples": eff_count,
        "confidence": _round_to(confidence, 3),
        "suspicionScore": suspicion_score,
        "humanLikenessScore": human_likeness_score,
        "riskLevel": risk_level,
        "irwin": {
            "score": irwin_score,
            "top1Rate": _round_to(top1_rate, 3),
            "top2Rate": _round_to(top2_rate, 3),
            "top3Rate": _round_to(top3_rate, 3),
            "acplCp": _round_to(acpl_cp, 1),
            "medianCplCp": _round_to(median_cpl_cp, 1),
            "cplStdCp": _round_to(cpl_std_cp, 1),
            "zeroLossRate": _round_to(zero_loss_rate, 3),
            "avgEpLoss": _round_to(avg_ep_loss, 3),
            "criticalTop1Rate": _round_to(critical_top1_rate, 3),
            "criticalSampleCount": crit_total,
            "longestTop1Streak": longest_streak,
            "lowClockTop1Rate": None if low_clock_top1_rate is None else _round_to(low_clock_top1_rate, 3),
        },
        "kaladin": {
            "score": kaladin_score,
            "meanThinkSec": _round_to(mean_think_sec, 2),
            "thinkStdSec": _round_to(think_std_sec, 2),
            "timeCv": _round_to(time_cv, 3),
            "complexityCorrelation": _round_to(complexity_corr, 3),
            "flatTimingScore": _round_to(flat_timing_score, 3),
            "cadenceClusterRatio": _round_to(cadence_cluster_ratio, 3),
            "timeEntropy": _round_to(time_entropy, 3),
            "midGameAccuracyJump": _round_to(mid_game_acc_jump, 3),
            "midGameTempoDrop": _round_to(mid_game_tempo_drop, 3),
        },
        "irwinKaladinSynergyScore": synergy_score,
        "synergyHits": synergy_hits,
        "synergyTriggered": synergy_triggered,
        "hasSnapshotData": has_snapshot_data,
        "decisions": decisions,
        "cohortAdjusted": cohort_adjusted,
        "flags": flags,
        "summary": summary,
    }


class FairPlayMonitor:
    """Thread-light O(1) incremental fair-play monitor mirrored 1:1 with TS FairPlayMonitor."""

    def __init__(self, match_id: str = "init"):
        self._match_id: str = str(match_id)
        self._sides: dict[str, _SideAccumulator] = {
            "player": _SideAccumulator(),
            "bot": _SideAccumulator(),
        }
        self._cohort_baseline: dict[str, Any] | None = None
        self._cached_snapshot: dict[str, Any] | None = None

    def set_cohort_baseline(self, cohort_baseline: dict[str, Any] | None) -> None:
        """Attach optional Elo x TimeControl cohort baseline for Elo-relative unusualness scoring."""
        prev_key = (self._cohort_baseline or {}).get("cohort") if isinstance(self._cohort_baseline, dict) else None
        next_key = (cohort_baseline or {}).get("cohort") if isinstance(cohort_baseline, dict) else None
        self._cohort_baseline = dict(cohort_baseline) if isinstance(cohort_baseline, dict) else None
        if prev_key != next_key:
            self._cached_snapshot = None

    def get_match_id(self) -> str:
        return self._match_id

    def reset(self, match_id: str) -> dict[str, Any]:
        self._match_id = str(match_id)
        self._sides = {
            "player": _SideAccumulator(),
            "bot": _SideAccumulator(),
        }
        self._cached_snapshot = None
        return self.snapshot()

    def record_move(self, sample: FairPlayMoveSample | dict[str, Any]) -> dict[str, Any]:
        if isinstance(sample, dict):
            s = FairPlayMoveSample(
                ply=int(sample.get("ply", 0)),
                move_number=int(sample.get("move_number", sample.get("moveNumber", 1))),
                side=str(sample.get("side", "player")),
                san=str(sample.get("san", "")),
                uci=str(sample.get("uci", "")),
                think_time_ms=float(sample.get("think_time_ms", sample.get("thinkTimeMs", 0.0))),
                clock_secs_left=float(sample.get("clock_secs_left", sample.get("clockSecsLeft", 180.0))),
                phase=str(sample.get("phase", "MIDDLEGAME")),
                legal_move_count=int(sample.get("legal_move_count", sample.get("legalMoveCount", 20))),
                tension=float(sample.get("tension", 0.3)),
                pv_rank=sample.get("pv_rank", sample.get("pvRank")),
                cp_loss=float(sample.get("cp_loss", sample.get("cpLoss", 0.0))),
                ep_loss=float(sample.get("ep_loss", sample.get("epLoss", 0.0))),
                pv1_gap_cp=float(sample.get("pv1_gap_cp", sample.get("pv1GapCp", 0.0))),
                is_book=bool(sample.get("is_book", sample.get("isBook", False))),
                is_recapture=bool(sample.get("is_recapture", sample.get("isRecapture", False))),
                in_check=bool(sample.get("in_check", sample.get("inCheck", False))),
                complexity=sample.get("complexity"),
                is_critical=sample.get("is_critical", sample.get("isCritical")),
                is_forced=sample.get("is_forced", sample.get("isForced")),
                is_mate_in_1=bool(sample.get("is_mate_in_1", sample.get("isMateIn1", False))),
                top1_uniqueness=sample.get("top1_uniqueness", sample.get("top1Uniqueness")),
                has_timing_snapshot=bool(sample.get("has_timing_snapshot", sample.get("hasTimingSnapshot", False))),
                abs_eval_cp=sample.get("abs_eval_cp", sample.get("absEvalCp")),
            )
        else:
            s = sample

        acc = self._sides.get(s.side)
        if acc is None:
            return self.snapshot()
        acc.all.append(s)

        is_forced = bool(s.is_forced) if s.is_forced is not None else (s.legal_move_count <= 1)
        if (not s.is_book) and (not is_forced):
            acc.effective.append(s)
        if (not is_forced) and s.think_time_ms > 0.0 and math.isfinite(s.think_time_ms):
            acc.timing_samples.append(s)

        self._cached_snapshot = None
        return self.snapshot()

    def pop_moves(self, count: int) -> dict[str, Any]:
        remove_count = max(0, int(count))
        if remove_count == 0:
            return self.snapshot()
        combined = sorted(
            [*self._sides["player"].all, *self._sides["bot"].all],
            key=lambda x: x.ply,
        )
        keep = combined[: max(0, len(combined) - remove_count)]
        saved_id = self._match_id
        self.reset(saved_id)
        for s in keep:
            self.record_move(s)
        return self.snapshot()

    def snapshot(self) -> dict[str, Any]:
        if self._cached_snapshot is not None:
            return self._cached_snapshot
        snap = {
            "matchId": self._match_id,
            "updatedAtMs": int(time.time() * 1000),
            "player": _evaluate_side("player", self._sides["player"], self._cohort_baseline),
            "bot": _evaluate_side("bot", self._sides["bot"], self._cohort_baseline),
        }
        self._cached_snapshot = snap
        return snap


def build_fair_play_sample_from_analysis(
    *,
    ply: int,
    move_number: int,
    side: str,
    san: str,
    uci: str,
    think_time_ms: float,
    clock_secs_left: float,
    phase: str,
    legal_move_count: int,
    tension: float,
    in_check: bool,
    is_book: bool,
    is_recapture: bool,
    candidates: Sequence[dict[str, Any]],
    cp_loss_pawns: float,
    ep_loss: float,
    is_mate_in_1: bool = False,
    abs_eval_cp: float | None = None,
) -> FairPlayMoveSample:
    pv_rank: int | None = None
    for idx, c in enumerate(candidates):
        c_uci = c.get("uci") if isinstance(c, dict) else getattr(getattr(c, "move", None), "uci", lambda: "")()
        if str(c_uci or "").lower() == str(uci or "").lower():
            pv_rank = idx + 1
            break

    pv1_gap_cp = 0.0
    if len(candidates) >= 2:
        c0, c1 = candidates[0], candidates[1]
        e0 = float(c0.get("myEval", 0.0) if isinstance(c0, dict) else getattr(c0, "eval_white", 0.0))
        e1 = float(c1.get("myEval", 0.0) if isinstance(c1, dict) else getattr(c1, "eval_white", 0.0))
        pv1_gap_cp = float(max(0, _js_round(abs(e0 - e1) * 100.0)))

    return build_move_feature_snapshot(
        FairPlayMoveSample(
            ply=int(ply),
            move_number=int(move_number),
            side=str(side),
            san=str(san),
            uci=str(uci),
            think_time_ms=float(max(50, _js_round(think_time_ms))),
            clock_secs_left=float(max(0.0, clock_secs_left)) if math.isfinite(clock_secs_left) else 180.0,
            phase=str(phase).upper(),
            legal_move_count=max(1, int(legal_move_count)),
            tension=_clamp(tension, 0.0, 1.0),
            pv_rank=pv_rank,
            cp_loss=float(max(0, _js_round(cp_loss_pawns * 100.0))),
            ep_loss=_clamp(ep_loss, 0.0, 1.0),
            pv1_gap_cp=pv1_gap_cp,
            is_book=bool(is_book),
            is_recapture=bool(is_recapture),
            in_check=bool(in_check),
            is_mate_in_1=bool(is_mate_in_1),
            abs_eval_cp=abs_eval_cp,
        ),
        explicit_has_timing=True,
    )
