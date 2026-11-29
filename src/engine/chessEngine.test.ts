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
  buildHumanTypingPlan,
  createHumanChatPacingState,
  generateHumiliationTaunt,
  generateQuickTaunt,
  scoreHumiliationMove,
} from './humiliationEngine';
import { HumanMimicrySession, selectSafePremove, softBound } from './humanMimicry';
import { generateUpgradedPythonSuite } from './pythonSuiteGenerator';
import {
  buildSideBySideAscii,
  estimateFittsDurationMs,
  generateBallisticInertiaPath,
  generateReleaseGlidePath,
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

test('humiliationEngine: activates Predator mode and generates non-repeating bilingual taunts on blunder', () => {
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
    lang: 'vi',
    rng: createSeededRng(7),
  });
  assert.ok(t1 !== null);
  assert.equal(t1!.trigger, 'BLUNDER_HANG_QUEEN');
  assert.equal(t1!.lang, 'vi');
  assert.ok(t1!.typingDelayMs >= 780, 'Typing delay must look human, not instant');
  used.add(t1!.id);

  const t2 = generateHumiliationTaunt({
    intensity: 'humiliate',
    oppClassification: blunderCls,
    botCandidate: best,
    capturedEnemyPiece: 'q',
    moveNumber: 8,
    usedIds: used,
    lastTauntMoveNumber: 4,
    lang: 'en',
    rng: createSeededRng(7),
  });
  assert.ok(t2 !== null);
  assert.equal(t2!.lang, 'en');
  assert.notEqual(t2!.id, t1!.id, 'Should not repeat identical taunt line');

  // OPP_SLOW_BLUNDER trigger when opponent thought >= 7.5s and made a ?? non-hanging-queen blunder
  const slowTaunt = generateHumiliationTaunt({
    intensity: 'humiliate',
    oppClassification: blunderCls,
    botCandidate: { ...best, motifs: [], seeGain: 0 },
    capturedEnemyPiece: undefined,
    moveNumber: 12,
    usedIds: new Set<string>(),
    lastTauntMoveNumber: -5,
    lang: 'en',
    oppThinkSec: 10.2,
    rng: createSeededRng(11),
  });
  assert.ok(slowTaunt !== null);
  assert.equal(slowTaunt!.trigger, 'OPP_SLOW_BLUNDER');

  const quick = generateQuickTaunt('humiliate', 'en', createSeededRng(3));
  assert.ok(quick.text.length > 4);
  assert.ok(quick.wpm >= 60);
});

test('humiliationEngine: buildHumanTypingPlan ends on exact target text and models realistic typo + backspace', () => {
  // Deterministic low-value RNG to trigger a typo + backspace correction
  let stepIdx = 0;
  const typoRng = () => {
    const vals = [0.05, 0.05, 0.05, 0.05, 0.4, 0.5, 0.6];
    return vals[stepIdx++ % vals.length];
  };
  const target = 'nah bro aint no way you hung that queen';
  const plan = buildHumanTypingPlan(target, 74, typoRng);
  assert.ok(plan.length > target.length, 'Expected extra typo + backspace steps');
  assert.ok(plan.some((s) => s.isTypo), 'Expected at least one simulated QWERTY typo');
  assert.ok(plan.some((s) => s.isBackspace), 'Expected backspace self-correction after typo');
  assert.equal(plan[plan.length - 1].textSoFar, target);
});

