import { Chess, Move, PieceSymbol, Color, Square } from 'chess.js';

export type GamePhase = 'OPENING' | 'MIDDLEGAME' | 'ENDGAME';

export type MoveClassificationCode =
  | '!!'
  | '!'
  | '📖'
  | '★'
  | '✓'
  | '👍'
  | '✖'
  | '?!'
  | '?'
  | '??'
  | '□';

export interface MoveClassification {
  sym: MoveClassificationCode;
  labelVi: string;
  color: string;
  accuracy: number;
  epLoss: number;
  cpLoss: number;
}

export interface TacticalMotif {
  type:
    | 'CHECKMATE'
    | 'FORK'
    | 'PIN'
    | 'SKEWER'
    | 'DISCOVERED_CHECK'
    | 'HANGING_CAPTURE'
    | 'UNDERPROMOTION'
    | 'PROMOTION'
    | 'KING_HUNT'
    | 'SACRIFICE'
    | 'CASTLE'
    | 'QUIET_CRUSH';
  labelVi: string;
  weight: number;
}

export interface EngineCandidate {
  move: Move;
  uci: string;
  san: string;
  evalWhite: number; // In pawns from White's perspective (+ favors White)
  myEval: number; // In pawns from side-to-move perspective
  mate: number | null; // Mate in N from White perspective (+ White mates, - Black mates)
  myMate: number | null; // Mate in N from side-to-move perspective
  pv: string[]; // UCI PV line
  motifs: TacticalMotif[];
  seeGain: number;
  leavesHanging: boolean;
}

export interface PositionAnalysis {
  fen: string;
  phase: GamePhase;
  tension: number;
  evalWhite: number;
  mate: number | null;
  candidates: EngineCandidate[];
  hangingSquares: { square: Square; piece: PieceSymbol; color: Color; value: number }[];
  threatMoveSan: string | null;
}

export const PIECE_VALUES: Record<PieceSymbol, number> = {
  p: 100,
  n: 320,
  b: 330,
  r: 500,
  q: 950,
  k: 20000,
};

export const PIECE_NAMES_VI: Record<PieceSymbol, string> = {
  p: 'Tốt',
  n: 'Mã',
  b: 'Tượng',
  r: 'Xe',
  q: 'Hậu',
  k: 'Vua',
};

const CENTER_SQUARES = new Set<string>(['d4', 'e4', 'd5', 'e5']);
const EXTENDED_CENTER = new Set<string>([
  'c3', 'd3', 'e3', 'f3', 'c4', 'd4', 'e4', 'f4',
  'c5', 'd5', 'e5', 'f5', 'c6', 'd6', 'e6', 'f6',
]);

// PeSTO-inspired Piece-Square Tables (Rank 8 down to Rank 1 for White)
const PST_MG: Record<PieceSymbol, number[]> = {
  p: [
     0,   0,   0,   0,   0,   0,  0,   0,
    78,  83,  86,  73, 102,  82, 85,  90,
     7,  29,  21,  44,  40,  31, 44,   7,
   -17,  16,  -2,  15,  14,   0, 15, -13,
   -26,   3,  10,   9,   6,   1,  0, -23,
   -22,   9,   5, -11, -10,  -2,  3, -19,
   -31,   8,  -7, -37, -36, -14,  3, -31,
     0,   0,   0,   0,   0,   0,  0,   0,
  ],
  n: [
   -66, -53, -75, -75, -10, -55, -58, -70,
    -3,  -6, 100, -36,   4,  62,  -4, -14,
    10,  67,   1,  74,  73,  27,  62,  -2,
    24,  24,  45,  37,  33,  41,  25,  17,
    -1,   5,  31,  21,  22,  35,   2,   0,
   -18,  10,  13,  22,  18,  15,  11, -14,
   -23, -15,   2,   0,   2,   0, -23, -20,
   -74, -23, -26, -24, -19, -35, -22, -69,
  ],
  b: [
   -29,   4, -82, -37, -25, -42,   7,  -8,
   -26,  16, -18, -13,  30,  59,  18, -47,
   -16,  37,  43,  40,  35,  50,  37,  -2,
    -4,   5,  19,  50,  37,  37,   7,  -2,
    -6,  13,  13,  26,  34,  12,  10,   4,
     0,  15,  15,  15,  14,  27,  18,  10,
     4,  15,  16,   0,   7,  21,  33,   1,
   -33,  -3, -14, -21, -13, -12, -39, -21,
  ],
  r: [
    32,  42,  32,  51,  63,   9,  31,  43,
    27,  32,  58,  62,  80,  67,  26,  44,
    -5,  19,  26,  36,  17,  45,  61,  16,
   -24, -11,   7,  26,  24,  35,  -8, -20,
   -36, -26, -12,  -1,   9,  -7,   6, -23,
   -45, -25, -16, -17,   3,   0,  -5, -33,
   -44, -16, -20,  -9,  -1,  11,  -6, -71,
   -19, -13,   1,  17,  16,   7, -37, -26,
  ],
  q: [
   -28,   0,  29,  12,  59,  44,  43,  45,
   -24, -39,  -5,   1, -16,  57,  28,  54,
   -13, -17,   7,   8,  29,  56,  47,  57,
   -27, -27, -16, -16,  -1,  17,  -2,   1,
    -9, -26,  -9, -10,  -2,  -4,   3,  -3,
   -14,   2, -11,  -2,  -5,   2,  14,   5,
   -35,  -8,  11,   2,   8,  15,  -3,   1,
    -1, -18,  -9,  10, -15, -25, -31, -50,
  ],
  k: [
   -65,  23,  16, -15, -56, -34,   2,  13,
    29,  -1, -20,  -7,  -8,  -4, -38, -29,
    -9,  24,   2, -16, -20,   6,  22, -22,
   -17, -20, -12, -27, -30, -25, -14, -36,
   -49,  -1, -27, -39, -46, -44, -33, -51,
   -14, -14, -22, -46, -44, -30, -15, -27,
     1,   7,  -8, -64, -43, -16,   9,   8,
   -15,  36,  12, -54,   8, -28,  24,  14,
  ],
};

const PST_EG_KING = [
  -50, -30, -20, -10, -10, -20, -30, -50,
  -30, -10,  10,  20,  20,  10, -10, -30,
  -20,  10,  25,  35,  35,  25,  10, -20,
  -10,  20,  35,  45,  45,  35,  20, -10,
  -10,  20,  35,  45,  45,  35,  20, -10,
  -20,  10,  25,  35,  35,  25,  10, -20,
  -30, -10,  10,  20,  20,  10, -10, -30,
  -50, -30, -20, -10, -10, -20, -30, -50,
];

