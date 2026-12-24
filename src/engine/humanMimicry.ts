import { Chess } from 'chess.js';
import {
  EngineCandidate,
  MoveClassification,
  PositionAnalysis,
  clamp,
  classifyMove,
  computeSEE,
  extractTacticalMotifs,
  leavesPieceHanging,
  moveToUci,
  scorePositionalPrior,
} from './chessCore';
import {
  ChatLanguage,
  HumanChatPacingState,
  HumiliationLevel,
  HumiliationTaunt,
  createHumanChatPacingState,
  generateHumiliationTaunt,
  getShieldMaxCpLoss,
  isCandidateSoundSac,
  scoreHumiliationMove,
} from './humiliationEngine';
import {
  RepertoireCategory,
  lookupRepertoire,
  lookupSaltyPivot,
} from './openingRepertoire';
import {
  AdaptiveGambitWeight,
  GAMBIT_BOOK_SUMMARY,
  GambitBranchKey,
  OpponentWeaknessProfile,
  WeaknessMotif,
  buildMilestoneTag,
  computeOpponentExploitBias,
  getEffectiveGambitWeight,
  inferGambitBranchKey,
  shouldSaltyPivotOpening,
} from './brainSoulArm';
import {
  ShiroIntentFlavor,
  selectShiroFlavorMove,
} from './shiroAgency';

export interface HumanPersona {
  id: string;
  name: string;
  handle: string;
  archetypeVi: string;
  elo: number;
  speedFactor: number;
  tempOffset: number;
  attackBias: number;
  solidBias: number;
  crueltyBias: number;
  peakMove: number;
  peakWidth: number;
  sigmaS2: number;
  tankProb: number;
  arMomentum: number;
  fatigueRate: number;
}

export interface EmotionState {
  smugness: number; // 0..100 (Hưng phấn / Cà khịa khi áp đảo)
  tilt: number; // 0..100 (Cáu / Nóng vội khi bị ăn lại)
  focus: number; // 0..100 (Tập trung săn mồi)
  fatigue: number; // 0..100 (Mệt mỏi cuối ván)
  moodLabelVi: string;
}

export const EARLY_PRECISION_SHIELD_MAX_MOVE = 20;
export const BRILLIANT_SHIELD_MOVES = 5;
export const GREAT_SHIELD_MOVES = 3;

export interface CognitiveDecision {
  candidate: EngineCandidate;
  thinkMs: number;
  rawHumanSec: number;
  pacingTagVi: string;
  delayFactors: string[];
  isBlunderDoubleTake: boolean;
  isFastReflex: boolean;
  mouseUrgency: number;
  isBookMove: boolean;
  openingLineVi: string | null;
  openingCategory: RepertoireCategory | null;
  isSaltyPivot?: boolean;
  saltyPivotBark?: string;
  isPredatorMode: boolean;
  isManicMode: boolean;
  isEarlyShieldActive: boolean;
  isTacticalShieldActive: boolean;
  tacticalShieldSource: '!!' | '!' | null;
  tacticalShieldMovesRemaining: number;
  triggeredShieldSym: '!!' | '!' | null;
  disrespectLabel: string | null;
  altHoverUci: string | null;
  entropy: number;
  taunt: HumiliationTaunt | null;
  emotion: EmotionState;
  exploitBiasApplied?: number;
  exploitMotif?: WeaknessMotif | null;
  milestoneTag?: string;
  flavorLabelVi?: string;
  flavorReasonVi?: string;
}

export interface HumanLikenessAudit {
  overallScore: number; // 0..100
  timingRealism: number;
  moveNaturalness: number;
  acplVariance: number;
  antiDetectionGrade: string;
  summaryVi: string;
}

export const PERSONA_ARCHETYPES = [
  {
    id: 'berserker',
    name: 'Đức Minh',
    handle: 'minh_gambit666',
    archetypeVi: 'Cuồng sát điên cuồng',
    baseSpeed: 0.78,
    baseTemp: 0.08,
    attackBias: 0.48,
    solidBias: -0.14,
    crueltyBias: 1.65,
  },
  {
    id: 'shark',
    name: 'Hải Đăng',
    handle: 'hdang_gambit',
    archetypeVi: "Sát thủ King's & Morra",
    baseSpeed: 0.82,
    baseTemp: 0.06,
    attackBias: 0.40,
    solidBias: -0.10,
    crueltyBias: 1.50,
  },
  {
    id: 'fox',
    name: 'Minh Triết',
    handle: 'triet_marshall',
    archetypeVi: 'Cáo điên thí quân',
    baseSpeed: 0.94,
    baseTemp: 0.02,
    attackBias: 0.34,
    solidBias: -0.02,
    crueltyBias: 1.40,
  },
  {
    id: 'street',
    name: 'Tuấn Kiệt',
    handle: 'kiet_dragon',
    archetypeVi: 'Kỳ thủ bão táp',
    baseSpeed: 0.84,
    baseTemp: 0.09,
    attackBias: 0.44,
    solidBias: -0.12,
    crueltyBias: 1.58,
  },
] as const;

export function softBound(val: number, lo: number, hi: number): number {
  if (val < lo) {
    const span = Math.max(0.05, lo * 0.32);
    return Math.max(0.14, lo - span * Math.tanh((lo - val) / span));
  }
  if (val > hi) {
    const span = Math.max(0.35, hi * 0.16);
    return hi + span * Math.tanh((val - hi) / span);
  }
  return val;
}

function gaussRand(rng: () => number): number {
  let u = 0;
  let v = 0;
  while (u === 0) u = rng();
  while (v === 0) v = rng();
  return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
}

function squareDistance(fromSq: string, toSq: string): number {
  const f1 = fromSq.charCodeAt(0) - 97;
  const r1 = parseInt(fromSq[1], 10);
  const f2 = toSq.charCodeAt(0) - 97;
  const r2 = parseInt(toSq[1], 10);
  return Math.hypot(f2 - f1, r2 - r1);
}

export function createContinuousPersona(archetypeId: string, elo: number, rng: () => number = Math.random): HumanPersona {
  const arch = PERSONA_ARCHETYPES.find((a) => a.id === archetypeId) || PERSONA_ARCHETYPES[0];
  const spd = softBound(arch.baseSpeed * Math.exp(gaussRand(rng) * 0.14), 0.68, 1.45);
  return {
    id: arch.id,
    name: arch.name,
    handle: arch.handle,
    archetypeVi: arch.archetypeVi,
    elo: clamp(elo, 1100, 2500),
    speedFactor: spd,
    tempOffset: clamp(arch.baseTemp + gaussRand(rng) * 0.03, -0.08, 0.16),
    attackBias: clamp(arch.attackBias + gaussRand(rng) * 0.04, 0.16, 0.62),
    solidBias: clamp(arch.solidBias + gaussRand(rng) * 0.03, -0.22, 0.15),
    crueltyBias: arch.crueltyBias,
    peakMove: 11.0 + rng() * 8.5,
    peakWidth: 10.5 + rng() * 7.5,
    sigmaS2: 0.38 + rng() * 0.22,
    tankProb: 0.16 + rng() * 0.2,
    arMomentum: 0.08 + rng() * 0.1,
    fatigueRate: 0.001 + rng() * 0.003,
  };
}

export class HumanMimicrySession {
  public persona: HumanPersona;
  public emotion: EmotionState;
  private prevThinkSec = 1.1;
  private prevMyEval = 0;
  private planChainLeft = 0;
  private usedTauntIds = new Set<string>();
  private lastTauntMove = -10;
  private chatPacing: HumanChatPacingState;
  private wasInOpeningFlow = true;
  private didOutOfBookPause = false;
  private oppTempoEma = 2.6;
  private tacticalShieldMovesLeft = 0;
  private tacticalShieldSource: '!!' | '!' | null = null;
  private rng: () => number;

  // Telemetry for Anti-Detection Audit
  public thinkHistorySec: number[] = [];
  public cpLossHistory: number[] = [];
  public lastDelayFactors: string[] = [];
  public top1Matches = 0;
  public totalBotMoves = 0;

  constructor(archetypeId: string, elo: number, rng: () => number = Math.random) {
    this.rng = rng;
    this.persona = createContinuousPersona(archetypeId, elo, rng);
    this.chatPacing = createHumanChatPacingState('humiliate', rng);
    this.emotion = {
      smugness: 18,
      tilt: 0,
      focus: 78,
      fatigue: 0,
      moodLabelVi: 'Bình tĩnh quan sát',
    };
  }

  public reset(archetypeId: string, elo: number, intensity: HumiliationLevel = 'humiliate') {
    this.persona = createContinuousPersona(archetypeId, elo, this.rng);
    this.prevThinkSec = 0.8 + this.rng() * 0.6;
    this.prevMyEval = 0;
    this.planChainLeft = 0;
    this.usedTauntIds.clear();
    this.lastTauntMove = -10;
    this.chatPacing = createHumanChatPacingState(intensity, this.rng);
    this.wasInOpeningFlow = true;
    this.didOutOfBookPause = false;
    this.oppTempoEma = 2.6;
    this.tacticalShieldMovesLeft = 0;
    this.tacticalShieldSource = null;
    this.thinkHistorySec = [];
    this.cpLossHistory = [];
    this.lastDelayFactors = [];
    this.top1Matches = 0;
    this.totalBotMoves = 0;
    this.emotion = {
      smugness: 18,
      tilt: 0,
      focus: 78,
      fatigue: 0,
      moodLabelVi: 'Bình tĩnh quan sát',
    };
  }

