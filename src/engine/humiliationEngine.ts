import { Chess, PieceSymbol } from 'chess.js';
import {
  EngineCandidate,
  MoveClassification,
  PIECE_NAMES_VI,
  PIECE_VALUES,
  clamp,
} from './chessCore';
import {
  SHIRO_FOLLOWUP_EN,
  SHIRO_FOLLOWUP_VI,
  SHIRO_MICRO_BANK_EN,
  SHIRO_MICRO_BANK_VI,
  SHIRO_QUICK_EN,
  SHIRO_QUICK_VI,
  SHIRO_TAUNT_BANK_EN,
  SHIRO_TAUNT_BANK_VI,
} from './shiroTauntBanks';

export type HumiliationLevel = 'subtle' | 'ruthless' | 'humiliate';
export type ChatLanguage = 'en' | 'vi' | 'mix';

export type TauntTrigger =
  | 'BLUNDER_HANG_QUEEN'
  | 'BLUNDER_HANG_PIECE'
  | 'BLUNDER_GENERAL'
  | 'OPP_SLOW_BLUNDER'
  | 'MISTAKE'
  | 'MISSED_MATE'
  | 'FORK_PUNISH'
  | 'PIN_PUNISH'
  | 'UNDERPROMOTE_FLEX'
  | 'KING_HUNT'
  | 'CRUSHING_LEAD'
  | 'CHECKMATE_WIN'
  | 'BOT_INACCURACY_EXCUSE'
  | 'OPENING_ROAST'
  | 'OPENING_GL';

export interface HumanChatPacingState {
  midgameSent: number;
  midgameBudget: number;
  lastTauntMove: number;
  lastTauntMs: number;
  nextMinMoveGap: number;
  nextMinSecGap: number;
  didOpeningGl: boolean;
  didEndgameGg: boolean;
}

export interface HumiliationTaunt {
  id: string;
  trigger: TauntTrigger;
  text: string;
  typingDelayMs: number;
  crueltyDelta: number;
  severity: 'smirk' | 'bite' | 'brutal';
  lang: 'en' | 'vi';
  wpm: number;
  followupText?: string;
  followupDelayMs?: number;
}

export interface TypingStep {
  textSoFar: string;
  delayMs: number;
  isTypo: boolean;
  isBackspace: boolean;
}

export interface PredatorEval {
  predatorActive: boolean;
  manicActive: boolean;
  crueltyScore: number;
  chaosScore: number;
  disrespectLabel: string | null;
  isDisrespectUnderpromotion: boolean;
}

const QWERTY_NEIGHBORS: Record<string, string> = {
  a: 'sqwz', b: 'vghn', c: 'xdfv', d: 'serfcx', e: 'wsdr',
  f: 'drtgvc', g: 'ftyhbv', h: 'gyujnb', i: 'ujko', j: 'huikmn',
  k: 'jiolm', l: 'kop', m: 'njk', n: 'bhjm', o: 'iklp',
  p: 'ol', q: 'wa', r: 'edft', s: 'awedxz', t: 'rfgy',
  u: 'yhji', v: 'cfgb', w: 'qase', x: 'zsdc', y: 'tghu', z: 'asx',
};

const FAST_DIGRAPHS = new Set([
  'th', 'he', 'in', 'er', 'an', 're', 'on', 'at', 'en', 'nd',
  'ti', 'es', 'or', 'te', 'of', 'ed', 'is', 'it', 'al', 'ar',
  'ng', 'ch', 'tr', 'nh', 'kh', 'ph', 'gh', 'oo', 'ee', 'll',
]);

/**
 * Shared sound-sacrifice predicate used by both scoreHumiliationMove and humanMimicry
 * to eliminate duplicated sacrifice/shield logic.
 */
export function isCandidateSoundSac(
  candidate: EngineCandidate,
  bestEval: number,
  anyShieldActive: boolean,
  strictQueenCap = false
): boolean {
  if (!candidate.leavesHanging) return false;
  if (!candidate.motifs.some((m) => m.type === 'SACRIFICE')) return false;
  if (candidate.myMate !== null && candidate.myMate > 0) return true;
  if (candidate.myEval < 0.0) return false;
  const victimVal = candidate.move.captured ? PIECE_VALUES[candidate.move.captured] : 0;
  const isQueenSac = strictQueenCap && candidate.move.piece === 'q' && victimVal < 500;
  const sacMaxLoss = bestEval >= 2.5 ? 0.05 : isQueenSac ? 0.08 : anyShieldActive ? 0.10 : 0.18;
  return Math.max(0, bestEval - candidate.myEval) <= sacMaxLoss;
}

