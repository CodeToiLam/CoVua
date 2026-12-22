import { Chess, Color, Move, PieceSymbol, Square } from 'chess.js';
import { PIECE_VALUES } from './chessCore';
import {
  PlanStatus,
  ShiroFacet,
  pickFacetOfflineEn,
  pickFacetQuietLineEn,
  sanitizeFacetText,
} from './shiroFacetsPlan';

export const SHIRO_MODEL = 'qwen/qwen4-35b-a3b';
export const NVIDIA_NIM_ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions';
export const SHIRO_HARD_TIMEOUT_MS = 3500;
export const SHIRO_MIN_NATURAL_MS = 800;
export const SHIRO_LOW_CLOCK_BYPASS_SEC = 15;
export const SHIRO_FAST_RECAPTURE_BYPASS_MS = 400;
export const SHIRO_AUTO_SPEAK_PROB = 0.4;
export const SHIRO_MAX_REQS_PER_MIN = 36;

export const SWEET_TRAP_MIN_MAIA_PROB = 0.25;
export const SWEET_TRAP_MIN_EVAL_DROP = 1.2;
export const MEMORY_CLEAR_RETENTION = 0.55;
export const MEMORY_FADING_MIN_RETENTION = 0.20;
export const HESITATE_MARKER = '[HESITATE]';

export type ShiroEventFlag = '' | 'SWEET_TRAP';
export type MemoryCueTier = 'NONE' | 'FADING_MEMORY' | 'CLEAR_MEMORY';
export type ShiroChatLanguage = 'en' | 'vi';

export const DEFAULT_SHIRO_CHAT_LANGUAGE: ShiroChatLanguage = 'en';
export const DEFAULT_VOICE_ENABLED = false;

const VI_STRICT_CHARS_RE =
  /[ăâđêôơưĂÂĐÊÔƠƯạảãấầẩẫậắằẳẵặẹẻẽếềểễệỉĩọỏốồổỗộớờởỡợụủứừửữựỳỷỹỵẠẢÃẤẦẨẪẬẮẰẲẴẶẸẺẼẾỀỂỄỆỈĨỌỎỐỒỔỖỘỚỜỞỠỢỤỦỨỪỬỮỰỲỶỸỴ]/g;

const VI_COMMON_WORDS_RE =
  /\b(?:không|chưa|mình|được|đang|nhưng|nước|chiếu|tượng|hậu|trắng|đen|thế cờ|bàn cờ|anh ơi|nha em)\b/i;

const MOOD_VI_TO_EN: Record<string, string> = {
  'yandere khô máu': '🔪 Yandere Berserk ♡',
  'trượt tay': '🥺 Oops, tiny misclick...',
  'hihi săn vua': '😈 King-Hunt Gremlin~ ♡',
  'ngọt ngào rình mồi': '🌸 Sweet Gambit Hunter',
  'bình tĩnh': '🌸 Calm & Focused',
};

const MOTIF_VI_TO_EN: Record<string, string> = {
  'hàng ngang cuối': 'back rank',
  'bắt đôi': 'fork',
  'ghim': 'pin',
  'xuyên táo': 'skewer',
  'hở vua': 'king safety',
  'an toàn vua': 'king safety',
  'treo quân': 'hanging piece',
  'mất quân': 'dropped piece',
  'tấn công mở': 'discovered attack',
  'tàn cuộc': 'endgame',
  'khai cuộc': 'opening',
};

export function containsVietnameseText(text?: string | null): boolean {
  const s = String(text || '');
  if (!s) return false;
  VI_STRICT_CHARS_RE.lastIndex = 0;
  if (VI_STRICT_CHARS_RE.test(s)) return true;
  return VI_COMMON_WORDS_RE.test(s);
}

function translateTagForEn(value: string | undefined, table: Record<string, string>, fallback = ''): string {
  const raw = String(value || '').trim();
  if (!raw) return fallback;
  const low = raw.toLowerCase();
  for (const [k, v] of Object.entries(table)) {
    if (low.includes(k)) return v;
  }
  return containsVietnameseText(raw) ? fallback : raw;
}

export function normalizeShiroChatLang(lang?: string | null): ShiroChatLanguage {
  const v = String(lang || '').trim().toLowerCase();
  return v === 'vi' || v === 'vn' || v === 'vietnamese' ? 'vi' : 'en';
}

export interface ShiroHistoryTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface SweetTrapDetection {
  isSweetTrap: boolean;
  eventFlag: ShiroEventFlag;
  maiaProb: number;
  evalDrop: number;
  badgeVi: string;
  promptHint: string;
}

export interface MemoryCueResult {
  tier: MemoryCueTier;
  retention: number;
  isKingZoneChunk: boolean;
  motifLabel: string;
  extraPauseMs: number;
  requiresHesitateMarker: boolean;
  badgeVi: string;
  promptHint: string;
}

export interface KingZoneChunkInfo {
  side: Color;
  kingSquare: Square;
  attackedSquares: number;
  shieldPawns: number;
  enemyNearPieces: number;
  dangerScore: number;
  chunkKey: string;
  summaryVi: string;
  summaryEn: string;
}

export interface CaissaLiteFact {
  pieceVi: string;
  dest: string;
  capturedVi: string;
  isCheck: boolean;
  isCheckmate: boolean;
  isPin: boolean;
  isFork: boolean;
  tacticalTag: string;
  line: string;
}

export interface ShiroCognitiveMeta {
  eventFlag?: ShiroEventFlag;
  sweetTrapBadge?: string;
  memoryTier?: MemoryCueTier;
  memoryRetention?: number;
  memoryBadge?: string;
  milestoneTag?: string;
  flavorLabelVi?: string;
  tempoLabelVi?: string;
  boardFactLine?: string;
  neuralTagVi?: string;
  facetLabel?: string;
  planStatus?: PlanStatus;
  ifLineEn?: string;
  hasHesitate?: boolean;
}

export interface ShiroChatContext {
  moodLabel: string;
  tilt: number;
  confidence: number;
  fatigue: number;
  evalText?: string;
  eventDesc?: string;
  eventFlag?: ShiroEventFlag;
  maiaTrapProb?: number;
  evalDrop?: number;
  memoryTier?: MemoryCueTier;
  memoryRetention?: number;
  memoryMotifLabel?: string;
  milestoneTag?: string;
  kingZoneSummary?: string;
  boardFact?: string;
  neuralTagVi?: string;
  neuralTagEn?: string;
  facet?: ShiroFacet;
  planStatus?: PlanStatus;
  ifLine?: string;
  decidedMoveDesc?: string;
  userMessage?: string;
  recentHistory?: ShiroHistoryTurn[];
  chatLanguage?: ShiroChatLanguage;
  playerTriggerTag?: string;
}

export interface ShiroNimPayload {
  model: string;
  messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>;
  max_tokens: number;
  temperature: number;
  stream: boolean;
  reasoning_effort: 'none';
  chat_template_kwargs: { enable_thinking: false };
}

