import { Chess, Color, Move, PieceSymbol } from 'chess.js';
import {
  evaluateBoardCp,
  leavesPieceHanging,
  moveToUci,
  PIECE_VALUES,
} from './chessCore';
import { EARLY_PRECISION_SHIELD_MAX_MOVE } from './humanMimicry';
import { lookupRepertoire } from './openingRepertoire';

export type BulletSafetyTag =
  | 'BOOK_THEORY'
  | 'RECAPTURE_ZERO_RISK'
  | 'SAFE_DEVELOPMENT'
  | 'SAFE_QUIET'
  | 'TACTICAL_VERIFIED';

export interface BulletPredictedStep {
  stepIndex: number; // strictly 1 (single-move prediction to prevent internal board desync)
  moveNumber: number;
  expectedOppUci: string;
  expectedOppSan: string;
  myPremoveUci: string;
  myPremoveSan: string;
  myFrom: string;
  myTo: string;
  myPromotion?: PieceSymbol;
  safetyTag: BulletSafetyTag;
  evalAfterMy: number;
  isBookStep: boolean;
}

export interface BulletPredictionBatch {
  batchId: number;
  side: Color;
  originFen: string;
  targetDepth: number; // strictly 1 move pair
  steps: BulletPredictedStep[];
  cursor: number; // index of next unconsumed step
  createdAtMove: number;
  reason: 'INITIAL_BATCH' | 'REPLAN_ON_MISS' | 'BATCH_COMPLETED' | 'SAFETY_REFRESH';
}

export interface BulletResolution {
  status: 'HIT' | 'MISS' | 'UNSAFE_CANCEL' | 'EMPTY';
  premoveUci: string | null;
  premoveSan: string | null;
  from: string | null;
  to: string | null;
  promotion?: PieceSymbol;
  safetyTag: BulletSafetyTag | null;
  execDelayMs: number;
  mouseUrgency: number;
  balanceAdjusted: boolean;
  balanceReasonVi: string | null;
  logTagVi: string;
  remainingInBatch: number;
  newBatch: BulletPredictionBatch | null;
}

export interface BulletTelemetrySnapshot {
  active: boolean;
  batchId: number;
  steps: BulletPredictedStep[];
  cursor: number;
  hits: number;
  misses: number;
  replans: number;
  fastStreak: number;
  maxFastStreakAllowed: number;
  instantRatio: number; // 0..1
  stealthScore: number; // 0..100 (anti-detection balance quality)
  lastEventVi: string;
  lastEventType: 'idle' | 'plan' | 'hit' | 'miss' | 'balance';
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function sampleNormal(rng: () => number): number {
  const u1 = Math.max(1e-7, rng());
  const u2 = rng();
  return Math.sqrt(-2 * Math.log(u1)) * Math.cos(2 * Math.PI * u2);
}

function pickWeightedChoice<T extends { weight: number }>(choices: T[], rng: () => number): T {
  const total = choices.reduce((s, c) => s + Math.max(0.01, c.weight), 0);
  let r = rng() * total;
  for (const ch of choices) {
    r -= Math.max(0.01, ch.weight);
    if (r <= 0) return ch;
  }
  return choices[0];
}

function isMoveRiskyHanging(chessBeforeMyMove: Chess, move: Move, isBookStep: boolean): boolean {
  if (isBookStep) return false;
  if (move.promotion) return true; // Never blindly premove promotion
  const moverVal = PIECE_VALUES[move.piece] || 100;
  const victimVal = move.captured ? PIECE_VALUES[move.captured] || 100 : 0;
  // Capturing equal or higher value piece is typically a safe recapture/trade
  if (move.captured && victimVal >= moverVal - 30) return false;
  return leavesPieceHanging(chessBeforeMyMove, move);
}

function classifyBulletStepSafety(
  chessBeforeOpp: Chess,
  oppMove: Move,
  chessBeforeMy: Chess,
  myMove: Move,
  isBookStep: boolean
): BulletSafetyTag {
  if (isBookStep) return 'BOOK_THEORY';
  if (oppMove.captured && myMove.to === oppMove.to) {
    return 'RECAPTURE_ZERO_RISK';
  }
  if (
    chessBeforeMy.moveNumber() <= 14 &&
    (myMove.piece === 'n' || myMove.piece === 'b' || myMove.flags.includes('k') || myMove.flags.includes('q'))
  ) {
    return 'SAFE_DEVELOPMENT';
  }
  if (myMove.captured || myMove.san.includes('+')) {
    return 'TACTICAL_VERIFIED';
  }
  return 'SAFE_QUIET';
}

/**
 * Bullet 1-Minute Predictive Multi-Premove Engine (v3.7):
 *  - Plans 4–5 move pairs ahead in a single prediction batch (using deterministic repertoire
 *    in opening + fast tactical rollout with 15-move precision shield).
 *  - Executes matched premoves rapidly while self-balancing timing cadence so anti-cheat
 *    never sees robotic flat 50ms premove chains.
 *  - Instantly cancels stale queue on opponent deviation (MISS), inserts a natural human
 *    surprise/re-plan pause, and predicts a fresh batch of 4–5 moves.
 */
export class BulletPredictionEngine {
  private rng: () => number;
  private batchCounter = 0;
  private currentBatch: BulletPredictionBatch | null = null;