/**
 * Shared precision-shield CP loss ceiling used by both scoring and candidate pool filtering.
 */
export function getShieldMaxCpLoss(params: {
  tacticalShieldActive: boolean;
  earlyShieldActive: boolean;
  crushing: boolean;
  hasSoundSac: boolean;
  oppBlundered: boolean;
}): number {
  const { tacticalShieldActive, earlyShieldActive, crushing, hasSoundSac, oppBlundered } = params;
  if (tacticalShieldActive) {
    return crushing ? 0.18 : hasSoundSac ? 0.10 : oppBlundered ? 0.12 : 0.15;
  }
  if (earlyShieldActive) {
    return crushing ? 0.30 : hasSoundSac ? 0.10 : oppBlundered ? 0.18 : 0.24;
  }
  return crushing ? 0.55 : hasSoundSac ? 0.18 : oppBlundered ? 0.24 : 0.65;
}

/**
 * Generates a realistic human typing animation plan with variable WPM,
 * digraph cadence, word pauses, and occasional adjacent-key typo + Backspace correction.
 */
export function buildHumanTypingPlan(
  text: string,
  wpm = 72,
  rng: () => number = Math.random
): TypingStep[] {
  if (!text) return [];
  const baseMs = clamp(60000 / Math.max(38, wpm * 5.0), 42, 130);
  const steps: TypingStep[] = [];
  let buf = '';
  let typoBudget = text.length >= 10 && rng() < 0.35 ? 1 : 0;

  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    const prev = i > 0 ? text[i - 1] : '';
    const lower = ch.toLowerCase();

    if (
      typoBudget > 0 &&
      i >= 2 &&
      i < text.length - 2 &&
      QWERTY_NEIGHBORS[lower] &&
      rng() < 0.14
    ) {
      typoBudget--;
      const neighbors = QWERTY_NEIGHBORS[lower];
      const wrong = neighbors[Math.floor(rng() * neighbors.length)];
      const wrongChar = ch === ch.toUpperCase() && ch !== lower ? wrong.toUpperCase() : wrong;
      buf += wrongChar;
      steps.push({
        textSoFar: buf,
        delayMs: Math.round(baseMs * (0.85 + rng() * 0.45)),
        isTypo: true,
        isBackspace: false,
      });
      buf = buf.slice(0, -1);
      steps.push({
        textSoFar: buf,
        delayMs: Math.round(145 + rng() * 125),
        isTypo: false,
        isBackspace: true,
      });
    }

    buf += ch;
    const dg = (prev + ch).toLowerCase();
    let mult = 0.72 + rng() * 0.56;
    if (FAST_DIGRAPHS.has(dg)) mult *= 0.74;
    if (ch === ' ') mult *= 1.32;
    else if ('.!?,'.includes(ch)) mult *= 1.55;
    if (rng() < 0.05) mult += 0.9;

    steps.push({
      textSoFar: buf,
      delayMs: Math.round(clamp(baseMs * mult, 28, 280)),
      isTypo: false,
      isBackspace: false,
    });
  }

  return steps;
}

export function generateQuickTaunt(
  level: HumiliationLevel,
  lang: ChatLanguage = 'en',
  rng: () => number = Math.random
): HumiliationTaunt {
  const chosenLang: 'en' | 'vi' = lang === 'mix' ? (rng() < 0.65 ? 'en' : 'vi') : lang;
  const bank = chosenLang === 'vi' ? SHIRO_QUICK_VI : SHIRO_QUICK_EN;
  const pool = bank[level];
  const text = pool[Math.floor(rng() * pool.length)];
  const wpm = Math.round(64 + rng() * 28);
  const typingDelayMs = clamp(Math.round(350 + (text.length / (wpm * 5)) * 60000), 650, 2600);
  return {
    id: `QUICK_${chosenLang}_${Date.now()}_${Math.floor(rng() * 1000)}`,
    trigger: 'CRUSHING_LEAD',
    text,
    typingDelayMs,
    crueltyDelta: 6,
    severity: level === 'humiliate' ? 'brutal' : level === 'ruthless' ? 'bite' : 'smirk',
    lang: chosenLang,
    wpm,
  };
}

