import 'dotenv/config';
import express, { type Request, type Response } from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const NVIDIA_NIM_ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions';
const DEFAULT_NIM_MODELS = [
  'nvidia/nemotron-3.5-lightning-30b-a3b',
  'nvidia/nemotron-3.5-bolt-e4b',
  'nvidia/nemotron-3.5-super-vl-120b-a12b',
] as const;
const SHIRO_MODEL = DEFAULT_NIM_MODELS[0];
const LOCAL_LLM_DEFAULT_URL = 'http://127.0.0.1:11434';
const DEFAULT_LOCAL_MODEL = 'qwen3.5:4b';
const LOCAL_PROBE_TIMEOUT_MS = 1500;
const LOCAL_LLM_TTFT_TIMEOUT_MS = 5500;
const LOCAL_LLM_HARD_TIMEOUT_MS = 6000;
const RECENT_LINES_RING_MAX = 20;
const LOCAL_LLM_KEEP_ALIVE = '30m';
const LOCAL_LLM_NUM_CTX = 2048;
const LOCAL_TOKEN_CEILING = 560;
const CLOUD_TOKEN_CEILING = 220;
const MODEL_COOLDOWN_MS = 180_000;
const TTFT_TIMEOUT_MS = 2200;
const FAILOVER_HTTP_STATUSES = new Set([202, 429, 500, 502, 503, 504]);
const HARD_TIMEOUT_MS = 3500;
const ASYNC_TALK_TIMEOUT_MS = 4500;
const MAX_TOKENS = 75;
const TEMPERATURE = 0.78;
const TOP_P = 0.9;
const FREQUENCY_PENALTY = 0.35;
const PRESENCE_PENALTY = 0.15;

type LlmProviderMode = 'local' | 'offline';

function normalizeLlmProvider(v: unknown): LlmProviderMode {
  const s = typeof v === 'string' ? v.trim().toLowerCase() : '';
  if (s === 'offline' || s === 'off' || s === 'none' || s === 'nim_cloud' || s === 'cloud' || s === 'nim') {
    return 'offline';
  }
  return 'local';
}

function isLmStudioUrl(url: string): boolean {
  const low = url.toLowerCase();
  return low.includes(':1234') || low.endsWith('/v1');
}

function validateLocalLlmUrl(raw: unknown): { ok: true; url: string } | { ok: false; reason: string } {
  const text = String(raw || LOCAL_LLM_DEFAULT_URL).trim().replace(/\/+$/, '');
  let parsed: URL;
  try {
    parsed = new URL(text);
  } catch {
    return { ok: false, reason: 'invalid_local_url' };
  }
  if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') {
    return { ok: false, reason: 'invalid_local_url' };
  }
  if (parsed.username || parsed.password) {
    return { ok: false, reason: 'invalid_local_url' };
  }
  const host = parsed.hostname.toLowerCase().replace(/^\[|\]$/g, '');
  const allowedHosts = new Set(['127.0.0.1', 'localhost', '::1']);
  const envBase = (process.env.SHIRO_LOCAL_LLM_URL || '').trim();
  if (envBase) {
    try {
      const envHost = new URL(envBase).hostname.toLowerCase().replace(/^\[|\]$/g, '');
      if (envHost) allowedHosts.add(envHost);
    } catch {
      // Ignore malformed env URL
    }
  }
  if (!allowedHosts.has(host)) {
    return { ok: false, reason: 'invalid_local_url' };
  }
  return { ok: true, url: text };
}

function pickLightweightLocalModel(names: string[], preferred: string): string {
  if (names.length === 0) return '';
  const chatModels = names.filter((m) => !/embed|bge-|e5-|nomic-|mxbai-|whisper|tts/i.test(m));
  const pool = chatModels.length > 0 ? chatModels : names;
  const prefLow = preferred.toLowerCase();
  const exact = pool.find((m) => m.toLowerCase() === prefLow || m.toLowerCase().startsWith(prefLow));
  if (exact) return exact;
  const familyHints = ['qwen3', 'qwen2.5', 'qwen', 'llama3', 'gemma', 'mistral', 'phi', 'deepseek'];
  for (const fam of familyHints) {
    const found = pool.find((m) => m.toLowerCase().includes(fam));
    if (found) return found;
  }
  const hints = ['3b', '4b', 'e4b', '2b', '1.5b', '1b', 'mini', '7b', '8b'];
  for (const h of hints) {
    const found = pool.find((m) => m.toLowerCase().includes(h));
    if (found) return found;
  }
  return pool[0];
}

