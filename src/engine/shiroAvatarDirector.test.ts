import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ALL_AVATAR_CLIP_FILENAMES,
  AVATAR_BLINK_MAX_MS,
  AVATAR_BLINK_MIN_MS,
  AVATAR_CLIP_COUNT,
  AVATAR_TALK_HOLD_MS,
  computeBlinkIntervalMs,
  detectFxFromText,
  resolveMouthShape,
  resolveReactionClipId,
  ShiroAvatarDirector,
  TIER_IDLE,
  TIER_REACTION,
  TIER_TALK,
} from './shiroAvatarDirector';

test('ShiroAvatarDirector defines exactly 14 unique WebP clips', () => {
  assert.equal(ALL_AVATAR_CLIP_FILENAMES.length, AVATAR_CLIP_COUNT);
  assert.equal(new Set(ALL_AVATAR_CLIP_FILENAMES).size, 14);
  for (const fn of ALL_AVATAR_CLIP_FILENAMES) {
    assert.ok(fn.endsWith('.webp'), `Expected .webp clip, got ${fn}`);
  }
});

test('ShiroAvatarDirector enforces priority tiers and 220ms talk hold-frame', () => {
  const dir = new ShiroAvatarDirector('TRICKSTER');
  let snap = dir.step(0);
  assert.equal(snap.tier, TIER_IDLE);
  assert.equal(snap.filename, 'idle_trickster.webp');
  assert.equal(snap.mouthShape, 'closed');

  dir.setTalking(true, 100);
  snap = dir.step(150, 0.8);
  assert.equal(snap.tier, TIER_TALK);
  assert.equal(snap.filename, 'talk_trickster.webp');
  assert.equal(snap.mouthShape, 'open');

  // Stop talking -> remains in TALK_LOOP during 220ms hold-frame
  dir.setTalking(false, 200);
  snap = dir.step(200 + AVATAR_TALK_HOLD_MS - 10, 0.4);
  assert.equal(snap.tier, TIER_TALK);
  assert.equal(snap.inTalkHold, true);

  snap = dir.step(200 + AVATAR_TALK_HOLD_MS + 10, 0.4);
  assert.equal(snap.tier, TIER_IDLE);
  assert.equal(snap.inTalkHold, false);

  // One-shot reaction overrides TALK_LOOP and IDLE_LOOP
  dir.setTalking(true, 500);
  assert.equal(dir.triggerReaction('react_yandere_jumpscare', 500), true);
  snap = dir.step(700);
  assert.equal(snap.tier, TIER_REACTION);
  assert.equal(snap.clipId, 'react_yandere_jumpscare');
  assert.equal(snap.mouthShape, 'open');

  // After 1400ms jumpscare expires -> falls back to active TALK_LOOP
  snap = dir.step(500 + 1405);
  assert.equal(snap.tier, TIER_TALK);
});

test('Blink interval, reaction resolver, mouth visemes, and Katana FX tags', () => {
  for (let i = 1; i <= 50; i++) {
    const ms = computeBlinkIntervalMs(i * 31);
    assert.ok(ms >= AVATAR_BLINK_MIN_MS && ms <= AVATAR_BLINK_MAX_MS);
  }
  assert.equal(resolveReactionClipId({ eventKind: 'muzio_gambit' }), 'react_yandere_jumpscare');
  assert.equal(resolveReactionClipId({ eventKind: 'bot_move', tilt: 8.2 }), 'react_yandere_jumpscare');
  assert.equal(resolveReactionClipId({ eventKind: 'victory' }), 'react_victory_smug');
  assert.equal(resolveReactionClipId({ eventKind: 'defeat' }), 'react_defeat_glitch');
  assert.equal(resolveReactionClipId({ eventKind: 'time_scramble' }), 'react_time_scramble_panic');
  assert.equal(resolveReactionClipId({ eventKind: 'player_blunder' }), 'react_player_blunder_taunt');
  assert.equal(resolveReactionClipId({ eventKind: 'brilliant' }), 'react_gambit_brilliant');

  assert.equal(resolveMouthShape(false, 0.9, 100), 'closed');
  assert.equal(resolveMouthShape(true, 0.8, 100), 'open');
  assert.equal(resolveMouthShape(true, 0.4, 100), 'half');

  assert.deepEqual(detectFxFromText('[shake]NO![/shake] [glitch]bug[/glitch]'), {
    shake: true,
    wave: false,
    glitch: true,
  });
});
