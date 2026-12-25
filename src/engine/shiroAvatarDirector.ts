/**
 * shiroAvatarDirector.ts — Dual-Mode Shiro Anime VTuber State Machine
 *
 * Single Source of Truth paired 1:1 with shiro_avatar_director.py.
 * Priority tiers: ONE_SHOT_REACTION (3) > TALK_LOOP (2) > IDLE_LOOP (1)
 * Supports 14 transparent WebP alpha loops at /assets/shiro_clips/ and high-detail
 * layered PNGTuber fallback with 220ms talk hold-frame and 3.2s-5.5s natural blinking.
 */

import type { ShiroFacet } from './shiroFacetsPlan';

export const AVATAR_CLIP_BASE_PATH = '/assets/shiro_clips/';
export const AVATAR_STICKER_BASE_PATH = '/assets/shiro_stickers/';
export const DEFAULT_GOAT_PORTRAIT_URL = '/assets/aistudio/goat_b93bd0ac.png';
export const AVATAR_TALK_HOLD_MS = 220;
export const AVATAR_BLINK_MIN_MS = 3200;
export const AVATAR_BLINK_MAX_MS = 5500;
export const AVATAR_BLINK_DURATION_MS = 120;
export const AVATAR_SQUASH_IMPULSE_MS = 260;
export const AVATAR_CLIP_COUNT = 14;
export const AVATAR_STICKER_COUNT = 12;

export type ShiroStickerId =
  | 'sleepy_rest'
  | 'thinking'
  | 'warm_smile'
  | 'giggle'
  | 'shocked'
  | 'confused'
  | 'dozing'
  | 'shy_blush'
  | 'pout'
  | 'teary_sad'
  | 'focused'
  | 'smug_thumbs_up';

export const SHIRO_STICKER_FILENAMES: Record<ShiroStickerId, string> = {
  sleepy_rest: '01_sleepy_rest.png',
  thinking: '02_thinking.png',
  warm_smile: '03_warm_smile.png',
  giggle: '04_giggle.png',
  shocked: '05_shocked.png',
  confused: '06_confused.png',
  dozing: '07_dozing.png',
  shy_blush: '08_shy_blush.png',
  pout: '09_pout.png',
  teary_sad: '10_teary_sad.png',
  focused: '11_focused.png',
  smug_thumbs_up: '12_smug_thumbs_up.png',
};

export const TIER_IDLE = 1;
export const TIER_TALK = 2;
export const TIER_REACTION = 3;

export type ShiroMouthShape = 'closed' | 'half' | 'open';

export type ShiroReactionClipId =
  | 'react_gambit_brilliant'
  | 'react_player_blunder_taunt'
  | 'react_yandere_jumpscare'
  | 'react_time_scramble_panic'
  | 'react_victory_smug'
  | 'react_defeat_glitch';

export const IDLE_LOOP_CLIPS: Record<ShiroFacet, string> = {
  TRICKSTER: 'idle_trickster.webp',
  COLD_PRODIGY: 'idle_cold_prodigy.webp',
  YANDERE_BERSERK: 'idle_yandere_berserk.webp',
  SLEEPY_DEREDERE: 'idle_sleepy_deredere.webp',
};

export const TALK_LOOP_CLIPS: Record<ShiroFacet, string> = {
  TRICKSTER: 'talk_trickster.webp',
  COLD_PRODIGY: 'talk_cold_prodigy.webp',
  YANDERE_BERSERK: 'talk_yandere_berserk.webp',
  SLEEPY_DEREDERE: 'talk_sleepy_deredere.webp',
};

export const ONE_SHOT_REACTIONS: Record<ShiroReactionClipId, { filename: string; durationMs: number }> = {
  react_gambit_brilliant: { filename: 'react_gambit_brilliant.webp', durationMs: 1600 },
  react_player_blunder_taunt: { filename: 'react_player_blunder_taunt.webp', durationMs: 1800 },
  react_yandere_jumpscare: { filename: 'react_yandere_jumpscare.webp', durationMs: 1400 },
  react_time_scramble_panic: { filename: 'react_time_scramble_panic.webp', durationMs: 1500 },
  react_victory_smug: { filename: 'react_victory_smug.webp', durationMs: 2400 },
  react_defeat_glitch: { filename: 'react_defeat_glitch.webp', durationMs: 2200 },
};

