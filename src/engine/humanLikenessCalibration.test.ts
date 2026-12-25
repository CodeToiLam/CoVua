import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildUciHistoryPositionCmd,
  computeCalibratedMaiaTemp,
  computeEffectiveMaiaElo,
  computeHumanThinkClockV46,
  computeWpLoss,
  createGameSessionProfile,
  evaluateStockfishVetoV48,
  MAIA_BASE_TEMP,
  MAIA_CALIB_VERSION,
  MAIA_TOP_P,
  runHumanLikenessBenchmarkV48,
  shouldApplyHorizonBlindness,
} from './humanMimicry.ts';

test('Shiro Human Calibration v4.8 20-game distribution hits human ~2000 bands', () => {
  const bench = runHumanLikenessBenchmarkV48({ numGames: 20, targetElo: 2000, movesPerGame: 20 });
  assert.equal(bench.version, MAIA_CALIB_VERSION);
  assert.equal(bench.numGames, 20);
  assert.ok(bench.top1Pct >= 33 && bench.top1Pct <= 43, `top1Pct=${bench.top1Pct.toFixed(2)}%`);
  assert.ok(bench.top2Pct >= 50 && bench.top2Pct <= 61, `top2Pct=${bench.top2Pct.toFixed(2)}%`);
  assert.ok(bench.top3Pct >= 62 && bench.top3Pct <= 71, `top3Pct=${bench.top3Pct.toFixed(2)}%`);
  assert.ok(
    bench.avgAcplPawns >= 0.35 && bench.avgAcplPawns <= 0.42,
    `avgAcplPawns=${bench.avgAcplPawns.toFixed(4)}`
  );
  assert.ok(
    bench.consistencyStd >= 6.0 && bench.consistencyStd <= 9.5,
    `consistencyStd=${bench.consistencyStd.toFixed(3)}`
  );
  assert.ok(bench.profileCounts.SHARP_FOCUS >= 1);
  assert.ok(bench.profileCounts.NORMAL_HUMAN >= 5);
  assert.ok(bench.profileCounts.SLOPPY_FATIGUED >= 1);
});

test('buildUciHistoryPositionCmd keeps full 7+ ply history context and blocks injected tokens', () => {
  const moves = ['e2e4', 'e7e5', 'g1f3', 'b8c6', 'f1b5', 'a7a6', 'b5a4', 'g8f6'];
  const cmd = buildUciHistoryPositionCmd('startpos', moves);
  assert.equal(cmd, `position startpos moves ${moves.join(' ')}`);
  const fenCmd = buildUciHistoryPositionCmd('8/8/4k3/8/8/4K3/4P3/8 w - - 0 1', ['e3d4', 'e6d6']);
  assert.equal(fenCmd, 'position fen 8/8/4k3/8/8/4K3/4P3/8 w - - 0 1 moves e3d4 e6d6');
  const injected = buildUciHistoryPositionCmd('8/8/4k3/8/8/4K3/4P3/8 w - - 0 1\nquit', [
    'e3d4',
    'go infinite',
    'e6d6',
    'stop\nquit',
  ]);
  assert.equal(injected.includes('\n'), false);
  assert.equal(injected, 'position fen 8/8/4k3/8/8/4K3/4P3/8 w - - 0 1 quit moves e3d4 e6d6');
  const emptyFen = buildUciHistoryPositionCmd('8/8/4k3/8/8/4K3/4P3/8 w - - 0 1', []);
  assert.equal(emptyFen, 'position fen 8/8/4k3/8/8/4K3/4P3/8 w - - 0 1');
});

test('effectiveMaiaElo maps lower ratings upward to Lichess Blitz scale', () => {
  assert.ok(computeEffectiveMaiaElo(1800, 0) > 1950);
  assert.ok(computeEffectiveMaiaElo(2000, 0) > 2150);
  assert.ok(computeEffectiveMaiaElo(2600, 160) <= 2600);
});

