export const SHIRO_MODEL = 'qwen/qwen4-35b-a3b';
export const NVIDIA_NIM_ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions';
export const SHIRO_HARD_TIMEOUT_MS = 3500;
export const SHIRO_MIN_NATURAL_MS = 800;
export const SHIRO_LOW_CLOCK_BYPASS_SEC = 15;
export const SHIRO_FAST_RECAPTURE_BYPASS_MS = 400;
export const SHIRO_AUTO_SPEAK_PROB = 0.4;
export const SHIRO_MAX_REQS_PER_MIN = 36;

export interface ShiroHistoryTurn {
  role: 'user' | 'assistant';
  content: string;
}

export interface ShiroChatContext {
  moodLabel: string;
  tilt: number;
  confidence: number;
  fatigue: number;
  evalText?: string;
  eventDesc?: string;
  decidedMoveDesc?: string;
  userMessage?: string;
  recentHistory?: ShiroHistoryTurn[];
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
  "Phong cách nói chuyện kiểu STREAMER đang livestream đánh cờ: tự lẩm bẩm suy nghĩ, bắt nhịp theo câu trước và thế cờ, " +
  "nói đúng 1-2 câu ngắn (tối đa 25-40 từ tiếng Việt tự nhiên), chêm nhẹ cảm xúc (~, ♡, ☆, hihi, ư~, ㅠㅠ). " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI (ưu tiên câu kể, nhận xét, cảm thán tự nhiên; KHÔNG hỏi liên tục). " +
  "Không markdown, không giải thích dài dòng.";

const PIECE_VI: Record<string, string> = {
  P: 'Tốt',
  N: 'Mã',
  B: 'Tượng',
  R: 'Xe',
  Q: 'Hậu',
  K: 'Vua',
};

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

export function buildShiroNimPayload(ctx: ShiroChatContext): ShiroNimPayload {
  const parts = [
    `Tâm trạng hiện tại: ${ctx.moodLabel} (cay cú ${ctx.tilt.toFixed(1)}/10, tự tin ${ctx.confidence.toFixed(1)}/10, mệt ${ctx.fatigue.toFixed(1)}/10).`,
  ];
  if (ctx.evalText) parts.push(`Thế cờ: ${ctx.evalText}.`);
  if (ctx.eventDesc) parts.push(`Sự kiện: ${ctx.eventDesc}.`);
  if (ctx.decidedMoveDesc) {
    parts.push(`Nước em đã chốt cứng sắp đi: ${ctx.decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
  }
  if (ctx.userMessage?.trim()) {
    parts.push(`Anh vừa nhắn: "${ctx.userMessage.trim().slice(0, 240)}"`);
  }
  parts.push('Nói 1-2 câu kiểu streamer tự lẩm bẩm suy nghĩ, hạn chế hỏi lại, tối đa 25-40 từ tiếng Việt tự nhiên.');

  const historyMsgs: Array<{ role: 'user' | 'assistant'; content: string }> = (ctx.recentHistory || [])
    .slice(-6)
    .filter((h) => h && (h.role === 'user' || h.role === 'assistant') && typeof h.content === 'string' && h.content.trim().length > 0)
    .map((h) => ({ role: h.role, content: h.content.trim().slice(0, 180) }));

  return {
    model: SHIRO_MODEL,
    messages: [
      { role: 'system', content: SHIRO_SYSTEM_PROMPT },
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

export function buildOfflineShiroReply(params: {
  userMessage?: string;
  tilt: number;
  confidence: number;
  fatigue: number;
  isMoveContext?: boolean;
  isGambitSac?: boolean;
  rng?: () => number;
}): string {
  const r = params.rng ? params.rng() : Math.random();
  const msg = (params.userMessage || '').toLowerCase();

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

  if (params.isGambitSac) {
    return 'Nhìn thấy đường mở cột rồi~ em tặng anh thêm quân này luôn cho máu ♡';
  }
  if (params.tilt >= 7.0) {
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
        text: params.offlineFallbackText,
        usedLlm: false,
        fallbackReason: `http_${resp.status}`,
        elapsedMs: Date.now() - t0,
      };
    }

    if (contentType.includes('application/json')) {
      const data = (await resp.json()) as { fallback?: boolean; reason?: string; text?: string };
      if (data.text && !data.fallback) {
        params.onDelta?.(data.text, data.text);
        return {
          text: data.text,
          usedLlm: true,
          fallbackReason: '',
          elapsedMs: Date.now() - t0,
        };
      }
      return {
        text: params.offlineFallbackText,
        usedLlm: false,
        fallbackReason: data.reason || 'missing_api_key',
        elapsedMs: Date.now() - t0,
      };
    }

    if (!resp.body) {
      return {
        text: params.offlineFallbackText,
        usedLlm: false,
        fallbackReason: 'no_stream_body',
        elapsedMs: Date.now() - t0,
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
          params.onDelta?.(ev.delta, fullText.trim());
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

    const trimmed = fullText.trim();
    if (trimmed) {
      return {
        text: trimmed,
        usedLlm: true,
        fallbackReason: fallbackReason === 'timeout_3_5s' ? 'truncated_timeout' : '',
        elapsedMs: Date.now() - t0,
      };
    }
    return {
      text: params.offlineFallbackText,
      usedLlm: false,
      fallbackReason: fallbackReason || 'empty_stream',
      elapsedMs: Date.now() - t0,
    };
  } catch (err) {
    const isAbort = err instanceof Error && err.name === 'AbortError';
    const trimmed = fullText.trim();
    if (trimmed) {
      return {
        text: trimmed,
        usedLlm: true,
        fallbackReason: isAbort ? 'truncated_timeout' : 'stream_interrupted',
        elapsedMs: Date.now() - t0,
      };
    }
    return {
      text: params.offlineFallbackText,
      usedLlm: false,
      fallbackReason: isAbort ? 'timeout_3_5s' : 'network_error',
      elapsedMs: Date.now() - t0,
    };
  } finally {
    globalThis.clearTimeout(timer);
    params.externalSignal?.removeEventListener('abort', onExtAbort);
  }
}
