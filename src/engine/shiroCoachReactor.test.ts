import assert from 'node:assert/strict';
import test from 'node:test';
import type { MoveClassification } from './chessCore';
import {
  buildInstantCoachReaction,
  buildPostGameMiniReview,
  detectPlayerMoveTriggers,
  isEndgamePosition,
  ShiroReactionCooldown,
} from './shiroCoachReactor';
import { buildShiroNimPayload, estimatePromptTokens } from './shiroTalkEngine';
import { SINGLE_TURN_TOKEN_CEILING } from './shiroFacetsPlan';

const makeClass = (sym: MoveClassification['sym'], accuracy = 85, epLoss = 0.02, cpLoss = 0.1): MoveClassification => ({
  sym,
  labelVi: sym,
  color: '#10B981',
  accuracy,
  epLoss,
  cpLoss,
});

test('detectPlayerMoveTriggers catches all 7 special events + quality badges', () => {
  const ep = detectPlayerMoveTriggers({
    move: { flags: 'ce', san: 'exd6' },
    legalCountBefore: 12,
    classification: makeClass('★'),
    moveNumber: 12,
    prevWasEndgame: false,
  });
  assert.equal(ep.primary, 'en_passant');
  assert.equal(ep.promptTag, 'en_passant');

  const castle = detectPlayerMoveTriggers({
    move: { flags: 'k', san: 'O-O' },
    legalCountBefore: 20,
    classification: makeClass('📖'),
    moveNumber: 6,
    prevWasEndgame: false,
  });
  assert.equal(castle.primary, 'castling');
  assert.ok(castle.all.includes('player_book'));

  const promo = detectPlayerMoveTriggers({
    move: { flags: 'p', san: 'a8=Q', promotion: 'q' },
    legalCountBefore: 5,
    classification: makeClass('!'),
    moveNumber: 40,
    prevWasEndgame: true,
  });
  assert.equal(promo.primary, 'promotion');

  const chk = detectPlayerMoveTriggers({
    move: { flags: 'n', san: 'Qh5+', isCheckAfter: true },
    legalCountBefore: 18,
    classification: makeClass('✓'),
    moveNumber: 8,
    prevWasEndgame: false,
  });
  assert.equal(chk.primary, 'player_gives_check');

  const forced = detectPlayerMoveTriggers({
    move: { flags: 'n', san: 'Kh1' },
    legalCountBefore: 1,
    classification: makeClass('□'),
    moveNumber: 18,
    prevWasEndgame: false,
  });
  assert.equal(forced.primary, 'player_forced_move');

  const eg = detectPlayerMoveTriggers({
    move: { flags: 'c', san: 'Qxd8' },
    fenAfter: '4k3/8/8/8/8/8/4R3/4K3 w - - 0 30',
    legalCountBefore: 15,
    classification: makeClass('★'),
    moveNumber: 30,
    prevWasEndgame: false,
  });
  assert.equal(eg.isEndgameNow, true);
  assert.equal(eg.primary, 'enter_endgame');

  const m50 = detectPlayerMoveTriggers({
    move: { flags: 'n', san: 'Ke4' },
    legalCountBefore: 6,
    classification: makeClass('👍'),
    moveNumber: 51,
    prevWasEndgame: true,
    alreadyCelebratedMarathon50: false,
  });
  assert.equal(m50.primary, 'marathon_50_moves');
  assert.equal(m50.isMarathon50Now, true);

  const brill = detectPlayerMoveTriggers({
    move: { flags: 'n', san: 'Rxf7+', isCheckAfter: true },
    legalCountBefore: 18,
    classification: makeClass('!!', 100),
    moveNumber: 19,
    prevWasEndgame: false,
  });
  assert.equal(brill.primary, 'player_brilliant');

  const blun = detectPlayerMoveTriggers({
    move: { flags: 'n', san: 'Qd5' },
    legalCountBefore: 24,
    classification: makeClass('??', 10, 0.45, 7.5),
    moveNumber: 4,
    prevWasEndgame: false,
  });
  assert.equal(blun.primary, 'player_blunder');
  assert.equal(blun.promptTag, 'player_??');
});

test('isEndgamePosition detects queens-off and low material', () => {
  assert.equal(isEndgamePosition('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'), false);
  assert.equal(isEndgamePosition('4k3/8/8/8/8/8/4R3/4K3 w - - 0 35'), true);
});

