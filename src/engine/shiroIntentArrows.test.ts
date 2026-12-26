import test from 'node:test';
import assert from 'node:assert/strict';
import {
  ARROW_COLOR_DECOY,
  ARROW_COLOR_PLAN,
  ARROW_COLOR_YANDERE,
  buildArrowLineWaypoints,
  buildIntentArrowsFromPosition,
  formatArrowDrawnTag,
  shouldAutoSketchArrows,
} from './shiroIntentArrows';
import { pickIdleChatterLine, SHIRO_IDLE_CHATTER_EN } from './shiroTauntBanks';

test('shouldAutoSketchArrows enforces clock hysteresis (>=45s on, <35s off)', () => {
  assert.equal(shouldAutoSketchArrows(false, 120, true), false);
  assert.equal(shouldAutoSketchArrows(true, 60, false), true);
  assert.equal(shouldAutoSketchArrows(true, 34, true), false);
  assert.equal(shouldAutoSketchArrows(true, 40, true), true);
  assert.equal(shouldAutoSketchArrows(true, 40, false), false);
  assert.equal(shouldAutoSketchArrows(true, 45, false), true);
});

test('buildIntentArrowsFromPosition produces Chess.com orange plan arrow and Yandere crimson king hunt arrow', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1';
  const planRes = buildIntentArrowsFromPosition({
    fen: startFen,
    shiroColor: 'b',
    facet: 'SLEEPY_DEREDERE',
    planMovesUci: ['c7c5', 'd7d5'],
    allowDecoy: false,
  });
  assert.equal(planRes.arrows[0].from, 'c7');
  assert.equal(planRes.arrows[0].to, 'c5');
  assert.equal(planRes.arrows[0].color, ARROW_COLOR_PLAN);
  assert.equal(planRes.tag, '[ARROW_DRAWN: c7->c5]');

  const yanRes = buildIntentArrowsFromPosition({
    fen: startFen,
    shiroColor: 'b',
    facet: 'YANDERE_BERSERK',
    planMovesUci: ['e7e5'],
    allowDecoy: false,
  });
  assert.equal(yanRes.arrows[0].color, ARROW_COLOR_YANDERE);
  assert.ok(yanRes.circles.some((c) => c.square === 'e1' && c.kind === 'king'));
});

test('buildIntentArrowsFromPosition supports Trickster dashed decoy arrow and SigmaDrift waypoints', () => {
  const startFen = 'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1';
  const trkRes = buildIntentArrowsFromPosition({
    fen: startFen,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    planMovesUci: ['e7e5'],
    allowDecoy: true,
    rng: () => 0.1,
  });
  assert.ok(trkRes.arrows.some((a) => a.color === ARROW_COLOR_DECOY && a.dashed === true));
  const pts = buildArrowLineWaypoints('e7', 'e5', 'w', 10);
  assert.equal(pts.length, 11);
  assert.ok(pts[0].x > 0 && pts[10].y > pts[0].y);
  assert.equal(formatArrowDrawnTag([{ from: 'e4', to: 'f7' }]), '[ARROW_DRAWN: e4->f7]');
});

test('pickIdleChatterLine avoids repeating recent lines and supports arrow banter & all 4 facets', () => {
  const allTrickster = SHIRO_IDLE_CHATTER_EN.TRICKSTER;
  const recent = allTrickster.slice(0, allTrickster.length - 1);
  const picked = pickIdleChatterLine('TRICKSTER', 'en', recent, { rng: () => 0.0 });
  assert.equal(picked, allTrickster[allTrickster.length - 1]);

  const cold = pickIdleChatterLine('COLD_PRODIGY', 'en', [], { isLateNight: true, affinity: 80, rng: () => 0.0 });
  assert.ok(!cold.includes('♡'));

  const arrowLine = pickIdleChatterLine('TRICKSTER', 'en', [], { arrowTag: '[ARROW_DRAWN: e4->f7]', rng: () => 0.0 });
  assert.match(arrowLine, /arrow|sketched|line|lane|eye|watch/i);

  const viLine = pickIdleChatterLine('SLEEPY_DEREDERE', 'vi', [], { rng: () => 0.0 });
  assert.ok(viLine.length > 5);
});