export function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export function moveToUci(m: Move): string {
  return `${m.from}${m.to}${m.promotion || ''}`;
}

export function detectGamePhase(chess: Chess): GamePhase {
  const board = chess.board();
  let nonPawnMaterial = 0;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.type !== 'p' && cell.type !== 'k') {
        nonPawnMaterial += PIECE_VALUES[cell.type];
      }
    }
  }
  if (nonPawnMaterial <= 2600) return 'ENDGAME';
  if (chess.moveNumber() <= 10 && nonPawnMaterial >= 5200) return 'OPENING';
  return 'MIDDLEGAME';
}

export function computeBoardTension(chess: Chess): number {
  const moves = chess.moves({ verbose: true });
  let captures = 0;
  let checks = 0;
  for (const m of moves) {
    if (m.captured) captures++;
    if (m.san.includes('+') || m.san.includes('#')) checks++;
  }
  return clamp((captures * 1.55 + checks * 1.25) / 14.0 + Math.min(1.0, Math.max(1, moves.length) / 40.0) * 0.35, 0, 1);
}

/**
 * Expected Points model calibrated to Lichess / WintrCat / Chess.com
 */
export function expectedPoints(evalPawns: number, mate: number | null = null): number {
  if (mate !== null) {
    if (mate > 0) return Math.max(0.96, 1.0 - 0.002 * Math.min(15, Math.abs(mate)));
    return Math.min(0.04, 0.002 * Math.min(15, Math.abs(mate)));
  }
  return 1.0 / (1.0 + Math.exp(-0.368208 * clamp(evalPawns, -15, 15)));
}

export function computeMoveAccuracy(epBefore: number, epAfter: number): number {
  const winPctLost = Math.max(0, (epBefore - epAfter) * 100.0);
  const acc = 103.1668 * Math.exp(-0.04354 * winPctLost) - 3.1669;
  return clamp(acc, 0, 100);
}

/**
 * Fast attack detection helper using chess.js `attackers` / move generation
 */
export function getSquareAttackers(chess: Chess, square: Square, byColor: Color): { square: Square; type: PieceSymbol }[] {
  const atkSquares = chess.attackers(square, byColor);
  const out: { square: Square; type: PieceSymbol }[] = [];
  for (const sq of atkSquares) {
    const p = chess.get(sq);
    if (p) out.push({ square: sq, type: p.type });
  }
  return out;
}

export function isSquareThreatened(chess: Chess, square: Square, defenderColor: Color): boolean {
  const p = chess.get(square);
  if (!p || p.type === 'k' || p.color !== defenderColor) return false;
  const enemy: Color = defenderColor === 'w' ? 'b' : 'w';
  const attackers = getSquareAttackers(chess, square, enemy);
  if (attackers.length === 0) return false;
  const defenders = getSquareAttackers(chess, square, defenderColor);
  if (defenders.length === 0) return true;
  const minAtk = Math.min(...attackers.map((a) => PIECE_VALUES[a.type]));
  return minAtk < PIECE_VALUES[p.type];
}

/**
 * Static Exchange Evaluation (SEE) approximation on target square (depth-bounded to prevent stalls)
 */
export function computeSEE(chess: Chess, move: Move, depth = 0): number {
  if (!move.captured && !move.promotion) return 0;
  let gain0 = move.captured ? PIECE_VALUES[move.captured] : 0;
  if (move.promotion) gain0 += PIECE_VALUES[move.promotion] - PIECE_VALUES.p;
  if (depth >= 4) return gain0;

  const targetSq = move.to;
  let applied: Move | null = null;
  try {
    applied = chess.move({ from: move.from, to: move.to, promotion: move.promotion });
  } catch {
    return gain0;
  }
  if (!applied) return gain0;

  try {
    const recaps = chess
      .moves({ verbose: true })
      .filter((m) => m.to === targetSq && Boolean(m.captured));

    if (recaps.length === 0) return gain0;

    recaps.sort((a, b) => PIECE_VALUES[a.piece] - PIECE_VALUES[b.piece]);
    const oppGain = computeSEE(chess, recaps[0], depth + 1);
    return gain0 - Math.max(0, oppGain);
  } finally {
    chess.undo();
  }
}

export function leavesPieceHanging(chess: Chess, move: Move): boolean {
  const us = chess.turn();
  const moverVal = PIECE_VALUES[move.piece];
  const capturedVal = move.captured ? PIECE_VALUES[move.captured] : 0;

  const sim = new Chess(chess.fen());
  try {
    sim.move({ from: move.from, to: move.to, promotion: move.promotion });
  } catch {
    return false;
  }

  // Direct recapture check on destination square
  if (moverVal - capturedVal >= 180) {
    const seeBack = sim
      .moves({ verbose: true })
      .filter((m) => m.to === move.to && Boolean(m.captured))
      .reduce((mx, m) => Math.max(mx, computeSEE(sim, m)), 0);
    if (seeBack - capturedVal >= 180) return true;
  }

  // Check if any high-value piece >= Knight was left newly undefended
  const enemyCaps = sim.moves({ verbose: true }).filter((m) => Boolean(m.captured) && m.to !== move.to);
  for (const cap of enemyCaps) {
    if (!cap.captured) continue;
    const vVal = PIECE_VALUES[cap.captured];
    if (vVal - capturedVal >= 220) {
      const wasAlreadyThreatened = isSquareThreatened(chess, cap.to, us);
      if (!wasAlreadyThreatened && computeSEE(sim, cap) - capturedVal >= 200) {
        return true;
      }
    }
  }
  return false;
}

export function findHangingPieces(chess: Chess): { square: Square; piece: PieceSymbol; color: Color; value: number }[] {
  const out: { square: Square; piece: PieceSymbol; color: Color; value: number }[] = [];
  const board = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (!cell || cell.type === 'k') continue;
      if (isSquareThreatened(chess, cell.square, cell.color)) {
        out.push({
          square: cell.square,
          piece: cell.type,
          color: cell.color,
          value: PIECE_VALUES[cell.type],
        });
      }
    }
  }
  return out.sort((a, b) => b.value - a.value);
}

/**
 * Evaluate static position in centipawns from White's perspective
 */
