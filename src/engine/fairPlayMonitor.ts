/**
 * fairPlayMonitor.ts — Real-Time Automated Suspicion / Fair-Play Scoring Engine
 *
 * Pure TypeScript, zero-dependency, O(1) incremental module inspired by:
 *   1. clarkerubber/irwin  — Engine multi-PV rank matching, centipawn loss distribution,
 *                            critical-position precision, and logistic meta-scoring.
 *   2. lichess-org/kaladin — Engine-independent behavioral/timing insights: time-usage
 *                            flatness (CV & entropy), complexity-vs-time correlation,
 *                            mechanical cadence clustering, and mid-game shift detection.
 *
 * Strictly isolated per match via `reset(matchId)` and never blocks UI/game loops.
 */

import type { GamePhase } from './chessCore';

export type FairPlaySide = 'player' | 'bot';
export type FairPlayRiskLevel = 'INSUFFICIENT_DATA' | 'LOW' | 'MODERATE' | 'ELEVATED' | 'HIGH';

export interface FairPlayMoveSample {
  ply: number;
  moveNumber: number;
  side: FairPlaySide;
  san: string;
  uci: string;
  /** Time spent thinking before playing this move (milliseconds). */
  thinkTimeMs: number;
  /** Position clock remaining right before this move (seconds). */
  clockSecsLeft: number;
  phase: GamePhase;
  legalMoveCount: number;
  /** Tension score [0..1] from PositionAnalysis. */
  tension: number;
  /** 1-based rank of played move inside engine MultiPV list (null if outside returned PVs). */
  pvRank: number | null;
  /** Centipawn loss relative to PV1 (>= 0, in centipawns, e.g. 0 = exact engine best). */
  cpLoss: number;
  /** Expected-points loss [0..1]. */
  epLoss: number;
  /** Gap between PV1 and PV2 in centipawns (measures move uniqueness / criticality). */
  pv1GapCp: number;
  /** Whether the move was a known opening book line. */
  isBook: boolean;
  /** Whether it was an obvious recapture onto the opponent's last destination square. */
  isRecapture: boolean;
  /** Whether the move was played while in check. */
  inCheck: boolean;
  /** Optional Phase 1 unified snapshot fields (omitted by legacy callers -> synergy defaults to 0). */
  complexity?: number;
  isCritical?: boolean;
  isForced?: boolean;
  isMateIn1?: boolean;
  top1Uniqueness?: number;
  hasTimingSnapshot?: boolean;
  /** Optional absolute position evaluation in centipawns (excludes >= 600cp garbage time from decisions). */
  absEvalCp?: number;
}

export interface DecisionMetrics {
  count: number;
  top1Rate: number;
  top2Rate: number;
  top3Rate: number;
  acplCp: number;
  lichessAccuracy: number;
}

export interface CohortExpectedBaseline {
  cohort: string;
  label?: string;
  medianAcplCp?: number;
  madAcplCp?: number;
  medianTop3ProxyRate?: number;
  madTop3ProxyRate?: number;
  medianZeroLossRate?: number;
  madZeroLossRate?: number;
  medianFlatTiming?: number;
  madFlatTiming?: number;
  medianTimeCv?: number;
}

export interface CohortAdjustedMetrics {
  cohort: string;
  label: string;
  usedDecisions: boolean;
  zAcpl: number;
  zTop3: number;
  zZeroLoss: number;
  zFlatTiming: number;
  unusualness: number;
  suspicionScore: number;
  verdict: 'INSUFFICIENT_DATA' | 'NORMAL' | 'WATCH' | 'UNUSUAL';
}

/** Unified per-move feature snapshot extracted once per ply in O(1). */
export interface MoveFeatureSnapshot extends FairPlayMoveSample {
  complexity: number;
  isCritical: boolean;
  isForced: boolean;
  isMateIn1: boolean;
  top1Uniqueness: number;
  hasTimingSnapshot: boolean;
}

export interface IrwinMetrics {
  /** Sub-score [0..100] measuring engine-like move quality (higher = more suspicious). */
  score: number;
  /** Exact PV1 match rate [0..1] across non-book, non-forced moves. */
  top1Rate: number;
  /** Top-2 PV match rate [0..1]. */
  top2Rate: number;
  /** Top-3 PV match rate [0..1]. */
  top3Rate: number;
  /** Mean centipawn loss (clamped). */
  acplCp: number;
  /** Median centipawn loss. */
  medianCplCp: number;
  /** Standard deviation of centipawn loss. */
  cplStdCp: number;
  /** Share of near-zero-loss moves (<= 8 cp) [0..1]. */
  zeroLossRate: number;
  /** Mean expected-points loss [0..1]. */
  avgEpLoss: number;
  /** Exact Top-1 rate on critical positions (unique best move / high tension) [0..1]. */
  criticalTop1Rate: number;
  /** Number of critical positions observed. */
  criticalSampleCount: number;
  /** Longest consecutive streak of non-forced PV1 engine matches. */
  longestTop1Streak: number;
  /** High-precision accuracy while under time scramble (< 15s) [0..1] or null if none. */
  lowClockTop1Rate: number | null;
}

export interface KaladinMetrics {
  /** Sub-score [0..100] measuring non-human timing / behavioral anomalies (higher = more suspicious). */
  score: number;
  /** Mean think time in seconds. */
  meanThinkSec: number;
  /** Standard deviation of think time in seconds. */
  thinkStdSec: number;
  /** Coefficient of variation (std / mean). Low CV implies flat, mechanical timing. */
  timeCv: number;
  /** Pearson correlation [-1..1] between position complexity and think time. */
  complexityCorrelation: number;
  /** Flatness score [0..1]: high when simple and complex moves take nearly identical time. */
  flatTimingScore: number;
  /** Largest fraction of moves falling inside a tight +/- 0.45s band [0..1]. */
  cadenceClusterRatio: number;
  /** Normalized Shannon entropy [0..1] of quantized thinking-time buckets. */
  timeEntropy: number;
  /** Difference in PV1 rate between second half and first half (detects mid-game engine toggle). */
  midGameAccuracyJump: number;
  /** Difference in mean think time ratio indicating sudden flat copy-tempo. */
  midGameTempoDrop: number;
}

