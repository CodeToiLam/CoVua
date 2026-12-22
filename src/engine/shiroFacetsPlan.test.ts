import assert from 'node:assert/strict';
import test from 'node:test';
import {
  MAX_PLAN_PLY,
  FACET_HYSTERESIS_MOVES,
  PLAN_DISRUPTED_PAUSE_MIN_S,
  PLAN_DISRUPTED_PAUSE_MAX_S,
  SINGLE_TURN_TOKEN_CEILING,
  FacetController,
  buildGreedyShortPlan,
  evaluatePlanContinuity,
  sanitizeFacetText,
  translateIfLineEn,
  computeDailyMoodSeed,
} from './shiroFacetsPlan';
import {
  buildShiroNimPayload,
  buildOfflineShiroReply,
  estimatePromptTokens,
} from './shiroTalkEngine';

test('Short-Horizon Plan: greedy 1-line rollout is strictly capped <= 3 plies even when maxPly=10', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const plan = buildGreedyShortPlan({
    fen: startFen,
    firstMove: 'e2e4',
    maxPly: 10,
    currentEval: 0.4,
    moveHistoryUci: [],
  });
  assert.ok(plan.steps.length >= 1 && plan.steps.length <= MAX_PLAN_PLY);
  assert.equal(plan.steps.length, 3);
  assert.equal(plan.steps[0].side, 'bot');
  assert.equal(plan.steps[1].side, 'opp');
  assert.equal(plan.steps[2].side, 'bot');
  assert.ok(plan.expectedOppUci.length >= 4);
  assert.ok(plan.followupBotUci.length >= 4);
});

test('Opportunity Override immediately cancels old plan when opponent hangs a Queen or huge blunder', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const plan = buildGreedyShortPlan({
    fen: startFen,
    firstMove: 'e2e4',
    maxPly: 3,
    currentEval: 0.2,
  });

  // Case A: Opponent hangs Queen (oppHungMajor=true) even if they played the "expected" move
  const resMajor = evaluatePlanContinuity({
    plan,
    oppMoveUci: plan.expectedOppUci,
    isFollowupLegal: true,
    followupEval: 9.0,
    oppEvalJump: 0.0,
    oppHungMajor: true,
  });
  assert.equal(resMajor.status, 'OPPORTUNITY_OVERRIDE');
  assert.equal(resMajor.keepPlan, false);
  assert.equal(resMajor.extraPauseSec, 0);

  // Case B: Eval jump >= 1.8 pawns cancels plan immediately
  const resJump = evaluatePlanContinuity({
    plan,
    oppMoveUci: 'a7a6',
    isFollowupLegal: true,
    followupEval: 2.5,
    oppEvalJump: 2.1,
    oppHungMajor: false,
  });
  assert.equal(resJump.status, 'OPPORTUNITY_OVERRIDE');
  assert.equal(resJump.keepPlan, false);
});

test('Plan Disrupted triggers +0.9..1.4s pause; expected safe reply returns SNAP fast tempo', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const plan = buildGreedyShortPlan({
    fen: startFen,
    firstMove: 'e2e4',
    maxPly: 3,
    currentEval: 0.5,
  });

  const snap = evaluatePlanContinuity({
    plan,
    oppMoveUci: plan.expectedOppUci,
    isFollowupLegal: true,
    followupEval: 0.4,
    oppEvalJump: 0.0,
  });
  assert.equal(snap.status, 'SNAP');
  assert.equal(snap.keepPlan, true);
  assert.ok(snap.tempoMult < 0.8);

  const disrupted = evaluatePlanContinuity({
    plan,
    oppMoveUci: 'h7h6',
    isFollowupLegal: true,
    followupEval: 0.3,
    oppEvalJump: 0.0,
    rng: () => 0.5,
  });
  assert.equal(disrupted.status, 'DISRUPTED');
  assert.equal(disrupted.keepPlan, false);
  assert.ok(
    disrupted.extraPauseSec >= PLAN_DISRUPTED_PAUSE_MIN_S &&
      disrupted.extraPauseSec <= PLAN_DISRUPTED_PAUSE_MAX_S
  );
});

test('Hysteresis Lock holds facet >= 4 Shiro moves, while emergency YANDERE_BERSERK spike bypasses immediately', () => {
  const ctrl = new FacetController('TRICKSTER', FACET_HYSTERESIS_MOVES);

  // Move 1: enters TRICKSTER hold (1/4)
  const s1 = ctrl.update({ cortisol: 0.2, hour: 14, dailySeed: 0.5 });
  assert.equal(s1.facet, 'TRICKSTER');
  assert.equal(s1.movesHeld, 1);

  // Moves 2 & 3: high cortisol requests COLD_PRODIGY, MUST stay locked on TRICKSTER
  const s2 = ctrl.update({ cortisol: 0.9, hour: 14, dailySeed: 0.5 });
  assert.equal(s2.facet, 'TRICKSTER');
  assert.equal(s2.locked, true);
  const s3 = ctrl.update({ cortisol: 0.9, hour: 14, dailySeed: 0.5 });
  assert.equal(s3.facet, 'TRICKSTER');
  assert.equal(s3.locked, true);

  // Move 4: still holding (4/4 reaches threshold after increment)
  const s4 = ctrl.update({ cortisol: 0.9, hour: 14, dailySeed: 0.5 });
  assert.equal(s4.facet, 'TRICKSTER');
  assert.equal(s4.movesHeld, 4);

  // Move 5: lock elapsed -> switches to COLD_PRODIGY cleanly
  const s5 = ctrl.update({ cortisol: 0.9, hour: 14, dailySeed: 0.5 });
  assert.equal(s5.facet, 'COLD_PRODIGY');
  assert.equal(s5.switched, true);
  assert.equal(s5.movesHeld, 1);

  // Move 6: emergency Yandere Spike bypasses COLD_PRODIGY lock IMMEDIATELY!
  const s6 = ctrl.update({ yandereSpike: true, cortisol: 0.9, hour: 14, dailySeed: 0.5 });
  assert.equal(s6.facet, 'YANDERE_BERSERK');
  assert.equal(s6.bypassedLock, true);
  assert.equal(s6.movesHeld, 1);

  // Daily mood seed is deterministic in [0, 1)
  const d1 = computeDailyMoodSeed('2026-12-21');
  const d2 = computeDailyMoodSeed('2026-12-21');
  assert.equal(d1, d2);
  assert.ok(d1 >= 0 && d1 < 1);
});