function findEnemyKingCoords(chess: Chess, enemy: 'w' | 'b'): [number, number] | null {
  const board = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.type === 'k' && cell.color === enemy) {
        return [c, 7 - r];
      }
    }
  }
  return null;
}

/**
 * Evaluates tactical aggression & predator punishment with strict anti-blunder
 * and Precision Shield guardrails (shared helper with humanMimicry.ts).
 */
export function scoreHumiliationMove(params: {
  chess: Chess;
  candidate: EngineCandidate;
  bestCandidate: EngineCandidate;
  intensity: HumiliationLevel;
  oppLastClassification: MoveClassification | null;
  oppHungPieceValue: number;
  tacticalShieldActive?: boolean;
}): PredatorEval {
  const {
    chess,
    candidate,
    bestCandidate,
    intensity,
    oppLastClassification,
    oppHungPieceValue,
    tacticalShieldActive = false,
  } = params;

  const oppBlundered =
    (oppLastClassification &&
      (oppLastClassification.sym === '??' ||
        oppLastClassification.sym === '?' ||
        oppLastClassification.sym === '✖' ||
        oppLastClassification.epLoss >= 0.085)) ||
    oppHungPieceValue >= 300;

  const crushing = bestCandidate.myEval >= 3.2 || (bestCandidate.myMate !== null && bestCandidate.myMate > 0);
  const predatorActive = Boolean(oppBlundered || crushing);

  const mvNum = chess.moveNumber();
  const earlyShieldActive = mvNum <= 20;
  const anyShieldActive = earlyShieldActive || tacticalShieldActive;
  const cpLoss = Math.max(0, bestCandidate.myEval - candidate.myEval);
  const intensityScale = intensity === 'humiliate' ? 1.55 : intensity === 'ruthless' ? 1.2 : 0.78;

  const hasSoundSac = isCandidateSoundSac(candidate, bestCandidate.myEval, anyShieldActive, true);
  const maxAllowedCpLoss = getShieldMaxCpLoss({
    tacticalShieldActive,
    earlyShieldActive,
    crushing,
    hasSoundSac,
    oppBlundered,
  });

  if (
    (candidate.myMate !== null && candidate.myMate < 0) ||
    (cpLoss > maxAllowedCpLoss && (candidate.myMate === null || candidate.myMate <= 0)) ||
    (candidate.leavesHanging && !hasSoundSac && bestCandidate.myEval > -4.0)
  ) {
    return {
      predatorActive,
      manicActive: false,
      crueltyScore: anyShieldActive ? -3.8 : -2.8,
      chaosScore: anyShieldActive ? -2.6 : -2.0,
      disrespectLabel: null,
      isDisrespectUnderpromotion: false,
    };
  }

  let cruelty = 0;
  let chaos = 0;
  let disrespectLabel: string | null = null;
  let isDisrespectUnderpromotion = false;

  const us = chess.turn();
  const enemy = us === 'w' ? 'b' : 'w';
  const fromFile = candidate.move.from.charCodeAt(0) - 97;
  const fromRank = parseInt(candidate.move.from[1], 10) - 1;
  const toFile = candidate.move.to.charCodeAt(0) - 97;
  const toRank = parseInt(candidate.move.to[1], 10) - 1;
  const advance = us === 'w' ? toRank - fromRank : fromRank - toRank;
  const enemyTerritory = us === 'w' ? toRank >= 4 : toRank <= 3;
  const deepEnemyTerritory = us === 'w' ? toRank >= 5 : toRank <= 2;
  const enemyKing = findEnemyKingCoords(chess, enemy);

  const manicAllowed = !candidate.leavesHanging || hasSoundSac;
  if (manicAllowed && candidate.myEval >= -1.8) {
    if (hasSoundSac && candidate.myEval >= 0.0) {
      chaos += 0.75 * intensityScale;
      disrespectLabel = 'Thí quân điên cuồng (Tal Style)';
    }

    if (enemyKing && candidate.move.piece !== 'k' && candidate.move.piece !== 'p') {
      const distBefore = Math.max(Math.abs(fromFile - enemyKing[0]), Math.abs(fromRank - enemyKing[1]));
      const distAfter = Math.max(Math.abs(toFile - enemyKing[0]), Math.abs(toRank - enemyKing[1]));
      if (distAfter <= 2 && distAfter < distBefore) {
        chaos += (candidate.move.piece === 'q' ? 0.92 : 0.78) * intensityScale;
        if (!disrespectLabel && deepEnemyTerritory) {
          disrespectLabel = 'Tập kích sát sườn Vua';
        }
      } else if (distAfter <= 3 && distAfter < distBefore && advance > 0) {
        chaos += 0.36 * intensityScale;
      }
    }

    if (candidate.move.piece === 'p' && advance > 0) {
      const isKingsideFlank = toFile >= 5;
      const isQueensideFlank = toFile <= 2;
      const kingOnKingside = enemyKing ? enemyKing[0] >= 4 : true;
      const kingOnQueenside = enemyKing ? enemyKing[0] <= 3 : false;

      if ((isKingsideFlank && kingOnKingside) || (isQueensideFlank && kingOnQueenside)) {
        chaos += (advance === 2 ? 0.72 : 0.52) * intensityScale;
        if (!disrespectLabel && mvNum >= 5 && mvNum <= 24 && (toFile === 5 || toFile === 6 || toFile === 7 || toFile === 1)) {
          disrespectLabel = 'Bão Tốt xé cánh Vua';
        }
      } else if (toFile === 5 || toFile === 1) {
        chaos += 0.34 * intensityScale;
      }
    }

    if (candidate.san.includes('#')) {
      chaos += 4.0 * intensityScale;
    } else if (candidate.san.includes('+')) {
      chaos += 0.85 * intensityScale;
    }
    if (candidate.move.captured && candidate.seeGain >= -80) {
      chaos += 0.38 * intensityScale;
    }
    if (candidate.move.piece !== 'k' && advance > 0 && enemyTerritory) {
      chaos += (deepEnemyTerritory ? 0.42 : 0.24) * intensityScale;
    }
    if (advance < 0 && (candidate.move.piece === 'n' || candidate.move.piece === 'b' || candidate.move.piece === 'q') && !candidate.move.captured && !candidate.san.includes('+')) {
      chaos -= 0.36 * intensityScale;
    }
    if (
      bestCandidate.myEval >= -1.2 &&
      bestCandidate.myEval < 7.8 &&
      candidate.move.piece === 'q' &&
      candidate.move.captured === 'q' &&
      cpLoss <= 0.35
    ) {
      chaos -= 0.85 * intensityScale;
    }
  }

  for (const motif of candidate.motifs) {
    if (motif.type === 'CHECKMATE') {
      cruelty += 3.8 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'FORK') {
      cruelty += (predatorActive ? 1.65 : 1.15) * intensityScale;
      disrespectLabel = 'Trừng phạt bắt đôi';
    } else if (motif.type === 'DISCOVERED_CHECK') {
      cruelty += (predatorActive ? 1.85 : 1.35) * intensityScale;
      disrespectLabel = 'Chiếu mở chí mạng';
    } else if (motif.type === 'PIN' || motif.type === 'SKEWER') {
      cruelty += (predatorActive ? 1.25 : 0.8) * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'KING_HUNT') {
      cruelty += (predatorActive ? 1.35 : 0.95) * intensityScale;
      disrespectLabel = 'Săn Vua điên cuồng';
    } else if (motif.type === 'HANGING_CAPTURE' && predatorActive) {
      cruelty += 1.3 * intensityScale;
      disrespectLabel = motif.labelVi;
    } else if (motif.type === 'SACRIFICE' && hasSoundSac) {
      cruelty += 0.75 * intensityScale;
      disrespectLabel = 'Thí quân hủy diệt';
    }
  }

  if (
    predatorActive &&
    intensity === 'humiliate' &&
    candidate.move.promotion &&
    candidate.move.promotion !== 'q' &&
    (candidate.myEval >= 6.0 || (candidate.myMate !== null && candidate.myMate > 0))
  ) {
    cruelty += 2.2;
    disrespectLabel = `Phong ${PIECE_NAMES_VI[candidate.move.promotion]} sỉ nhục`;
    isDisrespectUnderpromotion = true;
  }

  if (oppBlundered && candidate.san.includes('+') && cpLoss <= 0.22) {
    cruelty += 0.65 * intensityScale;
  }

  if ((crushing || chaos >= 0.8) && cpLoss <= 0.25) {
    const sim = new Chess(chess.fen());
    try {
      sim.move({ from: candidate.move.from, to: candidate.move.to, promotion: candidate.move.promotion });
      const oppMobility = sim.moves().length;
      if (oppMobility <= 5 && oppMobility > 0) {
        cruelty += 0.72 * intensityScale;
        if (!disrespectLabel) disrespectLabel = 'Siết cổ (Zugzwang)';
      }
    } catch {
      // ignore
    }
  }

  const combinedCruelty = clamp(cruelty + chaos * 0.78, -2.2, 6.0);
  return {
    predatorActive,
    manicActive: chaos >= 0.75 || hasSoundSac,
    crueltyScore: combinedCruelty,
    chaosScore: clamp(chaos, -2.0, 5.0),
    disrespectLabel,
    isDisrespectUnderpromotion,
  };
}