export function evaluateBoardCp(chess: Chess): number {
  if (chess.isCheckmate()) {
    return chess.turn() === 'w' ? -100000 : 100000;
  }
  if (chess.isDraw() || chess.isStalemate() || chess.isThreefoldRepetition() || chess.isInsufficientMaterial()) {
    return 0;
  }

  const board = chess.board();
  let mgScore = 0;
  let egScore = 0;
  let phaseWeight = 0;
  let wBishops = 0;
  let bBishops = 0;
  const wPawnFiles = new Uint8Array(8);
  const bPawnFiles = new Uint8Array(8);
  let wKingSq: [number, number] | null = null;
  let bKingSq: [number, number] | null = null;

  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (!cell) continue;
      const sign = cell.color === 'w' ? 1 : -1;
      const idx = cell.color === 'w' ? r * 8 + c : (7 - r) * 8 + c;
      const val = PIECE_VALUES[cell.type];

      if (cell.type === 'b') {
        if (cell.color === 'w') wBishops++;
        else bBishops++;
        phaseWeight += 1;
      } else if (cell.type === 'n') {
        phaseWeight += 1;
      } else if (cell.type === 'r') {
        phaseWeight += 2;
      } else if (cell.type === 'q') {
        phaseWeight += 4;
      } else if (cell.type === 'p') {
        if (cell.color === 'w') wPawnFiles[c]++;
        else bPawnFiles[c]++;
      } else if (cell.type === 'k') {
        if (cell.color === 'w') wKingSq = [r, c];
        else bKingSq = [r, c];
      }

      const pstMg = PST_MG[cell.type][idx];
      const pstEg = cell.type === 'k' ? PST_EG_KING[idx] : pstMg;
      mgScore += sign * (val + pstMg);
      egScore += sign * (val + pstEg);
    }
  }

  // Bishop pair bonus
  if (wBishops >= 2) {
    mgScore += 32;
    egScore += 48;
  }
  if (bBishops >= 2) {
    mgScore -= 32;
    egScore -= 48;
  }

  // Pawn structure: doubled pawns & passed pawns & rooks on open files
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (!cell) continue;
      if (cell.type === 'r') {
        const ownPawns = cell.color === 'w' ? wPawnFiles[c] : bPawnFiles[c];
        const oppPawns = cell.color === 'w' ? bPawnFiles[c] : wPawnFiles[c];
        const sign = cell.color === 'w' ? 1 : -1;
        if (ownPawns === 0 && oppPawns === 0) {
          mgScore += sign * 24;
          egScore += sign * 18;
        } else if (ownPawns === 0) {
          mgScore += sign * 12;
        }
      } else if (cell.type === 'p') {
        const sign = cell.color === 'w' ? 1 : -1;
        const ownFiles = cell.color === 'w' ? wPawnFiles : bPawnFiles;
        const oppFiles = cell.color === 'w' ? bPawnFiles : wPawnFiles;
        if (ownFiles[c] > 1) {
          mgScore -= sign * 12;
          egScore -= sign * 18;
        }
        // Simple passed pawn heuristic
        const leftOpp = c > 0 ? oppFiles[c - 1] : 0;
        const rightOpp = c < 7 ? oppFiles[c + 1] : 0;
        if (oppFiles[c] === 0 && leftOpp === 0 && rightOpp === 0) {
          const advance = cell.color === 'w' ? 7 - r : r;
          const bonus = [0, 8, 14, 24, 42, 70, 115, 0][advance] || 0;
          mgScore += sign * Math.round(bonus * 0.55);
          egScore += sign * bonus;
        }
      }
    }
  }

  // King safety pawn shield in middlegame
  const evalKingShield = (ksq: [number, number] | null, color: Color): number => {
    if (!ksq) return 0;
    const [kr, kc] = ksq;
    let shield = 0;
    const shieldRow = color === 'w' ? kr - 1 : kr + 1;
    if (shieldRow >= 0 && shieldRow < 8) {
      for (let dc = -1; dc <= 1; dc++) {
        const fc = kc + dc;
        if (fc >= 0 && fc < 8) {
          const p = board[shieldRow][fc];
          if (p && p.type === 'p' && p.color === color) shield += 14;
          else shield -= 9;
        }
      }
    }
    // Exposed king in center during middlegame
    if ((color === 'w' && kr < 6) || (color === 'b' && kr > 1)) {
      shield -= 22;
    }
    return shield;
  };

  mgScore += evalKingShield(wKingSq, 'w') - evalKingShield(bKingSq, 'b');

  // Taper between MG and EG
  const mgPhase = Math.min(24, phaseWeight);
  const egPhase = 24 - mgPhase;
  const tapered = Math.round((mgScore * mgPhase + egScore * egPhase) / 24);
  return tapered;
}

function orderMoves(moves: Move[]): Move[] {
  return moves.sort((a, b) => {
    let sa = 0;
    let sb = 0;
    if (a.captured) sa += 10 * PIECE_VALUES[a.captured] - PIECE_VALUES[a.piece];
    if (b.captured) sb += 10 * PIECE_VALUES[b.captured] - PIECE_VALUES[b.piece];
    if (a.promotion) sa += PIECE_VALUES[a.promotion];
    if (b.promotion) sb += PIECE_VALUES[b.promotion];
    if (a.san.includes('#')) sa += 50000;
    if (b.san.includes('#')) sb += 50000;
    if (a.san.includes('+')) sa += 65;
    if (b.san.includes('+')) sb += 65;
    if (CENTER_SQUARES.has(a.to)) sa += 18;
    if (CENTER_SQUARES.has(b.to)) sb += 18;
    return sb - sa;
  });
}

function quiescence(chess: Chess, alpha: number, beta: number, qDepth: number, nodes: { count: number }): number {
  nodes.count++;
  const turnSign = chess.turn() === 'w' ? 1 : -1;
  const standPat = turnSign * evaluateBoardCp(chess);

  if (standPat >= beta) return beta;
  if (alpha < standPat) alpha = standPat;
  if (qDepth <= 0 || nodes.count > 2600) return alpha;

  const caps = orderMoves(
    chess.moves({ verbose: true }).filter((m) => Boolean(m.captured) || Boolean(m.promotion))
  ).slice(0, 6);

  for (const m of caps) {
    const capVal = m.captured ? PIECE_VALUES[m.captured] : 0;
    if (!m.promotion && standPat + capVal + 160 < alpha) continue;

    chess.move(m);
    const score = -quiescence(chess, -beta, -alpha, qDepth - 1, nodes);
    chess.undo();

    if (score >= beta) return beta;
    if (score > alpha) alpha = score;
  }
  return alpha;
}