  private sampleExGauss(meanSec: number): number {
    const gMu = Math.max(0.14, meanSec * 0.72);
    const gSd = Math.max(0.05, gMu * 0.24);
    const tau = Math.max(0.06, meanSec * 0.28);
    const expPart = -Math.log(Math.max(1e-6, this.rng())) * tau;
    return Math.max(0.18, gMu + gaussRand(this.rng) * gSd + expPart);
  }

  private sampleLogNorm(meanSec: number, sigma: number): number {
    const m = Math.max(0.2, meanSec);
    const mu = Math.log(m) - 0.5 * sigma * sigma;
    return Math.exp(mu + sigma * gaussRand(this.rng));
  }

  private updateEmotion(myEval: number, moveNumber: number, oppBlundered: boolean) {
    const evalDelta = myEval - this.prevMyEval;
    this.prevMyEval = myEval;

    if (oppBlundered) {
      this.emotion.smugness = clamp(this.emotion.smugness + 26, 0, 100);
      this.emotion.focus = clamp(this.emotion.focus + 18, 0, 100);
      this.emotion.tilt = clamp(this.emotion.tilt - 15, 0, 100);
    } else if (myEval >= 2.2) {
      this.emotion.smugness = clamp(this.emotion.smugness + 10, 0, 100);
      this.emotion.focus = clamp(this.emotion.focus + 5, 0, 100);
    } else if (evalDelta <= -1.4) {
      this.emotion.tilt = clamp(this.emotion.tilt + 28, 0, 100);
      this.emotion.smugness = clamp(this.emotion.smugness - 25, 0, 100);
    } else {
      this.emotion.tilt = clamp(this.emotion.tilt * 0.82, 0, 100);
      this.emotion.smugness = clamp(this.emotion.smugness * 0.94 + (myEval > 0.6 ? 4 : 0), 0, 100);
    }

    this.emotion.fatigue = clamp(Math.round(Math.max(0, moveNumber - 18) * this.persona.fatigueRate * 320), 0, 100);

    if (oppBlundered) {
      this.emotion.moodLabelVi = 'Cuồng sát săn sai lầm';
    } else if (this.emotion.smugness >= 62) {
      this.emotion.moodLabelVi = 'Điên cuồng dồn ép';
    } else if (this.emotion.tilt >= 40) {
      this.emotion.moodLabelVi = 'Khát máu tìm đòn thí quân';
    } else if (this.emotion.fatigue >= 55) {
      this.emotion.moodLabelVi = 'Vẫn giữ áp lực bão táp';
    } else {
      this.emotion.moodLabelVi = 'Sẵn sàng bùng nổ thế trận';
    }
  }

  public computeCognitiveThinkTime(params: {
    chess: Chess;
    chosen: EngineCandidate;
    entropy: number;
    top1Prob: number;
    secsLeft: number;
    totalSecs: number;
    isBook: boolean;
    oppBlundered: boolean;
    oppThinkSec?: number;
    fastDemoScale?: number;
  }): {
    thinkMs: number;
    rawHumanSec: number;
    pacingTagVi: string;
    isBlunderDoubleTake: boolean;
    isFastReflex: boolean;
    mouseUrgency: number;
    delayFactors: string[];
  } {
    const {
      chess,
      chosen,
      entropy,
      top1Prob,
      secsLeft,
      totalSecs,
      isBook,
      oppBlundered,
      oppThinkSec,
      fastDemoScale = 0.52,
    } = params;

    const p = this.persona;
    const mvNum = chess.moveNumber();
    const legalCount = chess.moves().length;
    const history = chess.history({ verbose: true });
    const lastMove = history.length > 0 ? history[history.length - 1] : null;
    const isRecapture = Boolean(lastMove && chosen.move.to === lastMove.to && chosen.move.captured);
    const isEarlyOpening = mvNum <= 2 && !oppBlundered && !chess.inCheck();
    const isEarlyCastle =
      mvNum <= 10 &&
      (chosen.move.flags.includes('k') || chosen.move.flags.includes('q')) &&
      !oppBlundered &&
      !chess.inCheck();
    const isMateIn1 = chosen.myMate === 1;
    const isClearObvious = top1Prob >= 0.8 && entropy < 0.45 && !oppBlundered;
    const piecesLeft = chess
      .board()
      .flat()
      .filter((c) => c !== null).length;

    const sLeft = Math.max(1, secsLeft);
    const tTot = Math.max(60, totalSecs);
    const pressureMult = 0.14 + 0.86 / (1.0 + Math.exp(-(sLeft - 18) / 8.0));
    const tcScale = clamp((sLeft / tTot) ** 0.25, 0.45, 1.12) * (0.45 + 0.55 * pressureMult);

    const factors: string[] = [];
    let rawSec = 1.2;
    let pacingTagVi = 'Tính biến';
    let isBlunderDoubleTake = false;
    let isFastReflex = false;
    let mouseUrgency = 1.16;

    // Update opponent tempo EMA for social rhythm entrainment
    if (oppThinkSec !== undefined && oppThinkSec >= 0.15) {
      this.oppTempoEma = 0.72 * this.oppTempoEma + 0.28 * clamp(oppThinkSec, 0.25, 16.0);
    }

    // Check Out-of-Book Cognitive Cliff (first move leaving familiar opening book)
    const isOutOfBookCliff =
      this.wasInOpeningFlow &&
      !this.didOutOfBookPause &&
      !isBook &&
      !isEarlyOpening &&
      !isRecapture &&
      !isEarlyCastle &&
      mvNum >= 4 &&
      mvNum <= 11;
    if ((isBook || isEarlyOpening) && mvNum <= 7) {
      this.wasInOpeningFlow = true;
    } else if (mvNum > 7) {
      this.wasInOpeningFlow = false;
    }

    // 1. BLUNDER DOUBLE-TAKE ("Ơ kìa? Có bẫy không?" pause!)
    if (oppBlundered && legalCount > 1 && !isMateIn1 && sLeft >= 15) {
      const shockMean = 1.78 * p.speedFactor * tcScale;
      rawSec = clamp(this.sampleLogNorm(shockMean, 0.28), 1.1, 3.4);
      pacingTagVi = 'Ơ kìa? Kiểm tra bẫy';
      isBlunderDoubleTake = true;
      mouseUrgency = 1.22;
      factors.push('DoubleTake');
    } else if (sLeft < 12) {
      rawSec = this.sampleExGauss(0.28 * p.speedFactor);
      pacingTagVi = 'Cạn giờ siêu tốc';
      isFastReflex = true;
      mouseUrgency = 1.72;
      factors.push('TimeScramble');
    } else if (legalCount === 1) {
      rawSec = this.sampleExGauss(0.3 * p.speedFactor);
      pacingTagVi = 'Bắt buộc siêu nhanh';
      isFastReflex = true;
      mouseUrgency = 1.62;
      factors.push('ForcedFast');
    } else if (isMateIn1) {
      rawSec = this.sampleExGauss(0.34 * p.speedFactor);
      pacingTagVi = 'Chốt chiếu bí tức thì';
      isFastReflex = true;
      mouseUrgency = 1.68;
      factors.push('Mate1Snap');
    } else if (isEarlyOpening || (isBook && mvNum <= 8)) {
      const opMean = mvNum <= 1 ? 1.25 : 2.1 * p.speedFactor;
      rawSec = clamp(this.sampleLogNorm(opMean, 0.22), mvNum <= 1 ? 0.9 : 1.2, mvNum <= 1 ? 1.7 : 3.2);
      pacingTagVi = mvNum <= 1 ? 'Mở màn tự nhiên' : 'Khai cuộc trong sách';
      isFastReflex = false;
      mouseUrgency = mvNum <= 1 ? 1.28 : 1.18;
      factors.push('BookOpening');
    } else if ((isRecapture && mvNum >= 3 && top1Prob >= 0.82)) {
      const obMean = 0.68 * p.speedFactor * clamp(tcScale ** 0.25, 0.8, 1.05);
      rawSec = clamp(this.sampleExGauss(obMean), 0.45, 0.95);
      pacingTagVi = 'Phản xạ ăn lại';
      isFastReflex = true;
      mouseUrgency = 1.48;
      factors.push('ObviousReflex');
    } else if (isOutOfBookCliff && sLeft >= 20) {
      this.didOutOfBookPause = true;
      this.wasInOpeningFlow = false;
      const cliffMean = 2.05 * p.speedFactor * tcScale * clamp(0.75 + 0.38 * entropy, 0.75, 1.65);
      rawSec = clamp(this.sampleLogNorm(cliffMean, 0.3), 1.2, 4.8);
      pacingTagVi = 'Thoát sách khai cuộc';
      mouseUrgency = 1.06;
      factors.push('OutOfBookCliff');
    } else if (this.planChainLeft > 0 && !chess.inCheck() && entropy < 1.2) {
      this.planChainLeft--;
      rawSec = this.sampleExGauss(0.76 * p.speedFactor * tcScale);
      pacingTagVi = 'Theo kế hoạch sẵn';
      mouseUrgency = 1.3;
      factors.push('PlanChain');
    } else {
      // System 2: Heavy-tailed lognormal driven by Shannon entropy & middlegame U-curve
      const phaseCurve = 0.72 + 1.12 * Math.exp(-((mvNum - p.peakMove) ** 2) / (2 * p.peakWidth * p.peakWidth));
      const entMult = clamp(0.52 + 0.72 * entropy, 0.55, 2.4);
      const meanS2 = 1.38 * phaseCurve * entMult * tcScale * p.speedFactor;
      rawSec = this.sampleLogNorm(meanS2, p.sigmaS2);
      pacingTagVi = entropy >= 1.15 ? 'Cân nhắc nhiều nhánh' : 'Tính biến chiến thuật';
      mouseUrgency = entropy >= 1.15 ? 1.06 : 1.18;

      if (entropy >= 1.15 && sLeft >= 35 && this.rng() < p.tankProb) {
        rawSec *= 1.35 + this.rng() * 0.75;
        this.planChainLeft = 1 + Math.floor(this.rng() * 3);
        pacingTagVi = 'Ngâm sâu bước ngoặt';
        mouseUrgency = 1.02;
        factors.push('DeepTank');
      }
    }

    // 2. Wake-Up Latency (Attention Drift): scaled down on obvious/fast opening reflexes
    if (oppThinkSec !== undefined && oppThinkSec >= 7.0 && sLeft >= 15) {
      const wakeScale = isFastReflex ? 0.35 : 1.0;
      const wakeSec = clamp((0.28 + (oppThinkSec - 7.0) * 0.045 + this.rng() * 0.34) * wakeScale, 0.1, 0.9);
      rawSec += wakeSec;
      factors.push(`WakeUp+${wakeSec.toFixed(1)}s`);
    }

    // 3. Opponent Tempo Entrainment (social mirroring of blitz vs slow opponents)
    if (sLeft >= 15 && !isBlunderDoubleTake) {
      if (this.oppTempoEma <= 1.25) {
        rawSec *= 0.88 + this.rng() * 0.06;
        mouseUrgency = clamp(mouseUrgency + 0.08, 0.9, 1.8);
        factors.push('TempoFast');
      } else if (this.oppTempoEma >= 5.2 && !isFastReflex) {
        rawSec *= 1.08 + this.rng() * 0.09;
        factors.push('TempoSlow');
      }
    }

    // 4. Move-Geometry & Safety Verification costs (SKIP on Fast-Path opening/obvious reflexes!)
    if (!isFastReflex && sLeft >= 15) {
      const dist = squareDistance(chosen.move.from, chosen.move.to);
      if (dist >= 4.2 && !isRecapture) {
        rawSec += 0.16 + this.rng() * 0.24;
        factors.push('ScanGeo');
      }
      if (chosen.san.includes('+') && !chosen.san.includes('#') && !isBook) {
        rawSec += 0.12 + this.rng() * 0.22;
        factors.push('CheckVerify');
      }
      if (piecesLeft <= 7 && chosen.myEval >= 4.5 && sLeft >= 18) {
        rawSec += 0.26 + this.rng() * 0.38;
        factors.push('AntiStalemate');
      }
    }

    // 5. Emotion-Coupled Modulation (Tilt -> impulsive/faster; Smugness -> savoring on non-fast moves)
    if (this.emotion.tilt >= 42) {
      rawSec *= clamp(1.0 - (this.emotion.tilt - 35) * 0.0024, 0.84, 1.0);
      mouseUrgency = clamp(mouseUrgency + 0.08, 0.9, 1.8);
      factors.push('TiltRush');
    } else if (this.emotion.smugness >= 70 && !isFastReflex && !isBook && sLeft >= 20) {
      rawSec *= 1.06 + this.rng() * 0.08;
      factors.push('SmugSavor');
    }

    // Fast-Path AR(1) bypass: prevent prior DeepTank from dragging down obvious recaptures / openings!
    const arEff = isFastReflex ? 0.03 : p.arMomentum;
    const blended = arEff * this.prevThinkSec + (1 - arEff) * rawSec;
    const loJitter = (isFastReflex ? 0.15 : sLeft < 10 ? 0.2 : 0.32) + this.rng() * (isFastReflex ? 0.05 : 0.08);
    const bounded = softBound(blended, loJitter, Math.min(10.5, Math.max(1.4, sLeft * 0.13)));
    this.prevThinkSec = bounded;

    this.thinkHistorySec.push(Number(bounded.toFixed(2)));
    if (this.thinkHistorySec.length > 40) this.thinkHistorySec.shift();
    this.lastDelayFactors = factors.slice(0, 4);

    // Web interactive delay: preserve genuine human think rhythm on real games (no 0.45x crushing)
    const minInteractive = isFastReflex ? 450 : 900;
    const maxInteractive = sLeft < 15 ? 900 : 14000;
    const effectiveScale = fastDemoScale !== undefined && fastDemoScale >= 0.85 ? fastDemoScale : 1.0;
    const interactiveMs = Math.round(clamp(bounded * 1000 * effectiveScale, minInteractive, maxInteractive));
    return {
      thinkMs: interactiveMs,
      rawHumanSec: Number(bounded.toFixed(2)),
      pacingTagVi: `${pacingTagVi} · ${bounded.toFixed(1)}s`,
      isBlunderDoubleTake,
      isFastReflex,
      mouseUrgency: Number(clamp(mouseUrgency, 0.9, 1.8).toFixed(2)),
      delayFactors: this.lastDelayFactors,
    };
  }

