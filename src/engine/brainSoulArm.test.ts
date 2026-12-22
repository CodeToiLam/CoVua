import test from 'node:test';
import assert from 'node:assert/strict';
import { Chess } from 'chess.js';
import {
  GAMBIT_BOOK_SUMMARY,
  EXPLOIT_BIAS_MAX_CAP,
  applyPlayerReaction,
  buildArmCommand,
  buildMilestoneTag,
  classifyMuscleMemory,
  computeAccuracyCeilingTempBump,
  computeAttentionFatigueCost,
  computeOpponentExploitBias,
  createInitialBrainSoulState,
  createInitialGambitWeights,
  createInitialOpponentWeaknesses,
  decayGambitWeights,
  detectHumanTouchDrift,
  ebbinghausRetention,
  finalizeGameBrainSoul,
  getCuteMoodDisplay,
  inferGambitBranchKey,
  isFailsafeCorner,
  isPointInBoardBbox,
  loadBrainSoulState,
  normalizeFenKey,
  pickContextualBark,
  recordOpponentWeakness,
  selectHumanFixMove,
  selectWorstMistakes,
  shouldSaltyPivotOpening,
  updateAdaptiveGambitWeight,
  updateStabilityOnRehit,
  verifyVisionSanity,
} from './brainSoulArm';
import { computeMuscleMemoryCursorProfile } from './sigmaDriftCursor';
import { isQueenTradeOffer, scoreGambitKingHuntBias } from './chessCore';

test('Ebbinghaus retention decays over games and strengthens on re-hit', () => {
  assert.equal(ebbinghausRetention(0, 6), 1);
  const r6 = ebbinghausRetention(6, 6);
  const r18 = ebbinghausRetention(18, 6);
  assert.ok(r6 > r18);
  const stronger = updateStabilityOnRehit(6, 2);
  assert.ok(stronger > 6);
  assert.ok(ebbinghausRetention(6, stronger) > r6);
});

test('normalizeFenKey strips halfmove and fullmove counters', () => {
  const fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4';
  assert.equal(
    normalizeFenKey(fen),
    'r1bqkb1r/pppp1ppp/2n2n2/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq -'
  );
});

test('selectWorstMistakes keeps at most 2 mistakes with epLoss >= 0.08', () => {
  const picked = selectWorstMistakes([
    { fenKey: 'k1 w - -', phase: 'opening', badMove: 'a2a3', humanFixMove: 'e2e4', motifTag: 'opening', epLoss: 0.04 },
    { fenKey: 'k2 w - -', phase: 'middlegame', badMove: 'f3g5', humanFixMove: 'd2d3', motifTag: 'fork_double_attack', epLoss: 0.15 },
    { fenKey: 'k3 w - -', phase: 'endgame', badMove: 'g1f1', humanFixMove: 'd1d7', motifTag: 'back_rank', epLoss: 0.24 },
    { fenKey: 'k4 w - -', phase: 'middlegame', badMove: 'h2h3', humanFixMove: 'e1g1', motifTag: 'king_safety', epLoss: 0.11 },
  ]);
  assert.equal(picked.length, 2);
  assert.equal(picked[0].badMove, 'g1f1');
  assert.equal(picked[1].badMove, 'f3g5');
});

test('Maia Top-K filter refuses ultra-low-prob engine move', () => {
  const fix = selectHumanFixMove(
    { d2d3: 0.35, b1c3: 0.27, e1g1: 0.18, f3g5: 0.12, h2h3: 0.05, a2a4: 0.004 },
    { d2d3: 0.18, b1c3: 0.15, e1g1: 0.11, f3g5: -0.5, h2h3: 0.05, a2a4: 0.99 },
    'f3g5'
  );
  assert.ok(['d2d3', 'b1c3', 'e1g1'].includes(fix));
  assert.notEqual(fix, 'a2a4');
});