  // Anti-detection self-balancing state
  private hits = 0;
  private misses = 0;
  private replans = 0;
  private consecutiveFastHits = 0;
  private maxFastStreakBudget = 2;
  private recentActionFlags: ('fast_pm' | 'balanced_pm' | 'normal')[] = [];
  private recentDelayMs: number[] = [];
  private lastEventVi = 'Sẵn sàng dự đoán trước 1 nước Bullet 1p';
  private lastEventType: 'idle' | 'plan' | 'hit' | 'miss' | 'balance' = 'idle';

  constructor(rng: () => number = Math.random) {
    this.rng = rng;
    this.rollNextStreakBudget();
  }

  public reset(): void {
    this.batchCounter = 0;
    this.currentBatch = null;
    this.hits = 0;
    this.misses = 0;
    this.replans = 0;
    this.consecutiveFastHits = 0;
    this.recentActionFlags = [];
    this.recentDelayMs = [];
    this.lastEventVi = 'Sẵn sàng dự đoán trước 1 nước Bullet 1p';
    this.lastEventType = 'idle';
    this.rollNextStreakBudget();
  }

  private rollNextStreakBudget(): void {
    // Organic human premove burst cap: 2 or 3 fast snaps before forcing a micro-verify beat
    this.maxFastStreakBudget = this.rng() < 0.62 ? 2 : 3;
  }

  public getBatch(): BulletPredictionBatch | null {
    return this.currentBatch;
  }

  public getNextQueuedStep(): BulletPredictedStep | null {
    if (!this.currentBatch) return null;
    if (this.currentBatch.cursor >= this.currentBatch.steps.length) return null;
    return this.currentBatch.steps[this.currentBatch.cursor];
  }

  public getTelemetry(active: boolean): BulletTelemetrySnapshot {
    const totalFlags = this.recentActionFlags.length;
    const fastCount = this.recentActionFlags.filter((f) => f === 'fast_pm').length;
    const instantRatio = totalFlags > 0 ? fastCount / totalFlags : 0;

    // Compute timing coefficient of variation (CV) for stealth score
    let cvBonus = 96;
    if (this.recentDelayMs.length >= 3) {
      const mean = this.recentDelayMs.reduce((a, b) => a + b, 0) / this.recentDelayMs.length;
      const variance =
        this.recentDelayMs.reduce((a, b) => a + (b - mean) ** 2, 0) / this.recentDelayMs.length;
      const cv = Math.sqrt(variance) / Math.max(1, mean);
      const ratioPenalty = instantRatio > 0.62 ? (instantRatio - 0.62) * 45 : 0;
      cvBonus = clamp(82 + Math.min(1, cv / 0.36) * 16 - ratioPenalty, 74, 99);
    }

    return {
      active,
      batchId: this.currentBatch?.batchId ?? 0,
      steps: this.currentBatch ? [...this.currentBatch.steps] : [],
      cursor: this.currentBatch?.cursor ?? 0,
      hits: this.hits,
      misses: this.misses,
      replans: this.replans,
      fastStreak: this.consecutiveFastHits,
      maxFastStreakAllowed: this.maxFastStreakBudget,
      instantRatio,
      stealthScore: Math.round(cvBonus),
      lastEventVi: this.lastEventVi,
      lastEventType: this.lastEventType,
    };
  }

