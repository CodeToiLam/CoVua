import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildFairPlaySampleFromAnalysis,
  buildMoveFeatureSnapshot,
  FairPlayMonitor,
  type FairPlayMoveSample,
} from './fairPlayMonitor';
import { computeHumanThinkClockV46, computeUnifiedSelfModulation } from './humanMimicry';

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
  assert.equal(built.hasTimingSnapshot, true);
});

test('Irwin x Kaladin synergy isolates honest fast play from suspicious critical-moment snipes', () => {
  const mon = new FairPlayMonitor('synergy-test');
  // Honest fast recaptures, low-complexity opening moves, and mate-in-1 -> synergy MUST stay 0
  const honestFast: FairPlayMoveSample[] = [
    { ply: 1, moveNumber: 1, side: 'player', san: 'Nxd4', uci: 'f3d4', thinkTimeMs: 420, clockSecsLeft: 170, phase: 'MIDDLEGAME', legalMoveCount: 22, tension: 0.25, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 120, isBook: false, isRecapture: true, inCheck: false, hasTimingSnapshot: true },
    { ply: 3, moveNumber: 2, side: 'player', san: 'Nf3', uci: 'g1f3', thinkTimeMs: 650, clockSecsLeft: 169, phase: 'OPENING', legalMoveCount: 16, tension: 0.12, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 10, isBook: false, isRecapture: false, inCheck: false, hasTimingSnapshot: true },
    { ply: 5, moveNumber: 3, side: 'player', san: 'e4', uci: 'e2e4', thinkTimeMs: 500, clockSecsLeft: 168, phase: 'OPENING', legalMoveCount: 20, tension: 0.15, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 90, isBook: true, isRecapture: false, inCheck: false, hasTimingSnapshot: true },
    { ply: 7, moveNumber: 4, side: 'player', san: 'Qh7#', uci: 'h5h7', thinkTimeMs: 380, clockSecsLeft: 167, phase: 'MIDDLEGAME', legalMoveCount: 28, tension: 0.9, pvRank: 1, cpLoss: 0, epLoss: 0, pv1GapCp: 999, isBook: false, isRecapture: false, inCheck: true, isMateIn1: true, hasTimingSnapshot: true },
  ];
  for (const s of honestFast) mon.recordMove(buildMoveFeatureSnapshot(s, true));
  // Suspicious fast unique Top-1 critical snipes
  for (let i = 0; i < 6; i++) {
    mon.recordMove(
      buildMoveFeatureSnapshot(
        {
          ply: i * 2 + 2,
          moveNumber: i + 1,
          side: 'bot',
          san: 'Bxf7+',
          uci: 'c4f7',
          thinkTimeMs: 520 + (i % 2) * 80,
          clockSecsLeft: 150 - i * 2,
          phase: 'MIDDLEGAME',
          legalMoveCount: 36,
          tension: 0.88,
          pvRank: 1,
          cpLoss: 0,
          epLoss: 0,
          pv1GapCp: 165,
          isBook: false,
          isRecapture: false,
          inCheck: false,
        },
        true
      )
    );
  }
  const snap = mon.snapshot();
  assert.equal(snap.player.irwinKaladinSynergyScore, 0);
  assert.equal(snap.player.synergyTriggered, false);
  assert.ok(snap.bot.irwinKaladinSynergyScore >= 40, `Expected synergy >= 40, got ${snap.bot.irwinKaladinSynergyScore}`);
  assert.equal(snap.bot.synergyTriggered, true);
  assert.ok(snap.bot.flags.some((f) => f.code === 'CRITICAL_SPEED_SYNERGY'));
});

