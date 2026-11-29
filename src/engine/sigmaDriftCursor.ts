import { Chess, Square } from 'chess.js';

export interface CursorPoint {
  x: number; // 0..800 board SVG coordinate space
  y: number;
  tNorm: number; // 0..1 normalized time
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function gaussRand(rng: () => number): number {
  let u = 0;
  let v = 0;
  while (u === 0) u = rng();
  while (v === 0) v = rng();
  return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
}

export function squareToBoardXY(
  sq: Square,
  flipped: boolean,
  jitter = 0.14,
  rng: () => number = Math.random
): { x: number; y: number } {
  const f = sq.charCodeAt(0) - 97; // 0..7
  const rk = parseInt(sq[1], 10) - 1; // 0..7
  const col = flipped ? 7 - f : f;
  const row = flipped ? rk : 7 - rk;
  const sw = 100;
  const jx = clamp(gaussRand(rng) * jitter * sw, -24, 24);
  const jy = clamp(gaussRand(rng) * jitter * sw, -24, 24);
  return {
    x: clamp((col + 0.5) * sw + jx, 12, 788),
    y: clamp((row + 0.5) * sw + jy, 12, 788),
  };
}

/**
 * TypeScript port of HumanAutoPlayer._generate_windmouse_path (SigmaDrift: Sigma-Lognormal velocity + Ornstein-Uhlenbeck drift)
 */
export function generateSigmaDriftPath(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  rng: () => number = Math.random
): CursorPoint[] {
  const dx = tx - sx;
  const dy = ty - sy;
  const dist = Math.hypot(dx, dy);
  if (dist < 2) {
    return [{ x: tx, y: ty, tNorm: 1 }];
  }

  const ux = dx / dist;
  const uy = dy / dist;
  const nx = -uy;
  const ny = ux;

  const nSteps = Math.round(clamp(dist / 10, 18, 56));
  const sigmaLn = 0.38 + rng() * 0.14;
  const muLn = -0.22 + rng() * 0.17;
  const wind = clamp(dist * 0.012, 1.8, 4.6);
  const arcAmp = gaussRand(rng) * Math.min(28, dist * 0.055) * (wind / 3.2);

  let ouX = 0;
  let ouY = 0;
  const thetaOu = 0.28;
  const sigmaOu = Math.min(2.6, dist * 0.0085);

  const cdf: number[] = [];
  let acc = 0;
  for (let i = 1; i <= nSteps; i++) {
    const t = Math.max(0.02, (i / nSteps) * 2.4);
    const vLog = (1 / (t * sigmaLn)) * Math.exp(-((Math.log(t) - muLn) ** 2) / (2 * sigmaLn * sigmaLn));
    acc += vLog;
    cdf.push(acc);
  }

  const pts: CursorPoint[] = [{ x: sx, y: sy, tNorm: 0 }];
  for (let i = 0; i < cdf.length; i++) {
    const sNorm = cdf[i] / (acc || 1);
    const env = Math.sin(Math.PI * sNorm) ** 1.15;
    ouX += -thetaOu * ouX + sigmaOu * gaussRand(rng);
    ouY += -thetaOu * ouY + sigmaOu * gaussRand(rng);
    const lat = arcAmp * env + ouX * (1 - sNorm * 0.85);
    const lon = dist * sNorm + ouY * (1 - sNorm) * 0.38;
    const px = clamp(sx + ux * lon + nx * lat, 4, 796);
    const py = clamp(sy + uy * lon + ny * lat, 4, 796);
    pts.push({ x: px, y: py, tNorm: (i + 1) / cdf.length });
  }
  pts[pts.length - 1] = { x: tx, y: ty, tNorm: 1 };
  return pts;
}

/**
 * Exact side-by-side ASCII diagnostic from original chess_assistant.py (build_side_by_side_ascii)
 */
export function buildSideBySideAscii(fen: string, flipped: boolean): string {
  const chess = new Chess(fen);
  const board = chess.board();
  const lines = [
    '  CAMERA NHÌN THẤY       BÀN CỜ NỘI BỘ (FEN)',
    '  -----------------     -------------------',
  ];

  for (let r = 0; r < 8; r++) {
    const visRow: string[] = [];
    const intRow: string[] = [];
    const rk = flipped ? r + 1 : 8 - r;
    const boardRowIdx = flipped ? 7 - r : r;
    for (let c = 0; c < 8; c++) {
      const boardColIdx = flipped ? 7 - c : c;
      const cell = board[boardRowIdx][boardColIdx];
      if (!cell) {
        visRow.push('.');
        intRow.push('.');
      } else {
        visRow.push(cell.color === 'w' ? 'W' : 'b');
        const sym = cell.color === 'w' ? cell.type.toUpperCase() : cell.type.toLowerCase();
        intRow.push(sym);
      }
    }
    lines.push(`${rk} ${visRow.join(' ')}   |   ${rk} ${intRow.join(' ')}`);
  }

  const files = flipped ? 'h g f e d c b a' : 'a b c d e f g h';
  lines.push(`  ${files}       ${files}`);
  return lines.join('\n');
}

export interface AdaptiveGameRecord {
  ts: number;
  side: 'WHITE' | 'BLACK';
  result: string;
  movesCnt: number;
  myAcc: number;
  oppAcc: number;
  note: string;
}

export interface AdaptiveOpeningStat {
  uci: string;
  plays: number;
  wins: number;
  draws: number;
  losses: number;
  avgEval: number;
}

export interface AdaptiveMemoryData {
  games: AdaptiveGameRecord[];
  openings: Record<string, AdaptiveOpeningStat>;
  themesSaved: number;
}

const STORAGE_KEY = 'phantom_chess_adaptive_memory_v3';

export function loadAdaptiveMemory(): AdaptiveMemoryData {
  if (typeof window === 'undefined') {
    return { games: [], openings: {}, themesSaved: 2 };
  }
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as AdaptiveMemoryData;
      return {
        games: Array.isArray(parsed.games) ? parsed.games : [],
        openings: parsed.openings && typeof parsed.openings === 'object' ? parsed.openings : {},
        themesSaved: typeof parsed.themesSaved === 'number' ? parsed.themesSaved : 2,
      };
    }
  } catch {
    // Ignore storage errors
  }
  return {
    games: [],
    openings: {
      e2e4: { uci: 'e2e4', plays: 4, wins: 3, draws: 1, losses: 0, avgEval: 0.35 },
      c7c5: { uci: 'c7c5', plays: 3, wins: 2, draws: 0, losses: 1, avgEval: 0.18 },
    },
    themesSaved: 2,
  };
}