export interface FairPlayFlag {
  code:
    | 'HIGH_TOP1_MATCH'
    | 'LOW_ACPL'
    | 'CRITICAL_PRECISION'
    | 'LONG_ENGINE_STREAK'
    | 'FLAT_TIME_USAGE'
    | 'ZERO_COMPLEXITY_SCALING'
    | 'CADENCE_CLUSTERING'
    | 'MIDGAME_ENGINE_SHIFT'
    | 'LOW_CLOCK_PRECISION'
    | 'CRITICAL_SPEED_SYNERGY';
  source: 'irwin' | 'kaladin' | 'hybrid';
  severity: 'info' | 'warn' | 'high';
  label: string;
  detail: string;
}

export interface SideFairPlayReport {
  side: FairPlaySide;
  totalMoves: number;
  /** Non-book, non-forced moves analyzed for move-quality signals. */
  effectiveSamples: number;
  /** Data sufficiency factor [0..1]. */
  confidence: number;
  /** Composite suspicion probability score [0..100] (higher = more engine-like). */
  suspicionScore: number;
  /** Mirror score [0..100] = 100 - suspicionScore (higher = more human-like). */
  humanLikenessScore: number;
  riskLevel: FairPlayRiskLevel;
  irwin: IrwinMetrics;
  kaladin: KaladinMetrics;
  /** Joint non-linear Irwin x Kaladin cross-interaction score [0..100] (0 when snapshot timing fields absent). */
  irwinKaladinSynergyScore: number;
  synergyHits: number;
  synergyTriggered: boolean;
  hasSnapshotData: boolean;
  decisions: DecisionMetrics;
  cohortAdjusted: CohortAdjustedMetrics | null;
  flags: FairPlayFlag[];
  summary: string;
}

export interface MatchFairPlaySnapshot {
  matchId: string;
  updatedAtMs: number;
  player: SideFairPlayReport;
  bot: SideFairPlayReport;
}

export const MIN_SAMPLES_FOR_VERDICT = 6;
export const FULL_CONFIDENCE_SAMPLES = 18;
export const MAX_CPL_CLAMP = 600;
export const TIME_BUCKET_EDGES_SEC: readonly number[] = [0.6, 1.2, 2.0, 3.2, 5.0, 8.0, 14.0, 25.0];

export const IRWIN_BIAS = -0.4801;
export const IRWIN_W_TOP1 = 1.3317;
export const IRWIN_W_TOP3 = 2.3826;
export const IRWIN_W_ACPL = 0.0339;
export const IRWIN_W_ZERO_LOSS = 0.0452;
export const IRWIN_W_CRITICAL = 0.5144;
export const IRWIN_W_STREAK = 0.1316;
export const IRWIN_W_LOW_CLOCK = 0.2645;

export const KALADIN_BIAS = -2.35;
export const KALADIN_W_FLAT = 3.1;
export const KALADIN_W_CADENCE = 1.9;
export const KALADIN_W_ENTROPY = 1.0;
export const KALADIN_W_SHIFT = 1.35;

export const FUSION_IRWIN_WEIGHT = 0.85;
export const FUSION_KALADIN_WEIGHT = 0.15;
export const FUSION_KALADIN_WEIGHT_MAX = 0.30;
export const KALADIN_GATE_LOW = 65;
export const KALADIN_GATE_HIGH = 85;
export const SYNERGY_MIN_COMPLEXITY = 0.42;
export const SYNERGY_MIN_GAP_CP = 35;
export const SYNERGY_GAP_SCALE_CP = 120;
export const SYNERGY_FAST_THRESHOLD_SEC = 2.8;
export const SYNERGY_SPEED_RATIO_REF = 0.72;
export const SYNERGY_FUSION_WEIGHT = 0.18;
export const SYNERGY_ALERT_THRESHOLD = 40;
export const RISK_HIGH_THRESHOLD = 72;
export const RISK_ELEVATED_THRESHOLD = 54;
export const RISK_MODERATE_THRESHOLD = 36;

export const DECISION_MIN_LEGAL_MOVES = 4;
export const DECISION_MAX_ABS_EVAL_CP = 600;
export const LICHESS_ACC_A = 103.1668;
export const LICHESS_ACC_K = 0.04354;
export const LICHESS_ACC_B = 3.1669;
export const UNUSUALNESS_NORMAL_MAX = 1.5;
export const UNUSUALNESS_UNUSUAL_MIN = 2.2;
export const UNUSUALNESS_W_ACPL = 0.45;
export const UNUSUALNESS_W_TOP3 = 0.25;
export const UNUSUALNESS_W_ZERO_LOSS = 0.15;
export const UNUSUALNESS_W_FLAT = 0.35;

function clamp(v: number, lo: number, hi: number): number {
  if (!Number.isFinite(v)) return lo;
  return Math.max(lo, Math.min(hi, v));
}

function sigmoid(z: number): number {
  if (z >= 20) return 1;
  if (z <= -20) return 0;
  return 1 / (1 + Math.exp(-z));
}

function mean(arr: number[]): number {
  if (arr.length === 0) return 0;
  let s = 0;
  for (let i = 0; i < arr.length; i++) s += arr[i];
  return s / arr.length;
}

function stdDev(arr: number[], mu: number): number {
  if (arr.length < 2) return 0;
  let s = 0;
  for (let i = 0; i < arr.length; i++) {
    const d = arr[i] - mu;
    s += d * d;
  }
  return Math.sqrt(s / arr.length);
}

function median(arr: number[]): number {
  if (arr.length === 0) return 0;
  const sorted = [...arr].sort((a, b) => a - b);
  const mid = sorted.length >> 1;
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) * 0.5;
}

function pearsonCorrelation(xs: number[], ys: number[]): number {
  const n = Math.min(xs.length, ys.length);
  if (n < 4) return 0;
  const mx = mean(xs.slice(0, n));
  const my = mean(ys.slice(0, n));
  let num = 0;
  let dx2 = 0;
  let dy2 = 0;
  for (let i = 0; i < n; i++) {
    const dx = xs[i] - mx;
    const dy = ys[i] - my;
    num += dx * dy;
    dx2 += dx * dx;
    dy2 += dy * dy;
  }
  const denom = Math.sqrt(dx2 * dy2);
  if (denom < 1e-6) return 0;
  return clamp(num / denom, -1, 1);
}

function computePositionComplexity(sample: FairPlayMoveSample): number {
  let c = 0.25;
  c += clamp((sample.legalMoveCount - 6) / 38, 0, 1) * 0.35;
  c += clamp(sample.tension, 0, 1) * 0.35;
  if (sample.phase === 'MIDDLEGAME') c += 0.18;
  else if (sample.phase === 'ENDGAME') c += 0.08;
  if (sample.pv1GapCp >= 75) c += 0.16;
  if (sample.inCheck) c += 0.08;
  if (sample.isRecapture) c *= 0.28;
  if (sample.isBook) c *= 0.2;
  return clamp(c, 0, 1.25);
}