export const SHIRO_SYSTEM_PROMPT =
  "Bạn là Kurogane Shiro, một cô em gái streamer cờ vua Anime dễ thương ngọt ngào nhưng đánh Gambit rất tàn bạo kiểu Yandere nhẹ. " +
  "Luôn xưng 'em' và gọi người xem/đối thủ là 'anh'. " +
  "Bạn vừa CHỐT CỨNG nước đi trong đầu (tuyệt đối không đổi nước cờ, không gợi ý nước khác, không đọc mã tọa độ khô khan như máy). " +
  "QUY TẮC SỰ THẬT (Caïssa-Lite): Nếu có dòng [SỰ THẬT BÀN CỜ], CHỈ bình luận dựa trên sự thật đó; TUYỆT ĐỐI KHÔNG tự bịa đòn chiếu, ăn quân, ghim hay bắt đôi nếu ghi 'không'. " +
  "Nếu nhận [KÝ ỨC MỜ NHẠT], hãy lẩm bẩm bối rối nhớ mang máng từng bị đau ở thế này và chèn nhẹ [HESITATE] ở chỗ ngập ngừng. " +
  "Nếu nhận sự kiện SWEET_TRAP, hãy hào hứng kiểu streamer bắt thóp tâm lý khi anh đi nước trông rất tự nhiên nhưng lại dính bẫy tụt thế. " +
  "Phong cách nói chuyện kiểu STREAMER đang livestream đánh cờ: tự lẩm bẩm suy nghĩ, bắt nhịp theo câu trước và thế cờ, " +
  "nói đúng 1-2 câu ngắn (tối đa 25-40 từ tiếng Việt tự nhiên), chêm nhẹ cảm xúc (~, ♡, ☆, hihi, ư~, ㅠㅠ). " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI (ưu tiên câu kể, nhận xét, cảm thán tự nhiên; KHÔNG hỏi liên tục). " +
  "CHỈ xuất văn bản thuần túy để stream chữ mượt mà; KHÔNG dùng JSON, KHÔNG markdown, không giải thích dài dòng.";

export const SHIRO_SYSTEM_PROMPT_EN =
  "You are Kurogane Shiro, English Chess VTuber (cute, sharp, teasing). " +
  "Reply 100% English (even to Vietnamese). Move locked; never read UCI. " +
  "Slang: juicer, hanging, hope chess, sacking the rook, tempo, dead lost, 'takes, takes, check'. " +
  "Ban 'Great move!'. [FACT]=truth; [IF-PLAN]=hypothetical, never claim it happened! " +
  "1-2 lines (<30 words), plain text, no JSON/markdown.";

const PIECE_VI: Record<string, string> = {
  P: 'Tốt',
  N: 'Mã',
  B: 'Tượng',
  R: 'Xe',
  Q: 'Hậu',
  K: 'Vua',
};

const PIECE_EN: Record<string, string> = {
  P: 'Pawn',
  N: 'Knight',
  B: 'Bishop',
  R: 'Rook',
  Q: 'Queen',
  K: 'King',
};

/**
 * Convert a chess move to natural English streamer intent without raw coordinates.
 */
export function describeMoveNaturalEn(params: {
  san?: string;
  uci?: string;
  isCapture?: boolean;
  isCheck?: boolean;
  isCastling?: boolean;
  isGambitSac?: boolean;
  openingLabel?: string | null;
}): string {
  const s = (params.san || '').trim();
  const uci = (params.uci || '').trim();
  let base = 'playing an active attacking move';

  if (s === 'O-O' || s === '0-0' || (params.isCastling && (uci === 'e1g1' || uci === 'e8g8'))) {
    base = 'castling kingside to tuck the king away';
  } else if (s === 'O-O-O' || s === '0-0-0' || (params.isCastling && (uci === 'e1c1' || uci === 'e8c8'))) {
    base = 'castling queenside to launch an attack';
  } else if (s) {
    const head = s[0];
    if (PIECE_EN[head]) {
      const pEn = PIECE_EN[head].toLowerCase();
      base =
        params.isCapture || s.includes('x')
          ? `snatching a blocker with the ${pEn}`
          : `sending the ${pEn} to a juicy square`;
    } else {
      base =
        params.isCapture || s.includes('x')
          ? 'biting back with a pawn to crack open files'
          : 'pushing a pawn to grab space';
    }
  }

  const tags: string[] = [];
  if (params.isGambitSac) tags.push('gambit sacrifice');
  if (params.isCheck || s.endsWith('+') || s.endsWith('#')) tags.push('check to the king');
  if (params.openingLabel) tags.push(`pet line ${params.openingLabel}`);
  return tags.length > 0 ? `${base} (${tags.join(', ')})` : base;
}

/**
 * Convert a chess move to natural Vietnamese intent so Shiro never reads raw robotic coordinates.
 */
export function describeMoveNaturalVi(params: {
  san?: string;
  uci?: string;
  isCapture?: boolean;
  isCheck?: boolean;
  isCastling?: boolean;
  isGambitSac?: boolean;
  openingLabel?: string | null;
}): string {
  const s = (params.san || '').trim();
  const uci = (params.uci || '').trim();
  let base = 'tung đòn chủ động theo kế hoạch';

  if (s === 'O-O' || s === '0-0' || (params.isCastling && (uci === 'e1g1' || uci === 'e8g8'))) {
    base = 'nhập thành ngắn cho Vua an toàn';
  } else if (s === 'O-O-O' || s === '0-0-0' || (params.isCastling && (uci === 'e1c1' || uci === 'e8c8'))) {
    base = 'nhập thành dài để dồn quân công Vua';
  } else if (s) {
    const head = s[0];
    if (PIECE_VI[head]) {
      const pVi = PIECE_VI[head];
      base = params.isCapture || s.includes('x')
        ? `xách ${pVi} chém gọn quân cản đường`
        : `đưa ${pVi} lên chiếm điểm nóng`;
    } else {
      base = params.isCapture || s.includes('x')
        ? 'cho Tốt cắn ngược mở cột công kích'
        : 'đẩy Tốt mở trận xông lên';
    }
  } else if (uci.length >= 4) {
    base = `dồn quân áp sát khu vực ${uci.slice(2, 4)}`;
  }

  const tags: string[] = [];
  if (params.isGambitSac) tags.push('thí quân kiểu Gambit');
  if (params.isCheck || s.endsWith('+') || s.endsWith('#')) tags.push('chiếu thẳng mặt Vua');
  if (params.openingLabel) tags.push(`bài tủ ${params.openingLabel}`);
  return tags.length > 0 ? `${base} (${tags.join(', ')})` : base;
}

export class ShiroClientQuotaGuard {
  private hits: number[] = [];
  constructor(private readonly maxPerMin = SHIRO_MAX_REQS_PER_MIN) {}

  canConsume(nowMs = Date.now()): boolean {
    const cutoff = nowMs - 60_000;
    this.hits = this.hits.filter((t) => t >= cutoff);
    return this.hits.length < this.maxPerMin;
  }

  record(nowMs = Date.now()): void {
    this.hits.push(nowMs);
  }

  countRecent(nowMs = Date.now()): number {
    const cutoff = nowMs - 60_000;
    this.hits = this.hits.filter((t) => t >= cutoff);
    return this.hits.length;
  }
}

export interface ShouldInvokeShiroParams {
  aiChatEnabled: boolean;
  cloudConfigured: boolean;
  secsLeft: number;
  plannedDelayMs?: number;
  isRecaptureOrPremove?: boolean;
  isUserChat?: boolean;
  isPeakEvent?: boolean;
  quotaGuard?: ShiroClientQuotaGuard;
  rng?: () => number;
  autoSpeakProb?: number;
  nowMs?: number;
}

