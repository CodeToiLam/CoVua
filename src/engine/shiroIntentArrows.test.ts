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