function isCriticalSample(sample: FairPlayMoveSample): boolean {
  if (sample.isBook || sample.isRecapture || sample.legalMoveCount < 5) return false;
  return sample.pv1GapCp >= 70 || (sample.tension >= 0.45 && sample.phase !== 'OPENING');
}

function roundTo(x: number, decimals: number): number {
  const scale = 10 ** decimals;
  const v = Math.round(x * scale) / scale;
  return v === 0 ? 0 : v;
}

function computeTop1Uniqueness(sample: FairPlayMoveSample, isForced: boolean): number {
  if (sample.isBook || sample.isRecapture || isForced || sample.legalMoveCount < 4) return 0;
  const isTop1 = sample.pvRank !== null ? sample.pvRank === 1 : clamp(sample.cpLoss, 0, MAX_CPL_CLAMP) <= 3;
  if (!isTop1) return 0;
  const gapNorm = clamp((sample.pv1GapCp - 15) / SYNERGY_GAP_SCALE_CP, 0, 1);
  const tenNorm = sample.tension >= 0.55 ? clamp((sample.tension - 0.35) / 0.55, 0, 1) : 0;
  return roundTo(clamp(Math.max(gapNorm, tenNorm), 0, 1), 4);
}

/**
 * Phase 1: Single-pass O(1) MoveFeatureSnapshot extractor shared by
 * FairPlayMonitor and Shiro's closed-loop self-modulation pipeline.
 * Legacy callers omitting `hasTimingSnapshot` keep `hasTimingSnapshot=false`
 * so legacy baselines remain untouched.
 */
export function buildMoveFeatureSnapshot(
  sample: FairPlayMoveSample,
  explicitHasTiming?: boolean
): MoveFeatureSnapshot {
  const legalMoveCount = Math.max(1, Math.round(sample.legalMoveCount || 1));
  const tension = clamp(sample.tension, 0, 1);
  const cpLoss = clamp(sample.cpLoss, 0, MAX_CPL_CLAMP);
  const epLoss = clamp(sample.epLoss, 0, 1);
  const pv1GapCp = Math.max(0, Number.isFinite(sample.pv1GapCp) ? sample.pv1GapCp : 0);
  const thinkTimeMs = Number.isFinite(sample.thinkTimeMs) ? clamp(sample.thinkTimeMs, 0, 180000) : 0;
  const clockSecsLeft = Number.isFinite(sample.clockSecsLeft) ? clamp(sample.clockSecsLeft, 0, 36000) : 180;
  const isForced = sample.isForced !== undefined ? Boolean(sample.isForced) : legalMoveCount <= 1;
  const isMateIn1 = Boolean(sample.isMateIn1) || (sample.san.endsWith('#') && cpLoss <= 1);
  const normalized: FairPlayMoveSample = {
    ...sample,
    legalMoveCount,
    tension,
    cpLoss,
    epLoss,
    pv1GapCp,
    thinkTimeMs,
    clockSecsLeft,
    isBook: Boolean(sample.isBook),
    isRecapture: Boolean(sample.isRecapture),
    inCheck: Boolean(sample.inCheck),
  };
  const complexity =
    sample.complexity !== undefined && Number.isFinite(sample.complexity)
      ? roundTo(clamp(sample.complexity, 0, 1.25), 4)
      : roundTo(computePositionComplexity(normalized), 4);
  const isCritical =
    sample.isCritical !== undefined ? Boolean(sample.isCritical) : isCriticalSample(normalized);
  const hasTimingSnapshot =
    explicitHasTiming !== undefined
      ? Boolean(explicitHasTiming) && thinkTimeMs > 0
      : Boolean(sample.hasTimingSnapshot) && thinkTimeMs > 0;
  const top1Uniqueness =
    sample.top1Uniqueness !== undefined && Number.isFinite(sample.top1Uniqueness)
      ? roundTo(clamp(sample.top1Uniqueness, 0, 1), 4)
      : computeTop1Uniqueness(normalized, isForced);
  return {
    ...normalized,
    complexity,
    isCritical,
    isForced,
    isMateIn1,
    top1Uniqueness,
    hasTimingSnapshot,
  };
}

/** Instantaneous complexity x top1_uniqueness x speed_anomaly score [0..1]. */
export function computeInstantSynergy(snap: MoveFeatureSnapshot, routineMeanSec: number): number {
  if (
    !snap.hasTimingSnapshot ||
    snap.isBook ||
    snap.isRecapture ||
    snap.isForced ||
    snap.isMateIn1 ||
    snap.legalMoveCount < 4
  ) {
    return 0;
  }
  if (snap.complexity < SYNERGY_MIN_COMPLEXITY) return 0;
  const snapIsTop1 = snap.pvRank !== null ? snap.pvRank === 1 : snap.cpLoss <= 3;
  if (!snapIsTop1 || snap.cpLoss > 12) return 0;
  if (snap.pv1GapCp < SYNERGY_MIN_GAP_CP && snap.tension < 0.55) return 0;

  const compNorm = clamp(
    (snap.complexity - SYNERGY_MIN_COMPLEXITY) / (1.05 - SYNERGY_MIN_COMPLEXITY),
    0,
    1
  );
  const uniqNorm = clamp(snap.top1Uniqueness, 0, 1);
  if (compNorm <= 0 || uniqNorm <= 0) return 0;

  const thinkSec = clamp(snap.thinkTimeMs / 1000, 0.05, 180);
  const absSpeedAnom = clamp(
    (SYNERGY_FAST_THRESHOLD_SEC - thinkSec) / (SYNERGY_FAST_THRESHOLD_SEC - 0.35),
    0,
    1
  );
  const relSpeedAnom =
    routineMeanSec > 0.25 ? clamp((SYNERGY_SPEED_RATIO_REF - thinkSec / routineMeanSec) / 0.55, 0, 1) : 0;
  const flatCritAnom =
    routineMeanSec >= 1.5 && Math.abs(thinkSec - routineMeanSec) <= 0.45 && snap.complexity >= 0.72
      ? 0.55
      : 0;
  const speedAnom = clamp(Math.max(absSpeedAnom, relSpeedAnom, flatCritAnom), 0, 1);
  return roundTo(clamp(compNorm * uniqNorm * speedAnom, 0, 1), 4);
}