export function shouldInvokeShiroLlm(params: ShouldInvokeShiroParams): { ok: boolean; reason: string } {
  if (!params.aiChatEnabled) return { ok: false, reason: 'ai_chat_off' };
  if (!params.cloudConfigured) return { ok: false, reason: 'missing_api_key' };
  if (params.secsLeft < SHIRO_LOW_CLOCK_BYPASS_SEC) return { ok: false, reason: 'low_clock_bypass' };
  if (params.quotaGuard && !params.quotaGuard.canConsume(params.nowMs)) {
    return { ok: false, reason: 'rate_limit_guard' };
  }
  if (params.isUserChat) return { ok: true, reason: 'user_chat_priority' };
  if (params.isRecaptureOrPremove && (params.plannedDelayMs ?? 1000) < SHIRO_FAST_RECAPTURE_BYPASS_MS) {
    return { ok: false, reason: 'fast_recapture_bypass' };
  }
  if (params.isPeakEvent) return { ok: true, reason: 'peak_event' };

  const r = params.rng ? params.rng() : Math.random();
  const prob = Math.max(0, Math.min(1, params.autoSpeakProb ?? SHIRO_AUTO_SPEAK_PROB));
  return r <= prob ? { ok: true, reason: 'autonomous_talk' } : { ok: false, reason: 'calm_move_throttled' };
}

export function computePostStreamWaitMs(
  plannedMathDelayMs: number,
  streamElapsedMs: number,
  minNaturalMs = SHIRO_MIN_NATURAL_MS
): number {
  const targetMs = Math.max(minNaturalMs, Math.min(4500, Math.round(plannedMathDelayMs)));
  return Math.max(0, targetMs - Math.max(0, Math.round(streamElapsedMs)));
}

const PIECE_LOWER_VI: Record<PieceSymbol, string> = {
  p: 'Tốt',
  n: 'Mã',
  b: 'Tượng',
  r: 'Xe',
  q: 'Hậu',
  k: 'Vua',
};

const PIECE_LOWER_EN: Record<PieceSymbol, string> = {
  p: 'Pawn',
  n: 'Knight',
  b: 'Bishop',
  r: 'Rook',
  q: 'Queen',
  k: 'King',
};

/**
 * 1) Human Trap Detector (CSSLab/maia3 divergence vs Stockfish):
 * When opponent picks a very natural human move (Maia3_prob >= 0.25) that drops Stockfish eval >= 1.2 pawns.
 */
export function detectSweetTrap(maiaProb: number, sfEvalDrop: number): SweetTrapDetection {
  const prob = Math.max(0, Math.min(1, Number.isFinite(maiaProb) ? maiaProb : 0));
  const drop = Math.max(0, Number.isFinite(sfEvalDrop) ? sfEvalDrop : 0);
  const isSweetTrap = prob >= SWEET_TRAP_MIN_MAIA_PROB && drop >= SWEET_TRAP_MIN_EVAL_DROP;
  if (!isSweetTrap) {
    return {
      isSweetTrap: false,
      eventFlag: '',
      maiaProb: Number(prob.toFixed(3)),
      evalDrop: Number(drop.toFixed(2)),
      badgeVi: '',
      promptHint: '',
    };
  }
  const pct = Math.round(prob * 100);
  return {
    isSweetTrap: true,
    eventFlag: 'SWEET_TRAP',
    maiaProb: Number(prob.toFixed(3)),
    evalDrop: Number(drop.toFixed(2)),
    badgeVi: `Bẫy ngọt Maia ${pct}% · -${drop.toFixed(1)}`,
    promptHint:
      `[SỰ KIỆN SWEET_TRAP]: Anh vừa đi nước trông RẤT tự nhiên với người thật (Maia3 ${pct}%) nhưng Stockfish báo tụt mạnh -${drop.toFixed(1)} điểm! ` +
      `Hãy hào hứng kiểu streamer bắt thóp tâm lý người chơi.`,
  };
}

/**
 * Estimate human naturalness probability (Maia-3 style softmax proxy for Web arena where ONNX Maia3 isn't loaded).
 */
export function estimateHumanNaturalProb(
  candidates: Array<{ uci: string; san: string; myEval: number; move?: Move }>,
  playedUci: string
): number {
  if (!candidates || candidates.length === 0) return 0.1;
  const scores = candidates.map((c) => {
    let s = 0;
    const isCap = c.san.includes('x') || Boolean(c.move?.captured);
    const isChk = c.san.includes('+') || c.san.includes('#');
    const isCastle = c.san === 'O-O' || c.san === 'O-O-O';
    if (isCastle) s += 0.9;
    if (isCap) s += 0.55;
    if (isChk) s += 0.45;
    if (c.move && ['d4', 'e4', 'd5', 'e5', 'c4', 'f4', 'c5', 'f5'].includes(c.move.to)) s += 0.35;
    if (c.move && (c.move.piece === 'n' || c.move.piece === 'b')) s += 0.25;
    // Slight preference for moves that don't look absurdly hanging from a human glance
    s += Math.max(-1.6, Math.min(0.8, c.myEval * 0.22));
    return s;
  });
  const mx = Math.max(...scores);
  const exps = scores.map((sc) => Math.exp((sc - mx) * 1.15));
  const sum = exps.reduce((a, b) => a + b, 0) || 1;
  const idx = candidates.findIndex((c) => c.uci === playedUci);
  if (idx >= 0) return Number((exps[idx] / sum).toFixed(3));
  // If move is outside top-5 candidates, assume low human probability unless it's a natural blunder capture
  return 0.08;
}

/**
 * 2A) CHREST 3x3 King-zone chunk extractor (inspired by mlk5060/chrest).
 */
export function extractKingZoneChunk(fen: string, side: Color): KingZoneChunkInfo | null {
  let chess: Chess;
  try {
    chess = new Chess(fen);
  } catch {
    return null;
  }
  const board = chess.board();
  let kFile = -1;
  let kRank = -1;
  let kSq: Square | null = null;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (cell && cell.color === side && cell.type === 'k') {
        kFile = c;
        kRank = 7 - r;
        kSq = cell.square;
        break;
      }
    }
    if (kSq) break;
  }
  if (!kSq) return null;

  const enemy: Color = side === 'w' ? 'b' : 'w';
  let attackedSquares = 0;
  let shieldPawns = 0;
  let enemyNearPieces = 0;

  for (let df = -1; df <= 1; df++) {
    for (let dr = -1; dr <= 1; dr++) {
      const nf = kFile + df;
      const nr = kRank + dr;
      if (nf < 0 || nf > 7 || nr < 0 || nr > 7) continue;
      const sq = `${String.fromCharCode(97 + nf)}${nr + 1}` as Square;
      if (chess.attackers(sq, enemy).length > 0) {
        attackedSquares += 1;
      }
      const p = chess.get(sq);
      if (p) {
        if (p.color === side && p.type === 'p') {
          shieldPawns += 1;
        } else if (p.color === enemy && p.type !== 'p') {
          enemyNearPieces += 1;
        }
      }
    }
  }

  const dangerScore = Number(
    Math.min(10, attackedSquares * 1.15 + enemyNearPieces * 1.6 + Math.max(0, 3 - shieldPawns) * 0.85).toFixed(2)
  );
  const chunkKey = `kz:${side}:${kSq}:a${attackedSquares}:s${shieldPawns}:e${enemyNearPieces}`;
  const summaryVi =
    dangerScore >= 4.2
      ? `cụm Vua 3x3 nguy hiểm (${attackedSquares} ô bị ép, khiên ${shieldPawns} Tốt)`
      : `cụm Vua 3x3 an toàn (${attackedSquares} ô bị ép, khiên ${shieldPawns} Tốt)`;
  const summaryEn =
    dangerScore >= 4.2
      ? `King 3x3 danger (${attackedSquares} attacked, ${shieldPawns} shield pawns)`
      : `King 3x3 safe (${attackedSquares} attacked, ${shieldPawns} shield pawns)`;
  return {
    side,
    kingSquare: kSq,
    attackedSquares,
    shieldPawns,
    enemyNearPieces,
    dangerScore,
    chunkKey,
    summaryVi,
    summaryEn,
  };
}