  public chooseMove(params: {
    chess: Chess;
    analysis: PositionAnalysis;
    intensity: HumiliationLevel;
    oppLastClassification: MoveClassification | null;
    secsLeft: number;
    totalSecs: number;
    oppThinkSec?: number;
    chatLang?: ChatLanguage;
    fastDemoScale?: number;
    tilt?: number;
    saltyPivot?: {
      lossStreak: number;
      hasOpeningMemoryPenalty: boolean;
      penalizedUci?: string;
      fatigue?: number;
    };
    opponentWeaknessProfile?: OpponentWeaknessProfile;
    gambitWeights?: Record<GambitBranchKey, AdaptiveGambitWeight>;
    currentGameId?: number;
    shiroAgencyEnabled?: boolean;
    shiroFlavor?: ShiroIntentFlavor;
    shiroFlavorFromChat?: boolean;
    neuralYandereSpike?: boolean;
    neuralYandereRefractory?: boolean;
  }): CognitiveDecision | null {
    const {
      chess,
      analysis,
      intensity,
      oppLastClassification,
      secsLeft,
      totalSecs,
      oppThinkSec,
      chatLang = 'en',
      fastDemoScale = 0.52,
      tilt = 0,
      saltyPivot,
      opponentWeaknessProfile,
      gambitWeights,
      currentGameId = 1,
      shiroAgencyEnabled = true,
      shiroFlavor = 'NONE',
      shiroFlavorFromChat = false,
      neuralYandereSpike = false,
      neuralYandereRefractory = false,
    } = params;

    const cands = analysis.candidates;
    if (cands.length === 0) return null;

    const best = cands[0];
    const mvNum = chess.moveNumber();
    const oppHungVal = analysis.hangingSquares
      .filter((h) => h.color !== chess.turn())
      .reduce((mx, h) => Math.max(mx, h.value), 0);

    const oppBlundered = Boolean(
      (oppLastClassification &&
        (oppLastClassification.sym === '??' ||
          oppLastClassification.sym === '?' ||
          oppLastClassification.sym === '✖' ||
          oppLastClassification.epLoss >= 0.085)) ||
        oppHungVal >= 300
    );

    this.updateEmotion(best.myEval, mvNum, oppBlundered);

    // 1. Deterministic 4-Opening Cute Brutal Gambit Girl Repertoire + Link 2 (Adaptive Gambit Weight / Pouting Pivot)
    const normalRep = lookupRepertoire(chess.fen());
    const branchKey = inferGambitBranchKey(normalRep?.choices?.[0]?.lineNameVi);
    const adaptiveW = getEffectiveGambitWeight(gambitWeights, branchKey, currentGameId);
    const shouldPivotForPout =
      adaptiveW.isPouting && mvNum >= 3 && mvNum <= 5 && adaptiveW.consecutiveHeavyLosses >= 3;
    const pivotCandidate =
      shouldPivotForPout ||
      (saltyPivot &&
        shouldSaltyPivotOpening({
          moveNumber: mvNum,
          lossStreak: saltyPivot.lossStreak,
          hasOpeningMemoryPenalty: saltyPivot.hasOpeningMemoryPenalty,
          openingWeightMult: adaptiveW.weightMult,
          fatigue: saltyPivot.fatigue ?? 0,
        }))
        ? lookupSaltyPivot(chess.fen())
        : null;
    const repEntry = pivotCandidate || normalRep;
    let chosen: EngineCandidate | null = null;
    let isBookMove = false;
    let openingLineVi: string | null = null;
    let openingCategory: RepertoireCategory | null = null;
    let isSaltyPivot = false;
    let saltyPivotBark: string | undefined;
    let isPredatorMode = false;
    let isManicMode = false;
    let disrespectLabel: string | null = null;

    if (repEntry && mvNum <= 12 && !chess.inCheck() && !oppBlundered) {
      const legalVerbose = chess.moves({ verbose: true });
      const turnSign = chess.turn() === 'w' ? 1 : -1;
      const validBook: { cand: EngineCandidate; w: number; lineNameVi: string; category: RepertoireCategory }[] = [];

      for (const ch of repEntry.choices) {
        if (pivotCandidate && saltyPivot?.penalizedUci && ch.uci === saltyPivot.penalizedUci) {
          continue;
        }
        let w = ch.weight;
        const chBranch = inferGambitBranchKey(ch.lineNameVi);
        if (chBranch && !pivotCandidate) {
          w *= getEffectiveGambitWeight(gambitWeights, chBranch, currentGameId).weightMult;
        }
        if (tilt >= 7 && ch.lineNameVi.includes('Muzio')) {
          w *= 2.4;
        }
        let cand = cands.find((c) => c.uci === ch.uci) || null;
        if (cand) {
          // Generous gambit tolerance (up to 1.2 pawns; Muzio knight sac allowed even deeper so 5.O-O! always fires under shallow 2-ply search)
          const isExplicitSac = ch.lineNameVi.includes('Muzio') && (cand.myMate === null || cand.myMate > 0);
          if (isExplicitSac || best.myEval - cand.myEval <= 1.2) {
            validBook.push({ cand, w, lineNameVi: ch.lineNameVi, category: ch.category });
          }
        } else {
          // Even if shallow MultiPV(5) didn't rank a gambit sacrifice in top-5, construct it directly from legal moves!
          const legalMatch = legalVerbose.find((m) => moveToUci(m) === ch.uci);
          if (legalMatch) {
            const synthEval = Math.max(-0.55, best.myEval - 0.35);
            const synthCand: EngineCandidate = {
              move: legalMatch,
              uci: ch.uci,
              san: legalMatch.san,
              evalWhite: synthEval * turnSign,
              myEval: synthEval,
              mate: null,
              myMate: null,
              pv: [ch.uci],
              motifs: extractTacticalMotifs(chess, legalMatch, synthEval, null),
              seeGain: legalMatch.captured ? computeSEE(chess, legalMatch) : 0,
              leavesHanging: leavesPieceHanging(chess, legalMatch),
            };
            validBook.push({ cand: synthCand, w, lineNameVi: ch.lineNameVi, category: ch.category });
          }
        }
      }

      if (validBook.length > 0) {
        const totalW = validBook.reduce((s, x) => s + x.w, 0);
        let r = this.rng() * totalW;
        let pickedItem = validBook[0];
        for (const item of validBook) {
          r -= item.w;
          if (r <= 0) {
            pickedItem = item;
            break;
          }
        }
        chosen = pickedItem.cand;
        isBookMove = true;
        openingLineVi = pickedItem.lineNameVi;
        openingCategory = pickedItem.category;
        isSaltyPivot = openingCategory === 'SALTY_PIVOT';
        if (isSaltyPivot) {
          saltyPivotBark = GAMBIT_BOOK_SUMMARY.saltyPivotBark;
        }
        isManicMode =
          openingCategory === 'KINGS_GAMBIT' ||
          openingCategory === 'SMITH_MORRA_GAMBIT' ||
          openingCategory === 'STAFFORD_GAMBIT' ||
          openingCategory === 'ROUSSEAU_GAMBIT' ||
          openingCategory === 'BUDAPEST_GAMBIT';
      }
    }

    // 2. Hybrid Human Policy + Manic Berserker & Humiliate Scoring + Precision Shields (<=20 moves OR !! 5 moves / ! 3 moves)
    let isTacticalShieldActive = false;
    let activeShieldSource: '!!' | '!' | null = null;
    let activeShieldRemaining = 0;
    if (this.tacticalShieldMovesLeft > 0) {
      isTacticalShieldActive = true;
      activeShieldRemaining = this.tacticalShieldMovesLeft;
      activeShieldSource = this.tacticalShieldSource || '!';
      this.tacticalShieldMovesLeft -= 1;
      if (this.tacticalShieldMovesLeft === 0) {
        this.tacticalShieldSource = null;
      }
    }

    const isEarlyShieldActive = mvNum <= EARLY_PRECISION_SHIELD_MAX_MOVE;
    const isAnyShieldActive = isEarlyShieldActive || isTacticalShieldActive;
    const eloNorm = clamp((this.persona.elo - 1100) / 1400, 0.05, 1.0);
    const naturalInaccuracyBudget = oppBlundered
      ? 0.22
      : clamp(0.42 - eloNorm * 0.18 + (this.emotion.fatigue / 100) * 0.06, 0.18, 0.38);
    const calmInaccuracyBudget = isTacticalShieldActive
      ? 0.15
      : isEarlyShieldActive
        ? oppBlundered
          ? 0.16
          : 0.24
        : naturalInaccuracyBudget;

    const allowSoftInacc =
      !isAnyShieldActive && !oppBlundered && !chess.inCheck() && best.myEval > -1.5 && this.rng() < 0.14;
    const unshieldedMax = oppBlundered ? 0.24 : allowSoftInacc ? 0.66 : 0.34;

    const rawLogits: number[] = [];
    const logits: number[] = [];
    const predEvals = cands.map((c) =>
      scoreHumiliationMove({
        chess,
        candidate: c,
        bestCandidate: best,
        intensity,
        oppLastClassification,
        oppHungPieceValue: oppHungVal,
        tacticalShieldActive: isTacticalShieldActive,
      })
    );

    const baseTemp = clamp(
      (oppBlundered ? 0.36 : 0.76 - eloNorm * 0.20) + this.persona.tempOffset,
      0.28,
      1.20
    );
    const temp = isTacticalShieldActive
      ? clamp(baseTemp * 0.52, 0.22, 0.42)
      : isEarlyShieldActive
        ? clamp(baseTemp * 0.68, 0.24, 0.64)
        : baseTemp;

    const legalCount = chess.moves().length;
    const isSoundSacFlags = cands.map((c) => isCandidateSoundSac(c, best.myEval, isAnyShieldActive, false));

    for (let i = 0; i < cands.length; i++) {
      const c = cands[i];
      const pred = predEvals[i];
      const cpLoss = Math.max(0, best.myEval - c.myEval);
      const posPrior = scorePositionalPrior(chess, c.move, analysis.phase);
      const isSoundSac = isSoundSacFlags[i];

      // Keep rawLogits unshielded so Shannon entropy & OutOfBookCliff timing reflect true human complexity
      let baseLogit = posPrior * 1.1 - cpLoss * (oppBlundered ? 5.0 : isSoundSac ? 1.8 : allowSoftInacc ? 1.05 : 2.6 + eloNorm * 1.8);

      if (c.myMate !== null && c.myMate > 0) baseLogit += 7.5 / Math.max(1, c.myMate);
      if (c.myMate !== null && c.myMate < 0) baseLogit -= 8.5;
      if (c.leavesHanging && !isSoundSac && i > 0) baseLogit -= 5.2;
      if (cpLoss > (allowSoftInacc ? unshieldedMax : naturalInaccuracyBudget) && !isSoundSac && i > 0) baseLogit -= 3.6;

      rawLogits.push(baseLogit);

      // Manic Berserker + Cruelty Amplification (dampened when cpLoss > 0.10 to prevent weak throws)
      const crueltyDamp = pred.crueltyScore > 0 && cpLoss > 0.10 ? Math.max(0.15, 1 - cpLoss * 2.4) : 1;
      let logit = baseLogit + pred.crueltyScore * crueltyDamp * this.persona.crueltyBias + pred.chaosScore * 0.45;

      // [LINK 1] Opponent Weakness Exploit Bias (bounded cap <= 0.28, Top-4 natural candidates only)
      if (i < 4 && opponentWeaknessProfile && !oppBlundered && cpLoss <= calmInaccuracyBudget + 0.12) {
        const motifStrings = [
          ...c.motifs.map((m) => `${m.type} ${m.labelVi}`),
          ...(c.san.includes('+') ? ['king_safety'] : []),
        ];
        const ex = computeOpponentExploitBias(opponentWeaknessProfile, motifStrings);
        if (ex.bias > 0) {
          logit += ex.bias;
        }
      }

      if (c.move.captured || c.san.includes('+') || isSoundSac) logit += this.persona.attackBias * 1.15;
      if (c.move.flags.includes('k') || c.move.flags.includes('q')) logit += this.persona.solidBias;

      // [NEURAL m0] Yandere Berserk Spike (Top-4 aggressive bias) vs Refractory cooldown (2 moves timid)
      if (i < 4 && cpLoss <= naturalInaccuracyBudget + 0.14) {
        if (neuralYandereSpike && (c.move.captured || c.san.includes('+') || isSoundSac)) {
          logit += 0.32;
        } else if (neuralYandereRefractory && (c.move.captured || c.san.includes('+') || isSoundSac)) {
          logit -= 0.18;
        }
      }

      // Precision Shield (<=20 moves OR Tactical !! 5-move / ! 3-move shield)
      if (isAnyShieldActive) {
        const shieldMaxLoss = isTacticalShieldActive
          ? best.myEval >= 3.2
            ? 0.18
            : oppBlundered
              ? 0.12
              : 0.15
          : best.myEval >= 3.2
            ? 0.30
            : oppBlundered
              ? 0.18
              : 0.24;
        logit -= cpLoss * (isTacticalShieldActive ? 3.8 : 2.6);
        if (cpLoss > shieldMaxLoss && i > 0) logit -= 6.5;
        if (c.leavesHanging && !isSoundSac && i > 0) logit -= 8.5;
        if (c.myMate !== null && c.myMate < 0 && i > 0) logit -= 10.5;
      } else if (i > 0) {
        // Unshielded sanity guardrail: prevent absurd hanging-piece or mate blunders
        if (c.myMate !== null && c.myMate < 0) logit -= 11.0;
        if (c.leavesHanging && !isSoundSac) logit -= 8.5;
      }

      logits.push(logit);
    }

    // Position complexity (Shannon entropy & top1Prob) from raw natural policy, matching human_logic.py
    const maxRaw = Math.max(...rawLogits);
    const rawExps = rawLogits.map((l) => Math.exp(clamp((l - maxRaw) / 0.85, -25, 0)));
    const sumRawExp = rawExps.reduce((a, b) => a + b, 0) || 1;
    const rawProbs = rawExps.map((e) => e / sumRawExp);
    const entropy = -rawProbs.reduce((acc, pr) => acc + pr * Math.log(Math.max(1e-7, pr)), 0);
    const top1Prob = Math.max(...rawProbs);

    // Style-adjusted softmax distribution for manic move selection
    const maxLogit = Math.max(...logits);
    const exps = logits.map((l) => Math.exp(clamp((l - maxLogit) / temp, -25, 0)));
    const sumExp = exps.reduce((a, b) => a + b, 0) || 1;
    const probs = exps.map((e) => e / sumExp);

    if (!chosen) {
      const streakMaxLoss = isAnyShieldActive ? 0.14 : Math.min(0.35, calmInaccuracyBudget);
      const tooRoboticStreak =
        !oppBlundered &&
        this.totalBotMoves >= 5 &&
        this.top1Matches / this.totalBotMoves > 0.82 &&
        cands.length >= 2 &&
        best.myEval - cands[1].myEval <= streakMaxLoss &&
        !cands[1].leavesHanging &&
        (cands[1].myMate === null || cands[1].myMate > 0) &&
        best.myMate === null;

      if (tooRoboticStreak && this.rng() < 0.55) {
        chosen = cands[1];
      } else {
        let candidatePool = probs.map((pr, idx) => ({ pr, idx }));
        if (isAnyShieldActive) {
          const shieldedMaxLoss = getShieldMaxCpLoss({
            tacticalShieldActive: isTacticalShieldActive,
            earlyShieldActive: isEarlyShieldActive,
            crushing: best.myEval >= 3.2,
            hasSoundSac: false,
            oppBlundered,
          });
          const shielded = candidatePool.filter(({ idx }) => {
            if (idx === 0) return true;
            const c = cands[idx];
            if (c.myMate !== null && c.myMate < 0) return false;
            if (c.leavesHanging && !isSoundSacFlags[idx]) return false;
            return Math.max(0, best.myEval - c.myEval) <= shieldedMaxLoss;
          });
          if (shielded.length > 0) candidatePool = shielded;
        } else {
          // Hard sanity filter even without shield: never hang a piece for nothing, walk into mate, or make wild blunders
          const bestHasNegMate = best.myMate !== null && best.myMate < 0;
          const sane = candidatePool.filter(({ idx }) => {
            if (idx === 0) return true;
            const c = cands[idx];
            if (!bestHasNegMate && c.myMate !== null && c.myMate < 0) return false;
            if (c.leavesHanging && !isSoundSacFlags[idx]) return false;
            return Math.max(0, best.myEval - c.myEval) <= unshieldedMax;
          });
          if (sane.length > 0) candidatePool = sane;
        }

        const order = candidatePool.sort((a, b) => b.pr - a.pr);
        const nuc: { pr: number; idx: number }[] = [];
        let cum = 0;
        const poolSum = order.reduce((s, x) => s + x.pr, 0) || 1;
        for (const item of order) {
          const normPr = item.pr / poolSum;
          if (nuc.length > 0 && normPr < 0.02) break;
          nuc.push({ pr: normPr, idx: item.idx });
          cum += normPr;
          if (cum >= 0.88) break;
        }
        const nucSum = nuc.reduce((s, x) => s + x.pr, 0) || 1;
        let r = this.rng() * nucSum;
        let pickedIdx = nuc[0].idx;
        for (const item of nuc) {
          r -= item.pr;
          if (r <= 0) {
            pickedIdx = item.idx;
            break;
          }
        }
        chosen = cands[pickedIdx];
      }
    }

    // [SAFE FLAVOR OVERRIDE] Only swap among equal-eval safe Top-3 candidates (0 LLM tokens)
    let flavorLabelVi = '';
    let flavorReasonVi = '';
    if (
      shiroAgencyEnabled &&
      shiroFlavor !== 'NONE' &&
      !isBookMove &&
      !chess.inCheck() &&
      cands.length >= 2 &&
      chosen
    ) {
      const toEp = (ev: number, m: number | null) => {
        if (m !== null) return m > 0 ? 1 : 0;
        return 1 / (1 + Math.exp(-ev * 0.85));
      };
      const bestEp = toEp(best.myEval, best.myMate);
      const turnColor = chess.turn();
      const flavorCands = cands.slice(0, 3).map((c) => {
        const myEp = toEp(c.myEval, c.myMate);
        return {
          uci: c.uci,
          san: c.san,
          piece: c.move.piece,
          fromSquare: c.move.from,
          toSquare: c.move.to,
          myEval: c.myEval,
          myMate: c.myMate,
          epLoss: Math.max(0, bestEp - myEp),
          leavesHanging: c.leavesHanging,
          isCapture: Boolean(c.move.captured),
          isCheck: c.san.includes('+') || c.san.includes('#'),
          isCastling: c.san === 'O-O' || c.san === 'O-O-O' || c.move.flags.includes('k') || c.move.flags.includes('q'),
          isQueenTrade: c.move.piece === 'q' && c.move.captured === 'q',
          color: turnColor,
        };
      });
      const flavorRes = selectShiroFlavorMove({
        topCandidates: flavorCands,
        bestEval: best.myEval,
        currentChosenUci: chosen.uci,
        secsLeft,
        inCheck: chess.inCheck(),
        isMateThreat: best.myMate !== null && best.myMate < 0,
        isBookMove,
        flavor: shiroFlavor,
        fromChat: shiroFlavorFromChat,
      });
      if (flavorRes.applied && flavorRes.selectedUci) {
        const swapped = cands.find((c) => c.uci === flavorRes.selectedUci);
        if (swapped) {
          chosen = swapped;
          flavorLabelVi = flavorRes.labelVi;
          flavorReasonVi = flavorRes.reasonVi;
        }
      }
    }

    const chosenIdx = cands.indexOf(chosen);
    const chosenPred = chosenIdx >= 0 ? predEvals[chosenIdx] : predEvals[0];
    isPredatorMode = chosenPred.predatorActive;
    isManicMode = isManicMode || chosenPred.manicActive;
    disrespectLabel = openingLineVi || chosenPred.disrespectLabel;

    // Trigger 5-move shield on !! (Brilliant) or 3-move shield on ! (Great)
    const secondCand = cands.length > 1 ? cands[1] : best;
    const chosenClassForShield = classifyMove({
      playedUci: chosen.uci,
      bestEvalMy: best.myEval,
      bestMateMy: best.myMate,
      secondEvalMy: secondCand.myEval,
      afterEvalMy: chosen.myEval,
      afterMateMy: chosen.myMate,
      bestUci: best.uci,
      legalCount,
      isBook: isBookMove,
      isSacrifice: chosen.motifs.some((m) => m.type === 'SACRIFICE'),
    });
    let triggeredShieldSym: '!!' | '!' | null = null;
    if (chosenClassForShield.sym === '!!') {
      this.tacticalShieldMovesLeft = Math.max(this.tacticalShieldMovesLeft, BRILLIANT_SHIELD_MOVES);
      this.tacticalShieldSource = '!!';
      triggeredShieldSym = '!!';
    } else if (chosenClassForShield.sym === '!') {
      if (this.tacticalShieldMovesLeft < GREAT_SHIELD_MOVES) {
        this.tacticalShieldMovesLeft = GREAT_SHIELD_MOVES;
        this.tacticalShieldSource = '!';
      }
      triggeredShieldSym = '!';
    }

    // Candidate #2 hover target for realistic hesitation micro-behavior during longer thinks
    const altCand = cands.find((c) => c.uci !== chosen!.uci && best.myEval - c.myEval <= 0.8) || null;
    const altHoverUci = altCand ? altCand.uci : null;

    this.totalBotMoves++;
    if (chosen.uci === best.uci) this.top1Matches++;
    this.cpLossHistory.push(Math.max(0, Number(((best.myEval - chosen.myEval) * 100).toFixed(0))));
    if (this.cpLossHistory.length > 40) this.cpLossHistory.shift();

    const timing = this.computeCognitiveThinkTime({
      chess,
      chosen,
      entropy,
      top1Prob,
      secsLeft,
      totalSecs,
      isBook: isBookMove,
      oppBlundered,
      oppThinkSec,
      fastDemoScale,
    });

    const taunt = generateHumiliationTaunt({
      intensity,
      oppClassification: oppLastClassification,
      botCandidate: chosen,
      capturedEnemyPiece: chosen.move.captured,
      moveNumber: mvNum,
      usedIds: this.usedTauntIds,
      lastTauntMoveNumber: this.lastTauntMove,
      lang: chatLang,
      oppThinkSec,
      secsLeft,
      pacingState: this.chatPacing,
      rng: this.rng,
    });

    if (taunt) {
      this.usedTauntIds.add(taunt.id);
      this.lastTauntMove = mvNum;
    }

    const finalDelayFactors = [...timing.delayFactors];
    if (isEarlyShieldActive && !isBookMove) {
      finalDelayFactors.push('Shield20');
    }
    if (isTacticalShieldActive && activeShieldSource) {
      finalDelayFactors.push(`Shield${activeShieldSource}(${activeShieldRemaining})`);
    }
    if (flavorLabelVi) {
      finalDelayFactors.push('Flavor');
    }

    const chosenExploit =
      chosen && opponentWeaknessProfile
        ? computeOpponentExploitBias(opponentWeaknessProfile, [
            ...chosen.motifs.map((m) => `${m.type} ${m.labelVi}`),
            ...(chosen.san.includes('+') ? ['king_safety'] : []),
          ])
        : { bias: 0, matchedMotif: null };
    let milestoneTag = '';
    if (isSaltyPivot && adaptiveW.isPouting) {
      milestoneTag = buildMilestoneTag({ kind: 'GAMBIT_POUT_PIVOT' });
    } else if (chosenExploit.bias >= 0.12 && chosenExploit.matchedMotif) {
      milestoneTag = buildMilestoneTag({ kind: 'EXPLOITED_WEAKNESS', motif: chosenExploit.matchedMotif });
    }

    return {
      candidate: chosen,
      thinkMs: timing.thinkMs,
      rawHumanSec: timing.rawHumanSec,
      pacingTagVi: timing.pacingTagVi,
      delayFactors: finalDelayFactors,
      isBlunderDoubleTake: timing.isBlunderDoubleTake,
      isFastReflex: timing.isFastReflex,
      mouseUrgency: timing.mouseUrgency,
      isBookMove,
      openingLineVi,
      openingCategory,
      isSaltyPivot,
      saltyPivotBark,
      isPredatorMode,
      isManicMode,
      isEarlyShieldActive,
      isTacticalShieldActive,
      tacticalShieldSource: activeShieldSource,
      tacticalShieldMovesRemaining: activeShieldRemaining,
      triggeredShieldSym,
      disrespectLabel,
      altHoverUci,
      entropy,
      taunt,
      emotion: { ...this.emotion },
      exploitBiasApplied: chosenExploit.bias,
      exploitMotif: chosenExploit.matchedMotif,
      milestoneTag,
      flavorLabelVi: flavorLabelVi || undefined,
      flavorReasonVi: flavorReasonVi || undefined,
    };
  }

