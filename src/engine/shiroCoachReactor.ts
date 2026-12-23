import { Chess, Move } from 'chess.js';
import type { MoveClassification } from './chessCore';
import type { ShiroFacet } from './shiroFacetsPlan';
import { sanitizeFacetText } from './shiroFacetsPlan';
import {
  CoachTriggerKey,
  SHIRO_POST_GAME_CLOSERS_EN,
  SHIRO_POST_GAME_CLOSERS_VI,
  SHIRO_TRIGGER_BANK_EN,
  SHIRO_TRIGGER_BANK_VI,
} from './shiroTauntBanks';

export type ChessComTrigger = CoachTriggerKey;

export type ShiroAvatarMood =
  | 'smug'
  | 'shocked'
  | 'excited'
  | 'impressed'
  | 'playful'
  | 'sleepy'
  | 'yandere'
  | 'focused';

export const HIGH_IMPACT_TRIGGERS: ReadonlySet<ChessComTrigger> = new Set([
  'en_passant',
  'promotion',
  'player_gives_check',
  'player_brilliant',
  'player_blunder',
]);

export const DEFAULT_COOLDOWN_MOVES = 2;
export const DEFAULT_COOLDOWN_MS = 6500;

export interface TriggerDetectionInput {
  move: Pick<Move, 'flags' | 'san' | 'promotion'> & { uci?: string; isCheckAfter?: boolean };
  fenAfter?: string;
  legalCountBefore: number;
  classification: MoveClassification;
  moveNumber: number;
  prevWasEndgame: boolean;
  alreadyCelebratedMarathon50?: boolean;
}

export interface TriggerDetectionResult {
  primary: ChessComTrigger | null;
  all: ChessComTrigger[];
  isEndgameNow: boolean;
  isMarathon50Now: boolean;
  promptTag: string;
}

export interface ShiroCoachReaction {
  trigger: ChessComTrigger | null;
  avatarMood: ShiroAvatarMood;
  badgeSym: string;
  badgeLabel: string;
  badgeColor: string;
  bubbleText: string;
  promptTag: string;
  shouldCallLlm: boolean;
  throttled: boolean;
  isHighImpact: boolean;
  moveNumber: number;
  timestampMs: number;
}

export interface ReviewMoveEntry {
  ply: number;
  moveNumber: number;
  color: 'w' | 'b';
  san: string;
  uci?: string;
  classification: MoveClassification;
  disrespectLabel?: string | null;
  motifs?: string[];
}

export interface PostGameMoment {
  moveNumber: number;
  san: string;
  sym: string;
  label: string;
  color: string;
}

export interface PostGameReviewData {
  outcome: 'win' | 'loss' | 'draw';
  ratingBadge: string;
  bestMoment: PostGameMoment | null;
  turningPoint: PostGameMoment | null;
  summaryText: string;
  facet: ShiroFacet;
  lang: 'en' | 'vi';
}

const COMPACT_PROMPT_TAG: Record<ChessComTrigger, string> = {
  en_passant: 'en_passant',
  castling: 'castle',
  promotion: 'promote',
  player_gives_check: 'player_check',
  player_forced_move: 'forced',
  enter_endgame: 'endgame',
  marathon_50_moves: 'move50',
  player_brilliant: 'player_!!',
  player_great: 'player_!',
  player_book: 'player_book',
  player_inaccuracy: 'player_?',
  player_blunder: 'player_??',
};

const NON_KING_PAWN_VAL: Record<string, number> = {
  n: 3,
  b: 3,
  r: 5,
  q: 9,
};

/**
 * Lightweight endgame detector: queens both off, OR each side has <= 13 non-king/pawn points.
 */
export function isEndgamePosition(fenOrChess: string | Chess): boolean {
  try {
    const chess = typeof fenOrChess === 'string' ? new Chess(fenOrChess) : fenOrChess;
    let queens = 0;
    let whiteMat = 0;
    let blackMat = 0;
    const board = chess.board();
    for (const row of board) {
      for (const cell of row) {
        if (!cell) continue;
        if (cell.type === 'q') queens += 1;
        const v = NON_KING_PAWN_VAL[cell.type] || 0;
        if (v > 0) {
          if (cell.color === 'w') whiteMat += v;
          else blackMat += v;
        }
      }
    }
    return queens === 0 || (whiteMat <= 13 && blackMat <= 13);
  } catch {
    return false;
  }
}