/**
 * 2B) Ebbinghaus Fading Memory cue (connected directly to Shiro's inner monologue).
 * - retention >= 0.55 => CLEAR_MEMORY ("Nhớ rất rõ bẫy cũ này")
 * - 0.20 <= retention < 0.55 => FADING_MEMORY ("Ký ức mờ nhạt... [HESITATE]")
 */
export function classifyFadingMemory(
  retention: number,
  options: { motifLabel?: string; isKingZoneChunk?: boolean } = {}
): MemoryCueResult {
  const ret = Math.max(0, Math.min(1, Number.isFinite(retention) ? retention : 0));
  const motifLabel = (options.motifLabel || '').trim();
  const isKingZoneChunk = Boolean(options.isKingZoneChunk);
  const pct = Math.round(ret * 100);
  const ctxName = isKingZoneChunk ? 'cụm Vua 3x3 nguy hiểm tương tự' : 'thế cờ bẫy cũ này';
  const motifNote = motifLabel ? ` (đòn ${motifLabel})` : '';

  if (ret >= MEMORY_CLEAR_RETENTION) {
    return {
      tier: 'CLEAR_MEMORY',
      retention: Number(ret.toFixed(3)),
      isKingZoneChunk,
      motifLabel,
      extraPauseMs: 0,
      requiresHesitateMarker: false,
      badgeVi: `Nhớ rõ ${pct}%`,
      promptHint:
        `[KÝ ỨC RÕ RÀNG (${pct}%)]: Nhớ rất rõ ${ctxName}${motifNote} từng làm em đau! ` +
        `Hãy tự tin khoe trí nhớ kiểu streamer và nhấn mạnh em đã chủ động né bẫy.`,
    };
  }
  if (ret >= MEMORY_FADING_MIN_RETENTION) {
    return {
      tier: 'FADING_MEMORY',
      retention: Number(ret.toFixed(3)),
      isKingZoneChunk,
      motifLabel,
      extraPauseMs: 750,
      requiresHesitateMarker: true,
      badgeVi: `Nhớ mang máng ${pct}%`,
      promptHint:
        `[KÝ ỨC MỜ NHẠT (${pct}%)]: Nhớ mang máng từng bị đau ở ${ctxName}${motifNote} nhưng quên chi tiết nhánh sau rồi! ` +
        `Hãy tự lẩm bẩm bối rối kiểu "Ủa thế này quen quen mà quên mất nhánh sau rồi..." và chèn đúng thẻ ${HESITATE_MARKER} ở nhịp khựng.`,
    };
  }
  return {
    tier: 'NONE',
    retention: Number(ret.toFixed(3)),
    isKingZoneChunk,
    motifLabel,
    extraPauseMs: 0,
    requiresHesitateMarker: false,
    badgeVi: '',
    promptHint: '',
  };
}

/**
 * 3) Caïssa-Lite Fact Grounding (inspired by MazenS0liman/Caissa-AI):
 * Extracts a compact ~12-token single-line symbolic fact for `decidedMove` using chess.js
 * so Qwen4 never hallucinates non-existent checks, captures, pins, or forks.
 */
export function extractCaissaLiteFact(
  fen: string,
  moveInput: Move | string,
  lang: ShiroChatLanguage = 'vi'
): CaissaLiteFact | null {
  let chess: Chess;
  try {
    chess = new Chess(fen);
  } catch {
    return null;
  }
  const us = chess.turn();
  const enemy: Color = us === 'w' ? 'b' : 'w';

  let played: Move | null = null;
  try {
    if (typeof moveInput === 'string') {
      const uci = moveInput.trim();
      if (uci.length >= 4) {
        played = chess.move({
          from: uci.slice(0, 2) as Square,
          to: uci.slice(2, 4) as Square,
          promotion: (uci[4] as PieceSymbol | undefined) || undefined,
        });
      }
      if (!played) played = chess.move(uci);
    } else {
      played = chess.move({
        from: moveInput.from,
        to: moveInput.to,
        promotion: moveInput.promotion,
      });
    }
  } catch {
    return null;
  }
  if (!played) return null;

  const isCastle = played.flags.includes('k') || played.flags.includes('q');
  const pieceVi = isCastle
    ? played.flags.includes('k')
      ? 'Nhập thành ngắn'
      : 'Nhập thành dài'
    : PIECE_LOWER_VI[played.piece] || 'Quân';
  const capturedVi = played.captured ? PIECE_LOWER_VI[played.captured] || 'quân' : 'không';
  const isCheckmate = chess.isCheckmate();
  const isCheck = chess.inCheck();

  // Fork detection: moved piece attacks >= 2 high-value enemy targets (or King + piece)
  const movedType = played.promotion || played.piece;
  const moverVal = PIECE_VALUES[movedType];
  const board = chess.board();
  let highTargets = 0;
  for (let r = 0; r < 8; r++) {
    for (let c = 0; c < 8; c++) {
      const cell = board[r][c];
      if (!cell || cell.color !== enemy) continue;
      const attackers = chess.attackers(cell.square, us);
      if (attackers.includes(played.to)) {
        const tVal = PIECE_VALUES[cell.type];
        if (cell.type === 'k' || tVal > moverVal || (tVal >= 320 && chess.attackers(cell.square, enemy).length === 0)) {
          highTargets += 1;
        }
      }
    }
  }
  const isFork = highTargets >= 2;

  // Pin detection: moved sliding piece pins an enemy piece against enemy King/Queen/higher piece
  let isPin = false;
  if (movedType === 'b' || movedType === 'r' || movedType === 'q') {
    const f0 = played.to.charCodeAt(0) - 97;
    const r0 = parseInt(played.to[1], 10) - 1;
    const dirs: [number, number][] =
      movedType === 'b'
        ? [[1, 1], [1, -1], [-1, 1], [-1, -1]]
        : movedType === 'r'
          ? [[1, 0], [-1, 0], [0, 1], [0, -1]]
          : [[1, 1], [1, -1], [-1, 1], [-1, -1], [1, 0], [-1, 0], [0, 1], [0, -1]];
    for (const [df, dr] of dirs) {
      let firstEnemyVal = 0;
      for (let step = 1; step < 8; step++) {
        const nf = f0 + df * step;
        const nr = r0 + dr * step;
        if (nf < 0 || nf > 7 || nr < 0 || nr > 7) break;
        const sq = `${String.fromCharCode(97 + nf)}${nr + 1}` as Square;
        const p = chess.get(sq);
        if (!p) continue;
        if (p.color === us) break;
        if (firstEnemyVal === 0) {
          firstEnemyVal = PIECE_VALUES[p.type];
        } else {
          const secondVal = PIECE_VALUES[p.type];
          if (secondVal > firstEnemyVal && (p.type === 'k' || p.type === 'q' || secondVal >= 500)) {
            isPin = true;
          }
          break;
        }
      }
      if (isPin) break;
    }
  }

  const isEn = normalizeShiroChatLang(lang) === 'en';
  const tags: string[] = [];
  if (isPin) tags.push(isEn ? 'pin' : 'ghim');
  if (isFork) tags.push(isEn ? 'fork' : 'bắt đôi');
  const tacticalTag = tags.length > 0 ? tags.join('+') : isEn ? 'none' : 'không';

  const pieceEn = isCastle
    ? played.flags.includes('k')
      ? 'O-O'
      : 'O-O-O'
    : PIECE_LOWER_EN[played.piece] || 'Piece';
  const capturedEn = played.captured ? PIECE_LOWER_EN[played.captured] || 'piece' : 'none';
  const moveHead = isEn ? (isCastle ? pieceEn : `${pieceEn}→${played.to}`) : isCastle ? pieceVi : `${pieceVi}→${played.to}`;
  const checkStr = isEn
    ? isCheckmate
      ? 'mate'
      : isCheck
        ? 'yes'
        : 'none'
    : isCheckmate
      ? 'chiếu hết'
      : isCheck
        ? 'có'
        : 'không';
  const line = isEn
    ? `${moveHead} | cap:${capturedEn} | check:${checkStr} | tactic:${tacticalTag}`
    : `${moveHead} | ăn:${capturedVi} | chiếu:${checkStr} | chiến thuật:${tacticalTag}`;

  return {
    pieceVi,
    dest: played.to,
    capturedVi,
    isCheck,
    isCheckmate,
    isPin,
    isFork,
    tacticalTag,
    line,
  };
}