  public getHumanLikenessAudit(): HumanLikenessAudit {
    if (this.totalBotMoves < 2) {
      return {
        overallScore: 96,
        timingRealism: 95,
        moveNaturalness: 97,
        acplVariance: 95,
        antiDetectionGrade: 'S (Tự nhiên)',
        summaryVi: 'Đang thu thập nhịp đánh — sẵn sàng ngụy trang theo người chơi thực.',
      };
    }

    const times = this.thinkHistorySec;
    const meanT = times.reduce((a, b) => a + b, 0) / times.length;
    const varT = times.reduce((a, b) => a + (b - meanT) ** 2, 0) / times.length;
    const cvT = Math.sqrt(varT) / Math.max(0.1, meanT);
    const timingRealism = Math.round(clamp(72 + Math.min(1, cvT / 0.55) * 26, 58, 99));

    const t1Rate = this.top1Matches / Math.max(1, this.totalBotMoves);
    const distFromIdeal = Math.abs(t1Rate - 0.64);
    const moveNaturalness = Math.round(clamp(98 - distFromIdeal * 55, 65, 99));

    const avgCpLoss = this.cpLossHistory.reduce((a, b) => a + b, 0) / Math.max(1, this.cpLossHistory.length);
    const acplVariance = Math.round(clamp(97 - Math.abs(avgCpLoss - 18) * 0.45, 68, 98));

    const overallScore = Math.round(timingRealism * 0.4 + moveNaturalness * 0.35 + acplVariance * 0.25);
    const antiDetectionGrade =
      overallScore >= 92 ? 'S (Khó phát hiện)' : overallScore >= 84 ? 'A (Rất giống người)' : 'B (Cần tăng biến thiên)';

    const summaryVi =
      overallScore >= 90
        ? `Nhịp suy nghĩ phân tán tự nhiên (CV ${cvT.toFixed(2)}), tỷ lệ trùng Top-1 ở mức ${Math.round(t1Rate * 100)}% — gần như không thể phân biệt với kỳ thủ thật.`
        : `Đang cân bằng lại độ biến thiên thời gian và độ sai số nhẹ trong thế cờ tĩnh.`;

    return {
      overallScore,
      timingRealism,
      moveNaturalness,
      acplVariance,
      antiDetectionGrade,
      summaryVi,
    };
  }
}