export function classifyQualityTrigger(sym: string): ChessComTrigger | null {
  if (sym === '!!') return 'player_brilliant';
  if (sym === '!') return 'player_great';
  if (sym === '📖') return 'player_book';
  if (sym === '??' || sym === '✖') return 'player_blunder';
  if (sym === '?' || sym === '?!') return 'player_inaccuracy';
  return null;
}

export function detectPlayerMoveTriggers(input: TriggerDetectionInput): TriggerDetectionResult {
  const { move, fenAfter, legalCountBefore, classification, moveNumber, prevWasEndgame, alreadyCelebratedMarathon50 } =
    input;
  const all: ChessComTrigger[] = [];
  const flags = move.flags || '';
  const san = move.san || '';

  const isEnPassant = flags.includes('e');
  const isCastling = flags.includes('k') || flags.includes('q') || san === 'O-O' || san === 'O-O-O';
  const isPromotion = flags.includes('p') || Boolean(move.promotion) || san.includes('=');
  const isCheck = Boolean(move.isCheckAfter) || san.endsWith('+') || san.endsWith('#');
  const isForced = legalCountBefore === 1;
  const isEndgameNow = fenAfter ? isEndgamePosition(fenAfter) : prevWasEndgame;
  const enteredEndgame = !prevWasEndgame && isEndgameNow;
  const isMarathon50Now = moveNumber >= 50 && !alreadyCelebratedMarathon50;

  const qualityTrigger = classifyQualityTrigger(classification.sym);

  // Ordered by Chess.com personality impact (highest surprise / drama first)
  if (qualityTrigger === 'player_brilliant') all.push('player_brilliant');
  if (isPromotion) all.push('promotion');
  if (isEnPassant) all.push('en_passant');
  if (isCheck) all.push('player_gives_check');
  if (qualityTrigger === 'player_blunder') all.push('player_blunder');
  if (qualityTrigger === 'player_great') all.push('player_great');
  if (isCastling) all.push('castling');
  if (isForced) all.push('player_forced_move');
  if (isMarathon50Now) all.push('marathon_50_moves');
  if (enteredEndgame) all.push('enter_endgame');
  if (qualityTrigger === 'player_inaccuracy') all.push('player_inaccuracy');
  if (qualityTrigger === 'player_book') all.push('player_book');

  const primary = all[0] ?? null;
  const promptTag = primary ? COMPACT_PROMPT_TAG[primary] : '';
  return { primary, all, isEndgameNow, isMarathon50Now, promptTag };
}

export class ShiroReactionCooldown {
  private lastSpokeMove = -999;
  private lastSpokeAtMs = 0;

  constructor(
    private readonly minMoveGap = DEFAULT_COOLDOWN_MOVES,
    private readonly minMsGap = DEFAULT_COOLDOWN_MS
  ) {}

  reset(): void {
    this.lastSpokeMove = -999;
    this.lastSpokeAtMs = 0;
  }

  canSpeak(params: { moveNumber: number; nowMs: number; trigger: ChessComTrigger | null }): boolean {
    if (!params.trigger) return false;
    if (HIGH_IMPACT_TRIGGERS.has(params.trigger)) return true;
    const moveGapOk = params.moveNumber - this.lastSpokeMove >= this.minMoveGap;
    const timeGapOk = this.lastSpokeAtMs === 0 || params.nowMs - this.lastSpokeAtMs >= this.minMsGap;
    return moveGapOk && timeGapOk;
  }

  recordSpoke(moveNumber: number, nowMs: number): void {
    this.lastSpokeMove = moveNumber;
    this.lastSpokeAtMs = nowMs;
  }
}

export function resolveAvatarMood(trigger: ChessComTrigger | null, facet: ShiroFacet): ShiroAvatarMood {
  if (trigger === 'player_gives_check' || trigger === 'promotion') return 'shocked';
  if (trigger === 'player_brilliant' || trigger === 'player_great') return 'impressed';
  if (trigger === 'player_blunder') return facet === 'YANDERE_BERSERK' ? 'yandere' : 'excited';
  if (trigger === 'en_passant' || trigger === 'castling') return 'playful';
  if (trigger === 'player_forced_move' || trigger === 'player_inaccuracy') return 'smug';
  if (trigger === 'enter_endgame') return 'focused';
  if (trigger === 'marathon_50_moves') return 'sleepy';
  if (facet === 'YANDERE_BERSERK') return 'yandere';
  if (facet === 'SLEEPY_DEREDERE') return 'sleepy';
  if (facet === 'COLD_PRODIGY') return 'focused';
  return 'playful';
}