test('buildIntentArrowsFromPosition draws intent arrows on player turn even with empty planMovesUci', () => {
  const whiteToMoveFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
  const res = buildIntentArrowsFromPosition({
    fen: whiteToMoveFen,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    planMovesUci: [],
    alwaysShowIntent: true,
    allowDecoy: true,
    rng: () => 0.2,
  });
  assert.ok(res.arrows.length >= 1, 'Shiro should draw at least one intent arrow on player turn');
  assert.ok(res.circles.length >= 1, 'Shiro should draw at least one target circle');
  assert.match(res.tag, /^\[ARROW_DRAWN: [a-h][1-8]->[a-h][1-8]\]$/);

  const yandereEmpty = buildIntentArrowsFromPosition({
    fen: whiteToMoveFen,
    shiroColor: 'b',
    facet: 'YANDERE_BERSERK',
    planMovesUci: [],
    alwaysShowIntent: true,
  });
  assert.ok(yandereEmpty.arrows.length >= 1);
  assert.equal(yandereEmpty.arrows[0].color, ARROW_COLOR_YANDERE);
});

import {
  ARROW_COLOR_BRILLIANT,
  ARROW_COLOR_OPPONENT,
  buildMultiPlyIntentSequence,
  reconcileBoardArrows,
  resolveThreatMoveUci,
  shouldSketchStreamerIntent,
} from './shiroIntentArrows';
import {
  buildEmoteCursorScript,
  buildHeadShakeWigglePath,
  buildIdleEmotionCursorScript,
  buildNodPath,
  buildStreamerCirclePath,
  buildStreamerCursorScript,
  buildStreamerPointPath,
  buildVictorySwirlPath,
  extractMentionedSquaresFromText,
  generateWindMousePath,
  selectStreamerMouseEmote,
} from './sigmaDriftCursor';

test('shouldSketchStreamerIntent is selective: quiet opening/endgame skip arrows while !!, !, stuck & tense trigger', () => {
  // Quiet opening -> NO arrows
  const quietOpen = shouldSketchStreamerIntent({
    phase: 'OPENING',
    tension: 0.22,
    evalWhite: 0.25,
    mate: null,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    lastMoveSym: '📖',
    moveNumber: 2,
  });
  assert.equal(quietOpen.shouldSketch, false);

  // Quiet middlegame -> NO arrows
  const quietMg = shouldSketchStreamerIntent({
    phase: 'MIDDLEGAME',
    tension: 0.28,
    evalWhite: 0.1,
    mate: null,
    shiroColor: 'b',
    facet: 'COLD_PRODIGY',
    lastMoveSym: '✓',
    moveNumber: 15,
  });
  assert.equal(quietMg.shouldSketch, false);

  // Quiet endgame -> NO arrows
  const quietEg = shouldSketchStreamerIntent({
    phase: 'ENDGAME',
    tension: 0.25,
    evalWhite: 0.4,
    mate: null,
    shiroColor: 'b',
    facet: 'SLEEPY_DEREDERE',
    moveNumber: 34,
  });
  assert.equal(quietEg.shouldSketch, false);

  // Brilliant !! -> ALWAYS sketches full 6-ply (3 full moves)
  const brilliant = shouldSketchStreamerIntent({
    phase: 'MIDDLEGAME',
    tension: 0.35,
    evalWhite: -2.1,
    mate: null,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    lastMoveSym: '!!',
    moveNumber: 14,
  });
  assert.equal(brilliant.shouldSketch, true);
  assert.equal(brilliant.reason, 'brilliant');
  assert.equal(brilliant.emotion, 'brilliant');
  assert.equal(brilliant.targetPlies, 6);

  // Great ! -> sketches >= 5 plies
  const great = shouldSketchStreamerIntent({
    phase: 'OPENING',
    tension: 0.3,
    evalWhite: 0.5,
    mate: null,
    shiroColor: 'b',
    facet: 'COLD_PRODIGY',
    lastMoveSym: '!',
    moveNumber: 7,
  });
  assert.equal(great.shouldSketch, true);
  assert.equal(great.reason, 'great');
  assert.ok(great.targetPlies >= 5);

  // Stuck middlegame -> triggers middlegame_stuck with 'stuck' emotion & 6 plies
  const stuck = shouldSketchStreamerIntent({
    phase: 'MIDDLEGAME',
    tension: 0.35,
    evalWhite: 1.8, // Black (Shiro) is losing -1.8
    mate: null,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    moveNumber: 18,
  });
  assert.equal(stuck.shouldSketch, true);
  assert.equal(stuck.reason, 'middlegame_stuck');
  assert.equal(stuck.emotion, 'stuck');
  assert.equal(stuck.targetPlies, 6);

  // Tense middlegame -> triggers tense_position
  const tense = shouldSketchStreamerIntent({
    phase: 'MIDDLEGAME',
    tension: 0.56,
    evalWhite: 0.1,
    mate: null,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    moveNumber: 16,
  });
  assert.equal(tense.shouldSketch, true);
  assert.equal(tense.reason, 'tense_position');
  assert.ok(tense.targetPlies >= 5);
});