function negamax(
  chess: Chess,
  depth: number,
  alpha: number,
  beta: number,
  ply: number,
  nodes: { count: number; aborted?: boolean; deadlineMs?: number },
  maxNodes: number
): { score: number; pv: string[] } {
  nodes.count++;
  if (nodes.deadlineMs !== undefined && (nodes.count & 63) === 0 && performance.now() >= nodes.deadlineMs) {
    nodes.aborted = true;
  }
  if (nodes.aborted) {
    return { score: (chess.turn() === 'w' ? 1 : -1) * evaluateBoardCp(chess), pv: [] };
  }
  if (chess.isCheckmate()) {
    return { score: -90000 + ply * 100, pv: [] };
  }
  if (chess.isDraw() || chess.isStalemate() || chess.isThreefoldRepetition() || chess.isInsufficientMaterial()) {
    return { score: 0, pv: [] };
  }
  if (depth <= 0 || nodes.count >= maxNodes) {
    return { score: quiescence(chess, alpha, beta, 2, nodes), pv: [] };
  }

  const moves = orderMoves(chess.moves({ verbose: true }));
  if (moves.length === 0) {
    return { score: chess.inCheck() ? -90000 + ply * 100 : 0, pv: [] };
  }

  let bestScore = -Infinity;
  let bestPv: string[] = [];
  const moveLimit = ply >= 2 ? 12 : 20;

  for (let i = 0; i < Math.min(moves.length, moveLimit); i++) {
    const m = moves[i];
    chess.move(m);
    const res = negamax(chess, depth - 1, -beta, -alpha, ply + 1, nodes, maxNodes);
    chess.undo();

    const sc = -res.score;
    if (sc > bestScore) {
      bestScore = sc;
      bestPv = [moveToUci(m), ...res.pv];
    }
    if (sc > alpha) alpha = sc;
    if (alpha >= beta) break;
    if (nodes.count >= maxNodes || nodes.aborted) break;
  }

  return { score: bestScore, pv: bestPv };
}

export function extractTacticalMotifs(
  chess: Chess,
  move: Move,
  myEvalAfter: number,
  myMate: number | null,
  bestEvalMy?: number
): TacticalMotif[] {
  const motifs: TacticalMotif[] = [];
  const us = chess.turn();
  const enemy: Color = us === 'w' ? 'b' : 'w';
  const seeGain = move.captured ? computeSEE(chess, move) : 0;

  if (myMate !== null && myMate > 0) {
    motifs.push({
      type: 'CHECKMATE',
      labelVi: myMate === 1 ? 'Chiếu hết tức thì' : `Ép chiếu hết trong ${myMate} nước`,
      weight: 10,
    });
  }

  const sim = new Chess(chess.fen());
  try {
    sim.move({ from: move.from, to: move.to, promotion: move.promotion });
  } catch {
    return motifs;
  }

  if (sim.isCheckmate() && !motifs.some((m) => m.type === 'CHECKMATE')) {
    motifs.push({ type: 'CHECKMATE', labelVi: 'Chiếu hết!', weight: 10 });
  }

  if (move.promotion) {
    if (move.promotion !== 'q') {
      motifs.push({
        type: 'UNDERPROMOTION',
        labelVi: `Phong ${PIECE_NAMES_VI[move.promotion]} sỉ nhục`,
        weight: 6.5,
      });
    } else {
      motifs.push({ type: 'PROMOTION', labelVi: 'Phong Hậu', weight: 5 });
    }
  }

  if (move.flags.includes('k') || move.flags.includes('q')) {
    motifs.push({ type: 'CASTLE', labelVi: 'Nhập thành an toàn', weight: 1.2 });
  }

  // Fork detection: mover attacks >= 2 enemy high-value pieces or King + piece
  const moverVal = PIECE_VALUES[move.promotion || move.piece];
  const board = sim.board();
  let highTargets = 0;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (!cell || cell.color !== enemy) continue;
      const attackers = sim.attackers(cell.square, us);
      if (attackers.includes(move.to)) {
        const tVal = PIECE_VALUES[cell.type];
        if (cell.type === 'k' || tVal > moverVal || (tVal >= 320 && sim.attackers(cell.square, enemy).length === 0)) {
          highTargets++;
        }
      }
    }
  }
  if (highTargets >= 2) {
    motifs.push({ type: 'FORK', labelVi: 'Bắt đôi (Fork)', weight: 4.5 });
  }

  // Discovered check / King Hunt
  if (sim.inCheck()) {
    const enemyKing = board.flat().find((c) => c && c.type === 'k' && c.color === enemy);
    const moverDirectlyChecks = enemyKing ? sim.attackers(enemyKing.square, us).includes(move.to) : true;
    if (!moverDirectlyChecks) {
      motifs.push({ type: 'DISCOVERED_CHECK', labelVi: 'Chiếu mở tàn nhẫn', weight: 4.8 });
    } else if (myEvalAfter >= 2.2) {
      motifs.push({ type: 'KING_HUNT', labelVi: 'Săn Vua đối thủ', weight: 3.4 });
    }
  }

  // Pin detection (sliding piece aligns with enemy piece + enemy king/queen)
  const movedType = move.promotion || move.piece;
  if (movedType === 'b' || movedType === 'r' || movedType === 'q') {
    const f0 = move.to.charCodeAt(0) - 97;
    const r0 = parseInt(move.to[1], 10) - 1;
    const dirs: [number, number][] =
      movedType === 'b'
        ? [[1, 1], [1, -1], [-1, 1], [-1, -1]]
        : movedType === 'r'
          ? [[1, 0], [-1, 0], [0, 1], [0, -1]]
          : [[1, 1], [1, -1], [-1, 1], [-1, -1], [1, 0], [-1, 0], [0, 1], [0, -1]];

    let foundPin = false;
    let foundSkewer = false;
    for (const [df, dr] of dirs) {
      let firstEnemy: { type: PieceSymbol; val: number } | null = null;
      for (let step = 1; step < 8; step++) {
        const nf = f0 + df * step;
        const nr = r0 + dr * step;
        if (nf < 0 || nf > 7 || nr < 0 || nr > 7) break;
        const sq = `${String.fromCharCode(97 + nf)}${nr + 1}` as Square;
        const p = sim.get(sq);
        if (!p) continue;
        if (p.color === us) break;
        if (!firstEnemy) {
          firstEnemy = { type: p.type, val: PIECE_VALUES[p.type] };
        } else {
          const secondVal = PIECE_VALUES[p.type];
          if (secondVal > firstEnemy.val && (p.type === 'k' || p.type === 'q' || secondVal >= 500)) {
            foundPin = true;
          } else if (firstEnemy.val > secondVal && firstEnemy.val >= 500 && secondVal >= 320) {
            foundSkewer = true;
          }
          break;
        }
      }
    }
    if (foundPin) motifs.push({ type: 'PIN', labelVi: 'Ghim quân (Pin)', weight: 3.6 });
    if (foundSkewer) motifs.push({ type: 'SKEWER', labelVi: 'Xiên đôi (Skewer)', weight: 3.8 });
  }

  if (move.captured && seeGain >= 180) {
    motifs.push({
      type: 'HANGING_CAPTURE',
      labelVi: `Ăn gọn ${PIECE_NAMES_VI[move.captured]} lời chất`,
      weight: 3.2,
    });
  }

  // Sacrifice detection: leaves material on destination yet eval remains sound (never tag Queen blunders or random winning throws!)
  const simCpLoss = bestEvalMy !== undefined ? Math.max(0, bestEvalMy - myEvalAfter) : 0;
  const maxSacLoss = bestEvalMy !== undefined && bestEvalMy >= 2.5 ? 0.06 : move.piece === 'q' ? 0.08 : 0.14;
  if (
    leavesPieceHanging(chess, move) &&
    (myEvalAfter >= 0.0 || (myMate !== null && myMate > 0)) &&
    (simCpLoss <= maxSacLoss || (myMate !== null && myMate > 0))
  ) {
    motifs.push({ type: 'SACRIFICE', labelVi: 'Thí quân chiến thuật', weight: 5.5 });
  }

  return motifs;
}

