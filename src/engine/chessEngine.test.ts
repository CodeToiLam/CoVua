import test from 'node:test';
import assert from 'node:assert/strict';
import { Chess } from 'chess.js';
import {
  analyzePosition,
  classifyMove,
  computeSEE,
  evaluateBoardCp,
  expectedPoints,
  findHangingPieces,
} from './chessCore';
import {
  generateHumiliationTaunt,
  scoreHumiliationMove,
} from './humiliationEngine';
import { HumanMimicrySession, softBound } from './humanMimicry';
import { generateUpgradedPythonSuite } from './pythonSuiteGenerator';
import {
  buildSideBySideAscii,
  generateSigmaDriftPath,
  squareToBoardXY,
} from './sigmaDriftCursor';

function createSeededRng(seed = 42): () => number {
  let s = seed >>> 0;
  return () => {
    s = (1664525 * s + 1013904223) >>> 0;
    return s / 0xffffffff;
  };
}

test('chessCore: starting position evaluation is balanced near 0', () => {
  const chess = new Chess();
  const cp = evaluateBoardCp(chess);
  assert.ok(Math.abs(cp) <= 15, `Expected balanced eval near 0, got ${cp}`);
});

test('chessCore: finds immediate checkmate-in-1 as top candidate', () => {
  // Scholar's mate ready: White Queen on h5, Bishop on c4, Black played Nf6??
  const fen = 'r1bqkb1r/pppp1ppp/2n2n2/4p2Q/2B1P3/8/PPPP1PPP/RNB1K1NR w KQkq - 4 4';
  const analysis = analyzePosition(fen, 2, 4);
  assert.ok(analysis.candidates.length > 0);
  assert.equal(analysis.candidates[0].uci, 'h5f7');
  assert.equal(analysis.candidates[0].myMate, 1);
  assert.ok(analysis.candidates[0].motifs.some((m) => m.type === 'CHECKMATE'));
});

test('chessCore: detects hanging Queen via findHangingPieces and SEE', () => {
  // White Queen blundered to d5 with e3 pawn (not defending d5), so Black's Queen on d8 wins it cleanly
  const fen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const chess = new Chess(fen);
  const hanging = findHangingPieces(chess);
  assert.ok(hanging.some((h) => h.square === 'd5' && h.piece === 'q'));
  const capMove = chess.moves({ verbose: true }).find((m) => m.from === 'd8' && m.to === 'd5');
  assert.ok(capMove);
  const see = computeSEE(chess, capMove!);
  assert.ok(see >= 800, `Expected SEE >= 800 for winning Queen, got ${see}`);
});

test('chessCore: classifies blunder (??) accurately using WintrCat expected points', () => {
  const cls = classifyMove({
    playedUci: 'd1d5',
    bestEvalMy: 0.4,
    bestMateMy: null,
    secondEvalMy: 0.2,
    afterEvalMy: -8.5,
    afterMateMy: null,
    bestUci: 'g1f3',
    legalCount: 25,
  });
  assert.equal(cls.sym, '??');
  assert.ok(cls.epLoss > 0.35);
  assert.ok(cls.accuracy < 20);
  assert.ok(expectedPoints(0) > 0.49 && expectedPoints(0) < 0.51);
});

test('humiliationEngine: activates Predator mode and generates non-repeating taunts on blunder', () => {
  const fen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const chess = new Chess(fen);
  const analysis = analyzePosition(fen, 2, 4);
  const best = analysis.candidates[0];
  const blunderCls = classifyMove({
    playedUci: 'd1d5',
    bestEvalMy: 0.3,
    bestMateMy: null,
    secondEvalMy: 0.1,
    afterEvalMy: -8.2,
    afterMateMy: null,
    bestUci: 'g1f3',
    legalCount: 24,
  });

  const pred = scoreHumiliationMove({
    chess,
    candidate: best,
    bestCandidate: best,
    intensity: 'humiliate',
    oppLastClassification: blunderCls,
    oppHungPieceValue: 950,
  });
  assert.equal(pred.predatorActive, true);
  assert.ok(pred.crueltyScore > 0.5);

  const used = new Set<string>();
  const t1 = generateHumiliationTaunt({
    intensity: 'humiliate',
    oppClassification: blunderCls,
    botCandidate: best,
    capturedEnemyPiece: 'q',
    moveNumber: 4,
    usedIds: used,
    lastTauntMoveNumber: -5,
    rng: createSeededRng(7),
  });
  assert.ok(t1 !== null);
  assert.equal(t1!.trigger, 'BLUNDER_HANG_QUEEN');
  assert.ok(t1!.typingDelayMs >= 950, 'Typing delay must look human, not instant');
  used.add(t1!.id);

  const t2 = generateHumiliationTaunt({
    intensity: 'humiliate',
    oppClassification: blunderCls,
    botCandidate: best,
    capturedEnemyPiece: 'q',
    moveNumber: 6,
    usedIds: used,
    lastTauntMoveNumber: 4,
    rng: createSeededRng(7),
  });
  assert.ok(t2 !== null);
  assert.notEqual(t2!.id, t1!.id, 'Should not repeat identical taunt line');
});