async function probeLocalLlm(
  baseUrl = LOCAL_LLM_DEFAULT_URL,
  preferredModel = DEFAULT_LOCAL_MODEL,
  timeoutMs = LOCAL_PROBE_TIMEOUT_MS
): Promise<{
  ok: boolean;
  engine: 'ollama' | 'lmstudio';
  model: string;
  latencyMs: number;
  reason: string;
}> {
  const validated = validateLocalLlmUrl(baseUrl);
  if (!validated.ok) {
    return { ok: false, engine: 'ollama', model: '', latencyMs: 0, reason: validated.reason };
  }
  const cleanUrl = validated.url;
  const isLm = isLmStudioUrl(cleanUrl);
  const probeUrl = isLm
    ? cleanUrl.endsWith('/v1')
      ? `${cleanUrl}/models`
      : `${cleanUrl}/v1/models`
    : `${cleanUrl}/api/tags`;
  const t0 = Date.now();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort('probe_timeout'), Math.max(50, Math.min(2000, timeoutMs)));
  try {
    const r = await fetch(probeUrl, { method: 'GET', signal: ctrl.signal, headers: { Accept: 'application/json' } });
    if (!r.ok) {
      return { ok: false, engine: isLm ? 'lmstudio' : 'ollama', model: '', latencyMs: Date.now() - t0, reason: `http_${r.status}` };
    }
    const data = (await r.json()) as { models?: Array<{ name?: string }>; data?: Array<{ id?: string }> };
    const names = isLm
      ? (Array.isArray(data?.data) ? data.data.map((x) => String(x?.id || '')).filter(Boolean) : [])
      : (Array.isArray(data?.models) ? data.models.map((x) => String(x?.name || '')).filter(Boolean) : []);
    const chosen = pickLightweightLocalModel(names, preferredModel);
    return {
      ok: Boolean(chosen),
      engine: isLm ? 'lmstudio' : 'ollama',
      model: chosen,
      latencyMs: Date.now() - t0,
      reason: chosen ? '' : 'no_models_pulled',
    };
  } catch {
    return { ok: false, engine: isLm ? 'lmstudio' : 'ollama', model: '', latencyMs: Date.now() - t0, reason: 'unreachable' };
  } finally {
    clearTimeout(timer);
  }
}

function trimMessagesToTokenCeiling(
  msgList: Array<{ role: string; content: string }>,
  ceiling: number
): void {
  const estTokens = () =>
    Math.ceil(msgList.reduce((sum, m) => sum + m.content.length + 12, 0) / 3.2);
  while (msgList.length > 2 && estTokens() >= ceiling) {
    msgList.splice(1, 1);
  }
  if (msgList.length > 0 && estTokens() >= ceiling) {
    const last = msgList[msgList.length - 1];
    last.content = last.content.replace(/\s*\[RECENT_LINES_DO_NOT_REPEAT\]:.*$/, '').trim();
  }
  if (msgList.length > 0 && estTokens() >= ceiling) {
    const sysLen = msgList.length > 1 ? msgList[0].content.length : 0;
    const last = msgList[msgList.length - 1];
    const maxU = Math.max(60, Math.floor((ceiling - 1) * 3.2) - sysLen - 30);
    last.content = last.content.slice(0, maxU).trim();
  }
}

function readConfigNimModelOverride(): string {
  try {
    const cfgPath = path.resolve(__dirname, 'chess_overlay_config.json');
    if (!fs.existsSync(cfgPath)) return '';
    const parsed = JSON.parse(fs.readFileSync(cfgPath, 'utf8')) as { shiro_nim_model?: unknown };
    return typeof parsed?.shiro_nim_model === 'string' ? parsed.shiro_nim_model.trim() : '';
  } catch {
    return '';
  }
}

function resolveNimModels(): string[] {
  const out: string[] = [];
  const envOverride = (process.env.NVIDIA_NIM_MODEL || '').trim();
  const cfgOverride = envOverride ? '' : readConfigNimModelOverride();
  const override = envOverride || cfgOverride;
  if (override) out.push(override);
  for (const m of DEFAULT_NIM_MODELS) {
    if (!out.includes(m)) out.push(m);
  }
  return out;
}

class ServerNimCircuitBreaker {
  private readonly cooldownMs: number;
  private cooldownUntil = new Map<string, number>();
  private lastActiveModel: string = SHIRO_MODEL;

  constructor(cooldownMs: number = MODEL_COOLDOWN_MS) {
    this.cooldownMs = cooldownMs;
  }

  private prune(now: number): void {
    for (const [m, until] of this.cooldownUntil.entries()) {
      if (now >= until) this.cooldownUntil.delete(m);
    }
  }

  markFailed(model: string, now: number = Date.now()): void {
    this.cooldownUntil.set(model, now + this.cooldownMs);
  }

  markSuccess(model: string): void {
    this.cooldownUntil.delete(model);
    this.lastActiveModel = model;
  }

  getCandidates(models: string[], now: number = Date.now()): string[] {
    this.prune(now);
    return models.filter((m) => !this.cooldownUntil.has(m));
  }

  snapshot(models: string[], now: number = Date.now()): {
    active_model: string;
    last_active_model: string;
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
      active_model: healthy[0] ?? models[0] ?? SHIRO_MODEL,
      last_active_model: this.lastActiveModel,
      models,
      cooldowns,
    };
  }
}