test('COLD_PRODIGY strips 100% of emojis and cute characters (~, ♡, ☆, ㅠㅠ)', () => {
  const dirty = 'Take the juicer, senpai~ ♡ ☆ ㅠㅠ 🔪 😈 Nice tempo!';
  const clean = sanitizeFacetText(dirty, 'COLD_PRODIGY');
  assert.ok(!/[~♡♥☆★♪♫♬ㅠㅠㅜㅜ🔪😈]/.test(clean), `Expected zero cute/emoji chars, got: ${clean}`);
  assert.ok(clean.includes('Take the juicer, senpai'));
  assert.ok(clean.includes('Nice tempo!'));

  // Offline replies under COLD_PRODIGY must also have zero emojis/cute chars
  for (const status of ['NONE', 'SNAP', 'DISRUPTED', 'OPPORTUNITY_OVERRIDE'] as const) {
    const line = buildOfflineShiroReply({
      tilt: 8.5,
      confidence: 5,
      fatigue: 2,
      isMoveContext: true,
      facet: 'COLD_PRODIGY',
      planStatus: status,
      chatLanguage: 'en',
    });
    assert.ok(!/[~♡♥☆★♪♫♬ㅠㅠㅜㅜ🔪😈🌸]/.test(line), `COLD_PRODIGY leaked emoji in "${line}"`);
  }
});

test('Streamer If-Line translator uses piece names (no raw UCI) and explicit hypothetical If-Plan framing', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const plan = buildGreedyShortPlan({
    fen: startFen,
    firstMove: 'g1f3',
    maxPly: 3,
    currentEval: 0.3,
  });
  const ifLine = translateIfLineEn('Knight→f3 | cap:none', plan);
  assert.ok(ifLine.includes('If-Plan: if opponent'), `Expected hypothetical framing, got: ${ifLine}`);
  assert.ok(!/\b[a-h][1-8][a-h][1-8]\b/i.test(ifLine), `Raw UCI leaked into If-Line: ${ifLine}`);
  assert.ok(/Knight|Pawn|Bishop|Rook|Queen|King/.test(ifLine));
});

test('Qwen4 EN single-turn prompt stays strictly < 220 tokens and Move-60 multi-turn <= 1150 tokens', () => {
  const singlePayload = buildShiroNimPayload({
    moodLabel: 'Trickster',
    tilt: 2,
    confidence: 6,
    fatigue: 1,
    evalText: '+0.8',
    facet: 'TRICKSTER',
    planStatus: 'SNAP',
    boardFact: 'Knight→f3 | cap:none | check:none | tactic:none',
    ifLine: 'Move: Knight moves. If-Plan: if opponent Pawn moves, then Bishop moves.',
    userMessage: 'why did you play that?',
    chatLanguage: 'en',
  });
  const singleTokens = estimatePromptTokens(singlePayload);
  assert.ok(
    singleTokens < SINGLE_TURN_TOKEN_CEILING,
    `Single-turn EN prompt exceeded <${SINGLE_TURN_TOKEN_CEILING} tokens: got ${singleTokens}`
  );

  // Move-60 stress test with 6 history turns
  const history = Array.from({ length: 6 }, (_, i) => ({
    role: (i % 2 === 0 ? 'user' : 'assistant') as 'user' | 'assistant',
    content: 'x'.repeat(140),
  }));
  const multiPayload = buildShiroNimPayload({
    moodLabel: 'Cold Prodigy',
    tilt: 4,
    confidence: 5,
    fatigue: 3,
    evalText: '-0.4',
    facet: 'COLD_PRODIGY',
    planStatus: 'DISRUPTED',
    eventFlag: 'SWEET_TRAP',
    maiaTrapProb: 0.38,
    evalDrop: 1.9,
    memoryTier: 'FADING_MEMORY',
    memoryRetention: 0.35,
    boardFact: 'Bishop→c4 | cap:Pawn | check:yes | tactic:fork',
    ifLine: 'Move: Bishop takes, check. If-Plan: if opponent King moves, then Queen takes.',
    userMessage: 'y'.repeat(140),
    recentHistory: history,
    chatLanguage: 'en',
  });
  const multiTokens = estimatePromptTokens(multiPayload);
  assert.ok(multiTokens <= 1150, `Move-60 multi-turn prompt exceeded 1150 tokens: got ${multiTokens}`);
});