export const ALL_AVATAR_CLIP_FILENAMES: readonly string[] = [
  ...Object.values(IDLE_LOOP_CLIPS),
  ...Object.values(TALK_LOOP_CLIPS),
  ...Object.values(ONE_SHOT_REACTIONS).map((v) => v.filename),
];

export interface ShiroAvatarTextFx {
  shake: boolean;
  wave: boolean;
  glitch: boolean;
}

export interface ShiroAvatarSnapshot {
  clipId: string;
  filename: string;
  tier: number;
  facet: ShiroFacet;
  mouthShape: ShiroMouthShape;
  activeReaction: string;
  remainingReactionMs: number;
  inTalkHold: boolean;
  squashImpulse: number;
}

export function normalizeAvatarFacet(facet: string | undefined | null): ShiroFacet {
  const u = String(facet || 'TRICKSTER').trim().toUpperCase();
  if (u === 'COLD_PRODIGY' || u === 'YANDERE_BERSERK' || u === 'SLEEPY_DEREDERE' || u === 'TRICKSTER') {
    return u;
  }
  return 'TRICKSTER';
}

/** Deterministic 3200..5500ms blink interval from integer seed (exact PY <-> TS parity). */
export function computeBlinkIntervalMs(seed: number): number {
  const u = Math.imul(seed | 0, 1103515245) + 12345;
  const unsigned = u >>> 0;
  const span = AVATAR_BLINK_MAX_MS - AVATAR_BLINK_MIN_MS;
  return AVATAR_BLINK_MIN_MS + (unsigned % (span + 1));
}

export function detectFxFromText(text: string | undefined | null): ShiroAvatarTextFx {
  const s = String(text || '');
  return {
    shake: /\[shake\]/i.test(s),
    wave: /\[wave\]/i.test(s),
    glitch: /\[glitch\]/i.test(s),
  };
}

export function resolveReactionClipId(params: {
  eventKind?: string;
  tilt?: number;
  isMuzioGambit?: boolean;
}): ShiroReactionClipId | '' {
  const ev = String(params.eventKind || '').trim().toLowerCase();
  const tilt = Number(params.tilt || 0);
  if (ev === 'muzio_gambit' || ev === 'yandere_jumpscare' || params.isMuzioGambit || tilt >= 8.0) {
    if (
      ev === '' ||
      ev === 'muzio_gambit' ||
      ev === 'yandere_jumpscare' ||
      ev === 'yandere_spike' ||
      ev === 'bot_move' ||
      ev === 'gambit'
    ) {
      return 'react_yandere_jumpscare';
    }
  }
  if (ev === 'victory' || ev === 'bot_win' || ev === 'checkmate_win') return 'react_victory_smug';
  if (ev === 'defeat' || ev === 'bot_loss' || ev === 'checkmate_loss') return 'react_defeat_glitch';
  if (ev === 'time_scramble' || ev === 'low_clock' || ev === 'panic') return 'react_time_scramble_panic';
  if (ev === 'player_blunder' || ev === 'blunder' || ev === 'mistake' || ev === 'grudge_fail') {
    return 'react_player_blunder_taunt';
  }
  if (
    ev === 'brilliant' ||
    ev === 'gambit_brilliant' ||
    ev === 'great_move' ||
    ev === 'player_brilliant' ||
    ev === 'grudge_solve'
  ) {
    return 'react_gambit_brilliant';
  }
  return '';
}