export interface SafePremoveResult {
  from: string;
  to: string;
  uci: string;
  reason: 'RecaptureAutoCancel' | 'UltraLowClockSafe' | 'UltraLowClockDefended';
}

/**
 * GM-style Safe Premove filter during low-clock time scramble (<= 10s):
 *  1. RecaptureAutoCancel (<= 10s): Opponent's predicted move captures our piece on square S,
 *     and our reply recaptures on S. If opponent doesn't play it, our own piece stays on S so
 *     Chess.com/Lichess auto-cancels the premove with 0% blunder risk.
 *  2. UltraLowClockSafe (<= 6s): Safe King/Pawn move or defended piece move onto an unattacked square.
 */
export function selectSafePremove(
  fen: string,
  predictedOppUci: string | null | undefined,
  myReplyUci: string | null | undefined,
  secsLeft: number
): SafePremoveResult | null {
  if (secsLeft > 10.0 || !predictedOppUci || !myReplyUci) return null;
  if (predictedOppUci.length < 4 || myReplyUci.length < 4) return null;
  if (myReplyUci.length > 4) return null; // Never premove promotion blindly

  const board = new Chess(fen);
  const them = board.turn();
  const us = them === 'w' ? 'b' : 'w';

  const oppFrom = predictedOppUci.slice(0, 2);
  const oppTo = predictedOppUci.slice(2, 4);
  const oppPromo = predictedOppUci.length > 4 ? predictedOppUci[4] : undefined;

  const oppLegal = board
    .moves({ verbose: true })
    .find((m) => m.from === oppFrom && m.to === oppTo && (!oppPromo || m.promotion === oppPromo));
  if (!oppLegal) return null;

  const victimBefore = board.get(oppTo as Parameters<Chess['get']>[0]);

  const bAfter = new Chess(fen);
  bAfter.move({ from: oppFrom, to: oppTo, promotion: oppPromo });
  if (bAfter.isGameOver()) return null;

  const myFrom = myReplyUci.slice(0, 2);
  const myTo = myReplyUci.slice(2, 4);
  const myLegal = bAfter.moves({ verbose: true }).find((m) => m.from === myFrom && m.to === myTo);
  if (!myLegal) return null;

  // Case 1: Zero-Risk Auto-Cancel Recapture Premove
  if (victimBefore && victimBefore.color === us && myTo === oppTo) {
    return { from: myFrom, to: myTo, uci: `${myFrom}${myTo}`, reason: 'RecaptureAutoCancel' };
  }

  // Case 2: Ultra-Low-Clock Safe Premove (<= 6s)
  if (secsLeft <= 6.0) {
    const mover = board.get(myFrom as Parameters<Chess['get']>[0]);
    if (!mover || mover.color !== us || myFrom === oppTo) return null;
    const sqTarget = myTo as Parameters<Chess['isAttacked']>[0];
    if (board.isAttacked(sqTarget, them) || bAfter.isAttacked(sqTarget, them)) {
      return null;
    }
    if (mover.type === 'k' || mover.type === 'p') {
      return { from: myFrom, to: myTo, uci: `${myFrom}${myTo}`, reason: 'UltraLowClockSafe' };
    }
    if (board.isAttacked(sqTarget, us)) {
      return { from: myFrom, to: myTo, uci: `${myFrom}${myTo}`, reason: 'UltraLowClockDefended' };
    }
  }

  return null;
}