/**
 * Strip streaming hesitation markers (`[HESITATE]`) cleanly so bubbles stay readable while keeping the pause flag.
 */
export function extractHesitateMarker(rawText: string): { cleanText: string; hasHesitate: boolean } {
  const s = String(rawText || '');
  const hasHesitate = /\[HESITATE\]/i.test(s);
  const cleanText = s
    .replace(/\s*\[HESITATE\]\s*/gi, ' ... ')
    .replace(/\s{2,}/g, ' ')
    .replace(/\.\.\.\s*\.\.\./g, '...')
    .trim();
  return { cleanText, hasHesitate };
}

export function buildShiroNimPayload(ctx: ShiroChatContext): ShiroNimPayload {
  const isEn = normalizeShiroChatLang(ctx.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
  let parts: string[];
  let sysPrompt: string;

  if (isEn) {
    const facetU = (ctx.facet || 'TRICKSTER').toUpperCase();
    parts = [`F:${facetU}(t${ctx.tilt.toFixed(0)},c${ctx.confidence.toFixed(0)},f${ctx.fatigue.toFixed(0)})`];
    if (facetU === 'COLD_PRODIGY') parts.push('NO emoji/~');
    if (ctx.evalText) parts.push(`E:${ctx.evalText}`);
    if (ctx.planStatus && ctx.planStatus !== 'NONE') parts.push(`P:${ctx.planStatus}`);
    if (ctx.playerTriggerTag?.trim()) parts.push(`TRG:${ctx.playerTriggerTag.trim().slice(0, 18)}`);
    if (ctx.eventFlag === 'SWEET_TRAP') {
      const pct = Math.round((ctx.maiaTrapProb ?? 0.25) * 100);
      const drop = (ctx.evalDrop ?? 1.2).toFixed(1);
      parts.push(`SWEET_TRAP(${pct}%,-${drop})`);
    }
    if (ctx.memoryTier === 'CLEAR_MEMORY') {
      const pct = Math.round((ctx.memoryRetention ?? 0.6) * 100);
      parts.push(`MEM_CLEAR(${pct}%)`);
    } else if (ctx.memoryTier === 'FADING_MEMORY') {
      const pct = Math.round((ctx.memoryRetention ?? 0.35) * 100);
      parts.push(`MEM_FADE(${pct}%)+${HESITATE_MARKER}`);
    }
    if (ctx.boardFact && !containsVietnameseText(ctx.boardFact)) {
      parts.push(`[FACT]:${ctx.boardFact.trim().slice(0, 72)}`);
    }
    if (ctx.ifLine?.trim()) {
      parts.push(`[IF-PLAN]:${ctx.ifLine.trim().slice(0, 96)}`);
    } else if (ctx.decidedMoveDesc && !containsVietnameseText(ctx.decidedMoveDesc)) {
      parts.push(`Mv:${ctx.decidedMoveDesc.trim().slice(0, 52)}`);
    }
    if (ctx.userMessage?.trim()) {
      parts.push(`U:"${ctx.userMessage.trim().slice(0, 140)}"`);
    }
    sysPrompt = SHIRO_SYSTEM_PROMPT_EN;
  } else {
    parts = [
      `Tâm trạng hiện tại: ${ctx.moodLabel} (cay cú ${ctx.tilt.toFixed(1)}/10, tự tin ${ctx.confidence.toFixed(1)}/10, mệt ${ctx.fatigue.toFixed(1)}/10).`,
    ];
    if (ctx.evalText) parts.push(`Thế cờ: ${ctx.evalText}.`);
    if (ctx.playerTriggerTag?.trim()) parts.push(`Sự kiện nước đi: ${ctx.playerTriggerTag.trim().slice(0, 24)}.`);
    if (ctx.eventFlag === 'SWEET_TRAP') {
      const pct = Math.round((ctx.maiaTrapProb ?? 0.25) * 100);
      const drop = (ctx.evalDrop ?? 1.2).toFixed(1);
      parts.push(
        `[SỰ KIỆN SWEET_TRAP]: Anh vừa đi nước trông rất tự nhiên (Maia3 ${pct}%) nhưng tụt mạnh -${drop} điểm! Hãy hào hứng kiểu streamer bắt thóp tâm lý.`
      );
    }
    if (ctx.memoryTier === 'CLEAR_MEMORY') {
      const pct = Math.round((ctx.memoryRetention ?? 0.6) * 100);
      const motif = ctx.memoryMotifLabel ? ` (${ctx.memoryMotifLabel})` : '';
      parts.push(`[KÝ ỨC RÕ RÀNG ${pct}%]: Nhớ rất rõ bẫy cũ này${motif}, tự tin khoe trí nhớ và né bẫy.`);
    } else if (ctx.memoryTier === 'FADING_MEMORY') {
      const pct = Math.round((ctx.memoryRetention ?? 0.35) * 100);
      const motif = ctx.memoryMotifLabel ? ` (${ctx.memoryMotifLabel})` : '';
      parts.push(
        `[KÝ ỨC MỜ NHẠT ${pct}%]: Nhớ mang máng từng bị đau ở đây${motif} nhưng quên chi tiết, bối rối kiểu "Ủa thế này quen quen mà quên mất nhánh sau rồi..." kèm ${HESITATE_MARKER}.`
      );
    }
    if (ctx.milestoneTag && ctx.milestoneTag.trim()) {
      parts.push(ctx.milestoneTag.trim().slice(0, 96));
    }
    if (ctx.neuralTagVi && ctx.neuralTagVi.trim()) {
      parts.push(ctx.neuralTagVi.trim().slice(0, 40));
    }
    if (ctx.kingZoneSummary) parts.push(`Vùng Vua CHREST: ${ctx.kingZoneSummary}.`);
    if (ctx.eventDesc) parts.push(`Sự kiện: ${ctx.eventDesc}.`);
    if (ctx.boardFact) {
      parts.push(
        `[SỰ THẬT BÀN CỜ]: ${ctx.boardFact}. (CHỈ bình luận theo sự thật này, tuyệt đối không bịa chiếu/ăn quân/ghim/bắt đôi).`
      );
    }
    if (ctx.decidedMoveDesc) {
      parts.push(`Nước em đã chốt cứng sắp đi: ${ctx.decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
    }
    if (ctx.userMessage?.trim()) {
      parts.push(`Anh vừa nhắn: "${ctx.userMessage.trim().slice(0, 240)}"`);
    }
    parts.push('Nói 1-2 câu thuần văn bản kiểu streamer tự lẩm bẩm suy nghĩ, không JSON, hạn chế hỏi lại, tối đa 25-40 từ tiếng Việt tự nhiên.');
    sysPrompt = SHIRO_SYSTEM_PROMPT;
  }

  const historyMsgs: Array<{ role: 'user' | 'assistant'; content: string }> = (ctx.recentHistory || [])
    .slice(-6)
    .filter((h) => {
      if (!h || (h.role !== 'user' && h.role !== 'assistant') || typeof h.content !== 'string' || !h.content.trim()) {
        return false;
      }
      if (isEn && h.role === 'assistant' && containsVietnameseText(h.content)) {
        return false;
      }
      return true;
    })
    .map((h) => ({ role: h.role, content: h.content.trim().slice(0, 140) }));

  return {
    model: SHIRO_MODEL,
    messages: [
      { role: 'system', content: sysPrompt },
      ...historyMsgs,
      { role: 'user', content: parts.join(' ') },
    ],
    max_tokens: 90,
    temperature: 0.75,
    stream: true,
    reasoning_effort: 'none',
    chat_template_kwargs: { enable_thinking: false },
  };
}

/** Lightweight token estimator for Move-60 Token Ceiling guardrail tests (conservative ~3.2 chars/token). */
export function estimatePromptTokens(payload: ShiroNimPayload): number {
  let chars = 0;
  for (const m of payload.messages) {
    chars += (m.content || '').length + 12;
  }
  return Math.ceil(chars / 3.2);
}

export interface ParsedSseEvent {
  delta?: string;
  fallback?: boolean;
  reason?: string;
  done: boolean;
}

export function parseSseDeltaChunk(rawLine: string): ParsedSseEvent {
  const line = rawLine.trim();
  if (!line || !line.startsWith('data:')) return { done: false };
  const body = line.slice(5).trim();
  if (body === '[DONE]') return { done: true };
  try {
    const obj = JSON.parse(body) as {
      delta?: unknown;
      fallback?: unknown;
      reason?: unknown;
      choices?: Array<{ delta?: { content?: unknown }; message?: { content?: unknown } }>;
    };
    if (obj.fallback === true) {
      return {
        fallback: true,
        reason: typeof obj.reason === 'string' ? obj.reason : 'fallback',
        done: true,
      };
    }
    if (typeof obj.delta === 'string' && obj.delta.length > 0) {
      return { delta: obj.delta, done: false };
    }
    const c0 = obj.choices?.[0];
    if (typeof c0?.delta?.content === 'string' && c0.delta.content.length > 0) {
      return { delta: c0.delta.content, done: false };
    }
    if (typeof c0?.message?.content === 'string' && c0.message.content.length > 0) {
      return { delta: c0.message.content, done: false };
    }
  } catch {
    // Ignore partial/invalid SSE lines
  }
  return { done: false };
}

export const OFFLINE_SHIRO_BANK_EN: Record<string, string[]> = {
  gambit_offer: [
    "Take the pawn, senpai~ I promise it's totally safe ♡",
    "Free material? Go ahead, take a bite~ Shiro won't bite back... probably ☆",
    "Ooh, a shiny gambit snack just for you! Totally not a trap~ ♡",
  ],
  sweet_trap: [
    "Ooh, everyone plays that move... right into Shiro's trap~ ☆",
    "Called it! That looked super natural, and you walked right into the candy trap ♡",
    "Hihi, humans love that move—and my eval bar just threw a party~",
  ],
  queen_trade_hate: [
    "Hey! No queen trades allowed, that's boring~ keep the chaos alive ㅠㅠ",
    "Trying to trade queens already? Boo~ let's fight properly, senpai!",
  ],
  bot_blunder: [
    "Wait, wait—misclick!! That doesn't count ㅠㅠ",
    "E-eh?! Pretend you didn't see that one, my finger slipped~",
  ],
  memory_recall: [
    "Nope! I remember this trap crystal clear~ not falling for it twice ☆",
    "Nice try, senpai~ Shiro memorized that exact line after last time ♡",
  ],
  memory_fading: [
    `Wait, this looks oddly familiar... ${HESITATE_MARKER} I kinda forgot the sneaky line after this ㅠㅠ`,
    `Hmm, déjà vu hit me hard ${HESITATE_MARKER} let me double-check so I don't get bonked again~`,
  ],
  yandere_tilt: [
    "Oh, you woke up the scary Shiro~ kiss your king goodbye ♡🔪",
    "Heh... no more playing nice. I'm hunting your king all game now~",
  ],
  refractory_tired: [
    "Phew... tiny brain cooldown after that spike~ give me a sec, senpai ㅠㅠ",
    "Okay, breathing in, breathing out... even a gambit girl needs a breather~",
  ],
  pat: [
    "E-eh, headpats mid-game? Don't make Shiro blush—I'm still taking your king ♡",
    "Hihi, flattery won't save you from a gambit... maybe just a little ☆",
  ],
  tease: [
    "Keep laughing, senpai~ I'm quietly setting up the nastiest trap on the board ☆",
    "Bold trash talk for someone sitting inside my gambit prep~ ♡",
  ],
  draw: [
    "A draw? Nope, no mercy while the king hunt is this spicy~ ♡",
    "Heh, asking for peace already? My brain says we're just getting started~",
  ],
  generic: [
    "Gotcha, heard you loud and clear~ watch me handle this line cleanly ☆",
    "Ooh this game is getting spicy—just sit back and enjoy the Shiro show~ ♡",
    "Hmm~ found the move that feels best. Locking it in now!",
  ],
};

export type OfflineShiroEventKey = keyof typeof OFFLINE_SHIRO_BANK_EN;

export function buildOfflineShiroReply(params: {
  userMessage?: string;
  tilt: number;
  confidence: number;
  fatigue: number;
  isMoveContext?: boolean;
  isGambitSac?: boolean;
  eventFlag?: ShiroEventFlag;
  eventKey?: OfflineShiroEventKey | '';
  memoryTier?: MemoryCueTier;
  memoryMotifLabel?: string;
  milestoneTag?: string;
  neuralTagVi?: string;
  neuralTagEn?: string;
  boardFact?: string;
  facet?: ShiroFacet;
  planStatus?: PlanStatus;
  chatLanguage?: ShiroChatLanguage;
  rng?: () => number;
}): string {
  const r = params.rng ? params.rng() : Math.random();
  const isEn = normalizeShiroChatLang(params.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
  const msg = (params.userMessage || '').toLowerCase();
  const facetNow: ShiroFacet = params.facet || 'TRICKSTER';

  const pickEn = (bucket: OfflineShiroEventKey): string => {
    const arr = OFFLINE_SHIRO_BANK_EN[bucket] || OFFLINE_SHIRO_BANK_EN.generic;
    return sanitizeFacetText(arr[Math.floor(r * arr.length) % arr.length], facetNow);
  };

  if (isEn) {
    if (params.eventKey && OFFLINE_SHIRO_BANK_EN[params.eventKey]) {
      return pickEn(params.eventKey);
    }
    if (params.planStatus === 'OPPORTUNITY_OVERRIDE') {
      return pickFacetOfflineEn(facetNow, 'opportunity', params.rng);
    }
    if (params.planStatus === 'DISRUPTED') {
      return pickFacetOfflineEn(facetNow, 'disrupted', params.rng);
    }
    if (params.planStatus === 'SNAP' && params.isMoveContext && !msg) {
      return pickFacetOfflineEn(facetNow, 'snap', params.rng);
    }
    if (msg) {
      if (/good|cute|smart|nice|proud|love|sweet|headpat|khen|giỏi|gioi|ngoan|đáng yêu|dang yeu|xinh|thương|thuong/.test(msg)) {
        return pickEn('pat');
      }
      if (/bad|noob|slow|dumb|weak|ez|lose|haha|lmao|gà|ga |yếu|yeu|chậm|cham|ngốc|ngoc|non|dở|do |thua/.test(msg)) {
        return params.tilt >= 6.5 ? pickEn('yandere_tilt') : pickEn('tease');
      }
      if (/draw|mercy|spare|surrender|peace|hòa|hoa|tha|xin|năn nỉ|nan ni|chịu|chiu/.test(msg)) {
        return facetNow === 'SLEEPY_DEREDERE' || params.fatigue >= 6.5
          ? sanitizeFacetText("Phew, I'm kinda sleepy... maybe I'll take the draw.", facetNow)
          : pickEn('draw');
      }
      if (/queen|trade|hậu|hau/.test(msg)) {
        return pickEn('queen_trade_hate');
      }
      if (/gambit|khai cuộc|khai cuoc|muzio|stafford|budapest|morra|king/.test(msg)) {
        return pickFacetOfflineEn(facetNow, 'gambit_offer', params.rng);
      }
      return pickFacetOfflineEn(facetNow, 'generic', params.rng);
    }

    if (params.eventFlag === 'SWEET_TRAP') return pickFacetOfflineEn(facetNow, 'sweet_trap', params.rng);
    if (params.milestoneTag && /exploit|bắt bài/i.test(params.milestoneTag)) {
      return sanitizeFacetText("Ooh, I read your habits now~ straight into my trap again ☆", facetNow);
    }
    if (params.milestoneTag && /pout|dỗi/i.test(params.milestoneTag)) {
      return sanitizeFacetText("Hmph, you memorized that gambit already? Switching flavors~ ♡", facetNow);
    }
    if (params.milestoneTag && /muscle|phản xạ/i.test(params.milestoneTag)) {
      return sanitizeFacetText("Pure reflex now~ my hand snapped that move in before blinking ☆", facetNow);
    }
    if (params.memoryTier === 'CLEAR_MEMORY') {
      const motif = params.memoryMotifLabel ? ` (${params.memoryMotifLabel})` : '';
      return sanitizeFacetText(`Nope! I remember this trap${motif} crystal clear~ not falling for it twice ☆`, facetNow);
    }
    if (params.memoryTier === 'FADING_MEMORY') return pickEn('memory_fading');
    if (params.isGambitSac) return pickFacetOfflineEn(facetNow, 'gambit_offer', params.rng);
    if ((params.neuralTagEn && /refractory/i.test(params.neuralTagEn)) || (params.neuralTagVi && /Trơ/.test(params.neuralTagVi))) {
      return pickEn('refractory_tired');
    }
    if (
      (params.neuralTagEn && /yandere/i.test(params.neuralTagEn)) ||
      (params.neuralTagVi && /Bùng nổ/.test(params.neuralTagVi)) ||
      params.tilt >= 7.0
    ) {
      return pickEn('yandere_tilt');
    }
    if (params.fatigue >= 7.0) return pickEn('refractory_tired');
    if (params.confidence >= 8.0) {
      return sanitizeFacetText('Clean position. Keeping the tempo rolling.', facetNow);
    }
    return params.isMoveContext
      ? pickFacetQuietLineEn(facetNow, params.rng)
      : pickFacetOfflineEn(facetNow, 'generic', params.rng);
  }

  // Vietnamese backup bank (preserved intact)
  if (params.eventKey === 'queen_trade_hate') {
    return 'Đừng gạ đổi Hậu nữa mà~ để em công Vua cho sướng chứ ㅠㅠ';
  }
  if (params.eventKey === 'bot_blunder') {
    return 'Ối, em trượt tay thôi!! Nước đó không tính đâu ㅠㅠ';
  }
  if (params.eventKey === 'refractory_tired') {
    return 'Phù... em hơi mỏi não chút rồi, chờ em lấy lại nhịp nhé ㅠㅠ';
  }

  if (msg) {
    if (/khen|giỏi|gioi|ngoan|đáng yêu|dang yeu|xinh|thương|thuong|dễ thương|de thuong/.test(msg)) {
      const bank = [
        'Ư~ anh khen làm em ngại quá đi ♡ ...nhưng em vẫn không nhường Vua cho anh đâu hihi~',
        'Hihi anh xoa đầu thế này là em dễ chủ quan lắm đó nha ☆',
      ];
      return bank[Math.floor(r * bank.length) % bank.length];
    }
    if (/gà|ga |yếu|yeu|gà mờ|chậm|cham|ngốc|ngoc|non|dở|do |thua|hihi|haha/.test(msg)) {
      if (params.tilt >= 6.5) {
        return 'Thôi xong, anh chọc trúng công tắc khô máu của em rồi~ chuẩn bị đỡ đòn nhé 🔪♡';
      }
      const bank = [
        'Hứ, anh cứ cười đi~ em đang lặng lẽ dồn quân rình Vua anh đó 😈',
        'Ư~ đừng coi thường em nha, bàn cờ này em gài bẫy Gambit hết rồi hihi ☆',
      ];
      return bank[Math.floor(r * bank.length) % bank.length];
    }
    if (/hòa|hoa|tha|xin|năn nỉ|nan ni|chịu|chiu/.test(msg)) {
      return params.fatigue >= 6.5
        ? 'Ư~ nay em hơi mệt rồi... để em cân nhắc tha cho anh một xíu nha ㅠㅠ'
        : 'Đừng mơ xin hòa nha anh ơi~ đang vào mạch công Vua cực mượt luôn ♡';
    }
    if (/gambit|khai cuộc|khai cuoc|muzio|stafford|budapest|morra|king/.test(msg)) {
      return 'Em trung thành đúng bộ 4 thế tủ Gambit thôi~ thí một xíu mà bắt được Vua mới sướng chứ hihi ♡';
    }
    const genericBank = [
      'Ừm em nghe hết rồi nè~ cứ xem em xử lý nước này cho gọn tay nha ☆',
      'Hihi để em liếc lại bàn cờ phát... à thấy ý tưởng rồi, đi luôn khỏi nghĩ nhiều ♡',
      'Ôi trận này cuốn ghê~ anh cứ ngồi coi em bày binh nhé hihi~',
    ];
    return genericBank[Math.floor(r * genericBank.length) % genericBank.length];
  }

  if (params.eventFlag === 'SWEET_TRAP' || params.eventKey === 'sweet_trap') {
    const trapBank = [
      'Hihi bắt thóp được anh rồi nha~ nước đó trông tự nhiên thật mà dính đúng bẫy ngọt của em luôn ☆',
      'Ôi trời ơi, người thật hay sập đúng cú này lắm đó~ em đọc vị tâm lý anh chuẩn không nè ♡',
    ];
    return trapBank[Math.floor(r * trapBank.length) % trapBank.length];
  }
  if (params.milestoneTag && params.milestoneTag.includes('Bắt bài')) {
    return 'Hihi em bắt bài được thói quen của anh rồi nha~ lại dính đúng đòn quen thuộc luôn ☆';
  }
  if (params.milestoneTag && params.milestoneTag.includes('Dỗi bài')) {
    return 'Hứ, bài kia anh thuộc rồi chứ gì~ nay em rẽ nhánh đổi vị xíu thôi ♡';
  }
  if (params.milestoneTag && params.milestoneTag.includes('Phản xạ')) {
    return 'Bẫy này em thuộc nằm lòng rồi~ tay tự lướt né gọn luôn hihi ☆';
  }
  if (params.memoryTier === 'CLEAR_MEMORY' || params.eventKey === 'memory_recall') {
    const motif = params.memoryMotifLabel ? ` (${params.memoryMotifLabel})` : '';
    return `Hứ, em nhớ rất rõ bẫy cũ này${motif} rồi nha~ không sập lần hai đâu, em né gọn luôn hihi ♡`;
  }
  if (params.memoryTier === 'FADING_MEMORY') {
    return `Ủa thế này quen quen mà quên mất nhánh sau rồi ${HESITATE_MARKER} để em dò lại xíu cho chắc nha ㅠㅠ`;
  }
  if (params.isGambitSac || params.eventKey === 'gambit_offer') {
    return 'Nhìn thấy đường mở cột rồi~ em tặng anh thêm quân này luôn cho máu ♡';
  }
  if (params.neuralTagVi && params.neuralTagVi.includes('Bùng nổ')) {
    return 'Hihi tim em đập mạnh rồi~ nước này em dồn hết khí thế vào săn Vua anh nha ♡🔪';
  }
  if (params.tilt >= 7.0 || params.eventKey === 'yandere_tilt') {
    return 'Hứ, nay em không hiền nữa đâu... Vua anh tới số rồi đó~ 🔪';
  }
  if (params.confidence >= 8.0) {
    return 'Thế này dễ ợt à~ em đi vèo phát luôn nha hihi ☆';
  }
  return params.isMoveContext
    ? 'Hmm~ thấy nước này hợp phom nhất, em chốt luôn nhé ♡'
    : 'Em đang ngọt ngào rình mồi nè~ ván này cứ để em dẫn nhịp ☆';
}

export interface StreamShiroThoughtResult {
  text: string;
  usedLlm: boolean;
  fallbackReason: string;
  elapsedMs: number;
  hasHesitate?: boolean;
}

export async function streamShiroThought(params: {
  context: ShiroChatContext;
  offlineFallbackText: string;
  onDelta?: (delta: string, fullSoFar: string) => void;
  timeoutMs?: number;
  externalSignal?: AbortSignal;
}): Promise<StreamShiroThoughtResult> {
  const t0 = Date.now();
  const hardTimeout = Math.max(800, Math.min(SHIRO_HARD_TIMEOUT_MS, params.timeoutMs ?? SHIRO_HARD_TIMEOUT_MS));
  const controller = new AbortController();
  const timer = globalThis.setTimeout(() => controller.abort('timeout_3_5s'), hardTimeout);

  const onExtAbort = () => controller.abort('external_abort');
  params.externalSignal?.addEventListener('abort', onExtAbort, { once: true });

  let fullText = '';
  let fallbackReason = '';
  const fallbackParsed = extractHesitateMarker(params.offlineFallbackText);
  const facetNow = params.context.facet;
  const cleanOut = (txt: string) => sanitizeFacetText(txt, facetNow);

  try {
    const resp = await fetch('/api/shiro-chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        ...params.context,
        timeoutMs: hardTimeout,
      }),
      signal: controller.signal,
    });

    const contentType = resp.headers.get('content-type') || '';
    if (!resp.ok) {
      return {
        text: fallbackParsed.cleanText,
        usedLlm: false,
        fallbackReason: `http_${resp.status}`,
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    if (contentType.includes('application/json')) {
      const data = (await resp.json()) as { fallback?: boolean; reason?: string; text?: string };
      if (data.text && !data.fallback) {
        const cleaned = extractHesitateMarker(data.text);
        const isEnMode = normalizeShiroChatLang(params.context.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
        if (isEnMode && containsVietnameseText(cleaned.cleanText)) {
          return {
            text: fallbackParsed.cleanText,
            usedLlm: false,
            fallbackReason: 'en_lang_guard',
            elapsedMs: Date.now() - t0,
            hasHesitate: fallbackParsed.hasHesitate,
          };
        }
        const outTxt = cleanOut(cleaned.cleanText);
        params.onDelta?.(outTxt, outTxt);
        return {
          text: outTxt,
          usedLlm: true,
          fallbackReason: '',
          elapsedMs: Date.now() - t0,
          hasHesitate: cleaned.hasHesitate,
        };
      }
      return {
        text: fallbackParsed.cleanText,
        usedLlm: false,
        fallbackReason: data.reason || 'missing_api_key',
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    if (!resp.body) {
      return {
        text: fallbackParsed.cleanText,
        usedLlm: false,
        fallbackReason: 'no_stream_body',
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      if (Date.now() - t0 >= hardTimeout) {
        fallbackReason = 'timeout_3_5s';
        break;
      }
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      for (const line of lines) {
        const ev = parseSseDeltaChunk(line);
        if (ev.delta) {
          fullText += ev.delta;
          const partial = extractHesitateMarker(fullText);
          params.onDelta?.(ev.delta, cleanOut(partial.cleanText));
        }
        if (ev.fallback) {
          fallbackReason = ev.reason || 'fallback';
          break;
        }
        if (ev.done) {
          break;
        }
      }
      if (fallbackReason) break;
    }

    const parsedFull = extractHesitateMarker(fullText);
    if (parsedFull.cleanText) {
      const isEnMode = normalizeShiroChatLang(params.context.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
      if (isEnMode && containsVietnameseText(parsedFull.cleanText)) {
        return {
          text: fallbackParsed.cleanText,
          usedLlm: false,
          fallbackReason: 'en_lang_guard',
          elapsedMs: Date.now() - t0,
          hasHesitate: fallbackParsed.hasHesitate,
        };
      }
      return {
        text: cleanOut(parsedFull.cleanText),
        usedLlm: true,
        fallbackReason: fallbackReason === 'timeout_3_5s' ? 'truncated_timeout' : '',
        elapsedMs: Date.now() - t0,
        hasHesitate: parsedFull.hasHesitate,
      };
    }
    return {
      text: fallbackParsed.cleanText,
      usedLlm: false,
      fallbackReason: fallbackReason || 'empty_stream',
      elapsedMs: Date.now() - t0,
      hasHesitate: fallbackParsed.hasHesitate,
    };
  } catch (err) {
    const isAbort = err instanceof Error && err.name === 'AbortError';
    const parsedFull = extractHesitateMarker(fullText);
    if (parsedFull.cleanText) {
      return {
        text: parsedFull.cleanText,
        usedLlm: true,
        fallbackReason: isAbort ? 'truncated_timeout' : 'stream_interrupted',
        elapsedMs: Date.now() - t0,
        hasHesitate: parsedFull.hasHesitate,
      };
    }
    return {
      text: fallbackParsed.cleanText,
      usedLlm: false,
      fallbackReason: isAbort ? 'timeout_3_5s' : 'network_error',
      elapsedMs: Date.now() - t0,
      hasHesitate: fallbackParsed.hasHesitate,
    };
  } finally {
    globalThis.clearTimeout(timer);
    params.externalSignal?.removeEventListener('abort', onExtAbort);
  }
}
