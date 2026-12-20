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
  "Bạn là Kurogane Shiro, một cô em gái streamer cờ vua Anime dễ thương ngọt ngào nhưng đánh Gambit rất tàn bạo kiểu Yandere nhẹ. " +
  "Luôn xưng 'em' và gọi người xem/đối thủ là 'anh'. " +
  "Bạn vừa CHỐT CỨNG nước đi trong đầu (tuyệt đối không đổi nước cờ, không gợi ý nước khác, không đọc mã tọa độ khô khan như máy). " +
  "Phong cách nói chuyện kiểu STREAMER đang livestream đánh cờ: tự lẩm bẩm suy nghĩ, bắt nhịp theo câu trước và thế cờ, " +
  "nói đúng 1-2 câu ngắn (tối đa 25-40 từ tiếng Việt tự nhiên), chêm nhẹ cảm xúc (~, ♡, ☆, hihi, ư~, ㅠㅠ). " +
  "HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI (ưu tiên câu kể, nhận xét, cảm thán tự nhiên; KHÔNG hỏi liên tục). " +
  "Không markdown, không giải thích dài dòng.";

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

function buildShiroPrompt(body: Record<string, unknown>): string {
  const moodLabel = cleanText(body.moodLabel, 64) || 'Ngọt ngào rình mồi';
  const tilt = clampNum(body.tilt, 0, 10, 0);
  const confidence = clampNum(body.confidence, 0, 10, 5);
  const fatigue = clampNum(body.fatigue, 0, 10, 0);
  const evalText = cleanText(body.evalText, 24);
  const eventDesc = cleanText(body.eventDesc, 160);
  const decidedMoveDesc = cleanText(body.decidedMoveDesc, 160);
  const userMessage = cleanText(body.userMessage, 240);

  const parts = [
    `Tâm trạng hiện tại: ${moodLabel} (cay cú ${tilt.toFixed(1)}/10, tự tin ${confidence.toFixed(1)}/10, mệt ${fatigue.toFixed(1)}/10).`,
  ];
  if (evalText) parts.push(`Thế cờ: ${evalText}.`);
  if (eventDesc) parts.push(`Sự kiện: ${eventDesc}.`);
  if (decidedMoveDesc) {
    parts.push(`Nước em đã chốt cứng sắp đi: ${decidedMoveDesc} (không đổi nước, không đọc mã tọa độ robot).`);
  }
  if (userMessage) {
    parts.push(`Anh vừa nhắn: "${userMessage}"`);
  }
  parts.push('Nói 1-2 câu kiểu streamer tự lẩm bẩm suy nghĩ, hạn chế hỏi lại, tối đa 25-40 từ tiếng Việt tự nhiên.');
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
    const userPrompt = buildShiroPrompt(body);
    const recentHistory = extractRecentHistory(body.recentHistory);

    const nimPayload = {
      model: SHIRO_MODEL,
      messages: [
        { role: 'system', content: SHIRO_SYSTEM_PROMPT },
        ...recentHistory,
        { role: 'user', content: userPrompt },
      ],
      max_tokens: MAX_TOKENS,
      temperature: TEMPERATURE,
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
