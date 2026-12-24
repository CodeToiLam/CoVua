import test from 'node:test';
import assert from 'node:assert/strict';
import { Chess } from 'chess.js';
import {
  analyzePosition,
  classifyMove,
  computeSEE,
  EngineCandidate,
  evaluateBoardCp,
  expectedPoints,
  extractTacticalMotifs,
  findHangingPieces,
  PositionAnalysis,
} from './chessCore';
import {
  buildHumanTypingPlan,
  createHumanChatPacingState,
  generateHumiliationTaunt,
  generateQuickTaunt,
  scoreHumiliationMove,
} from './humiliationEngine';
import {
  BRILLIANT_SHIELD_MOVES,
  EARLY_PRECISION_SHIELD_MAX_MOVE,
  GREAT_SHIELD_MOVES,
  HumanMimicrySession,
  PERSONA_ARCHETYPES,
  selectSafePremove,
  softBound,
} from './humanMimicry';
import {
  exportRepertoireAsPlainBook,
  getCompiledRepertoire,
  lookupRepertoire,
} from './openingRepertoire';
import { BulletPredictionEngine } from './bulletPredictor';
import fs from 'node:fs';
import path from 'node:path';
import {
  PYTHON_SUITE_META,
  type PythonSuiteConfig,
  type PythonSuiteFilename,
  buildPythonSuiteFromSources,
} from './pythonSuiteGenerator';

function generateUpgradedPythonSuite(config: PythonSuiteConfig = {}) {
  const sources = Object.fromEntries(
    PYTHON_SUITE_META.map((m) => [
      m.filename,
      fs.readFileSync(path.resolve(process.cwd(), m.filename), 'utf8'),
    ])
  ) as Record<PythonSuiteFilename, string>;
  return buildPythonSuiteFromSources(sources, config);
}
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
  assert.equal(opDec!.isFastReflex, false);
  assert.ok(opDec!.mouseUrgency >= 1.15, `Expected natural opening mouseUrgency >= 1.15, got ${opDec!.mouseUrgency}`);
  assert.ok(opDec!.delayFactors.includes('BookOpening'), `Expected BookOpening, got ${opDec!.delayFactors}`);
  assert.ok(
    opDec!.rawHumanSec >= 0.9 && opDec!.rawHumanSec <= 1.7,
    `Opening move 1 should be natural 0.9s-1.7s, got ${opDec!.rawHumanSec}s`
  );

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