test('buildMultiPlyIntentSequence calculates 2-3 alternating moves (both Shiro and Opponent)', () => {
  const blunderFen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const trigger = shouldSketchStreamerIntent({
    phase: 'OPENING',
    tension: 0.65,
    evalWhite: -8.5,
    mate: null,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    lastMoveSym: '??',
    hangingCount: 1,
    moveNumber: 4,
  });
  const seq = buildMultiPlyIntentSequence({
    fen: blunderFen,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    trigger,
    hangingSquares: ['d5'],
    maxPlies: 6,
  });

  assert.equal(seq.shouldSketch, true);
  assert.ok(seq.arrows.length >= 4 && seq.arrows.length <= 6, `Expected 4-6 plies, got ${seq.arrows.length}`);
  assert.ok(seq.arrows.some((a) => a.side === 'shiro'), 'Must include Shiro moves');
  assert.ok(seq.arrows.some((a) => a.side === 'opponent'), 'Must include Opponent replies');

  // Verify strict alternating sequence
  for (let i = 1; i < seq.arrows.length; i++) {
    assert.notEqual(seq.arrows[i].side, seq.arrows[i - 1].side, 'Sequence must alternate Shiro <-> Opponent');
  }
  const oppArrow = seq.arrows.find((a) => a.side === 'opponent')!;
  assert.equal(oppArrow.color, ARROW_COLOR_OPPONENT);
  assert.equal(oppArrow.dashed, true);
  assert.ok(seq.circles.some((c) => c.square === 'd5'), 'Should circle the hanging Queen on d5');

  // Brilliant !! uses cyan styling for Shiro's opening tactical shot
  const brilliantSeq = buildMultiPlyIntentSequence({
    fen: blunderFen,
    shiroColor: 'b',
    facet: 'TRICKSTER',
    trigger: { shouldSketch: true, reason: 'brilliant', emotion: 'brilliant', targetPlies: 6, urgency: 1.25, labelVi: '!! Xuất thần' },
    maxPlies: 6,
  });
  assert.equal(brilliantSeq.arrows[0].color, ARROW_COLOR_BRILLIANT);
});

test('streamer cursor choreography generates natural circling, pointing, and synced arrow-drawing frames', () => {
  const circle = buildStreamerCirclePath(400, 400, 42, 1.8, 1.2, () => 0.42);
  assert.ok(circle.length >= 30);
  assert.ok(circle.every((p) => p.x >= 8 && p.x <= 792 && p.y >= 8 && p.y <= 792));
  assert.equal(circle[circle.length - 1].progress, 1);

  const point = buildStreamerPointPath(400, 400, 3, 12, 300, 300, () => 0.5);
  assert.ok(point.some((p) => p.clicking));
  assert.ok(point.some((p) => !p.clicking));

  const script = buildStreamerCursorScript({
    orientation: 'w',
    emotion: 'brilliant',
    arrows: [
      { from: 'd8', to: 'd5', side: 'shiro', isCapture: true },
      { from: 'e3', to: 'd5', side: 'opponent', isCapture: true },
      { from: 'c6', to: 'd5', side: 'shiro', isCapture: true },
      { from: 'g1', to: 'f3', side: 'opponent' },
    ],
    circles: [{ square: 'd5', kind: 'brilliant' }, { square: 'e1', kind: 'king' }],
    startPos: { x: 220, y: 610 },
    rng: () => 0.35,
  });

  assert.ok(script.frames.length > 80);
  assert.ok(script.totalDurationMs > 1200);
  const gestures = new Set(script.frames.map((f) => f.gesture));
  assert.ok(gestures.has('circle'), 'Script must perform circling (khoanh khoanh)');
  assert.ok(gestures.has('drawArrow'), 'Script must draw arrows step-by-step');
  assert.ok(gestures.has('move'), 'Script must include ballistic wrist travel');
  assert.ok(gestures.has('point') || gestures.has('celebrate'), 'Script must point/tap or celebrate');

  const lastFrame = script.frames[script.frames.length - 1];
  assert.equal(lastFrame.revealedArrows, 4);
  assert.equal(lastFrame.revealedCircles, 2);

  // Monotonic timestamps and in-bounds coordinates
  for (let i = 1; i < script.frames.length; i++) {
    assert.ok(script.frames[i].tMs > script.frames[i - 1].tMs);
    assert.ok(script.frames[i].x >= 6 && script.frames[i].x <= 794);
    assert.ok(script.frames[i].y >= 6 && script.frames[i].y <= 794);
  }

  // Emotion timing difference: brilliant should be brisker than stuck
  const stuckScript = buildStreamerCursorScript({
    orientation: 'w',
    emotion: 'stuck',
    arrows: [
      { from: 'd8', to: 'd5', side: 'shiro' },
      { from: 'e3', to: 'd5', side: 'opponent' },
    ],
    circles: [{ square: 'd5', kind: 'target' }],
    rng: () => 0.35,
  });
  const brilliantShort = buildStreamerCursorScript({
    orientation: 'w',
    emotion: 'brilliant',
    arrows: [
      { from: 'd8', to: 'd5', side: 'shiro' },
      { from: 'e3', to: 'd5', side: 'opponent' },
    ],
    circles: [{ square: 'd5', kind: 'brilliant' }],
    rng: () => 0.35,
  });
  assert.ok(stuckScript.totalDurationMs > brilliantShort.totalDurationMs);

  // Idle hover script works without cluttering arrows
  const idle = buildIdleEmotionCursorScript({
    orientation: 'w',
    emotion: 'tense',
    focusSquare: 'e1',
    altSquare: 'd5',
    rng: () => 0.5,
  });
  assert.ok(idle.frames.length > 20);
  assert.equal(idle.frames[idle.frames.length - 1].revealedArrows, 0);
});

