import { Chess, Color, Move, PieceSymbol, Square } from 'chess.js';
import { PIECE_VALUES } from './chessCore';
import {
  PlanStatus,
  SINGLE_TURN_TOKEN_CEILING,
  ShiroFacet,
  pickFacetOfflineEn,
  sanitizeFacetText,
} from './shiroFacetsPlan';
import {
  buildV47SystemPrompt,
  normalizeCommentaryFacet,
  SHIRO_DIALOGUE_BANK_V47,
  type CommentaryTier,
} from './shiroCommentaryDirector';

export const DEFAULT_NIM_MODELS = [
  'nvidia/nemotron-3.5-lightning-30b-a3b',
  'nvidia/nemotron-3.5-bolt-e4b',
  'nvidia/nemotron-3.5-super-vl-120b-a12b',
] as const;
export const SHIRO_MODEL = 'nvidia/nemotron-3.5-lightning-30b-a3b';
export const NVIDIA_NIM_ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions';
export const SHIRO_MODEL_COOLDOWN_MS = 180_000;
export const SHIRO_TTFT_TIMEOUT_MS = 2200;
export const FAILOVER_HTTP_STATUSES = new Set<number>([202, 429, 500, 502, 503, 504]);
export const SHIRO_HARD_TIMEOUT_MS = 3500;
export const SHIRO_MOVE_WAIT_BUDGET_MS = 1800;
export const SHIRO_ASYNC_TALK_TIMEOUT_MS = 4500;
export const LOCAL_LLM_PROBE_TIMEOUT_MS = 1500;
export const LOCAL_LLM_TTFT_TIMEOUT_MS = 5500;
export const LOCAL_LLM_HARD_TIMEOUT_MS = 6000;
export const RECENT_LINES_BUFFER_SIZE = 20;
export const SHIRO_MOVE_FIRST_CLOCK_SEC = 60;
export const SHIRO_MIN_NATURAL_MS = 800;
export const SHIRO_LOW_CLOCK_BYPASS_SEC = 15;
export const SHIRO_FAST_RECAPTURE_BYPASS_MS = 400;
export const SHIRO_MAX_TOKENS = 75;
export const SHIRO_TEMPERATURE = 0.78;
export const SHIRO_TOP_P = 0.9;
export const SHIRO_FREQUENCY_PENALTY = 0.35;
export const SHIRO_PRESENCE_PENALTY = 0.15;
export const SHIRO_AUTO_SPEAK_PROB = 0.4;
export const SHIRO_QUIET_MOVE_INTERVAL = 4;
export const SHIRO_LOCAL_CHAT_COOLDOWN_MS = 1800;
export const SHIRO_LOCAL_QUIET_MOVE_INTERVAL = 2;
export const SHIRO_IDLE_CHATTER_MIN_MS = 10500;
export const SHIRO_IDLE_CHATTER_MAX_MS = 13500;
export const SHIRO_IDLE_QUIET_PROB = 0.28;
export const SHIRO_HIGH_SALIENCE_EVAL_SWING = 0.9;
export const SHIRO_MAX_REQS_PER_MIN = 36;

export function resolveNimModels(overrideModel?: string | null): string[] {
  const out: string[] = [];
  const custom = String(overrideModel || '').trim();
  if (custom) out.push(custom);
  for (const m of DEFAULT_NIM_MODELS) {
    if (!out.includes(m)) out.push(m);
  }
  return out;
}

export class NimModelCircuitBreaker {
  readonly cooldownMs: number;
  private cooldownUntil = new Map<string, number>();
  private lastReasons = new Map<string, string>();
  private lastActiveModel: string = SHIRO_MODEL;

  constructor(cooldownMs: number = SHIRO_MODEL_COOLDOWN_MS) {
    this.cooldownMs = Math.max(1000, cooldownMs);
  }

  private prune(now: number): void {
    for (const [model, until] of this.cooldownUntil.entries()) {
      if (now >= until) {
        this.cooldownUntil.delete(model);
      }
    }
  }

  markFailed(model: string, reason = 'error', now: number = Date.now()): number {
    const m = model.trim();
    if (!m) return 0;
    const until = now + this.cooldownMs;
    this.cooldownUntil.set(m, until);
    this.lastReasons.set(m, reason.slice(0, 80));
    return until;
  }

  markSuccess(model: string): void {
    const m = model.trim();
    if (!m) return;
    this.cooldownUntil.delete(m);
    this.lastReasons.delete(m);
    this.lastActiveModel = m;
  }

  isOpen(model: string, now: number = Date.now()): boolean {
    this.prune(now);
    return this.cooldownUntil.has(model.trim());
  }

  getCandidates(models: readonly string[] = DEFAULT_NIM_MODELS, now: number = Date.now()): string[] {
    this.prune(now);
    return models.filter((m) => !this.cooldownUntil.has(m));
  }

  getActiveModel(models: readonly string[] = DEFAULT_NIM_MODELS, now: number = Date.now()): string {
    const healthy = this.getCandidates(models, now);
    return healthy[0] ?? models[0] ?? SHIRO_MODEL;
  }

  snapshot(models: readonly string[] = DEFAULT_NIM_MODELS, now: number = Date.now()): {
    activeModel: string;
    lastActiveModel: string;
    models: string[];
    cooldowns: Record<string, number>;
  } {
    this.prune(now);
    const cooldowns: Record<string, number> = {};
    for (const m of models) {
      const until = this.cooldownUntil.get(m);
      if (until !== undefined && until > now) {
        cooldowns[m] = Math.round(((until - now) / 1000) * 10) / 10;
      }
    }
    const healthy = models.filter((m) => !this.cooldownUntil.has(m));
    return {
      activeModel: healthy[0] ?? models[0] ?? SHIRO_MODEL,
      lastActiveModel: this.lastActiveModel,
      models: [...models],
      cooldowns,
    };
  }

  reset(): void {
    this.cooldownUntil.clear();
    this.lastReasons.clear();
    this.lastActiveModel = SHIRO_MODEL;
  }
}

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
  bondMemoryLine?: string;
  weaknessMotifTag?: string;
  bestFixMove?: string;
  llmProvider?: 'local' | 'offline';
  idleChatter?: boolean;
  arrowTag?: string;
  commentaryTier?: CommentaryTier;
  useFewShotV47?: boolean;
}

export interface ShiroNimPayload {
  model: string;
  messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>;
  max_tokens: number;
  temperature: number;
  top_p: number;
  frequency_penalty: number;
  presence_penalty: number;
  stream: boolean;
  reasoning_effort?: 'none';
  chat_template_kwargs: { enable_thinking: false };
}

export const SHIRO_SYSTEM_PROMPT =
  "Bạn là Shiro, người chơi cờ vua nói chuyện đời thường kiểu tuyển thủ / STREAMER Việt Nam (v4.7). " +
  "Đã chốt cứng nước đi (không đổi nước, không đọc mã tọa độ máy). " +
  "CHỈ trả về ĐÚNG 1 CÂU NGẮN (6–18 từ), khẩu ngữ cờ vua tự nhiên (khó thở, kẹt Tượng, cấu trúc Tốt nát, đổi Hậu cho nhẹ đầu, cù nhầy). " +
  "CẤM văn phong dịch thuật/tiểu thuyết/trung nhị ('kẻ phàm trần', 'định mệnh', 'hủy diệt', 'sức mạnh tối thượng', 'senpai', 'hihi~'). " +
  "Nếu có [SỰ THẬT BÀN CỜ], CHỈ bám sát sự thật đó, TUYỆT ĐỐI KHÔNG tự bịa tọa độ/chiếu/ăn quân. " +
  "Tầng CASUAL_PRO cấm dùng [shake]/[glitch]; chỉ OVERDRIVE_HYPE mới được dùng [shake]/[glitch]. " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI. Chỉ xuất văn bản thuần, không JSON/markdown/<think>.";

