import { Chess, Color, Move, Square } from 'chess.js';
import type { ShiroFacet } from './shiroFacetsPlan';
import { PIECE_VALUES } from './chessCore';

export type IntentArrowKind = 'plan' | 'yandere' | 'decoy' | 'player' | 'opponent' | 'brilliant' | 'great';

export type IntentTriggerReason =
  | 'brilliant'
  | 'great'
  | 'tense_position'
  | 'middlegame_stuck'
  | 'hanging_tactic'
  | 'clock_pressure'
  | 'none';

export type StreamerEmotion =
  | 'brilliant'
  | 'excited'
  | 'tense'
  | 'stuck'
  | 'yandere'
  | 'playful'
  | 'cold'
  | 'sleepy';

export interface TacticalArrow {
  from: Square;
  to: Square;
  color: string;
  dashed?: boolean;
  kind: IntentArrowKind;
}

export interface IntentSequenceArrow extends TacticalArrow {
  step: number; // 1-based step number in sequence
  plyOffset: number; // 0-based ply offset from current FEN
  side: 'shiro' | 'opponent';
  san: string;
  isCapture: boolean;
  isCheck: boolean;
  label: string; // compact pill label shown on board (e.g. "1", "2", "3")
  curveOffset?: number; // signed perpendicular offset to avoid overlapping reversed arrows
}

export interface SquareCircle {
  square: Square;
  color: string;
  kind: 'target' | 'king' | 'brilliant' | 'threat' | 'player';
}

export interface IntentTriggerDecision {
  shouldSketch: boolean;
  reason: IntentTriggerReason;
  emotion: StreamerEmotion;
  targetPlies: number; // 4..6 plies (2..3 full moves alternating Shiro & Opponent)
  urgency: number; // 0.7..1.6
  labelVi: string;
}

export interface MultiPlyIntentResult {
  shouldSketch: boolean;
  reason: IntentTriggerReason;
  emotion: StreamerEmotion;
  labelVi: string;
  arrows: IntentSequenceArrow[];
  circles: SquareCircle[];
  tag: string;
  summaryPvSan: string;
}

export const ARROW_ENABLE_CLOCK_SEC = 45;
export const ARROW_AUTO_DISABLE_CLOCK_SEC = 35;

export const ARROW_COLOR_PLAN = '#F59E0B'; // Classic Chess.com orange (Shiro plan)
export const ARROW_COLOR_YANDERE = '#EF4444'; // Crimson hunt arrow
export const ARROW_COLOR_DECOY = '#A78BFA'; // Trickster bluff / decoy arrow
export const ARROW_COLOR_PLAYER = '#F59E0B'; // Player right-click arrow
export const ARROW_COLOR_OPPONENT = '#FB7185'; // Coral rose dashed (predicted opponent reply)
export const ARROW_COLOR_BRILLIANT = '#06B6D4'; // Cyan !! brilliant
export const ARROW_COLOR_GREAT = '#3B82F6'; // Electric blue ! great
export const CIRCLE_COLOR_TARGET = '#F59E0B';
export const CIRCLE_COLOR_KING = '#EF4444';
export const CIRCLE_COLOR_BRILLIANT = '#06B6D4';
export const CIRCLE_COLOR_THREAT = '#FB7185';

const FILES = 'abcdefgh';
const CENTER_CORE = new Set(['e4', 'd4', 'e5', 'd5']);
const EXTENDED_CENTER = new Set(['c3', 'd3', 'e3', 'f3', 'c4', 'd4', 'e4', 'f4', 'c5', 'd5', 'e5', 'f5', 'c6', 'd6', 'e6', 'f6']);

export function isValidSquare(sq: string): sq is Square {
  return sq.length === 2 && FILES.includes(sq[0]) && sq[1] >= '1' && sq[1] <= '8';
}

/**
 * Hysteresis clock guard:
 * - Disabled toggle -> always false
 * - Below 35s -> auto OFF immediately
 * - At or above 45s -> ON
 * - Between 35s and 45s -> preserves previous state (defaults false if unknown)
 */
export function shouldAutoSketchArrows(
  enabled: boolean,
  secsLeft: number,
  wasActive = false
): boolean {
  if (!enabled) return false;
  if (!Number.isFinite(secsLeft)) return true;
  if (secsLeft < ARROW_AUTO_DISABLE_CLOCK_SEC) return false;
  if (secsLeft >= ARROW_ENABLE_CLOCK_SEC) return true;
  return wasActive;
}