  /**
   * Predict strictly 1 move pair ahead from a position where it is OPPONENT's turn to move
   * (pairing: [expectedOppMove -> myPreparedReply]).
   * Capped strictly at 1 move to eliminate cascading prediction drift and internal-board desync.
   */
  public planBatch(params: {
    fen: string;
    mySide: Color;
    reason?: BulletPredictionBatch['reason'];
    desiredDepth?: number; // capped strictly at 1
  }): BulletPredictionBatch | null {
    const { fen, mySide, reason = 'INITIAL_BATCH' } = params;
    const sim = new Chess(fen);
    if (sim.isGameOver() || sim.turn() === mySide) {
      return null;
    }

    const targetDepth = 1;

    const steps: BulletPredictedStep[] = [];

    for (let sIdx = 0; sIdx < targetDepth; sIdx++) {
      if (sim.isGameOver()) break;

      const chessBeforeOpp = new Chess(sim.fen());
      const oppMoveObj = this.pickPredictedOpponentMove(chessBeforeOpp);
      if (!oppMoveObj) break;

      const oppApplied = sim.move({
        from: oppMoveObj.from,
        to: oppMoveObj.to,
        promotion: oppMoveObj.promotion,
      });
      if (!oppApplied || sim.isGameOver()) break;

      const chessBeforeMy = new Chess(sim.fen());
      const myReply = this.pickBulletReplyMove(chessBeforeMy);
      if (!myReply) break;

      // Never queue a move that blindly hangs a piece (except verified book gambits)
      if (isMoveRiskyHanging(chessBeforeMy, myReply.move, myReply.isBookStep) && !myReply.isForced) {
        // Fallback to safest non-hanging legal alternative if available
        if (myReply.safeFallback && !isMoveRiskyHanging(chessBeforeMy, myReply.safeFallback.move, false)) {
          myReply.move = myReply.safeFallback.move;
          myReply.evalMy = myReply.safeFallback.evalMy;
          myReply.isBookStep = false;
        } else if (steps.length >= 1) {
          // Stop batch early rather than queuing an unsafe blind move
          break;
        }
      }

      const safetyTag = classifyBulletStepSafety(
        chessBeforeOpp,
        oppApplied,
        chessBeforeMy,
        myReply.move,
        myReply.isBookStep
      );

      const mvNum = chessBeforeMy.moveNumber();
      const myApplied = sim.move({
        from: myReply.move.from,
        to: myReply.move.to,
        promotion: myReply.move.promotion,
      });
      if (!myApplied) break;

      steps.push({
        stepIndex: sIdx + 1,
        moveNumber: mvNum,
        expectedOppUci: moveToUci(oppApplied),
        expectedOppSan: oppApplied.san,
        myPremoveUci: moveToUci(myApplied),
        myPremoveSan: myApplied.san,
        myFrom: myApplied.from,
        myTo: myApplied.to,
        myPromotion: myApplied.promotion as PieceSymbol | undefined,
        safetyTag,
        evalAfterMy: myReply.evalMy,
        isBookStep: myReply.isBookStep,
      });
    }

    if (steps.length === 0) {
      this.currentBatch = null;
      return null;
    }

    this.batchCounter += 1;
    if (reason === 'REPLAN_ON_MISS' || reason === 'BATCH_COMPLETED') {
      this.replans += 1;
    }

    const batch: BulletPredictionBatch = {
      batchId: this.batchCounter,
      side: mySide,
      originFen: fen,
      targetDepth,
      steps,
      cursor: 0,
      createdAtMove: new Chess(fen).moveNumber(),
      reason,
    };

    this.currentBatch = batch;
    this.lastEventVi =
      reason === 'REPLAN_ON_MISS'
        ? `Lệch dự đoán → Tính lại 1 nước mới (#${batch.batchId})`
        : `Đã chuẩn bị dự đoán 1 nước trước (#${batch.batchId})`;
    this.lastEventType = reason === 'REPLAN_ON_MISS' ? 'miss' : 'plan';

    return batch;
  }

