import test from 'node:test';
import assert from 'node:assert/strict';
import { Chess } from 'chess.js';

import {
  boxMullerNormal,
  computeHumanThinkClockV46,
  computeWeaknessExploitBiasV46,
  hashSeedUint32,
  mulberry32,
} from './humanMimicry';
import { shouldCaptureWeaknessPuzzle, TacticalMotifClassifier } from './chessCore';
import {
  createDefaultWeaknessStore,
  gradeWeaknessPuzzle,
  listDueWeaknessPuzzles,
  recordWeaknessPuzzle,
  WEAKNESS_PUZZLES_MAX_LRU,
} from './shiroRelationalMemory';
import { buildShiroNimPayload } from './shiroTalkEngine';

test('HumanThinkClock v4.6 PRNG is deterministic across FEN halfmove/clock bucket', () => {
  const s1 = hashSeedUint32('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1', 1, 600000);
  const s2 = hashSeedUint32('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 99 42', 1, 600400);
  assert.equal(s1, s2);
  const r1 = mulberry32(s1);
  const r2 = mulberry32(s2);
  const a = [r1(), r1(), r1(), r1(), r1()];
  const b = [r2(), r2(), r2(), r2(), r2()];
  assert.deepEqual(a, b);
  assert.ok(Math.abs(boxMullerNormal(a[0], a[1])) < 10);
});

test('HumanThinkClock applies deterministic Kaladin closed-loop jitter while protecting time scramble', () => {
  const fen = 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7';
  const base = computeHumanThinkClockV46({
    fen,
    ply: 18,
    remainingMs: 140000,
    incrementMs: 2000,
    phase: 'middlegame',
    facet: 'TRICKSTER',
  });
  const cal1 = computeHumanThinkClockV46({
    fen,
    ply: 18,
    remainingMs: 140000,
    incrementMs: 2000,
    phase: 'middlegame',
    facet: 'TRICKSTER',
    kaladinFlatTimingScore: 0.85,
    kaladinCadenceClusterRatio: 0.80,
  });
  const cal2 = computeHumanThinkClockV46({
    fen,
    ply: 18,
    remainingMs: 140000,
    incrementMs: 2000,
    phase: 'middlegame',
    facet: 'TRICKSTER',
    kaladinFlatTimingScore: 0.85,
    kaladinCadenceClusterRatio: 0.80,
  });
  assert.equal(base.kaladinCalibrated, false);
  assert.equal(base.kaladinJitterMs, 0);
  assert.equal(cal1.kaladinCalibrated, true);
  assert.equal(cal1.thinkTimeMs, cal2.thinkTimeMs);
  assert.equal(cal1.kaladinJitterMs, cal2.kaladinJitterMs);
  assert.notEqual(cal1.thinkTimeMs, base.thinkTimeMs);

  // Under < 15s time scramble, safety guard suppresses Kaladin jitter
  const scramble = computeHumanThinkClockV46({
    fen,
    ply: 24,
    remainingMs: 11000,
    incrementMs: 0,
    phase: 'middlegame',
    facet: 'YANDERE_BERSERK',
    kaladinFlatTimingScore: 0.95,
    kaladinCadenceClusterRatio: 0.95,
  });
  assert.equal(scramble.mode, 'TIME_SCRAMBLE');
  assert.equal(scramble.kaladinCalibrated, false);
  assert.equal(scramble.kaladinJitterMs, 0);
  assert.ok(scramble.thinkTimeMs <= 900);
});