test('reconcileBoardArrows deduplicates overlapping moves, caps clutter, and resolves concrete threats', () => {
  type TestArrow = { from: string; to: string; color: string; dashed?: boolean };
  const deduped = reconcileBoardArrows({
    maxArrows: 4,
    intentArrows: [
      { from: 'd8', to: 'd5', color: '#F59E0B' },
      { from: 'e3', to: 'd5', color: '#FB7185', dashed: true },
      { from: 'd8', to: 'd5', color: '#C89B54' }, // duplicate
      { from: 'c6', to: 'd5', color: '#F59E0B' },
      { from: 'g1', to: 'f3', color: '#FB7185', dashed: true },
    ] as Array<TestArrow & { from: 'a1' | 'c6' | 'd8' | 'e3' | 'g1'; to: 'a8' | 'd5' | 'f3' }>,
    hintArrows: [{ from: 'd8', to: 'd5', color: '#C89B54' }],
    threatArrow: { from: 'a1', to: 'a8', color: '#EF4444', dashed: true },
  });
  assert.equal(deduped.length, 4);
  assert.equal(deduped.filter((a) => a.from === 'd8' && a.to === 'd5').length, 1);
  assert.ok(deduped.some((a) => a.from === 'a1' && a.to === 'a8'));

  // Premove takes clean exclusive priority over clutter
  const premoveOnly = reconcileBoardArrows<{ from: 'e2' | 'd8' | 'g1'; to: 'e4' | 'd5' | 'f3'; color: string; dashed?: boolean }>({
    premoveArrow: { from: 'e2', to: 'e4', color: '#A855F7', dashed: true },
    intentArrows: [{ from: 'd8', to: 'd5', color: '#F59E0B' }],
    hintArrows: [{ from: 'g1', to: 'f3', color: '#C89B54' }],
  });
  assert.equal(premoveOnly.length, 1);
  assert.equal(premoveOnly[0].color, '#A855F7');

  // Parse concrete threat move SAN from opponent's perspective
  const blunderFen = 'r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR b KQkq - 0 4';
  const threat = resolveThreatMoveUci(blunderFen, 'Qxd5');
  assert.equal(threat, null); // Qxd5 is Black's turn move, not White's null-move threat
  const whiteThreat = resolveThreatMoveUci('r1bqkbnr/ppp1pppp/2n5/3Q4/8/4P3/PPPP1PPP/RNB1KBNR w KQkq - 0 4', 'Qxd5');
  assert.deepEqual(whiteThreat, { from: 'd8', to: 'd5' });
});

