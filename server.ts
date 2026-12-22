import 'dotenv/config';
import express, { type Request, type Response } from 'express';
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = Number(process.env.PORT || 3000);
const NVIDIA_NIM_ENDPOINT = 'https://integrate.api.nvidia.com/v1/chat/completions';
const SHIRO_MODEL = 'qwen/qwen4-35b-a3b';
const HARD_TIMEOUT_MS = 3500;
const MAX_TOKENS = 90;
const TEMPERATURE = 0.75;

const SHIRO_SYSTEM_PROMPT =
  "Bạn là Kurogane Shiro, streamer cờ vua Anime dễ thương nhưng đánh Gambit cực gắt. " +
  "Xưng 'em', gọi 'anh'. Đã CHỐT CỨNG nước đi (không đổi nước, không đọc mã tọa độ robot). " +
  "Nếu có [SỰ THẬT BÀN CỜ], CHỈ nói đúng sự thật đó; không bịa chiếu/ăn/ghim/bắt đôi nếu ghi 'không'. " +
  "[KÝ ỨC MỜ NHẠT]: lẩm bẩm nhớ mang máng + chèn [HESITATE]. " +
  "SWEET_TRAP: hào hứng bắt thóp khi anh đi nước tự nhiên mà sụp thế. " +
  "Giọng STREAMER tự lẩm bẩm 1-2 câu ngắn (20-38 từ tiếng Việt). " +
  "[CHỐNG LẶP]: Đổi cấu trúc câu mỗi lượt; cấm spam 'hihi~', 'nha ♡', 'anh ơi'. " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI. CHỈ xuất văn bản thuần, KHÔNG dùng JSON/markdown.";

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
  "You are Kurogane Shiro, English Chess VTuber (cute, sharp, teasing). " +
  "Reply 100% English (even to Vietnamese). Move locked; never read UCI. " +
  "Slang: juicer, hanging, hope chess, sacking the rook, tempo, dead lost, 'takes, takes, check'. " +
  "Ban 'Great move!'. [FACT]=truth; [IF-PLAN]=hypothetical, never claim it happened! " +
  "1-2 lines (<30 words), plain text, no JSON/markdown.";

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