  /**
   * Called the moment opponent's move lands on the board (so `fenAfterOppMove` has `mySide` to move).
   * - If `oppPlayedUci` matches the next step in the batch and our queued premove is legal & safe:
   *   returns HIT with self-balanced human timing (anti-detection cadence).
   * - Otherwise: cancels stale batch (MISS), computes human surprise delay, and indicates replan needed
   *   (caller plays normal move, then calls `planBatch` after our move to create a fresh 4–5 move batch).
   */
  public resolveOpponentMove(params: {
    fenAfterOppMove: string;
    oppPlayedUci: string;
    mySide: Color;
    secsLeft: number;
    fastDemoScale?: number;
  }): BulletResolution {
    const { fenAfterOppMove, oppPlayedUci, mySide, secsLeft, fastDemoScale = 1.0 } = params;
    const scale = clamp(fastDemoScale, 0.25, 1.0);
    const boardNow = new Chess(fenAfterOppMove);

    if (!this.currentBatch || this.currentBatch.side !== mySide || this.currentBatch.cursor >= this.currentBatch.steps.length) {
      return {
        status: 'EMPTY',
        premoveUci: null,
        premoveSan: null,
        from: null,
        to: null,
        safetyTag: null,
        execDelayMs: Math.round(clamp(320 + this.rng() * 240, 220, 620) * scale),
        mouseUrgency: secsLeft <= 15 ? 1.72 : 1.48,
        balanceAdjusted: false,
        balanceReasonVi: null,
        logTagVi: 'Chưa có chuỗi premove — tính mới',
        remainingInBatch: 0,
        newBatch: null,
      };
    }

    const expectedStep = this.currentBatch.steps[this.currentBatch.cursor];
    const oppMatched = oppPlayedUci.slice(0, 4) === expectedStep.expectedOppUci.slice(0, 4);

    if (!oppMatched) {
      // Prediction MISS -> Flush entire stale chain and inject human surprise/re-plan pause!
      this.misses += 1;
      this.consecutiveFastHits = 0;
      this.rollNextStreakBudget();
      this.currentBatch = null;
      this.recordAction('normal');

      const baseSurprise =
        secsLeft <= 10
          ? 260 + this.rng() * 210
          : secsLeft <= 25
            ? 380 + this.rng() * 340
            : 480 + this.rng() * 480;
      const execDelayMs = Math.round(clamp(baseSurprise, 210, 1150) * scale);
      this.recordDelay(execDelayMs);

      this.lastEventVi = `Sai dự đoán (đối thủ đi ${oppPlayedUci}, kỳ vọng ${expectedStep.expectedOppSan}) → Hủy chuỗi & tính lại`;
      this.lastEventType = 'miss';

      return {
        status: 'MISS',
        premoveUci: null,
        premoveSan: null,
        from: null,
        to: null,
        safetyTag: null,
        execDelayMs,
        mouseUrgency: secsLeft <= 12 ? 1.65 : 1.32,
        balanceAdjusted: true,
        balanceReasonVi: 'Nhịp giật mình tính lại chuỗi mới',
        logTagVi: `Lệch dự đoán (${expectedStep.expectedOppSan} ≠ ${oppPlayedUci})`,
        remainingInBatch: 0,
        newBatch: null,
      };
    }

    // Verify legality on real board
    const legalMatch = boardNow
      .moves({ verbose: true })
      .find(
        (m) =>
          m.from === expectedStep.myFrom &&
          m.to === expectedStep.myTo &&
          (!expectedStep.myPromotion || m.promotion === expectedStep.myPromotion)
      );

    if (!legalMatch) {
      this.misses += 1;
      this.consecutiveFastHits = 0;
      this.currentBatch = null;
      this.recordAction('normal');
      const execDelayMs = Math.round(clamp(420 + this.rng() * 320, 260, 880) * scale);
      this.recordDelay(execDelayMs);
      this.lastEventVi = 'Nước đi trước không còn hợp lệ → Hủy chuỗi & tính lại';
      this.lastEventType = 'miss';
      return {
        status: 'UNSAFE_CANCEL',
        premoveUci: null,
        premoveSan: null,
        from: null,
        to: null,
        safetyTag: null,
        execDelayMs,
        mouseUrgency: 1.38,
        balanceAdjusted: true,
        balanceReasonVi: 'Tự hủy premove không hợp lệ',
        logTagVi: 'Hủy premove không hợp lệ',
        remainingInBatch: 0,
        newBatch: null,
      };
    }

    // Extra safety check: never execute a hanging blunder even on HIT (except verified book gambits)
    if (!expectedStep.isBookStep && isMoveRiskyHanging(boardNow, legalMatch, false)) {
      this.misses += 1;
      this.consecutiveFastHits = 0;
      this.currentBatch = null;
      this.recordAction('normal');
      const execDelayMs = Math.round(clamp(460 + this.rng() * 340, 280, 920) * scale);
      this.recordDelay(execDelayMs);
      this.lastEventVi = `Khiên an toàn chặn premove ${legalMatch.san} (nguy cơ treo quân) → Tính lại`;
      this.lastEventType = 'miss';
      return {
        status: 'UNSAFE_CANCEL',
        premoveUci: null,
        premoveSan: null,
        from: null,
        to: null,
        safetyTag: null,
        execDelayMs,
        mouseUrgency: 1.35,
        balanceAdjusted: true,
        balanceReasonVi: 'Khiên chống treo quân hủy premove',
        logTagVi: `Chặn premove treo quân (${legalMatch.san})`,
        remainingInBatch: 0,
        newBatch: null,
      };
    }

    // HIT! Apply Anti-Detection Self-Balancing so we NEVER look like a flat-latency premove bot!
    this.hits += 1;
    this.currentBatch.cursor += 1;
    const remainingInBatch = Math.max(0, this.currentBatch.steps.length - this.currentBatch.cursor);

    const totalFlags = this.recentActionFlags.length;
    const fastRatio =
      totalFlags >= 4
        ? this.recentActionFlags.filter((f) => f === 'fast_pm').length / totalFlags
        : 0;

    // Decide whether to fire a fast premove snap OR insert an anti-bot human micro-check beat
    const needsAntiBotBeat =
      secsLeft > 9.0 &&
      (this.consecutiveFastHits >= this.maxFastStreakBudget ||
        (fastRatio > 0.58 && this.rng() < 0.72) ||
        (!expectedStep.isBookStep && expectedStep.safetyTag === 'TACTICAL_VERIFIED' && this.rng() < 0.35));

    let rawDelayMs: number;
    let mouseUrgency: number;
    let balanceAdjusted = false;
    let balanceReasonVi: string | null = null;

    if (needsAntiBotBeat) {
      // Human "visual confirm" micro-pause to break robotic instant-premove streak!
      balanceAdjusted = true;
      this.consecutiveFastHits = 0;
      this.rollNextStreakBudget();
      this.recordAction('balanced_pm');

      const jitter = Math.abs(sampleNormal(this.rng)) * 115;
      rawDelayMs =
        secsLeft <= 20
          ? clamp(310 + this.rng() * 190 + jitter * 0.5, 290, 580)
          : clamp(390 + this.rng() * 290 + jitter, 360, 820);
      mouseUrgency = clamp(1.32 + this.rng() * 0.24, 1.28, 1.58);
      balanceReasonVi = 'Cân bằng chống lộ bot (nhịp kiểm tra mắt)';
      this.lastEventVi = `Khớp ${expectedStep.myPremoveSan} · Tự cân bằng nhịp kiểm tra (${Math.round(rawDelayMs)}ms)`;
      this.lastEventType = 'balance';
    } else {
      // Crisp human Bullet premove snap with organic log-normal jitter (never fixed 50ms!)
      this.consecutiveFastHits += 1;
      this.recordAction('fast_pm');

      const logNormJitter = Math.exp(sampleNormal(this.rng) * 0.28);
      if (secsLeft <= 10.0) {
        rawDelayMs = clamp(105 * logNormJitter + this.rng() * 55, 85, 240);
        mouseUrgency = clamp(1.74 + this.rng() * 0.14, 1.70, 1.88);
      } else if (expectedStep.isBookStep || expectedStep.safetyTag === 'RECAPTURE_ZERO_RISK') {
        rawDelayMs = clamp(145 * logNormJitter + this.rng() * 85, 110, 310);
        mouseUrgency = clamp(1.62 + this.rng() * 0.16, 1.55, 1.80);
      } else {
        rawDelayMs = clamp(185 * logNormJitter + this.rng() * 110, 135, 360);
        mouseUrgency = clamp(1.52 + this.rng() * 0.18, 1.48, 1.74);
      }
      this.lastEventVi = `Khớp dự đoán #${expectedStep.stepIndex}/${this.currentBatch.steps.length}: đi trước ${expectedStep.myPremoveSan} (${Math.round(rawDelayMs)}ms)`;
      this.lastEventType = 'hit';
    }

    const execDelayMs = Math.round(rawDelayMs * scale);
    this.recordDelay(execDelayMs);

    return {
      status: 'HIT',
      premoveUci: expectedStep.myPremoveUci,
      premoveSan: expectedStep.myPremoveSan,
      from: expectedStep.myFrom,
      to: expectedStep.myTo,
      promotion: expectedStep.myPromotion,
      safetyTag: expectedStep.safetyTag,
      execDelayMs,
      mouseUrgency,
      balanceAdjusted,
      balanceReasonVi,
      logTagVi: balanceAdjusted
        ? `Khớp #${expectedStep.stepIndex} + Cân bằng chống lộ bot`
        : `Khớp dự đoán #${expectedStep.stepIndex}/${this.currentBatch.steps.length}`,
      remainingInBatch,
      newBatch: null,
    };
  }