function computeCadenceClusterRatio(timesSec: number[]): number {
  const n = timesSec.length;
  if (n < 4) return 0;
  const halfWindow = 0.45;
  let bestCount = 0;
  for (let i = 0; i < n; i++) {
    const center = timesSec[i];
    let cnt = 0;
    for (let j = 0; j < n; j++) {
      if (Math.abs(timesSec[j] - center) <= halfWindow) cnt++;
    }
    if (cnt > bestCount) bestCount = cnt;
  }
  return bestCount / n;
}

function computeTimeEntropy(timesSec: number[]): number {
  const n = timesSec.length;
  if (n < 3) return 1;
  const counts = new Array<number>(TIME_BUCKET_EDGES_SEC.length + 1).fill(0);
  for (const t of timesSec) {
    let b = TIME_BUCKET_EDGES_SEC.length;
    for (let i = 0; i < TIME_BUCKET_EDGES_SEC.length; i++) {
      if (t < TIME_BUCKET_EDGES_SEC[i]) {
        b = i;
        break;
      }
    }
    counts[b]++;
  }
  let h = 0;
  for (const c of counts) {
    if (c === 0) continue;
    const p = c / n;
    h -= p * Math.log2(p);
  }
  const maxH = Math.log2(counts.length);
  return maxH > 0 ? clamp(h / maxH, 0, 1) : 1;
}

interface SideAccumulator {
  all: FairPlayMoveSample[];
  effective: FairPlayMoveSample[];
  timingSamples: FairPlayMoveSample[];
}

function createAccumulator(): SideAccumulator {
  return { all: [], effective: [], timingSamples: [] };
}

export function isDecisionSample(sample: FairPlayMoveSample): boolean {
  const legalCnt = Math.trunc(sample.legalMoveCount || 0);
  const isForced = sample.isForced !== undefined ? Boolean(sample.isForced) : legalCnt <= 1;
  if (sample.isBook || isForced || sample.isRecapture || sample.isMateIn1) return false;
  if (legalCnt < DECISION_MIN_LEGAL_MOVES) return false;
  if (
    sample.absEvalCp !== undefined &&
    Number.isFinite(sample.absEvalCp) &&
    Math.abs(sample.absEvalCp) >= DECISION_MAX_ABS_EVAL_CP
  ) {
    return false;
  }
  return true;
}

function computeDecisionMetrics(eff: FairPlayMoveSample[]): DecisionMetrics {
  const dec = eff.filter(isDecisionSample);
  const n = dec.length;
  if (n === 0) {
    return { count: 0, top1Rate: 0, top2Rate: 0, top3Rate: 0, acplCp: 0, lichessAccuracy: 0 };
  }
  let t1 = 0;
  let t2 = 0;
  let t3 = 0;
  const cpls: number[] = [];
  const accs: number[] = [];
  for (const s of dec) {
    const cpl = clamp(s.cpLoss, 0, MAX_CPL_CLAMP);
    cpls.push(cpl);
    if (s.pvRank !== null ? s.pvRank === 1 : cpl <= 3) t1++;
    if (s.pvRank !== null ? s.pvRank <= 2 : cpl <= 18) t2++;
    if (s.pvRank !== null ? s.pvRank <= 3 : cpl <= 35) t3++;
    const wlPct = clamp(s.epLoss * 100, 0, 100);
    accs.push(clamp(LICHESS_ACC_A * Math.exp(-LICHESS_ACC_K * wlPct) - LICHESS_ACC_B, 0, 100));
  }
  return {
    count: n,
    top1Rate: roundTo(t1 / n, 3),
    top2Rate: roundTo(t2 / n, 3),
    top3Rate: roundTo(t3 / n, 3),
    acplCp: roundTo(mean(cpls), 1),
    lichessAccuracy: roundTo(mean(accs), 1),
  };
}

function computeCohortAdjusted(params: {
  cohortBaseline: CohortExpectedBaseline | null;
  effCount: number;
  confidence: number;
  acplCp: number;
  top3Rate: number;
  zeroLossRate: number;
  flatTimingScore: number;
  decisions: DecisionMetrics;
}): CohortAdjustedMetrics | null {
  const cb = params.cohortBaseline;
  if (!cb) return null;
  const cKey = String(cb.cohort || '');
  const cLabel = String(cb.label || cKey);
  if (!cKey && !cLabel) return null;
  if (params.effCount === 0) {
    return {
      cohort: cKey,
      label: cLabel,
      usedDecisions: false,
      zAcpl: 0,
      zTop3: 0,
      zZeroLoss: 0,
      zFlatTiming: 0,
      unusualness: 0,
      suspicionScore: 0,
      verdict: 'INSUFFICIENT_DATA',
    };
  }
  const useDec = params.decisions.count >= MIN_SAMPLES_FOR_VERDICT;
  const evalAcpl = useDec ? params.decisions.acplCp : params.acplCp;
  const evalTop3 = useDec ? params.decisions.top3Rate : params.top3Rate;
  const cAcplMed = cb.medianAcplCp ?? 55;
  const cAcplSd = Math.max(8, cb.madAcplCp ?? 25);
  const cT3Med = cb.medianTop3ProxyRate ?? 0.65;
  const cT3Sd = Math.max(0.06, cb.madTop3ProxyRate ?? 0.13);
  const cZlMed = cb.medianZeroLossRate ?? 0.43;
  const cZlSd = Math.max(0.06, cb.madZeroLossRate ?? 0.12);
  const cFlMed = cb.medianFlatTiming ?? 0.26;
  const cFlSd = Math.max(0.08, cb.madFlatTiming ?? 0.10);
  const zAcpl = (cAcplMed - evalAcpl) / cAcplSd;
  const zTop3 = (evalTop3 - cT3Med) / cT3Sd;
  const zZero = (params.zeroLossRate - cZlMed) / cZlSd;
  const zFlat = (params.flatTimingScore - cFlMed) / cFlSd;
  const rawU = Math.max(
    0,
    zAcpl * UNUSUALNESS_W_ACPL +
      zTop3 * UNUSUALNESS_W_TOP3 +
      zZero * UNUSUALNESS_W_ZERO_LOSS +
      Math.max(0, zFlat) * UNUSUALNESS_W_FLAT
  );
  const unusualness = roundTo(clamp(rawU, 0, 8), 2);
  const cSusp = Math.round(clamp(sigmoid((unusualness - 1.85) * 1.45) * 100 * (0.35 + 0.65 * params.confidence), 0, 100));
  let verdict: CohortAdjustedMetrics['verdict'];
  if (params.effCount < MIN_SAMPLES_FOR_VERDICT) {
    verdict = 'INSUFFICIENT_DATA';
  } else if (unusualness >= UNUSUALNESS_UNUSUAL_MIN) {
    verdict = 'UNUSUAL';
  } else if (unusualness >= UNUSUALNESS_NORMAL_MAX) {
    verdict = 'WATCH';
  } else {
    verdict = 'NORMAL';
  }
  return {
    cohort: cKey,
    label: cLabel,
    usedDecisions: useDec,
    zAcpl: roundTo(zAcpl, 2),
    zTop3: roundTo(zTop3, 2),
    zZeroLoss: roundTo(zZero, 2),
    zFlatTiming: roundTo(zFlat, 2),
    unusualness,
    suspicionScore: cSusp,
    verdict,
  };
}