// ==============================================================================
// v4.6: HUMAN THINK CLOCK (Log-Normal + Deterministic PRNG, 100% PY <-> TS Parity)
// ==============================================================================

export const THINK_CLOCK_DEFAULT_REMAINING_MS = 180000;
export const THINK_CLOCK_DEFAULT_INCREMENT_MS = 2000;
export const THINK_CLOCK_SNAP_MIN_MS = 450;
export const THINK_CLOCK_SNAP_MAX_MS = 950;
export const THINK_CLOCK_RECAPTURE_PROB_MIN = 0.82;
export const THINK_CLOCK_RECAPTURE_PLY_MIN = 4;
export const THINK_CLOCK_FIRST_MOVE_MIN_MS = 900;
export const THINK_CLOCK_FIRST_MOVE_MAX_MS = 1700;
export const THINK_CLOCK_OPENING_MIN_MS = 1200;
export const THINK_CLOCK_OPENING_MAX_MS = 3200;
export const THINK_CLOCK_OPENING_PLY_MAX = 16;
export const THINK_CLOCK_NORMAL_MIN_MS = 2500;
export const THINK_CLOCK_NORMAL_MAX_MS = 6500;
export const THINK_CLOCK_DEEP_TANK_MIN_MS = 7000;
export const THINK_CLOCK_DEEP_TANK_MAX_MS = 14000;
export const THINK_CLOCK_NORMAL_CLOCK_MIN_MS = 60000;
export const THINK_CLOCK_DEEP_TANK_ENTROPY_MIN = 0.72;
export const THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP = 35;
export const THINK_CLOCK_DEEP_TANK_MULT_MIN = 2.2;
export const THINK_CLOCK_DEEP_TANK_MULT_MAX = 3.5;
export const THINK_CLOCK_BASE_MIN_MS = 300;
export const THINK_CLOCK_BASE_MAX_MS = 14000;
export const THINK_CLOCK_BASE_DIVISOR = 60.0;
export const THINK_CLOCK_INC_WEIGHT = 0.7;
export const THINK_CLOCK_TIME_SCRAMBLE_MS = 15000;
export const THINK_CLOCK_TIME_SCRAMBLE_CAP_MS = 900;
export const THINK_CLOCK_TIME_SCRAMBLE_FRAC = 0.08;
export const THINK_CLOCK_SAFETY_RESERVE_MS = 1500;
export const THINK_CLOCK_IDLE_CHATTER_MIN_MS = 45000;
export const THINK_CLOCK_DAYDREAM_PROB = 0.15;
export const THINK_CLOCK_DAYDREAM_MIN_MS = 1500;
export const THINK_CLOCK_DAYDREAM_MAX_MS = 2800;
export const THINK_CLOCK_YANDERE_MULT = 0.65;
export const THINK_CLOCK_TRICKSTER_TRAP_MULT = 0.75;
export const THINK_CLOCK_COLD_PRODIGY_MULT = 1.15;
export const THINK_CLOCK_COLD_PRODIGY_SIGMA = 0.14;
export const THINK_CLOCK_DEFAULT_SIGMA = 0.28;
export const THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN = 8.0;
export const THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX = 18.0;
export const THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX = 0.35;

