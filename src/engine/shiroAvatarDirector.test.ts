import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ALL_AVATAR_CLIP_FILENAMES,
  AVATAR_BLINK_MAX_MS,
  AVATAR_BLINK_MIN_MS,
  AVATAR_CLIP_COUNT,
  AVATAR_STICKER_COUNT,
  AVATAR_TALK_HOLD_MS,
  computeBlinkIntervalMs,
  detectFxFromText,
  resolveDynamicAvatarState,
  resolveExpressionSticker,
  resolveMouthShape,
  resolveReactionClipId,
  SHIRO_STICKER_FILENAMES,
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

test('Expression stickers map all 12 transparent PNGs across mood, thinking, talking, and reactions', () => {
  const allFiles = Object.values(SHIRO_STICKER_FILENAMES);
  assert.equal(allFiles.length, AVATAR_STICKER_COUNT);
  assert.equal(new Set(allFiles).size, 12);
  for (const fn of allFiles) {
    assert.ok(fn.endsWith('.png'), `Expected .png sticker, got ${fn}`);
  }

  assert.equal(resolveExpressionSticker({ facet: 'SLEEPY_DEREDERE' }), '01_sleepy_rest.png');
  assert.equal(resolveExpressionSticker({ facet: 'SLEEPY_DEREDERE', isBlinking: true }), '07_dozing.png');
  assert.equal(resolveExpressionSticker({ facet: 'TRICKSTER', isThinking: true }), '02_thinking.png');
  assert.equal(resolveExpressionSticker({ facet: 'TRICKSTER' }), '03_warm_smile.png');
  assert.equal(resolveExpressionSticker({ facet: 'TRICKSTER', isTalking: true }), '04_giggle.png');
  assert.equal(resolveExpressionSticker({ facet: 'TRICKSTER', mood: 'shocked' }), '05_shocked.png');
  assert.equal(
    resolveExpressionSticker({ facet: 'TRICKSTER', isTalking: true, text: 'Wait, really?' }),
    '06_confused.png'
  );
  assert.equal(
    resolveExpressionSticker({ facet: 'TRICKSTER', isTalking: true, text: '[HESITATE] Hmm' }),
    '06_confused.png'
  );
  assert.equal(
    resolveExpressionSticker({ facet: 'SLEEPY_DEREDERE', isTalking: true }),
    '08_shy_blush.png'
  );
  assert.equal(resolveExpressionSticker({ facet: 'YANDERE_BERSERK' }), '09_pout.png');
  assert.equal(
    resolveExpressionSticker({ facet: 'TRICKSTER', activeReaction: 'react_defeat_glitch' }),
    '10_teary_sad.png'
  );
  assert.equal(resolveExpressionSticker({ facet: 'COLD_PRODIGY' }), '11_focused.png');
  assert.equal(
    resolveExpressionSticker({ facet: 'TRICKSTER', activeReaction: 'react_gambit_brilliant' }),
    '12_smug_thumbs_up.png'
  );
  assert.equal(
    resolveExpressionSticker({ facet: 'TRICKSTER', mood: 'impressed' }),
    '12_smug_thumbs_up.png'
  );
});

test('resolveDynamicAvatarState dynamically switches expressions across live game contexts', () => {
  const win = resolveDynamicAvatarState({ facet: 'TRICKSTER', gameOutcome: 'shiro_win' });
  assert.equal(win.contextTag, 'game_win');
  assert.equal(win.reactionClipId, 'react_victory_smug');
  assert.equal(win.stickerFile, '12_smug_thumbs_up.png');

  const loss = resolveDynamicAvatarState({ facet: 'TRICKSTER', gameOutcome: 'shiro_loss' });
  assert.equal(loss.contextTag, 'game_loss');
  assert.equal(loss.reactionClipId, 'react_defeat_glitch');
  assert.equal(loss.stickerFile, '10_teary_sad.png');

  const panic = resolveDynamicAvatarState({ facet: 'TRICKSTER', shiroSecsLeft: 10 });
  assert.equal(panic.contextTag, 'time_scramble');
  assert.equal(panic.stickerFile, '05_shocked.png');

  const thinking = resolveDynamicAvatarState({ facet: 'TRICKSTER', isThinking: true });
  assert.equal(thinking.contextTag, 'thinking');
  assert.equal(thinking.stickerFile, '02_thinking.png');

  const winning = resolveDynamicAvatarState({ facet: 'TRICKSTER', shiroEval: 3.4 });
  assert.equal(winning.contextTag, 'winning_smug');
  assert.equal(winning.stickerFile, '12_smug_thumbs_up.png');

  const losing = resolveDynamicAvatarState({ facet: 'TRICKSTER', shiroEval: -1.9 });
  assert.equal(losing.contextTag, 'losing_worried');
  assert.equal(losing.stickerFile, '06_confused.png');

  const selfBlunder = resolveDynamicAvatarState({
    facet: 'TRICKSTER',
    lastMoveSym: '??',
    lastMoveByShiro: true,
    shiroEval: -2.2,
  });
  assert.equal(selfBlunder.contextTag, 'self_blunder');
  assert.equal(selfBlunder.stickerFile, '10_teary_sad.png');

  const playerBlunder = resolveDynamicAvatarState({
    facet: 'TRICKSTER',
    lastMoveSym: '??',
    lastMoveByShiro: false,
    shiroEval: 2.5,
  });
  assert.equal(playerBlunder.contextTag, 'blunder_taunt');
  assert.equal(playerBlunder.reactionClipId, 'react_player_blunder_taunt');
  assert.equal(playerBlunder.stickerFile, '04_giggle.png');
});