const SHIRO_SYSTEM_PROMPT =
  "Bạn là Kurogane Shiro, streamer cờ vua Anime dễ thương nhưng đánh Gambit cực gắt. " +
  "Xưng 'em', gọi 'anh'. Đã CHỐT CỨNG nước đi (không đổi nước, không đọc mã tọa độ robot). " +
  "Nếu có [SỰ THẬT BÀN CỜ], CHỈ nói đúng sự thật đó và nhắc ít nhất 1 chi tiết cụ thể (quân/ô/ăn/chiếu/kế hoạch); " +
  "không bịa chiếu/ăn/ghim/bắt đôi nếu ghi 'không'. " +
  "[KÝ ỨC MỜ NHẠT]: lẩm bẩm nhớ mang máng + chèn [HESITATE]. " +
  "SWEET_TRAP: hào hứng bắt thóp khi anh đi nước tự nhiên mà sụp thế. " +
  "Giọng STREAMER tự lẩm bẩm 1-2 câu ngắn (20-38 từ tiếng Việt). " +
  "Có thể gắn tối đa 1-2 tag cảm xúc [shake]...[/shake], [wave]...[/wave], [glitch]...[/glitch], [pause]. " +
  "[CHỐNG LẶP]: Đổi cấu trúc mở câu; cấm lặp 'Hmph', 'Oh?', 'Predictable', 'hihi~', 'nha ♡', 'anh ơi' và tránh ý trong [RECENT_LINES_DO_NOT_REPEAT]. " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI. CHỈ xuất văn bản thuần, KHÔNG dùng JSON/markdown/<think>.";

const STYLE_ANGLE_SEEDS = [
  "Nói tỉnh bơ kiểu deadpan hơi phũ nhẹ, KHÔNG dùng 'hihi' hay tim.",
  "Lẩm bẩm tự nhủ như đang soi thế cờ một mình trên stream.",
  "Dùng 1 hình ảnh ví von đời thường hài hước (đồ ăn, kẹt xe, bẫy chuột, thi cử...).",
  "Giọng tsundere hơi dỗi nhưng vẫn quan tâm ngầm, câu ngắn gọn.",
  "Thì thầm kiểu kẻ săn mồi phát hiện điểm yếu, sắc bén và lạnh hơn bình thường.",
  "Kể chuyện kiểu đang quay mặt sang nói với khung chat livestream.",
  "Tự cà khịa bản thân nhẹ nhàng (hơi liều, hơi lag, hơi tham công).",
  "Nghiêm túc như bình luận viên cờ vua 2 giây rồi bẻ lái tinh nghịch.",
  "Ngắn gọn sắc lẹm 1 câu duy nhất (10-18 từ), tạo cảm giác cao thủ lạnh lùng.",
  "Phong thái quý tộc 'Shiro von Muzio' — kiêu kỳ, lịch sự mà cực gắt.",
];
let _angleBag: string[] = [];
function drawAngleSeed(): string {
  if (_angleBag.length === 0) {
    _angleBag = [...STYLE_ANGLE_SEEDS];
    for (let i = _angleBag.length - 1; i > 0; i--) {
      const j = Math.floor(Math.random() * (i + 1));
      [_angleBag[i], _angleBag[j]] = [_angleBag[j], _angleBag[i]];
    }
  }
  return _angleBag.pop() || STYLE_ANGLE_SEEDS[0];
}

const SHIRO_SYSTEM_PROMPT_EN =
  "Kurogane Shiro, English Chess VTuber (cute, sharp). " +
  "100% English (even to Vietnamese). Move locked, no UCI. " +
  "Slang: juicer, hanging, hope chess, tempo, dead lost. " +
  "Ban 'Great move!' & Hmph/Oh?/Predictable. " +
  "[FACT]=truth(cite 1+); [IF-PLAN]=hypothetical. " +
  "Optional 1 tag: [shake], [wave], [glitch], [pause]. " +
  "1-2 lines(<30w), plain text, no JSON/<think>.";

function normalizeChatLang(v: unknown): 'en' | 'vi' {
  const s = typeof v === 'string' ? v.trim().toLowerCase() : '';
  return s === 'vi' || s === 'vn' || s === 'vietnamese' ? 'vi' : 'en';
}

function clampNum(v: unknown, lo: number, hi: number, fallback: number): number {
  const n = Number(v);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(lo, Math.min(hi, n));
}

function cleanText(v: unknown, maxLen: number): string {
  if (typeof v !== 'string') return '';
  return v.replace(/[\r\n\t]+/g, ' ').trim().slice(0, maxLen);
}

function sanitizeErrorSnippet(raw: string, apiKey = ''): string {
  let txt = String(raw || '').replace(/\s+/g, ' ').trim();
  if (apiKey) txt = txt.replaceAll(apiKey, '[REDACTED]');
  txt = txt.replace(/nvapi-[A-Za-z0-9_\-]+/g, '[REDACTED]');
  txt = txt.replace(/lip_[A-Za-z0-9_\-]+/g, '[REDACTED]');
  txt = txt.replace(/AIza[A-Za-z0-9_\-]+/g, '[REDACTED]');
  txt = txt.replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]');
  return txt.slice(0, 180);
}

function shouldDropReasoningEffort(status: number, bodySnippet: string): boolean {
  if (status !== 400 && status !== 422) return false;
  const low = bodySnippet.toLowerCase();
  if (!low) return false;
  return (
    low.includes('reasoning_effort') ||
    low.includes('extra inputs are not permitted') ||
    low.includes('unknown field') ||
    low.includes('unexpected keyword') ||
    low.includes('unrecognized') ||
    low.includes('not supported')
  );
}

