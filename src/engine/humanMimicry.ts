import { Chess } from 'chess.js';
import {
  EngineCandidate,
  MoveClassification,
  PositionAnalysis,
  clamp,
  scorePositionalPrior,
} from './chessCore';
import {
  ChatLanguage,
  HumanChatPacingState,
  HumiliationLevel,
  HumiliationTaunt,
  createHumanChatPacingState,
  generateHumiliationTaunt,
  scoreHumiliationMove,
} from './humiliationEngine';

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
  isPredatorMode: boolean;
  disrespectLabel: string | null;
  altHoverUci: string | null;
  entropy: number;
  taunt: HumiliationTaunt | null;
  emotion: EmotionState;
}

export interface HumanLikenessAudit {
  overallScore: number; // 0..100
  timingRealism: number;
  moveNaturalness: number;
  acplVariance: number;
  antiDetectionGrade: string;
  summaryVi: string;
}

// Curated Human Opening Book (FEN board + side -> weighted UCI choices)
const HUMAN_OPENING_BOOK: Record<string, [string, number][]> = {
  'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w': [['e2e4', 0.52], ['d2d4', 0.34], ['c2c4', 0.14]],
  'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b': [['c7c5', 0.42], ['e7e5', 0.34], ['d7d5', 0.24]],
  'rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w': [['b1c3', 0.48], ['g1f3', 0.36], ['f1c4', 0.16]],
  'rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b': [['b8c6', 0.58], ['g8f6', 0.30], ['d7d6', 0.12]],
  'rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w': [['g1f3', 0.46], ['b1c3', 0.38], ['c2c3', 0.16]],
  'rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b': [['d7d6', 0.42], ['b8c6', 0.36], ['g7g6', 0.22]],
  'rnbqkbnr/pppppppp/8/8/3P4/8/PPP1PPPP/RNBQKBNR b': [['g8f6', 0.56], ['d7d5', 0.32], ['f7f5', 0.12]],
  'rnbqkb1r/pppppppp/5n2/8/2PP4/8/PP2PPPP/RNBQKBNR b': [['e7e5', 0.38], ['g7g6', 0.36], ['e7e6', 0.26]],
  'rnbqkbnr/ppp1pppp/8/3p4/3P4/8/PPP1PPPP/RNBQKBNR w': [['c2c4', 0.48], ['b1c3', 0.34], ['c1f4', 0.18]],
  'rnbqkbnr/ppp1pppp/8/3p4/4P3/8/PPPP1PPP/RNBQKBNR w': [['e4d5', 0.88], ['b1c3', 0.12]],
  'rnbqkbnr/ppp1pppp/8/3P4/8/8/PPPP1PPP/RNBQKBNR b': [['g8f6', 0.72], ['d8d5', 0.28]],
};