export function squareToBoardCoord(sq: Square, orientation: Color): { x: number; y: number } {
  const fIdx = sq.charCodeAt(0) - 97;
  const rIdx = 8 - parseInt(sq[1], 10);
  const col = orientation === 'w' ? fIdx : 7 - fIdx;
  const row = orientation === 'w' ? rIdx : 7 - rIdx;
  return { x: col * 100 + 50, y: row * 100 + 50 };
}

export function buildArrowLineWaypoints(
  from: Square,
  to: Square,
  orientation: Color,
  steps = 12,
  curveOffset = 0
): Array<{ x: number; y: number }> {
  const p1 = squareToBoardCoord(from, orientation);
  const p2 = squareToBoardCoord(to, orientation);
  const n = Math.max(2, steps);
  const pts: Array<{ x: number; y: number }> = [];
  const dx = p2.x - p1.x;
  const dy = p2.y - p1.y;
  const len = Math.hypot(dx, dy) || 1;
  // Subtle organic curve perpendicular to arrow line (SigmaDrift style)
  const perpX = -dy / len;
  const perpY = dx / len;
  const baseArc = Math.min(26, len * 0.08);
  const arc = curveOffset !== 0 ? curveOffset : baseArc;
  for (let i = 0; i <= n; i++) {
    const t = i / n;
    const ease = 1 - Math.pow(1 - t, 3);
    const bump = Math.sin(Math.PI * t) * arc;
    pts.push({
      x: p1.x + dx * ease + perpX * bump,
      y: p1.y + dy * ease + perpY * bump,
    });
  }
  return pts;
}

function findKingSquare(chess: Chess, color: Color): Square | null {
  const b = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = b[r][c];
      if (cell && cell.type === 'k' && cell.color === color) {
        return cell.square;
      }
    }
  }
  return null;
}

function facetFallbackEmotion(facet: ShiroFacet): StreamerEmotion {
  if (facet === 'YANDERE_BERSERK') return 'yandere';
  if (facet === 'COLD_PRODIGY') return 'cold';
  if (facet === 'SLEEPY_DEREDERE') return 'sleepy';
  return 'playful';
}

/**
 * Selective streamer intent gate:
 * Only sketches arrows during meaningful moments — NOT every routine move.
 * Triggers on:
 * - !! (brilliant) or ! (great) moves
 * - Hanging piece / forced checkmate / check
 * - Big eval swing (blunder / turning point)
 * - Tense or stuck middlegame (complexity, cramped/losing, close sharp battle)
 */