test('reconcileBoardArrows defaults to 6 arrows and WindMouse supports fast Time-Scramble + Gaussian landing', () => {
  type A = { from: 'a2' | 'a7' | 'b2' | 'b7' | 'c2' | 'c7'; to: 'a4' | 'a5' | 'b4' | 'b5' | 'c4' | 'c5'; color: string };
  const chain: A[] = [
    { from: 'a2', to: 'a4', color: '#F59E0B' },
    { from: 'a7', to: 'a5', color: '#FB7185' },
    { from: 'b2', to: 'b4', color: '#F59E0B' },
    { from: 'b7', to: 'b5', color: '#FB7185' },
    { from: 'c2', to: 'c4', color: '#F59E0B' },
    { from: 'c7', to: 'c5', color: '#FB7185' },
  ];
  const out = reconcileBoardArrows<A>({ intentArrows: chain });
  assert.equal(out.length, 6);

  const normal = generateWindMousePath(120, 620, 610, 180, () => 0.37, { timeScramble: false });
  const scramble = generateWindMousePath(120, 620, 610, 180, () => 0.37, { timeScramble: true });
  assert.ok(normal.points.length >= 6);
  assert.ok(scramble.durationMs <= normal.durationMs);
  assert.equal(scramble.points[scramble.points.length - 1].x, 610);
  assert.equal(scramble.points[scramble.points.length - 1].y, 180);
});

test('selectStreamerMouseEmote enforces priority across all 6 acting modes', () => {
  assert.equal(selectStreamerMouseEmote({ secsLeft: 12, moveSym: '!!', oppSym: '??', inCheck: true }), 'time_scramble_jitter');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, moveSym: '!!', oppSym: '??' }), 'brilliant_showman');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, hasMate: true, inCheck: true }), 'brilliant_showman');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, oppSym: '??', inCheck: true }), 'blunder_double_take');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, oppEvalDrop: 2.4 }), 'blunder_double_take');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, inCheck: true, isDeepTank: true, hasAltCandidate: true }), 'check_danger_pointer');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, isDeepTank: true, hasAltCandidate: true, evalGapCp: 32 }), 'candidate_reject_shake');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90, isDeepTank: true, hasAltCandidate: true, evalGapCp: 90 }), 'calm_rest');
  assert.equal(selectStreamerMouseEmote({ secsLeft: 90 }), 'calm_rest');
});

test('extractMentionedSquaresFromText and emote trajectory primitives generate expressive paths', () => {
  assert.deepEqual(extractMentionedSquaresFromText('Oh no, Nxf7+ hangs the queen on d5 and hits f7!', 2), ['f7', 'd5']);
  assert.deepEqual(extractMentionedSquaresFromText('Just chill vibes right now.', 2), []);

  const shake = buildHeadShakeWigglePath(400, 400, 24, 3, 5);
  assert.equal(shake.length, 16);
  const xs = shake.map((p) => p.x);
  assert.ok(Math.max(...xs) - Math.min(...xs) >= 24);

  const nod = buildNodPath(400, 400, 12, 2, 5);
  assert.equal(nod.length, 11);
  const ys = nod.map((p) => p.y);
  assert.ok(Math.max(...ys) - Math.min(...ys) >= 12);

  const swirl = buildVictorySwirlPath(400, 400, 28, 1.5, 18);
  assert.equal(swirl.length, 19);

  const dtScript = buildEmoteCursorScript({ emoteId: 'blunder_double_take', orientation: 'w', primarySquare: 'd5', rng: () => 0.4 });
  assert.equal(dtScript.frames.filter((f) => f.gesture === 'doubleTake' && f.clicking).length, 3);

  const rejScript = buildEmoteCursorScript({
    emoteId: 'candidate_reject_shake',
    orientation: 'w',
    primarySquare: 'e4',
    altSquare: 'd4',
    rng: () => 0.4,
  });
  assert.ok(rejScript.frames.some((f) => f.gesture === 'headShake'));
  assert.ok(rejScript.frames.some((f) => f.gesture === 'nod'));

  const chkScript = buildEmoteCursorScript({
    emoteId: 'check_danger_pointer',
    orientation: 'w',
    kingSquare: 'e1',
    attackerSquare: 'h4',
    primarySquare: 'g3',
    rng: () => 0.4,
  });
  assert.equal(chkScript.frames.filter((f) => f.gesture === 'dangerTrace').length, 3);

  const brScript = buildEmoteCursorScript({ emoteId: 'brilliant_showman', orientation: 'w', primarySquare: 'f7', rng: () => 0.4 });
  assert.ok(brScript.frames.some((f) => f.gesture === 'swirl'));

  const tsScript = buildEmoteCursorScript({ emoteId: 'time_scramble_jitter', orientation: 'w', primarySquare: 'e2', rng: () => 0.4 });
  assert.ok(tsScript.frames.some((f) => f.gesture === 'hoverScan'));
});