test('humanMimicry: Blunder Double-Take, Out-of-Book Cliff, and Wake-Up Latency delay factors work accurately', () => {
  const rng = createSeededRng(101);
  const session = new HumanMimicrySession('shark', 2200, rng);

  // Hanging Queen position + opponent thought 9.5s -> triggers DoubleTake + WakeUp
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
    oppThinkSec: 9.5,
    chatLang: 'en',
    fastDemoScale: 1.0,
  });

  assert.ok(decision !== null);
  assert.equal(decision!.isBlunderDoubleTake, true);
  assert.equal(decision!.isPredatorMode, true);
  assert.ok(decision!.thinkMs >= 1000, `Expected human double-take pause >= 1000ms, got ${decision!.thinkMs}`);
  assert.ok(decision!.delayFactors.includes('DoubleTake'));
  assert.ok(decision!.delayFactors.some((f) => f.startsWith('WakeUp+')));
  assert.equal(decision!.candidate.move.to, 'd5', 'Bot must ruthlessly punish the hanging Queen');
  assert.ok(decision!.taunt !== null);

  // Out-of-Book Cognitive Cliff on a fresh session leaving book at move 5
  const freshSession = new HumanMimicrySession('fox', 2200, createSeededRng(202));
  const nonBookFen = 'r1bqkb1r/pp2pppp/2np1n2/2p5/2B1P3/2NP1N2/PPP2PPP/R1BQK2R b KQkq - 1 5';
  const nbChess = new Chess(nonBookFen);
  const nbAnalysis = analyzePosition(nonBookFen, 2, 4);
  const nbDec = freshSession.chooseMove({
    chess: nbChess,
    analysis: nbAnalysis,
    intensity: 'ruthless',
    oppLastClassification: null,
    secsLeft: 240,
    totalSecs: 300,
    oppThinkSec: 0.8,
    fastDemoScale: 1.0,
  });
  assert.ok(nbDec !== null);
  assert.ok(nbDec!.delayFactors.includes('OutOfBookCliff'), `Expected OutOfBookCliff, got ${nbDec!.delayFactors}`);

  // Soft-bound smoothing sanity check
  assert.ok(softBound(0.01, 0.36, 10) > 0.14);
  assert.ok(softBound(99, 0.36, 10) < 12.0);
});