/**
 * Multi-PV Search returning top N legal moves ranked accurately (with wall-clock budget guard)
 */
export function analyzePosition(fen: string, depth = 3, multiPv = 5, maxTimeMs = 450): PositionAnalysis {
  const chess = new Chess(fen);
  const phase = detectGamePhase(chess);
  const tension = computeBoardTension(chess);
  const hangingSquares = findHangingPieces(chess);

  const legalMoves = orderMoves(chess.moves({ verbose: true }));
  if (legalMoves.length === 0) {
    const evalCp = evaluateBoardCp(chess);
    const evalW = clamp(evalCp / 100, -15, 15);
    return {
      fen,
      phase,
      tension,
      evalWhite: evalW,
      mate: chess.isCheckmate() ? (chess.turn() === 'w' ? -0 : 0) : null,
      candidates: [],
      hangingSquares,
      threatMoveSan: null,
    };
  }

  const turnSign = chess.turn() === 'w' ? 1 : -1;
  const maxNodesPerMove = depth >= 4 ? 1200 : depth === 3 ? 600 : 280;
  const deadlineMs = performance.now() + Math.max(80, maxTimeMs);
  const scored: EngineCandidate[] = [];

  for (const m of legalMoves) {
    const nodes: { count: number; aborted?: boolean; deadlineMs?: number } = {
      count: 0,
      aborted: false,
      deadlineMs,
    };
    const pastBudget = scored.length >= Math.min(multiPv, legalMoves.length) && performance.now() >= deadlineMs;
    chess.move(m);
    let scoreCp: number;
    let pvLine: string[] = [moveToUci(m)];

    if (chess.isCheckmate()) {
      scoreCp = 90000;
    } else if (chess.isDraw() || chess.isStalemate()) {
      scoreCp = 0;
    } else if (pastBudget) {
      // Fall back to fast static eval once wall-clock budget is reached so Shiro never freezes
      scoreCp = -turnSign * -evaluateBoardCp(chess);
    } else {
      const res = negamax(chess, Math.max(1, depth - 1), -100000, 100000, 1, nodes, maxNodesPerMove);
      scoreCp = -res.score;
      pvLine = [moveToUci(m), ...res.pv];
    }
    chess.undo();

    let myMate: number | null = null;
    if (scoreCp >= 85000) {
      const plies = Math.max(1, Math.round((90000 - scoreCp) / 100) + 1);
      myMate = Math.max(1, Math.ceil(plies / 2));
    } else if (scoreCp <= -85000) {
      const plies = Math.max(1, Math.round((90000 + scoreCp) / 100) + 1);
      myMate = -Math.max(1, Math.ceil(plies / 2));
    }

    const myEval = myMate !== null ? (myMate > 0 ? 15 : -15) : clamp(scoreCp / 100, -15, 15);
    const evalWhite = myEval * turnSign;
    const mateWhite = myMate !== null ? myMate * turnSign : null;

    scored.push({
      move: m,
      uci: moveToUci(m),
      san: m.san,
      evalWhite,
      myEval,
      mate: mateWhite,
      myMate,
      pv: pvLine,
      motifs: [],
      seeGain: m.captured ? computeSEE(chess, m) : 0,
      leavesHanging: false,
    });
  }

  scored.sort((a, b) => {
    const aM = a.myMate !== null ? (a.myMate > 0 ? 1000 - a.myMate : -1000 - a.myMate) : a.myEval;
    const bM = b.myMate !== null ? (b.myMate > 0 ? 1000 - b.myMate : -1000 - b.myMate) : b.myEval;
    return bM - aM;
  });

  const topCands = scored.slice(0, Math.min(multiPv, scored.length));
  const bestMyEval = topCands[0].myEval;
  for (const c of topCands) {
    c.leavesHanging = leavesPieceHanging(chess, c.move);
    c.motifs = extractTacticalMotifs(chess, c.move, c.myEval, c.myMate, bestMyEval);
  }

  // Quick null-move threat detection (if not in check)
  let threatMoveSan: string | null = null;
  if (!chess.inCheck()) {
    const fenParts = fen.split(' ');
    fenParts[1] = chess.turn() === 'w' ? 'b' : 'w';
    fenParts[3] = '-';
    try {
      const nullChess = new Chess(fenParts.join(' '));
      const enemyCaps = orderMoves(nullChess.moves({ verbose: true })).slice(0, 6);
      for (const em of enemyCaps) {
        if (em.san.includes('#')) {
          threatMoveSan = `${em.san} (Chiếu hết)`;
          break;
        }
        if (em.captured && computeSEE(nullChess, em) >= 280) {
          threatMoveSan = em.san;
          break;
        }
      }
    } catch {
      // Invalid null-move FEN (e.g., enemy already in check) -> ignore
    }
  }

  const best = topCands[0];
  return {
    fen,
    phase,
    tension,
    evalWhite: best.evalWhite,
    mate: best.mate,
    candidates: topCands,
    hangingSquares,
    threatMoveSan,
  };
}