export function shouldSketchStreamerIntent(opts: {
  phase: 'OPENING' | 'MIDDLEGAME' | 'ENDGAME';
  tension: number;
  evalWhite: number;
  mate: number | null;
  shiroColor: Color;
  facet: ShiroFacet;
  lastMoveSym?: string | null;
  evalSwing?: number;
  hangingCount?: number;
  inCheck?: boolean;
  hasThreat?: boolean;
  moveNumber?: number;
  secsLeft?: number;
}): IntentTriggerDecision {
  const {
    phase,
    tension,
    evalWhite,
    mate,
    shiroColor,
    facet,
    lastMoveSym = null,
    evalSwing = 0,
    hangingCount = 0,
    inCheck = false,
    hasThreat = false,
    moveNumber = 1,
    secsLeft = 180,
  } = opts;

  const shiroEval = shiroColor === 'w' ? evalWhite : -evalWhite;
  const shiroMate = mate === null ? null : shiroColor === 'w' ? mate : -mate;
  const absSwing = Math.abs(evalSwing);

  // 1) Brilliant !! move — always show full 3-move (6-ply) streamer breakdown!
  if (lastMoveSym === '!!') {
    return {
      shouldSketch: true,
      reason: 'brilliant',
      emotion: 'brilliant',
      targetPlies: 6,
      urgency: 1.28,
      labelVi: '!! Xuất thần',
    };
  }

  // 2) Great ! move — show sharp 2.5–3 move (5-6 ply) sequence
  if (lastMoveSym === '!') {
    return {
      shouldSketch: true,
      reason: 'great',
      emotion: facet === 'YANDERE_BERSERK' ? 'yandere' : 'excited',
      targetPlies: 5,
      urgency: 1.18,
      labelVi: '! Nước sắc',
    };
  }

  // 3) Forced mate sequence — show mating net / defense
  if (shiroMate !== null) {
    return {
      shouldSketch: true,
      reason: 'hanging_tactic',
      emotion: shiroMate > 0 ? (facet === 'YANDERE_BERSERK' ? 'yandere' : 'excited') : 'tense',
      targetPlies: 6,
      urgency: shiroMate > 0 ? 1.24 : 0.92,
      labelVi: shiroMate > 0 ? `Chiếu hết M${Math.abs(shiroMate)}` : 'Phòng thủ M',
    };
  }

  // 4) Blunder / huge eval swing turning point (?? or swing >= 1.4)
  if (lastMoveSym === '??' || absSwing >= 1.4) {
    return {
      shouldSketch: true,
      reason: 'tense_position',
      emotion:
        shiroEval >= 0.8
          ? facet === 'YANDERE_BERSERK'
            ? 'yandere'
            : 'playful'
          : 'tense',
      targetPlies: 5,
      urgency: shiroEval >= 0.8 ? 1.14 : 0.9,
      labelVi: lastMoveSym === '??' ? 'Trừng phạt ??' : 'Biến động lớn',
    };
  }

  // 5) Major hanging piece or active check
  if (inCheck || hangingCount > 0) {
    return {
      shouldSketch: true,
      reason: 'hanging_tactic',
      emotion: inCheck
        ? shiroEval < -0.5
          ? 'tense'
          : facetFallbackEmotion(facet)
        : shiroEval >= 0.4
          ? facet === 'YANDERE_BERSERK'
            ? 'yandere'
            : 'excited'
          : 'tense',
      targetPlies: 5,
      urgency: inCheck ? 1.08 : 1.04,
      labelVi: inCheck ? 'Gỡ chiếu' : 'Đòn treo quân',
    };
  }

  // 6) Middlegame complexity / stuck / tense position
  if (phase === 'MIDDLEGAME') {
    const isStuck = shiroEval <= -0.9;
    const isTense = tension >= 0.48 || (hasThreat && tension >= 0.36);
    const isSharpBalance = Math.abs(shiroEval) <= 1.25 && tension >= 0.42;

    if (isStuck) {
      return {
        shouldSketch: true,
        reason: 'middlegame_stuck',
        emotion: facet === 'YANDERE_BERSERK' ? 'yandere' : 'stuck',
        targetPlies: 6,
        urgency: 0.84,
        labelVi: 'Thế bí · tìm lối ra',
      };
    }
    if (isTense || isSharpBalance) {
      return {
        shouldSketch: true,
        reason: 'tense_position',
        emotion: secsLeft <= 55 ? 'tense' : facet === 'YANDERE_BERSERK' ? 'yandere' : 'tense',
        targetPlies: 5,
        urgency: secsLeft <= 55 ? 1.18 : 0.94,
        labelVi: 'Giữa game căng thẳng',
      };
    }
  }

  // 7) Sharp late endgame race with high tension
  if (phase === 'ENDGAME' && tension >= 0.56 && moveNumber >= 18) {
    return {
      shouldSketch: true,
      reason: 'tense_position',
      emotion: shiroEval < -0.5 ? 'stuck' : 'tense',
      targetPlies: 4,
      urgency: 0.95,
      labelVi: 'Tàn cuộc căng thẳng',
    };
  }

  // 8) Routine opening move / quiet middlegame / simple endgame -> STAY CLEAN (no spam arrows)
  return {
    shouldSketch: false,
    reason: 'none',
    emotion: facetFallbackEmotion(facet),
    targetPlies: 0,
    urgency: 1.0,
    labelVi: '',
  };
}

/**
 * Safely return legal moves for `targetColor` even when it is currently the opponent's turn
 */
function getSideMovesForIntent(chess: Chess, targetColor: Color) {
  if (chess.turn() === targetColor) {
    return chess.moves({ verbose: true });
  }
  const parts = chess.fen().split(' ');
  if (parts.length < 4) return [];
  parts[1] = targetColor;
  parts[3] = '-';
  try {
    const flipped = new Chess(parts.join(' '));
    return flipped.moves({ verbose: true });
  } catch {
    return [];
  }
}

