export const SHIRO_FLAVOR_MAX_EVAL_GAP = 0.15;
export const SHIRO_FLAVOR_MAX_EP_LOSS = 0.025;
export const SHIRO_FLAVOR_MIN_CLOCK_SEC = 20;

export const SHIRO_TEMPO_MIN_MULT = 0.75;
export const SHIRO_TEMPO_MAX_MULT = 1.45;
export const SHIRO_TEMPO_MAX_WAIT_SEC = 4.5;
export const SHIRO_TEMPO_MIN_CLOCK_BLITZ_SEC = 20;
export const SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC = 30;
export const SHIRO_TEMPO_MAX_CLOCK_FRACTION = 0.06;

export type ShiroIntentFlavor = 'NONE' | 'AGGRESSIVE' | 'SOLID' | 'TRICKY' | 'SHOWOFF';
export type ShiroChatTempoIntent = 'NONE' | 'TAUNT_OR_RUSH' | 'CALM_SLOW';
export type ShiroTempoMode = 'NORMAL' | 'DRAMATIC_PAUSE' | 'TAUNT_PAUSE' | 'RUSH_SNAP' | 'EXCITED_FAST';

export interface ShiroChatIntentResult {
  flavor: ShiroIntentFlavor;
  tempoIntent: ShiroChatTempoIntent;
  flavorHintVi: string;
}

export interface FlavorCandidateInput {
  uci: string;
  san: string;
  piece: string; // p, n, b, r, q, k
  fromSquare: string;
  toSquare: string;
  myEval: number;
  myMate: number | null;
  epLoss: number;
  leavesHanging: boolean;
  isCapture: boolean;
  isCheck: boolean;
  isCastling: boolean;
  isQueenTrade?: boolean;
  color: 'w' | 'b';
}

export interface FlavorOverrideResult {
  applied: boolean;
  selectedUci: string | null;
  flavor: ShiroIntentFlavor;
  evalGap: number;
  labelVi: string;
  reasonVi: string;
}

export interface TempoOverrideInput {
  baseDelaySec: number;
  secsLeft: number;
  isBullet: boolean;
  tilt: number;
  confidence: number;
  isSweetTrap?: boolean;
  hasHesitate?: boolean;
  chatTempoIntent?: ShiroChatTempoIntent;
  cursorStyle?: string;
  rng?: () => number;
}