export function resolveExpressionSticker(params: {
  facet?: string;
  mood?: string;
  isTalking?: boolean;
  isThinking?: boolean;
  isBlinking?: boolean;
  activeReaction?: string;
  text?: string;
}): string {
  const nf = normalizeAvatarFacet(params.facet);
  const m = String(params.mood || '').trim().toLowerCase();
  const rx = String(params.activeReaction || '').trim().toLowerCase();
  const t = String(params.text || '').trim().toLowerCase();

  if (rx === 'react_victory_smug' || rx === 'react_gambit_brilliant') {
    return SHIRO_STICKER_FILENAMES.smug_thumbs_up;
  }
  if (rx === 'react_player_blunder_taunt') return SHIRO_STICKER_FILENAMES.giggle;
  if (rx === 'react_yandere_jumpscare') return SHIRO_STICKER_FILENAMES.pout;
  if (rx === 'react_time_scramble_panic') return SHIRO_STICKER_FILENAMES.shocked;
  if (rx === 'react_defeat_glitch') return SHIRO_STICKER_FILENAMES.teary_sad;

  if (m === 'shocked') return SHIRO_STICKER_FILENAMES.shocked;
  if (m === 'teary' || m === 'sad') return SHIRO_STICKER_FILENAMES.teary_sad;
  if (m === 'shy' || m === 'blush') return SHIRO_STICKER_FILENAMES.shy_blush;
  if (m === 'confused') return SHIRO_STICKER_FILENAMES.confused;
  if (m === 'pout') return SHIRO_STICKER_FILENAMES.pout;

  if (params.isThinking) return SHIRO_STICKER_FILENAMES.thinking;

  if (params.isTalking) {
    if (t.includes('[hesitate]') || t.endsWith('?')) return SHIRO_STICKER_FILENAMES.confused;
    if (m === 'impressed' || m === 'smug') return SHIRO_STICKER_FILENAMES.smug_thumbs_up;
    if (m === 'yandere' || nf === 'YANDERE_BERSERK') return SHIRO_STICKER_FILENAMES.pout;
    if (m === 'focused' || nf === 'COLD_PRODIGY') return SHIRO_STICKER_FILENAMES.focused;
    if (m === 'sleepy' || nf === 'SLEEPY_DEREDERE') return SHIRO_STICKER_FILENAMES.shy_blush;
    return SHIRO_STICKER_FILENAMES.giggle;
  }

  if (m === 'impressed' || m === 'smug') return SHIRO_STICKER_FILENAMES.smug_thumbs_up;
  if (m === 'excited') return SHIRO_STICKER_FILENAMES.giggle;
  if (m === 'yandere') return SHIRO_STICKER_FILENAMES.pout;
  if (m === 'focused') return SHIRO_STICKER_FILENAMES.focused;
  if (m === 'sleepy') {
    return params.isBlinking ? SHIRO_STICKER_FILENAMES.dozing : SHIRO_STICKER_FILENAMES.sleepy_rest;
  }

  if (nf === 'SLEEPY_DEREDERE') {
    return params.isBlinking ? SHIRO_STICKER_FILENAMES.dozing : SHIRO_STICKER_FILENAMES.sleepy_rest;
  }
  if (nf === 'COLD_PRODIGY') return SHIRO_STICKER_FILENAMES.focused;
  if (nf === 'YANDERE_BERSERK') return SHIRO_STICKER_FILENAMES.pout;
  return SHIRO_STICKER_FILENAMES.warm_smile;
}

export function resolveMouthShape(isTalking: boolean, blipPulse = 0, elapsedMs = 0): ShiroMouthShape {
  if (!isTalking) return 'closed';
  const pulse = Math.max(0, Math.min(1, Number(blipPulse || 0)));
  if (pulse >= 0.65) return 'open';
  if (pulse >= 0.25) return 'half';
  const phase = Math.floor(Math.max(0, elapsedMs) / 95) % 4;
  if (phase === 1) return 'open';
  if (phase === 0 || phase === 2) return 'half';
  return 'closed';
}

export interface DynamicAvatarContext {
  facet: ShiroFacet;
  baseMood?: string;
  /** Evaluation from Shiro's own perspective in pawns (+ winning, - losing). */
  shiroEval?: number;
  /** Forced mate from Shiro's own perspective (+ Shiro mates, - Shiro gets mated). */
  shiroMate?: number | null;
  /** True when Shiro's king is currently in check. */
  shiroInCheck?: boolean;
  /** True when the player's king is currently in check. */
  playerInCheck?: boolean;
  /** Remaining clock seconds for Shiro. */
  shiroSecsLeft?: number;
  /** True while Shiro is computing her move. */
  isThinking?: boolean;
  /** True while Shiro's dialogue is actively streaming or typing. */
  isTalking?: boolean;
  /** Terminal game status relative to Shiro. */
  gameOutcome?: 'playing' | 'shiro_win' | 'shiro_loss' | 'draw';
  /** Classification symbol of the most recent move ('!!', '!', '??', '?', etc.). */
  lastMoveSym?: string | null;
  /** True if the most recent move was played by Shiro (false = player). */
  lastMoveByShiro?: boolean;
}

