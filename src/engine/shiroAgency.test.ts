import assert from 'node:assert/strict';
import test from 'node:test';
import {
  SHIRO_FLAVOR_MAX_EVAL_GAP,
  SHIRO_TEMPO_MAX_CLOCK_FRACTION,
  SHIRO_TEMPO_MAX_MULT,
  SHIRO_TEMPO_MAX_WAIT_SEC,
  SHIRO_TEMPO_MIN_MULT,
  FlavorCandidateInput,
  computeShiroTempoOverride,
  detectShiroIntentFromChat,
  inferNaturalShiroFlavor,
  selectShiroFlavorMove,
} from './shiroAgency.ts';

function makeCand(overrides: Partial<FlavorCandidateInput>): FlavorCandidateInput {
  return {
    uci: 'g1f3',
    san: 'Nf3',
    piece: 'n',
    fromSquare: 'g1',
    toSquare: 'f3',
    myEval: 0.30,
    myMate: null,
    epLoss: 0.0,
    leavesHanging: false,
    isCapture: false,
    isCheck: false,
    isCastling: false,
    isQueenTrade: false,
    color: 'w',
    ...overrides,
  };
}

test('detectShiroIntentFromChat recognizes Vietnamese flavor and tempo cues', () => {
  const aggRush = detectShiroIntentFromChat('đánh hổ báo nhanh lên em ơi');
  assert.equal(aggRush.flavor, 'AGGRESSIVE');
  assert.equal(aggRush.tempoIntent, 'TAUNT_OR_RUSH');
  assert.equal(aggRush.flavorHintVi, 'Gu hổ báo');

  const solidCalm = detectShiroIntentFromChat('đánh chắc tay từ từ thôi nhé');
  assert.equal(solidCalm.flavor, 'SOLID');
  assert.equal(solidCalm.tempoIntent, 'CALM_SLOW');

  const tricky = detectShiroIntentFromChat('thử gài bẫy anh coi');
  assert.equal(tricky.flavor, 'TRICKY');

  const showoff = detectShiroIntentFromChat('đánh đẹp mắt flex lên nào');
  assert.equal(showoff.flavor, 'SHOWOFF');

  const neutral = detectShiroIntentFromChat('chào em');
  assert.equal(neutral.flavor, 'NONE');
  assert.equal(neutral.tempoIntent, 'NONE');
});

test('inferNaturalShiroFlavor maps soul mood deterministically', () => {
  assert.equal(inferNaturalShiroFlavor({ tilt: 2, confidence: 5, fatigue: 2, hasSweetTrap: true }), 'TRICKY');
  assert.equal(inferNaturalShiroFlavor({ tilt: 7.2, confidence: 5, fatigue: 2 }), 'AGGRESSIVE');
  assert.equal(inferNaturalShiroFlavor({ tilt: 2, confidence: 8.5, fatigue: 2 }), 'SHOWOFF');
  assert.equal(inferNaturalShiroFlavor({ tilt: 2, confidence: 5, fatigue: 7.1 }), 'SOLID');
});

test('selectShiroFlavorMove picks equal-eval Top-3 candidate matching flavor', () => {
  const cands: FlavorCandidateInput[] = [
    makeCand({ uci: 'e1g1', san: 'O-O', piece: 'k', fromSquare: 'e1', toSquare: 'g1', myEval: 0.40, epLoss: 0.0, isCastling: true }),
    makeCand({ uci: 'h2h4', san: 'h4', piece: 'p', fromSquare: 'h2', toSquare: 'h4', myEval: 0.30, epLoss: 0.012 }),
    makeCand({ uci: 'a2a3', san: 'a3', piece: 'p', fromSquare: 'a2', toSquare: 'a3', myEval: 0.29, epLoss: 0.014 }),
  ];

  const aggRes = selectShiroFlavorMove({
    topCandidates: cands,
    bestEval: 0.40,
    currentChosenUci: 'e1g1',
    secsLeft: 90,
    inCheck: false,
    isMateThreat: false,
    isBookMove: false,
    flavor: 'AGGRESSIVE',
    fromChat: true,
  });
  assert.equal(aggRes.applied, true);
  assert.equal(aggRes.selectedUci, 'h2h4');
  assert.ok(aggRes.evalGap <= SHIRO_FLAVOR_MAX_EVAL_GAP);
  assert.match(aggRes.labelVi, /theo ý anh/);
});