function evaluateSide(
  side: FairPlaySide,
  acc: SideAccumulator,
  cohortBaseline: CohortExpectedBaseline | null = null
): SideFairPlayReport {
  const totalMoves = acc.all.length;
  const eff = acc.effective;
  const effCount = eff.length;
  const confidence = clamp(
    effCount < 2 ? 0 : (effCount - 1) / Math.max(1, FULL_CONFIDENCE_SAMPLES - 1),
    0,
    1
  );

  if (effCount === 0) {
    return {
      side,
      totalMoves,
      effectiveSamples: 0,
      confidence: 0,
      suspicionScore: 0,
      humanLikenessScore: 100,
      riskLevel: 'INSUFFICIENT_DATA',
      irwin: {
        score: 0,
        top1Rate: 0,
        top2Rate: 0,
        top3Rate: 0,
        acplCp: 0,
        medianCplCp: 0,
        cplStdCp: 0,
        zeroLossRate: 0,
        avgEpLoss: 0,
        criticalTop1Rate: 0,
        criticalSampleCount: 0,
        longestTop1Streak: 0,
        lowClockTop1Rate: null,
      },
      kaladin: {
        score: 0,
        meanThinkSec: 0,
        thinkStdSec: 0,
        timeCv: 0,
        complexityCorrelation: 0,
        flatTimingScore: 0,
        cadenceClusterRatio: 0,
        timeEntropy: 1,
        midGameAccuracyJump: 0,
        midGameTempoDrop: 0,
      },
      irwinKaladinSynergyScore: 0,
      synergyHits: 0,
      synergyTriggered: false,
      hasSnapshotData: false,
      decisions: computeDecisionMetrics([]),
      cohortAdjusted: computeCohortAdjusted({
        cohortBaseline,
        effCount: 0,
        confidence: 0,
        acplCp: 0,
        top3Rate: 0,
        zeroLossRate: 0,
        flatTimingScore: 0,
        decisions: { count: 0, top1Rate: 0, top2Rate: 0, top3Rate: 0, acplCp: 0, lichessAccuracy: 0 },
      }),
      flags: [],
      summary: 'Chưa đủ nước đi ngoài khai cuộc để đánh giá Fair-Play.',
    };
  }

  // ---- 1. Irwin-inspired Engine Quality & Multi-PV Feature Vector ----
  let top1Hits = 0;
  let top2Hits = 0;
  let top3Hits = 0;
  let zeroLossHits = 0;
  let critTotal = 0;
  let critTop1 = 0;
  let curStreak = 0;
  let longestStreak = 0;
  let lowClockTotal = 0;
  let lowClockTop1 = 0;

  const cpls: number[] = [];
  const epLosses: number[] = [];

  for (const s of eff) {
    const cpl = clamp(s.cpLoss, 0, MAX_CPL_CLAMP);
    cpls.push(cpl);
    epLosses.push(clamp(s.epLoss, 0, 1));
    const isTop1 = s.pvRank !== null ? s.pvRank === 1 : cpl <= 3;
    const isTop2 = s.pvRank !== null ? s.pvRank <= 2 : cpl <= 18;
    const isTop3 = s.pvRank !== null ? s.pvRank <= 3 : cpl <= 35;

    if (isTop1) {
      top1Hits++;
      curStreak++;
      if (curStreak > longestStreak) longestStreak = curStreak;
    } else {
      curStreak = 0;
    }
    if (isTop2) top2Hits++;
    if (isTop3) top3Hits++;
    if (cpl <= 8) zeroLossHits++;

    if (s.isCritical !== undefined ? Boolean(s.isCritical) : isCriticalSample(s)) {
      critTotal++;
      if (isTop1) critTop1++;
    }
    if (s.clockSecsLeft <= 15 && Number.isFinite(s.clockSecsLeft)) {
      lowClockTotal++;
      if (isTop1) lowClockTop1++;
    }
  }

  const top1Rate = top1Hits / effCount;
  const top2Rate = top2Hits / effCount;
  const top3Rate = top3Hits / effCount;
  const zeroLossRate = zeroLossHits / effCount;
  const acplCp = mean(cpls);
  const medianCplCp = median(cpls);
  const cplStdCp = stdDev(cpls, acplCp);
  const avgEpLoss = mean(epLosses);
  const criticalTop1Rate = critTotal > 0 ? critTop1 / critTotal : top1Rate;
  const lowClockTop1Rate = lowClockTotal >= 2 ? lowClockTop1 / lowClockTotal : null;

  // Lightweight logistic neural meta-scorer over normalized Irwin features
  // Calibrated so typical human play (top1 ~0.36..0.52, ACPL ~30..65cp) sits well under 35%
  // while engine-assisted play (top1 >= 0.78, ACPL <= 14cp, strong critical match) exceeds 75%.
  const irwinLogit =
    IRWIN_BIAS +
    (top1Rate - 0.50) * IRWIN_W_TOP1 +
    (top3Rate - 0.78) * IRWIN_W_TOP3 +
    ((22 - acplCp) / 14) * IRWIN_W_ACPL +
    (zeroLossRate - 0.45) * IRWIN_W_ZERO_LOSS +
    (critTotal >= 2 ? (criticalTop1Rate - 0.50) * IRWIN_W_CRITICAL : 0) +
    Math.min(1.5, Math.max(0, longestStreak - 4) * IRWIN_W_STREAK) +
    (lowClockTop1Rate !== null && lowClockTop1Rate >= 0.75 ? IRWIN_W_LOW_CLOCK : 0);

  const irwinScore = Math.round(clamp(sigmoid(irwinLogit) * 100, 0, 100));

  // ---- 2. Kaladin-inspired Behavioral / Time-Usage Anomaly Vector ----
  const tSamples = acc.timingSamples;
  const timesSec = tSamples.map((s) => clamp(s.thinkTimeMs / 1000, 0.05, 180));
  const complexities = tSamples.map(computePositionComplexity);
  const meanThinkSec = mean(timesSec);
  const thinkStdSec = stdDev(timesSec, meanThinkSec);
  const timeCv = meanThinkSec > 0.05 ? thinkStdSec / meanThinkSec : 0;
  const complexityCorrelation = pearsonCorrelation(complexities, timesSec);
  const cadenceClusterRatio = computeCadenceClusterRatio(timesSec);
  const timeEntropy = computeTimeEntropy(timesSec);

  // Measure flatness strictly comparing simple vs complex move buckets when enough samples exist
  let flatTimingScore = 0;
  if (tSamples.length >= 6) {
    const cvFlatness = clamp((0.45 - timeCv) / 0.35, 0, 1);
    const corrFlatness = clamp((0.18 - complexityCorrelation) / 0.38, 0, 1);
    const entFlatness = clamp((0.55 - timeEntropy) / 0.40, 0, 1);
    flatTimingScore = clamp(cvFlatness * 0.48 + corrFlatness * 0.30 + entFlatness * 0.22, 0, 1);
  } else if (tSamples.length >= 3) {
    flatTimingScore = clamp((0.35 - timeCv) / 0.30, 0, 1) * 0.6;
  }

  // Sliding-window shift detection (selective mid-game engine toggle)
  let midGameAccuracyJump = 0;
  let midGameTempoDrop = 0;
  if (effCount >= 8) {
    const split = Math.floor(effCount / 2);
    const first = eff.slice(0, split);
    const second = eff.slice(split);
    const r1 =
      first.filter((s) => (s.pvRank !== null ? s.pvRank === 1 : s.cpLoss <= 3)).length /
      Math.max(1, first.length);
    const r2 =
      second.filter((s) => (s.pvRank !== null ? s.pvRank === 1 : s.cpLoss <= 3)).length /
      Math.max(1, second.length);
    midGameAccuracyJump = r2 - r1;

    const t1 = first.map((s) => clamp(s.thinkTimeMs / 1000, 0.05, 180));
    const t2 = second.map((s) => clamp(s.thinkTimeMs / 1000, 0.05, 180));
    const cv1 = mean(t1) > 0.05 ? stdDev(t1, mean(t1)) / mean(t1) : 0;
    const cv2 = mean(t2) > 0.05 ? stdDev(t2, mean(t2)) / mean(t2) : 0;
    midGameTempoDrop = Math.max(0, cv1 - cv2);
  }

  const kaladinLogit =
    KALADIN_BIAS +
    flatTimingScore * KALADIN_W_FLAT +
    clamp((cadenceClusterRatio - 0.35) / 0.45, 0, 1) * KALADIN_W_CADENCE +
    clamp((0.50 - timeEntropy) / 0.40, 0, 1) * KALADIN_W_ENTROPY +
    (midGameAccuracyJump >= 0.32 && midGameTempoDrop >= 0.12 ? KALADIN_W_SHIFT : 0);

  const kaladinScore = tSamples.length >= 4 ? Math.round(clamp(sigmoid(kaladinLogit) * 100, 0, 100)) : 12;

  // ---- 3. Joint Non-Linear Irwin x Kaladin Cross-Interaction & Meta-Fusion ----
  const snapEff = eff.map((s) =>
    s.hasTimingSnapshot !== undefined && s.complexity !== undefined
      ? (s as MoveFeatureSnapshot)
      : buildMoveFeatureSnapshot(s)
  );
  const routineTimes = snapEff
    .filter((s) => s.hasTimingSnapshot && s.complexity < 0.72)
    .map((s) => clamp(s.thinkTimeMs / 1000, 0.05, 180));
  const routineMeanSec =
    routineTimes.length >= 2
      ? mean(routineTimes)
      : tSamples.length >= 3
        ? meanThinkSec
        : 0;
  const hasSnapshotData = snapEff.some((s) => s.hasTimingSnapshot);
  let irwinKaladinSynergyScore = 0;
  let synergyHits = 0;
  if (hasSnapshotData) {
    const instScores = snapEff.map((s) => computeInstantSynergy(s, routineMeanSec));
    synergyHits = instScores.filter((v) => v >= 0.35).length;
    const meanInst = mean(instScores);
    const top3Sorted = [...instScores].sort((a, b) => b - a).slice(0, 3);
    const top3Mean = mean(top3Sorted);
    const rawSyn = clamp(meanInst * 1.45 + top3Mean * 0.72 + Math.min(0.35, synergyHits * 0.08), 0, 1);
    irwinKaladinSynergyScore = Math.round(rawSyn * 100);
  }
  const synergyTriggered = hasSnapshotData && irwinKaladinSynergyScore >= SYNERGY_ALERT_THRESHOLD;

  // Move quality (Irwin) cannot be fooled by deliberately randomizing clocks;
  // Behavioral anomaly (Kaladin) boosts suspicion strongly when paired with high accuracy;
  // Joint cross-interaction (irwinKaladinSynergyScore) catches selective critical-moment fast snipes.
  const synergyBonus =
    irwinScore >= 60 && kaladinScore >= 55
      ? Math.min(18, ((irwinScore - 50) * (kaladinScore - 45)) / 140)
      : 0;
  const crossTerm = hasSnapshotData ? (irwinKaladinSynergyScore / 100) * (SYNERGY_FUSION_WEIGHT * 100) : 0;
  // Smooth linear ramp: Kaladin 65 -> 85 slides weight 0.15 -> 0.30 (catches flat Alt-Tab bots without dragging humans)
  const kalRamp = clamp((kaladinScore - KALADIN_GATE_LOW) / (KALADIN_GATE_HIGH - KALADIN_GATE_LOW), 0, 1);
  const wKal = FUSION_KALADIN_WEIGHT + (FUSION_KALADIN_WEIGHT_MAX - FUSION_KALADIN_WEIGHT) * kalRamp;
  const wIrw = 1 - wKal;
  const rawComposite =
    irwinScore * wIrw + kaladinScore * wKal + synergyBonus + crossTerm;

  // Smooth sample-size confidence ramp so 2-3 lucky moves never trigger a false accusation
  const dampened = rawComposite * (0.35 + 0.65 * confidence);
  const suspicionScore = Math.round(clamp(dampened, 0, 100));
  const humanLikenessScore = 100 - suspicionScore;

  let riskLevel: FairPlayRiskLevel;
  if (effCount < MIN_SAMPLES_FOR_VERDICT) {
    riskLevel = 'INSUFFICIENT_DATA';
  } else if (suspicionScore >= RISK_HIGH_THRESHOLD) {
    riskLevel = 'HIGH';
  } else if (suspicionScore >= RISK_ELEVATED_THRESHOLD) {
    riskLevel = 'ELEVATED';
  } else if (suspicionScore >= RISK_MODERATE_THRESHOLD) {
    riskLevel = 'MODERATE';
  } else {
    riskLevel = 'LOW';
  }

  // ---- 4. Explainable Breakdown Flags ----
  const flags: FairPlayFlag[] = [];
  if (effCount >= MIN_SAMPLES_FOR_VERDICT && top1Rate >= 0.78) {
    flags.push({
      code: 'HIGH_TOP1_MATCH',
      source: 'irwin',
      severity: top1Rate >= 0.88 ? 'high' : 'warn',
      label: 'Top-1 PV match cao',
      detail: `${Math.round(top1Rate * 100)}% nước trùng lựa chọn số 1 của engine.`,
    });
  }
  if (effCount >= MIN_SAMPLES_FOR_VERDICT && acplCp <= 16) {
    flags.push({
      code: 'LOW_ACPL',
      source: 'irwin',
      severity: acplCp <= 10 ? 'high' : 'warn',
      label: 'ACPL cực thấp',
      detail: `Tổn thất trung bình chỉ ${acplCp.toFixed(1)} cp/nước.`,
    });
  }
  if (critTotal >= 3 && criticalTop1Rate >= 0.80) {
    flags.push({
      code: 'CRITICAL_PRECISION',
      source: 'irwin',
      severity: 'high',
      label: 'Chính xác ở thế cờ nút thắt',
      detail: `${critTop1}/${critTotal} vị trí quan trọng đi đúng nước duy nhất.`,
    });
  }
  if (longestStreak >= 6) {
    flags.push({
      code: 'LONG_ENGINE_STREAK',
      source: 'irwin',
      severity: longestStreak >= 9 ? 'high' : 'warn',
      label: 'Chuỗi khớp PV1 dài',
      detail: `${longestStreak} nước liên tiếp khớp tuyệt đối engine.`,
    });
  }
  if (tSamples.length >= 6 && timeCv <= 0.24) {
    flags.push({
      code: 'FLAT_TIME_USAGE',
      source: 'kaladin',
      severity: timeCv <= 0.14 ? 'high' : 'warn',
      label: 'Nhịp thời gian phẳng',
      detail: `CV ${timeCv.toFixed(2)} — thời gian đi đều bất thường giữa thế dễ và khó.`,
    });
  }
  if (tSamples.length >= 8 && complexityCorrelation <= 0.05) {
    flags.push({
      code: 'ZERO_COMPLEXITY_SCALING',
      source: 'kaladin',
      severity: 'warn',
      label: 'Không tỷ lệ với độ phức tạp',
      detail: `Hệ số tương quan r = ${complexityCorrelation.toFixed(2)}.`,
    });
  }
  if (tSamples.length >= 6 && cadenceClusterRatio >= 0.65) {
    flags.push({
      code: 'CADENCE_CLUSTERING',
      source: 'kaladin',
      severity: cadenceClusterRatio >= 0.80 ? 'high' : 'warn',
      label: 'Cụm nhịp cơ học',
      detail: `${Math.round(cadenceClusterRatio * 100)}% nước dồn trong cửa sổ ±0.45s.`,
    });
  }
  if (effCount >= 8 && midGameAccuracyJump >= 0.35) {
    flags.push({
      code: 'MIDGAME_ENGINE_SHIFT',
      source: 'hybrid',
      severity: 'high',
      label: 'Nhảy vọt độ chính xác giữa ván',
      detail: `Tỷ lệ Top-1 tăng +${Math.round(midGameAccuracyJump * 100)}% ở nửa sau ván đấu.`,
    });
  }
  if (lowClockTop1Rate !== null && lowClockTop1Rate >= 0.82 && lowClockTotal >= 3) {
    flags.push({
      code: 'LOW_CLOCK_PRECISION',
      source: 'hybrid',
      severity: 'warn',
      label: 'Quá chính xác khi cạn giờ (<15s)',
      detail: `${Math.round(lowClockTop1Rate * 100)}% Top-1 trong áp lực đồng hồ.`,
    });
  }
  if (synergyTriggered) {
    flags.push({
      code: 'CRITICAL_SPEED_SYNERGY',
      source: 'hybrid',
      severity: irwinKaladinSynergyScore >= 65 ? 'high' : 'warn',
      label: 'Tương tác PV1 × Tốc độ bất thường',
      detail: `Synergy ${irwinKaladinSynergyScore}/100 (${synergyHits} nước phức tạp đi đúng duy nhất quá nhanh).`,
    });
  }

  let summary = '';
  if (riskLevel === 'INSUFFICIENT_DATA') {
    summary = `Đang thu thập mẫu (${effCount}/${MIN_SAMPLES_FOR_VERDICT} nước ngoài khai cuộc).`;
  } else if (riskLevel === 'HIGH') {
    summary = `Nghi vấn cao (${suspicionScore}%) — khớp cả chất lượng PV kiểu Irwin lẫn nhịp thời gian kiểu Kaladin.`;
  } else if (riskLevel === 'ELEVATED') {
    summary = `Cảnh báo tăng cao (${suspicionScore}%) — xuất hiện nhiều chỉ dấu vượt ngưỡng người thật.`;
  } else if (riskLevel === 'MODERATE') {
    summary = `Theo dõi (${suspicionScore}%) — có một vài chuỗi đi chuẩn hoặc nhịp thời gian khá đều.`;
  } else {
    summary = `Chơi tự nhiên (${humanLikenessScore}% giống người) — biến thiên CPL và nhịp thời gian hợp lý.`;
  }

  const decisions = computeDecisionMetrics(eff);
  const cohortAdjusted = computeCohortAdjusted({
    cohortBaseline,
    effCount,
    confidence,
    acplCp,
    top3Rate,
    zeroLossRate,
    flatTimingScore,
    decisions,
  });

  return {
    side,
    totalMoves,
    effectiveSamples: effCount,
    confidence: Number(confidence.toFixed(3)),
    suspicionScore,
    humanLikenessScore,
    riskLevel,
    irwin: {
      score: irwinScore,
      top1Rate: Number(top1Rate.toFixed(3)),
      top2Rate: Number(top2Rate.toFixed(3)),
      top3Rate: Number(top3Rate.toFixed(3)),
      acplCp: Number(acplCp.toFixed(1)),
      medianCplCp: Number(medianCplCp.toFixed(1)),
      cplStdCp: Number(cplStdCp.toFixed(1)),
      zeroLossRate: Number(zeroLossRate.toFixed(3)),
      avgEpLoss: Number(avgEpLoss.toFixed(3)),
      criticalTop1Rate: Number(criticalTop1Rate.toFixed(3)),
      criticalSampleCount: critTotal,
      longestTop1Streak: longestStreak,
      lowClockTop1Rate: lowClockTop1Rate === null ? null : Number(lowClockTop1Rate.toFixed(3)),
    },
    kaladin: {
      score: kaladinScore,
      meanThinkSec: Number(meanThinkSec.toFixed(2)),
      thinkStdSec: Number(thinkStdSec.toFixed(2)),
      timeCv: Number(timeCv.toFixed(3)),
      complexityCorrelation: Number(complexityCorrelation.toFixed(3)),
      flatTimingScore: Number(flatTimingScore.toFixed(3)),
      cadenceClusterRatio: Number(cadenceClusterRatio.toFixed(3)),
      timeEntropy: Number(timeEntropy.toFixed(3)),
      midGameAccuracyJump: Number(midGameAccuracyJump.toFixed(3)),
      midGameTempoDrop: Number(midGameTempoDrop.toFixed(3)),
    },
    irwinKaladinSynergyScore,
    synergyHits,
    synergyTriggered,
    hasSnapshotData,
    decisions,
    cohortAdjusted,
    flags,
    summary,
  };
}