test('Accuracy ceiling and attention trade-off behave within bounds', () => {
  assert.equal(computeAccuracyCeilingTempBump([82, 85, 86, 84]), 0);
  const bump = computeAccuracyCeilingTempBump([92, 94, 93, 95]);
  assert.ok(bump > 0 && bump <= 0.22);
  assert.ok(computeAttentionFatigueCost('middlegame', true) > computeAttentionFatigueCost('opening', true));
  assert.equal(computeAttentionFatigueCost('middlegame', false), 0);
});

test('3 quick reaction buttons update mood, Autopilot, Yandere, and draw response', () => {
  const initial = createInitialBrainSoulState();

  // 1. [🍬 Xoa đầu khen] -> -2.0 tilt, +2.2 confidence, Autopilot when >= 8.0
  const boosted = {
    ...initial,
    soul: { ...initial.soul, tilt: 3.0, confidence: 6.5 },
  };
  const pat = applyPlayerReaction(boosted, 'pat', { rng: () => 0.1 });
  assert.ok(Math.abs(pat.nextState.soul.tilt - 1.0) < 0.05);
  assert.ok(Math.abs(pat.nextState.soul.confidence - 8.7) < 0.05);
  assert.equal(pat.isAutopilot, true);
  assert.equal(pat.isYandere, false);
  assert.ok(pat.barkText.length > 0);

  // 2. [😜 Chọc quê bé] -> +2.0 base (+0.5 after own blunder)
  const tease = applyPlayerReaction(initial, 'tease', { recentSelfBlunder: true, rng: () => 0.1 });
  assert.ok(Math.abs(tease.nextState.soul.tilt - (initial.soul.tilt + 2.5)) < 0.05);
  assert.ok(tease.barkText.length > 0);

  // Push into Yandere (>= 7.0)
  const nearYandere = {
    ...initial,
    soul: { ...initial.soul, tilt: 5.5, confidence: 6.0 },
  };
  const yandereRes = applyPlayerReaction(nearYandere, 'tease', { rng: () => 0.1 });
  assert.equal(yandereRes.isYandere, true);
  assert.equal(yandereRes.isAutopilot, false);

  // Compat: hurry still supported
  const hurry = applyPlayerReaction(tease.nextState, 'hurry', { rng: () => 0.2 });
  assert.equal(hurry.hurryNextMove, true);
  assert.ok(hurry.nextState.soul.tilt > tease.nextState.soul.tilt);

  // 3. [🏳️ Xin bé tha (Hòa)]
  const stubborn = {
    ...initial,
    soul: { ...initial.soul, tilt: 8.5, fatigue: 1.0 },
  };
  assert.equal(applyPlayerReaction(stubborn, 'offer_draw', { myEval: -1.0 }).acceptedDraw, false);

  const winning = {
    ...initial,
    soul: { ...initial.soul, tilt: 1.0, fatigue: 8.0 },
  };
  assert.equal(applyPlayerReaction(winning, 'offer_draw', { myEval: 1.6 }).acceptedDraw, false);

  const tired = {
    ...initial,
    soul: { ...initial.soul, tilt: 0.5, fatigue: 8.0 },
  };
  assert.equal(applyPlayerReaction(tired, 'offer_draw', { myEval: -1.0 }).acceptedDraw, true);

  const fastBark = pickContextualBark('predator', initial.soul, 12, 10, () => 0.0);
  assert.ok(fastBark.text.length <= 20);
  assert.ok(fastBark.typingSec <= 0.3);
});

