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

export interface BallisticPathOptions {
  initialVx?: number;
  initialVy?: number;
  urgency?: number;
  isDrag?: boolean;
  allowOvershoot?: boolean;
  durationMs?: number;
  muscleMemory?: {
    hitCount: number;
    stability: number;
    retention: number;
  };
}

export interface MuscleMemoryCursorProfile {
  tier: 'NONE' | 'LEARNING' | 'MASTERED';
  urgencyMult: number;
  pullbackPauseMs: number;
  hesitatePullback: boolean;
  cursorStyle: 'normal' | 'memory_double_take' | 'muscle_memory_snap';
}

export function computeMuscleMemoryCursorProfile(
  hitCount: number,
  stability: number,
  retention: number
): MuscleMemoryCursorProfile {
  const hits = Math.max(0, Number(hitCount) || 0);
  const stab = Math.max(0, Number(stability) || 0);
  const ret = clamp(Number(retention) || 0, 0, 1);
  if (hits >= 3 && stab >= 10.0 && ret >= 0.45) {
    return {
      tier: 'MASTERED',
      urgencyMult: 1.42,
      pullbackPauseMs: 0,
      hesitatePullback: false,
      cursorStyle: 'muscle_memory_snap',
    };
  }
  if (ret >= 0.2) {
    return {
      tier: 'LEARNING',
      urgencyMult: 0.86,
      pullbackPauseMs: 850,
      hesitatePullback: true,
      cursorStyle: 'memory_double_take',
    };
  }
  return {
    tier: 'NONE',
    urgencyMult: 1.0,
    pullbackPauseMs: 0,
    hesitatePullback: false,
    cursorStyle: 'normal',
  };
}

export interface BallisticPathResult {
  points: CursorPoint[];
  endVx: number;
  endVy: number;
  durationMs: number;
  overshot: boolean;
}

/**
 * Fitts's Law duration estimator in 800x800 board SVG space (1 square = 100px).
 * T = (a + b * log2(1 + D / W)) / urgency^0.72
 */
export function estimateFittsDurationMs(
  distPx: number,
  urgency = 1.15,
  isDrag = false,
  rng: () => number = Math.random
): number {
  const d = Math.max(0, distPx);
  if (d < 5) return 30;
  const spd = clamp(urgency, 0.85, 1.85);
  const wEff = isDrag ? 88 : 78;
  const fittsId = Math.log2(1 + d / wEff);
  const baseMs = (54 + 62 * fittsId) * (isDrag ? 1.07 : 1.0);
  const jitter = 0.92 + rng() * 0.16;
  return Math.round(clamp((baseMs * jitter) / spd ** 0.72, 65, 340));
}

/**
 * 2nd-Order Ballistic Inertia / Spring-Damper mouse path generator (v3.2):
 * - Carries over wrist velocity (initialVx, initialVy) between consecutive segments
 * - Produces smooth curved underdamped inertial overshoot & micro-settle on medium/long flicks
 * - Includes asymmetric wrist arc + Ornstein-Uhlenbeck micro-tremor
 */
