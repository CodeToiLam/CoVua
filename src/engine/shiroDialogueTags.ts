import type { ShiroFacet } from './shiroFacetsPlan';

export type KatanaTagEffect = 'none' | 'shake' | 'wave' | 'glitch' | 'pause';

export interface DialogueSegment {
  text: string;
  effect: KatanaTagEffect;
}

const KATANA_TOKEN_RE = /(\[(?:\/)?(?:shake|wave|glitch)\]|\[pause\])/gi;

/**
 * Strip all Katana ZERO emotion/timing tags so raw bracket markup
 * never leaks into plain-text surfaces (e.g., Lichess public chat).
 */
export function stripDialogueTags(input: string): string {
  if (!input) return '';
  return String(input)
    .replace(KATANA_TOKEN_RE, '')
    .replace(/\s{2,}/g, ' ')
    .trim();
}

/**
 * Safely parse Katana ZERO emotion tags into typed display segments.
 * Handles nested/unclosed/malformed tags without throwing or leaking brackets.
 */
export function parseDialogueTags(input: string): DialogueSegment[] {
  const raw = String(input || '');
  if (!raw) return [];
  const parts = raw.split(KATANA_TOKEN_RE);
  const segments: DialogueSegment[] = [];
  const stack: Array<'shake' | 'wave' | 'glitch'> = [];

  for (const part of parts) {
    if (!part) continue;
    const low = part.toLowerCase();
    if (low === '[pause]') {
      segments.push({ text: '', effect: 'pause' });
      continue;
    }
    if (low === '[shake]' || low === '[wave]' || low === '[glitch]') {
      stack.push(low.slice(1, -1) as 'shake' | 'wave' | 'glitch');
      continue;
    }
    if (low === '[/shake]' || low === '[/wave]' || low === '[/glitch]') {
      const closing = low.slice(2, -1);
      for (let i = stack.length - 1; i >= 0; i--) {
        if (stack[i] === closing) {
          stack.splice(i, 1);
          break;
        }
      }
      continue;
    }
    const effect: KatanaTagEffect = stack.length > 0 ? stack[stack.length - 1] : 'none';
    segments.push({ text: part, effect });
  }
  return segments;
}

/**
 * Flatten segments into a character stream with optional pause delays (ms)
 * for the expressive typewriter (220ms on [pause] or '...').
 */
export interface TypewriterChar {
  ch: string;
  effect: Exclude<KatanaTagEffect, 'pause'>;
  delayMs: number;
}

export function buildTypewriterTimeline(
  input: string,
  baseDelayMs = 18,
  pauseDelayMs = 220
): TypewriterChar[] {
  const segs = parseDialogueTags(input);
  const out: TypewriterChar[] = [];
  for (let sIdx = 0; sIdx < segs.length; sIdx++) {
    const seg = segs[sIdx];
    if (seg.effect === 'pause') {
      if (out.length > 0) {
        out[out.length - 1] = { ...out[out.length - 1], delayMs: Math.max(out[out.length - 1].delayMs, pauseDelayMs) };
      }
      continue;
    }
    const chars = Array.from(seg.text);
    for (let i = 0; i < chars.length; i++) {
      const ch = chars[i];
      const isEllipsisEnd =
        ch === '.' && i >= 2 && chars[i - 1] === '.' && chars[i - 2] === '.';
      out.push({
        ch,
        effect: seg.effect,
        delayMs: isEllipsisEnd ? pauseDelayMs : baseDelayMs,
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
    if (idx > 6 && idx < plain.length - 4) {
      return `[glitch]${plain.slice(0, idx + 1)}[/glitch] [pause]${plain.slice(idx + 1)}`;
    }
    return `[glitch]${plain}[/glitch]`;
  }
  if (eventKind === 'blunder' || eventKind === 'check' || facet === 'YANDERE_BERSERK') {
    const split = plain.search(/[!?.]/);
    if (split > 3 && split < plain.length - 2) {
      return `[shake]${plain.slice(0, split + 1)}[/shake]${plain.slice(split + 1)}`;
    }
    return `[shake]${plain}[/shake]`;
  }
  if (eventKind === 'sweet_trap' || facet === 'SLEEPY_DEREDERE' || facet === 'TRICKSTER') {
    const split = plain.indexOf('~');
    if (split > 4) {
      return `[wave]${plain.slice(0, split + 1)}[/wave]${plain.slice(split + 1)}`;
    }
    const punct = plain.search(/[,!—\-]/);
    if (punct > 3 && punct < Math.min(32, plain.length - 3)) {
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