test('getCuteMoodDisplay returns all 4 Anime mood labels and GAMBIT_BOOK_SUMMARY is populated', () => {
  const base = createInitialBrainSoulState().soul;
  assert.equal(getCuteMoodDisplay({ ...base, tilt: 1, confidence: 5 }).labelVi, '🌸 Ngọt ngào rình mồi');
  assert.equal(getCuteMoodDisplay({ ...base, tilt: 1, confidence: 5 }, { isGambitHunt: true }).labelVi, '😈 Hihi Săn Vua~ ♡');
  assert.equal(getCuteMoodDisplay({ ...base, tilt: 1, confidence: 5 }, { isAfterBlunder: true }).labelVi, '🥺 Trượt tay xíu thôi mà...');
  assert.equal(getCuteMoodDisplay({ ...base, tilt: 7.5, confidence: 9 }, { isAfterBlunder: true }).labelVi, '🔪 Yandere Khô Máu ♡');

  assert.equal(GAMBIT_BOOK_SUMMARY.white.length, 2);
  assert.equal(GAMBIT_BOOK_SUMMARY.black.length, 2);
  assert.ok(GAMBIT_BOOK_SUMMARY.white[0].includes("King's Gambit"));
  assert.ok(GAMBIT_BOOK_SUMMARY.white[1].includes('Smith-Morra'));
  assert.ok(GAMBIT_BOOK_SUMMARY.black[0].includes('Stafford'));
  assert.ok(GAMBIT_BOOK_SUMMARY.black[1].includes('Budapest'));
  assert.ok(GAMBIT_BOOK_SUMMARY.saltyPivotBark.includes('đổi vị xíu thôi~'));

  // Salty pivot only fires at move 3-4 when losing streak >= 2 AND opening penalty active
  assert.equal(shouldSaltyPivotOpening({ moveNumber: 3, lossStreak: 0, hasOpeningMemoryPenalty: true }), false);
  assert.equal(shouldSaltyPivotOpening({ moveNumber: 3, lossStreak: 3, hasOpeningMemoryPenalty: false }), false);
  assert.equal(shouldSaltyPivotOpening({ moveNumber: 2, lossStreak: 3, hasOpeningMemoryPenalty: true }), false);
  assert.equal(shouldSaltyPivotOpening({ moveNumber: 3, lossStreak: 2, hasOpeningMemoryPenalty: true }), true);
  assert.equal(shouldSaltyPivotOpening({ moveNumber: 4, lossStreak: 2, hasOpeningMemoryPenalty: false, openingWeightMult: 0.5 }), true);
});

test('isQueenTradeOffer and scoreGambitKingHuntBias favor gambit/checks and penalize queen trades', () => {
  // Position where queens face each other on d-file with many pieces left
  const qTradePos = new Chess('rnb1kbnr/ppp2ppp/4p3/3q4/3Q4/2N5/PPP2PPP/R1B1KBNR w KQkq - 0 5');
  const qTradeMove = qTradePos.moves({ verbose: true }).find((m) => m.piece === 'q' && m.captured === 'q');
  assert.ok(qTradeMove);
  assert.equal(isQueenTradeOffer(qTradePos, qTradeMove), true);

  const pen = scoreGambitKingHuntBias({
    chess: qTradePos,
    move: qTradeMove,
    myEval: 0.2,
    bestEval: 0.2,
    tilt: 2,
    confidence: 5,
  });
  assert.ok(pen.bonus < 0);

  // King's Gambit position: White offering f4 pawn
  const kgPos = new Chess('rnbqkbnr/pppp1ppp/8/4p3/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2');
  const f4Move = kgPos.moves({ verbose: true }).find((m) => m.san === 'f4');
  assert.ok(f4Move);
  const kgBias = scoreGambitKingHuntBias({
    chess: kgPos,
    move: f4Move,
    myEval: 0.0,
    bestEval: 0.4,
    tilt: 3,
    confidence: 5,
  });
  assert.ok(kgBias.bonus > 0);
  assert.equal(kgBias.isGambitOrHunt, true);

  // Autopilot (confidence >= 8) damps bonus compared to Yandere/normal
  const yandereSac = scoreGambitKingHuntBias({
    chess: kgPos,
    move: f4Move,
    myEval: 0.0,
    bestEval: 0.4,
    isSoundSac: true,
    tilt: 8.5,
    confidence: 5,
  });
  const autopilotSac = scoreGambitKingHuntBias({
    chess: kgPos,
    move: f4Move,
    myEval: 0.0,
    bestEval: 0.4,
    isSoundSac: true,
    tilt: 2,
    confidence: 9,
  });
  assert.ok(yandereSac.bonus > autopilotSac.bonus);
});