test('selectShiroFlavorMove blocks unsafe, unequal, check, book, and low-clock overrides', () => {
  const hangingOrBigDrop: FlavorCandidateInput[] = [
    makeCand({ uci: 'e1g1', san: 'O-O', piece: 'k', fromSquare: 'e1', toSquare: 'g1', myEval: 0.40, isCastling: true }),
    makeCand({ uci: 'h2h4', san: 'h4', piece: 'p', fromSquare: 'h2', toSquare: 'h4', myEval: 0.15, epLoss: 0.04 }),
    makeCand({ uci: 'd1h5', san: 'Qh5+', piece: 'q', fromSquare: 'd1', toSquare: 'h5', myEval: 0.38, leavesHanging: true, isCheck: true }),
  ];

  assert.equal(
    selectShiroFlavorMove({
      topCandidates: hangingOrBigDrop,
      bestEval: 0.40,
      currentChosenUci: 'e1g1',
      secsLeft: 90,
      inCheck: false,
      isMateThreat: false,
      isBookMove: false,
      flavor: 'AGGRESSIVE',
    }).applied,
    false
  );

  const safeEqual: FlavorCandidateInput[] = [
    makeCand({ uci: 'e1g1', san: 'O-O', piece: 'k', fromSquare: 'e1', toSquare: 'g1', myEval: 0.40, isCastling: true }),
    makeCand({ uci: 'h2h4', san: 'h4', piece: 'p', fromSquare: 'h2', toSquare: 'h4', myEval: 0.32, epLoss: 0.01 }),
  ];
  for (const blocked of [
    { secsLeft: 18, inCheck: false, isMateThreat: false, isBookMove: false },
    { secsLeft: 90, inCheck: true, isMateThreat: false, isBookMove: false },
    { secsLeft: 90, inCheck: false, isMateThreat: true, isBookMove: false },
    { secsLeft: 90, inCheck: false, isMateThreat: false, isBookMove: true },
  ]) {
    assert.equal(
      selectShiroFlavorMove({
        topCandidates: safeEqual,
        bestEval: 0.40,
        currentChosenUci: 'e1g1',
        flavor: 'AGGRESSIVE',
        ...blocked,
      }).applied,
      false
    );
  }
});

test('computeShiroTempoOverride enforces mood modes, clock locks, and hard caps', () => {
  // Dramatic pause on SWEET_TRAP / [HESITATE]
  const hes = computeShiroTempoOverride({
    baseDelaySec: 1.5,
    secsLeft: 120,
    isBullet: false,
    tilt: 2,
    confidence: 5,
    hasHesitate: true,
    rng: () => 0.5,
  });
  assert.equal(hes.mode, 'DRAMATIC_PAUSE');
  assert.ok(hes.multiplier >= SHIRO_TEMPO_MIN_MULT && hes.multiplier <= SHIRO_TEMPO_MAX_MULT);
  assert.ok(hes.adjustedDelaySec > 1.5 && hes.adjustedDelaySec <= SHIRO_TEMPO_MAX_WAIT_SEC);

  // Rush cue: calm -> TAUNT_PAUSE, tilted -> RUSH_SNAP
  const taunt = computeShiroTempoOverride({
    baseDelaySec: 1.2,
    secsLeft: 120,
    isBullet: false,
    tilt: 2.0,
    confidence: 5,
    chatTempoIntent: 'TAUNT_OR_RUSH',
    rng: () => 0.5,
  });
  assert.equal(taunt.mode, 'TAUNT_PAUSE');
  assert.ok(taunt.multiplier > 1.0);

  const rush = computeShiroTempoOverride({
    baseDelaySec: 1.2,
    secsLeft: 120,
    isBullet: false,
    tilt: 6.5,
    confidence: 5,
    chatTempoIntent: 'TAUNT_OR_RUSH',
    rng: () => 0.5,
  });
  assert.equal(rush.mode, 'RUSH_SNAP');
  assert.ok(rush.multiplier < 1.0);

  // Hard clock lock: <20s Blitz, <30s Bullet
  const blitzLock = computeShiroTempoOverride({
    baseDelaySec: 1.0,
    secsLeft: 19,
    isBullet: false,
    tilt: 1,
    confidence: 5,
    hasHesitate: true,
  });
  assert.equal(blitzLock.blockedByClock, true);
  assert.equal(blitzLock.adjustedDelaySec, 1.0);

  const bulletLock = computeShiroTempoOverride({
    baseDelaySec: 1.0,
    secsLeft: 29,
    isBullet: true,
    tilt: 1,
    confidence: 5,
    isSweetTrap: true,
  });
  assert.equal(bulletLock.blockedByClock, true);
  assert.equal(bulletLock.adjustedDelaySec, 1.0);

  // Hard wait caps: <= 4.5s and <= 6% remaining clock
  const maxCap = computeShiroTempoOverride({
    baseDelaySec: 4.0,
    secsLeft: 180,
    isBullet: false,
    tilt: 1,
    confidence: 5,
    hasHesitate: true,
  });
  assert.ok(maxCap.adjustedDelaySec <= SHIRO_TEMPO_MAX_WAIT_SEC);

  const fracCap = computeShiroTempoOverride({
    baseDelaySec: 1.5,
    secsLeft: 32,
    isBullet: false,
    tilt: 1,
    confidence: 5,
    hasHesitate: true,
  });
  assert.ok(fracCap.adjustedDelaySec <= 32 * SHIRO_TEMPO_MAX_CLOCK_FRACTION + 1e-6);
});