/**
 * Chess.com / WintrCat 10-tier Move Classification
 */
export function classifyMove(params: {
  playedUci: string;
  bestEvalMy: number;
  bestMateMy: number | null;
  secondEvalMy: number;
  afterEvalMy: number;
  afterMateMy: number | null;
  bestUci: string;
  legalCount: number;
  isBook?: boolean;
  isSacrifice?: boolean;
}): MoveClassification {
  const {
    playedUci,
    bestEvalMy,
    bestMateMy,
    secondEvalMy,
    afterEvalMy,
    afterMateMy,
    bestUci,
    legalCount,
    isBook = false,
    isSacrifice = false,
  } = params;

  if (isBook) {
    return { sym: '📖', labelVi: 'Khai cuộc chuẩn', color: '#D97706', accuracy: 100, epLoss: 0, cpLoss: 0 };
  }
  if (legalCount === 1) {
    return { sym: '□', labelVi: 'Nước bắt buộc', color: '#94A3B8', accuracy: 100, epLoss: 0, cpLoss: 0 };
  }

  const playedBest = playedUci === bestUci;
  const epBest = expectedPoints(bestEvalMy, bestMateMy);
  const epSecond = expectedPoints(secondEvalMy, null);
  const epAfter = playedBest ? epBest : expectedPoints(afterEvalMy, afterMateMy);
  const epLoss = Math.max(0, epBest - epAfter);
  const epGap = Math.max(0, epBest - epSecond);
  const cpLoss = playedBest ? 0 : Math.max(0, bestEvalMy - afterEvalMy);
  const accuracy = computeMoveAccuracy(epBest, epAfter);

  const mateBrilliantOk =
    (bestMateMy === null && epBest <= 0.92) ||
    (bestMateMy !== null && bestMateMy >= 3 && afterMateMy !== null && afterMateMy >= 3 && epSecond <= 0.8);
  if (isSacrifice && epLoss <= 0.025 && epAfter >= 0.44 && mateBrilliantOk) {
    return { sym: '!!', labelVi: 'Xuất thần', color: '#06B6D4', accuracy, epLoss, cpLoss };
  }
  if ((playedBest || epLoss <= 0.008) && epGap >= 0.16 && epAfter >= 0.25 && epAfter <= 0.92 && legalCount >= 3) {
    return { sym: '!', labelVi: 'Xuất sắc', color: '#3B82F6', accuracy, epLoss, cpLoss };
  }
  if (playedBest || epLoss <= 0.008) {
    return { sym: '★', labelVi: 'Tốt nhất', color: '#10B981', accuracy, epLoss, cpLoss };
  }
  if (epLoss <= 0.025) {
    return { sym: '✓', labelVi: 'Tuyệt vời', color: '#84CC16', accuracy, epLoss, cpLoss };
  }
  if (epLoss <= 0.055) {
    return { sym: '👍', labelVi: 'Tốt', color: '#65A30D', accuracy, epLoss, cpLoss };
  }
  const missedMate = bestMateMy !== null && bestMateMy > 0 && (afterMateMy === null || afterMateMy <= 0);
  const missedWin = epBest >= 0.76 && epGap >= 0.14 && epLoss >= 0.09 && epAfter <= 0.62;
  if (missedMate || missedWin) {
    return { sym: '✖', labelVi: 'Bỏ lỡ cơ hội', color: '#F43F5E', accuracy, epLoss, cpLoss };
  }
  if (afterMateMy !== null && afterMateMy < 0 && (bestMateMy === null || bestMateMy >= 0)) {
    return { sym: '??', labelVi: 'Ngớ ngẩn', color: '#EF4444', accuracy, epLoss, cpLoss };
  }
  if (epLoss <= 0.105) {
    return { sym: '?!', labelVi: 'Hơi yếu', color: '#EAB308', accuracy, epLoss, cpLoss };
  }
  if (epLoss <= 0.20) {
    return { sym: '?', labelVi: 'Sai lầm', color: '#F97316', accuracy, epLoss, cpLoss };
  }
  return { sym: '??', labelVi: 'Ngớ ngẩn', color: '#EF4444', accuracy, epLoss, cpLoss };
}

export function scorePositionalPrior(chess: Chess, move: Move, phase: GamePhase): number {
  let bonus = 0;
  const fromRank = parseInt(move.from[1], 10);
  const toRank = parseInt(move.to[1], 10);
  const us = chess.turn();
  const backRank = us === 'w' ? 1 : 8;
  const advance = us === 'w' ? toRank - fromRank : fromRank - toRank;

  if (move.flags.includes('k') || move.flags.includes('q')) bonus += 0.55;
  if (phase === 'OPENING') {
    if ((move.piece === 'n' || move.piece === 'b') && fromRank === backRank && advance > 0) bonus += 0.45;
    if (CENTER_SQUARES.has(move.to)) bonus += 0.32;
    else if (EXTENDED_CENTER.has(move.to)) bonus += 0.16;
    if (move.piece === 'q' && chess.moveNumber() <= 6 && !move.captured) bonus -= 0.35;
  } else if (phase === 'MIDDLEGAME') {
    if (EXTENDED_CENTER.has(move.to)) bonus += 0.16;
    if (move.captured || move.san.includes('+')) bonus += 0.22;
  } else {
    if ((move.piece === 'p' || move.piece === 'k') && advance > 0) bonus += 0.32;
  }
  if (advance < 0 && (move.piece === 'n' || move.piece === 'b' || move.piece === 'q') && !isSquareThreatened(chess, move.from, us)) {
    bonus -= 0.3;
  }
  return bonus;
}

/**
 * Phát hiện nước chủ động đổi Hậu cầu an khi bàn cờ vẫn còn nhiều quân.
 */
export function isQueenTradeOffer(chess: Chess, move: Move): boolean {
  if (move.piece !== 'q' || move.captured !== 'q') return false;
  let otherPieces = 0;
  const board = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.type !== 'p' && cell.type !== 'k' && cell.type !== 'q') {
        otherPieces++;
      }
    }
  }
  return otherPieces >= 4;
}