test('humanMimicry: Blunder Double-Take triggers slower disbelief pause than forced/book reflex', () => {
  const rng = createSeededRng(101);
  const session = new HumanMimicrySession('shark', 2200, rng);

  // Hanging Queen position (e3 does not defend d5)
  const fen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const chess = new Chess(fen);
  const analysis = analyzePosition(fen, 2, 4);
  const blunderCls = classifyMove({
    playedUci: 'd1d5',
    bestEvalMy: 0.3,
    bestMateMy: null,
    secondEvalMy: 0.1,
    afterEvalMy: -8.2,
    afterMateMy: null,
    bestUci: 'g1f3',
    legalCount: 24,
  });

  const decision = session.chooseMove({
    chess,
    analysis,
    intensity: 'humiliate',
    oppLastClassification: blunderCls,
    secsLeft: 165,
    totalSecs: 180,
    fastDemoScale: 1.0,
  });

  assert.ok(decision !== null);
  assert.equal(decision!.isBlunderDoubleTake, true);
  assert.equal(decision!.isPredatorMode, true);
  assert.ok(decision!.thinkMs >= 1000, `Expected human double-take pause >= 1000ms, got ${decision!.thinkMs}`);
  assert.equal(decision!.candidate.move.to, 'd5', 'Bot must ruthlessly punish the hanging Queen');
  assert.ok(decision!.taunt !== null);

  // Soft-bound smoothing sanity check
  assert.ok(softBound(0.01, 0.36, 10) > 0.14);
  assert.ok(softBound(99, 0.36, 10) < 12.0);
});

test('pythonSuiteGenerator: generates all 3 local files wired to Stockfish Universal & Maia3-23M', () => {
  const files = generateUpgradedPythonSuite({});
  assert.equal(files.length, 3);
  assert.equal(files[0].filename, 'human_logic.py');
  assert.equal(files[1].filename, 'local_upgrade_bridge.py');
  assert.equal(files[2].filename, 'build.bat');
  assert.ok(files[0].code.includes('HumiliationStyleEngine'));
  assert.ok(files[1].code.includes('stockfish-windows-x86-64-universal.exe'));
  assert.ok(files[1].code.includes('UofTCSSLab__Maia3-23M'));
  assert.ok(files[2].code.includes('local_upgrade_bridge'));
});

test('sigmaDriftCursor: generates smooth bounded curve and valid side-by-side ASCII board', () => {
  const rng = createSeededRng(77);
  const fromXY = squareToBoardXY('e2', false, 0.12, rng);
  const toXY = squareToBoardXY('e4', false, 0.12, rng);
  const path = generateSigmaDriftPath(fromXY.x, fromXY.y, toXY.x, toXY.y, rng);
  assert.ok(path.length >= 15, `Expected multi-step curve, got ${path.length}`);
  assert.equal(path[0].x, fromXY.x);
  assert.equal(path[path.length - 1].x, toXY.x);
  assert.equal(path[path.length - 1].y, toXY.y);
  for (const pt of path) {
    assert.ok(pt.x >= 0 && pt.x <= 800 && pt.y >= 0 && pt.y <= 800);
  }

  const ascii = buildSideBySideAscii(new Chess().fen(), false);
  assert.ok(ascii.includes('CAMERA NHÌN THẤY'));
  assert.ok(ascii.includes('8 b b b b b b b b   |   8 r n b q k b n r'));
  assert.ok(ascii.includes('1 W W W W W W W W   |   1 R N B Q K B N R'));
});