export class FairPlayMonitor {
  private matchId: string;
  private sides: Record<FairPlaySide, SideAccumulator>;
  private cohortBaseline: CohortExpectedBaseline | null = null;
  private cachedSnapshot: MatchFairPlaySnapshot | null = null;

  constructor(matchId = 'init') {
    this.matchId = matchId;
    this.sides = {
      player: createAccumulator(),
      bot: createAccumulator(),
    };
  }

  public setCohortBaseline(cohortBaseline: CohortExpectedBaseline | null): void {
    const prevKey = this.cohortBaseline?.cohort ?? null;
    const nextKey = cohortBaseline?.cohort ?? null;
    this.cohortBaseline = cohortBaseline ? { ...cohortBaseline } : null;
    if (prevKey !== nextKey) {
      this.cachedSnapshot = null;
    }
  }

  public getMatchId(): string {
    return this.matchId;
  }

  public reset(matchId: string): MatchFairPlaySnapshot {
    this.matchId = matchId;
    this.sides = {
      player: createAccumulator(),
      bot: createAccumulator(),
    };
    this.cachedSnapshot = null;
    return this.snapshot();
  }

  public recordMove(sample: FairPlayMoveSample): MatchFairPlaySnapshot {
    const acc = this.sides[sample.side];
    if (!acc) return this.snapshot();
    acc.all.push(sample);

    const isForced = sample.isForced !== undefined ? Boolean(sample.isForced) : sample.legalMoveCount <= 1;
    if (!sample.isBook && !isForced) {
      acc.effective.push(sample);
    }
    if (!isForced && sample.thinkTimeMs > 0 && Number.isFinite(sample.thinkTimeMs)) {
      acc.timingSamples.push(sample);
    }
    this.cachedSnapshot = null;
    return this.snapshot();
  }