test('HumanThinkClock v4.6 enforces Snap-Move, Opening, Deep Tank, Time-Scramble cap, and First-Move <1800ms', () => {
  const fen = 'r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3';
  const opening = computeHumanThinkClockV46({
    fen,
    ply: 5,
    remainingMs: 300000,
    inGambitBook: true,
    phase: 'opening',
  });
  assert.equal(opening.mode, 'LOG_NORMAL');
  assert.ok(opening.thinkTimeMs >= 1200 && opening.thinkTimeMs <= 3200);

  const forcedSnap = computeHumanThinkClockV46({
    fen,
    ply: 8,
    remainingMs: 300000,
    legalMoveCount: 1,
    phase: 'middlegame',
  });
  assert.equal(forcedSnap.mode, 'SNAP_MOVE');
  assert.ok(forcedSnap.thinkTimeMs >= 450 && forcedSnap.thinkTimeMs <= 950);

  const recapSnap = computeHumanThinkClockV46({
    fen,
    ply: 6,
    remainingMs: 300000,
    isObviousRecapture: true,
    top1Prob: 0.88,
    phase: 'middlegame',
  });
  assert.equal(recapSnap.mode, 'SNAP_MOVE');
  assert.ok(recapSnap.thinkTimeMs >= 450 && recapSnap.thinkTimeMs <= 950);

  const untimed = computeHumanThinkClockV46({
    fen,
    ply: 18,
    remainingMs: undefined,
    phase: 'middlegame',
  });
  assert.equal(untimed.timeScramble, false);
  assert.ok(untimed.thinkTimeMs >= 2500 && untimed.thinkTimeMs <= 6500);

  const tank = computeHumanThinkClockV46({
    fen,
    ply: 22,
    remainingMs: 300000,
    maiaProbsTop5: [0.24, 0.22, 0.2, 0.18, 0.16],
    multiPvEvalsCp: [40, 22, 18, 10, 5],
    phase: 'middlegame',
  });
  assert.equal(tank.mode, 'CRITICAL_DEEP_TANK');
  assert.ok(tank.entropy > 0.72);
  assert.ok(tank.thinkTimeMs >= 7000 && tank.thinkTimeMs <= 14000);

  for (const rem of [14000, 9000, 3000, 1200]) {
    const scramble = computeHumanThinkClockV46({
      fen,
      ply: 30,
      remainingMs: rem,
      phase: 'middlegame',
    });
    assert.equal(scramble.timeScramble, true);
    assert.equal(scramble.mode, 'TIME_SCRAMBLE');
    assert.ok(scramble.thinkTimeMs <= Math.min(900, Math.round(rem * 0.08 + 0.5)));
    assert.ok(scramble.accuracyPenaltyPct >= 8 && scramble.accuracyPenaltyPct <= 18);
    assert.ok(scramble.maiaTempBump > 0);
  }

  const firstMove = computeHumanThinkClockV46({
    fen,
    ply: 1,
    remainingMs: 600000,
    maiaProbsTop5: [0.22, 0.21, 0.2, 0.19, 0.18],
    evalGapCp: 10,
    phase: 'middlegame',
  });
  assert.ok(firstMove.thinkTimeMs >= 900 && firstMove.thinkTimeMs <= 1700);
});

test('HumanThinkClock v4.6 50-move 3+2 distribution keeps >= 75% moves at or above 1800ms', () => {
  const times: number[] = [];
  let rem = 180000;
  for (let ply = 1; ply <= 50; ply++) {
    const phase = ply <= 14 ? 'opening' : ply <= 38 ? 'middlegame' : 'endgame';
    const isTank = ply % 9 === 0 && phase === 'middlegame';
    const isRecap = ply === 12 || ply === 24;
    const res = computeHumanThinkClockV46({
      fen: `r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - ${ply} ${Math.ceil(ply / 2)}`,
      ply,
      remainingMs: rem,
      incrementMs: 2000,
      inGambitBook: ply <= 10,
      isObviousRecapture: isRecap,
      top1Prob: isRecap ? 0.88 : 0.42,
      maiaProbsTop5: isTank ? [0.24, 0.22, 0.2, 0.18, 0.16] : [0.45, 0.25, 0.15, 0.1, 0.05],
      evalGapCp: isTank ? 18 : 65,
      phase,
      facet: 'TRICKSTER',
    });
    times.push(res.thinkTimeMs);
    rem = Math.max(65000, rem - Math.min(res.thinkTimeMs, 3500) + 2000);
  }
  const ge1800 = times.filter((t) => t >= 1800).length;
  assert.ok(ge1800 >= Math.ceil(50 * 0.75), `Expected >=38 moves >=1800ms, got ${ge1800}`);
});