function pickBestDevelopingMove(
  moves: Array<{ from: string; to: string; color: Color; piece: string; san: string; captured?: string }>
) {
  if (!moves || moves.length === 0) return null;
  let best = moves[0];
  let bestScore = -999;
  for (const m of moves) {
    let sc = 0;
    if (m.captured) sc += 5;
    if (m.san.includes('+')) sc += 4;
    if (m.san.includes('#')) sc += 20;
    if (m.piece === 'p' && CENTER_CORE.has(m.to)) sc += 6;
    else if (m.piece === 'p' && EXTENDED_CENTER.has(m.to)) sc += 4.5;
    if ((m.piece === 'n' || m.piece === 'b') && (EXTENDED_CENTER.has(m.to) || CENTER_CORE.has(m.to))) sc += 5.5;
    else if (m.piece === 'n' || m.piece === 'b') sc += 2.5;
    if (m.piece === 'q' && m.from === (m.color === 'w' ? 'd1' : 'd8')) sc -= 1.5;
    if (sc > bestScore) {
      bestScore = sc;
      best = m;
    }
  }
  return best;
}

/**
 * Fast 1-ply tactical/positional evaluator used to extend PV lines up to 5-6 plies
 * instantaneously without cloning Chess instances or blocking the UI thread.
 */
function scoreQuickMove(chess: Chess, m: Move, enemyKingSq: Square | null): number {
  if (m.san.includes('#')) return 10000;
  let sc = 0;
  const us = m.color;
  const enemy: Color = us === 'w' ? 'b' : 'w';
  if (m.san.includes('+')) sc += 2.6;
  if (m.captured) {
    sc += (PIECE_VALUES[m.captured] / 100) * 1.25 - (PIECE_VALUES[m.piece] / 100) * 0.25;
  }
  if (m.promotion) {
    sc += (PIECE_VALUES[m.promotion] - PIECE_VALUES.p) / 100;
  }
  if (m.flags.includes('k') || m.flags.includes('q')) sc += 1.65;
  if (CENTER_CORE.has(m.to)) sc += 0.92;
  else if (EXTENDED_CENTER.has(m.to)) sc += 0.48;
  if (m.piece === 'n' || m.piece === 'b') {
    const homeRank = m.color === 'w' ? '1' : '8';
    if (m.from[1] === homeRank) sc += 0.72;
  }
  if (enemyKingSq && m.piece !== 'p' && m.piece !== 'k') {
    const mf = m.to.charCodeAt(0) - 97;
    const mr = parseInt(m.to[1], 10);
    const kf = enemyKingSq.charCodeAt(0) - 97;
    const kr = parseInt(enemyKingSq[1], 10);
    const dist = Math.max(Math.abs(mf - kf), Math.abs(mr - kr));
    if (dist <= 2) sc += 0.75;
  }

  // Fast in-place move/undo safety check on destination square (zero Chess allocations!)
  let applied: Move | null = null;
  try {
    applied = chess.move({ from: m.from, to: m.to, promotion: m.promotion });
  } catch {
    return sc;
  }
  if (!applied) return sc;

  try {
    if (chess.isCheckmate()) return 10000;
    const atkSquares = chess.attackers(m.to, enemy);
    if (atkSquares.length > 0) {
      const defSquares = chess.attackers(m.to, us);
      let minAtkVal = Infinity;
      for (const sq of atkSquares) {
        const p = chess.get(sq);
        if (p && PIECE_VALUES[p.type] < minAtkVal) minAtkVal = PIECE_VALUES[p.type];
      }
      const moverVal = PIECE_VALUES[m.promotion || m.piece];
      const capVal = m.captured ? PIECE_VALUES[m.captured] : 0;
      if (defSquares.length === 0) {
        if (moverVal > capVal) sc -= ((moverVal - capVal) / 100) * 1.55;
      } else if (minAtkVal < moverVal && moverVal - capVal > 0) {
        sc -= ((moverVal - minAtkVal) / 100) * 1.25;
      }
    }
    // Check if enemy has an immediate mate-in-1 after this move
    const oppCaps = chess.moves({ verbose: true });
    for (let i = 0; i < oppCaps.length; i++) {
      if (oppCaps[i].san.includes('#')) {
        sc -= 5000;
        break;
      }
    }
  } finally {
    chess.undo();
  }
  return sc;
}