export const SHIRO_SYSTEM_PROMPT_EN =
  "Shiro, natural chess STREAMER (v4.7). Move locked, no UCI. " +
  "1 short sentence (6-18w), casual chess talk (cramped bishop, weak squares, pawn structure, tempo). " +
  "Ban cringe/anime tropes (mortal, destiny, senpai, hihi~). " +
  "[FACT]=truth (never invent squares); [IF-PLAN]=hypothetical. " +
  "Only OVERDRIVE_HYPE uses [shake]/[glitch]. Plain text, no JSON/<think>.";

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

export class ShuffleBag<T> {
  private bag: T[] = [];
  private last: T | null = null;
  constructor(
    private readonly items: readonly T[],
    private readonly rng: () => number = Math.random
  ) {}

  draw(): T {
    if (this.items.length === 0) {
      return '' as unknown as T;
    }
    if (this.bag.length === 0) {
      this.bag = [...this.items];
      for (let i = this.bag.length - 1; i > 0; i--) {
        const j = Math.floor(this.rng() * (i + 1)) % (i + 1);
        [this.bag[i], this.bag[j]] = [this.bag[j], this.bag[i]];
      }
      if (this.bag.length > 1 && this.bag[this.bag.length - 1] === this.last) {
        [this.bag[0], this.bag[this.bag.length - 1]] = [this.bag[this.bag.length - 1], this.bag[0]];
      }
    }
    const picked = this.bag.pop() as T;
    this.last = picked;
    return picked;
  }
}

export function stripThinkingBlocks(rawText: string, options: { hidePartialTag?: boolean } = {}): string {
  let s = String(rawText || '');
  if (!s) return '';
  s = s.replace(/<think\b[^>]*>[\s\S]*?<\/think\s*>/gi, '');
  s = s.replace(/<think\b[^>]*>[\s\S]*$/gi, '');
  if (options.hidePartialTag) {
    s = s.replace(/<(?:t(?:h(?:i(?:n(?:k)?)?)?)?)?$/i, '');
  }
  return s.replace(/\s{2,}/g, ' ').trim();
}

export function extractRecentAssistantLines(
  recentHistory: ShiroHistoryTurn[] | undefined,
  maxItems = 4,
  maxChars = 44,
  skipVietnamese = false
): string[] {
  if (!Array.isArray(recentHistory)) return [];
  const out: string[] = [];
  for (let i = recentHistory.length - 1; i >= 0; i--) {
    const h = recentHistory[i];
    if (!h || h.role !== 'assistant' || typeof h.content !== 'string') continue;
    const cleaned = h.content.replace(/\s+/g, ' ').trim();
    if (!cleaned) continue;
    if (skipVietnamese && containsVietnameseText(cleaned)) continue;
    const compact = cleaned.slice(0, maxChars).trim();
    if (compact && !out.includes(compact)) out.push(compact);
    if (out.length >= maxItems) break;
  }
  return out;
}

export interface TalkSyncPlan {
  moveFirstImmediate: boolean;
  waitBudgetMs: number;
  asyncTimeoutMs: number;
  reason: string;
}

export function computeTalkSyncPlan(params: { secsLeft: number; isFirstMove?: boolean }): TalkSyncPlan {
  const isFirst = Boolean(params.isFirstMove);
  if (!isFirst && params.secsLeft >= SHIRO_MOVE_FIRST_CLOCK_SEC) {
    return {
      moveFirstImmediate: false,
      waitBudgetMs: SHIRO_MOVE_WAIT_BUDGET_MS,
      asyncTimeoutMs: SHIRO_ASYNC_TALK_TIMEOUT_MS,
      reason: 'wait_budget_1_8s',
    };
  }
  return {
    moveFirstImmediate: true,
    waitBudgetMs: 0,
    asyncTimeoutMs: SHIRO_ASYNC_TALK_TIMEOUT_MS,
    reason: isFirst ? 'first_move_async' : 'low_clock_move_first',
  };
}

const HIGH_SALIENCE_BADGES = new Set(['!!', '!', '?', '??', '✖']);