function stripThinkingBlocks(rawText: string, hidePartialTail = false): string {
  let s = String(rawText || '');
  if (!s) return '';
  s = s.replace(/<think\b[^>]*>[\s\S]*?<\/think\s*>/gi, '');
  s = s.replace(/<think\b[^>]*>[\s\S]*$/gi, '');
  if (hidePartialTail) {
    s = s.replace(/<(?:t(?:h(?:i(?:n(?:k)?)?)?)?)?$/i, '');
  }
  return s.replace(/\s{2,}/g, ' ');
}

class ThinkTagStreamFilter {
  private raw = '';
  private emittedLen = 0;

  push(delta: string): string {
    this.raw += delta;
    const cleaned = stripThinkingBlocks(this.raw, true);
    if (cleaned.length <= this.emittedLen) return '';
    const fresh = cleaned.slice(this.emittedLen);
    this.emittedLen = cleaned.length;
    return fresh;
  }

  flush(): string {
    const cleaned = stripThinkingBlocks(this.raw, false);
    if (cleaned.length <= this.emittedLen) return '';
    const fresh = cleaned.slice(this.emittedLen);
    this.emittedLen = cleaned.length;
    return fresh;
  }
}

function extractRecentAssistantLines(
  recentHistory: Array<{ role: 'user' | 'assistant'; content: string }>,
  maxItems = 4,
  maxChars = 44
): string[] {
  const out: string[] = [];
  for (let i = recentHistory.length - 1; i >= 0; i--) {
    const item = recentHistory[i];
    if (item.role !== 'assistant') continue;
    const txt = item.content.replace(/\s+/g, ' ').trim().slice(0, maxChars);
    if (txt && !out.includes(txt)) {
      out.push(txt);
    }
    if (out.length >= maxItems) break;
  }
  return out;
}

function extractSseDelta(rawLine: string): { delta: string | null; done: boolean } {
  const line = rawLine.trim();
  if (!line || !line.startsWith('data:')) return { delta: null, done: false };
  const payload = line.slice(5).trim();
  if (payload === '[DONE]') return { delta: null, done: true };
  try {
    const parsed = JSON.parse(payload) as {
      choices?: Array<{ delta?: { content?: unknown }; message?: { content?: unknown } }>;
    };
    const c0 = parsed?.choices?.[0];
    const deltaContent = c0?.delta?.content;
    if (typeof deltaContent === 'string' && deltaContent.length > 0) {
      return { delta: deltaContent, done: false };
    }
    const msgContent = c0?.message?.content;
    if (typeof msgContent === 'string' && msgContent.length > 0) {
      return { delta: msgContent, done: false };
    }
  } catch {
    // Ignore malformed SSE chunks
  }
  return { delta: null, done: false };
}

