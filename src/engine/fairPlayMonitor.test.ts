import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildFairPlaySampleFromAnalysis,
  FairPlayMonitor,
  type FairPlayMoveSample,
} from './fairPlayMonitor';

function makeSample(overrides: Partial<FairPlayMoveSample> & { ply: number; moveNumber: number }): FairPlayMoveSample {
  return {
    side: 'player',
    san: 'Nf3',
    uci: 'g1f3',
    thinkTimeMs: 3000,
    clockSecsLeft: 150,
    phase: 'MIDDLEGAME',
    legalMoveCount: 28,
    tension: 0.4,
    pvRank: 2,
    cpLoss: 35,
    epLoss: 0.04,
    pv1GapCp: 30,
    isBook: false,
    isRecapture: false,
    inCheck: false,
    ...overrides,
  };
}

test('FairPlayMonitor reports LOW suspicion for organic human play with complexity-scaled timing', () => {
  const mon = new FairPlayMonitor('human-match');
  const humanSeq = [
    { t: 1100, cpl: 48, rank: 2, ten: 0.25, leg: 18, gap: 25, recap: true },
    { t: 7400, cpl: 18, rank: 1, ten: 0.65, leg: 34, gap: 60, recap: false },
    { t: 2300, cpl: 62, rank: 3, ten: 0.30, leg: 20, gap: 20, recap: false },
    { t: 12200, cpl: 35, rank: 2, ten: 0.78, leg: 38, gap: 85, recap: false },
    { t: 850, cpl: 5, rank: 1, ten: 0.20, leg: 12, gap: 15, recap: true },
    { t: 5400, cpl: 95, rank: 4, ten: 0.55, leg: 31, gap: 55, recap: false },
    { t: 9800, cpl: 28, rank: 2, ten: 0.72, leg: 36, gap: 90, recap: false },
    { t: 1900, cpl: 40, rank: 3, ten: 0.32, leg: 21, gap: 18, recap: false },
    { t: 14500, cpl: 14, rank: 1, ten: 0.85, leg: 40, gap: 110, recap: false },
    { t: 3100, cpl: 72, rank: 4, ten: 0.36, leg: 24, gap: 35, recap: false },
    { t: 6200, cpl: 42, rank: 2, ten: 0.52, leg: 29, gap: 45, recap: false },
    { t: 1300, cpl: 54, rank: 3, ten: 0.28, leg: 19, gap: 22, recap: false },
  ];
  humanSeq.forEach((m, i) => {
    mon.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        thinkTimeMs: m.t,
        cpLoss: m.cpl,
        epLoss: m.cpl / 1200,
        pvRank: m.rank,
        tension: m.ten,
        legalMoveCount: m.leg,
        pv1GapCp: m.gap,
        isRecapture: m.recap,
      })
    );
  });

  const rep = mon.snapshot().player;
  assert.equal(rep.riskLevel, 'LOW', `Expected LOW risk, got ${rep.riskLevel} (${rep.suspicionScore}%)`);
  assert.ok(rep.humanLikenessScore >= 65, `Expected high human-likeness, got ${rep.humanLikenessScore}`);
  assert.ok(rep.kaladin.complexityCorrelation > 0.5, 'Human timing should scale positively with complexity');
});

test('FairPlayMonitor flags engine-like play (high Top-1, near-zero CPL, flat timing) as HIGH risk', () => {
  const mon = new FairPlayMonitor('bot-match');
  for (let i = 0; i < 14; i++) {
    mon.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        thinkTimeMs: 2400 + (i % 3) * 120, // flat ~2.5s cadence regardless of complexity
        clockSecsLeft: 160 - i * 3,
        phase: i < 4 ? 'OPENING' : 'MIDDLEGAME',
        legalMoveCount: i % 2 === 0 ? 14 : 38,
        tension: i % 2 === 0 ? 0.25 : 0.85,
        pvRank: 1,
        cpLoss: i % 5 === 0 ? 4 : 0,
        epLoss: 0.002,
        pv1GapCp: i % 2 === 0 ? 45 : 130,
      })
    );
  }

  const rep = mon.snapshot().player;
  assert.equal(rep.riskLevel, 'HIGH', `Expected HIGH risk, got ${rep.riskLevel} (${rep.suspicionScore}%)`);
  assert.ok(rep.suspicionScore >= 72);
  assert.ok(rep.irwin.score >= 75);
  assert.ok(rep.kaladin.score >= 55);
  const codes = new Set(rep.flags.map((f) => f.code));
  assert.ok(codes.has('HIGH_TOP1_MATCH'));
  assert.ok(codes.has('LOW_ACPL'));
  assert.ok(codes.has('FLAT_TIME_USAGE'));
});

