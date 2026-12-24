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
export const AVATAR_TALK_HOLD_MS = 220;
export const AVATAR_BLINK_MIN_MS = 3200;
export const AVATAR_BLINK_MAX_MS = 5500;
export const AVATAR_BLINK_DURATION_MS = 120;
export const AVATAR_SQUASH_IMPULSE_MS = 260;
export const AVATAR_CLIP_COUNT = 14;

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