export function getBadgeLabelShort(sym: string, lang: 'en' | 'vi'): string {
  const mapEn: Record<string, string> = {
    '!!': 'Brilliant',
    '!': 'Great',
    '★': 'Best',
    '✓': 'Excellent',
    '👍': 'Good',
    '📖': 'Book',
    '□': 'Forced',
    '?!': 'Inaccuracy',
    '?': 'Mistake',
    '??': 'Blunder',
    '✖': 'Miss',
  };
  const mapVi: Record<string, string> = {
    '!!': 'Xuất thần',
    '!': 'Xuất sắc',
    '★': 'Tốt nhất',
    '✓': 'Tuyệt vời',
    '👍': 'Tốt',
    '📖': 'Khai cuộc',
    '□': 'Bắt buộc',
    '?!': 'Hơi yếu',
    '?': 'Sai lầm',
    '??': 'Ngớ ngẩn',
    '✖': 'Bỏ lỡ',
  };
  return (lang === 'en' ? mapEn[sym] : mapVi[sym]) || (lang === 'en' ? 'Move' : 'Nước đi');
}

function pickLine(arr: string[], seed: number): string {
  if (!arr || arr.length === 0) return '';
  return arr[Math.abs(Math.trunc(seed)) % arr.length];
}

export function buildInstantCoachReaction(params: {
  trigger: ChessComTrigger | null;
  classification: MoveClassification;
  facet: ShiroFacet;
  lang: 'en' | 'vi';
  cooldown: ShiroReactionCooldown;
  moveNumber: number;
  nowMs?: number;
  promptTag?: string;
  evalSwing?: number;
  facetSwitched?: boolean;
  yandereSpike?: boolean;
  givesCheck?: boolean;
  isBigCapture?: boolean;
  isGambitSac?: boolean;
  quietMovesSinceLastTalk?: number;
}): ShiroCoachReaction {
  const nowMs = params.nowMs ?? Date.now();
  const { trigger, classification, facet, lang, cooldown, moveNumber } = params;
  const avatarMood = resolveAvatarMood(trigger, facet);
  const badgeLabel = getBadgeLabelShort(classification.sym, lang);
  const isHighImpact = Boolean(
    (trigger && HIGH_IMPACT_TRIGGERS.has(trigger)) ||
      params.givesCheck ||
      params.isBigCapture ||
      params.isGambitSac ||
      Math.abs(params.evalSwing ?? 0) >= 0.9 ||
      params.facetSwitched ||
      params.yandereSpike
  );
  const promptTag = params.promptTag || (trigger ? COMPACT_PROMPT_TAG[trigger] : '');

  const allowed = cooldown.canSpeak({ moveNumber, nowMs, trigger });
  let bubbleText = '';
  if (trigger && allowed) {
    const bank = lang === 'en' ? SHIRO_TRIGGER_BANK_EN : SHIRO_TRIGGER_BANK_VI;
    bubbleText = sanitizeFacetText(pickLine(bank[trigger], moveNumber + trigger.length), facet);
    cooldown.recordSpoke(moveNumber, nowMs);
  }

  const isSalientTrigger = Boolean(
    trigger === 'player_great' ||
      trigger === 'player_inaccuracy' ||
      trigger === 'enter_endgame' ||
      trigger === 'marathon_50_moves'
  );
  const isPeriodicQuiet = (params.quietMovesSinceLastTalk ?? 0) >= 4;
  const shouldCallLlm = Boolean(
    (isHighImpact && (allowed || !trigger)) ||
      (allowed && isSalientTrigger) ||
      isPeriodicQuiet
  );

  return {
    trigger,
    avatarMood,
    badgeSym: classification.sym,
    badgeLabel,
    badgeColor: classification.color,
    bubbleText,
    promptTag,
    shouldCallLlm,
    throttled: Boolean(trigger && !allowed),
    isHighImpact,
    moveNumber,
    timestampMs: nowMs,
  };
}

const SYM_GOOD_RANK: Record<string, number> = {
  '!!': 10,
  '!': 8,
  '★': 6,
  '✓': 5,
  '📖': 4,
  '👍': 3,
  '□': 2,
  '?!': 1,
  '?': 0,
  '✖': 0,
  '??': -1,
};