function buildShiroPrompt(
  body: Record<string, unknown>,
  lang: 'en' | 'vi',
  recentHistory: Array<{ role: 'user' | 'assistant'; content: string }>,
  recentLinesRing: string[] = []
): string {
  const moodLabel = cleanText(body.moodLabel, 64) || (lang === 'en' ? 'Sweet Predator' : 'Ngọt ngào rình mồi');
  const tilt = clampNum(body.tilt, 0, 10, 0);
  const confidence = clampNum(body.confidence, 0, 10, 5);
  const fatigue = clampNum(body.fatigue, 0, 10, 0);
  const evalText = cleanText(body.evalText, 24);
  const eventFlag = cleanText(body.eventFlag, 24);
  const maiaTrapProb = clampNum(body.maiaTrapProb, 0, 1, 0);
  const evalDrop = clampNum(body.evalDrop, 0, 30, 0);
  const memoryTier = cleanText(body.memoryTier, 24);
  const memoryRetention = clampNum(body.memoryRetention, 0, 1, 0);
  const memoryMotifLabel = cleanText(body.memoryMotifLabel, 48);
  const milestoneTag = cleanText(body.milestoneTag, 96);
  const neuralTag = cleanText(body.neuralTagEn || body.neuralTagVi, 48);
  const kingZoneSummary = cleanText(body.kingZoneSummary, 100);
  const boardFact = cleanText(body.boardFact, 120);
  const eventDesc = cleanText(body.eventDesc, 160);
  const decidedMoveDesc = cleanText(body.decidedMoveDesc, 160);
  const userMessage = cleanText(body.userMessage, 240);
  const facet = cleanText(body.facet, 24).toUpperCase() || 'TRICKSTER';
  const planStatus = cleanText(body.planStatus, 24).toUpperCase();
  const playerTriggerTag = cleanText(body.playerTriggerTag, 24);
  const ifLine = cleanText(body.ifLine, 96);
  const bondMemoryLine = cleanText(body.bondMemoryLine, 115);
  const idleChatter = Boolean(body.idleChatter);
  const arrowTag = cleanText(body.arrowTag, 64);
  const moveSan = cleanText(body.moveSan, 24);
  const tacticalMotif = cleanText(body.tacticalMotif, 48);
  const clockSecsLeft = body.clockSecsLeft !== undefined ? clampNum(body.clockSecsLeft, 0, 7200, -1) : -1;
  const evalDeltaCp = body.evalDeltaCp !== undefined ? clampNum(body.evalDeltaCp, -3000, 3000, 0) : 0;
  const incomingRecent = Array.isArray(body.recentLines)
    ? body.recentLines.map((x) => cleanText(x, 64)).filter(Boolean)
    : [];
  const histLines = extractRecentAssistantLines(recentHistory, RECENT_LINES_RING_MAX, 64);
  const recentSet: string[] = [];
  for (const ln of [...incomingRecent, ...recentLinesRing, ...histLines]) {
    if (ln && !recentSet.includes(ln)) recentSet.push(ln);
    if (recentSet.length >= RECENT_LINES_RING_MAX) break;
  }
  const recentAssistantLines = recentSet;

  if (lang === 'en') {
    const parts = [`F:${facet}(t${tilt.toFixed(0)},c${confidence.toFixed(0)},f${fatigue.toFixed(0)})`];
    if (facet === 'COLD_PRODIGY') parts.push('NO emoji/~');
    if (moveSan) parts.push(`SAN:${moveSan}`);
    if (evalText) parts.push(`E:${evalText}`);
    if (Math.abs(evalDeltaCp) >= 35) parts.push(`dE:${evalDeltaCp >= 0 ? '+' : ''}${Math.round(evalDeltaCp)}cp`);
    if (clockSecsLeft >= 0) parts.push(`CLK:${Math.round(clockSecsLeft)}s`);
    if (tacticalMotif) parts.push(`MOTIF:${tacticalMotif}`);
    if (planStatus && planStatus !== 'NONE') parts.push(`P:${planStatus}`);
    if (playerTriggerTag) parts.push(`TRG:${playerTriggerTag}`);
    if (idleChatter) {
      parts.push('[IDLE_CHATTER]: Opponent slow or quiet board. Make casual off-topic Vtuber banter fitting facet (tea, sleepy, humming, tapping desk, teasing frozen mouse, or cold remark).');
    }
    if (arrowTag) {
      parts.push(`${arrowTag} (Just sketched this arrow on board — point at it casually or tease!)`);
    }
    if (eventFlag === 'SWEET_TRAP') {
      const pct = Math.round(maiaTrapProb * 100);
      parts.push(`SWEET_TRAP(${pct}%,-${evalDrop.toFixed(1)})`);
    }
    if (memoryTier === 'CLEAR_MEMORY') {
      const pct = Math.round(memoryRetention * 100);
      parts.push(`MEM_CLEAR(${pct}%)`);
    } else if (memoryTier === 'FADING_MEMORY') {
      const pct = Math.round(memoryRetention * 100);
      parts.push(`MEM_FADE(${pct}%)+[HESITATE]`);
    }
    if (boardFact) parts.push(`[FACT]:${boardFact.slice(0, 72)}`);
    if (ifLine) {
      parts.push(`[IF-PLAN]:${ifLine}`);
    } else if (decidedMoveDesc) {
      parts.push(`Mv:${decidedMoveDesc.slice(0, 52)}`);
    }
    if (userMessage) parts.push(`U:"${userMessage.slice(0, 140)}"`);
    if (bondMemoryLine) parts.push(bondMemoryLine);
    if (recentAssistantLines.length > 0) {
      parts.push(`[RECENT_LINES_DO_NOT_REPEAT]:${recentAssistantLines.map((ln) => `"${ln}"`).join('|')}`);
    }
    return parts.join(' ');
  }

  const parts = [
    `Mặt nạ: ${facet}. Tâm trạng hiện tại: ${moodLabel} (cay cú ${tilt.toFixed(1)}/10, tự tin ${confidence.toFixed(1)}/10, mệt ${fatigue.toFixed(1)}/10).`,
  ];
  if (evalText) parts.push(`Thế cờ: ${evalText}.`);
  if (playerTriggerTag) parts.push(`Sự kiện nước đi: ${playerTriggerTag}.`);
  if (eventFlag === 'SWEET_TRAP') {
    const pct = Math.round(maiaTrapProb * 100);
    parts.push(
      `[SỰ KIỆN SWEET_TRAP]: Anh vừa đi nước trông rất tự nhiên (Maia3 ${pct}%) nhưng tụt mạnh -${evalDrop.toFixed(1)} điểm! Hãy hào hứng kiểu streamer bắt thóp tâm lý.`
    );
  }
  if (memoryTier === 'CLEAR_MEMORY') {
    const pct = Math.round(memoryRetention * 100);
    const motif = memoryMotifLabel ? ` (${memoryMotifLabel})` : '';
    parts.push(`[KÝ ỨC RÕ RÀNG ${pct}%]: Nhớ rất rõ bẫy cũ này${motif}, tự tin khoe trí nhớ và né bẫy.`);
  } else if (memoryTier === 'FADING_MEMORY') {
    const pct = Math.round(memoryRetention * 100);
    const motif = memoryMotifLabel ? ` (${memoryMotifLabel})` : '';
    parts.push(
      `[KÝ ỨC MỜ NHẠT ${pct}%]: Nhớ mang máng từng bị đau ở đây${motif} nhưng quên chi tiết, bối rối kiểu "Ủa thế này quen quen mà quên mất nhánh sau rồi..." kèm [HESITATE].`
    );
  }
  if (milestoneTag) parts.push(milestoneTag);
  if (neuralTag) parts.push(neuralTag);
  if (kingZoneSummary) parts.push(`Vùng Vua CHREST: ${kingZoneSummary}.`);
  if (eventDesc) parts.push(`Sự kiện: ${eventDesc}.`);
  if (boardFact) {
    parts.push(
      `[SỰ THẬT BÀN CỜ]: ${boardFact}. (CHỈ bình luận theo sự thật này, nhắc >=1 chi tiết cụ thể).`
    );
  }
  if (ifLine) parts.push(`[IF-PLAN]: ${ifLine}`);
  if (decidedMoveDesc) {
    parts.push(`Nước em đã chốt cứng sắp đi: ${decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
  }
  if (userMessage) {
    parts.push(`Anh vừa nhắn: "${userMessage}"`);
  }
  if (idleChatter) {
    parts.push(
      '[IDLE_CHATTER]: Đối thủ nghĩ lâu hoặc bàn cờ bình lặng. Hãy nói nhảm/tán gẫu đời thường đúng mặt nạ (buồn ngủ/trà đêm, hát nghêu ngao, gõ ngón tay lên bàn mất kiên nhẫn, hoặc triết lý lạnh) kèm 1 tag [wave]/[shake]/[glitch]/[pause] nếu hợp.'
    );
  }
  if (arrowTag) {
    parts.push(`${arrowTag} (Em vừa dùng chuột vẽ mũi tên ý đồ này trên bàn cờ — có thể chỉ tay bình luận hoặc trêu anh!).`);
  }
  if (bondMemoryLine) {
    parts.push(bondMemoryLine);
  }
  parts.push(`[GÓC ĐỘ LƯỢT NÀY]: ${drawAngleSeed()}`);
  if (recentAssistantLines.length > 0) {
    parts.push(`[RECENT_LINES_DO_NOT_REPEAT]: ${recentAssistantLines.map((ln) => `"${ln}"`).join('|')}`);
  }
  parts.push('Nói 1-2 câu thuần văn bản kiểu streamer tự nhiên, không JSON, hạn chế hỏi lại, tối đa 25-40 từ tiếng Việt.');
  return parts.join(' ');
}

function extractRecentHistory(raw: unknown): Array<{ role: 'user' | 'assistant'; content: string }> {
  if (!Array.isArray(raw)) return [];
  const out: Array<{ role: 'user' | 'assistant'; content: string }> = [];
  for (const item of raw.slice(-6)) {
    if (!item || typeof item !== 'object') continue;
    const obj = item as { role?: unknown; content?: unknown };
    const role = obj.role === 'user' || obj.role === 'assistant' ? obj.role : null;
    const content = cleanText(obj.content, 180);
    if (role && content) out.push({ role, content });
  }
  return out;
}

async function createServer() {
  const app = express();
  app.disable('x-powered-by');
  app.use((_req: Request, res: Response, next) => {
    res.setHeader('X-Content-Type-Options', 'nosniff');
    res.setHeader('Referrer-Policy', 'no-referrer');
    next();
  });
  app.use(express.json({ limit: '32kb' }));
  app.use((err: unknown, _req: Request, res: Response, next: express.NextFunction) => {
    if (err instanceof SyntaxError || (typeof err === 'object' && err !== null && 'type' in err && (err as { type?: string }).type === 'entity.parse.failed')) {
      res.status(400).json({ error: 'invalid_json' });
      return;
    }
    if (typeof err === 'object' && err !== null && 'type' in err && (err as { type?: string }).type === 'entity.too.large') {
      res.status(413).json({ error: 'payload_too_large' });
      return;
    }
    next(err);
  });

  // Lightweight sliding window guard + rolling anti-repeat ring buffer (18 lines)
  const hitTimestamps: number[] = [];
  const MAX_REQS_PER_MIN = 36;
  const circuitBreaker = new ServerNimCircuitBreaker(MODEL_COOLDOWN_MS);
  const recentLinesRing: string[] = [];
  const recordRecentLine = (line: string) => {
    const clean = line.replace(/\s+/g, ' ').trim().slice(0, 64);
    if (!clean) return;
    const idx = recentLinesRing.indexOf(clean);
    if (idx >= 0) recentLinesRing.splice(idx, 1);
    recentLinesRing.unshift(clean);
    if (recentLinesRing.length > RECENT_LINES_RING_MAX) recentLinesRing.length = RECENT_LINES_RING_MAX;
  };
  const FEW_SHOT_ROTATE_EN = [
    'Opening uncastled center -> "Delaying castling makes the center spicy."',
    'Equal queen trade -> "Trading queens keeps this way simpler."',
    'Opponent quiet defense -> "Hold on, clean find. Missed that idea."',
    'Repeated side-pawn grab -> "Same side pawn habit as last game?"',
    'Rook sac on f7 -> "Straight into f7! No hesitation!"',
    'Hung queen blunder -> "Wait a second—free queen? Appreciate it!"',
  ];
  const FEW_SHOT_ROTATE_VI = [
    'Chưa nhập thành đẩy Tốt -> "Đẩy Tốt sớm thế thì trung tâm căng lắm."',
    'Đổi Hậu trung cuộc -> "Đổi Hậu bớt cho nhẹ đầu, cờ cù nhầy quá."',
    'Đối thủ phòng thủ kín -> "Ơ khoan, nước này kín đấy."',
    'Lặp lại lỗi tham Tốt -> "Lại tham ăn con Tốt đó nữa rồi."',
    'Thí Xe công Vua -> "Đóng thẳng Xe vào luôn, không nghĩ nữa!"',
    'Bỏ không con Hậu -> "Ơ kìa, bỏ không con Hậu thật luôn à?"',
  ];
  let fewShotCursor = 0;
  const pickRotatedFewShotBlock = (lang: 'en' | 'vi'): string => {
    const src = lang === 'en' ? FEW_SHOT_ROTATE_EN : FEW_SHOT_ROTATE_VI;
    const picked: string[] = [];
    for (let i = 0; i < 3; i++) {
      picked.push(src[(fewShotCursor + i) % src.length]);
    }
    fewShotCursor = (fewShotCursor + 2) % src.length;
    return lang === 'en' ? `\nEXAMPLES (vary phrasing):\n- ${picked.join('\n- ')}` : `\nVÍ DỤ XOAY VÒNG (không chép lại):\n- ${picked.join('\n- ')}`;
  };

  app.get('/api/shiro-status', async (_req: Request, res: Response) => {
    const localUrl = (process.env.SHIRO_LOCAL_LLM_URL || LOCAL_LLM_DEFAULT_URL).trim();
    const localModel = (process.env.SHIRO_LOCAL_LLM_MODEL || DEFAULT_LOCAL_MODEL).trim();
    const localProbe = await probeLocalLlm(localUrl, localModel, LOCAL_PROBE_TIMEOUT_MS);
    res.json({
      configured: localProbe.ok,
      localReady: localProbe.ok,
      localLatencyMs: localProbe.latencyMs,
      localEngine: localProbe.engine,
      localUrl,
      localModel: localProbe.model || localModel,
      timeoutMs: HARD_TIMEOUT_MS,
      ttftTimeoutMs: TTFT_TIMEOUT_MS,
      localTtftTimeoutMs: LOCAL_LLM_TTFT_TIMEOUT_MS,
      localHardTimeoutMs: LOCAL_LLM_HARD_TIMEOUT_MS,
    });
  });

  app.post('/api/shiro-ping', async (req: Request, res: Response) => {
    const body = (req.body && typeof req.body === 'object' ? req.body : {}) as Record<string, unknown>;
    const provider = normalizeLlmProvider(body.llmProvider);
    const localUrl = cleanText(body.localLlmUrl, 160) || process.env.SHIRO_LOCAL_LLM_URL || LOCAL_LLM_DEFAULT_URL;
    const localModel = process.env.SHIRO_LOCAL_LLM_MODEL || DEFAULT_LOCAL_MODEL;

    if (provider === 'offline') {
      res.json({
        ok: true,
        activeRoute: 'offline',
        localReady: false,
        latencyMs: 0,
        localEngine: 'ollama',
      });
      return;
    }

    const validated = validateLocalLlmUrl(localUrl);
    if (!validated.ok) {
      res.status(400).json({
        ok: false,
        activeRoute: 'offline',
        localReady: false,
        latencyMs: 0,
        localEngine: 'ollama',
        reason: validated.reason,
      });
      return;
    }
    const localProbe = await probeLocalLlm(validated.url, localModel, LOCAL_PROBE_TIMEOUT_MS);
    res.json({
      ok: localProbe.ok,
      activeRoute: localProbe.ok ? 'local' : 'offline',
      localReady: localProbe.ok,
      latencyMs: localProbe.latencyMs,
      localEngine: localProbe.engine,
    });
  });

  app.post('/api/shiro-chat', async (req: Request, res: Response) => {
    const bodyEarly = (req.body && typeof req.body === 'object' ? req.body : {}) as Record<string, unknown>;
    const provider = normalizeLlmProvider(bodyEarly.llmProvider || process.env.SHIRO_LLM_PROVIDER);
    if (provider === 'offline') {
      res.status(200).json({ fallback: true, reason: 'provider_offline' });
      return;
    }

    const localUrl = cleanText(bodyEarly.localLlmUrl, 160) || process.env.SHIRO_LOCAL_LLM_URL || LOCAL_LLM_DEFAULT_URL;
    const localModel = process.env.SHIRO_LOCAL_LLM_MODEL || DEFAULT_LOCAL_MODEL;
    const validatedLocal = validateLocalLlmUrl(localUrl);
    if (!validatedLocal.ok) {
      res.status(400).json({ fallback: true, reason: validatedLocal.reason });
      return;
    }
    const probe = await probeLocalLlm(validatedLocal.url, localModel, LOCAL_PROBE_TIMEOUT_MS);
    if (!probe.ok || !probe.model) {
      res.status(200).json({ fallback: true, reason: probe.reason || 'local_unreachable' });
      return;
    }

    const chatLangLoc = normalizeChatLang(bodyEarly.chatLanguage);
    const recentHistLoc = extractRecentHistory(bodyEarly.recentHistory);
    const promptLoc = buildShiroPrompt(bodyEarly, chatLangLoc, recentHistLoc, recentLinesRing);
    const sysBaseLoc = chatLangLoc === 'en' ? SHIRO_SYSTEM_PROMPT_EN : SHIRO_SYSTEM_PROMPT;
    const sysLoc = `${sysBaseLoc}${pickRotatedFewShotBlock(chatLangLoc)}`;
    const msgLoc: Array<{ role: string; content: string }> = [
      { role: 'system', content: sysLoc },
      ...recentHistLoc,
      { role: 'user', content: promptLoc },
    ];
    trimMessagesToTokenCeiling(msgLoc, LOCAL_TOKEN_CEILING);
    const cleanLocalBase = validatedLocal.url;
    const isLm = isLmStudioUrl(cleanLocalBase);
    const chatEndpoint = isLm
      ? cleanLocalBase.endsWith('/v1')
        ? `${cleanLocalBase}/chat/completions`
        : `${cleanLocalBase}/v1/chat/completions`
      : `${cleanLocalBase}/api/chat`;
    const localReqBody = isLm
      ? {
          model: probe.model,
          messages: msgLoc,
          max_tokens: MAX_TOKENS,
          temperature: 0.88,
          frequency_penalty: 0.45,
          presence_penalty: 0.45,
          stream: true,
          chat_template_kwargs: { enable_thinking: false },
        }
      : {
          model: probe.model,
          messages: msgLoc,
          stream: true,
          think: false,
          keep_alive: LOCAL_LLM_KEEP_ALIVE,
          options: {
            num_ctx: LOCAL_LLM_NUM_CTX,
            num_predict: Math.max(180, MAX_TOKENS),
            temperature: 0.90,
            top_p: TOP_P,
            repeat_penalty: 1.22,
            repeat_last_n: 128,
          },
        };

    const reqTimeout = Math.max(HARD_TIMEOUT_MS, Math.min(LOCAL_LLM_HARD_TIMEOUT_MS, Number(bodyEarly.timeoutMs) || LOCAL_LLM_TTFT_TIMEOUT_MS));
    const locCtrl = new AbortController();
    const locTimer = setTimeout(() => locCtrl.abort('local_timeout'), reqTimeout);
    let accumulatedOut = '';
    try {
      const up = await fetch(chatEndpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson, text/event-stream' },
        body: JSON.stringify(localReqBody),
        signal: locCtrl.signal,
      });
      if (!up.ok || !up.body) {
        res.status(200).json({ fallback: true, reason: `local_http_${up.status}` });
        return;
      }
      res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
      res.setHeader('Cache-Control', 'no-cache, no-transform');
      res.setHeader('Connection', 'keep-alive');
      res.setHeader('X-Accel-Buffering', 'no');
      res.flushHeaders?.();
      const reader = up.body.getReader();
      const dec = new TextDecoder('utf-8');
      const filter = new ThinkTagStreamFilter();
      let buf = '';
      let emitted = false;
      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        const lines = buf.split('\n');
        buf = lines.pop() ?? '';
        for (const ln of lines) {
          const t = ln.trim();
          if (!t) continue;
          let d: string | null = null;
          if (isLm) {
            d = extractSseDelta(t).delta;
          } else {
            try {
              const obj = JSON.parse(t) as { message?: { content?: unknown } };
              if (typeof obj?.message?.content === 'string') d = obj.message.content;
            } catch {
              continue;
            }
          }
          if (d) {
            const safe = filter.push(d);
            if (safe && !res.writableEnded) {
              emitted = true;
              accumulatedOut += safe;
              res.write(`data: ${JSON.stringify({ delta: safe, source: 'local', model: probe.model })}\n\n`);
            }
          }
        }
      }
      const tail = filter.flush();
      if (tail && !res.writableEnded) {
        emitted = true;
        accumulatedOut += tail;
        res.write(`data: ${JSON.stringify({ delta: tail, source: 'local', model: probe.model })}\n\n`);
      }
      if (accumulatedOut.trim()) {
        recordRecentLine(accumulatedOut);
      }
      if (!emitted && !res.writableEnded) {
        res.write(`data: ${JSON.stringify({ fallback: true, reason: 'local_empty', source: 'offline' })}\n\n`);
      }
      if (!res.writableEnded) res.write('data: [DONE]\n\n');
      res.end();
    } catch {
      if (!res.headersSent) {
        res.status(200).json({ fallback: true, reason: 'local_error' });
      } else {
        if (!res.writableEnded) {
          res.write(`data: ${JSON.stringify({ fallback: true, reason: 'local_error' })}\n\n`);
          res.write('data: [DONE]\n\n');
          res.end();
        }
      }
    } finally {
      clearTimeout(locTimer);
    }
  });

  if (process.env.NODE_ENV !== 'production') {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: {
        middlewareMode: true,
        allowedHosts: true,
        hmr: process.env.DISABLE_HMR !== 'true',
      },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    if (fs.existsSync(distDir)) {
      app.use(express.static(distDir));
      app.use((_req: Request, res: Response) => {
        res.sendFile(path.join(distDir, 'index.html'));
      });
    }
  }

  app.listen(PORT, '0.0.0.0', () => {
    console.log(`Phantom Chess server listening on http://localhost:${PORT}`);
  });
}

process.on('unhandledRejection', (reason) => {
  const msg = reason instanceof Error ? reason.message : String(reason);
  console.error('Unhandled promise rejection:', sanitizeErrorSnippet(msg));
});

createServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