function pickBestReplyMove(chess: Chess): Move | null {
  const legal = chess.moves({ verbose: true });
  if (legal.length === 0) return null;
  const enemy: Color = chess.turn() === 'w' ? 'b' : 'w';
  const enemyKingSq = findKingSquare(chess, enemy);

  let best = legal[0];
  let bestScore = -1e9;
  const ordered = [...legal].sort((a, b) => {
    const sa =
      (a.san.includes('#') ? 1000 : 0) +
      (a.captured ? PIECE_VALUES[a.captured] : 0) +
      (a.san.includes('+') ? 250 : 0) +
      (CENTER_CORE.has(a.to) ? 80 : 0);
    const sb =
      (b.san.includes('#') ? 1000 : 0) +
      (b.captured ? PIECE_VALUES[b.captured] : 0) +
      (b.san.includes('+') ? 250 : 0) +
      (CENTER_CORE.has(b.to) ? 80 : 0);
    return sb - sa;
  });
  const limit = Math.min(ordered.length, 18);
  for (let i = 0; i < limit; i++) {
    const m = ordered[i];
    const sc = scoreQuickMove(chess, m, enemyKingSq);
    if (sc > bestScore) {
      bestScore = sc;
      best = m;
    }
  }
  return best;
}

export function resolveThreatMoveUci(fen: string, threatMoveSan: string | null | undefined): { from: Square; to: Square } | null {
  if (!threatMoveSan) return null;
  const cleanSan = threatMoveSan.replace(/\s*\(.*?\)\s*$/g, '').trim();
  if (!cleanSan) return null;
  const parts = fen.split(' ');
  if (parts.length < 4) return null;
  parts[1] = parts[1] === 'w' ? 'b' : 'w';
  parts[3] = '-';
  try {
    const nullBoard = new Chess(parts.join(' '));
    const mv = nullBoard.move(cleanSan);
    if (mv) return { from: mv.from, to: mv.to };
  } catch {
    return null;
  }
  return null;
}

/**
 * Reconciles and deduplicates all candidate board arrows (premove, grudge hint,
 * intent PV sequence, threat arrow, and engine hint arrows) so the board never
 * displays cluttered or contradictory overlapping arrows.
 */
export const DEFAULT_MAX_DISPLAY_ARROWS = 6;

export function reconcileBoardArrows<T extends { from: Square; to: Square; color: string; dashed?: boolean }>(opts: {
  maxArrows?: number;
  premoveArrow?: T | null;
  grudgeHintArrow?: T | null;
  intentArrows?: T[];
  hintArrows?: T[];
  threatArrow?: T | null;
}): T[] {
  const maxArrows = Math.max(1, Math.min(6, opts.maxArrows ?? DEFAULT_MAX_DISPLAY_ARROWS));
  const out: T[] = [];
  const seenDirected = new Set<string>();

  const pushUnique = (arrow: T | null | undefined) => {
    if (!arrow || out.length >= maxArrows) return;
    if (arrow.from === arrow.to) return;
    const key = `${arrow.from}->${arrow.to}`;
    if (seenDirected.has(key)) return;
    seenDirected.add(key);
    out.push(arrow);
  };

  if (opts.premoveArrow) {
    pushUnique(opts.premoveArrow);
    return out;
  }

  if (opts.grudgeHintArrow) {
    pushUnique(opts.grudgeHintArrow);
  }

  const intent = opts.intentArrows ?? [];
  const hints = opts.hintArrows ?? [];

  if (intent.length > 0) {
    // Preserve full 4–6 ply connected variation chain; reserve 1 slot for concrete threat when distinct
    const threatDistinct =
      Boolean(opts.threatArrow) &&
      !intent.some((a) => a.from === opts.threatArrow!.from && a.to === opts.threatArrow!.to);
    const intentCap = threatDistinct ? Math.max(1, maxArrows - 1) : maxArrows;
    for (let i = 0; i < intent.length && out.length < intentCap; i++) {
      pushUnique(intent[i]);
    }
    if (opts.threatArrow) {
      pushUnique(opts.threatArrow);
    }
  } else {
    // No active multi-ply intent: show primary engine hint + threat (or close 2nd hint)
    for (let i = 0; i < hints.length; i++) {
      pushUnique(hints[i]);
      if (out.length >= 2) break;
    }
    if (opts.threatArrow) {
      pushUnique(opts.threatArrow);
    }
  }

  return out;
}