function buildShiroPrompt(body: Record<string, unknown>, lang: 'en' | 'vi'): string {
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

  if (lang === 'en') {
    const parts = [`F:${facet}(t${tilt.toFixed(0)},c${confidence.toFixed(0)},f${fatigue.toFixed(0)})`];
    if (facet === 'COLD_PRODIGY') parts.push('NO emoji/~');
    if (evalText) parts.push(`E:${evalText}`);
    if (planStatus && planStatus !== 'NONE') parts.push(`P:${planStatus}`);
    if (playerTriggerTag) parts.push(`TRG:${playerTriggerTag}`);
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
    return parts.join(' ');
  }

  const parts = [
    `Tâm trạng hiện tại: ${moodLabel} (cay cú ${tilt.toFixed(1)}/10, tự tin ${confidence.toFixed(1)}/10, mệt ${fatigue.toFixed(1)}/10).`,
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
      `[SỰ THẬT BÀN CỜ]: ${boardFact}. (CHỈ bình luận theo sự thật này, tuyệt đối không bịa chiếu/ăn quân/ghim/bắt đôi).`
    );
  }
  if (decidedMoveDesc) {
    parts.push(`Nước em đã chốt cứng sắp đi: ${decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
  }
  if (userMessage) {
    parts.push(`Anh vừa nhắn: "${userMessage}"`);
  }
  parts.push(`[GÓC ĐỘ LƯỢT NÀY]: ${drawAngleSeed()}`);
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
  app.use(express.json({ limit: '32kb' }));

  // Lightweight sliding window guard to stay safely beneath NVIDIA NIM ~40 req/min
  const hitTimestamps: number[] = [];
  const MAX_REQS_PER_MIN = 36;

  app.get('/api/shiro-status', (_req: Request, res: Response) => {
    const configured = Boolean(process.env.NVIDIA_API_KEY?.trim());
    res.json({
      configured,
      model: SHIRO_MODEL,
      timeoutMs: HARD_TIMEOUT_MS,
    });
  });

  app.post('/api/shiro-chat', async (req: Request, res: Response) => {
    const apiKey = process.env.NVIDIA_API_KEY?.trim() || '';
    if (!apiKey) {
      res.status(200).json({ fallback: true, reason: 'missing_api_key' });
      return;
    }

    const now = Date.now();
    while (hitTimestamps.length > 0 && hitTimestamps[0] < now - 60_000) {
      hitTimestamps.shift();
    }
    if (hitTimestamps.length >= MAX_REQS_PER_MIN) {
      res.status(200).json({ fallback: true, reason: 'rate_limit_guard' });
      return;
    }
    hitTimestamps.push(now);

    const body = (req.body && typeof req.body === 'object' ? req.body : {}) as Record<string, unknown>;
    const timeoutMs = clampNum(body.timeoutMs, 800, HARD_TIMEOUT_MS, HARD_TIMEOUT_MS);
    const chatLang = normalizeChatLang(body.chatLanguage);
    const userPrompt = buildShiroPrompt(body, chatLang);
    const recentHistory = extractRecentHistory(body.recentHistory);

    const nimPayload = {
      model: SHIRO_MODEL,
      messages: [
        { role: 'system', content: chatLang === 'en' ? SHIRO_SYSTEM_PROMPT_EN : SHIRO_SYSTEM_PROMPT },
        ...recentHistory,
        { role: 'user', content: userPrompt },
      ],
      max_tokens: MAX_TOKENS,
      temperature: 0.84,
      frequency_penalty: 0.55,
      presence_penalty: 0.35,
      stream: true,
      reasoning_effort: 'none',
      chat_template_kwargs: { enable_thinking: false },
    };

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort('timeout_3_5s'), timeoutMs);
    req.on('close', () => {
      if (!res.writableEnded) controller.abort('client_closed');
    });

    res.setHeader('Content-Type', 'text/event-stream; charset=utf-8');
    res.setHeader('Cache-Control', 'no-cache, no-transform');
    res.setHeader('Connection', 'keep-alive');
    res.setHeader('X-Accel-Buffering', 'no');
    res.flushHeaders?.();

    const writeEvent = (obj: unknown) => {
      if (!res.writableEnded) {
        res.write(`data: ${JSON.stringify(obj)}\n\n`);
      }
    };

    let emittedAny = false;
    try {
      const upstream = await fetch(NVIDIA_NIM_ENDPOINT, {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${apiKey}`,
          'Content-Type': 'application/json',
          Accept: 'text/event-stream',
        },
        body: JSON.stringify(nimPayload),
        signal: controller.signal,
      });

      if (!upstream.ok || !upstream.body) {
        writeEvent({ fallback: true, reason: `upstream_http_${upstream.status}` });
        if (!res.writableEnded) res.write('data: [DONE]\n\n');
        res.end();
        return;
      }

      const reader = upstream.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() ?? '';

        for (const line of lines) {
          const { delta, done: sseDone } = extractSseDelta(line);
          if (delta) {
            emittedAny = true;
            writeEvent({ delta });
          }
          if (sseDone) {
            if (!res.writableEnded) res.write('data: [DONE]\n\n');
            res.end();
            return;
          }
        }
      }

      if (buffer.trim()) {
        const { delta } = extractSseDelta(buffer);
        if (delta) {
          emittedAny = true;
          writeEvent({ delta });
        }
      }

      if (!emittedAny) {
        writeEvent({ fallback: true, reason: 'empty_stream' });
      }
      if (!res.writableEnded) res.write('data: [DONE]\n\n');
      res.end();
    } catch (err) {
      const isAbort = err instanceof Error && (err.name === 'AbortError' || String(controller.signal.reason || '').includes('timeout'));
      if (!emittedAny) {
        writeEvent({ fallback: true, reason: isAbort ? 'timeout_3_5s' : 'upstream_error' });
      }
      if (!res.writableEnded) {
        res.write('data: [DONE]\n\n');
        res.end();
      }
    } finally {
      clearTimeout(timer);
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

createServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
