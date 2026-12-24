import { Chess, Color, Square } from 'chess.js';
import type { ShiroFacet } from './shiroFacetsPlan';

export type IntentArrowKind = 'plan' | 'yandere' | 'decoy' | 'player';

export interface TacticalArrow {
  from: Square;
  to: Square;
  color: string;
  dashed?: boolean;
  kind: IntentArrowKind;
}

export interface SquareCircle {
  square: Square;
  color: string;
  kind: 'target' | 'king' | 'player';
}

export const ARROW_ENABLE_CLOCK_SEC = 45;
export const ARROW_AUTO_DISABLE_CLOCK_SEC = 35;

export const ARROW_COLOR_PLAN = '#F59E0B'; // Classic Chess.com orange
export const ARROW_COLOR_YANDERE = '#EF4444'; // Crimson hunt arrow
export const ARROW_COLOR_DECOY = '#A78BFA'; // Trickster bluff / decoy arrow
export const ARROW_COLOR_PLAYER = '#F59E0B'; // Player right-click arrow
export const CIRCLE_COLOR_TARGET = '#F59E0B';
export const CIRCLE_COLOR_KING = '#EF4444';

const FILES = 'abcdefgh';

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
  steps = 12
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
  const arc = Math.min(26, len * 0.08);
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

/**
 * Safely return legal moves for `targetColor` even when it is currently the opponent's turn
 * (so Shiro can sketch arrows showing her intended threats/development while the player thinks).
 */
function getSideMovesForIntent(chess: Chess, targetColor: Color) {
  if (chess.turn() === targetColor) {
    return chess.moves({ verbose: true });
  }
  const parts = chess.fen().split(' ');
  if (parts.length < 4) return [];
  parts[1] = targetColor;
  parts[3] = '-'; // clear en-passant square to keep flipped position valid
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
  const centerCore = new Set(['e4', 'd4', 'e5', 'd5']);
  const semiCenter = new Set(['c4', 'c5', 'f3', 'f6', 'c3', 'c6']);
  let best = moves[0];
  let bestScore = -999;
  for (const m of moves) {
    let sc = 0;
    if (m.captured) sc += 5;
    if (m.san.includes('+')) sc += 4;
    if (m.san.includes('#')) sc += 20;
    if (m.piece === 'p' && centerCore.has(m.to)) sc += 6;
    else if (m.piece === 'p' && semiCenter.has(m.to)) sc += 4.5;
    if ((m.piece === 'n' || m.piece === 'b') && (semiCenter.has(m.to) || centerCore.has(m.to))) sc += 5.5;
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
 * Generates 1–2 concise Chess.com-style intent arrows + target circles
 * from Short-Horizon Plan (<=3 ply), fallback candidate moves, Caissa-Lite hanging targets, and Shiro's facet.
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

  // 1) Primary Short-Horizon Plan arrow (<=3 ply) or fallback candidate move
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

  // 2) Secondary arrow: king hunt pressure (Yandere), hanging piece circle, or Trickster decoy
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