export const WEAKNESS_MOTIFS = [
  'HUNG_PIECE',
  'MISSED_FORK_OR_PIN',
  'BACK_RANK_WEAKNESS',
  'GREEDY_PAWN_GRAB',
  'KING_SAFETY_COLLAPSE',
  'TIME_SCRAMBLE_BLUNDER',
] as const;

export type WeaknessMotifTag = (typeof WEAKNESS_MOTIFS)[number];

export const WEAKNESS_EVAL_DROP_MIN_CP = 180;
export const WEAKNESS_EVAL_BEFORE_MIN_CP = -250;
export const WEAKNESS_EVAL_BEFORE_MAX_CP = 400;
export const WEAKNESS_PUZZLES_MAX_LRU = 120;
export const EBBINGHAUS_STAGES_DAYS = [1, 3, 7, 14] as const;

export type ThinkClockMode = 'SNAP_MOVE' | 'LOG_NORMAL' | 'CRITICAL_DEEP_TANK' | 'TIME_SCRAMBLE';

export interface HumanThinkClockInput {
  fen: string;
  ply: number;
  remainingMs?: number | null;
  incrementMs?: number | null;
  untimed?: boolean;
  legalMoveCount?: number;
  inGambitBook?: boolean;
  isObviousRecapture?: boolean;
  top1Prob?: number;
  maiaProbsTop5?: number[];
  multiPvEvalsCp?: number[];
  evalGapCp?: number | null;
  phase?: 'opening' | 'middlegame' | 'endgame';
  facet?: 'TRICKSTER' | 'YANDERE_BERSERK' | 'COLD_PRODIGY' | 'SLEEPY_DEREDERE';
  tilt?: number;
  fatigue?: number;
  isTrapSacrifice?: boolean;
  isQuietPosition?: boolean;
}

export interface HumanThinkClockResult {
  thinkTimeMs: number;
  baseMs: number;
  mode: ThinkClockMode;
  entropy: number;
  seedUint32: number;
  zNormal: number;
  soulMult: number;
  daydreamAddedMs: number;
  triggerIdleChatter: boolean;
  timeScramble: boolean;
  accuracyPenaltyPct: number;
  maiaTempBump: number;
}

export function normalizeFenForSeed(fen: string): string {
  const parts = String(fen || '').trim().split(/\s+/).filter(Boolean);
  return parts.length >= 4 ? parts.slice(0, 4).join(' ') : parts.join(' ');
}

export function computeClockBucket(remainingMs: number): number {
  return Math.floor(Math.max(0, Number(remainingMs) || 0) / 1000);
}

/**
 * FNV-1a 32-bit hash over UTF-8 bytes of `${normFen}|${ply}|${clockBucket}`.
 * Identical bit-for-bit output to Python `hash_seed_uint32`.
 */
export function hashSeedUint32(fen: string, ply: number, remainingMs: number): number {
  const raw = `${normalizeFenForSeed(fen)}|${Math.trunc(Number(ply) || 0)}|${computeClockBucket(remainingMs)}`;
  let h = 2166136261 >>> 0;
  for (let i = 0; i < raw.length; i++) {
    const code = raw.charCodeAt(i);
    if (code < 0x80) {
      h ^= code;
      h = Math.imul(h, 16777619) >>> 0;
    } else {
      const encoded = new TextEncoder().encode(raw[i]);
      for (let j = 0; j < encoded.length; j++) {
        h ^= encoded[j];
        h = Math.imul(h, 16777619) >>> 0;
      }
    }
  }
  return h >>> 0;
}

export function mulberry32(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = Math.imul(a ^ (a >>> 15), a | 1) >>> 0;
    t = ((t + Math.imul(t ^ (t >>> 7), t | 61)) ^ t) >>> 0;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296.0;
  };
}

export function boxMullerNormal(u1: number, u2: number): number {
  const safeU1 = Math.max(1e-12, Math.min(1.0, Number(u1) || 0));
  const safeU2 = Math.max(0.0, Math.min(1.0, Number(u2) || 0));
  return Math.sqrt(-2.0 * Math.log(safeU1)) * Math.cos(2.0 * Math.PI * safeU2);
}

export function computeNormalizedEntropy(
  maiaProbsTop5?: number[],
  multiPvEvalsCp?: number[]
): number {
  let probs: number[] = [];
  if (Array.isArray(maiaProbsTop5)) {
    probs = maiaProbsTop5
      .map((p) => Number(p))
      .filter((p) => Number.isFinite(p) && p > 0)
      .sort((a, b) => b - a)
      .slice(0, 5);
  }
  if (probs.length === 0 && Array.isArray(multiPvEvalsCp)) {
    const evals = multiPvEvalsCp
      .map((v) => Number(v))
      .filter((v) => Number.isFinite(v))
      .sort((a, b) => b - a)
      .slice(0, 5);
    if (evals.length > 0) {
      const mx = evals[0];
      probs = evals.map((cp) => Math.exp(Math.max(-30.0, (cp - mx) / 60.0)));
    }
  }
  if (probs.length === 0) return 0.5;
  if (probs.length === 1) return 0.0;
  const sum = probs.reduce((acc, p) => acc + p, 0);
  if (sum <= 0) return 0.0;
  const norm = probs.map((p) => p / sum);
  let h = 0.0;
  for (const p of norm) {
    if (p > 1e-12) h -= p * Math.log(p);
  }
  return clamp(h / Math.log(norm.length), 0.0, 1.0);
}