function parseUciToMove(chess: Chess, uci: string): Move | null {
  const clean = uci.trim().toLowerCase();
  if (clean.length < 4) return null;
  const from = clean.slice(0, 2) as Square;
  const to = clean.slice(2, 4) as Square;
  const promo = clean.length >= 5 ? (clean[4] as 'q' | 'r' | 'b' | 'n') : undefined;
  const legal = chess.moves({ verbose: true });
  return (
    legal.find((m) => m.from === from && m.to === to && (!promo || m.promotion === promo)) ??
    legal.find((m) => m.from === from && m.to === to) ??
    null
  );
}

/**
 * Computes an authentic 2–3 full-move (4–6 ply) alternating PV sequence
 * covering BOTH Shiro's intended moves AND the opponent's expected replies.
 */
export function buildMultiPlyIntentSequence(opts: {
  fen: string;
  shiroColor: Color;
  facet: ShiroFacet;
  trigger: IntentTriggerDecision;
  seedPvUci?: string[];
  hangingSquares?: Square[];
  maxPlies?: number;
}): MultiPlyIntentResult {
  const { fen, shiroColor, facet, trigger, seedPvUci = [], hangingSquares = [] } = opts;
  if (!trigger.shouldSketch) {
    return {
      shouldSketch: false,
      reason: 'none',
      emotion: trigger.emotion,
      labelVi: '',
      arrows: [],
      circles: [],
      tag: '',
      summaryPvSan: '',
    };
  }

  let sim: Chess;
  try {
    sim = new Chess(fen);
  } catch {
    return {
      shouldSketch: false,
      reason: 'none',
      emotion: trigger.emotion,
      labelVi: '',
      arrows: [],
      circles: [],
      tag: '',
      summaryPvSan: '',
    };
  }

  const targetPlies = Math.max(4, Math.min(6, opts.maxPlies ?? trigger.targetPlies));
  const arrows: IntentSequenceArrow[] = [];
  const circles: SquareCircle[] = [];
  const seenUndirected = new Map<string, number>();
  const sanSeq: string[] = [];

  const enemyColor: Color = shiroColor === 'w' ? 'b' : 'w';
  const enemyKingSq = findKingSquare(sim, enemyColor);
  const shiroKingSq = findKingSquare(sim, shiroColor);

  const pushCircle = (sq: string | null | undefined, color: string, kind: SquareCircle['kind']) => {
    if (!sq || !isValidSquare(sq)) return;
    if (circles.length >= 3) return;
    if (circles.some((c) => c.square === sq)) return;
    circles.push({ square: sq, color, kind });
  };

  for (let ply = 0; ply < targetPlies; ply++) {
    if (sim.isGameOver()) break;

    const sideToMove = sim.turn();
    const isShiroMove = sideToMove === shiroColor;

    // Prefer engine PV seed if legal, otherwise extend via fast tactical reply search
    let chosen: Move | null = null;
    if (ply < seedPvUci.length) {
      chosen = parseUciToMove(sim, seedPvUci[ply]);
    }
    if (!chosen) {
      chosen = pickBestReplyMove(sim);
    }
    if (!chosen) break;

    const applied = sim.move({ from: chosen.from, to: chosen.to, promotion: chosen.promotion });
    if (!applied) break;

    const isCheck = sim.inCheck();
    const isCapture = Boolean(applied.captured);

    // Determine arrow color & visual role clearly distinguishing Shiro vs Opponent
    let color: string;
    let kind: IntentArrowKind;
    let dashed = false;
    if (isShiroMove) {
      if (trigger.reason === 'brilliant' && ply <= 2) {
        color = ARROW_COLOR_BRILLIANT;
        kind = 'brilliant';
      } else if (trigger.reason === 'great' && ply === 0) {
        color = ARROW_COLOR_GREAT;
        kind = 'great';
      } else if (facet === 'YANDERE_BERSERK' || (isCheck && trigger.reason !== 'middlegame_stuck')) {
        color = ARROW_COLOR_YANDERE;
        kind = 'yandere';
      } else {
        color = ARROW_COLOR_PLAN;
        kind = 'plan';
      }
      dashed = false;
    } else {
      color = ARROW_COLOR_OPPONENT;
      kind = 'opponent';
      dashed = true;
    }

    // Offset parallel/back-and-forth arrows on the exact same square pair so none are occluded
    const key = [applied.from, applied.to].sort().join('-');
    const seenCount = seenUndirected.get(key) ?? 0;
    seenUndirected.set(key, seenCount + 1);
    const curveOffset = seenCount === 0 ? 0 : seenCount % 2 === 1 ? 26 : -26;

    arrows.push({
      from: applied.from,
      to: applied.to,
      color,
      dashed,
      kind,
      step: ply + 1,
      plyOffset: ply,
      side: isShiroMove ? 'shiro' : 'opponent',
      san: applied.san,
      isCapture,
      isCheck,
      label: String(ply + 1),
      curveOffset,
    });
    sanSeq.push(applied.san);
  }

  // Pick meaningful key squares for streamer circling ("khoanh khoanh")
  if (trigger.reason === 'brilliant') {
    if (arrows[0]) pushCircle(arrows[0].to, CIRCLE_COLOR_BRILLIANT, 'brilliant');
    if (enemyKingSq) pushCircle(enemyKingSq, CIRCLE_COLOR_KING, 'king');
  } else if (trigger.reason === 'hanging_tactic' && hangingSquares.length > 0) {
    pushCircle(hangingSquares[0], CIRCLE_COLOR_TARGET, 'target');
    if (enemyKingSq && facet === 'YANDERE_BERSERK') {
      pushCircle(enemyKingSq, CIRCLE_COLOR_KING, 'king');
    } else if (arrows.length > 0) {
      pushCircle(arrows[arrows.length - 1].to, CIRCLE_COLOR_THREAT, 'threat');
    }
  } else if (trigger.reason === 'middlegame_stuck' || trigger.emotion === 'stuck') {
    if (shiroKingSq) pushCircle(shiroKingSq, CIRCLE_COLOR_THREAT, 'king');
    if (arrows[0]) pushCircle(arrows[0].to, ARROW_COLOR_PLAN, 'target');
  } else {
    if (arrows[0]) {
      pushCircle(arrows[0].to, arrows[0].color, arrows[0].isCheck ? 'king' : 'target');
    }
    if (hangingSquares.length > 0) {
      pushCircle(hangingSquares[0], CIRCLE_COLOR_TARGET, 'target');
    } else if (enemyKingSq && facet === 'YANDERE_BERSERK') {
      pushCircle(enemyKingSq, CIRCLE_COLOR_KING, 'king');
    }
  }

  return {
    shouldSketch: arrows.length > 0,
    reason: trigger.reason,
    emotion: trigger.emotion,
    labelVi: trigger.labelVi,
    arrows,
    circles,
    tag: formatArrowDrawnTag(arrows),
    summaryPvSan: sanSeq.join(' → '),
  };
}