export function createHumanChatPacingState(
  intensity: HumiliationLevel = 'humiliate',
  rng: () => number = Math.random
): HumanChatPacingState {
  const r = rng();
  const midgameBudget =
    intensity === 'subtle' ? (r < 0.48 ? 0 : 1) : intensity === 'ruthless' ? (r < 0.55 ? 1 : 2) : r < 0.24 ? 1 : r < 0.76 ? 2 : 3;
  return {
    midgameSent: 0,
    midgameBudget,
    lastTauntMove: -20,
    lastTauntMs: 0,
    nextMinMoveGap: 5 + Math.floor(rng() * 4),
    nextMinSecGap: 26 + rng() * 20,
    didOpeningGl: false,
    didEndgameGg: false,
  };
}

function humanizeChatSurface(text: string, lang: 'en' | 'vi', rng: () => number): string {
  let s = text.trim();
  if (!s) return s;
  if (s.endsWith('.') && !s.endsWith('...') && rng() < 0.72) {
    s = s.slice(0, -1);
  }
  if (lang === 'vi' && s.length > 4 && s[0] === s[0].toUpperCase() && s[0] !== s[0].toLowerCase() && rng() < 0.45) {
    s = s[0].toLowerCase() + s.slice(1);
  }
  return s;
}

/**
 * Generates a realistic, non-repetitive, human-paced Kurogane Shiro reaction line
 * using EN (default) or VI (backup) banks with strict per-game budgets and low-clock silence.
 */