export interface TempoOverrideResult {
  mode: ShiroTempoMode;
  multiplier: number;
  adjustedDelaySec: number;
  blockedByClock: boolean;
  labelVi: string;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

export const FLAVOR_LABELS_VI: Record<ShiroIntentFlavor, string> = {
  NONE: '',
  AGGRESSIVE: 'Gu hổ báo',
  SOLID: 'Gu chắc tay',
  TRICKY: 'Gu gài bẫy',
  SHOWOFF: 'Gu biểu diễn',
};

/**
 * Đọc ý định nhẹ từ tin nhắn chat tiếng Việt của người chơi (0 token LLM).
 * Chỉ trả về gợi ý gu đánh ("vô thưởng vô phạt") và gợi ý nhịp thời gian.
 */
export function detectShiroIntentFromChat(userMessage?: string | null): ShiroChatIntentResult {
  const low = String(userMessage || '').toLowerCase().trim();
  if (!low) {
    return { flavor: 'NONE', tempoIntent: 'NONE', flavorHintVi: '' };
  }

  let flavor: ShiroIntentFlavor = 'NONE';
  if (/(thí|khô máu|húng|săn vua|hổ báo|tấn công|đẩy tốt h|đẩy tốt g|chiếu|khét|máu chiến)/i.test(low)) {
    flavor = 'AGGRESSIVE';
  } else if (/(an toàn|chắc tay|đánh chắc|phòng thủ|thủ chắc|giữ quân|điềm tĩnh)/i.test(low)) {
    flavor = 'SOLID';
  } else if (/(gài bẫy|đặt bẫy|lừa|troll|cà khịa|nhây|quái chiêu|bịp)/i.test(low)) {
    flavor = 'TRICKY';
  } else if (/(màu mè|biểu diễn|flex|đẹp mắt|nghệ|đỉnh cao|gáy)/i.test(low)) {
    flavor = 'SHOWOFF';
  }

  let tempoIntent: ShiroChatTempoIntent = 'NONE';
  if (/(nhanh lên|lẹ lên|câu giờ|lâu thế|lâu quá|rùa|chậm thế|đi nhanh|hết giờ)/i.test(low)) {
    tempoIntent = 'TAUNT_OR_RUSH';
  } else if (/(từ từ|bình tĩnh|đừng vội|chậm lại|nghỉ xíu|thở đi)/i.test(low)) {
    tempoIntent = 'CALM_SLOW';
  }

  return {
    flavor,
    tempoIntent,
    flavorHintVi: FLAVOR_LABELS_VI[flavor],
  };
}

/**
 * Suy ra gu tự nhiên của Shiro từ tâm trạng hiện tại (không cần chat).
 */
export function inferNaturalShiroFlavor(params: {
  tilt: number;
  confidence: number;
  fatigue: number;
  hasSweetTrap?: boolean;
}): ShiroIntentFlavor {
  if (params.hasSweetTrap) return 'TRICKY';
  if (params.tilt >= 6.5) return 'AGGRESSIVE';
  if (params.confidence >= 8.0) return 'SHOWOFF';
  if (params.fatigue >= 6.5) return 'SOLID';
  return 'TRICKY';
}

function scoreCandidateForFlavor(c: FlavorCandidateInput, flavor: ShiroIntentFlavor): number {
  const fromRank = parseInt(c.fromSquare[1] || '1', 10);
  const toRank = parseInt(c.toSquare[1] || '1', 10);
  const toFile = c.toSquare.charCodeAt(0) - 97; // 0..7
  const adv = c.color === 'w' ? toRank - fromRank : fromRank - toRank;
  const isCenter = toFile >= 2 && toFile <= 5 && toRank >= 3 && toRank <= 6;
  const isFlankPawn = c.piece === 'p' && (toFile <= 1 || toFile >= 6);

  if (flavor === 'AGGRESSIVE') {
    let s = 0;
    if (c.isCheck) s += 1.2;
    if (c.isCapture) s += 0.7;
    if (c.piece === 'p' && adv > 0) s += 0.65;
    if (isFlankPawn && adv > 0) s += 0.45;
    if (adv > 0 && (c.piece === 'q' || c.piece === 'n' || c.piece === 'b')) s += 0.35;
    if (c.isQueenTrade) s -= 0.7;
    return s;
  }
  if (flavor === 'SOLID') {
    let s = 0;
    if (c.isCastling) s += 1.2;
    if (!c.isCapture && !isFlankPawn) s += 0.45;
    if (isCenter && (c.piece === 'n' || c.piece === 'b' || c.piece === 'p')) s += 0.35;
    if (c.isQueenTrade) s += 0.35;
    if (isFlankPawn && adv > 0) s -= 0.35;
    return s;
  }
  if (flavor === 'TRICKY') {
    let s = 0;
    if (c.piece === 'n') s += 0.75;
    if (!c.isCapture && isCenter) s += 0.45;
    if (c.isQueenTrade) s -= 0.8;
    if (isFlankPawn && adv === 1) s += 0.35;
    return s;
  }
  if (flavor === 'SHOWOFF') {
    let s = 0;
    if (c.piece === 'q' || c.piece === 'r' || c.piece === 'b') s += 0.5;
    if (isCenter) s += 0.5;
    if (c.isCheck) s += 0.6;
    if (c.isQueenTrade) s -= 0.5;
    return s;
  }
  return 0;
}

/**
 * [SAFE FLAVOR OVERRIDE] Chỉ chọn lại nước trong Top-3 Maia3 khi các nước gần như ngang cơ:
 *  - Δeval <= 0.15 tốt, EP loss <= 0.025, không treo quân, không chiếu/dính mate
 *  - Tắt hoàn toàn khi đồng hồ < 20s hoặc đang ở khai cuộc cứng
 */
export function selectShiroFlavorMove(params: {
  topCandidates: FlavorCandidateInput[];
  bestEval: number;
  currentChosenUci: string;
  secsLeft: number;
  inCheck: boolean;
  isMateThreat: boolean;
  isBookMove: boolean;
  flavor: ShiroIntentFlavor;
  fromChat?: boolean;
}): FlavorOverrideResult {
  const none: FlavorOverrideResult = {
    applied: false,
    selectedUci: null,
    flavor: params.flavor,
    evalGap: 0,
    labelVi: '',
    reasonVi: '',
  };

  if (
    params.flavor === 'NONE' ||
    params.secsLeft < SHIRO_FLAVOR_MIN_CLOCK_SEC ||
    params.inCheck ||
    params.isMateThreat ||
    params.isBookMove
  ) {
    return none;
  }

  const top3 = params.topCandidates.slice(0, 3);
  const safeEqual = top3.filter((c) => {
    if (c.leavesHanging) return false;
    if (c.myMate !== null && c.myMate < 0) return false;
    const evalGap = Math.max(0, params.bestEval - c.myEval);
    return evalGap <= SHIRO_FLAVOR_MAX_EVAL_GAP && c.epLoss <= SHIRO_FLAVOR_MAX_EP_LOSS;
  });

  if (safeEqual.length < 2) {
    return none;
  }

  let bestCand = safeEqual[0];
  let bestScore = -999;
  for (const cand of safeEqual) {
    const score = scoreCandidateForFlavor(cand, params.flavor);
    if (score > bestScore + 1e-6) {
      bestScore = score;
      bestCand = cand;
    }
  }

  if (bestScore <= 0.15 || bestCand.uci === params.currentChosenUci) {
    return none;
  }

  const evalGap = Number(Math.max(0, params.bestEval - bestCand.myEval).toFixed(2));
  const label = FLAVOR_LABELS_VI[params.flavor];
  return {
    applied: true,
    selectedUci: bestCand.uci,
    flavor: params.flavor,
    evalGap,
    labelVi: params.fromChat ? `${label} (theo ý anh)` : label,
    reasonVi: `Chọn nước ngang cơ (${bestCand.san}, Δ${evalGap.toFixed(2)}) hợp ${label.toLowerCase()}`,
  };
}

/**
 * [BOUNDED TEMPO OVERRIDE] Điều chỉnh nhịp suy nghĩ theo cảm xúc/chat với khóa an toàn cứng:
 *  - Kẹp hệ số [0.75x, 1.45x]
 *  - Tắt hoàn toàn phần kéo dài khi đồng hồ thấp (<20s Blitz, <30s Bullet)
 *  - Tổng thời gian sau khi tăng không vượt min(4.5s, 6% đồng hồ còn lại)
 */
export function computeShiroTempoOverride(input: TempoOverrideInput): TempoOverrideResult {
  const baseSec = Math.max(0.15, Number(input.baseDelaySec) || 0.5);
  const secsLeft = Math.max(0, Number(input.secsLeft) || 0);
  const minClock = input.isBullet ? SHIRO_TEMPO_MIN_CLOCK_BULLET_SEC : SHIRO_TEMPO_MIN_CLOCK_BLITZ_SEC;
  const rng = input.rng || Math.random;

  if (secsLeft < minClock) {
    return {
      mode: 'NORMAL',
      multiplier: 1.0,
      adjustedDelaySec: baseSec,
      blockedByClock: true,
      labelVi: '',
    };
  }

  let mode: ShiroTempoMode = 'NORMAL';
  let mult = 1.0;
  let labelVi = '';

  if (input.hasHesitate) {
    mode = 'DRAMATIC_PAUSE';
    mult = 1.28;
    labelVi = 'Khựng nhớ [HESITATE]';
  } else if (input.isSweetTrap) {
    mode = 'DRAMATIC_PAUSE';
    mult = 1.22 + rng() * 0.20;
    labelVi = 'Khựng cười thầm';
  } else if (input.chatTempoIntent === 'TAUNT_OR_RUSH') {
    if (input.tilt >= 5.5) {
      mode = 'RUSH_SNAP';
      mult = 0.78;
      labelVi = 'Dỗi bấm vội';
    } else {
      mode = 'TAUNT_PAUSE';
      mult = 1.30;
      labelVi = 'Khựng trêu anh';
    }
  } else if (input.chatTempoIntent === 'CALM_SLOW') {
    mode = 'DRAMATIC_PAUSE';
    mult = 1.18;
    labelVi = 'Điềm tĩnh chậm lại';
  } else if (input.tilt >= 7.0 || input.cursorStyle === 'tilted_flick') {
    mode = 'RUSH_SNAP';
    mult = 0.76 + rng() * 0.08;
    labelVi = 'Cay cú đánh vội';
  } else if (input.confidence >= 8.0) {
    mode = 'EXCITED_FAST';
    mult = 0.82 + rng() * 0.08;
    labelVi = 'Hưng phấn bấm lẹ';
  }

  mult = Number(clamp(mult, SHIRO_TEMPO_MIN_MULT, SHIRO_TEMPO_MAX_MULT).toFixed(2));
  let adjusted = baseSec * mult;
  if (mult > 1.0) {
    const hardCap = Math.min(SHIRO_TEMPO_MAX_WAIT_SEC, Math.max(baseSec, secsLeft * SHIRO_TEMPO_MAX_CLOCK_FRACTION));
    adjusted = Math.min(adjusted, hardCap);
  } else {
    adjusted = Math.max(0.18, adjusted);
  }

  return {
    mode,
    multiplier: mult,
    adjustedDelaySec: Number(adjusted.toFixed(3)),
    blockedByClock: false,
    labelVi,
  };
}