export interface ResolvedDynamicAvatarState {
  mood: string;
  reactionClipId: ShiroReactionClipId | '';
  stickerFile: string;
  contextTag:
    | 'game_win'
    | 'game_loss'
    | 'game_draw'
    | 'time_scramble'
    | 'check_pressure'
    | 'blunder_taunt'
    | 'self_blunder'
    | 'brilliant'
    | 'thinking'
    | 'winning_smug'
    | 'losing_worried'
    | 'check_attack'
    | 'idle';
}

/**
 * Context-aware dynamic expression resolver: guarantees Shiro's portrait reacts
 * smoothly to real-time match conditions instead of stalling on a static idle face.
 */
export function resolveDynamicAvatarState(ctx: DynamicAvatarContext): ResolvedDynamicAvatarState {
  const nf = normalizeAvatarFacet(ctx.facet);
  const shiroEval = Number.isFinite(ctx.shiroEval) ? Number(ctx.shiroEval) : 0;
  const shiroMate = ctx.shiroMate ?? null;
  const secsLeft = Number.isFinite(ctx.shiroSecsLeft) ? Number(ctx.shiroSecsLeft) : 180;
  const lastSym = (ctx.lastMoveSym || '').trim();
  const baseMood = String(ctx.baseMood || '').trim().toLowerCase();

  let mood = baseMood || (nf === 'YANDERE_BERSERK' ? 'yandere' : nf === 'COLD_PRODIGY' ? 'focused' : nf === 'SLEEPY_DEREDERE' ? 'sleepy' : 'playful');
  let reactionClipId: ShiroReactionClipId | '' = '';
  let contextTag: ResolvedDynamicAvatarState['contextTag'] = 'idle';

  if (ctx.gameOutcome === 'shiro_win') {
    mood = 'smug';
    reactionClipId = 'react_victory_smug';
    contextTag = 'game_win';
  } else if (ctx.gameOutcome === 'shiro_loss') {
    mood = 'teary';
    reactionClipId = 'react_defeat_glitch';
    contextTag = 'game_loss';
  } else if (ctx.gameOutcome === 'draw') {
    mood = 'confused';
    contextTag = 'game_draw';
  } else if (secsLeft > 0 && secsLeft <= 15) {
    mood = 'shocked';
    reactionClipId = 'react_time_scramble_panic';
    contextTag = 'time_scramble';
  } else if (ctx.shiroInCheck) {
    mood = shiroEval <= -1.0 ? 'shocked' : 'pout';
    reactionClipId = shiroEval <= -2.0 ? 'react_time_scramble_panic' : '';
    contextTag = 'check_pressure';
  } else if (lastSym === '??' || lastSym === '✖') {
    if (ctx.lastMoveByShiro) {
      mood = shiroEval <= -1.5 ? 'teary' : 'shocked';
      contextTag = 'self_blunder';
    } else {
      mood = nf === 'YANDERE_BERSERK' ? 'yandere' : 'excited';
      reactionClipId = 'react_player_blunder_taunt';
      contextTag = 'blunder_taunt';
    }
  } else if (lastSym === '!!' || lastSym === '!') {
    mood = 'impressed';
    reactionClipId = 'react_gambit_brilliant';
    contextTag = 'brilliant';
  } else if (ctx.playerInCheck && shiroEval >= 0.3) {
    mood = nf === 'YANDERE_BERSERK' ? 'yandere' : 'smug';
    contextTag = 'check_attack';
  } else if (ctx.isThinking) {
    mood = baseMood === 'yandere' ? 'yandere' : 'focused';
    contextTag = 'thinking';
  } else if ((shiroMate !== null && shiroMate > 0) || shiroEval >= 2.8) {
    mood = nf === 'YANDERE_BERSERK' ? 'yandere' : 'smug';
    contextTag = 'winning_smug';
  } else if ((shiroMate !== null && shiroMate < 0) || shiroEval <= -2.8) {
    mood = 'teary';
    contextTag = 'losing_worried';
  } else if (shiroEval <= -1.3) {
    mood = 'confused';
    contextTag = 'losing_worried';
  } else if (shiroEval >= 1.3 && !baseMood) {
    mood = 'excited';
    contextTag = 'winning_smug';
  }

  const stickerFile = resolveExpressionSticker({
    facet: nf,
    mood,
    isTalking: Boolean(ctx.isTalking),
    isThinking: Boolean(ctx.isThinking && contextTag === 'thinking'),
    activeReaction: reactionClipId,
  });

  return { mood, reactionClipId, stickerFile, contextTag };
}