/**
 * Bộ lọc Gambit & King-Hunt Bias trên Top-4 ứng viên tự nhiên của Maia3-79M:
 * - Cộng điểm cho thí Tốt/quân mở cột, chiếu Vua, bắt đôi, ghim, đẩy Tốt phá thành Vua.
 * - Trừ điểm đổi Hậu cầu an (trừ chiếu hết / thắng lớn).
 * - Tilt cao (>= 7, Yandere Berserk): càng ưu tiên đòn thí quân mạo hiểm săn Vua.
 * - Confidence quá cao (>= 8, Autopilot): tự mãn đi nhanh, giảm tính toán săn Vua sâu.
 */
export function scoreGambitKingHuntBias(params: {
  chess: Chess;
  move: Move;
  myEval: number;
  bestEval: number;
  myMate?: number | null;
  isSoundSac?: boolean;
  tilt?: number;
  confidence?: number;
}): { bonus: number; isGambitOrHunt: boolean; tagVi: string } {
  const { chess, move, myEval, bestEval, myMate = null, isSoundSac = false, tilt = 0, confidence = 5 } = params;
  const us = chess.turn();
  const enemy = us === 'w' ? 'b' : 'w';
  let bonus = 0;
  let isGambitOrHunt = false;
  let tagVi = '';

  const sim = new Chess(chess.fen());
  const played = sim.move(move);
  const givesCheck = Boolean(played && sim.inCheck());
  if (givesCheck) {
    bonus += 0.38;
    isGambitOrHunt = true;
    tagVi = 'Chiếu Săn Vua';
  }

  const evDip = Math.max(0, bestEval - myEval);
  if (isSoundSac) {
    bonus += tilt >= 7 ? 0.62 : 0.44;
    isGambitOrHunt = true;
    tagVi = tilt >= 7 ? 'Thí quân Yandere' : 'Gambit Thí quân';
  } else if (chess.moveNumber() <= 12 && move.piece === 'p') {
    const fileIdx = move.to.charCodeAt(0) - 97;
    const rankNum = parseInt(move.to[1], 10);
    const relRank = us === 'w' ? rankNum - 1 : 8 - rankNum;
    if (relRank >= 3 && relRank <= 4 && fileIdx >= 1 && evDip <= 1.25) {
      const attackedByEnemy = sim.attackers(move.to, enemy).length > 0;
      const defendedByUs = sim.attackers(move.to, us).length > 0;
      if (attackedByEnemy && !defendedByUs) {
        bonus += 0.48;
        isGambitOrHunt = true;
        tagVi = 'Tặng Tốt Gambit';
      } else if (fileIdx >= 5) {
        bonus += 0.22;
      }
    }
  }

  // Pawn storm / áp sát Vua đối thủ
  const eBoard = chess.board();
  let ekF = -1;
  let ekR = -1;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = eBoard[r][c];
      if (cell && cell.color === enemy && cell.type === 'k') {
        ekF = c;
        ekR = 7 - r;
      }
    }
  }
  if (ekF >= 0) {
    const mF = move.to.charCodeAt(0) - 97;
    const mR = parseInt(move.to[1], 10) - 1;
    const dist = Math.max(Math.abs(mF - ekF), Math.abs(mR - ekR));
    if (move.piece === 'p' && Math.abs(mF - ekF) <= 2 && dist <= 4 && chess.moveNumber() >= 5) {
      bonus += 0.24;
      isGambitOrHunt = true;
      if (!tagVi) tagVi = 'Phá thành Vua';
    } else if (dist <= 2 && move.piece !== 'p' && move.piece !== 'k') {
      bonus += 0.26;
      isGambitOrHunt = true;
      if (!tagVi) tagVi = 'Áp sát Vua';
    }
  }

  if (isQueenTradeOffer(chess, move)) {
    const winningTrade = (myMate !== null && myMate > 0) || myEval >= 2.8;
    if (!winningTrade) {
      bonus -= tilt >= 6 ? 0.72 : 0.52;
      if (!tagVi) tagVi = 'Né đổi Hậu';
    }
  }

  if (tilt >= 7 && (move.captured || givesCheck || isSoundSac)) {
    bonus += 0.35;
    isGambitOrHunt = true;
    tagVi = 'Yandere Khô Máu';
  }

  if (confidence >= 8) {
    bonus *= 0.65;
  }

  return {
    bonus: Number(clamp(bonus, -0.95, 1.35).toFixed(3)),
    isGambitOrHunt,
    tagVi,
  };
}

// ==============================================================================
// v4.6 / v5: TacticalMotifClassifier (6 Weakness Motifs, Zero-LLM, PY <-> TS parity)
// ==============================================================================

export type WeaknessMotifTagV5 =
  | 'HUNG_PIECE'
  | 'MISSED_FORK_OR_PIN'
  | 'BACK_RANK_WEAKNESS'
  | 'GREEDY_PAWN_GRAB'
  | 'KING_SAFETY_COLLAPSE'
  | 'TIME_SCRAMBLE_BLUNDER';

export const WEAKNESS_MOTIF_LABELS_V5_VI: Record<WeaknessMotifTagV5, string> = {
  HUNG_PIECE: 'Treo quân / Mất chất',
  MISSED_FORK_OR_PIN: 'Dính bắt đôi / Ghim quân',
  BACK_RANK_WEAKNESS: 'Yếu hàng ngang cuối',
  GREEDY_PAWN_GRAB: 'Tham ăn tốt khai cuộc',
  KING_SAFETY_COLLAPSE: 'Sụp đổ an toàn Vua',
  TIME_SCRAMBLE_BLUNDER: 'Sẩy tay cạn giờ (<15s)',
};

export function shouldCaptureWeaknessPuzzle(evalBeforeCp: number, evalDropCp: number): boolean {
  return evalDropCp >= 180 && evalBeforeCp >= -250 && evalBeforeCp <= 400;
}

function findKingSquare(chess: Chess, color: Color): Square | null {
  const board = chess.board();
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.color === color && cell.type === 'k') return cell.square;
    }
  }
  return null;
}

/**
 * Checks whether the piece on `square` is pinned to its own king (moving it reveals check).
 */