export function computeHumanThinkClockV46(input: HumanThinkClockInput): HumanThinkClockResult {
  const isUntimed =
    Boolean(input.untimed) ||
    input.remainingMs === undefined ||
    input.remainingMs === null ||
    !Number.isFinite(Number(input.remainingMs));
  const remainingMs = isUntimed
    ? THINK_CLOCK_DEFAULT_REMAINING_MS
    : Math.max(0, Number(input.remainingMs));
  const incrementMs =
    isUntimed ||
    input.incrementMs === undefined ||
    input.incrementMs === null ||
    !Number.isFinite(Number(input.incrementMs))
      ? isUntimed
        ? THINK_CLOCK_DEFAULT_INCREMENT_MS
        : 0
      : Math.max(0, Number(input.incrementMs));
  const ply = Math.max(0, Math.trunc(Number(input.ply) || 0));
  const legalMoveCount = input.legalMoveCount !== undefined ? Math.max(1, Math.trunc(input.legalMoveCount)) : 20;
  const inGambitBook = Boolean(input.inGambitBook);
  const isObviousRecapture = Boolean(input.isObviousRecapture);
  const top1Prob = Number(input.top1Prob) || 0;
  const phase = input.phase || 'middlegame';
  const facet = input.facet || 'TRICKSTER';
  const tilt = Number(input.tilt) || 0;
  const fatigue = Number(input.fatigue) || 0;
  const isTrapSacrifice = Boolean(input.isTrapSacrifice);
  const isQuietPosition = Boolean(input.isQuietPosition);

  const seedUint32 = hashSeedUint32(input.fen, ply, remainingMs);
  const rng = mulberry32(seedUint32);
  const zNormal = boxMullerNormal(rng(), rng());
  const uSnap = rng();
  const uTank = rng();
  const uDaydream = rng();
  const uDaydreamAmt = rng();

  const baseMs = clamp(
    remainingMs / THINK_CLOCK_BASE_DIVISOR + THINK_CLOCK_INC_WEIGHT * incrementMs,
    THINK_CLOCK_BASE_MIN_MS,
    THINK_CLOCK_BASE_MAX_MS
  );
  const timeScramble = remainingMs < THINK_CLOCK_TIME_SCRAMBLE_MS;
  let accuracyPenaltyPct = 0.0;
  let maiaTempBump = 0.0;
  if (timeScramble) {
    const urgency = clamp(
      (THINK_CLOCK_TIME_SCRAMBLE_MS - remainingMs) / THINK_CLOCK_TIME_SCRAMBLE_MS,
      0.0,
      1.0
    );
    accuracyPenaltyPct =
      Math.round(
        (THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN +
          urgency * (THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MAX - THINK_CLOCK_SCRAMBLE_ACC_PENALTY_MIN)) *
          100
      ) / 100;
    maiaTempBump = Math.round((0.10 + urgency * (THINK_CLOCK_SCRAMBLE_TEMP_BUMP_MAX - 0.10)) * 1000) / 1000;
  }

  const entropy = computeNormalizedEntropy(input.maiaProbsTop5, input.multiPvEvalsCp);
  let gapCp = 999.0;
  if (input.evalGapCp !== null && input.evalGapCp !== undefined && Number.isFinite(input.evalGapCp)) {
    gapCp = Math.abs(Number(input.evalGapCp));
  } else if (Array.isArray(input.multiPvEvalsCp) && input.multiPvEvalsCp.length >= 2) {
    const sorted = [...input.multiPvEvalsCp].sort((a, b) => b - a);
    gapCp = Math.abs(sorted[0] - sorted[1]);
  }

  const isSnap =
    legalMoveCount === 1 ||
    (isObviousRecapture &&
      ply >= THINK_CLOCK_RECAPTURE_PLY_MIN &&
      top1Prob >= THINK_CLOCK_RECAPTURE_PROB_MIN);
  const isFirstMove = !isSnap && ply <= 1;
  const isOpeningBookMove =
    !isSnap &&
    !isFirstMove &&
    ply <= THINK_CLOCK_OPENING_PLY_MAX &&
    (inGambitBook || phase === 'opening');
  const isDeepTank =
    !isSnap &&
    !isFirstMove &&
    !isOpeningBookMove &&
    phase === 'middlegame' &&
    entropy > THINK_CLOCK_DEEP_TANK_ENTROPY_MIN &&
    gapCp <= THINK_CLOCK_DEEP_TANK_EVAL_GAP_MAX_CP;

  let mode: ThinkClockMode = 'LOG_NORMAL';
  let tierMs = baseMs;
  if (isSnap) {
    mode = 'SNAP_MOVE';
    tierMs = THINK_CLOCK_SNAP_MIN_MS + uSnap * (THINK_CLOCK_SNAP_MAX_MS - THINK_CLOCK_SNAP_MIN_MS);
  } else if (isFirstMove) {
    mode = 'LOG_NORMAL';
    tierMs =
      THINK_CLOCK_FIRST_MOVE_MIN_MS +
      uSnap * (THINK_CLOCK_FIRST_MOVE_MAX_MS - THINK_CLOCK_FIRST_MOVE_MIN_MS);
  } else if (isOpeningBookMove) {
    mode = 'LOG_NORMAL';
    tierMs =
      THINK_CLOCK_OPENING_MIN_MS +
      uSnap * (THINK_CLOCK_OPENING_MAX_MS - THINK_CLOCK_OPENING_MIN_MS);
  } else {
    const sigma = facet === 'COLD_PRODIGY' ? THINK_CLOCK_COLD_PRODIGY_SIGMA : THINK_CLOCK_DEFAULT_SIGMA;
    if (isDeepTank) {
      mode = 'CRITICAL_DEEP_TANK';
      const tankMult =
        THINK_CLOCK_DEEP_TANK_MULT_MIN +
        uTank * (THINK_CLOCK_DEEP_TANK_MULT_MAX - THINK_CLOCK_DEEP_TANK_MULT_MIN);
      const jitter = clamp(Math.exp(zNormal * (sigma * 0.45)), 0.85, 1.2);
      tierMs = baseMs * tankMult * jitter;
      if (remainingMs > THINK_CLOCK_NORMAL_CLOCK_MIN_MS) {
        tierMs = clamp(tierMs, THINK_CLOCK_DEEP_TANK_MIN_MS, THINK_CLOCK_DEEP_TANK_MAX_MS);
      }
    } else {
      const logNormMult = clamp(Math.exp(zNormal * sigma), 0.55, 1.95);
      tierMs = baseMs * logNormMult;
      if (remainingMs > THINK_CLOCK_NORMAL_CLOCK_MIN_MS) {
        tierMs = clamp(tierMs, THINK_CLOCK_NORMAL_MIN_MS, THINK_CLOCK_NORMAL_MAX_MS);
      }
    }
  }

  let soulMult = 1.0;
  let daydreamAddedMs = 0;
  let triggerIdleChatter = false;
  if (!isSnap && !isFirstMove && !isOpeningBookMove) {
    if (facet === 'YANDERE_BERSERK' || tilt >= 7.0) {
      soulMult = THINK_CLOCK_YANDERE_MULT;
    } else if (facet === 'TRICKSTER' && isTrapSacrifice) {
      soulMult = THINK_CLOCK_TRICKSTER_TRAP_MULT;
    } else if (facet === 'COLD_PRODIGY') {
      soulMult = THINK_CLOCK_COLD_PRODIGY_MULT;
    } else if (facet === 'SLEEPY_DEREDERE' || fatigue >= 6.0) {
      if (isQuietPosition && uDaydream < THINK_CLOCK_DAYDREAM_PROB) {
        daydreamAddedMs = Math.round(
          THINK_CLOCK_DAYDREAM_MIN_MS +
            uDaydreamAmt * (THINK_CLOCK_DAYDREAM_MAX_MS - THINK_CLOCK_DAYDREAM_MIN_MS)
        );
        if (remainingMs > THINK_CLOCK_IDLE_CHATTER_MIN_MS) {
          triggerIdleChatter = true;
        }
      }
    }
  }

  let ms = tierMs * soulMult + daydreamAddedMs;

  if (remainingMs > THINK_CLOCK_NORMAL_CLOCK_MIN_MS && isDeepTank) {
    ms = clamp(ms, THINK_CLOCK_DEEP_TANK_MIN_MS, THINK_CLOCK_DEEP_TANK_MAX_MS);
  }

  if (timeScramble) {
    const scrambleCap = Math.min(
      THINK_CLOCK_TIME_SCRAMBLE_CAP_MS,
      remainingMs * THINK_CLOCK_TIME_SCRAMBLE_FRAC
    );
    ms = Math.min(ms, scrambleCap);
    mode = 'TIME_SCRAMBLE';
  }

  if (ply <= 1) {
    ms = Math.min(ms, THINK_CLOCK_FIRST_MOVE_MAX_MS);
  }

  if (remainingMs > THINK_CLOCK_SAFETY_RESERVE_MS) {
    ms = Math.min(ms, remainingMs - THINK_CLOCK_SAFETY_RESERVE_MS);
  } else {
    ms = Math.min(ms, remainingMs * THINK_CLOCK_TIME_SCRAMBLE_FRAC);
  }

  const thinkTimeMs = Math.max(0, Math.round(ms));

  return {
    thinkTimeMs,
    baseMs: Math.round(baseMs),
    mode,
    entropy,
    seedUint32,
    zNormal,
    soulMult,
    daydreamAddedMs,
    triggerIdleChatter,
    timeScramble,
    accuracyPenaltyPct,
    maiaTempBump,
  };
}

/**
 * Weakness Exploit Bias v4.6:
 * Among Top-3 Maia candidates within <= 35cp SF gap, boost branches matching opponent's top weakness motif_tag.
 */
export function computeWeaknessExploitBiasV46(
  weaknessProfile: Partial<Record<string, number>> | null | undefined,
  candidateMotifTags: string[],
  evalGapCp: number
): { bonus: number; matchedMotif: string } {
  if (!weaknessProfile || candidateMotifTags.length === 0 || Math.abs(evalGapCp) > 35) {
    return { bonus: 0, matchedMotif: '' };
  }
  let topMotif = '';
  let topCount = 0;
  let total = 0;
  for (const m of WEAKNESS_MOTIFS) {
    const c = Math.max(0, Number(weaknessProfile[m]) || 0);
    total += c;
    if (c > topCount) {
      topCount = c;
      topMotif = m;
    }
  }
  if (total <= 0) return { bonus: 0, matchedMotif: '' };

  let bestBonus = 0;
  let bestMotif = '';
  for (const raw of candidateMotifTags) {
    const key = String(raw || '').trim().toUpperCase();
    const count = Math.max(0, Number(weaknessProfile[key]) || 0);
    if (count <= 0) continue;
    const isTop = key === topMotif;
    const share = count / Math.max(3, total);
    const val = clamp((isTop ? 0.14 : 0.08) + share * 0.14, 0, 0.28);
    if (val > bestBonus) {
      bestBonus = val;
      bestMotif = key;
    }
  }
  return { bonus: Number(bestBonus.toFixed(3)), matchedMotif: bestMotif };
}