test('computeUnifiedSelfModulation enforces warmup, blunder caps, clock boost & <15s scramble bypass', () => {
  const hotReport = {
    effectiveSamples: 14,
    suspicionScore: 86,
    irwin: { score: 84 },
    kaladin: { score: 72, flatTimingScore: 0.82, cadenceClusterRatio: 0.78 },
    irwinKaladinSynergyScore: 76,
  };
  const warmup = computeUnifiedSelfModulation({ ...hotReport, effectiveSamples: 4 }, 2000, 120, { tension: 0.8 });
  assert.equal(warmup.active, false);
  assert.equal(warmup.reason, 'warmup');

  const scramble = computeUnifiedSelfModulation(hotReport, 2000, 12, { tension: 0.8 });
  assert.equal(scramble.active, false);
  assert.equal(scramble.reason, 'time_scramble');
  assert.equal(scramble.moveTempBump, 0);
  assert.equal(scramble.deepTankBoostMult, 1.0);

  const forced = computeUnifiedSelfModulation(hotReport, 2000, 120, { isForcedRecapture: true, tension: 0.8 });
  assert.equal(forced.active, false);
  assert.equal(forced.reason, 'forced_or_mate');

  const hot = computeUnifiedSelfModulation(hotReport, 2000, 120, { tension: 0.75 });
  assert.equal(hot.active, true);
  assert.equal(hot.preferPracticalTopK, true);
  assert.equal(hot.forceHesitationEmote, true);
  assert.ok(hot.moveTempBump > 0 && hot.moveTempBump <= 0.24);
  assert.ok(hot.mistakeToleranceBumpPawns > 0 && hot.mistakeToleranceBumpPawns <= 0.14);
  assert.ok(hot.deepTankBoostMult > 1.0 && hot.deepTankBoostMult <= 1.38);

  // Clock boost deepens critical deep-tank latency while preserving <15s scramble guard
  const baseClk = computeHumanThinkClockV46({
    fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7',
    ply: 18,
    remainingMs: 140000,
    incrementMs: 2000,
    phase: 'middlegame',
    maiaProbsTop5: [0.3, 0.25, 0.2, 0.15, 0.1],
    deepTankBoostMult: 1.0,
  });
  const boostedClk = computeHumanThinkClockV46({
    fen: 'r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 4 7',
    ply: 18,
    remainingMs: 140000,
    incrementMs: 2000,
    phase: 'middlegame',
    maiaProbsTop5: [0.3, 0.25, 0.2, 0.15, 0.1],
    deepTankBoostMult: hot.deepTankBoostMult,
  });
  assert.ok(boostedClk.thinkTimeMs >= baseClk.thinkTimeMs);
});

test('FairPlayMonitor honors explicit isCritical and isForced boolean overrides', () => {
  const monCrit = new FairPlayMonitor('crit-override');
  for (let i = 0; i < 6; i++) {
    monCrit.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        tension: 0.9,
        pv1GapCp: 150,
        pvRank: 3,
        cpLoss: 60,
        epLoss: 0.06,
        isCritical: false,
      })
    );
  }
  for (let j = 0; j < 2; j++) {
    const i = 6 + j;
    monCrit.recordMove(
      makeSample({
        ply: i * 2 + 1,
        moveNumber: i + 1,
        tension: 0.1,
        pv1GapCp: 5,
        pvRank: 1,
        cpLoss: 0,
        epLoss: 0,
        isCritical: true,
      })
    );
  }
  assert.equal(monCrit.snapshot().player.irwin.criticalTop1Rate, 1);

  const monForced = new FairPlayMonitor('forced-override');
  monForced.recordMove(makeSample({ ply: 1, moveNumber: 1, legalMoveCount: 30, isForced: true }));
  monForced.recordMove(makeSample({ ply: 3, moveNumber: 2, legalMoveCount: 1, isForced: false }));
  const repForced = monForced.snapshot().player;
  assert.equal(repForced.totalMoves, 2);
  assert.equal(repForced.effectiveSamples, 1);
});

test('FairPlayMonitor does not inflate top1Rate when pvRank > 1 despite cpLoss = 0', () => {
  const mon = new FairPlayMonitor('no-top1-inflation');
  for (let i = 0; i < 6; i++) {
    mon.recordMove(makeSample({ ply: i * 2 + 1, moveNumber: i + 1, pvRank: 2, cpLoss: 0, epLoss: 0 }));
  }
  assert.equal(mon.snapshot().player.irwin.top1Rate, 0);

  const monFb = new FairPlayMonitor('top1-fallback');
  monFb.recordMove(makeSample({ ply: 1, moveNumber: 1, pvRank: null, cpLoss: 0, epLoss: 0 }));
  assert.equal(monFb.snapshot().player.irwin.top1Rate, 1);
});