function isPiecePinnedToKing(chess: Chess, square: Square, color: Color): boolean {
  const kSq = findKingSquare(chess, color);
  if (!kSq || kSq === square) return false;
  const enemy: Color = color === 'w' ? 'b' : 'w';
  const piece = chess.get(square);
  if (!piece || piece.color !== color || piece.type === 'k') return false;

  const fenParts = chess.fen().split(' ');
  const kf = kSq.charCodeAt(0) - 97;
  const kr = parseInt(kSq[1], 10) - 1;
  const pf = square.charCodeAt(0) - 97;
  const pr = parseInt(square[1], 10) - 1;
  const df = pf - kf;
  const dr = pr - kr;
  const isOrtho = df === 0 || dr === 0;
  const isDiag = Math.abs(df) === Math.abs(dr);
  if (!isOrtho && !isDiag) return false;

  const stepF = df === 0 ? 0 : df > 0 ? 1 : -1;
  const stepR = dr === 0 ? 0 : dr > 0 ? 1 : -1;

  // Ensure nothing sits between king and piece
  let f = kf + stepF;
  let r = kr + stepR;
  while (f !== pf || r !== pr) {
    const midSq = `${String.fromCharCode(97 + f)}${r + 1}` as Square;
    if (chess.get(midSq)) return false;
    f += stepF;
    r += stepR;
  }

  // Scan outward beyond piece for an enemy slider
  f = pf + stepF;
  r = pr + stepR;
  while (f >= 0 && f <= 7 && r >= 0 && r <= 7) {
    const sq = `${String.fromCharCode(97 + f)}${r + 1}` as Square;
    const p = chess.get(sq);
    if (p) {
      if (p.color !== enemy) return false;
      if (isOrtho && (p.type === 'r' || p.type === 'q')) return true;
      if (isDiag && (p.type === 'b' || p.type === 'q')) return true;
      return false;
    }
    f += stepF;
    r += stepR;
  }
  void fenParts;
  return false;
}

export class TacticalMotifClassifier {
  static classify(
    chess: Chess,
    blunderMove: Move,
    evalDropCp: number,
    options?: { playerClockMs?: number | null }
  ): WeaknessMotifTagV5 {
    const clockMs = options?.playerClockMs;
    // 1. Time scramble blunder
    if (evalDropCp >= 180 && clockMs !== null && clockMs !== undefined && clockMs < 15000) {
      return 'TIME_SCRAMBLE_BLUNDER';
    }

    const us = chess.turn();
    const enemy: Color = us === 'w' ? 'b' : 'w';
    const capturedBefore = Boolean(blunderMove.captured === 'p');
    const isPinnedBefore = isPiecePinnedToKing(chess, blunderMove.from, us);

    const sim = new Chess(chess.fen());
    try {
      sim.move({ from: blunderMove.from, to: blunderMove.to, promotion: blunderMove.promotion });
    } catch {
      return 'HUNG_PIECE';
    }

    // 2. Back-rank weakness
    const kSq = findKingSquare(sim, us);
    const homeRank = us === 'w' ? 1 : 8;
    if (kSq && parseInt(kSq[1], 10) === homeRank) {
      const oppMoves = sim.moves({ verbose: true });
      for (const om of oppMoves) {
        if ((om.piece === 'r' || om.piece === 'q') && parseInt(om.to[1], 10) === homeRank) {
          const chkSim = new Chess(sim.fen());
          try {
            chkSim.move(om);
          } catch {
            continue;
          }
          if (chkSim.isCheckmate()) return 'BACK_RANK_WEAKNESS';
          if (chkSim.inCheck()) {
            const kf = kSq.charCodeAt(0) - 97;
            const escRank = us === 'w' ? 2 : 7;
            let blocked = 0;
            let checkedFiles = 0;
            for (let df = -1; df <= 1; df++) {
              const nf = kf + df;
              if (nf >= 0 && nf <= 7) {
                checkedFiles++;
                const escSq = `${String.fromCharCode(97 + nf)}${escRank}` as Square;
                const escP = sim.get(escSq);
                if (escP && escP.color === us && escP.type === 'p') blocked++;
              }
            }
            if (blocked >= Math.max(2, checkedFiles - 1)) {
              return 'BACK_RANK_WEAKNESS';
            }
          }
        }
      }
    }

    // 3. Greedy pawn grab in opening
    if (chess.moveNumber() <= 12 && capturedBefore) {
      return 'GREEDY_PAWN_GRAB';
    }

    // 4. Missed fork or moved pinned piece
    if (isPinnedBefore) {
      return 'MISSED_FORK_OR_PIN';
    }
    const oppForkMoves = sim.moves({ verbose: true });
    for (const om of oppForkMoves) {
      if (om.piece === 'r' || om.piece === 'k') continue;
      const fSim = new Chess(sim.fen());
      try {
        fSim.move(om);
      } catch {
        continue;
      }
      const board = fSim.board();
      let attackedHigh = 0;
      for (let r = 0; r < 8; r++) {
        for (let c = 0; c < 8; c++) {
          const cell = board[r][c];
          if (!cell || cell.color !== us || cell.type === 'p') continue;
          if (fSim.attackers(cell.square, enemy).includes(om.to)) {
            if (
              cell.type === 'k' ||
              fSim.attackers(cell.square, us).length === 0 ||
              PIECE_VALUES[cell.type] > PIECE_VALUES[om.piece]
            ) {
              attackedHigh++;
            }
          }
        }
      }
      if (attackedHigh >= 2) {
        return 'MISSED_FORK_OR_PIN';
      }
    }

    // 5. King safety collapse (uncastled after move 12 with open center or weakened pawn shield)
    if (kSq) {
      const kf = kSq.charCodeAt(0) - 97;
      const uncastledLate =
        chess.moveNumber() >= 12 && parseInt(kSq[1], 10) === homeRank && kf >= 3 && kf <= 5;
      if (uncastledLate) {
        const board = chess.board();
        const hasOwnPawnOnFile = (fileIdx: number) =>
          board.some((row) => {
            const c = row[fileIdx];
            return c && c.color === us && c.type === 'p';
          });
        if (!hasOwnPawnOnFile(4) || !hasOwnPawnOnFile(3)) {
          return 'KING_SAFETY_COLLAPSE';
        }
      }
      if (blunderMove.piece === 'p' && chess.moveNumber() >= 5) {
        const mf = blunderMove.from.charCodeAt(0) - 97;
        if (Math.abs(mf - kf) <= 1 && sim.moves({ verbose: true }).some((om) => om.san.includes('+') || om.san.includes('#'))) {
          return 'KING_SAFETY_COLLAPSE';
        }
      }
    }

    // 6. Hung piece (or default material blunder)
    if (leavesPieceHanging(chess, blunderMove)) {
      return 'HUNG_PIECE';
    }
    return 'HUNG_PIECE';
  }
}