test('anti-incessant cooldown throttles low-impact chatter while letting high-impact peaks through', () => {
  const cd = new ShiroReactionCooldown(2, 6500);
  const r1 = buildInstantCoachReaction({
    trigger: 'castling',
    classification: makeClass('★'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 5,
    nowMs: 10_000,
  });
  assert.equal(r1.throttled, false);
  assert.ok(r1.bubbleText.length > 0);

  const r2 = buildInstantCoachReaction({
    trigger: 'player_inaccuracy',
    classification: makeClass('?!'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 6,
    nowMs: 12_000,
  });
  assert.equal(r2.throttled, true);
  assert.equal(r2.bubbleText, '');
  assert.equal(r2.badgeSym, '?!');

  const r3 = buildInstantCoachReaction({
    trigger: 'player_gives_check',
    classification: makeClass('!'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 6,
    nowMs: 12_500,
  });
  assert.equal(r3.throttled, false);
  assert.equal(r3.avatarMood, 'shocked');
  assert.ok(r3.bubbleText.length > 0);
});

test('COLD_PRODIGY strips all emojis/cute symbols in trigger reactions and mini review', () => {
  const cd = new ShiroReactionCooldown();
  const r = buildInstantCoachReaction({
    trigger: 'player_blunder',
    classification: makeClass('??', 10, 0.5, 8),
    facet: 'COLD_PRODIGY',
    lang: 'en',
    cooldown: cd,
    moveNumber: 4,
    nowMs: 1000,
  });
  assert.equal(/[~♡♥☆★♪♫♬ㅠㅠㅜㅜ]/.test(r.bubbleText), false);

  const rev = buildPostGameMiniReview({
    moveHistory: [
      { ply: 1, moveNumber: 4, color: 'w', san: 'Qh5', classification: makeClass('!!', 99, 0.0, 0.0) },
      { ply: 2, moveNumber: 4, color: 'b', san: 'g6', classification: makeClass('??', 12, 0.42, 6.2) },
    ],
    playerColor: 'w',
    outcome: 'win',
    playerAccuracy: 94,
    botAccuracy: 52,
    facet: 'COLD_PRODIGY',
    lang: 'en',
  });
  assert.equal(/[~♡♥☆★♪♫♬ㅠㅠㅜㅜ]/.test(rev.summaryText), false);
  assert.equal(rev.bestMoment?.san, 'Qh5');
  assert.equal(rev.turningPoint?.san, 'g6');

  const onlyBlunder = buildPostGameMiniReview({
    moveHistory: [
      { ply: 1, moveNumber: 4, color: 'w', san: 'Qd5', classification: makeClass('??', 8, 0.48, 8.5) },
    ],
    playerColor: 'w',
    outcome: 'loss',
    playerAccuracy: 8,
    botAccuracy: 100,
    facet: 'TRICKSTER',
    lang: 'en',
  });
  assert.equal(onlyBlunder.bestMoment, null);
  assert.equal(onlyBlunder.turningPoint?.san, 'Qd5');
});

test('Qwen4 single-turn EN payload with TRG tag stays strictly under 220 tokens', () => {
  const payload = buildShiroNimPayload({
    moodLabel: 'Trickster',
    tilt: 2,
    confidence: 6,
    fatigue: 1,
    evalText: '+0.9',
    facet: 'TRICKSTER',
    planStatus: 'SNAP',
    playerTriggerTag: 'player_check',
    boardFact: 'Queen->h5 | cap:none | check:yes | tactic:none',
    ifLine: 'Move: Queen moves, check. If-Plan: if opponent Pawn moves, then Queen takes.',
    chatLanguage: 'en',
  });
  const toks = estimatePromptTokens(payload);
  assert.ok(toks < SINGLE_TURN_TOKEN_CEILING, `Expected < ${SINGLE_TURN_TOKEN_CEILING}, got ${toks}`);
  assert.ok(payload.messages[payload.messages.length - 1].content.includes('TRG:player_check'));
});

test('high-salience signals trigger shouldCallLlm in coach reactor without spamming quiet moves', () => {
  const cd = new ShiroReactionCooldown(2, 6500);
  const quiet = buildInstantCoachReaction({
    trigger: null,
    classification: makeClass('👍'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 2,
    nowMs: 1000,
    evalSwing: 0.2,
    quietMovesSinceLastTalk: 1,
  });
  assert.equal(quiet.shouldCallLlm, false);

  const swing = buildInstantCoachReaction({
    trigger: null,
    classification: makeClass('✓'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 3,
    nowMs: 2000,
    evalSwing: 1.05,
  });
  assert.equal(swing.shouldCallLlm, true);

  const facetShift = buildInstantCoachReaction({
    trigger: null,
    classification: makeClass('👍'),
    facet: 'YANDERE_BERSERK',
    lang: 'en',
    cooldown: cd,
    moveNumber: 4,
    nowMs: 3000,
    facetSwitched: true,
    yandereSpike: true,
  });
  assert.equal(facetShift.shouldCallLlm, true);

  const periodic = buildInstantCoachReaction({
    trigger: null,
    classification: makeClass('👍'),
    facet: 'TRICKSTER',
    lang: 'en',
    cooldown: cd,
    moveNumber: 8,
    nowMs: 9000,
    quietMovesSinceLastTalk: 4,
  });
  assert.equal(periodic.shouldCallLlm, true);
});