  private recordAction(flag: 'fast_pm' | 'balanced_pm' | 'normal'): void {
    this.recentActionFlags.push(flag);
    if (this.recentActionFlags.length > 14) {
      this.recentActionFlags.shift();
    }
  }

  private recordDelay(ms: number): void {
    this.recentDelayMs.push(ms);
    if (this.recentDelayMs.length > 18) {
      this.recentDelayMs.shift();
    }
  }

  private rankFastBulletMoves(
    chess: Chess,
    legal: Move[],
    checkHangingForTopN: number
  ): { move: Move; evalMy: number; isCheckmate: boolean; leavesHanging: boolean }[] {
    const turnSign = chess.turn() === 'w' ? 1 : -1;
    const isOpening = chess.moveNumber() <= 12;

    // Fast heuristic pre-scoring so we only evaluate the top promising moves deeply
    const scoredPre = legal.map((m) => {
      let h = 0;
      if (m.san.includes('#')) h += 90000;
      else if (m.san.includes('+')) h += 85;
      if (m.captured) {
        h += 120 + (PIECE_VALUES[m.captured] || 100) * 1.4 - (PIECE_VALUES[m.piece] || 100) * 0.25;
      }
      if (m.promotion) h += 650;
      if (m.san === 'O-O' || m.san === 'O-O-O') h += 110;
      if (isOpening && (m.piece === 'n' || m.piece === 'b')) {
        const fromRank = m.from[1];
        if (fromRank === '1' || fromRank === '8') h += 55;
      }
      if (m.to === 'e4' || m.to === 'd4' || m.to === 'e5' || m.to === 'd5') h += 42;
      if (m.to === 'c3' || m.to === 'f3' || m.to === 'c6' || m.to === 'f6') h += 28;
      return { move: m, h };
    });

    scoredPre.sort((a, b) => b.h - a.h);
    const shortlist = scoredPre.slice(0, Math.min(12, scoredPre.length));

    const evaluated: { move: Move; evalMy: number; isCheckmate: boolean; leavesHanging: boolean }[] = [];
    for (const item of shortlist) {
      chess.move(item.move);
      const isMate = chess.isCheckmate();
      const cp = isMate ? 9900 : turnSign * evaluateBoardCp(chess);
      chess.undo();
      evaluated.push({
        move: item.move,
        evalMy: cp / 100,
        isCheckmate: isMate,
        leavesHanging: false,
      });
    }

    evaluated.sort((a, b) => b.evalMy - a.evalMy);

    // Check hanging-piece safety on top N moves (fast & avoids blind premove blunders)
    const inspectCount = Math.min(checkHangingForTopN, evaluated.length);
    for (let i = 0; i < inspectCount; i++) {
      const entry = evaluated[i];
      if (!entry.isCheckmate) {
        entry.leavesHanging = isMoveRiskyHanging(chess, entry.move, false);
        if (entry.leavesHanging) {
          entry.evalMy -= 1.85;
        }
      }
    }
    evaluated.sort((a, b) => b.evalMy - a.evalMy);
    return evaluated;
  }

