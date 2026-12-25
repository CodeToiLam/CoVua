import type { ShiroFacet } from './shiroFacetsPlan';

export type KatanaTagEffect =
  | 'none'
  | 'shake'
  | 'wave'
  | 'glitch'
  | 'whisper'
  | 'accent'
  | 'pause';

export type KatanaSpeedMode = 'normal' | 'fast' | 'slow';

export interface DialogueSegment {
  text: string;
  effect: KatanaTagEffect;
  speed?: KatanaSpeedMode;
}

const KNOWN_OPEN_TAGS = ['shake', 'wave', 'glitch', 'whisper', 'accent', 'fast', 'slow'] as const;
type KnownTag = (typeof KNOWN_OPEN_TAGS)[number];

const KATANA_TOKEN_RE = /(\[(?:\/)?(?:shake|wave|glitch|whisper|accent|fast|slow)\]|\[pause\])/gi;
const UNKNOWN_TAG_RE = /\[(?:\/)?[a-z_][a-z0-9_=#\-\s]{0,24}\]/gi;
const TRAILING_PARTIAL_TAG_RE = /\[[^\]]*$/;

/**
 * Guard against local LLM (Ollama / llama.cpp) streaming partial brackets or
 * hallucinating unsupported tags such as [smirk], [angry], or [color=#f00].
 * Never throws; preserves valid Katana ZERO control tags intact.
 */
export function sanitizeLocalAiDialogue(input: string, isStreaming = false): string {
  if (!input) return '';
  let out = String(input);
  if (isStreaming) {
    out = out.replace(TRAILING_PARTIAL_TAG_RE, '');
  }
  out = out.replace(UNKNOWN_TAG_RE, (match) => {
    const low = match.toLowerCase();
    if (low === '[pause]') return match;
    const inner = low.replace(/^\[\/?|\]$/g, '');
    if ((KNOWN_OPEN_TAGS as readonly string[]).includes(inner)) return match;
    return '';
  });
  // Cap runaway [shake] or [glitch] spans (> 36 chars) emitted by local LLMs
  out = out.replace(/\[(shake|glitch)\]([\s\S]*?)\[\/\1\]/gi, (full, tag: string, body: string) => {
    if (body.length <= 36) return full;
    const splitAt = body.search(/[.!?,;—\-]/);
    if (splitAt >= 4 && splitAt <= 32) {
      return `[${tag}]${body.slice(0, splitAt + 1)}[/${tag}]${body.slice(splitAt + 1)}`;
    }
    return `[${tag}]${body.slice(0, 28)}[/${tag}]${body.slice(28)}`;
  });
  // Also cap unclosed [shake] or [glitch] spans so a missing closing tag never shakes an entire message
  out = out.replace(/\[(shake|glitch)\]((?![\s\S]*\[\/\1\])[\s\S]{37,})$/i, (_full, tag: string, body: string) => {
    const splitAt = body.search(/[.!?,;—\-]/);
    if (splitAt >= 4 && splitAt <= 32) {
      return `[${tag}]${body.slice(0, splitAt + 1)}[/${tag}]${body.slice(splitAt + 1)}`;
    }
    return `[${tag}]${body.slice(0, 28)}[/${tag}]${body.slice(28)}`;
  });
  return out;
}

/**
 * Strip all Katana ZERO emotion/timing tags (and any hallucinated bracket tags)
 * so raw markup never leaks into plain-text surfaces (e.g., Lichess public chat).
 */
export function stripDialogueTags(input: string): string {
  if (!input) return '';
  return String(input)
    .replace(KATANA_TOKEN_RE, '')
    .replace(UNKNOWN_TAG_RE, '')
    .replace(TRAILING_PARTIAL_TAG_RE, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

/**
 * Safely parse Katana ZERO emotion, tone, and speed tags into typed segments.
 * Handles nested, unclosed, malformed, and streaming partial local-AI tags cleanly.
 */
export function parseDialogueTags(input: string, isStreaming = false): DialogueSegment[] {
  const raw = sanitizeLocalAiDialogue(String(input || ''), isStreaming);
  if (!raw) return [];
  const parts = raw.split(KATANA_TOKEN_RE);
  const segments: DialogueSegment[] = [];
  const effectStack: Array<Exclude<KatanaTagEffect, 'none' | 'pause'>> = [];
  const speedStack: KatanaSpeedMode[] = [];

  for (const part of parts) {
    if (!part) continue;
    const low = part.toLowerCase();
    if (low === '[pause]') {
      segments.push({ text: '', effect: 'pause' });
      continue;
    }
    if (low.startsWith('[') && low.endsWith(']')) {
      const isClose = low.startsWith('[/');
      const tag = low.slice(isClose ? 2 : 1, -1) as KnownTag;
      if (tag === 'fast' || tag === 'slow') {
        if (isClose) {
          for (let i = speedStack.length - 1; i >= 0; i--) {
            if (speedStack[i] === tag) {
              speedStack.splice(i, 1);
              break;
            }
          }
        } else {
          speedStack.push(tag);
        }
        continue;
      }
      if (
        tag === 'shake' ||
        tag === 'wave' ||
        tag === 'glitch' ||
        tag === 'whisper' ||
        tag === 'accent'
      ) {
        if (isClose) {
          for (let i = effectStack.length - 1; i >= 0; i--) {
            if (effectStack[i] === tag) {
              effectStack.splice(i, 1);
              break;
            }
          }
        } else {
          effectStack.push(tag);
        }
        continue;
      }
    }
    const effect: KatanaTagEffect =
      effectStack.length > 0 ? effectStack[effectStack.length - 1] : 'none';
    const speed: KatanaSpeedMode =
      speedStack.length > 0 ? speedStack[speedStack.length - 1] : 'normal';
    segments.push({ text: part, effect, speed });
  }
  return segments;
}

/**
 * Flatten segments into a character stream with authentic Katana ZERO cadence:
 * speed ramps ([fast]/[slow]), punctuation breaths (,/./!/?), and [pause] / '...'.
 */
export interface TypewriterChar {
  ch: string;
  effect: Exclude<KatanaTagEffect, 'pause'>;
  delayMs: number;
}

export function buildTypewriterTimeline(
  input: string,
  baseDelayMs = 18,
  pauseDelayMs = 220,
  isStreaming = false
): TypewriterChar[] {
  const segs = parseDialogueTags(input, isStreaming);
  const out: TypewriterChar[] = [];
  for (let sIdx = 0; sIdx < segs.length; sIdx++) {
    const seg = segs[sIdx];
    if (seg.effect === 'pause') {
      if (out.length > 0) {
        out[out.length - 1] = {
          ...out[out.length - 1],
          delayMs: Math.max(out[out.length - 1].delayMs, pauseDelayMs),
        };
      }
      continue;
    }
    const stepBase =
      seg.speed === 'fast'
        ? Math.max(8, Math.round(baseDelayMs * 0.55))
        : seg.speed === 'slow'
          ? Math.max(24, Math.round(baseDelayMs * 2.1))
          : baseDelayMs;
    const chars = Array.from(seg.text);
    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i];
      const nextCh = chars[i + 1];
      const isEllipsisEnd =
        ch === '.' && i >= 2 && chars[i - 1] === '.' && chars[i - 2] === '.';
      const isSentenceStop =
        (ch === '.' || ch === '!' || ch === '?') &&
        nextCh !== '.' &&
        nextCh !== '!' &&
        nextCh !== '?' &&
        i < chars.length - 1;
      const isCommaPause = (ch === ',' || ch === ';' || ch === '—') && i < chars.length - 1;
      let delayMs = stepBase;
      if (isEllipsisEnd) delayMs = pauseDelayMs;
      else if (isSentenceStop && baseDelayMs > 0) delayMs = Math.max(stepBase, Math.round(pauseDelayMs * 0.78));
      else if (isCommaPause && baseDelayMs > 0) delayMs = Math.max(stepBase, Math.round(pauseDelayMs * 0.42));
      out.push({
        ch,
        effect: seg.effect,
        delayMs,
      });
    }
  }
  return out;
}

/**
 * Subtle per-facet WebAudio synth blip parameters (0 external audio files).
 */
export function getFacetBlipProfile(facet: ShiroFacet): {
  freqHz: number;
  durationMs: number;
  wave: OscillatorType;
  jitterHz: number;
} {
  switch (facet) {
    case 'YANDERE_BERSERK':
      return { freqHz: 620, durationMs: 17, wave: 'sawtooth', jitterHz: 75 };
    case 'COLD_PRODIGY':
      return { freqHz: 310, durationMs: 18, wave: 'triangle', jitterHz: 25 };
    case 'SLEEPY_DEREDERE':
      return { freqHz: 390, durationMs: 25, wave: 'sine', jitterHz: 22 };
    case 'TRICKSTER':
    default:
      return { freqHz: 540, durationMs: 20, wave: 'sine', jitterHz: 60 };
  }
}

/**
 * Tastefully bake 1 Katana ZERO tag into Dynamic Offline lines when appropriate.
 * Focuses emphasis on a short lead/keyword phrase rather than shaking entire sentences.
 */
export function decorateOfflineDialogue(
  text: string,
  facet: ShiroFacet,
  eventKind?: 'blunder' | 'check' | 'mate' | 'sweet_trap' | 'interrupt' | 'quiet'
): string {
  const plain = stripDialogueTags(text);
  if (!plain) return '';
  if (eventKind === 'interrupt') {
    return `[shake]Hey—![/shake] [pause] ${plain}`;
  }
  if (eventKind === 'mate' || facet === 'COLD_PRODIGY') {
    const idx = plain.indexOf('.');
    if (idx > 6 && idx < Math.min(28, plain.length - 4)) {
      return `[glitch]${plain.slice(0, idx + 1)}[/glitch] [pause]${plain.slice(idx + 1)}`;
    }
    const words = plain.split(' ');
    if (words.length >= 4) {
      return `[accent]${words.slice(0, 2).join(' ')}[/accent] ${words.slice(2).join(' ')}`;
    }
    return `[glitch]${plain}[/glitch]`;
  }
  if (eventKind === 'blunder' || eventKind === 'check' || facet === 'YANDERE_BERSERK') {
    const split = plain.search(/[!?.]/);
    if (split > 2 && split < Math.min(24, plain.length - 2)) {
      return `[shake]${plain.slice(0, split + 1)}[/shake]${plain.slice(split + 1)}`;
    }
    const words = plain.split(' ');
    if (words.length >= 4) {
      return `[shake]${words.slice(0, 2).join(' ')}[/shake] ${words.slice(2).join(' ')}`;
    }
    return `[shake]${plain}[/shake]`;
  }
  if (eventKind === 'sweet_trap' || facet === 'SLEEPY_DEREDERE' || facet === 'TRICKSTER') {
    const split = plain.indexOf('~');
    if (split > 4 && split < 28) {
      return `[wave]${plain.slice(0, split + 1)}[/wave]${plain.slice(split + 1)}`;
    }
    const punct = plain.search(/[,!—\-]/);
    if (punct > 3 && punct < Math.min(26, plain.length - 3)) {
      return `[wave]${plain.slice(0, punct + 1)}[/wave]${plain.slice(punct + 1)}`;
    }
    const words = plain.split(' ');
    if (words.length >= 4) {
      const lead = words.slice(0, 3).join(' ');
      return `[wave]${lead}[/wave] ${words.slice(3).join(' ')}`;
    }
    return `[wave]${plain}[/wave]`;
  }
  return plain;
}