export function saveAdaptiveGame(
  rec: AdaptiveGameRecord,
  openingMoves: { uci: string; evalMy: number }[]
): AdaptiveMemoryData {
  const mem = loadAdaptiveMemory();
  mem.games = [rec, ...mem.games].slice(0, 200);

  const won =
    (rec.result === '1-0' && rec.side === 'WHITE') ||
    (rec.result === '0-1' && rec.side === 'BLACK');
  const draw = rec.result === '1/2-1/2';

  for (const op of openingMoves.slice(0, 6)) {
    const prev = mem.openings[op.uci];
    if (prev) {
      const plays = prev.plays + 1;
      mem.openings[op.uci] = {
        uci: op.uci,
        plays,
        wins: prev.wins + (won ? 1 : 0),
        draws: prev.draws + (draw ? 1 : 0),
        losses: prev.losses + (!won && !draw ? 1 : 0),
        avgEval: (prev.avgEval * prev.plays + op.evalMy) / plays,
      };
    } else {
      mem.openings[op.uci] = {
        uci: op.uci,
        plays: 1,
        wins: won ? 1 : 0,
        draws: draw ? 1 : 0,
        losses: !won && !draw ? 1 : 0,
        avgEval: op.evalMy,
      };
    }
  }

  try {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(mem));
    }
  } catch {
    // Ignore storage quota issues
  }
  return mem;
}

export function clearAdaptiveMemory(): AdaptiveMemoryData {
  const empty: AdaptiveMemoryData = { games: [], openings: {}, themesSaved: 0 };
  try {
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(empty));
    }
  } catch {
    // Ignore
  }
  return empty;
}

export function formatAdaptiveDashboardText(mem: AdaptiveMemoryData): string {
  const opList = Object.values(mem.openings).sort((a, b) => {
    const wrA = (a.wins + 0.5 * a.draws) / Math.max(1, a.plays);
    const wrB = (b.wins + 0.5 * b.draws) / Math.max(1, b.plays);
    return wrB - wrA || b.plays - a.plays;
  });

  const estKb = Math.max(1.2, (JSON.stringify(mem).length / 1024) * 1.4);
  const lines = [
    `BỘ NHỚ TỰ HỌC (memory.db · ${estKb.toFixed(1)} KB)`,
    `• Số ván đã ghi nhận : ${mem.games.length} (tối đa 200)`,
    `• Nhánh khai cuộc học: ${opList.length} (tối đa 1500)`,
    `• Theme bàn cờ đã nhớ: ${mem.themesSaved}/5`,
    '--------------------------------------------',
    'KHAI CUỘC HIỆU QUẢ NHẤT:',
  ];

  if (opList.length > 0) {
    for (const op of opList.slice(0, 5)) {
      const wr = ((op.wins + 0.5 * op.draws) * 100) / Math.max(1, op.plays);
      const evStr = `${op.avgEval >= 0 ? '+' : ''}${op.avgEval.toFixed(2)}`;
      lines.push(
        `  • ${op.uci.padEnd(6)} | ${String(op.plays).padStart(2)} ván | Điểm: ${wr.toFixed(0).padStart(3)}% (${op.wins}W-${op.draws}D-${op.losses}L) | Eval: ${evStr}`
      );
    }
  } else {
    lines.push('  (Cần chơi thêm ván để tự chấm điểm khai cuộc)');
  }

  lines.push('--------------------------------------------');
  lines.push('6 VÁN GẦN NHẤT:');
  if (mem.games.length > 0) {
    for (const g of mem.games.slice(0, 6)) {
      lines.push(
        `  • ${g.side.padEnd(5)} | ${g.result.padEnd(7)} | ${String(g.movesCnt).padStart(2)} nước | Acc ~${Math.round(g.myAcc)}% ${g.note}`
      );
    }
  } else {
    lines.push('  (Chưa có lịch sử ván hoàn chỉnh — kết thúc 1 ván để ghi nhận)');
  }

  return lines.join('\n');
}