test('humanMimicry v3.2: Fast-Path optimizes opening & forced moves with high mouseUrgency and minimal AR lag', () => {
  const rng = createSeededRng(303);
  const session = new HumanMimicrySession('shark', 2250, rng);

  // Move 1 opening should trigger FastOpening with fast reflex & snappy urgency
  const startChess = new Chess();
  const startAnalysis = analyzePosition(startChess.fen(), 2, 4);
  const opDec = session.chooseMove({
    chess: startChess,
    analysis: startAnalysis,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 295,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(opDec !== null);
  assert.equal(opDec!.isFastReflex, true);
  assert.ok(opDec!.mouseUrgency >= 1.4, `Expected fast opening mouseUrgency >= 1.4, got ${opDec!.mouseUrgency}`);
  assert.ok(opDec!.delayFactors.includes('FastOpening'), `Expected FastOpening, got ${opDec!.delayFactors}`);
  assert.ok(opDec!.rawHumanSec <= 1.25, `Opening move should be snappy, got ${opDec!.rawHumanSec}s`);

  // Forced single legal move (King in check with only 1 escape square) must trigger ForcedFast
  // White King on h1, Black Rook on a1 giving check, White pawns on g2, h2 -> only legal move is not possible; let's use a 1-legal-move FEN:
  // White King h1, pawns f2, g2, h2; Black Rook a1; White Rook d2 -> only legal move is Rd2-d1? No, a1 checks h1 along rank 1 -> Rd1 blocks!
  const forcedFen = '6k1/5ppp/8/8/8/8/3R1PPP/r6K w - - 0 30';
  const forcedChess = new Chess(forcedFen);
  assert.equal(forcedChess.moves().length, 1);
  const forcedAnalysis = analyzePosition(forcedFen, 2, 3);
  const forcedDec = session.chooseMove({
    chess: forcedChess,
    analysis: forcedAnalysis,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 210,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(forcedDec !== null);
  assert.equal(forcedDec!.isFastReflex, true);
  assert.ok(forcedDec!.delayFactors.includes('ForcedFast'));
  assert.ok(forcedDec!.mouseUrgency >= 1.55);
  assert.ok(forcedDec!.rawHumanSec <= 1.15);
});

test('pythonSuiteGenerator: generates all 4 local v3.2 files wired to Ballistic Inertia, Fast-Path Delay, Stockfish Universal, Maia3-23M & .ico icon', () => {
  const files = generateUpgradedPythonSuite({});
  assert.equal(files.length, 4);
  assert.equal(files[0].filename, 'human_logic.py');
  assert.equal(files[1].filename, 'local_upgrade_bridge.py');
  assert.equal(files[2].filename, 'generate_phantom_icon.py');
  assert.equal(files[3].filename, 'build.bat');
  assert.ok(files[0].code.includes('HumiliationStyleEngine'));
  assert.ok(files[0].code.includes('FastOpening'));
  assert.ok(files[0].code.includes('is_fast_reflex'));
  assert.ok(files[1].code.includes('stockfish-windows-x86-64-universal.exe'));
  assert.ok(files[1].code.includes('UofTCSSLab__Maia3-23M'));
  assert.ok(files[1].code.includes('find_chat_input_box'));
  assert.ok(files[1].code.includes('apply_phantom_app_icon'));
  assert.ok(files[1].code.includes('install_ballistic_mouse_upgrade'));
  assert.ok(files[2].code.includes('generate_phantom_ico'));
  assert.ok(files[3].code.includes('--icon') && files[3].code.includes('phantom_chess.ico') && files[3].code.includes('--add-data'));
  assert.ok(files[3].code.includes('local_upgrade_bridge'));
});

test('sigmaDriftCursor v3.2: Fitts Law scaling, 2nd-order ballistic inertia with velocity carry-over & release glide', () => {
  const rng = createSeededRng(77);

  // Fitts's Law: longer distance takes longer (logarithmically), higher urgency is faster
  const shortMs = estimateFittsDurationMs(100, 1.15, false, () => 0.5);
  const longMs = estimateFittsDurationMs(650, 1.15, false, () => 0.5);
  const urgentLongMs = estimateFittsDurationMs(650, 1.65, false, () => 0.5);
  assert.ok(longMs > shortMs, `Expected longMs (${longMs}) > shortMs (${shortMs})`);
  assert.ok(urgentLongMs < longMs, `Expected urgentLongMs (${urgentLongMs}) < longMs (${longMs})`);
  assert.ok(urgentLongMs <= 215, `Expected snappy urgent flick <= 215ms, got ${urgentLongMs}ms`);

  const fromXY = squareToBoardXY('e2', false, 0.12, rng);
  const toXY = squareToBoardXY('e6', false, 0.12, rng);
  const resZeroVel = generateBallisticInertiaPath(fromXY.x, fromXY.y, toXY.x, toXY.y, createSeededRng(88), {
    urgency: 1.35,
  });
  const resWithVel = generateBallisticInertiaPath(fromXY.x, fromXY.y, toXY.x, toXY.y, createSeededRng(88), {
    initialVx: 750,
    initialVy: 0,
    urgency: 1.35,
  });

  assert.ok(resZeroVel.points.length >= 15);
  assert.equal(resZeroVel.points[0].x, fromXY.x);
  assert.equal(resZeroVel.points[resZeroVel.points.length - 1].x, toXY.x);
  assert.equal(resZeroVel.points[resZeroVel.points.length - 1].y, toXY.y);

  // Residual horizontal velocity must curve the initial trajectory rightwards (+x) compared to zero initial velocity
  const earlyZero = resZeroVel.points[4];
  const earlyVel = resWithVel.points[4];
  assert.ok(earlyVel.x > earlyZero.x + 2, `Expected inertia carry-over to deflect early x (${earlyVel.x} vs ${earlyZero.x})`);

  // Backward-compatible wrapper still yields bounded points
  const path = generateSigmaDriftPath(fromXY.x, fromXY.y, toXY.x, toXY.y, rng);
  for (const pt of path) {
    assert.ok(pt.x >= 0 && pt.x <= 800 && pt.y >= 0 && pt.y <= 800);
  }

  // Post-release inertial glide follows movement direction smoothly
  const glide = generateReleaseGlidePath(450, 350, 0, -250, 250, createSeededRng(12));
  assert.ok(glide.length >= 5);
  assert.ok(glide[glide.length - 1].y < 350, 'Release glide should continue slightly upward along drag vector');

  const ascii = buildSideBySideAscii(new Chess().fen(), false);
  assert.ok(ascii.includes('CAMERA NHÌN THẤY'));
  assert.ok(ascii.includes('8 b b b b b b b b   |   8 r n b q k b n r'));
  assert.ok(ascii.includes('1 W W W W W W W W   |   1 R N B Q K B N R'));
});

test('humanMimicry v3.3: selectSafePremove allows zero-risk recaptures (<=10s) and rejects risky blind premoves', () => {
  // Black to move: Black's pawn on d5 is predicted to capture White's pawn on e4 (d5e4);
  // White's knight on c3 recaptures on e4 (c3e4) -> zero-risk RecaptureAutoCancel premove!
  const recapFen = 'rnbqkbnr/ppp1pppp/8/3p4/4P3/2N5/PPPP1PPP/R1BQKBNR b KQkq - 1 2';
  const pmOk = selectSafePremove(recapFen, 'd5e4', 'c3e4', 8.5);
  assert.ok(pmOk !== null);
  assert.equal(pmOk!.uci, 'c3e4');
  assert.equal(pmOk!.reason, 'RecaptureAutoCancel');

  // Must NOT premove when clock is comfortable (> 10s)
  assert.equal(selectSafePremove(recapFen, 'd5e4', 'c3e4', 25.0), null);

  // Must NOT blind-premove a piece onto an opponent-attacked square even at 4s (prevents hanging pieces!)
  // If Black plays e7e6 (not capturing), White premoving c3d5 onto square attacked by Black Queen/pawn is UNSAFE
  assert.equal(selectSafePremove(recapFen, 'e7e6', 'c3d5', 4.0), null);

  // e7e6 opens Black's f8 bishop onto a3 -> selectSafePremove must reject a2a3!
  assert.equal(selectSafePremove(recapFen, 'e7e6', 'a2a3', 4.5), null);

  // Ultra-low-clock (<= 6s) safe pawn push to truly unattacked square (g2g3) IS allowed
  const pmSafe = selectSafePremove(recapFen, 'e7e6', 'g2g3', 4.5);
  assert.ok(pmSafe !== null);
  assert.equal(pmSafe!.reason, 'UltraLowClockSafe');
});

test('humiliationEngine v3.4: enforces human-realistic chat frequency (budget <=3, move+wall-clock cooldown, <18s silence, micro mix)', () => {
  const fen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const analysis = analyzePosition(fen, 1, 2);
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

  // 1. Over a 35-move blitz game full of blunders, midgame taunts MUST stay within human budget (1..3) and respect move+time gaps
  const rng = createSeededRng(42);
  const pacing = createHumanChatPacingState('humiliate', rng);
  const used = new Set<string>();
  const sent: { move: number; timeMs: number; text: string }[] = [];
  let nowMs = 100_000;

  for (let mv = 5; mv <= 39; mv++) {
    nowMs += 9_500; // ~9.5s per move pair
    const t = generateHumiliationTaunt({
      intensity: 'humiliate',
      oppClassification: blunderCls,
      botCandidate: best,
      capturedEnemyPiece: 'q',
      moveNumber: mv,
      usedIds: used,
      lastTauntMoveNumber: pacing.lastTauntMove,
      lang: 'en',
      secsLeft: 140,
      nowMs,
      pacingState: pacing,
      rng,
    });
    if (t) {
      used.add(t.id);
      sent.push({ move: mv, timeMs: nowMs, text: t.text });
    }
  }

  assert.ok(sent.length >= 1 && sent.length <= 3, `Expected 1..3 midgame chats in a full game, got ${sent.length}`);
  for (let i = 1; i < sent.length; i++) {
    assert.ok(sent[i].move - sent[i - 1].move >= 3, 'Consecutive chats must have at least 3-move gap');
    assert.ok((sent[i].timeMs - sent[i - 1].timeMs) / 1000 >= 16, 'Consecutive chats must have wall-clock gap');
  }

  // 2. Absolute silence under low clock (< 18s) during midgame
  const lowClockPacing = createHumanChatPacingState('humiliate', createSeededRng(9));
  const lowClockTaunt = generateHumiliationTaunt({
    intensity: 'humiliate',
    oppClassification: blunderCls,
    botCandidate: best,
    capturedEnemyPiece: 'q',
    moveNumber: 25,
    usedIds: new Set<string>(),
    lastTauntMoveNumber: -10,
    lang: 'en',
    secsLeft: 12.5,
    nowMs: 200_000,
    pacingState: lowClockPacing,
    rng: createSeededRng(9),
  });
  assert.equal(lowClockTaunt, null, 'Must stay completely silent midgame when secsLeft < 18s');

  // 3. Across 30 fresh games, micro-reactions (<= 16 chars) should make up a healthy natural share (>= 25%)
  let shortCount = 0;
  let totalGenerated = 0;
  for (let seed = 1; seed <= 30; seed++) {
    const r = createSeededRng(seed * 17);
    const p = createHumanChatPacingState('humiliate', r);
    const t = generateHumiliationTaunt({
      intensity: 'humiliate',
      oppClassification: blunderCls,
      botCandidate: best,
      capturedEnemyPiece: 'q',
      moveNumber: 10,
      usedIds: new Set<string>(),
      lastTauntMoveNumber: -10,
      lang: 'en',
      secsLeft: 180,
      nowMs: 100_000,
      pacingState: p,
      rng: r,
    });
    if (t) {
      totalGenerated++;
      if (t.text.length <= 16) shortCount++;
    }
  }
  assert.ok(totalGenerated >= 10, `Expected enough samples, got ${totalGenerated}`);
  assert.ok(shortCount / totalGenerated >= 0.25, `Expected natural micro-reaction share >=25%, got ${shortCount}/${totalGenerated}`);
});