export class ShiroAvatarDirector {
  facet: ShiroFacet;
  private isTalking = false;
  private talkHoldUntilMs = -1;
  private activeReaction: ShiroReactionClipId | '' = '';
  private reactionUntilMs = -1;
  private squashUntilMs = -1;

  constructor(initialFacet: string = 'TRICKSTER') {
    this.facet = normalizeAvatarFacet(initialFacet);
  }

  setFacet(facet: string, nowMs = 0): boolean {
    const nf = normalizeAvatarFacet(facet);
    if (nf !== this.facet) {
      this.facet = nf;
      this.squashUntilMs = Math.trunc(nowMs) + AVATAR_SQUASH_IMPULSE_MS;
      return true;
    }
    return false;
  }

  setTalking(active: boolean, nowMs = 0): void {
    const ts = Math.trunc(nowMs);
    if (active) {
      this.isTalking = true;
      this.talkHoldUntilMs = ts + AVATAR_TALK_HOLD_MS;
    } else {
      if (this.isTalking) {
        this.talkHoldUntilMs = Math.max(this.talkHoldUntilMs, ts + AVATAR_TALK_HOLD_MS);
      }
      this.isTalking = false;
    }
  }

  triggerReaction(reactionId: string, nowMs = 0): boolean {
    const key = String(reactionId || '').trim() as ShiroReactionClipId;
    const spec = ONE_SHOT_REACTIONS[key];
    if (!spec) return false;
    const ts = Math.trunc(nowMs);
    this.activeReaction = key;
    this.reactionUntilMs = ts + spec.durationMs;
    this.squashUntilMs = ts + AVATAR_SQUASH_IMPULSE_MS;
    return true;
  }

  clearReaction(): void {
    this.activeReaction = '';
    this.reactionUntilMs = -1;
  }

  step(nowMs = 0, blipPulse = 0): ShiroAvatarSnapshot {
    const ts = Math.trunc(nowMs);
    if (this.activeReaction && ts >= this.reactionUntilMs) {
      this.activeReaction = '';
      this.reactionUntilMs = -1;
    }

    const inTalkHold = !this.isTalking && ts < this.talkHoldUntilMs;
    const effectiveTalk = this.isTalking || inTalkHold;

    let squash = 0;
    if (ts < this.squashUntilMs) {
      squash = Math.max(0, Math.min(1, (this.squashUntilMs - ts) / AVATAR_SQUASH_IMPULSE_MS));
    }

    if (this.activeReaction) {
      const spec = ONE_SHOT_REACTIONS[this.activeReaction];
      const rem = Math.max(0, this.reactionUntilMs - ts);
      let mouth: ShiroMouthShape = resolveMouthShape(effectiveTalk, blipPulse, ts);
      if (this.activeReaction === 'react_yandere_jumpscare' || this.activeReaction === 'react_time_scramble_panic') {
        mouth = 'open';
      } else if (this.activeReaction === 'react_player_blunder_taunt' && !effectiveTalk) {
        mouth = 'half';
      }
      return {
        clipId: this.activeReaction,
        filename: spec.filename,
        tier: TIER_REACTION,
        facet: this.facet,
        mouthShape: mouth,
        activeReaction: this.activeReaction,
        remainingReactionMs: rem,
        inTalkHold,
        squashImpulse: Math.round(squash * 10000) / 10000,
      };
    }

    if (effectiveTalk) {
      return {
        clipId: `talk_${this.facet.toLowerCase()}`,
        filename: TALK_LOOP_CLIPS[this.facet],
        tier: TIER_TALK,
        facet: this.facet,
        mouthShape: resolveMouthShape(true, blipPulse, ts),
        activeReaction: '',
        remainingReactionMs: 0,
        inTalkHold,
        squashImpulse: Math.round(squash * 10000) / 10000,
      };
    }

    return {
      clipId: `idle_${this.facet.toLowerCase()}`,
      filename: IDLE_LOOP_CLIPS[this.facet],
      tier: TIER_IDLE,
      facet: this.facet,
      mouthShape: 'closed',
      activeReaction: '',
      remainingReactionMs: 0,
      inTalkHold: false,
      squashImpulse: Math.round(squash * 10000) / 10000,
    };
  }
}