export interface ShouldInvokeShiroParams {
  aiChatEnabled: boolean;
  cloudConfigured: boolean;
  secsLeft: number;
  plannedDelayMs?: number;
  isRecaptureOrPremove?: boolean;
  isUserChat?: boolean;
  isPeakEvent?: boolean;
  moveBadge?: string;
  isGambitSac?: boolean;
  isBigCapture?: boolean;
  givesCheck?: boolean;
  evalSwing?: number;
  facetSwitched?: boolean;
  yandereSpike?: boolean;
  quietMovesSinceLastTalk?: number;
  quietMoveInterval?: number;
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
  if (params.moveBadge && HIGH_SALIENCE_BADGES.has(params.moveBadge.trim())) {
    return { ok: true, reason: 'salience_badge' };
  }
  if (params.isGambitSac) return { ok: true, reason: 'salience_gambit_sac' };
  if (params.isBigCapture) return { ok: true, reason: 'salience_big_capture' };
  if (params.givesCheck) return { ok: true, reason: 'salience_check' };
  if (Math.abs(params.evalSwing ?? 0) >= SHIRO_HIGH_SALIENCE_EVAL_SWING) {
    return { ok: true, reason: 'salience_eval_swing' };
  }
  if (params.facetSwitched || params.yandereSpike) {
    return { ok: true, reason: 'salience_facet_shift' };
  }
  const interval = Math.max(4, Math.round(params.quietMoveInterval ?? SHIRO_QUIET_MOVE_INTERVAL));
  if ((params.quietMovesSinceLastTalk ?? 0) >= interval) {
    return { ok: true, reason: 'periodic_quiet_talk' };
  }
  if (params.autoSpeakProb !== undefined) {
    const r = params.rng ? params.rng() : Math.random();
    const prob = Math.max(0, Math.min(1, params.autoSpeakProb));
    return r <= prob ? { ok: true, reason: 'autonomous_talk' } : { ok: false, reason: 'calm_move_throttled' };
  }
  return { ok: false, reason: 'calm_move_throttled' };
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
    if (ctx.bondMemoryLine?.trim()) {
      parts.push(ctx.bondMemoryLine.trim().slice(0, 115));
    }
    if (ctx.weaknessMotifTag?.trim()) {
      const wm = ctx.weaknessMotifTag.trim().toUpperCase().slice(0, 28);
      const fix = ctx.bestFixMove?.trim().slice(0, 12);
      parts.push(`[WEAK:${wm}${fix ? `|FIX:${fix}` : ''}]`);
    }
    if (ctx.commentaryTier) {
      parts.push(`[TIER:${ctx.commentaryTier}|FACET:${normalizeCommentaryFacet(facetU)}]`);
    }
    const recentEnLines = extractRecentAssistantLines(ctx.recentHistory, 4, 42, true);
    if (recentEnLines.length > 0) {
      parts.push(`[RECENT_LINES_DO_NOT_REPEAT]:${recentEnLines.map((ln) => `"${ln}"`).join('|')}`);
    }
    sysPrompt = ctx.useFewShotV47
      ? buildV47SystemPrompt({
          lang: 'en',
          tier: ctx.commentaryTier || 'CASUAL_PRO',
          facet: normalizeCommentaryFacet(facetU),
        })
      : SHIRO_SYSTEM_PROMPT_EN;
  } else {
    const facetU = (ctx.facet || 'TRICKSTER').toUpperCase();
    parts = [
      `Mặt nạ: ${facetU}. Tâm trạng hiện tại: ${ctx.moodLabel} (cay cú ${ctx.tilt.toFixed(1)}/10, tự tin ${ctx.confidence.toFixed(1)}/10, mệt ${ctx.fatigue.toFixed(1)}/10).`,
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
        `[SỰ THẬT BÀN CỜ]: ${ctx.boardFact}. (CHỈ bình luận theo sự thật này, nhắc >=1 chi tiết cụ thể).`
      );
    }
    if (ctx.ifLine?.trim()) {
      parts.push(`[IF-PLAN]: ${ctx.ifLine.trim().slice(0, 96)}`);
    }
    if (ctx.decidedMoveDesc) {
      parts.push(`Nước em đã chốt cứng sắp đi: ${ctx.decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
    }
    if (ctx.userMessage?.trim()) {
      parts.push(`Anh vừa nhắn: "${ctx.userMessage.trim().slice(0, 240)}"`);
    }
    if (ctx.bondMemoryLine?.trim()) {
      parts.push(ctx.bondMemoryLine.trim().slice(0, 115));
    }
    if (ctx.weaknessMotifTag?.trim()) {
      const wm = ctx.weaknessMotifTag.trim().toUpperCase().slice(0, 28);
      const fix = ctx.bestFixMove?.trim().slice(0, 12);
      parts.push(`[ĐIỂM YẾU:${wm}]${fix ? ` (nước sửa: ${fix})` : ''}`);
    }
    if (ctx.commentaryTier) {
      parts.push(`[TẦNG:${ctx.commentaryTier}|MẶT_NẠ:${normalizeCommentaryFacet(facetU)}]`);
    }
    const recentViLines = extractRecentAssistantLines(ctx.recentHistory, 4, 44, false);
    if (recentViLines.length > 0) {
      parts.push(`[RECENT_LINES_DO_NOT_REPEAT]: ${recentViLines.map((ln) => `"${ln}"`).join('|')}`);
    }
    parts.push('Chỉ trả về đúng 1 câu ngắn 6–18 từ tiếng Việt cờ vua đời thường, không JSON.');
    sysPrompt = ctx.useFewShotV47
      ? buildV47SystemPrompt({
          lang: 'vi',
          tier: ctx.commentaryTier || 'CASUAL_PRO',
          facet: normalizeCommentaryFacet(facetU),
        })
      : SHIRO_SYSTEM_PROMPT;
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

  const payload: ShiroNimPayload = {
    model: SHIRO_MODEL,
    messages: [
      { role: 'system', content: sysPrompt },
      ...historyMsgs,
      { role: 'user', content: parts.join(' ') },
    ],
    max_tokens: SHIRO_MAX_TOKENS,
    temperature: SHIRO_TEMPERATURE,
    top_p: SHIRO_TOP_P,
    frequency_penalty: SHIRO_FREQUENCY_PENALTY,
    presence_penalty: SHIRO_PRESENCE_PENALTY,
    stream: true,
    reasoning_effort: 'none',
    chat_template_kwargs: { enable_thinking: false },
  };

  if (isEn && ctx.bondMemoryLine?.trim() && estimatePromptTokens(payload) >= SINGLE_TURN_TOKEN_CEILING) {
    while (payload.messages.length > 2 && estimatePromptTokens(payload) >= SINGLE_TURN_TOKEN_CEILING) {
      payload.messages.splice(1, 1);
    }
    if (estimatePromptTokens(payload) >= SINGLE_TURN_TOKEN_CEILING) {
      const last = payload.messages[payload.messages.length - 1];
      last.content = last.content.replace(/\s*\[RECENT_LINES_DO_NOT_REPEAT\]:.*$/, '').trim();
    }
    if (estimatePromptTokens(payload) >= SINGLE_TURN_TOKEN_CEILING) {
      const last = payload.messages[payload.messages.length - 1];
      const maxU = Math.max(60, Math.floor((SINGLE_TURN_TOKEN_CEILING - 1) * 3.2) - sysPrompt.length - 30);
      last.content = last.content.slice(0, maxU).trim();
    }
  }
  return payload;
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
  model?: string;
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
      model?: unknown;
      fallback?: unknown;
      reason?: unknown;
      choices?: Array<{ delta?: { content?: unknown }; message?: { content?: unknown } }>;
    };
    const modelName = typeof obj.model === 'string' && obj.model.trim() ? obj.model.trim() : undefined;
    if (obj.fallback === true) {
      return {
        fallback: true,
        reason: typeof obj.reason === 'string' ? obj.reason : 'fallback',
        done: true,
      };
    }
    if (typeof obj.delta === 'string' && obj.delta.length > 0) {
      return modelName ? { delta: obj.delta, model: modelName, done: false } : { delta: obj.delta, done: false };
    }
    const c0 = obj.choices?.[0];
    if (typeof c0?.delta?.content === 'string' && c0.delta.content.length > 0) {
      return modelName
        ? { delta: c0.delta.content, model: modelName, done: false }
        : { delta: c0.delta.content, done: false };
    }
    if (typeof c0?.message?.content === 'string' && c0.message.content.length > 0) {
      return modelName
        ? { delta: c0.message.content, model: modelName, done: false }
        : { delta: c0.message.content, done: false };
    }
  } catch {
    // Ignore partial/invalid SSE lines
  }
  return { done: false };
}

export const OFFLINE_SHIRO_BANK_EN: Record<string, string[]> = {
  gambit_offer: SHIRO_DIALOGUE_BANK_V47.chat.en.gambit,
  sweet_trap: SHIRO_DIALOGUE_BANK_V47.tiers.SPICY_REACT.en.TRICKSTER.sweet_trap,
  queen_trade_hate: SHIRO_DIALOGUE_BANK_V47.chat.en.queen_trade,
  bot_blunder: SHIRO_DIALOGUE_BANK_V47.tiers.SPICY_REACT.en.SLEEPY_DEREDERE.bot_slip,
  memory_recall: SHIRO_DIALOGUE_BANK_V47.tiers.SPICY_REACT.en.COLD_PRODIGY.weakness_repeat,
  memory_fading: [
    `Wait, this position looks familiar... ${HESITATE_MARKER} let me re-check the exact move order.`,
    `Feels like deja vu ${HESITATE_MARKER} double-checking so I do not slip.`,
  ],
  yandere_tilt: SHIRO_DIALOGUE_BANK_V47.chat.en.yandere_tilt,
  refractory_tired: SHIRO_DIALOGUE_BANK_V47.tiers.CASUAL_PRO.en.SLEEPY_DEREDERE.quiet,
  pat: SHIRO_DIALOGUE_BANK_V47.chat.en.pat,
  tease: SHIRO_DIALOGUE_BANK_V47.chat.en.tease,
  draw: SHIRO_DIALOGUE_BANK_V47.chat.en.draw,
  generic: SHIRO_DIALOGUE_BANK_V47.chat.en.generic,
};

export type OfflineShiroEventKey = keyof typeof OFFLINE_SHIRO_BANK_EN;

const DYNAMIC_TEMPLATES_EN: readonly string[] = [
  'Locking {moveRef}—watch how sharp this {gambitRef} pressure gets{evalSfx}.',
  'That {moveRef} lands right on the nerve{capSfx}{planSfx}.',
  "Tempo secured with {moveRef}{evalSfx}; your king won't breathe easily.",
  'Sneaky geometry on {moveRef}{capSfx}{gambitSfx}—good luck untangling that.',
  'No bluffing here: {moveRef} keeps the initiative loud{evalSfx}.',
  'Dropping {moveRef} straight into the mix{planSfx}.',
  'Your board just got cramped after {moveRef}{evalSfx}.',
  'Sharp eyes spotted {moveRef}{capSfx}; keeping the attack rolling.',
  'Love the chaos on {moveRef}{gambitSfx}{planSfx}.',
  "Quietly sliding {moveRef} into place{evalSfx}—don't blink.",
  'That {moveRef} feels criminally natural{capSfx}.',
  'Stepping on the gas via {moveRef}{evalSfx}{gambitSfx}.',
  'Cutting off your counterplay right at {moveRef}{planSfx}.',
  'One crisp swing: {moveRef}{capSfx}{evalSfx}.',
  'Adding more spice with {moveRef}{gambitSfx}—hope chess stops here.',
  'Watch the diagonals tighten after {moveRef}{planSfx}.',
  "Already committed to {moveRef}{capSfx}; let's test your defense.",
  'Every piece wakes up after {moveRef}{evalSfx}.',
  'Pushing the clock and the board with {moveRef}{gambitSfx}.',
  'No free turns left once {moveRef} hits the felt{evalSfx}.',
  'Turning the screws gently on {moveRef}{planSfx}.',
  'Classic VTuber greed: {moveRef}{capSfx} and zero regrets.',
  'Check the eval bar wobble after {moveRef}{evalSfx}.',
  'Claiming the juicy squares with {moveRef}{gambitSfx}.',
  "Let's see how you dodge {moveRef}{capSfx}{planSfx}.",
  'Crisp, ruthless, locked in: {moveRef}{evalSfx}.',
  'Shiro likes the tension after {moveRef}{gambitSfx}.',
  'Small detail, big bite—{moveRef} stays on target{evalSfx}.',
];

const DYNAMIC_TEMPLATES_VI: readonly string[] = [
  'Em chốt {moveRef} nha{evalSfx}{gambitSfx}—thế này bắt đầu căng rồi đó.',
  'Đặt {moveRef} xuống bàn{capSfx}{planSfx}, anh xoay xở thử coi.',
  'Giữ nhịp bằng {moveRef}{evalSfx}, đừng để Vua hở thêm đó nha.',
  'Nước {moveRef} nhìn hiền vậy thôi chứ siết thế gắt lắm{gambitSfx}.',
  'Không nói suông đâu: {moveRef}{capSfx} giữ nguyên sức ép luôn.',
  'Thả nhẹ {moveRef} vào điểm nóng{planSfx}, anh nhớ soi kỹ nhé.',
  'Thế cờ tự dưng chật lại sau {moveRef}{evalSfx}.',
  'Bắt trúng góc sáng với {moveRef}{capSfx}, em giữ đà công tiếp.',
  'Mình thích vị này ghê—{moveRef}{gambitSfx}{planSfx}.',
  'Lặng lẽ gài {moveRef} vô trận{evalSfx}, chớp mắt là trễ đó.',
  'Cảm giác tay cực thuận trên {moveRef}{capSfx} luôn.',
  'Đạp ga thêm chút bằng {moveRef}{evalSfx}{gambitSfx}.',
  'Chặn đường phản công ngay từ {moveRef}{planSfx}.',
  'Một nhịp gọn gàng: {moveRef}{capSfx}{evalSfx}.',
  'Chêm thêm gia vị {gambitRef} bằng {moveRef}, hết cửa cầu may nha.',
  'Các đường chéo siết dần sau {moveRef}{planSfx}.',
  'Em khóa cứng {moveRef}{capSfx} rồi, thử xem anh đỡ sao.',
  'Cả dàn quân tỉnh ngủ ngay khi {moveRef} chạm bàn{evalSfx}.',
  'Ép cả đồng hồ lẫn thế cờ với {moveRef}{gambitSfx}.',
  'Hết lượt nghỉ rồi kể từ {moveRef}{evalSfx}.',
  'Vặn chặt thế trận thêm một nấc ở {moveRef}{planSfx}.',
  'Đúng kiểu tham công của Shiro: {moveRef}{capSfx} mà chẳng rén.',
  'Thanh đánh giá vừa rung nhẹ sau {moveRef}{evalSfx} kìa.',
  'Chiếm trọn ô ngon bằng {moveRef}{gambitSfx}.',
  'Để xem anh né {moveRef}{capSfx}{planSfx} kiểu gì đây.',
  'Gọn tay, sắc lẹm, chốt luôn {moveRef}{evalSfx}.',
];

const globalDynBagEn = new ShuffleBag(DYNAMIC_TEMPLATES_EN);
const globalDynBagVi = new ShuffleBag(DYNAMIC_TEMPLATES_VI);

function parseFactTokens(boardFact?: string): { moveRef: string; captured: string; tactic: string; isCheck: string } {
  const out = { moveRef: '', captured: '', tactic: '', isCheck: '' };
  const raw = String(boardFact || '').trim();
  if (!raw) return out;
  const parts = raw.split('|').map((p) => p.trim());
  if (parts[0]) {
    if (parts[0].includes('→')) {
      const [piece, sq] = parts[0].split('→');
      const pClean = piece.trim();
      const sClean = sq.trim();
      out.moveRef = containsVietnameseText(pClean) ? `${pClean} lên ${sClean}` : `${pClean} to ${sClean}`;
    } else {
      out.moveRef = parts[0];
    }
  }
  for (const seg of parts.slice(1)) {
    const low = seg.toLowerCase();
    const colon = seg.indexOf(':');
    if (colon < 0) continue;
    const val = seg.slice(colon + 1).trim();
    if (!val || val.toLowerCase() === 'none' || val.toLowerCase() === 'không') continue;
    if (low.startsWith('cap:') || low.startsWith('ăn:')) out.captured = val;
    else if (low.startsWith('check:') || low.startsWith('chiếu:')) out.isCheck = val;
    else if (low.startsWith('tactic:') || low.startsWith('chiến thuật:')) out.tactic = val;
  }
  return out;
}

function formatDynamicOfflineLine(params: {
  isEn: boolean;
  boardFact?: string;
  ifLine?: string;
  gambitName?: string;
  evalText?: string;
  evalSwing?: number;
  moveDesc?: string;
  facet: ShiroFacet;
  rng?: () => number;
}): string {
  const parsed = parseFactTokens(params.boardFact);
  const moveRef = parsed.moveRef || (params.moveDesc?.trim().slice(0, 34) || (params.isEn ? 'this move' : 'nước này'));
  const gName = (params.gambitName || '').trim().slice(0, 28);
  const evClean = (params.evalText || '').trim().slice(0, 12);
  let planClean = (params.ifLine || '').trim();
  const idx = planClean.indexOf('If-Plan:');
  if (idx >= 0) planClean = planClean.slice(idx + 'If-Plan:'.length).trim();
  planClean = planClean.replace(/\.$/, '').slice(0, 48);
  const swing = params.evalSwing ?? 0;

  if (params.isEn) {
    const capSfx = parsed.captured
      ? ` snagging the ${parsed.captured}`
      : parsed.tactic
        ? ` with a ${parsed.tactic}`
        : '';
    const gambitRef = gName || 'tactical';
    const gambitSfx = gName ? ` in this ${gName}` : '';
    const evalSfx = evClean ? ` (${evClean})` : Math.abs(swing) >= 0.9 ? ` (swing ${swing >= 0 ? '+' : ''}${swing.toFixed(1)})` : '';
    const planSfx = planClean && !containsVietnameseText(planClean) ? ` — next eye: ${planClean}` : '';
    const tpl = params.rng
      ? DYNAMIC_TEMPLATES_EN[Math.floor(params.rng() * DYNAMIC_TEMPLATES_EN.length) % DYNAMIC_TEMPLATES_EN.length]
      : globalDynBagEn.draw();
    let line = tpl
      .replaceAll('{moveRef}', moveRef)
      .replaceAll('{capSfx}', capSfx)
      .replaceAll('{gambitRef}', gambitRef)
      .replaceAll('{gambitSfx}', gambitSfx)
      .replaceAll('{evalSfx}', evalSfx)
      .replaceAll('{planSfx}', planSfx);
    if (capSfx && !tpl.includes('{capSfx}')) {
      line = `${line.replace(/\.$/, '')} — ${capSfx.trim()}.`;
    }
    if (evalSfx && !tpl.includes('{evalSfx}')) {
      line = `${line.replace(/\.$/, '')}${evalSfx}.`;
    }
    if (params.facet === 'YANDERE_BERSERK' && !parsed.captured && !parsed.isCheck) {
      line += ' No escape.';
    } else if (params.facet === 'SLEEPY_DEREDERE') {
      line += ' Keeping it cozy.';
    }
    return sanitizeFacetText(line.replace(/\s{2,}/g, ' ').trim(), params.facet);
  }

  const capSfx = parsed.captured
    ? ` ăn gọn ${parsed.captured}`
    : parsed.tactic
      ? ` gài ${parsed.tactic}`
      : '';
  const gambitRef = gName || 'Gambit';
  const gambitSfx = gName ? ` (${gName})` : '';
  const evalSfx = evClean ? ` (${evClean})` : Math.abs(swing) >= 0.9 ? ` (lật ${swing >= 0 ? '+' : ''}${swing.toFixed(1)})` : '';
  const planSfx = planClean ? ` — canh tiếp ${planClean}` : '';
  const tpl = params.rng
    ? DYNAMIC_TEMPLATES_VI[Math.floor(params.rng() * DYNAMIC_TEMPLATES_VI.length) % DYNAMIC_TEMPLATES_VI.length]
    : globalDynBagVi.draw();
  let line = tpl
    .replaceAll('{moveRef}', moveRef)
    .replaceAll('{capSfx}', capSfx)
    .replaceAll('{gambitRef}', gambitRef)
    .replaceAll('{gambitSfx}', gambitSfx)
    .replaceAll('{evalSfx}', evalSfx)
    .replaceAll('{planSfx}', planSfx);
  if (capSfx && !tpl.includes('{capSfx}')) {
    line = `${line.replace(/\.$/, '')} — ${capSfx.trim()}.`;
  }
  if (evalSfx && !tpl.includes('{evalSfx}')) {
    line = `${line.replace(/\.$/, '')}${evalSfx}.`;
  }
  return line.replace(/\s{2,}/g, ' ').trim();
}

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
  ifLine?: string;
  gambitName?: string;
  evalText?: string;
  evalSwing?: number;
  moveDesc?: string;
  topMoveSan?: string;
  hangingSummary?: string;
  moveNumber?: number;
  lastBotMoveSan?: string;
  evalWhite?: number;
  playerColor?: 'w' | 'b';
  facet?: ShiroFacet;
  planStatus?: PlanStatus;
  bondMemoryLine?: string;
  chatLanguage?: ShiroChatLanguage;
  rng?: () => number;
}): string {
  const r = params.rng ? params.rng() : Math.random();
  const isEn = normalizeShiroChatLang(params.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
  const rawMsg = (params.userMessage || '').trim();
  const msg = rawMsg.toLowerCase();
  const facetNow: ShiroFacet = params.facet || 'TRICKSTER';
  const hasDynCtx = Boolean(
    params.boardFact ||
      params.ifLine ||
      params.gambitName ||
      params.evalText ||
      Math.abs(params.evalSwing ?? 0) >= 0.9 ||
      params.moveDesc
  );

  const pickFrom = (arr: readonly string[]): string => arr[Math.floor(r * arr.length) % arr.length];
  const pickEn = (bucket: OfflineShiroEventKey): string => {
    const arr = OFFLINE_SHIRO_BANK_EN[bucket] || OFFLINE_SHIRO_BANK_EN.generic;
    return sanitizeFacetText(pickFrom(arr), facetNow);
  };

  // Compute human-friendly evaluation perspective relative to player
  const hasEvalNum = typeof params.evalWhite === 'number' && Number.isFinite(params.evalWhite);
  const playerSide = params.playerColor || 'w';
  const playerEvalNum = hasEvalNum ? (playerSide === 'w' ? params.evalWhite! : -params.evalWhite!) : null;
  const evalLabelEn =
    params.evalText || (playerEvalNum !== null ? `${playerEvalNum >= 0 ? '+' : ''}${playerEvalNum.toFixed(2)}` : '');
  const evalStandingEn =
    playerEvalNum === null
      ? 'pretty even so far'
      : playerEvalNum >= 1.5
        ? `looking really strong for you (${evalLabelEn})`
        : playerEvalNum >= 0.45
          ? `slightly favoring you (${evalLabelEn})`
          : playerEvalNum <= -1.5
            ? `pretty sharp in my favor (${evalLabelEn})`
            : playerEvalNum <= -0.45
              ? `leaning my way a bit (${evalLabelEn})`
              : `dead balanced (${evalLabelEn})`;
  const evalStandingVi =
    playerEvalNum === null
      ? 'khá cân bằng nè'
      : playerEvalNum >= 1.5
        ? `anh đang dẫn khá rõ đó (${evalLabelEn})`
        : playerEvalNum >= 0.45
          ? `anh đang nhỉnh hơn em xíu (${evalLabelEn})`
          : playerEvalNum <= -1.5
            ? `em đang áp đảo khá mạnh rồi (${evalLabelEn})`
            : playerEvalNum <= -0.45
              ? `em đang nhỉnh hơn chút xíu (${evalLabelEn})`
              : `hai bên đang khá cân bằng (${evalLabelEn})`;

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
    if (params.planStatus === 'SNAP' && params.isMoveContext && !msg && !hasDynCtx) {
      return pickFacetOfflineEn(facetNow, 'snap', params.rng);
    }
    if (msg) {
      // Preserve explicit headpat / tease / draw / queen / gambit interactions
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

      // Natural everyday & chess Q&A (strictly English in EN mode)
      if (/hint|best move|what should i|should i play|help|advice|suggest|đi gì|di gi|gợi ý|goi y|nước nào|nuoc nao/.test(msg)) {
        if (params.topMoveSan) {
          const extra = params.evalText ? ` (eval ${params.evalText})` : '';
          return sanitizeFacetText(`Try checking ${params.topMoveSan}${extra} — it looks like the cleanest idea here.`, facetNow);
        }
        return sanitizeFacetText('Focus on developing active pieces, fighting for the center, and keeping your King safe first.', facetNow);
      }
      if (/who.*win|eval|score|position|better|losing|ai thắng|ai thang|thế cờ|the co|đánh giá|danh gia/.test(msg)) {
        const mvNote = params.moveNumber ? ` On move ${params.moveNumber}, ` : ' Right now, ';
        return sanitizeFacetText(`${mvNote}the position is ${evalStandingEn}.`, facetNow);
      }
      if (/why|explain|what.*plan|idea|sao đi|tại sao|tai sao|giải thích|giai thich/.test(msg)) {
        if (params.lastBotMoveSan) {
          const detail = params.boardFact ? ` — ${params.boardFact}.` : ' to keep pressure and fight for tempo.';
          return sanitizeFacetText(`I played ${params.lastBotMoveSan}${detail}`, facetNow);
        }
        if (params.gambitName) {
          return sanitizeFacetText(`I'm aiming for active play out of ${params.gambitName} — fast development over grabbing pawns.`, facetNow);
        }
        return sanitizeFacetText("My plan is simple: control the center, open lines against the King, and stay one tempo ahead.", facetNow);
      }
      if (/threat|hanging|danger|attack|safe|treo|nguy hiểm|đe dọa/.test(msg)) {
        if (params.hangingSummary) {
          return sanitizeFacetText(`Watch out for loose pieces: ${params.hangingSummary}.`, facetNow);
        }
        return sanitizeFacetText('No glaring hanging pieces right this second — just double-check checks and forks before you move!', facetNow);
      }
      if (/who are you|your name|what are you|bot|ai\?|real person|tên gì|ten gi|là ai|la ai/.test(msg)) {
        return sanitizeFacetText(
          "I'm Kurogane Shiro — your cheeky chess partner and gambit coach. Ask me for hints, evals, or why I played a move anytime!",
          facetNow
        );
      }
      if (/how are you|how r u|what are you doing|whats up|what's up|your mood|khỏe không|khoe khong|làm gì|lam gi/.test(msg)) {
        const moodNote =
          params.tilt >= 6.5
            ? 'a little fired up right now'
            : params.fatigue >= 6.5
              ? 'a bit sleepy'
              : params.confidence >= 7.5
                ? 'feeling super sharp'
                : 'relaxed and watching the center';
        return sanitizeFacetText(`I'm ${moodNote}~ how's your game feeling?`, facetNow);
      }
      if (/^(hi|hello|hey|yo|sup|helo|alo|chao|chào)\b|good (morning|afternoon|evening)|xin chao|xin chào/.test(msg)) {
        const mvNote = params.moveNumber && params.moveNumber > 1 ? ` We're on move ${params.moveNumber}.` : '';
        return sanitizeFacetText(
          pickFrom([
            `Hey! I'm Shiro~ ready for a sharp game?${mvNote}`,
            `Hi there! Ask me about the position, hints, or just chat while we play.${mvNote}`,
          ]),
          facetNow
        );
      }
      if (/thank|thanks|ty|tks|cảm ơn|cam on|cám ơn/.test(msg)) {
        return sanitizeFacetText("Anytime! Keep playing bold moves and I'll keep up with you~", facetNow);
      }
      if (/bye|goodbye|goodnight|gn|sleep|tạm biệt|ngủ/.test(msg)) {
        return sanitizeFacetText('Good game! Rest up and come back for a rematch whenever you want.', facetNow);
      }
      if (/bored|joke|funny|fun|chán|buồn|đùa/.test(msg)) {
        return sanitizeFacetText(
          pickFrom([
            "Why did the knight refuse to move straight? He prefers taking life one L at a time~",
            "Bored? Drop a gambit pawn and watch how fast things get wild!",
          ]),
          facetNow
        );
      }
      if (/\?|what|how|when|where|can you|do you|gì|sao|đâu|không/.test(msg)) {
        const hintSuffix = params.topMoveSan ? ` Right now I'd eye ${params.topMoveSan} (${evalStandingEn}).` : ` Currently the board is ${evalStandingEn}.`;
        return sanitizeFacetText(
          `Good question! I can talk about the best move, who's winning, threats, or why I played my last move.${hintSuffix}`,
          facetNow
        );
      }
      return pickFacetOfflineEn(facetNow, 'generic', params.rng);
    }

    if (params.eventFlag === 'SWEET_TRAP') {
      return hasDynCtx
        ? formatDynamicOfflineLine({ ...params, isEn: true, facet: facetNow })
        : pickFacetOfflineEn(facetNow, 'sweet_trap', params.rng);
    }
    if (params.milestoneTag && /exploit|bắt bài/i.test(params.milestoneTag)) {
      return sanitizeFacetText('Read that habit from a mile away, right into the line.', facetNow);
    }
    if (params.milestoneTag && /pout|dỗi/i.test(params.milestoneTag)) {
      return sanitizeFacetText('You know that gambit already, switching to a side line.', facetNow);
    }
    if (params.milestoneTag && /muscle|phản xạ/i.test(params.milestoneTag)) {
      return sanitizeFacetText('Pure muscle memory there, played it on reflex.', facetNow);
    }
    if (params.memoryTier === 'CLEAR_MEMORY') {
      const motif = params.memoryMotifLabel ? ` (${params.memoryMotifLabel})` : '';
      return sanitizeFacetText(`Remembered that trap${motif} clearly, stepping right around it.`, facetNow);
    }
    if (params.memoryTier === 'FADING_MEMORY') return pickEn('memory_fading');
    if (params.isGambitSac) {
      return hasDynCtx
        ? formatDynamicOfflineLine({ ...params, isEn: true, gambitName: params.gambitName || 'gambit', facet: facetNow })
        : pickFacetOfflineEn(facetNow, 'gambit_offer', params.rng);
    }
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
    if (params.isMoveContext || hasDynCtx) {
      return formatDynamicOfflineLine({ ...params, isEn: true, facet: facetNow });
    }
    if (params.bondMemoryLine?.includes('Rival-Dere') && !msg && params.confidence >= 5.0) {
      return sanitizeFacetText("Fair play, you've earned a serious game today.", facetNow);
    }
    if (params.confidence >= 8.0) {
      return sanitizeFacetText('Clean position. Keeping the tempo rolling.', facetNow);
    }
    return pickFacetOfflineEn(facetNow, 'generic', params.rng);
  }

  // Vietnamese backup bank (sourced cleanly from shared_shiro_dialogue_bank_v47.json)
  if (params.eventKey === 'queen_trade_hate') {
    return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.queen_trade);
  }
  if (params.eventKey === 'bot_blunder') {
    return pickFrom(SHIRO_DIALOGUE_BANK_V47.tiers.SPICY_REACT.vi.SLEEPY_DEREDERE.bot_slip);
  }
  if (params.eventKey === 'refractory_tired') {
    return pickFrom(SHIRO_DIALOGUE_BANK_V47.tiers.CASUAL_PRO.vi.SLEEPY_DEREDERE.quiet);
  }

  if (msg) {
    if (/khen|giỏi|gioi|ngoan|đáng yêu|dang yeu|xinh|thương|thuong|dễ thương|de thuong|cute|smart|good|nice/.test(msg)) {
      return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.pat);
    }
    if (/gà|ga |yếu|yeu|gà mờ|chậm|cham|ngốc|ngoc|non|dở|do |thua|hihi|haha|noob|ez/.test(msg)) {
      return params.tilt >= 6.5
        ? pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.yandere_tilt)
        : pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.tease);
    }
    if (/hòa|hoa|tha|xin|năn nỉ|nan ni|chịu|chiu|draw|mercy/.test(msg)) {
      return params.fatigue >= 6.5
        ? 'Hôm nay hơi mỏi đầu, chắc cân nhắc nhận hòa được.'
        : pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.draw);
    }
    if (/gambit|khai cuộc|khai cuoc|muzio|stafford|budapest|morra|king/.test(msg)) {
      return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.gambit);
    }
    if (/đổi hậu|doi hau|queen/.test(msg)) {
      return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.queen_trade);
    }

    // Natural everyday & chess Q&A in Vietnamese (chess questions checked before greetings)
    if (/đi gì|di gi|đi đâu|di dau|nước nào|nuoc nao|nên đi|nen di|gợi ý|goi y|mách nước|mach nuoc|nước tốt|tư vấn|tu van|giúp|giup|hint|best move|help/.test(msg)) {
      if (params.topMoveSan) {
        const extra = params.evalText ? ` (đánh giá ${params.evalText})` : '';
        return `Anh thử ngó nước ${params.topMoveSan}${extra} xem sao nè — em thấy nước đó sáng và chắc nhất lúc này đó.`;
      }
      return 'Giai đoạn này anh ưu tiên phát triển Mã/Tượng, chiếm trung tâm và nhập thành giữ Vua an toàn trước nha.';
    }
    if (/ai thắng|ai thang|đang thắng|dang thang|ai hơn|ai hon|thế cờ|the co|đánh giá|danh gia|bao nhiêu điểm|eval|winning|losing/.test(msg)) {
      const mvNote = params.moveNumber ? `Ở nước ${params.moveNumber}, ` : 'Hiện tại ';
      return `${mvNote}${evalStandingVi}.`;
    }
    if (/sao đi|sao em đi|sao lại đi|tại sao|tai sao|giải thích|giai thich|ý đồ|y do|kế hoạch|ke hoach|why|explain/.test(msg)) {
      if (params.lastBotMoveSan) {
        const detail = params.boardFact ? ` (${params.boardFact})` : ' để giữ nhịp và tạo sức ép lên trung tâm';
        return `Nước ${params.lastBotMoveSan} em đi là${detail} đó anh.`;
      }
      if (params.gambitName) {
        return `Em đang bám ý đồ khai cuộc ${params.gambitName} — ưu tiên phát triển quân nhanh hơn là giữ từng con Tốt nè.`;
      }
      return 'Ý đồ của em đơn giản thôi: chiếm trung tâm, mở cột tấn công Vua và giữ nhịp đi nhanh hơn anh một bước!';
    }
    if (/treo|bị ăn|nguy hiểm|đe dọa|de doa|dọa gì|doa gi|chiếu|chieu|threat|hanging|danger/.test(msg)) {
      if (params.hangingSummary) {
        return `Anh cẩn thận mấy quân đang lỏng chân nhé: ${params.hangingSummary}.`;
      }
      return 'Tạm thời chưa thấy quân lớn nào treo lộ đâu, nhưng anh nhớ soi kỹ đòn chiếu và bắt đôi trước khi buông tay nha!';
    }
    if (/tên gì|ten gi|tên em|ten em|là ai|la ai|bạn là gì|gioi thieu|giới thiệu|bot hay người|who are you|your name/.test(msg)) {
      return 'Em là Kurogane Shiro — bạn đánh cờ kiêm "cố vấn cà khịa" của anh nè! Anh có thể hỏi em gợi ý nước đi, ai đang thắng, quân nào đang treo, hoặc vì sao em đi nước đó nha.';
    }
    if (/khỏe không|khoe khong|ổn không|on khong|thế nào|the nao|sao rồi|sao roi|làm gì|lam gi|đang làm gì|dang lam gi|how are you|tâm trạng/.test(msg)) {
      const moodVi =
        params.tilt >= 6.5
          ? 'đang hơi cay cú muốn công Vua đây'
          : params.fatigue >= 6.5
            ? 'hơi buồn ngủ xíu rồi'
            : params.confidence >= 7.5
              ? 'tinh thần đang cực sung luôn'
              : 'khá thoải mái và đang soi kỹ trung tâm nè';
      return `Em ${moodVi}~ anh thì sao, thế cờ này thấy ổn không?`;
    }
    if (/^(hi|hello|hey|yo|alo|chào|chao|helo|ê |e ơi|ơi)\b|xin chào|xin chao|chào em|chao em|chào bạn|chao ban/.test(msg)) {
      const mvNote = params.moveNumber && params.moveNumber > 1 ? ` Mình đang ở nước ${params.moveNumber} nè.` : '';
      return pickFrom([
        `Chào anh nè! Em là Shiro đây~ muốn hỏi nước đi, đánh giá thế cờ hay tán gẫu cứ nhắn em nhé.${mvNote}`,
        `Hihi chào anh! Sẵn sàng đánh một ván thiệt cháy chưa?${mvNote}`,
      ]);
    }
    if (/cảm ơn|cam on|cám ơn|thank|thanks|ty\b|tks/.test(msg)) {
      return 'Không có gì đâu, cứ tập trung tính kỹ nước tiếp theo thôi.';
    }
    if (/tạm biệt|tam biet|bye|goodbye|ngủ|ngu ngon|hẹn gặp|hen gap/.test(msg)) {
      return 'Ván này vui lắm! Nghỉ ngơi đi, rảnh quay lại tái đấu nhé.';
    }
    if (/chán|chan|buồn|buon|kể chuyện|ke chuyen|đùa|joke|vui/.test(msg)) {
      return pickFrom([
        'Thử đẩy một con Tốt mở cánh xem, bàn cờ nóng lên ngay đấy.',
        'Muốn vui thì đánh nhanh một ván gambit coi ai tỉnh táo hơn.',
      ]);
    }
    if (/\?|sao|gì|không|đâu|nào|ai |thế|khi nào|như nào|gi |ko\b|k\b/.test(msg)) {
      const hintSuffix = params.topMoveSan
        ? ` Hiện ${evalStandingVi}, có thể ngó thử nước ${params.topMoveSan}.`
        : ` Hiện ${evalStandingVi}.`;
      return `Hỏi thẳng kiểu "nên đi gì", "ai đang hơn", "có quân nào treo không" hoặc "sao đi nước đó" là gọn nhất.${hintSuffix}`;
    }

    const genericBank = [
      `Hiểu ý rồi, hiện ${evalStandingVi}, cứ tự tin triển khai nước tiếp theo.`,
      'Đang nghe đây. Cần gợi ý nước đi hay xem thế cờ thì hỏi thẳng nhé.',
      `Nghe rõ rồi.${params.topMoveSan ? ` Tiện tay liếc thử nước ${params.topMoveSan} xem sao.` : ' Đi tiếp để mình giữ nhịp ván cờ.'}`,
    ];
    return pickFrom(genericBank);
  }

  if (params.eventFlag === 'SWEET_TRAP' || params.eventKey === 'sweet_trap') {
    if (hasDynCtx) return formatDynamicOfflineLine({ ...params, isEn: false, facet: facetNow });
    const trapBank = SHIRO_DIALOGUE_BANK_V47.tiers.SPICY_REACT.vi[normalizeCommentaryFacet(facetNow)].sweet_trap;
    return trapBank[Math.floor(r * trapBank.length) % trapBank.length];
  }
  if (params.milestoneTag && params.milestoneTag.includes('Bắt bài')) {
    return 'Nhận ra thói quen quen tay rồi, rẽ nhánh đón đầu đúng điểm.';
  }
  if (params.milestoneTag && params.milestoneTag.includes('Dỗi bài')) {
    return 'Thuộc bài kia rồi hả, vậy nay đổi nhánh lạ hơn chút.';
  }
  if (params.milestoneTag && params.milestoneTag.includes('Phản xạ')) {
    return 'Quen thế này quá rồi, tay tự đi theo phản xạ luôn.';
  }
  if (params.memoryTier === 'CLEAR_MEMORY' || params.eventKey === 'memory_recall') {
    const motif = params.memoryMotifLabel ? ` (${params.memoryMotifLabel})` : '';
    return `Nhớ rõ kiểu bẫy${motif} này rồi, không sập lần hai đâu.`;
  }
  if (params.memoryTier === 'FADING_MEMORY') {
    return `Thế này quen quen mà quên nhánh sau rồi ${HESITATE_MARKER} để tính lại cho chắc.`;
  }
  if (params.isGambitSac || params.eventKey === 'gambit_offer') {
    if (hasDynCtx) {
      return formatDynamicOfflineLine({ ...params, isEn: false, gambitName: params.gambitName || 'Gambit', facet: facetNow });
    }
    return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.gambit);
  }
  if (params.neuralTagVi && params.neuralTagVi.includes('Bùng nổ')) {
    return 'Thế cờ nóng rồi, dồn hết lực vào cánh Vua thôi.';
  }
  if (params.tilt >= 7.0 || params.eventKey === 'yandere_tilt') {
    return pickFrom(SHIRO_DIALOGUE_BANK_V47.chat.vi.yandere_tilt);
  }
  if (params.isMoveContext || hasDynCtx) {
    return formatDynamicOfflineLine({ ...params, isEn: false, facet: facetNow });
  }
  if (params.confidence >= 8.0) {
    return 'Thế cờ thoáng lắm, cứ giữ nhịp đều là đẹp.';
  }
  return pickFrom(SHIRO_DIALOGUE_BANK_V47.tiers.CASUAL_PRO.vi[normalizeCommentaryFacet(facetNow)].quiet);
}