test('temperature and WDL veto follow v4.8.1 calibration and winning-position safety guards', () => {
  assert.equal(MAIA_BASE_TEMP, 1.05);
  assert.equal(MAIA_TOP_P, 0.94);
  const tCalm = computeCalibratedMaiaTemp({ targetElo: 2000, normalizedEntropy: 0.5, secsLeft: 180, totalSecs: 180 });
  const tComplex = computeCalibratedMaiaTemp({
    targetElo: 2000,
    normalizedEntropy: 0.85,
    secsLeft: 18,
    totalSecs: 180,
    focusDrift: 'SLOPPY_FATIGUED',
    tilt: 4,
    ply: 58,
    myCp: 320,
  });
  assert.ok(tCalm >= 0.88);
  assert.ok(tComplex > tCalm);

  // Elementary winning endgame (<= 7 pieces, |eval| >= 400cp) tapers T_eff into [0.30, 0.35]
  const tEndgameWin = computeCalibratedMaiaTemp({
    targetElo: 2000,
    normalizedEntropy: 0.4,
    secsLeft: 120,
    totalSecs: 180,
    myCp: 620,
    totalPieces: 5,
  });
  assert.ok(tEndgameWin >= 0.3 && tEndgameWin <= 0.35, `tEndgameWin=${tEndgameWin}`);

  const natural = evaluateStockfishVetoV48(0, -120, 0.14, false);
  assert.equal(natural.decision, 'ALLOW_NATURAL');
  assert.equal(natural.vetoed, false);

  const grossHang = evaluateStockfishVetoV48(0, -600, 0.01, false);
  assert.equal(grossHang.decision, 'HARD_VETO');
  assert.equal(grossHang.vetoed, true);

  const scrambleHang = evaluateStockfishVetoV48(0, -600, 0.01, true);
  assert.equal(scrambleHang.vetoed, false);

  // Winning position guards: never throw stalemate, 3-fold, 50-move draw, or mate-in-2
  assert.equal(evaluateStockfishVetoV48(650, 0, 0.35, false, { causesStalemate: true }).vetoed, true);
  assert.equal(evaluateStockfishVetoV48(500, 0, 0.35, false, { causesThreefold: true }).vetoed, true);
  assert.equal(evaluateStockfishVetoV48(480, 0, 0.35, false, { causesFiftyMove: true }).vetoed, true);
  assert.equal(evaluateStockfishVetoV48(420, -900, 0.35, false, { allowsMateIn2: true }).vetoed, true);

  assert.ok(computeWpLoss(550, 430) < 0.06);
});

test('horizon blindness and deterministic game session profile work consistently', () => {
  assert.equal(shouldApplyHorizonBlindness(180, 0, 0.08, 2000, 0.1).triggered, true);
  assert.equal(shouldApplyHorizonBlindness(180, 0, 0.25, 2000, 0.1).triggered, false);

  const p1 = createGameSessionProfile('shiro-g-1', 2000);
  const p2 = createGameSessionProfile('shiro-g-1', 2000);
  assert.deepEqual(p1, p2);
  assert.ok(p1.formEloOffset >= -280 && p1.formEloOffset <= 160);
});

test('computeHumanThinkClockV46 handles NaN, Infinity, and negative clock safely', () => {
  const res = computeHumanThinkClockV46({
    fen: 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1',
    remainingMs: Number.NaN,
    incrementMs: -5000,
    ply: Number.POSITIVE_INFINITY,
    legalMoveCount: -3,
    top1Prob: Number.NaN,
    isObviousRecapture: false,
    tilt: Number.NaN,
    fatigue: -2,
  });
  assert.ok(Number.isFinite(res.thinkTimeMs) && res.thinkTimeMs >= 0);
  const neg = computeHumanThinkClockV46({
    fen: 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1',
    remainingMs: -12000,
    incrementMs: 0,
    ply: 10,
    legalMoveCount: 20,
    top1Prob: 0.4,
    isObviousRecapture: false,
    tilt: 0,
    fatigue: 0,
  });
  assert.ok(Number.isFinite(neg.thinkTimeMs) && neg.thinkTimeMs >= 0);
});