test('pythonSuiteGenerator: generates all 9 local files wired to Maia3-79M, Brain/Soul/Arm, 24N LTC+LIF, Facets/Plan, Avatar Director, Hybrid NIM/Local Client, Lichess Gate, Safety Locks, Stockfish Universal & .ico icon', () => {
  const files = generateUpgradedPythonSuite({});
  assert.equal(files.length, 9);
  assert.equal(files[0].filename, 'human_logic.py');
  assert.equal(files[1].filename, 'local_upgrade_bridge.py');
  assert.equal(files[2].filename, 'shiro_neural_core.py');
  assert.equal(files[3].filename, 'shiro_facets_plan.py');
  assert.equal(files[4].filename, 'shiro_avatar_director.py');
  assert.equal(files[5].filename, 'shiro_nim_client.py');
  assert.equal(files[6].filename, 'shiro_lichess_gate.py');
  assert.equal(files[7].filename, 'generate_phantom_icon.py');
  assert.equal(files[8].filename, 'build.bat');
  assert.ok(files[0].code.includes('PERSONAL_OPENING_BOOK'));
  assert.ok(files[0].code.includes('SoulEngine'));
  assert.ok(files[0].code.includes('ArmCommand'));
  assert.ok(files[0].code.includes('ebbinghaus_retention'));
  assert.ok(files[1].code.includes('stockfish-windows-x86-64-universal.exe'));
  assert.ok(files[1].code.includes('UofTCSSLab__Maia3-79M'));
  assert.ok(files[1].code.includes('PanicKillSwitchMonitor'));
  assert.ok(files[1].code.includes('DEFAULT_AUTO_PLAY_ON_BOOT = False'));
  assert.ok(files[1].code.includes('HUMAN_TOUCH_INTERRUPT_PX = 25.0'));
  assert.ok(files[1].code.includes('apply_phantom_app_icon'));
  assert.ok(files[2].code.includes('ShiroNeuralCore') && files[2].code.includes('step_liquid_ode'));
  assert.ok(files[3].code.includes('FacetController') && files[3].code.includes('build_greedy_short_plan'));
  assert.ok(files[4].code.includes('ShiroAvatarDirector') && files[4].code.includes('react_yandere_jumpscare.webp'));
  assert.ok(files[5].code.includes('DEFAULT_NIM_MODELS') && files[5].code.includes('stream_hybrid_shiro_thought'));
  assert.ok(files[6].code.includes('ShiroLichessGate') && files[6].code.includes('ShiroLichessHomemade'));
  assert.ok(files[7].code.includes('generate_phantom_ico'));
  assert.ok(files[8].code.includes('--icon') && files[8].code.includes('phantom_chess.ico') && files[8].code.includes('--add-data'));
  assert.ok(files[8].code.includes('local_upgrade_bridge') && files[8].code.includes('qwebp.dll'));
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

test('openingRepertoire: compiles pruned 4-opening Cute Brutal Gambit Girl repertoire legally (no Jobava/Najdorf/Danish/Scotch/Englund)', () => {
  const compiled = getCompiledRepertoire();
  assert.ok(compiled.size >= 45, `Expected compact focused repertoire >= 45 positions, got ${compiled.size}`);

  const lookupAfter = (moves: string[]) => {
    const c = new Chess();
    for (const m of moves) {
      const ok = c.move(m);
      assert.ok(ok, `Setup move ${m} must be legal in sequence [${moves.join(' ')}]`);
    }
    return lookupRepertoire(c.fen());
  };

  // White Move 1: ALWAYS 1.e4 (never 1.d4 Jobava!)
  const w1 = lookupAfter([]);
  assert.ok(w1 && w1.choices.length === 1 && w1.choices[0].uci === 'e2e4');

  // 1. White vs 1...e5: ALWAYS King's Gambit 2.f4 (no Danish d4, no Scotch/Evans Nf3!)
  const wVsE5 = lookupAfter(['e4', 'e5']);
  assert.ok(wVsE5 && wVsE5.choices.length === 1 && wVsE5.choices[0].uci === 'f2f4');

  // King's Gambit Muzio sacrifice 5.O-O
  const wMuzio = lookupAfter(['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4']);
  assert.ok(wMuzio && wMuzio.choices[0].uci === 'e1g1');

  // 2. White vs 1...c5: Smith-Morra Gambit 2.d4 cxd4 3.c3
  const wVsC5 = lookupAfter(['e4', 'c5']);
  assert.ok(wVsC5 && wVsC5.choices[0].uci === 'd2d4');
  const wMorraC3 = lookupAfter(['e4', 'c5', 'd4', 'cxd4']);
  assert.ok(wMorraC3 && wMorraC3.choices[0].uci === 'c2c3');

  // Forced small sidelines vs Caro-Kann (Fantasy / Hillbilly) & French (3.Nc3)
  const wVsCaro = lookupAfter(['e4', 'c6', 'd4', 'd5']);
  assert.ok(wVsCaro && wVsCaro.choices[0].uci === 'f2f3');
  const wVsCaroHill = lookupAfter(['e4', 'c6']);
  assert.ok(wVsCaroHill && wVsCaroHill.choices.some((ch) => ch.uci === 'f1c4'));
  const wVsFrench = lookupAfter(['e4', 'e6', 'd4', 'd5']);
  assert.ok(wVsFrench && wVsFrench.choices[0].uci === 'b1c3');

  // 3. Black vs 1.e4: Stafford Gambit (NO Sicilian Najdorf/Dragon!)
  const bVsE4 = lookupAfter(['e4']);
  assert.ok(bVsE4 && bVsE4.choices.length === 1 && bVsE4.choices[0].uci === 'e7e5');
  const bStafford = lookupAfter(['e4', 'e5', 'Nf3', 'Nf6', 'Nxe5']);
  assert.ok(bStafford && bStafford.choices[0].uci === 'b8c6');
  // Smooth Rousseau (...f5) when knight doesn't block f-pawn; aggressive Nxe4 when White plays 3.Bc4 vs 2...Nf6
  const bAfterBc4 = lookupAfter(['e4', 'e5', 'Nf3', 'Nf6', 'Bc4']);
  assert.ok(bAfterBc4 && bAfterBc4.choices[0].uci === 'f6e4');
  const bRousseauNc6 = lookupAfter(['e4', 'e5', 'Nf3', 'Nc6', 'Bc4']);
  assert.ok(bRousseauNc6 && bRousseauNc6.choices[0].uci === 'f7f5');

  // 4. Black vs 1.d4: Budapest Gambit (NO Englund 1...e5!) + Fajarowicz trap
  const bVsD4 = lookupAfter(['d4']);
  assert.ok(bVsD4 && bVsD4.choices.length === 1 && bVsD4.choices[0].uci === 'g8f6');
  const bBudapest = lookupAfter(['d4', 'Nf6', 'c4']);
  assert.ok(bBudapest && bBudapest.choices[0].uci === 'e7e5');
  const bBudapestChoices = lookupAfter(['d4', 'Nf6', 'c4', 'e5', 'dxe5']);
  assert.ok(bBudapestChoices);
  assert.ok(bBudapestChoices!.choices.some((c) => c.uci === 'f6g4'), 'Must include Budapest mainline Ng4');
  assert.ok(bBudapestChoices!.choices.some((c) => c.uci === 'f6e4'), 'Must include Fajarowicz trap Ne4');

  // Plain book export matches compiled size
  const plain = exportRepertoireAsPlainBook();
  assert.equal(Object.keys(plain).length, compiled.size);
});

test('humanMimicry & Python suite: plays King\'s/Budapest loyally, triggers salty pivot when losing + opening penalty, and syncs Python', () => {
  assert.equal(PERSONA_ARCHETYPES[0].id, 'berserker');

  // 1. White vs 1...e5 loyally plays King's Gambit (f2f4)
  const afterE4E5 = new Chess();
  afterE4E5.move('e4');
  afterE4E5.move('e5');
  const analysisE4E5 = analyzePosition(afterE4E5.fen(), 2, 5);
  const sess = new HumanMimicrySession('berserker', 2200, createSeededRng(31));
  const dec = sess.chooseMove({
    chess: new Chess(afterE4E5.fen()),
    analysis: analysisE4E5,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 290,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(dec !== null);
  assert.equal(dec!.isBookMove, true);
  assert.equal(dec!.candidate.uci, 'f2f4');

  // 2. Black vs 1.d4 Nf6 2.c4 loyally plays Budapest Gambit (e7e5)
  const bPos = new Chess();
  for (const mv of ['d4', 'Nf6', 'c4']) bPos.move(mv);
  const bAn = analyzePosition(bPos.fen(), 2, 5);
  const bSess = new HumanMimicrySession('berserker', 2200, createSeededRng(17));
  const bDec = bSess.chooseMove({
    chess: new Chess(bPos.fen()),
    analysis: bAn,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 280,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(bDec !== null);
  assert.equal(bDec!.candidate.uci, 'e7e5', `Expected Budapest Gambit e7e5, got ${bDec!.candidate.uci}`);
  assert.ok(bDec!.openingLineVi?.includes('Budapest'));

  // 3. Salty Pivot at move 3 when losing streak >= 2 AND mistake_memory penalizes opening move
  const kgExf4 = new Chess();
  for (const mv of ['e4', 'e5', 'f4', 'exf4']) kgExf4.move(mv);
  const kgAn = analyzePosition(kgExf4.fen(), 2, 5);
  const pivotSess = new HumanMimicrySession('berserker', 2200, createSeededRng(9));
  const pDec = pivotSess.chooseMove({
    chess: new Chess(kgExf4.fen()),
    analysis: kgAn,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 270,
    totalSecs: 300,
    fastDemoScale: 1.0,
    saltyPivot: {
      lossStreak: 2,
      hasOpeningMemoryPenalty: true,
      penalizedUci: 'g1f3',
    },
  });
  assert.ok(pDec !== null);
  assert.equal(pDec!.isSaltyPivot, true);
  assert.equal(pDec!.candidate.uci, 'f1c4', `Expected Bishop pivot f1c4, got ${pDec!.candidate.uci}`);
  assert.ok(pDec!.saltyPivotBark?.includes('đổi vị xíu thôi~'));

  // 4. Manic Berserker style: penalizes boring queen-trade in equal sharp position and rewards flank/king-zone attack
  const sharpFen = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 10';
  const sharpChess = new Chess(sharpFen);
  const sharpAn = analyzePosition(sharpFen, 2, 6);
  const bestCand = sharpAn.candidates[0];
  const h4Move = sharpChess.moves({ verbose: true }).find((m) => m.from === 'h2' && m.to === 'h4')!;
  const kb1Move = sharpChess.moves({ verbose: true }).find((m) => m.from === 'c1' && m.to === 'b1')!;
  assert.ok(h4Move && kb1Move);
  const h4Score = scoreHumiliationMove({
    chess: sharpChess,
    candidate: { ...bestCand, move: h4Move, uci: 'h2h4', san: 'h4', myEval: bestCand.myEval - 0.1, motifs: [] },
    bestCandidate: bestCand,
    intensity: 'humiliate',
    oppLastClassification: null,
    oppHungPieceValue: 0,
  });
  const kb1Score = scoreHumiliationMove({
    chess: sharpChess,
    candidate: { ...bestCand, move: kb1Move, uci: 'c1b1', san: 'Kb1', myEval: bestCand.myEval - 0.1, motifs: [] },
    bestCandidate: bestCand,
    intensity: 'humiliate',
    oppLastClassification: null,
    oppHungPieceValue: 0,
  });
  assert.equal(h4Score.manicActive, true);
  assert.ok(h4Score.chaosScore > kb1Score.chaosScore, `Expected flank storm h4 (${h4Score.chaosScore}) > passive Kb1 (${kb1Score.chaosScore})`);

  // 5. Python suite v4.1 pruned 4-opening sync check
  const files = generateUpgradedPythonSuite({});
  assert.ok(files[0].code.includes('GAMBIT_BOOK'));
  assert.ok(files[0].code.includes('GAMBIT_PIVOT_BOOK'));
  assert.ok(files[0].code.includes('should_salty_pivot_opening'));
  assert.ok(files[0].code.includes("King's Gambit · Muzio"), 'Python book must include King\'s Gambit Muzio');
  assert.ok(files[0].code.includes('Smith-Morra Gambit'), 'Python book must include Smith-Morra Gambit');
  assert.ok(files[0].code.includes('Stafford Gambit'), 'Python book must include Stafford Gambit');
  assert.ok(files[0].code.includes('Budapest · Fajarowicz'), 'Python book must include Budapest Fajarowicz');
  assert.ok(files[0].code.includes('đổi vị xíu thôi~'), 'Python bark bank must include salty pivot line');
});

test('Early-Game 20-Move Precision Shield v3.9: strictly blocks sloppy/hanging moves on moves <=20 while keeping opening gambits & post-20 variance intact', () => {
  assert.equal(EARLY_PRECISION_SHIELD_MAX_MOVE, 20);

  // Non-book middlegame position on move 19 & 20 vs same board on move 21 & 26
  const fenMove19 = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 19';
  const fenMove20 = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 20';
  const fenMove21 = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 21';
  const fenMove26 = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 26';

  const makeControlledAnalysis = (fen: string): PositionAnalysis => {
    const c = new Chess(fen);
    const legal = c.moves({ verbose: true });
    const kb1 = legal.find((m) => m.from === 'c1' && m.to === 'b1')!;
    const g4 = legal.find((m) => m.from === 'g2' && m.to === 'g4')!;
    const h4 = legal.find((m) => m.from === 'h2' && m.to === 'h4')!;
    const bc4 = legal.find((m) => m.from === 'f1' && m.to === 'c4')!;
    const bh6 = legal.find((m) => m.from === 'e3' && m.to === 'h6')!;
    assert.ok(kb1 && g4 && h4 && bc4 && bh6);

    const cands: EngineCandidate[] = [
      {
        move: kb1,
        uci: 'c1b1',
        san: kb1.san,
        evalWhite: 0.65,
        myEval: 0.65,
        mate: null,
        myMate: null,
        pv: ['c1b1'],
        motifs: [],
        seeGain: 0,
        leavesHanging: false,
      },
      {
        move: g4,
        uci: 'g2g4',
        san: g4.san,
        evalWhite: 0.51, // cpLoss = 0.14 (within 0.24 shield -> allowed sharp move)
        myEval: 0.51,
        mate: null,
        myMate: null,
        pv: ['g2g4'],
        motifs: [],
        seeGain: 0,
        leavesHanging: false,
      },
      {
        move: h4,
        uci: 'h2h4',
        san: h4.san,
        evalWhite: 0.37, // cpLoss = 0.28 (exceeds 0.24 early shield -> MUST be blocked on <= 20, allowed on > 20)
        myEval: 0.37,
        mate: null,
        myMate: null,
        pv: ['h2h4'],
        motifs: [],
        seeGain: 0,
        leavesHanging: false,
      },
      {
        move: bc4,
        uci: 'f1c4',
        san: bc4.san,
        evalWhite: 0.47, // cpLoss = 0.18 but leavesHanging=true & not sacrifice -> MUST be blocked on <= 20
        myEval: 0.47,
        mate: null,
        myMate: null,
        pv: ['f1c4'],
        motifs: [],
        seeGain: 0,
        leavesHanging: true,
      },
      {
        move: bh6,
        uci: 'e3h6',
        san: bh6.san,
        evalWhite: -8.0, // Walks into forced mate -> MUST be blocked
        myEval: -8.0,
        mate: -2,
        myMate: -2,
        pv: ['e3h6'],
        motifs: [],
        seeGain: 0,
        leavesHanging: true,
      },
    ];

    return {
      fen,
      phase: 'MIDDLEGAME',
      tension: 0.45,
      evalWhite: 0.65,
      mate: null,
      candidates: cands,
      hangingSquares: [],
      threatMoveSan: null,
    };
  };

  // 1. Moves 19 and 20: Shield active, NEVER selects sloppy (h2h4), hanging (f1c4), or mate-blunder (e3h6)
  for (const fen of [fenMove19, fenMove20]) {
    const an = makeControlledAnalysis(fen);
    for (let seed = 1; seed <= 30; seed++) {
      const sess = new HumanMimicrySession('berserker', 1650, createSeededRng(seed * 23));
      const dec = sess.chooseMove({
        chess: new Chess(fen),
        analysis: an,
        intensity: 'humiliate',
        oppLastClassification: null,
        secsLeft: 240,
        totalSecs: 300,
        fastDemoScale: 1.0,
      });
      assert.ok(dec !== null);
      assert.equal(dec!.isEarlyShieldActive, true);
      assert.ok(dec!.delayFactors.includes('Shield20'), 'Non-book shielded move must tag Shield20');
      assert.ok(
        dec!.candidate.uci === 'c1b1' || dec!.candidate.uci === 'g2g4',
        `Early shield on move ${new Chess(fen).moveNumber()} leaked sloppy/hanging move: ${dec!.candidate.uci}`
      );
    }
  }

  // 2. Moves 21 and 26 (after move 20): Shield turns off and normal variance resumes
  for (const fenAfter of [fenMove21, fenMove26]) {
    const anAfter = makeControlledAnalysis(fenAfter);
    let pickedH4After20 = 0;
    for (let seed = 1; seed <= 40; seed++) {
      const sess = new HumanMimicrySession('berserker', 1650, createSeededRng(seed * 19));
      const dec = sess.chooseMove({
        chess: new Chess(fenAfter),
        analysis: anAfter,
        intensity: 'humiliate',
        oppLastClassification: null,
        secsLeft: 200,
        totalSecs: 300,
        fastDemoScale: 1.0,
      });
      assert.ok(dec !== null);
      assert.equal(dec!.isEarlyShieldActive, false);
      assert.ok(!dec!.delayFactors.includes('Shield20'));
      if (dec!.candidate.uci === 'h2h4') pickedH4After20++;
    }
    assert.ok(pickedH4After20 >= 1, `After move 20 (${new Chess(fenAfter).moveNumber()}), normal variance should allow 0.28-cp flank push`);
  }

  // 3. scoreHumiliationMove on move 18 strictly rejects 0.35-pawn inaccuracy while rewarding 0.10-pawn aggression
  const c18 = new Chess('r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 18');
  const an18 = makeControlledAnalysis(c18.fen());
  const sloppyScore = scoreHumiliationMove({
    chess: c18,
    candidate: { ...an18.candidates[2], myEval: an18.candidates[0].myEval - 0.35 },
    bestCandidate: an18.candidates[0],
    intensity: 'humiliate',
    oppLastClassification: null,
    oppHungPieceValue: 0,
  });
  assert.ok(sloppyScore.crueltyScore <= -2.5, `Expected strict penalty on move 18 inaccuracy, got ${sloppyScore.crueltyScore}`);

  const soundAggroScore = scoreHumiliationMove({
    chess: c18,
    candidate: { ...an18.candidates[1], myEval: an18.candidates[0].myEval - 0.10 },
    bestCandidate: an18.candidates[0],
    intensity: 'humiliate',
    oppLastClassification: null,
    oppHungPieceValue: 0,
  });
  assert.ok(soundAggroScore.chaosScore > 0, `Expected sound aggressive move on move 18 to keep chaos bonus, got ${soundAggroScore.chaosScore}`);

  // 4. Opening repertoire gambits (<=12 moves) remain unblocked while shield is active
  const muzioPos = new Chess();
  for (const mv of ['e4', 'e5', 'f4', 'exf4', 'Nf3', 'g5', 'Bc4', 'g4']) muzioPos.move(mv);
  const muzioAn = analyzePosition(muzioPos.fen(), 2, 5);
  const vSess = new HumanMimicrySession('berserker', 2200, createSeededRng(7));
  const vDec = vSess.chooseMove({
    chess: new Chess(muzioPos.fen()),
    analysis: muzioAn,
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 290,
    totalSecs: 300,
    fastDemoScale: 1.0,
    tilt: 8.5,
  });
  assert.ok(vDec !== null);
  assert.equal(vDec!.candidate.uci, 'e1g1');
  assert.equal(vDec!.isBookMove, true);
  assert.equal(vDec!.isEarlyShieldActive, true);

  // 5. Synced Python suite v4.1 embeds Anti-Stockfish Maia Top-K & Accuracy Ceiling locks
  const files = generateUpgradedPythonSuite({});
  assert.ok(files[0].code.includes('select_human_fix_move'));
  assert.ok(files[0].code.includes('compute_accuracy_ceiling_temp_bump'));
  assert.ok(files[0].code.includes('compute_attention_fatigue_cost'));
});

test('Bullet 1m Single-Move Safe Predictor v3.8: caps prediction strictly to 1 move, self-balances fast streaks against bot detection, replans cleanly on MISS, and syncs Python', () => {
  // 1. Strictly 1 move per planBatch (even if desiredDepth > 1 is passed)
  const engine = new BulletPredictionEngine(createSeededRng(101));
  const live = new Chess();
  const delays: number[] = [];
  let balancedCount = 0;
  let consecutiveUnbalancedFast = 0;
  let maxConsecutiveFast = 0;

  // Run 5 sequential 1-move predict -> HIT cycles
  for (let cycle = 0; cycle < 5; cycle++) {
    const batch = engine.planBatch({
      fen: live.fen(),
      mySide: 'b',
      reason: cycle === 0 ? 'INITIAL_BATCH' : 'BATCH_COMPLETED',
      desiredDepth: 5, // Must still be strictly capped to 1!
    });
    assert.ok(batch !== null);
    assert.equal(batch!.steps.length, 1, `Expected strictly 1 predicted step (cycle ${cycle}), got ${batch!.steps.length}`);
    const step = batch!.steps[0];
    if (cycle === 0) {
      assert.equal(step.expectedOppUci, 'e2e4', 'Should predict White mainline 1.e4');
      assert.ok(
        step.myPremoveUci === 'c7c5' || step.myPremoveUci === 'e7e5',
        `Expected Black repertoire reply (c5/e5), got ${step.myPremoveUci}`
      );
    }

    const oppRes = live.move({
      from: step.expectedOppUci.slice(0, 2),
      to: step.expectedOppUci.slice(2, 4),
    });
    assert.ok(oppRes, `Predicted opponent move ${step.expectedOppUci} must be legal`);

    const res = engine.resolveOpponentMove({
      fenAfterOppMove: live.fen(),
      oppPlayedUci: step.expectedOppUci,
      mySide: 'b',
      secsLeft: 52 - cycle * 2,
      fastDemoScale: 1.0,
    });
    assert.equal(res.status, 'HIT', `Expected HIT on cycle ${cycle}, got ${res.status}`);
    assert.equal(res.premoveUci, step.myPremoveUci);
    assert.equal(res.remainingInBatch, 0, 'Single-move batch must have 0 remaining steps after HIT');
    delays.push(res.execDelayMs);

    if (res.balanceAdjusted) {
      balancedCount++;
      consecutiveUnbalancedFast = 0;
    } else {
      consecutiveUnbalancedFast++;
      maxConsecutiveFast = Math.max(maxConsecutiveFast, consecutiveUnbalancedFast);
    }

    const myRes = live.move({
      from: res.from!,
      to: res.to!,
      promotion: res.promotion,
    });
    assert.ok(myRes, `Prepared reply ${res.premoveUci} must be legal on board`);
  }

  // Anti-detection invariants: capped fast streak <= 3, >= 1 balanced micro-check beat, non-zero timing variance
  assert.ok(maxConsecutiveFast <= 3, `Fast streak cap breached: ${maxConsecutiveFast}`);
  assert.ok(balancedCount >= 1, `Expected >= 1 anti-bot self-balanced pause across 5 HITs, got ${balancedCount}`);
  const mean = delays.reduce((a, b) => a + b, 0) / delays.length;
  const stdDev = Math.sqrt(delays.reduce((a, b) => a + (b - mean) ** 2, 0) / delays.length);
  assert.ok(stdDev >= 20, `Expected human timing variance (stdDev >= 20ms), got ${stdDev.toFixed(1)}ms`);

  const snapAfterHits = engine.getTelemetry(true);
  assert.equal(snapAfterHits.hits, 5);
  assert.ok(snapAfterHits.stealthScore >= 80, `Expected stealthScore >= 80, got ${snapAfterHits.stealthScore}`);

  // 2. White 1-move prediction after 1.e4 -> surprise off-line move -> MISS & clean 1-move REPLAN
  const whiteEngine = new BulletPredictionEngine(createSeededRng(77));
  const wBoard = new Chess();
  wBoard.move('e4');
  const wBatch1 = whiteEngine.planBatch({
    fen: wBoard.fen(),
    mySide: 'w',
    reason: 'INITIAL_BATCH',
  });
  assert.ok(wBatch1 !== null && wBatch1!.steps.length === 1);
  const expectedOpp = wBatch1!.steps[0].expectedOppUci;

  const surpriseOpp = expectedOpp === 'a7a6' ? 'h7h6' : 'a7a6';
  wBoard.move({ from: surpriseOpp.slice(0, 2), to: surpriseOpp.slice(2, 4) });

  const missRes = whiteEngine.resolveOpponentMove({
    fenAfterOppMove: wBoard.fen(),
    oppPlayedUci: surpriseOpp,
    mySide: 'w',
    secsLeft: 55,
    fastDemoScale: 1.0,
  });
  assert.equal(missRes.status, 'MISS', 'Off-line opponent move must trigger MISS');
  assert.equal(whiteEngine.getNextQueuedStep(), null, 'Stale prediction must be flushed immediately on MISS');
  assert.ok(missRes.execDelayMs >= 200, `Expected human surprise delay >= 200ms on MISS, got ${missRes.execDelayMs}ms`);

  wBoard.move('d4');
  const wBatch2 = whiteEngine.planBatch({
    fen: wBoard.fen(),
    mySide: 'w',
    reason: 'REPLAN_ON_MISS',
  });
  assert.ok(wBatch2 !== null && wBatch2!.steps.length === 1);
  assert.equal(wBatch2!.batchId, wBatch1!.batchId + 1);
  const snapAfterMiss = whiteEngine.getTelemetry(true);
  assert.equal(snapAfterMiss.misses, 1);
  assert.equal(snapAfterMiss.replans, 1);

  // 3. Python suite v4.1 sync check (Bullet/premove + Maia3-79M + Brain/Soul/Arm)
  const files = generateUpgradedPythonSuite({});
  assert.ok(files[0].code.includes('ArmCommand'), 'Python suite must embed ArmCommand');
  assert.ok(files[0].code.includes('SoulEngine'), 'Python suite must embed SoulEngine');
  assert.ok(files[0].code.includes('Maia3-79M'), 'Python suite must reflect Maia3-79M');
});

test('Tactical Precision Shields: 5-move shield on !! and 3-move shield on ! + unshielded blunder guardrails', () => {
  assert.equal(BRILLIANT_SHIELD_MOVES, 5);
  assert.equal(GREAT_SHIELD_MOVES, 3);

  const fenMove25 = 'r1b2rk1/pp2ppbp/2np1np1/q7/3NP3/2N1BP2/PPPQ2PP/2KR1B1R w - - 2 25';

  const makeBrilliantAnalysis = (fen: string): PositionAnalysis => {
    const c = new Chess(fen);
    const ms = c.moves({ verbose: true });
    const sacMove = ms.find((m) => m.from === 'd4' && m.to === 'c6') || ms[0];
    const quietMove = ms.find((m) => m.from === 'c1' && m.to === 'b1') || ms[1];
    return {
      fen,
      phase: 'MIDDLEGAME',
      tension: 0.55,
      evalWhite: 0.7,
      mate: null,
      hangingSquares: [],
      threatMoveSan: null,
      candidates: [
        {
          move: sacMove,
          uci: `${sacMove.from}${sacMove.to}`,
          san: sacMove.san,
          evalWhite: 0.7,
          myEval: 0.7,
          mate: null,
          myMate: null,
          pv: [`${sacMove.from}${sacMove.to}`],
          motifs: [{ type: 'SACRIFICE', labelVi: 'Thí quân chiến thuật', weight: 5.5 }],
          seeGain: -200,
          leavesHanging: true,
        },
        {
          move: quietMove,
          uci: `${quietMove.from}${quietMove.to}`,
          san: quietMove.san,
          evalWhite: 0.25,
          myEval: 0.25,
          mate: null,
          myMate: null,
          pv: [`${quietMove.from}${quietMove.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
      ],
    };
  };

  const makeGreatAnalysis = (fen: string): PositionAnalysis => {
    const c = new Chess(fen);
    const ms = c.moves({ verbose: true });
    const onlyMove = ms.find((m) => m.from === 'c1' && m.to === 'b1') || ms[0];
    const badAlt = ms.find((m) => m.from === 'h2' && m.to === 'h4') || ms[1];
    return {
      fen,
      phase: 'MIDDLEGAME',
      tension: 0.45,
      evalWhite: 0.9,
      mate: null,
      hangingSquares: [],
      threatMoveSan: null,
      candidates: [
        {
          move: onlyMove,
          uci: `${onlyMove.from}${onlyMove.to}`,
          san: onlyMove.san,
          evalWhite: 0.9,
          myEval: 0.9,
          mate: null,
          myMate: null,
          pv: [`${onlyMove.from}${onlyMove.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
        {
          move: badAlt,
          uci: `${badAlt.from}${badAlt.to}`,
          san: badAlt.san,
          evalWhite: -1.4, // huge epGap >= 0.16 so onlyMove is '!' Great
          myEval: -1.4,
          mate: null,
          myMate: null,
          pv: [`${badAlt.from}${badAlt.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
      ],
    };
  };

  const makeFollowupAnalysis = (fen: string): PositionAnalysis => {
    const c = new Chess(fen);
    const ms = c.moves({ verbose: true });
    const kb1 = ms.find((m) => m.from === 'c1' && m.to === 'b1') || ms[0];
    const g4 = ms.find((m) => m.from === 'g2' && m.to === 'g4') || ms[1];
    const h4 = ms.find((m) => m.from === 'h2' && m.to === 'h4') || ms[2];
    const qHang = ms.find((m) => m.piece === 'q') || ms[3];
    return {
      fen,
      phase: 'MIDDLEGAME',
      tension: 0.45,
      evalWhite: 0.65,
      mate: null,
      hangingSquares: [],
      threatMoveSan: null,
      candidates: [
        {
          move: kb1,
          uci: `${kb1.from}${kb1.to}`,
          san: kb1.san,
          evalWhite: 0.65,
          myEval: 0.65,
          mate: null,
          myMate: null,
          pv: [`${kb1.from}${kb1.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
        {
          move: g4,
          uci: `${g4.from}${g4.to}`,
          san: g4.san,
          evalWhite: 0.55,
          myEval: 0.55,
          mate: null,
          myMate: null,
          pv: [`${g4.from}${g4.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
        {
          move: h4,
          uci: `${h4.from}${h4.to}`,
          san: h4.san,
          evalWhite: 0.23, // cpLoss = 0.42 -> MUST be blocked while 5-move !! or 3-move ! shield is active
          myEval: 0.23,
          mate: null,
          myMate: null,
          pv: [`${h4.from}${h4.to}`],
          motifs: [],
          seeGain: 0,
          leavesHanging: false,
        },
        {
          move: qHang,
          uci: `${qHang.from}${qHang.to}`,
          san: qHang.san,
          evalWhite: -8.5, // Queen blunder -> MUST NEVER be selected even unshielded
          myEval: -8.5,
          mate: null,
          myMate: null,
          pv: [`${qHang.from}${qHang.to}`],
          motifs: [],
          seeGain: -950,
          leavesHanging: true,
        },
      ],
    };
  };

  // 1. Playing !! activates a 5-move shield for moves 1..5 after !!, and expires on move 6
  const sBrilliant = new HumanMimicrySession('berserker', 2200, createSeededRng(17));
  const decBril = sBrilliant.chooseMove({
    chess: new Chess(fenMove25),
    analysis: makeBrilliantAnalysis(fenMove25),
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 180,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(decBril !== null);
  assert.equal(decBril!.triggeredShieldSym, '!!');
  assert.equal(decBril!.isTacticalShieldActive, false);

  for (let step = 5; step >= 1; step--) {
    const fDec = sBrilliant.chooseMove({
      chess: new Chess(fenMove25),
      analysis: makeFollowupAnalysis(fenMove25),
      intensity: 'humiliate',
      oppLastClassification: null,
      secsLeft: 175,
      totalSecs: 300,
      fastDemoScale: 1.0,
    });
    assert.ok(fDec !== null);
    assert.equal(fDec!.isTacticalShieldActive, true, `Move after !! (remaining=${step}) must have tactical shield active`);
    assert.equal(fDec!.tacticalShieldSource, '!!');
    assert.equal(fDec!.tacticalShieldMovesRemaining, step);
    assert.ok(fDec!.delayFactors.includes(`Shield!!(${step})`));
    assert.notEqual(fDec!.candidate.uci, 'h2h4', 'Sloppy 0.42-cp move must be blocked during !! 5-move shield');
  }

  const after5 = sBrilliant.chooseMove({
    chess: new Chess(fenMove25),
    analysis: makeFollowupAnalysis(fenMove25),
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 170,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(after5 !== null);
  assert.equal(after5!.isTacticalShieldActive, false, '6th move after !! must have tactical shield expired');

  // 2. Playing ! activates a 3-move shield for moves 1..3 after !, and expires on move 4
  const sGreat = new HumanMimicrySession('berserker', 2200, createSeededRng(31));
  const decGreat = sGreat.chooseMove({
    chess: new Chess(fenMove25),
    analysis: makeGreatAnalysis(fenMove25),
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 180,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(decGreat !== null);
  assert.equal(decGreat!.triggeredShieldSym, '!');

  for (let step = 3; step >= 1; step--) {
    const gDec = sGreat.chooseMove({
      chess: new Chess(fenMove25),
      analysis: makeFollowupAnalysis(fenMove25),
      intensity: 'humiliate',
      oppLastClassification: null,
      secsLeft: 175,
      totalSecs: 300,
      fastDemoScale: 1.0,
    });
    assert.ok(gDec !== null);
    assert.equal(gDec!.isTacticalShieldActive, true);
    assert.equal(gDec!.tacticalShieldSource, '!');
    assert.equal(gDec!.tacticalShieldMovesRemaining, step);
    assert.ok(gDec!.delayFactors.includes(`Shield!(${step})`));
    assert.notEqual(gDec!.candidate.uci, 'h2h4', 'Sloppy 0.42-cp move must be blocked during ! 3-move shield');
  }

  const after3 = sGreat.chooseMove({
    chess: new Chess(fenMove25),
    analysis: makeFollowupAnalysis(fenMove25),
    intensity: 'humiliate',
    oppLastClassification: null,
    secsLeft: 170,
    totalSecs: 300,
    fastDemoScale: 1.0,
  });
  assert.ok(after3 !== null);
  assert.equal(after3!.isTacticalShieldActive, false, '4th move after ! must have tactical shield expired');

  // 3. Audit guardrails: extractTacticalMotifs NEVER tags a Queen blunder (+10 -> +1.5) as SACRIFICE,
  //    and unshielded chooseMove NEVER hangs a Queen or walks into forced mate or gives away pieces when winning (+5.0 -> +4.7)
  const blunderQueenFen = '4k3/8/8/8/8/8/4Q3/4K3 w - - 0 22';
  const bqChess = new Chess(blunderQueenFen);
  const qMove = bqChess.moves({ verbose: true }).find((m) => m.from === 'e2' && m.to === 'e7');
  assert.ok(qMove);
  const falseSacMotifs = extractTacticalMotifs(bqChess, qMove!, 1.5, null, 10.0);
  assert.equal(
    falseSacMotifs.some((m) => m.type === 'SACRIFICE'),
    false,
    'Hanging Queen when ahead (+10 -> +1.5) must NEVER be tagged as SACRIFICE'
  );

  // Even if eval barely drops (+5.0 -> +4.72, cpLoss = 0.28), hanging a piece when winning must NOT be tagged as SACRIFICE
  const falseWinSacMotifs = extractTacticalMotifs(bqChess, qMove!, 4.72, null, 5.0);
  assert.equal(
    falseWinSacMotifs.some((m) => m.type === 'SACRIFICE'),
    false,
    'Random piece sacrifice when already winning (+5.0 -> +4.72) must NEVER be tagged as SACRIFICE'
  );

  for (let seed = 1; seed <= 40; seed++) {
    const sess = new HumanMimicrySession('berserker', 1400, createSeededRng(seed * 29));
    const dec = sess.chooseMove({
      chess: new Chess(fenMove25),
      analysis: makeFollowupAnalysis(fenMove25),
      intensity: 'humiliate',
      oppLastClassification: null,
      secsLeft: 160,
      totalSecs: 300,
      fastDemoScale: 1.0,
    });
    assert.ok(dec !== null);
    assert.notEqual(dec!.candidate.leavesHanging, true, 'Unshielded session must never hang a Queen/piece for nothing');
  }

  // 4. Unshielded post-20-move play occasionally makes mild positional inaccuracies (cpLoss ~0.58) without hanging pieces
  const inaccAn = makeFollowupAnalysis(fenMove25);
  inaccAn.candidates[2] = { ...inaccAn.candidates[2], evalWhite: 0.07, myEval: 0.07 }; // cpLoss = 0.58 (mild ?!)
  let pickedInacc = 0;
  for (let seed = 1; seed <= 120; seed++) {
    const sess = new HumanMimicrySession('berserker', 1900, createSeededRng(seed * 17));
    const dec = sess.chooseMove({
      chess: new Chess(fenMove25),
      analysis: inaccAn,
      intensity: 'humiliate',
      oppLastClassification: null,
      secsLeft: 160,
      totalSecs: 300,
      fastDemoScale: 1.0,
    });
    assert.ok(dec !== null);
    assert.notEqual(dec!.candidate.leavesHanging, true);
    if (dec!.candidate.uci === 'h2h4') pickedInacc++;
  }
  assert.ok(pickedInacc >= 1, `Expected occasional mild positional inaccuracy after move 20, got ${pickedInacc}/120`);

  // 4. Synced Python suite includes blunder guardrails & v4.1 Brain/Soul/Arm hooks
  const pyCode = generateUpgradedPythonSuite({})[0].code;
  assert.ok(pyCode.includes('_leaves_piece_hanging'));
  assert.ok(pyCode.includes('select_worst_mistakes'));
  assert.ok(pyCode.includes('handle_player_reaction'));
  assert.ok(pyCode.includes('notify_game_finished'));
});