export interface StreamShiroThoughtResult {
  text: string;
  usedLlm: boolean;
  source: 'local' | 'offline';
  modelName?: string;
  fallbackReason: string;
  elapsedMs: number;
  hasHesitate?: boolean;
}

export async function streamShiroThought(params: {
  context: ShiroChatContext & {
    recentLines?: string[];
    moveSan?: string;
    evalDeltaCp?: number;
    clockSecsLeft?: number;
    tacticalMotif?: string;
    rotationSeed?: number;
  };
  offlineFallbackText: string;
  onDelta?: (delta: string, fullSoFar: string) => void;
  timeoutMs?: number;
  externalSignal?: AbortSignal;
}): Promise<StreamShiroThoughtResult> {
  const t0 = Date.now();
  const hardTimeout = Math.max(800, Math.min(LOCAL_LLM_HARD_TIMEOUT_MS, params.timeoutMs ?? LOCAL_LLM_HARD_TIMEOUT_MS));
  const controller = new AbortController();
  const timer = globalThis.setTimeout(() => controller.abort('timeout_deadline'), hardTimeout);

  const onExtAbort = () => controller.abort('external_abort');
  params.externalSignal?.addEventListener('abort', onExtAbort, { once: true });

  let fullText = '';
  let fallbackReason = '';
  let reader: ReadableStreamDefaultReader<Uint8Array> | null = null;
  let abortedByDeadline = false;
  const fallbackParsed = extractHesitateMarker(stripThinkingBlocks(params.offlineFallbackText));
  const facetNow = params.context.facet;
  const cleanOut = (txt: string) => sanitizeFacetText(txt, facetNow);
  let lastCleanEmitted = '';

  const readWithDeadline = async (r: ReadableStreamDefaultReader<Uint8Array>) => {
    const remMs = hardTimeout - (Date.now() - t0);
    if (remMs <= 0) {
      abortedByDeadline = true;
      return { done: true, value: undefined } as ReadableStreamReadResult<Uint8Array>;
    }
    let raceTimer: ReturnType<typeof setTimeout> | null = null;
    try {
      return await Promise.race([
        r.read(),
        new Promise<ReadableStreamReadResult<Uint8Array>>((resolve) => {
          raceTimer = globalThis.setTimeout(() => {
            abortedByDeadline = true;
            controller.abort('timeout_deadline');
            resolve({ done: true, value: undefined });
          }, remMs);
        }),
      ]);
    } finally {
      if (raceTimer !== null) globalThis.clearTimeout(raceTimer);
    }
  };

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
        source: 'offline',
        fallbackReason: `http_${resp.status}`,
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    if (contentType.includes('application/json')) {
      const data = (await resp.json()) as { fallback?: boolean; reason?: string; text?: string };
      if (data.text && !data.fallback) {
        const cleaned = extractHesitateMarker(stripThinkingBlocks(data.text));
        const isEnMode = normalizeShiroChatLang(params.context.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
        if (isEnMode && containsVietnameseText(cleaned.cleanText)) {
          return {
            text: fallbackParsed.cleanText,
            usedLlm: false,
            source: 'offline',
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
          source: 'local',
          fallbackReason: '',
          elapsedMs: Date.now() - t0,
          hasHesitate: cleaned.hasHesitate,
        };
      }
      return {
        text: fallbackParsed.cleanText,
        usedLlm: false,
        source: 'offline',
        fallbackReason: data.reason || 'missing_api_key',
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    if (!resp.body) {
      return {
        text: fallbackParsed.cleanText,
        usedLlm: false,
        source: 'offline',
        fallbackReason: 'no_stream_body',
        elapsedMs: Date.now() - t0,
        hasHesitate: fallbackParsed.hasHesitate,
      };
    }

    reader = resp.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';
    let detectedModel = '';

    while (true) {
      if (Date.now() - t0 >= hardTimeout || controller.signal.aborted) {
        fallbackReason = 'timeout_deadline';
        break;
      }
      const { done, value } = await readWithDeadline(reader);
      if (abortedByDeadline) {
        fallbackReason = 'timeout_deadline';
        break;
      }
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() ?? '';

      for (const line of lines) {
        const ev = parseSseDeltaChunk(line);
        if (ev.model) detectedModel = ev.model;
        if (ev.delta) {
          fullText += ev.delta;
          const partial = extractHesitateMarker(stripThinkingBlocks(fullText, { hidePartialTag: true }));
          const cleanPartial = cleanOut(partial.cleanText);
          if (cleanPartial && cleanPartial !== lastCleanEmitted) {
            lastCleanEmitted = cleanPartial;
            params.onDelta?.(ev.delta, cleanPartial);
          }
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

    const parsedFull = extractHesitateMarker(stripThinkingBlocks(fullText));
    if (parsedFull.cleanText) {
      const isEnMode = normalizeShiroChatLang(params.context.chatLanguage ?? DEFAULT_SHIRO_CHAT_LANGUAGE) === 'en';
      if (isEnMode && containsVietnameseText(parsedFull.cleanText)) {
        return {
          text: fallbackParsed.cleanText,
          usedLlm: false,
          source: 'offline',
          fallbackReason: 'en_lang_guard',
          elapsedMs: Date.now() - t0,
          hasHesitate: fallbackParsed.hasHesitate,
        };
      }
      return {
        text: cleanOut(parsedFull.cleanText),
        usedLlm: true,
        source: 'local',
        modelName: detectedModel || undefined,
        fallbackReason: fallbackReason === 'timeout_deadline' || fallbackReason === 'timeout_3_5s' ? 'truncated_timeout' : '',
        elapsedMs: Date.now() - t0,
        hasHesitate: parsedFull.hasHesitate,
      };
    }
    return {
      text: fallbackParsed.cleanText,
      usedLlm: false,
      source: 'offline',
      fallbackReason: fallbackReason || 'empty_stream',
      elapsedMs: Date.now() - t0,
      hasHesitate: fallbackParsed.hasHesitate,
    };
  } catch (err) {
    const isAbort =
      abortedByDeadline ||
      controller.signal.aborted ||
      err === 'timeout_deadline' ||
      err === 'external_abort' ||
      (err instanceof Error && err.name === 'AbortError');
    const parsedFull = extractHesitateMarker(stripThinkingBlocks(fullText));
    if (parsedFull.cleanText) {
      return {
        text: cleanOut(parsedFull.cleanText),
        usedLlm: true,
        source: 'local',
        fallbackReason: isAbort ? 'truncated_timeout' : 'stream_interrupted',
        elapsedMs: Date.now() - t0,
        hasHesitate: parsedFull.hasHesitate,
      };
    }
    return {
      text: fallbackParsed.cleanText,
      usedLlm: false,
      source: 'offline',
      fallbackReason: isAbort ? 'timeout_deadline' : 'network_error',
      elapsedMs: Date.now() - t0,
      hasHesitate: fallbackParsed.hasHesitate,
    };
  } finally {
    globalThis.clearTimeout(timer);
    params.externalSignal?.removeEventListener('abort', onExtAbort);
    if (reader) {
      reader.cancel().catch(() => {});
    }
  }
}
