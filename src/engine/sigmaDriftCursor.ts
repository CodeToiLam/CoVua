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

export type StreamerCursorGestureKind =
  | 'move'
  | 'circle'
  | 'point'
  | 'drawArrow'
  | 'hoverScan'
  | 'celebrate'
  | 'headShake'
  | 'nod'
  | 'doubleTake'
  | 'swirl'
  | 'dangerTrace';

export type StreamerMouseEmoteId =
  | 'blunder_double_take'
  | 'candidate_reject_shake'
  | 'brilliant_showman'
  | 'check_danger_pointer'
  | 'time_scramble_jitter'
  | 'calm_rest';

const EMOTE_SAN_SQ_RE = /\b(?:[KQRBN][a-h]?[1-8]?x?([a-h][1-8])(?:=[QRBN])?[+#]?|[a-h]x([a-h][1-8])(?:=[QRBN])?[+#]?|([a-h][1-8]))\b/g;

export function extractMentionedSquaresFromText(text: string, maxSquares = 2): Square[] {
  const s = String(text || '');
  if (!s) return [];
  const out: Square[] = [];
  const re = new RegExp(EMOTE_SAN_SQ_RE.source, 'g');
  let m: RegExpExecArray | null;
  while ((m = re.exec(s)) !== null) {
    const sq = (m[1] || m[2] || m[3] || '').toLowerCase() as Square;
    if (sq.length === 2 && !out.includes(sq)) out.push(sq);
    if (out.length >= Math.max(1, maxSquares)) break;
  }
  return out;
}

export function selectStreamerMouseEmote(opts: {
  secsLeft?: number;
  moveSym?: string | null;
  oppSym?: string | null;
  oppEvalDrop?: number;
  hasMate?: boolean;
  inCheck?: boolean;
  kingDanger?: boolean;
  isDeepTank?: boolean;
  hasAltCandidate?: boolean;
  evalGapCp?: number | null;
  forceHesitation?: boolean;
}): StreamerMouseEmoteId {
  if ((opts.secsLeft ?? 180) < 28) return 'time_scramble_jitter';
  const mS = String(opts.moveSym || '').trim();
  if (mS === '!!' || mS === '!' || Boolean(opts.hasMate)) return 'brilliant_showman';
  const oS = String(opts.oppSym || '').trim();
  if (oS === '??' || (opts.oppEvalDrop ?? 0) >= 2.0) return 'blunder_double_take';
  if (Boolean(opts.inCheck) || Boolean(opts.kingDanger)) return 'check_danger_pointer';
  if (
    Boolean(opts.hasAltCandidate) &&
    (Boolean(opts.forceHesitation) ||
      (Boolean(opts.isDeepTank) &&
        (opts.evalGapCp === null || opts.evalGapCp === undefined || opts.evalGapCp <= 45)))
  ) {
    return 'candidate_reject_shake';
  }
  return 'calm_rest';
}

export function buildHeadShakeWigglePath(
  cx: number,
  cy: number,
  amplitudePx = 22,
  cycles = 3,
  stepsPerCycle = 6
): Array<{ x: number; y: number }> {
  const pts: Array<{ x: number; y: number }> = [];
  const total = Math.max(1, cycles) * Math.max(4, stepsPerCycle);
  for (let i = 0; i <= total; i++) {
    const u = i / total;
    const damp = 1 - 0.35 * u;
    const dx = Math.sin(u * cycles * Math.PI * 2) * amplitudePx * damp;
    const dy = Math.sin(u * cycles * Math.PI * 4) * 2;
    pts.push({ x: clamp(cx + dx, 8, 792), y: clamp(cy + dy, 8, 792) });
  }
  return pts;
}

export function buildNodPath(
  cx: number,
  cy: number,
  amplitudePx = 12,
  cycles = 2,
  stepsPerCycle = 6
): Array<{ x: number; y: number }> {
  const pts: Array<{ x: number; y: number }> = [];
  const total = Math.max(1, cycles) * Math.max(4, stepsPerCycle);
  for (let i = 0; i <= total; i++) {
    const u = i / total;
    const damp = 1 - 0.3 * u;
    const dy = Math.sin(u * cycles * Math.PI * 2) * amplitudePx * damp;
    pts.push({ x: clamp(cx, 8, 792), y: clamp(cy + dy, 8, 792) });
  }
  return pts;
}

export function buildVictorySwirlPath(
  cx: number,
  cy: number,
  radiusPx = 28,
  loops = 1.5,
  steps = 20
): Array<{ x: number; y: number }> {
  const n = Math.max(10, steps);
  const pts: Array<{ x: number; y: number }> = [];
  for (let i = 0; i <= n; i++) {
    const u = i / n;
    const ang = u * loops * Math.PI * 2;
    const r = radiusPx * (0.45 + 0.55 * Math.sin(u * Math.PI));
    pts.push({ x: clamp(cx + Math.cos(ang) * r, 8, 792), y: clamp(cy + Math.sin(ang) * r, 8, 792) });
  }
  return pts;
}

export function buildEmoteCursorScript(opts: {
  emoteId: StreamerMouseEmoteId;
  orientation: 'w' | 'b';
  primarySquare?: Square;
  altSquare?: Square;
  kingSquare?: Square;
  attackerSquare?: Square;
  startPos?: { x: number; y: number };
  rng?: () => number;
}): StreamerCursorScript {
  const rng = opts.rng ?? Math.random;
  const frames: StreamerCursorFrame[] = [];
  let curX = opts.startPos?.x ?? 400;
  let curY = opts.startPos?.y ?? 400;
  let tMs = 0;

  const push = (x: number, y: number, dt: number, gesture: StreamerCursorGestureKind, pressing: boolean, clicking: boolean) => {
    const tiltDeg = clamp(((x - curX) / Math.max(10, dt)) * 16, -14, 14);
    tMs += Math.max(10, Math.round(dt));
    frames.push({
      x: clamp(x, 6, 794),
      y: clamp(y, 6, 794),
      tMs,
      gesture,
      pressing,
      clicking,
      tiltDeg,
      activeArrowIdx: -1,
      arrowProgress: 0,
      revealedArrows: 0,
      activeCircleIdx: -1,
      circleProgress: 0,
      revealedCircles: 0,
      pulseIntensity: 0.9,
    });
    curX = x;
    curY = y;
  };

  const glideTo = (tx: number, ty: number, scramble = false) => {
    const seg = generateWindMousePath(curX, curY, tx, ty, rng, { timeScramble: scramble });
    const dt = Math.max(10, seg.durationMs / Math.max(1, seg.points.length - 1));
    for (let i = 1; i < seg.points.length; i++) {
      push(seg.points[i].x, seg.points[i].y, dt, 'move', false, false);
    }
  };

  if (opts.emoteId === 'blunder_double_take' && opts.primarySquare) {
    const p = sqLanding(opts.primarySquare, opts.orientation, 0.08, rng);
    for (let i = 0; i < 6; i++) push(curX, curY, 52, 'point', false, false); // ~312ms freeze
    glideTo(p.x, p.y);
    for (let c = 0; c < 3; c++) {
      push(p.x, p.y, 48, 'doubleTake', true, true);
      push(p.x, p.y, 68, 'doubleTake', false, false);
    }
    for (let i = 0; i < 5; i++) push(p.x, p.y, 44, 'point', false, false);
  } else if (opts.emoteId === 'candidate_reject_shake' && opts.altSquare) {
    const a = sqLanding(opts.altSquare, opts.orientation, 0.08, rng);
    glideTo(a.x, a.y);
    for (const pt of buildHeadShakeWigglePath(a.x, a.y, 34, 3, 5)) {
      push(pt.x, pt.y, 16, 'headShake', false, false);
    }
    if (opts.primarySquare) {
      const p = sqLanding(opts.primarySquare, opts.orientation, 0.08, rng);
      glideTo(p.x, p.y);
      for (const pt of buildNodPath(p.x, p.y, 18, 2, 5)) {
        push(pt.x, pt.y, 18, 'nod', false, false);
      }
    }
  } else if (opts.emoteId === 'check_danger_pointer') {
    for (const sq of [opts.kingSquare, opts.attackerSquare, opts.primarySquare]) {
      if (!sq) continue;
      const p = sqLanding(sq, opts.orientation, 0.08, rng);
      glideTo(p.x, p.y, true);
      push(p.x, p.y, 90, 'dangerTrace', false, true);
    }
  } else if (opts.emoteId === 'brilliant_showman' && opts.primarySquare) {
    const p = sqLanding(opts.primarySquare, opts.orientation, 0.06, rng);
    glideTo(p.x, p.y);
    for (const pt of buildVictorySwirlPath(p.x, p.y, 38, 2.0, 24)) {
      push(pt.x, pt.y, 14, 'swirl', true, false);
    }
  } else if (opts.emoteId === 'time_scramble_jitter' && opts.primarySquare) {
    const p = sqLanding(opts.primarySquare, opts.orientation, 0.08, rng);
    glideTo(p.x, p.y, true);
    for (let i = 0; i <= 16; i++) {
      const u = i / 16;
      const dx = (Math.sin(u * 8 * Math.PI) * 0.72 + Math.sin(u * 21.2 * Math.PI + 0.9) * 0.35) * 20;
      const dy = (Math.cos(u * 12.4 * Math.PI + 0.4) * 0.65 + Math.sin(u * 26.8 * Math.PI) * 0.28) * 16;
      push(p.x + dx, p.y + dy, 11, 'hoverScan', false, false);
    }
  }

  return {
    frames,
    totalDurationMs: tMs,
    emotion:
      opts.emoteId === 'brilliant_showman'
        ? 'brilliant'
        : opts.emoteId === 'blunder_double_take'
          ? 'excited'
          : opts.emoteId === 'check_danger_pointer'
            ? 'tense'
            : 'playful',
  };
}

export type StreamerCursorEmotion =
  | 'brilliant'
  | 'excited'
  | 'tense'
  | 'stuck'
  | 'yandere'
  | 'playful'
  | 'cold'
  | 'sleepy';

export interface StreamerCursorFrame {
  x: number;
  y: number;
  tMs: number;
  gesture: StreamerCursorGestureKind;
  pressing: boolean;
  clicking: boolean;
  tiltDeg: number;
  activeArrowIdx: number;
  arrowProgress: number;
  revealedArrows: number;
  activeCircleIdx: number;
  circleProgress: number;
  revealedCircles: number;
  pulseIntensity: number;
}

export interface StreamerScriptArrow {
  from: Square;
  to: Square;
  side: 'shiro' | 'opponent';
  isCapture?: boolean;
  isCheck?: boolean;
  curveOffset?: number;
}

export interface StreamerScriptCircle {
  square: Square;
  kind?: 'target' | 'king' | 'brilliant' | 'threat' | 'player';
}

export interface StreamerCursorScript {
  frames: StreamerCursorFrame[];
  totalDurationMs: number;
  emotion: StreamerCursorEmotion;
}

export interface WindMouseOptions {
  gravity?: number;
  wind?: number;
  minWaitMs?: number;
  maxWaitMs?: number;
  maxStep?: number;
  targetArea?: number;
  timeScramble?: boolean;
  allowOvershoot?: boolean;
}

/**
 * WindMouse physics path generator (gravity + turbulent wind drift + damped deceleration)
 * with optional slight overshoot & corrective settle on fast sweeps.
 */
export function generateWindMousePath(
  sx: number,
  sy: number,
  tx: number,
  ty: number,
  rng: () => number = Math.random,
  opts: WindMouseOptions = {}
): { points: CursorPoint[]; durationMs: number; overshot: boolean } {
  const gravity = opts.gravity ?? (opts.timeScramble ? 13.5 : 9.0);
  const wind = opts.wind ?? (opts.timeScramble ? 1.8 : 3.4);
  const maxStepBase = opts.maxStep ?? (opts.timeScramble ? 26.0 : 16.5);
  const targetArea = opts.targetArea ?? 14.0;
  const allowOvershoot = opts.allowOvershoot ?? !opts.timeScramble;
  const dxTotal = tx - sx;
  const dyTotal = ty - sy;
  const totalDist = Math.hypot(dxTotal, dyTotal);
  if (totalDist < 2.5) {
    return {
      points: [{ x: clamp(tx, 6, 794), y: clamp(ty, 6, 794), tNorm: 1 }],
      durationMs: opts.timeScramble ? 22 : 35,
      overshot: false,
    };
  }

  let curX = sx;
  let curY = sy;
  let vX = 0;
  let vY = 0;
  let wX = 0;
  let wY = 0;
  let maxStep = maxStepBase;
  const sqrt3 = Math.sqrt(3);
  const sqrt5 = Math.sqrt(5);
  const rawPts: Array<{ x: number; y: number }> = [{ x: sx, y: sy }];
  let overshot = false;

  // Optional tiny ballistic overshoot point on medium/long fast sweeps
  const doOver = allowOvershoot && totalDist >= 180 && rng() < 0.38;
  const ux = dxTotal / totalDist;
  const uy = dyTotal / totalDist;
  const overDist = doOver ? Math.min(18, totalDist * (0.025 + rng() * 0.025)) : 0;
  const aimX = doOver ? tx + ux * overDist : tx;
  const aimY = doOver ? ty + uy * overDist : ty;

  let guard = 0;
  while (guard < 90) {
    guard++;
    const dist = Math.hypot(aimX - curX, aimY - curY);
    if (dist < 1.8) break;
    const wMag = Math.min(wind, dist);
    if (dist >= targetArea) {
      wX = wX / sqrt3 + (2 * rng() - 1) * wMag / sqrt5;
      wY = wY / sqrt3 + (2 * rng() - 1) * wMag / sqrt5;
    } else {
      wX /= sqrt3;
      wY /= sqrt3;
      maxStep = maxStep < 3 ? 3 + rng() * 3 : maxStep / sqrt5;
    }
    vX += wX + (gravity * (aimX - curX)) / dist;
    vY += wY + (gravity * (aimY - curY)) / dist;
    const vMag = Math.hypot(vX, vY);
    if (vMag > maxStep) {
      const randClip = maxStep / 2 + rng() * (maxStep / 2);
      vX = (vX / vMag) * randClip;
      vY = (vY / vMag) * randClip;
    }
    curX = clamp(curX + vX, 6, 794);
    curY = clamp(curY + vY, 6, 794);
    if ((curX - sx) * ux + (curY - sy) * uy > totalDist + 2) {
      overshot = true;
    }
    rawPts.push({ x: curX, y: curY });
  }

  // Corrective settle back from overshoot onto exact Gaussian landing spot
  if (doOver) {
    const settleSteps = 5;
    for (let s = 1; s <= settleSteps; s++) {
      const u = s / settleSteps;
      const ease = 1 - (1 - u) * (1 - u);
      rawPts.push({
        x: clamp(curX + (tx - curX) * ease, 6, 794),
        y: clamp(curY + (ty - curY) * ease, 6, 794),
      });
    }
  }
  rawPts[rawPts.length - 1] = { x: clamp(tx, 6, 794), y: clamp(ty, 6, 794) };

  const fittsMs = estimateFittsDurationMs(totalDist, opts.timeScramble ? 1.72 : 1.18, false, rng);
  const durationMs = opts.timeScramble ? Math.round(clamp(fittsMs * 0.58, 55, 145)) : fittsMs;
  const n = Math.max(1, rawPts.length - 1);
  return {
    points: rawPts.map((p, idx) => ({ x: p.x, y: p.y, tNorm: idx / n })),
    durationMs,
    overshot,
  };
}

function sqLanding(sq: Square, orientation: 'w' | 'b', jitter = 0.14, rng: () => number = Math.random): { x: number; y: number } {
  return squareToBoardXY(sq, orientation === 'b', jitter, rng);
}

function emotionKinematics(emotion: StreamerCursorEmotion, timeScramble = false) {
  if (timeScramble) {
    return { speed: 1.78, loops: 1.0, tremor: 1.8, pauseMs: 32, arrowMs: 160, pointTaps: 1, pulse: 1.0 };
  }
  switch (emotion) {
    case 'brilliant':
      return { speed: 1.55, loops: 1.75, tremor: 1.1, pauseMs: 65, arrowMs: 210, pointTaps: 2, pulse: 1.0 };
    case 'excited':
      return { speed: 1.48, loops: 1.5, tremor: 1.2, pauseMs: 75, arrowMs: 220, pointTaps: 2, pulse: 0.9 };
    case 'yandere':
      return { speed: 1.52, loops: 1.85, tremor: 2.3, pauseMs: 60, arrowMs: 200, pointTaps: 2, pulse: 1.0 };
    case 'tense':
      return { speed: 1.28, loops: 1.45, tremor: 2.0, pauseMs: 95, arrowMs: 255, pointTaps: 2, pulse: 0.82 };
    case 'stuck':
      return { speed: 1.15, loops: 1.55, tremor: 1.7, pauseMs: 120, arrowMs: 280, pointTaps: 2, pulse: 0.72 };
    case 'cold':
      return { speed: 1.45, loops: 1.1, tremor: 0.35, pauseMs: 70, arrowMs: 195, pointTaps: 1, pulse: 0.6 };
    case 'sleepy':
      return { speed: 1.08, loops: 1.15, tremor: 0.8, pauseMs: 125, arrowMs: 290, pointTaps: 1, pulse: 0.45 };
    case 'playful':
    default:
      return { speed: 1.38, loops: 1.35, tremor: 1.1, pauseMs: 85, arrowMs: 230, pointTaps: 2, pulse: 0.78 };
  }
}

/**
 * Generates an organic hand-drawn streamer lasso/circle path ("khoanh khoanh")
 * around a square center with natural ellipse eccentricity, wobble, and drift.
 */
export function buildStreamerCirclePath(
  cx: number,
  cy: number,
  radiusPx = 42,
  loops = 1.65,
  tremor = 1.2,
  rng: () => number = Math.random
): Array<{ x: number; y: number; progress: number }> {
  const safeLoops = clamp(loops, 1.0, 2.6);
  const steps = Math.round(safeLoops * 22);
  const startAngle = -Math.PI * 0.45 + (rng() - 0.5) * 0.7;
  const dir = rng() < 0.8 ? 1 : -1;
  const rx = radiusPx * (0.94 + rng() * 0.14);
  const ry = radiusPx * (0.9 + rng() * 0.16);
  const driftX = (rng() - 0.5) * 5;
  const driftY = (rng() - 0.5) * 5;
  const pts: Array<{ x: number; y: number; progress: number }> = [];

  for (let i = 0; i <= steps; i++) {
    const u = i / steps;
    const easeU = u < 0.15 ? (u / 0.15) ** 1.3 * 0.15 : u > 0.85 ? 1 - ((1 - u) / 0.15) ** 1.2 * 0.15 : u;
    const angle = startAngle + dir * easeU * safeLoops * Math.PI * 2;
    const wobble = Math.sin(angle * 3.1 + rng() * 0.15) * (1.2 + tremor * 0.85);
    const spiral = (u - 0.5) * 4.5;
    const px = clamp(cx + Math.cos(angle) * (rx + wobble + spiral) + driftX * u + gaussRand(rng) * tremor * 0.65, 8, 792);
    const py = clamp(cy + Math.sin(angle) * (ry + wobble - spiral * 0.6) + driftY * u + gaussRand(rng) * tremor * 0.65, 8, 792);
    pts.push({ x: px, y: py, progress: clamp(u * 1.12, 0, 1) });
  }
  return pts;
}

/**
 * Generates a rhythmic pointing/tapping ("chỉ chỉ") wiggle between two points or on a square.
 */
export function buildStreamerPointPath(
  cx: number,
  cy: number,
  taps = 2,
  amplitude = 14,
  targetX?: number,
  targetY?: number,
  rng: () => number = Math.random
): Array<{ x: number; y: number; clicking: boolean }> {
  const safeTaps = Math.max(1, Math.min(4, taps));
  const stepsPerTap = 10;
  let ux = 0.72;
  let uy = 0.69;
  if (targetX !== undefined && targetY !== undefined) {
    const dx = targetX - cx;
    const dy = targetY - cy;
    const d = Math.hypot(dx, dy);
    if (d > 5) {
      ux = dx / d;
      uy = dy / d;
    }
  }
  const pts: Array<{ x: number; y: number; clicking: boolean }> = [];
  for (let t = 0; t < safeTaps; t++) {
    for (let i = 0; i < stepsPerTap; i++) {
      const u = i / (stepsPerTap - 1);
      const jab = Math.sin(u * Math.PI) * amplitude * (0.9 + rng() * 0.2);
      pts.push({
        x: clamp(cx - ux * jab + gaussRand(rng) * 0.9, 8, 792),
        y: clamp(cy - uy * jab + gaussRand(rng) * 0.9, 8, 792),
        clicking: u >= 0.42 && u <= 0.68,
      });
    }
  }
  return pts;
}

/**
 * Builds a complete choreographed streamer mouse script synchronized with
 * multi-ply alternating arrows (Shiro + Opponent) and target circles.
 */
export function buildStreamerCursorScript(opts: {
  orientation: 'w' | 'b';
  emotion: StreamerCursorEmotion;
  arrows: StreamerScriptArrow[];
  circles: StreamerScriptCircle[];
  startPos?: { x: number; y: number };
  candidateSquare?: Square;
  timeScramble?: boolean;
  rng?: () => number;
}): StreamerCursorScript {
  const rng = opts.rng ?? Math.random;
  const isScramble = Boolean(opts.timeScramble);
  const kin = emotionKinematics(opts.emotion, isScramble);
  const frames: StreamerCursorFrame[] = [];

  let curX = opts.startPos?.x ?? 400;
  let curY = opts.startPos?.y ?? 400;
  let tMs = 0;
  let revealedArrows = 0;
  let revealedCircles = 0;

  const pushFrame = (
    x: number,
    y: number,
    dtMs: number,
    gesture: StreamerCursorGestureKind,
    pressing: boolean,
    clicking: boolean,
    activeArrowIdx: number,
    arrowProgress: number,
    activeCircleIdx: number,
    circleProgress: number
  ) => {
    const prevX = frames.length > 0 ? frames[frames.length - 1].x : curX;
    const vx = (x - prevX) / Math.max(8, dtMs);
    const tiltDeg = clamp(vx * 18, -14, 14);
    tMs += Math.max(10, Math.round(dtMs));
    frames.push({
      x: clamp(x, 6, 794),
      y: clamp(y, 6, 794),
      tMs,
      gesture,
      pressing,
      clicking,
      tiltDeg,
      activeArrowIdx,
      arrowProgress: clamp(arrowProgress, 0, 1),
      revealedArrows,
      activeCircleIdx,
      circleProgress: clamp(circleProgress, 0, 1),
      revealedCircles,
      pulseIntensity: kin.pulse,
    });
    curX = x;
    curY = y;
  };

  const travelTo = (tx: number, ty: number, speedMult = 1.0, activeArrowIdx = -1, arrowProgress = 0) => {
    const seg = generateWindMousePath(curX, curY, tx, ty, rng, {
      gravity: isScramble ? 13.5 : 9.0 + speedMult * 0.8,
      wind: isScramble ? 1.5 : Math.max(1.2, 2.2 + kin.tremor * 0.9),
      maxStep: isScramble ? 26 : 16.5 * clamp(speedMult, 0.85, 1.4),
      timeScramble: isScramble,
      allowOvershoot: !isScramble,
    });
    const dt = Math.max(10, seg.durationMs / Math.max(1, seg.points.length - 1));
    for (let i = 1; i < seg.points.length; i++) {
      pushFrame(seg.points[i].x, seg.points[i].y, dt, 'move', false, false, activeArrowIdx, arrowProgress, -1, 0);
    }
  };

  // Phase 1: Emotional intro hover / two-candidate hesitation ("thinking with the mouse")
  if (!isScramble && opts.candidateSquare && opts.arrows.length > 0 && opts.candidateSquare !== opts.arrows[0].from) {
    const candPt = sqLanding(opts.candidateSquare, opts.orientation, 0.14, rng);
    travelTo(candPt.x, candPt.y, 1.05);
    pushFrame(candPt.x + gaussRand(rng) * 2.5, candPt.y + gaussRand(rng) * 2.0, 90, 'hoverScan', false, false, -1, 0, -1, 0);
    pushFrame(candPt.x - gaussRand(rng) * 2.2, candPt.y + gaussRand(rng) * 1.8, 95, 'hoverScan', false, false, -1, 0, -1, 0);
  }
  if (opts.circles.length > 0 && !isScramble) {
    const heroPt = sqLanding(opts.circles[0].square, opts.orientation, 0.10, rng);
    if (opts.emotion === 'tense' || opts.emotion === 'stuck') {
      travelTo(heroPt.x, heroPt.y, 1.15);
      const scanSteps = 10;
      for (let i = 0; i < scanSteps; i++) {
        const u = i / (scanSteps - 1);
        const sx = heroPt.x + Math.sin(u * Math.PI * 2) * (opts.emotion === 'stuck' ? 24 : 15) + gaussRand(rng) * kin.tremor;
        const sy = heroPt.y + Math.sin(u * Math.PI * 4) * (opts.emotion === 'stuck' ? 10 : 6) + gaussRand(rng) * kin.tremor;
        pushFrame(sx, sy, 18, 'hoverScan', false, false, -1, 0, -1, 0);
      }
    }
  }

  // Phase 2: Streamer circling ("khoanh khoanh") around the primary key square
  const maxIntroCircles = Math.min(opts.circles.length, 1);
  for (let cIdx = 0; cIdx < maxIntroCircles; cIdx++) {
    const c = opts.circles[cIdx];
    const cc = sqLanding(c.square, opts.orientation, 0.08, rng);
    travelTo(cc.x + 26, cc.y - 22, 1.25);
    const loopPts = buildStreamerCirclePath(cc.x, cc.y, 43, kin.loops, kin.tremor, rng);
    const stepMs = Math.round(clamp((340 / kin.speed) / Math.max(12, loopPts.length), 11, 20));
    for (let i = 0; i < loopPts.length; i++) {
      pushFrame(
        loopPts[i].x,
        loopPts[i].y,
        stepMs,
        'circle',
        true,
        i === 0,
        -1,
        0,
        cIdx,
        loopPts[i].progress
      );
    }
    revealedCircles = cIdx + 1;
    pushFrame(cc.x + gaussRand(rng) * 3, cc.y + gaussRand(rng) * 3, Math.round(kin.pauseMs * 0.45), 'point', false, false, -1, 0, -1, 0);
  }

  // Phase 3: Sequential right-click 4–6 ply PV drawing (160–320ms/arrow, Gaussian off-center landing)
  for (let aIdx = 0; aIdx < opts.arrows.length; aIdx++) {
    const a = opts.arrows[aIdx];
    const p1 = sqLanding(a.from, opts.orientation, 0.13, rng);
    const p2 = sqLanding(a.to, opts.orientation, 0.13, rng);
    const speedForSide = a.side === 'opponent' ? 1.18 : 1.32;
    travelTo(p1.x, p1.y, speedForSide);

    const beatMs = a.side === 'opponent' ? Math.round(kin.pauseMs * 1.1) : kin.pauseMs;
    const beatSteps = Math.max(2, Math.round(beatMs / 32));
    for (let b = 0; b < beatSteps; b++) {
      pushFrame(
        p1.x + gaussRand(rng) * kin.tremor * 0.45,
        p1.y + gaussRand(rng) * kin.tremor * 0.45,
        Math.round(beatMs / beatSteps),
        'move',
        false,
        b === beatSteps - 1,
        aIdx,
        0,
        -1,
        0
      );
    }

    const dx = p2.x - p1.x;
    const dy = p2.y - p1.y;
    const len = Math.hypot(dx, dy) || 1;
    const perpX = -dy / len;
    const perpY = dx / len;
    const arc = a.curveOffset ? a.curveOffset : Math.min(22, len * 0.065);
    const drawSteps = isScramble ? 9 : 14;
    const drawDur = Math.round(clamp(kin.arrowMs * (a.side === 'opponent' ? 1.06 : 0.96) * clamp(len / 240, 0.80, 1.18), 160, 320));
    const dtDraw = Math.max(11, Math.round(drawDur / drawSteps));

    for (let i = 0; i <= drawSteps; i++) {
      const u = i / drawSteps;
      // Smooth ease-in-out with slight human acceleration
      const ease = u < 0.5 ? 2 * u * u : 1 - ((-2 * u + 2) ** 2) / 2;
      const bump = Math.sin(Math.PI * u) * arc;
      const x = p1.x + dx * ease + perpX * bump + gaussRand(rng) * kin.tremor * 0.4 * (1 - u * 0.4);
      const y = p1.y + dy * ease + perpY * bump + gaussRand(rng) * kin.tremor * 0.4 * (1 - u * 0.4);
      pushFrame(x, y, dtDraw, 'drawArrow', true, false, aIdx, ease, -1, 0);
    }

    revealedArrows = aIdx + 1;

    // Emphasize checks / captures / final payoff move with expressive tap-tap ("chỉ chỉ")
    const isLast = aIdx === opts.arrows.length - 1;
    if (isLast || a.isCheck || (a.isCapture && aIdx === 0)) {
      const tapPts = buildStreamerPointPath(
        p2.x,
        p2.y,
        isLast ? kin.pointTaps : 1,
        isLast ? 13 : 9,
        p1.x,
        p1.y,
        rng
      );
      for (const tp of tapPts) {
        pushFrame(
          tp.x,
          tp.y,
          17,
          opts.emotion === 'brilliant' && isLast ? 'celebrate' : 'point',
          false,
          tp.clicking,
          -1,
          0,
          -1,
          0
        );
      }
    }
  }

  // Phase 4: Circle any remaining secondary target/king square ("khoanh khoanh" payoff)
  for (let cIdx = 1; cIdx < Math.min(opts.circles.length, 2); cIdx++) {
    const c = opts.circles[cIdx];
    const cc = sqLanding(c.square, opts.orientation, 0.08, rng);
    travelTo(cc.x + 26, cc.y - 22, 1.28);
    const loopPts = buildStreamerCirclePath(cc.x, cc.y, 41, Math.max(1.05, kin.loops * 0.72), kin.tremor, rng);
    const stepMs = Math.round(clamp((280 / kin.speed) / Math.max(12, loopPts.length), 11, 20));
    for (let i = 0; i < loopPts.length; i++) {
      pushFrame(loopPts[i].x, loopPts[i].y, stepMs, 'circle', true, i === 0, -1, 0, cIdx, loopPts[i].progress);
    }
    revealedCircles = cIdx + 1;
  }

  // Ensure all circles/arrows are marked revealed by final hold frame
  revealedArrows = opts.arrows.length;
  revealedCircles = opts.circles.length;

  // Brief natural settle hold at the final square (no abrupt pop-out)
  const holdSteps = 7;
  for (let h = 0; h < holdSteps; h++) {
    const drift = Math.sin((h / holdSteps) * Math.PI * 2) * (opts.emotion === 'tense' ? 3.5 : 1.6);
    pushFrame(curX + drift, curY - drift * 0.6, 30, 'point', false, false, -1, 0, -1, 0);
  }

  return {
    frames,
    totalDurationMs: tMs,
    emotion: opts.emotion,
  };
}

/**
 * Subtle idle emotion-driven cursor script when Shiro is thinking in tense/stuck positions
 * WITHOUT cluttering the board with arrows (natural streamer fidget / hover).
 */
export function buildIdleEmotionCursorScript(opts: {
  orientation: 'w' | 'b';
  emotion: StreamerCursorEmotion;
  focusSquare: Square;
  altSquare?: Square;
  startPos?: { x: number; y: number };
  rng?: () => number;
}): StreamerCursorScript {
  const rng = opts.rng ?? Math.random;
  const kin = emotionKinematics(opts.emotion);
  const frames: StreamerCursorFrame[] = [];
  let curX = opts.startPos?.x ?? 400;
  let curY = opts.startPos?.y ?? 400;
  let tMs = 0;

  const focus = sqLanding(opts.focusSquare, opts.orientation, 0.14, rng);
  const alt = opts.altSquare ? sqLanding(opts.altSquare, opts.orientation, 0.14, rng) : null;

  const seg = generateBallisticInertiaPath(curX, curY, focus.x, focus.y, rng, {
    urgency: kin.speed * 0.85,
    allowOvershoot: true,
  });
  const dt = seg.durationMs / Math.max(1, seg.points.length - 1);
  for (const pt of seg.points) {
    tMs += Math.max(12, Math.round(dt));
    frames.push({
      x: pt.x,
      y: pt.y,
      tMs,
      gesture: 'move',
      pressing: false,
      clicking: false,
      tiltDeg: clamp(((pt.x - curX) / Math.max(8, dt)) * 14, -10, 10),
      activeArrowIdx: -1,
      arrowProgress: 0,
      revealedArrows: 0,
      activeCircleIdx: -1,
      circleProgress: 0,
      revealedCircles: 0,
      pulseIntensity: kin.pulse * 0.55,
    });
    curX = pt.x;
    curY = pt.y;
  }

  // Gentle fidget / circling / glance between focus and alt
  const swirl = buildStreamerCirclePath(focus.x, focus.y, 26, 1.05, kin.tremor * 0.7, rng);
  for (const pt of swirl) {
    tMs += 26;
    frames.push({
      x: pt.x,
      y: pt.y,
      tMs,
      gesture: 'hoverScan',
      pressing: false,
      clicking: false,
      tiltDeg: clamp(((pt.x - curX) / 26) * 10, -8, 8),
      activeArrowIdx: -1,
      arrowProgress: 0,
      revealedArrows: 0,
      activeCircleIdx: -1,
      circleProgress: 0,
      revealedCircles: 0,
      pulseIntensity: kin.pulse * 0.5,
    });
    curX = pt.x;
    curY = pt.y;
  }

  if (alt) {
    const hop = generateBallisticInertiaPath(curX, curY, alt.x, alt.y, rng, {
      urgency: kin.speed * 0.78,
      allowOvershoot: false,
    });
    const hopDt = hop.durationMs / Math.max(1, hop.points.length - 1);
    for (const pt of hop.points) {
      tMs += Math.max(12, Math.round(hopDt));
      frames.push({
        x: pt.x,
        y: pt.y,
        tMs,
        gesture: 'move',
        pressing: false,
        clicking: false,
        tiltDeg: clamp(((pt.x - curX) / Math.max(8, hopDt)) * 12, -9, 9),
        activeArrowIdx: -1,
        arrowProgress: 0,
        revealedArrows: 0,
        activeCircleIdx: -1,
        circleProgress: 0,
        revealedCircles: 0,
        pulseIntensity: kin.pulse * 0.45,
      });
      curX = pt.x;
      curY = pt.y;
    }
  }

  return {
    frames,
    totalDurationMs: tMs,
    emotion: opts.emotion,
  };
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