test('finalizeGameBrainSoul carries tilt over on loss and builds ArmCommand styles', () => {
  const s0 = createInitialBrainSoulState();
  const s1 = finalizeGameBrainSoul(s0, 'loss', 83, [
    { fenKey: 'new_fen w - -', phase: 'middlegame', badMove: 'e5d4', humanFixMove: 'f6e4', motifTag: 'king_safety', epLoss: 0.16 },
  ]);
  assert.ok(s1.soul.tilt > s0.soul.tilt);
  assert.ok(s1.soul.fatigue > s0.soul.fatigue);
  assert.equal(s1.currentGameId, s0.currentGameId + 1);

  const shock = buildArmCommand({
    move: 'e2e4',
    baseDelaySec: 0.5,
    isPostBlunderShock: true,
    tilt: 2,
    rng: () => 0.5,
  });
  assert.equal(shock.cursorStyle, 'post_blunder_shock');
  assert.ok(shock.preDelaySec >= 2.5 && shock.preDelaySec <= 3.5);

  const dt = buildArmCommand({
    move: 'd2d3',
    temptedBadMove: 'f3g5',
    baseDelaySec: 0.4,
    isMemoryAvoid: true,
    tilt: 2,
    rng: () => 0.5,
  });
  assert.equal(dt.cursorStyle, 'memory_double_take');
  assert.ok(dt.preDelaySec >= 0.7 && dt.preDelaySec <= 1.15);

  const flick = buildArmCommand({
    move: 'e4e5',
    baseDelaySec: 1.8,
    tilt: 8.5,
    rng: () => 0.5,
  });
  assert.equal(flick.cursorStyle, 'tilted_flick');
  assert.ok(flick.preDelaySec >= 0.2 && flick.preDelaySec <= 0.5);
});

test('4-Layer Safety Locks catch corner (0,0), >25px drift, out-of-ROI clicks, and >4 vision mismatch', () => {
  assert.equal(isFailsafeCorner(0, 0), true);
  assert.equal(isFailsafeCorner(120, 120), false);
  assert.equal(detectHumanTouchDrift({ x: 115, y: 100 }, { x: 100, y: 100 }), false);
  assert.equal(detectHumanTouchDrift({ x: 126, y: 100 }, { x: 100, y: 100 }), true);

  const roi = { left: 100, top: 100, width: 512, height: 512 };
  assert.equal(isPointInBoardBbox(200, 200, roi), true);
  assert.equal(isPointInBoardBbox(40, 200, roi), false);

  const base = Array<string>(64).fill('.');
  base[0] = 'r';
  assert.equal(verifyVisionSanity(base, [...base]).ok, true);
  const bad = [...base];
  for (let i = 10; i < 16; i += 1) bad[i] = 'P';
  const res = verifyVisionSanity(bad, base);
  assert.equal(res.ok, false);
  assert.equal(res.mismatch, 6);
});