export const PERSONA_ARCHETYPES = [
  {
    id: 'shark',
    name: 'Hải Đăng',
    handle: 'hdang_blitz99',
    archetypeVi: 'Sát thủ đánh chớp',
    baseSpeed: 0.84,
    baseTemp: 0.04,
    attackBias: 0.18,
    solidBias: -0.04,
    crueltyBias: 1.25,
  },
  {
    id: 'fox',
    name: 'Minh Triết',
    handle: 'triet_trap',
    archetypeVi: 'Cáo già bẫy rập',
    baseSpeed: 1.02,
    baseTemp: -0.02,
    attackBias: 0.14,
    solidBias: 0.06,
    crueltyBias: 1.15,
  },
  {
    id: 'iron',
    name: 'Quốc Khánh',
    handle: 'khanh_endgame',
    archetypeVi: 'Cao thủ siết cổ',
    baseSpeed: 1.12,
    baseTemp: -0.06,
    attackBias: 0.02,
    solidBias: 0.16,
    crueltyBias: 0.95,
  },
  {
    id: 'street',
    name: 'Tuấn Kiệt',
    handle: 'kiet_vienna',
    archetypeVi: 'Tay cờ đường phố',
    baseSpeed: 0.9,
    baseTemp: 0.06,
    attackBias: 0.2,
    solidBias: -0.08,
    crueltyBias: 1.35,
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
    tempOffset: clamp(arch.baseTemp + gaussRand(rng) * 0.03, -0.1, 0.12),
    attackBias: clamp(arch.attackBias + gaussRand(rng) * 0.03, -0.1, 0.25),
    solidBias: clamp(arch.solidBias + gaussRand(rng) * 0.03, -0.1, 0.22),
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
      this.emotion.moodLabelVi = 'Phát hiện con mồi (Săn sai lầm)';
    } else if (this.emotion.smugness >= 70) {
      this.emotion.moodLabelVi = 'Hưng phấn áp đảo';
    } else if (this.emotion.tilt >= 45) {
      this.emotion.moodLabelVi = 'Cay cú tìm đòn phản công';
    } else if (this.emotion.fatigue >= 55) {
      this.emotion.moodLabelVi = 'Bắt đầu thấm mệt';
    } else {
      this.emotion.moodLabelVi = 'Tính toán điềm tĩnh';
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
    } else if (isEarlyOpening || (isBook && mvNum <= 6)) {
      const opMean = (mvNum <= 2 ? 0.36 : 0.46) * p.speedFactor;
      rawSec = this.sampleExGauss(opMean);
      pacingTagVi = mvNum <= 2 ? 'Mở đầu quen tay' : 'Khai cuộc mượt';
      isFastReflex = true;
      mouseUrgency = mvNum <= 2 ? 1.56 : 1.44;
      factors.push('FastOpening');
    } else if ((isRecapture && top1Prob >= 0.62) || isEarlyCastle || isClearObvious) {
      const obMean = (isRecapture ? 0.4 : 0.46) * p.speedFactor * clamp(tcScale ** 0.45, 0.55, 1.05);
      rawSec = this.sampleExGauss(obMean);
      pacingTagVi = isRecapture ? 'Phản xạ ăn lại' : isEarlyCastle ? 'Nhập thành nhanh' : 'Nước hiển nhiên';
      isFastReflex = true;
      mouseUrgency = isRecapture ? 1.54 : 1.42;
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

    // Web interactive delay stays snappy (210ms on fast reflexes up to 2850ms on deep tanks)
    const minInteractive = isFastReflex ? 210 : 380;
    const interactiveMs = Math.round(clamp(bounded * 1000 * fastDemoScale, minInteractive, 2850));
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
  }): CognitiveDecision | null {
    const {
      chess,
      analysis,
      intensity,
      oppLastClassification,
      secsLeft,
      totalSecs,
      oppThinkSec,
      chatLang = 'vi',
      fastDemoScale = 0.52,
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

    // 1. Opening Book Check (natural repertoire)
    const fenParts = chess.fen().split(' ');
    const bookKey = `${fenParts[0]} ${fenParts[1]}`;
    const bookOpts = HUMAN_OPENING_BOOK[bookKey];
    let chosen: EngineCandidate | null = null;
    let isBookMove = false;
    let isPredatorMode = false;
    let disrespectLabel: string | null = null;

    if (bookOpts && mvNum <= 6 && !chess.inCheck() && !oppBlundered) {
      const validBook = bookOpts
        .map(([uci, w]) => ({ cand: cands.find((c) => c.uci === uci), w }))
        .filter((x): x is { cand: EngineCandidate; w: number } => Boolean(x.cand) && best.myEval - x.cand!.myEval <= 0.35);

      if (validBook.length > 0) {
        const totalW = validBook.reduce((s, x) => s + x.w, 0);
        let r = this.rng() * totalW;
        for (const item of validBook) {
          r -= item.w;
          if (r <= 0) {
            chosen = item.cand;
            isBookMove = true;
            break;
          }
        }
        if (!chosen) {
          chosen = validBook[0].cand;
          isBookMove = true;
        }
      }
    }

    // 2. Hybrid Human Policy + Humiliate Predator Scoring + Anti-Engine Signature Protection
    const eloNorm = clamp((this.persona.elo - 1100) / 1400, 0.05, 1.0);
    const calmInaccuracyBudget = oppBlundered
      ? 0.22
      : clamp(0.65 - eloNorm * 0.42 + (this.emotion.fatigue / 100) * 0.14, 0.14, 0.65);

    const logits: number[] = [];
    const predEvals = cands.map((c) =>
      scoreHumiliationMove({
        chess,
        candidate: c,
        bestCandidate: best,
        intensity,
        oppLastClassification,
        oppHungPieceValue: oppHungVal,
      })
    );

    const temp = clamp(
      (oppBlundered ? 0.36 : 0.72 - eloNorm * 0.22) + this.persona.tempOffset,
      0.26,
      1.15
    );

    for (let i = 0; i < cands.length; i++) {
      const c = cands[i];
      const pred = predEvals[i];
      const cpLoss = Math.max(0, best.myEval - c.myEval);
      const posPrior = scorePositionalPrior(chess, c.move, analysis.phase);

      let logit = posPrior * 1.15 - cpLoss * (oppBlundered ? 5.2 : 2.1 + eloNorm * 2.4);

      if (c.myMate !== null && c.myMate > 0) logit += 7.0 / Math.max(1, c.myMate);
      if (c.myMate !== null && c.myMate < 0) logit -= 8.0;
      if (c.leavesHanging && cpLoss > 0.25) logit -= 2.8;
      if (cpLoss > calmInaccuracyBudget && i > 0) logit -= 3.5;

      logit += pred.crueltyScore * this.persona.crueltyBias;

      if (c.move.captured || c.san.includes('+')) logit += this.persona.attackBias;
      if (c.move.flags.includes('k') || c.move.flags.includes('q')) logit += this.persona.solidBias;

      logits.push(logit);
    }

    // Softmax distribution & Shannon entropy
    const maxLogit = Math.max(...logits);
    const exps = logits.map((l) => Math.exp(clamp((l - maxLogit) / temp, -25, 0)));
    const sumExp = exps.reduce((a, b) => a + b, 0) || 1;
    const probs = exps.map((e) => e / sumExp);
    const entropy = -probs.reduce((acc, pr) => acc + pr * Math.log(Math.max(1e-7, pr)), 0);
    const top1Prob = Math.max(...probs);

    if (!chosen) {
      const tooRoboticStreak =
        !oppBlundered &&
        this.totalBotMoves >= 5 &&
        this.top1Matches / this.totalBotMoves > 0.82 &&
        cands.length >= 2 &&
        best.myEval - cands[1].myEval <= calmInaccuracyBudget &&
        !cands[1].leavesHanging &&
        best.myMate === null;

      if (tooRoboticStreak && this.rng() < 0.55) {
        chosen = cands[1];
      } else {
        const order = probs.map((pr, idx) => ({ pr, idx })).sort((a, b) => b.pr - a.pr);
        const nuc: { pr: number; idx: number }[] = [];
        let cum = 0;
        for (const item of order) {
          if (nuc.length > 0 && item.pr < 0.03) break;
          nuc.push(item);
          cum += item.pr;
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

    const chosenIdx = cands.indexOf(chosen);
    const chosenPred = chosenIdx >= 0 ? predEvals[chosenIdx] : predEvals[0];
    isPredatorMode = chosenPred.predatorActive;
    disrespectLabel = chosenPred.disrespectLabel;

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

    return {
      candidate: chosen,
      thinkMs: timing.thinkMs,
      rawHumanSec: timing.rawHumanSec,
      pacingTagVi: timing.pacingTagVi,
      delayFactors: timing.delayFactors,
      isBlunderDoubleTake: timing.isBlunderDoubleTake,
      isFastReflex: timing.isFastReflex,
      mouseUrgency: timing.mouseUrgency,
      isBookMove,
      isPredatorMode,
      disrespectLabel,
      altHoverUci,
      entropy,
      taunt,
      emotion: { ...this.emotion },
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