test('FairPlayMonitor excludes book & forced moves to prevent false positives', () => {
  const mon = new FairPlayMonitor('book-only');
  for (let i = 0; i < 8; i++) {
    mon.recordMove(
      makeSample({
        ply: i + 1,
        moveNumber: Math.floor(i / 2) + 1,
        isBook: i < 6,
        legalMoveCount: i >= 6 ? 1 : 28,
        pvRank: 1,
        cpLoss: 0,
        epLoss: 0,
        thinkTimeMs: 500,
      })
    );
  }
  const rep = mon.snapshot().player;
  assert.equal(rep.effectiveSamples, 0);
  assert.equal(rep.riskLevel, 'INSUFFICIENT_DATA');
  assert.equal(rep.suspicionScore, 0);
});

test('FairPlayMonitor detects mid-game selective engine toggle and isolates consecutive matches on reset', () => {
  const mon = new FairPlayMonitor('toggle-match');
  // First 6 moves: sloppy human play with varied timing
  const firstHalf = [
    { t: 1800, cpl: 85, rank: 4 },
    { t: 8900, cpl: 45, rank: 2 },
    { t: 2200, cpl: 110, rank: 5 },
    { t: 12400, cpl: 60, rank: 3 },
    { t: 3100, cpl: 75, rank: 3 },
    { t: 6800, cpl: 55, rank: 2 },
  ];
  firstHalf.forEach((m, i) => {
    mon.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        thinkTimeMs: m.t,
        cpLoss: m.cpl,
        epLoss: m.cpl / 900,
        pvRank: m.rank,
        tension: 0.55,
      })
    );
  });
  // Next 6 moves: sudden engine precision with flat 2.6s delay
  for (let j = 0; j < 6; j++) {
    const i = firstHalf.length + j;
    mon.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        thinkTimeMs: 2600 + (j % 2) * 80,
        cpLoss: 0,
        epLoss: 0,
        pvRank: 1,
        pv1GapCp: 95,
        tension: 0.65,
      })
    );
  }
  const repBefore = mon.snapshot().player;
  assert.ok(repBefore.kaladin.midGameAccuracyJump >= 0.5, 'Should detect mid-game accuracy jump');
  assert.ok(repBefore.flags.some((f) => f.code === 'MIDGAME_ENGINE_SHIFT'));

  // Undo last 2 moves cleanly
  const popped = mon.popMoves(2).player;
  assert.equal(popped.totalMoves, 10);

  // Strict reset for new match -> zero state bleeding
  const resetSnap = mon.reset('fresh-match-2');
  assert.equal(resetSnap.matchId, 'fresh-match-2');
  assert.equal(resetSnap.player.totalMoves, 0);
  assert.equal(resetSnap.player.riskLevel, 'INSUFFICIENT_DATA');
  assert.equal(resetSnap.bot.totalMoves, 0);

  // Helper builds well-formed sample from analysis candidates
  const built = buildFairPlaySampleFromAnalysis({
    ply: 1,
    moveNumber: 1,
    side: 'bot',
    san: 'e4',
    uci: 'e2e4',
    thinkTimeMs: 1200,
    clockSecsLeft: 178,
    phase: 'OPENING',
    legalMoveCount: 20,
    tension: 0.1,
    inCheck: false,
    isBook: false,
    isRecapture: false,
    candidates: [
      { uci: 'e2e4', myEval: 0.4 },
      { uci: 'd2d4', myEval: -0.5 },
    ],
    cpLossPawns: 0,
    epLoss: 0,
  });
  assert.equal(built.pvRank, 1);
  assert.equal(built.pv1GapCp, 90);
});