/**
 * Generates 1–2 concise Chess.com-style intent arrows + target circles
 * (kept backward compatible for existing callers & unit tests).
 */
export function buildIntentArrowsFromPosition(opts: {
  fen: string;
  shiroColor: Color;
  facet: ShiroFacet;
  planMovesUci?: string[];
  fallbackMovesUci?: string[];
  hangingSquares?: Square[];
  allowDecoy?: boolean;
  alwaysShowIntent?: boolean;
  rng?: () => number;
}): { arrows: TacticalArrow[]; circles: SquareCircle[]; tag: string } {
  const arrows: TacticalArrow[] = [];
  const circles: SquareCircle[] = [];
  const seenEdges = new Set<string>();
  const rng = opts.rng ?? Math.random;

  let chess: Chess | null = null;
  try {
    chess = new Chess(opts.fen);
  } catch {
    chess = null;
  }

  const enemyColor: Color = opts.shiroColor === 'w' ? 'b' : 'w';
  const enemyKingSq = chess ? findKingSquare(chess, enemyColor) : null;
  const shiroMoves = chess ? getSideMovesForIntent(chess, opts.shiroColor) : [];

  const pushArrow = (from: string, to: string, color: string, kind: IntentArrowKind, dashed = false) => {
    if (!isValidSquare(from) || !isValidSquare(to) || from === to) return false;
    if (arrows.length >= 2) return false;
    const edge = `${from}->${to}`;
    if (seenEdges.has(edge)) return false;
    seenEdges.add(edge);
    arrows.push({ from, to, color, kind, dashed });
    return true;
  };

  const pushCircle = (sq: string, color: string, kind: 'target' | 'king') => {
    if (!isValidSquare(sq)) return;
    if (circles.length >= 2) return;
    if (circles.some((c) => c.square === sq)) return;
    circles.push({ square: sq, color, kind });
  };

  const cleanPlan = [
    ...(opts.planMovesUci || []),
    ...(opts.fallbackMovesUci || []),
  ].filter((u) => typeof u === 'string' && u.length >= 4);

  if (cleanPlan.length > 0) {
    const first = cleanPlan[0].slice(0, 4);
    const f1 = first.slice(0, 2);
    const t1 = first.slice(2, 4);
    const isKingHunt = Boolean(enemyKingSq && t1 === enemyKingSq);
    const color =
      opts.facet === 'YANDERE_BERSERK' || isKingHunt ? ARROW_COLOR_YANDERE : ARROW_COLOR_PLAN;
    const kind: IntentArrowKind =
      opts.facet === 'YANDERE_BERSERK' || isKingHunt ? 'yandere' : 'plan';
    pushArrow(f1, t1, color, kind, false);
    if (isValidSquare(t1)) {
      pushCircle(t1, color, isKingHunt ? 'king' : 'target');
    }
  } else if (opts.alwaysShowIntent && shiroMoves.length > 0) {
    const lead = pickBestDevelopingMove(shiroMoves);
    if (lead) {
      const color = opts.facet === 'YANDERE_BERSERK' ? ARROW_COLOR_YANDERE : ARROW_COLOR_PLAN;
      pushArrow(lead.from, lead.to, color, opts.facet === 'YANDERE_BERSERK' ? 'yandere' : 'plan', false);
      pushCircle(lead.to, color, 'target');
    }
  }

  if (opts.facet === 'YANDERE_BERSERK' && enemyKingSq) {
    if (cleanPlan.length >= 2) {
      const f2 = cleanPlan[1].slice(0, 2);
      const t2 = cleanPlan[1].slice(2, 4);
      pushArrow(f2, t2, ARROW_COLOR_YANDERE, 'yandere', false);
    } else if (arrows.length === 1) {
      const anchor = arrows[0].to;
      if (anchor !== enemyKingSq) {
        pushArrow(anchor, enemyKingSq, ARROW_COLOR_YANDERE, 'yandere', true);
      }
    }
    pushCircle(enemyKingSq, CIRCLE_COLOR_KING, 'king');
  } else if (opts.hangingSquares && opts.hangingSquares.length > 0) {
    const targetSq = opts.hangingSquares[0];
    pushCircle(targetSq, CIRCLE_COLOR_TARGET, 'target');
    if (cleanPlan.length >= 2 && arrows.length < 2) {
      pushArrow(cleanPlan[1].slice(0, 2), cleanPlan[1].slice(2, 4), ARROW_COLOR_PLAN, 'plan', true);
    }
  } else if (opts.facet === 'TRICKSTER' && opts.allowDecoy !== false && shiroMoves.length > 0 && rng() < 0.72) {
    const alt = shiroMoves.find((m) => !seenEdges.has(`${m.from}->${m.to}`) && (m.piece === 'n' || m.piece === 'b' || m.piece === 'p'));
    if (alt) {
      pushArrow(alt.from, alt.to, ARROW_COLOR_DECOY, 'decoy', true);
    }
  } else if (cleanPlan.length >= 2 && arrows.length < 2) {
    pushArrow(cleanPlan[1].slice(0, 2), cleanPlan[1].slice(2, 4), ARROW_COLOR_PLAN, 'plan', true);
  }

  return {
    arrows,
    circles,
    tag: formatArrowDrawnTag(arrows),
  };
}

export function formatArrowDrawnTag(arrows: Array<{ from: string; to: string }>): string {
  if (!arrows || arrows.length === 0) return '';
  const a0 = arrows[0];
  if (!a0.from || !a0.to) return '';
  return `[ARROW_DRAWN: ${a0.from}->${a0.to}]`;
}