test('TacticalMotifClassifier covers all 6 motifs and capture threshold', () => {
  assert.equal(shouldCaptureWeaknessPuzzle(100, 200), true);
  assert.equal(shouldCaptureWeaknessPuzzle(500, 200), false);
  assert.equal(shouldCaptureWeaknessPuzzle(100, 120), false);

  // 1) TIME_SCRAMBLE_BLUNDER
  const c1 = new Chess();
  const m1 = c1.moves({ verbose: true }).find((m) => m.from === 'e2' && m.to === 'e4')!;
  assert.equal(TacticalMotifClassifier.classify(c1, m1, 250, { playerClockMs: 9000 }), 'TIME_SCRAMBLE_BLUNDER');

  // 2) BACK_RANK_WEAKNESS
  const c2 = new Chess('3r2k1/5ppp/8/8/8/1B6/5PPP/6K1 w - - 0 1');
  const m2 = c2.moves({ verbose: true }).find((m) => m.from === 'b3' && m.to === 'c4')!;
  assert.equal(TacticalMotifClassifier.classify(c2, m2, 900, { playerClockMs: 60000 }), 'BACK_RANK_WEAKNESS');

  // 3) GREEDY_PAWN_GRAB
  const c3 = new Chess('rnbqkbnr/ppp2ppp/8/3pp3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3');
  const m3 = c3.moves({ verbose: true }).find((m) => m.from === 'f3' && m.to === 'e5')!;
  assert.equal(TacticalMotifClassifier.classify(c3, m3, 260, { playerClockMs: 60000 }), 'GREEDY_PAWN_GRAB');

  // 4) MISSED_FORK_OR_PIN (allows legal Nf2 royal fork of Kd1 and Qh1)
  const c4 = new Chess('6k1/8/8/8/6n1/8/P7/3K3Q w - - 0 1');
  const m4 = c4.moves({ verbose: true }).find((m) => m.from === 'a2' && m.to === 'a3')!;
  assert.equal(TacticalMotifClassifier.classify(c4, m4, 900, { playerClockMs: 60000 }), 'MISSED_FORK_OR_PIN');

  // 5) KING_SAFETY_COLLAPSE
  const c5 = new Chess('rnbq1rk1/pp3ppp/2p2n2/8/2B5/5N2/PPP2PPP/RNBQK2R w KQ - 0 13');
  const m5 = c5.moves({ verbose: true }).find((m) => m.from === 'b1' && m.to === 'c3')!;
  assert.equal(TacticalMotifClassifier.classify(c5, m5, 300, { playerClockMs: 60000 }), 'KING_SAFETY_COLLAPSE');

  // 6) HUNG_PIECE
  const c6 = new Chess('6k1/8/8/8/3q4/8/4N3/4K3 w - - 0 1');
  const m6 = c6.moves({ verbose: true }).find((m) => m.from === 'e2' && m.to === 'd4')!;
  assert.equal(TacticalMotifClassifier.classify(c6, m6, 320, { playerClockMs: 60000 }), 'HUNG_PIECE');
});

test('Weakness puzzle store enforces LRU 120, Ebbinghaus schedule, Katana roast, and grounded prompt', () => {
  let store = createDefaultWeaknessStore();
  for (let i = 0; i < 125; i++) {
    const res = recordWeaknessPuzzle(store, {
      fenBefore: `8/8/8/8/8/8/4K3/4k3 w - - 0 ${i + 1}`,
      playerBlunderUci: 'e2d2',
      bestSolutionPv: 'e2e3',
      motifTag: i % 2 === 0 ? 'HUNG_PIECE' : 'BACK_RANK_WEAKNESS',
      evalDropCp: 200 + i,
      nowSec: 1000 + i,
    });
    store = res.nextStore;
  }
  assert.equal(store.puzzles.length, WEAKNESS_PUZZLES_MAX_LRU);
  const due = listDueWeaknessPuzzles(store, 2000, 1);
  assert.equal(due.length, 1);
  const pid = due[0].id;

  const g1 = gradeWeaknessPuzzle(store, pid, true, { nowSec: 2000 });
  assert.equal(g1.updated?.ebbinghausStage, 1);
  assert.equal(g1.updated?.nextDueTs, 2000 + 86400);
  const g2 = gradeWeaknessPuzzle(g1.nextStore, pid, true, { nowSec: 2000 });
  assert.equal(g2.updated?.ebbinghausStage, 2);
  assert.equal(g2.updated?.nextDueTs, 2000 + 3 * 86400);
  const g3 = gradeWeaknessPuzzle(g2.nextStore, pid, true, { nowSec: 2000 });
  assert.equal(g3.updated?.ebbinghausStage, 3);
  assert.equal(g3.updated?.nextDueTs, 2000 + 7 * 86400);
  const g4 = gradeWeaknessPuzzle(g3.nextStore, pid, true, { nowSec: 2000 });
  assert.equal(g4.updated?.ebbinghausStage, 4);
  assert.equal(g4.updated?.nextDueTs, 2000 + 14 * 86400);
  const gf = gradeWeaknessPuzzle(g4.nextStore, pid, false, { nowSec: 3000, lang: 'vi' });
  assert.equal(gf.updated?.ebbinghausStage, 0);
  assert.ok(gf.roast.trim().length >= 8);
  assert.equal(/[♡☆ㅠㅠ]/.test(gf.roast), false);

  const payload = buildShiroNimPayload({
    moodLabel: 'calm',
    tilt: 1,
    confidence: 5,
    fatigue: 1,
    weaknessMotifTag: 'BACK_RANK_WEAKNESS',
    bestFixMove: 'h3',
    chatLanguage: 'en',
  });
  assert.ok(payload.messages[payload.messages.length - 1].content.includes('WEAK:BACK_RANK_WEAKNESS|FIX:h3'));

  const exp = computeWeaknessExploitBiasV46({ BACK_RANK_WEAKNESS: 4 }, ['BACK_RANK_WEAKNESS'], 20);
  assert.ok(exp.bonus > 0);
  assert.equal(exp.matchedMotif, 'BACK_RANK_WEAKNESS');
});