export function buildPostGameMiniReview(params: {
  moveHistory: ReviewMoveEntry[];
  playerColor: 'w' | 'b';
  outcome: 'win' | 'loss' | 'draw';
  playerAccuracy: number;
  botAccuracy: number;
  facet: ShiroFacet;
  lang: 'en' | 'vi';
}): PostGameReviewData {
  const { moveHistory, playerColor, outcome, playerAccuracy, facet, lang } = params;
  const playerMoves = moveHistory.filter((m) => m.color === playerColor);

  // Best Moment: player's highest-ranked non-blunder move (preferring non-book tactical stars, then highest accuracy)
  let bestEntry: ReviewMoveEntry | null = null;
  let bestScore = -999;
  for (const mv of playerMoves) {
    const sym = mv.classification.sym;
    if (sym === '??' || sym === '?' || sym === '✖') continue;
    const base = SYM_GOOD_RANK[sym] ?? 2;
    const bookPenalty = sym === '📖' ? -2 : 0;
    const score = base * 10 + bookPenalty + mv.classification.accuracy * 0.05;
    if (score > bestScore) {
      bestScore = score;
      bestEntry = mv;
    }
  }

  // Turning Point: largest cpLoss/epLoss swing move in the entire game (or a tagged trap/disrespect move)
  let turnEntry: ReviewMoveEntry | null = null;
  let turnSwing = -1;
  for (const mv of moveHistory) {
    const sym = mv.classification.sym;
    const isMajorEvent = sym === '??' || sym === '✖' || sym === '!!' || sym === '?';
    const swing =
      (mv.classification.epLoss || 0) * 100 +
      (mv.classification.cpLoss || 0) * 6 +
      (mv.disrespectLabel ? 18 : 0) +
      (isMajorEvent ? 12 : 0);
    if (swing > turnSwing && mv.classification.sym !== '📖') {
      turnSwing = swing;
      turnEntry = mv;
    }
  }

  const bestMoment: PostGameMoment | null = bestEntry
    ? {
        moveNumber: bestEntry.moveNumber,
        san: bestEntry.san,
        sym: bestEntry.classification.sym,
        label: getBadgeLabelShort(bestEntry.classification.sym, lang),
        color: bestEntry.classification.color,
      }
    : null;

  const turningPoint: PostGameMoment | null = turnEntry
    ? {
        moveNumber: turnEntry.moveNumber,
        san: turnEntry.san,
        sym: turnEntry.classification.sym,
        label: getBadgeLabelShort(turnEntry.classification.sym, lang),
        color: turnEntry.classification.color,
      }
    : null;

  // Note: `outcome` is from the PLAYER's perspective ('win' = player won, 'loss' = Shiro won).
  const shiroView: 'win' | 'loss' | 'draw' = outcome === 'win' ? 'loss' : outcome === 'loss' ? 'win' : 'draw';
  const closer = lang === 'en' ? SHIRO_POST_GAME_CLOSERS_EN[shiroView] : SHIRO_POST_GAME_CLOSERS_VI[shiroView];

  const accInt = Math.round(playerAccuracy);
  const parts: string[] = [];
  if (lang === 'en') {
    if (bestMoment) {
      parts.push(`Best moment: ${bestMoment.moveNumber}.${bestMoment.san} (${bestMoment.sym}) at ${accInt}% accuracy.`);
    } else {
      parts.push(`Finished at ${accInt}% accuracy.`);
    }
    if (turningPoint) {
      parts.push(`Turning point: ${turningPoint.moveNumber}.${turningPoint.san} (${turningPoint.sym}) flipped the game.`);
    }
    parts.push(closer.line);
  } else {
    if (bestMoment) {
      parts.push(`Nước sáng nhất của bạn: ${bestMoment.moveNumber}.${bestMoment.san} (${bestMoment.sym}), chính xác ${accInt}%.`);
    } else {
      parts.push(`Độ chính xác chung: ${accInt}%.`);
    }
    if (turningPoint) {
      parts.push(`Bước ngoặt ván cờ: ${turningPoint.moveNumber}.${turningPoint.san} (${turningPoint.sym}).`);
    }
    parts.push(closer.line);
  }

  return {
    outcome,
    ratingBadge: sanitizeFacetText(closer.rating, facet),
    bestMoment,
    turningPoint,
    summaryText: sanitizeFacetText(parts.join(' '), facet),
    facet,
    lang,
  };
}