export function generateBallisticInertiaPath(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  rng: () => number = Math.random,
  options: BallisticPathOptions = {}
): BallisticPathResult {
  const dx = tx - sx;
  const dy = ty - sy;
  const dist = Math.hypot(dx, dy);
  if (dist < 2) {
    return {
      points: [{ x: clamp(tx, 4, 796), y: clamp(ty, 4, 796), tNorm: 1 }],
      endVx: 0,
      endVy: 0,
      durationMs: 25,
      overshot: false,
    };
  }

  const mmProf = options.muscleMemory
    ? computeMuscleMemoryCursorProfile(
        options.muscleMemory.hitCount,
        options.muscleMemory.stability,
        options.muscleMemory.retention
      )
    : null;
  const urgency = clamp((options.urgency ?? 1.15) * (mmProf ? mmProf.urgencyMult : 1.0), 0.72, 1.85);
  const isDrag = options.isDrag ?? false;
  const durationMs = options.durationMs ?? estimateFittsDurationMs(dist, urgency, isDrag, rng);
  const durSec = clamp(durationMs / 1000, 0.06, 0.45);

  const ux = dx / dist;
  const uy = dy / dist;
  const nx = -uy;
  const ny = ux;

  const nSteps = Math.round(clamp(durSec / 0.006, 14, 62));
  const dt = durSec / nSteps;

  // Residual velocity carry-over clamped for stability
  let vx = options.initialVx ?? 0;
  let vy = options.initialVy ?? 0;
  const v0Mag = Math.hypot(vx, vy);
  const maxV0 = Math.min(1600, (dist / Math.max(0.08, durSec)) * 0.75);
  if (v0Mag > maxV0 && v0Mag > 1e-3) {
    const s0 = maxV0 / v0Mag;
    vx *= s0;
    vy *= s0;
  }

  const allowOvershoot = options.allowOvershoot ?? true;
  const doOver = allowOvershoot && dist >= 165 && rng() < (dist >= 320 ? 0.5 : 0.3);
  const zeta = doOver ? 0.71 + rng() * 0.12 : 0.92 + rng() * 0.14;
  const omegaN = (doOver ? 5.4 : 6.1) / durSec;

  const arcDir = rng() < 0.54 ? 1 : -1;
  const arcAmp = arcDir * (0.024 + rng() * 0.048) * Math.min(dist, 560);
  const arcSkew = 0.36 + rng() * 0.22;

  let ouX = 0;
  let ouY = 0;
  const thetaOu = 0.34;
  const sigmaOu = Math.min(1.5, dist * 0.0045);

  let x = sx;
  let y = sy;
  let endVx = 0;
  let endVy = 0;
  let overshot = false;

  const pts: CursorPoint[] = [{ x: clamp(sx, 4, 796), y: clamp(sy, 4, 796), tNorm: 0 }];
  for (let i = 1; i <= nSteps; i++) {
    const u = i / nSteps;
    const arcEnv = Math.sin(Math.PI * u ** arcSkew) ** 1.15;
    const lead = Math.min(1, (u / 0.76) ** 0.82);
    const gx = sx + dx * lead + nx * (arcAmp * arcEnv);
    const gy = sy + dy * lead + ny * (arcAmp * arcEnv);

    const ax = omegaN * omegaN * (gx - x) - 2 * zeta * omegaN * vx;
    const ay = omegaN * omegaN * (gy - y) - 2 * zeta * omegaN * vy;

    vx += ax * dt;
    vy += ay * dt;
    x += vx * dt;
    y += vy * dt;

    // Detect if inertial momentum naturally carried cursor past target plane
    const proj = (x - sx) * ux + (y - sy) * uy;
    if (proj > dist + 1.5) overshot = true;

    ouX += -thetaOu * ouX + sigmaOu * gaussRand(rng);
    ouY += -thetaOu * ouY + sigmaOu * gaussRand(rng);
    const dampEnd = Math.max(0, 1 - u ** 1.6);

    let rx = x + ouX * dampEnd;
    let ry = y + ouY * dampEnd;
    if (u > 0.86) {
      const pull = ((u - 0.86) / 0.14) ** 2;
      rx = x * (1 - pull) + tx * pull + ouX * dampEnd * 0.35;
      ry = y * (1 - pull) + ty * pull + ouY * dampEnd * 0.35;
    }

    pts.push({
      x: clamp(rx, 4, 796),
      y: clamp(ry, 4, 796),
      tNorm: u,
    });

    if (i === nSteps - 2) {
      endVx = vx;
      endVy = vy;
    }
  }

  pts[pts.length - 1] = { x: clamp(tx, 4, 796), y: clamp(ty, 4, 796), tNorm: 1 };
  return { points: pts, endVx, endVy, durationMs, overshot };
}

/**
 * Subtle post-release inertial wrist follow-through glide (3..12px along arrival tangent).
 */
export function generateReleaseGlidePath(
  x: number,
  y: number,
  dirX: number,
  dirY: number,
  distPx: number,
  rng: () => number = Math.random
): CursorPoint[] {
  const mag = Math.hypot(dirX, dirY);
  if (mag < 1e-3 || distPx < 70) {
    return [{ x: clamp(x, 4, 796), y: clamp(y, 4, 796), tNorm: 1 }];
  }
  const ux = dirX / mag;
  const uy = dirY / mag;
  const glidePx = (4 + rng() * 8.5) * Math.min(1.3, distPx / 220);
  const gx = clamp(x + ux * glidePx + gaussRand(rng) * 2.2, 6, 794);
  const gy = clamp(y + uy * glidePx + gaussRand(rng) * 2.2, 6, 794);
  const steps = 6;
  const pts: CursorPoint[] = [];
  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const ease = 1 - (1 - u) ** 2.2;
    pts.push({
      x: clamp(x + (gx - x) * ease, 6, 794),
      y: clamp(y + (gy - y) * ease, 6, 794),
      tNorm: u,
    });
  }
  return pts;
}

/**
 * Backward-compatible wrapper returning CursorPoint[] powered by Ballistic Inertia v3.2
 */
export function generateSigmaDriftPath(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  rng: () => number = Math.random,
  options?: BallisticPathOptions
): CursorPoint[] {
  return generateBallisticInertiaPath(sx, sy, tx, ty, rng, options).points;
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