test('Unified Cognitive Loop: all 4 neural links, SigmaDrift muscle memory, and legacy 4.1 migration', () => {
  // Link 1: bounded opponent exploit bias (<= 0.28)
  let weak = createInitialOpponentWeaknesses();
  weak = recordOpponentWeakness(weak, 'pin', 'kings_gambit', 3);
  weak = recordOpponentWeakness(weak, 'pin', 'kings_gambit', 4);
  weak = recordOpponentWeakness(weak, 'fork', 'smith_morra', 5);
  const eb = computeOpponentExploitBias(weak, ['đòn ghim']);
  assert.equal(eb.matchedMotif, 'pin');
  assert.ok(eb.bias > 0 && eb.bias <= EXPLOIT_BIAS_MAX_CAP);
  assert.equal(computeOpponentExploitBias(weak, ['back_rank']).bias, 0);

  // Link 2: adaptive gambit weight drops & pouts after >= 3 heavy losses, then decays back
  assert.equal(inferGambitBranchKey("King's Gambit · Muzio"), 'kings_gambit');
  assert.equal(inferGambitBranchKey('Smith-Morra Gambit'), 'smith_morra');
  assert.equal(inferGambitBranchKey('Stafford Gambit'), 'stafford');
  assert.equal(inferGambitBranchKey('Budapest Gambit'), 'budapest');

  let gw = createInitialGambitWeights(1).kings_gambit;
  for (const gid of [1, 2, 3]) {
    gw = updateAdaptiveGambitWeight(gw, 'loss', gid, true);
  }
  assert.equal(gw.isPouting, true);
  assert.ok(gw.weightMult <= 0.45 && gw.weightMult >= 0.35);
  const decayed = decayGambitWeights({ ...createInitialGambitWeights(1), kings_gambit: gw }, 25).kings_gambit;
  assert.ok(decayed.weightMult > 0.85);
  assert.equal(decayed.isPouting, false);

  // Link 3: short milestone tag (~8-12 tokens)
  const tagPin = buildMilestoneTag({ kind: 'EXPLOITED_WEAKNESS', motif: 'pin' });
  assert.match(tagPin, /đòn ghim/);
  assert.ok(tagPin.length <= 64);

  // Link 4: muscle memory snap vs double-take pullback
  const mmLearn = classifyMuscleMemory(1, 6.0, 0.4);
  assert.equal(mmLearn.tier, 'LEARNING');
  assert.equal(mmLearn.cursorStyle, 'memory_double_take');
  const mmMaster = classifyMuscleMemory(4, 15.0, 0.75);
  assert.equal(mmMaster.tier, 'MASTERED');
  assert.equal(mmMaster.cursorStyle, 'muscle_memory_snap');

  const cpLearn = computeMuscleMemoryCursorProfile(1, 6.0, 0.4);
  const cpMaster = computeMuscleMemoryCursorProfile(4, 15.0, 0.75);
  assert.equal(cpLearn.hesitatePullback, true);
  assert.equal(cpMaster.hesitatePullback, false);
  assert.ok(cpMaster.urgencyMult > cpLearn.urgencyMult);

  const armSnap = buildArmCommand({
    move: 'd2d3',
    temptedBadMove: 'f3g5',
    baseDelaySec: 1.4,
    isMemoryAvoid: true,
    memoryHitCount: 4,
    memoryStability: 14,
    memoryRetention: 0.7,
    tilt: 2,
    rng: () => 0.5,
  });
  assert.equal(armSnap.cursorStyle, 'muscle_memory_snap');
  assert.ok(armSnap.preDelaySec <= 0.6);

  // Legacy 4.1 localStorage backward-compatible migration
  const prevWindow = (globalThis as { window?: unknown }).window;
  const legacyPayload = JSON.stringify({
    version: '4.1',
    currentGameId: 9,
    soul: { tilt: 2.5, confidence: 6.2, fatigue: 1.1, winStreak: 1, gamesInSession: 2, lastPlayedAt: 1000, recentAccs: [84], barkCooldowns: {} },
    mistakes: [{ fenKey: 'old w - -', phase: 'middlegame', badMove: 'f3g5', humanFixMove: 'd2d3', motifTag: 'pin', epLoss: 0.14, hitCount: 2, stability: 8, lastSeenGameId: 7, lastTs: 999 }],
    phaseFeedback: {},
  });
  (globalThis as { window?: unknown }).window = {
    localStorage: {
      getItem: () => legacyPayload,
      setItem: () => undefined,
    },
  };
  try {
    const migrated = loadBrainSoulState();
    assert.equal(migrated.currentGameId, 9);
    assert.equal(migrated.mistakes.length, 1);
    assert.equal(migrated.opponentWeaknesses.motifs.pin, 0);
    assert.equal(migrated.gambitWeights.kings_gambit.weightMult, 1.0);
  } finally {
    if (prevWindow === undefined) {
      delete (globalThis as { window?: unknown }).window;
    } else {
      (globalThis as { window?: unknown }).window = prevWindow;
    }
  }
});