  /** Remove the last recorded move for undo synchronization so stats never drift. */
  public popMoves(count: number): MatchFairPlaySnapshot {
    const removeCount = Math.max(0, Math.trunc(count));
    if (removeCount === 0) return this.snapshot();
    const combined: FairPlayMoveSample[] = [
      ...this.sides.player.all,
      ...this.sides.bot.all,
    ].sort((a, b) => a.ply - b.ply);
    const keep = combined.slice(0, Math.max(0, combined.length - removeCount));
    const savedId = this.matchId;
    this.reset(savedId);
    for (const s of keep) {
      this.recordMove(s);
    }
    return this.snapshot();
  }

  public snapshot(): MatchFairPlaySnapshot {
    if (this.cachedSnapshot) return this.cachedSnapshot;
    const snap: MatchFairPlaySnapshot = {
      matchId: this.matchId,
      updatedAtMs: Date.now(),
      player: evaluateSide('player', this.sides.player, this.cohortBaseline),
      bot: evaluateSide('bot', this.sides.bot, this.cohortBaseline),
    };
    this.cachedSnapshot = snap;
    return snap;
  }
}

/** Convenience helper to build a FairPlayMoveSample directly from already-computed analysis candidates. */
export function buildFairPlaySampleFromAnalysis(params: {
  ply: number;
  moveNumber: number;
  side: FairPlaySide;
  san: string;
  uci: string;
  thinkTimeMs: number;
  clockSecsLeft: number;
  phase: GamePhase;
  legalMoveCount: number;
  tension: number;
  inCheck: boolean;
  isBook: boolean;
  isRecapture: boolean;
  candidates: Array<{ uci: string; myEval: number }>;
  cpLossPawns: number;
  epLoss: number;
  isMateIn1?: boolean;
  absEvalCp?: number;
}): MoveFeatureSnapshot {
  const rankIdx = params.candidates.findIndex((c) => c.uci === params.uci);
  const pvRank = rankIdx >= 0 ? rankIdx + 1 : null;
  const pv1GapCp =
    params.candidates.length >= 2
      ? Math.max(0, Math.round((params.candidates[0].myEval - params.candidates[1].myEval) * 100))
      : 0;
  return buildMoveFeatureSnapshot(
    {
      ply: params.ply,
      moveNumber: params.moveNumber,
      side: params.side,
      san: params.san,
      uci: params.uci,
      thinkTimeMs: Math.max(50, Math.round(params.thinkTimeMs)),
      clockSecsLeft: Number.isFinite(params.clockSecsLeft) ? Math.max(0, params.clockSecsLeft) : 180,
      phase: params.phase,
      legalMoveCount: Math.max(1, params.legalMoveCount),
      tension: clamp(params.tension, 0, 1),
      pvRank,
      cpLoss: Math.max(0, Math.round(params.cpLossPawns * 100)),
      epLoss: clamp(params.epLoss, 0, 1),
      pv1GapCp,
      isBook: params.isBook,
      isRecapture: params.isRecapture,
      inCheck: params.inCheck,
      isMateIn1: Boolean(params.isMateIn1),
      ...(params.absEvalCp !== undefined ? { absEvalCp: params.absEvalCp } : {}),
    },
    true
  );
}