  private pickPredictedOpponentMove(chess: Chess): Move | null {
    const legal = chess.moves({ verbose: true });
    if (legal.length === 0) return null;

    // 1. In early opening, prefer standard repertoire/mainline response if in book
    if (chess.moveNumber() <= 10) {
      const rep = lookupRepertoire(chess.fen());
      if (rep && rep.choices.length > 0) {
        const topChoice = rep.choices[0];
        const found = legal.find((m) => moveToUci(m) === topChoice.uci);
        if (found) return found;
      }
    }

    // 2. Ultra-fast (<4ms) tactical prediction of opponent's strongest natural reply
    const ranked = this.rankFastBulletMoves(chess, legal, 4);
    return ranked.length > 0 ? ranked[0].move : legal[0];
  }

  private pickBulletReplyMove(chess: Chess): {
    move: Move;
    evalMy: number;
    isBookStep: boolean;
    isForced: boolean;
    safeFallback: { move: Move; evalMy: number } | null;
  } | null {
    const legal = chess.moves({ verbose: true });
    if (legal.length === 0) return null;

    const mvNum = chess.moveNumber();
    const isEarlyShield = mvNum <= EARLY_PRECISION_SHIELD_MAX_MOVE;

    // 1. Honor deterministic opening repertoire first (Vienna/Evans, Dragon/Benko/Marshall + Fixed Counters)
    if (mvNum <= 12) {
      const rep = lookupRepertoire(chess.fen());
      if (rep && rep.choices.length > 0) {
        const picked = pickWeightedChoice(rep.choices, this.rng);
        const found = legal.find((m) => moveToUci(m) === picked.uci);
        if (found) {
          return {
            move: found,
            evalMy: 0.2,
            isBookStep: true,
            isForced: legal.length === 1,
            safeFallback: null,
          };
        }
      }
    }

    // 2. Ultra-fast (<5ms) tactical rollout respecting Early-Game 15-Move Precision Shield
    const ranked = this.rankFastBulletMoves(chess, legal, 6);
    if (ranked.length === 0) {
      return {
        move: legal[0],
        evalMy: 0,
        isBookStep: false,
        isForced: legal.length === 1,
        safeFallback: null,
      };
    }

    const best = ranked[0];
    const shieldCap = isEarlyShield ? 0.24 : 0.45;
    const safeCandidate =
      ranked.find((c) => !c.leavesHanging && best.evalMy - c.evalMy <= shieldCap) ||
      ranked.find((c) => !c.leavesHanging) ||
      best;

    const chosen = best.leavesHanging && safeCandidate ? safeCandidate : best;

    return {
      move: chosen.move,
      evalMy: chosen.evalMy,
      isBookStep: false,
      isForced: legal.length === 1,
      safeFallback: { move: safeCandidate.move, evalMy: safeCandidate.evalMy },
    };
  }
}