export function generateHumiliationTaunt(params: {
  intensity: HumiliationLevel;
  oppClassification: MoveClassification | null;
  botCandidate: EngineCandidate;
  capturedEnemyPiece?: PieceSymbol;
  moveNumber: number;
  usedIds: Set<string>;
  lastTauntMoveNumber: number;
  lang?: ChatLanguage;
  oppThinkSec?: number;
  secsLeft?: number;
  nowMs?: number;
  pacingState?: HumanChatPacingState;
  rng?: () => number;
}): HumiliationTaunt | null {
  const {
    intensity,
    oppClassification,
    botCandidate,
    capturedEnemyPiece,
    moveNumber,
    usedIds,
    lastTauntMoveNumber,
    lang = 'en',
    oppThinkSec,
    secsLeft = 180,
    nowMs = Date.now(),
    pacingState,
    rng = Math.random,
  } = params;

  const chosenLang: 'en' | 'vi' = lang === 'mix' ? (rng() < 0.68 ? 'en' : 'vi') : lang;

  let trigger: TauntTrigger | null = null;
  let crueltyDelta = 0;
  let severity: 'smirk' | 'bite' | 'brutal' = 'smirk';
  const hasMotif = (t: string) => botCandidate.motifs.some((m) => m.type === t);

  if (hasMotif('CHECKMATE') && botCandidate.myMate === 1) {
    trigger = 'CHECKMATE_WIN'; crueltyDelta = 28; severity = 'brutal';
  } else if (hasMotif('UNDERPROMOTION')) {
    trigger = 'UNDERPROMOTE_FLEX'; crueltyDelta = 25; severity = 'brutal';
  } else if (capturedEnemyPiece === 'q' && botCandidate.seeGain >= 500) {
    trigger = 'BLUNDER_HANG_QUEEN'; crueltyDelta = 24; severity = 'brutal';
  } else if (oppClassification?.sym === '✖') {
    trigger = 'MISSED_MATE'; crueltyDelta = 18; severity = 'brutal';
  } else if (hasMotif('FORK')) {
    trigger = 'FORK_PUNISH'; crueltyDelta = 18; severity = 'bite';
  } else if (hasMotif('PIN') && (oppClassification?.epLoss ?? 0) >= 0.06) {
    trigger = 'PIN_PUNISH'; crueltyDelta = 14; severity = 'bite';
  } else if (oppClassification?.sym === '??' && oppThinkSec !== undefined && oppThinkSec >= 7.5) {
    trigger = 'OPP_SLOW_BLUNDER'; crueltyDelta = 22; severity = 'brutal';
  } else if (capturedEnemyPiece && PIECE_VALUES[capturedEnemyPiece] >= 300 && botCandidate.seeGain >= 250) {
    trigger = 'BLUNDER_HANG_PIECE'; crueltyDelta = 16; severity = 'brutal';
  } else if (oppClassification?.sym === '??') {
    trigger = 'BLUNDER_GENERAL'; crueltyDelta = 18; severity = 'brutal';
  } else if (hasMotif('KING_HUNT') && botCandidate.myEval >= 3.0) {
    trigger = 'KING_HUNT'; crueltyDelta = 14; severity = 'bite';
  } else if (oppClassification?.sym === '?' && (intensity !== 'subtle' || rng() < 0.45)) {
    trigger = 'MISTAKE'; crueltyDelta = 10; severity = 'bite';
  } else if (botCandidate.myEval >= 5.5 && moveNumber - lastTauntMoveNumber >= 6) {
    trigger = 'CRUSHING_LEAD'; crueltyDelta = 12; severity = 'bite';
  } else if (moveNumber <= 6 && oppClassification && oppClassification.epLoss >= 0.06 && rng() < 0.38) {
    trigger = 'OPENING_ROAST'; crueltyDelta = 8; severity = 'smirk';
  }

  if (!trigger && pacingState && moveNumber <= 2 && !pacingState.didOpeningGl && secsLeft >= 60) {
    pacingState.didOpeningGl = true;
    if (rng() < 0.12) {
      const glPool = chosenLang === 'en' ? SHIRO_MICRO_BANK_EN.OPENING_GL : SHIRO_MICRO_BANK_VI.OPENING_GL;
      const glText = glPool[Math.floor(rng() * glPool.length)];
      pacingState.lastTauntMs = nowMs;
      return {
        id: `OPENING_GL_${chosenLang}_${moveNumber}`,
        trigger: 'OPENING_GL',
        text: glText,
        typingDelayMs: clamp(Math.round(520 + glText.length * 45), 620, 1450),
        crueltyDelta: 0,
        severity: 'smirk',
        lang: chosenLang,
        wpm: Math.round(68 + rng() * 24),
      };
    }
    return null;
  }

  if (!trigger) return null;

  const isCheckmate = trigger === 'CHECKMATE_WIN';
  const isPeakShock =
    trigger === 'BLUNDER_HANG_QUEEN' ||
    trigger === 'UNDERPROMOTE_FLEX' ||
    trigger === 'MISSED_MATE';

  if (!isCheckmate && secsLeft < 18) return null;

  if (isCheckmate) {
    if (pacingState?.didEndgameGg) return null;
    if (pacingState) {
      const ggChance = intensity === 'humiliate' ? 0.65 : intensity === 'ruthless' ? 0.55 : 0.45;
      if (rng() > ggChance) return null;
    }
  } else {
    const prevMove = pacingState ? pacingState.lastTauntMove : lastTauntMoveNumber;
    if (pacingState) {
      const maxCap = intensity === 'humiliate' ? 3 : intensity === 'ruthless' ? 2 : 1;
      if (pacingState.midgameSent >= Math.min(pacingState.midgameBudget, maxCap)) return null;
      const mvGapReq = isPeakShock ? 3 : pacingState.nextMinMoveGap;
      if (moveNumber - prevMove < mvGapReq) return null;
      const secGapReq = isPeakShock ? 16 : pacingState.nextMinSecGap;
      if (pacingState.lastTauntMs > 0 && (nowMs - pacingState.lastTauntMs) / 1000 < secGapReq) return null;

      let speakChance = 0.22;
      if (isPeakShock) {
        speakChance = intensity === 'humiliate' ? 0.68 : intensity === 'ruthless' ? 0.44 : 0.24;
      } else if (
        trigger === 'OPP_SLOW_BLUNDER' ||
        trigger === 'FORK_PUNISH' ||
        trigger === 'BLUNDER_HANG_PIECE'
      ) {
        speakChance = intensity === 'humiliate' ? 0.42 : intensity === 'ruthless' ? 0.26 : 0.14;
      } else {
        speakChance = intensity === 'humiliate' ? 0.22 : intensity === 'ruthless' ? 0.13 : 0.06;
      }
      if (rng() > speakChance) return null;
    } else {
      const minGap = isPeakShock ? 3 : intensity === 'humiliate' ? 5 : intensity === 'ruthless' ? 7 : 9;
      if (moveNumber - prevMove < minGap) return null;
      const speakChance = isPeakShock
        ? intensity === 'humiliate' ? 0.78 : 0.52
        : intensity === 'humiliate' ? 0.48 : intensity === 'ruthless' ? 0.3 : 0.18;
      if (rng() > speakChance) return null;
    }
  }

  const tierRoll = rng();
  let tier: 'micro' | 'casual' | 'punch' = 'casual';
  if (intensity === 'subtle') {
    tier = tierRoll < 0.65 ? 'micro' : 'casual';
  } else if (intensity === 'ruthless') {
    tier = tierRoll < 0.5 ? 'micro' : tierRoll < 0.88 ? 'casual' : 'punch';
  } else {
    const pMicro = isPeakShock || trigger === 'OPP_SLOW_BLUNDER' ? 0.42 : 0.5;
    const pPunch = isPeakShock || trigger === 'OPP_SLOW_BLUNDER' ? 0.26 : 0.14;
    tier = tierRoll < pMicro ? 'micro' : tierRoll < 1 - pPunch ? 'casual' : 'punch';
  }

  const microPool = (chosenLang === 'en' ? SHIRO_MICRO_BANK_EN : SHIRO_MICRO_BANK_VI)[trigger];
  const fullBank = chosenLang === 'en' ? SHIRO_TAUNT_BANK_EN : SHIRO_TAUNT_BANK_VI;
  const rawPool =
    tier === 'micro'
      ? microPool
      : tier === 'casual'
        ? fullBank[trigger].subtle.concat(fullBank[trigger].ruthless.slice(0, 1))
        : fullBank[trigger][intensity];

  const unused = rawPool
    .map((text, idx) => ({ id: `${trigger}_${chosenLang}_${tier}_${idx}`, text }))
    .filter((item) => !usedIds.has(item.id));
  const candidates =
    unused.length > 0
      ? unused
      : rawPool.map((text, idx) => ({ id: `${trigger}_${chosenLang}_${tier}_${idx}`, text }));

  const picked = candidates[Math.floor(rng() * candidates.length)];
  const finalText = humanizeChatSurface(picked.text, chosenLang, rng);

  const wpm = Math.round(62 + rng() * 30);
  const typingDelayMs = clamp(
    700 + Math.round(rng() * 750) + Math.round((finalText.length / (wpm * 5)) * 60000),
    780,
    3800
  );

  let followupText: string | undefined;
  let followupDelayMs: number | undefined;
  const fuPool = (chosenLang === 'en' ? SHIRO_FOLLOWUP_EN : SHIRO_FOLLOWUP_VI)[trigger];
  if (tier !== 'micro' && fuPool && fuPool.length > 0 && intensity === 'humiliate' && rng() < 0.14) {
    followupText = fuPool[Math.floor(rng() * fuPool.length)];
    followupDelayMs = Math.round(900 + rng() * 750);
  }

  if (pacingState) {
    if (isCheckmate) {
      pacingState.didEndgameGg = true;
    } else {
      pacingState.midgameSent += 1;
      pacingState.lastTauntMove = moveNumber;
      pacingState.lastTauntMs = nowMs;
      if (intensity === 'humiliate') {
        pacingState.nextMinMoveGap = 5 + Math.floor(rng() * 4);
        pacingState.nextMinSecGap = 26 + rng() * 22;
      } else if (intensity === 'ruthless') {
        pacingState.nextMinMoveGap = 7 + Math.floor(rng() * 5);
        pacingState.nextMinSecGap = 34 + rng() * 22;
      } else {
        pacingState.nextMinMoveGap = 9 + Math.floor(rng() * 6);
        pacingState.nextMinSecGap = 42 + rng() * 26;
      }
    }
  }

  return {
    id: picked.id,
    trigger,
    text: finalText,
    typingDelayMs,
    crueltyDelta,
    severity: tier === 'micro' ? 'smirk' : severity,
    lang: chosenLang,
    wpm,
    followupText,
    followupDelayMs,
  };
}
