import assert from 'node:assert/strict';
import test from 'node:test';
import {
  buildSensoryVector,
  N_LIQUID,
  N_MOTOR,
  N_SENSORY,
  REFRACTORY_STEPS,
  ShiroNeuralCore,
  SLEEP_CONSOLIDATION_SEC,
  WEIGHT_CLIP,
  W_IN_INIT,
  W_OUT_INIT,
} from './shiroNeuralCore';

test('topology is strictly 8 Sensory -> 12 LTC Liquid -> 4 LIF Spiking (24 neurons)', () => {
  assert.equal(N_SENSORY, 8);
  assert.equal(N_LIQUID, 12);
  assert.equal(N_MOTOR, 4);
  assert.equal(N_SENSORY + N_LIQUID + N_MOTOR, 24);
});

test('extreme ODE stress test: 1,000 steps across dt 0.05s..300s stay finite and bounded', () => {
  const core = new ShiroNeuralCore();
  const dts = [0.05, 0.25, 1.2, 8.5, 35.0, 120.0, 300.0];
  for (let stepIdx = 0; stepIdx < 1000; stepIdx++) {
    const dt = dts[stepIdx % dts.length];
    const s = buildSensoryVector({
      deltaEval: Math.sin(stepIdx * 0.37) * 6.0,
      secsLeft: stepIdx % 3 === 0 ? 5 : 180,
      memoryHitRetention: (stepIdx % 5) * 0.25,
      sweetTrapScore: stepIdx % 7 === 0 ? 1 : 0,
      rewardPulse: stepIdx % 11 === 0 ? 1 : 0,
      provokePulse: stepIdx % 4 === 0 ? 1 : 0,
      boredomScore: stepIdx % 9 === 0 ? 1 : 0,
      oppTempoScore: (stepIdx % 6) / 5,
    });
    // Disable clampDt to stress the raw Fused Semi-Implicit ODE solver directly up to 300s!
    const ro = core.step(s, dt, false, 1000 + stepIdx * dt);
    assert.ok(Number.isFinite(ro.dopamine) && ro.dopamine >= 0 && ro.dopamine <= 1);
    assert.ok(Number.isFinite(ro.cortisol) && ro.cortisol >= 0 && ro.cortisol <= 1);
    assert.ok(Number.isFinite(ro.adrenaline) && ro.adrenaline >= 0 && ro.adrenaline <= 1);
    for (const v of ro.liquid) {
      assert.ok(Number.isFinite(v) && v >= -1.0001 && v <= 1.0001, `liquid out of bounds: ${v}`);
    }
    for (const u of ro.motorU) {
      assert.ok(Number.isFinite(u) && u >= 0 && u <= 3.0001, `motor uM out of bounds: ${u}`);
    }
    assert.ok(ro.cursorVelocityMult >= 0.80 && ro.cursorVelocityMult <= 1.35);
    assert.ok(ro.cursorTremorMult >= 0.75 && ro.cursorTremorMult <= 1.65);
  }
});

test('LIF motor enforces strict 2-move refractory lockout after Yandere spike', () => {
  const core = new ShiroNeuralCore();
  const provoke = buildSensoryVector({
    deltaEval: -3.5,
    secsLeft: 8,
    provokePulse: 1.0,
    sweetTrapScore: 0.0,
    oppTempoScore: 0.9,
  });

  let firedAt = -1;
  for (let i = 0; i < 40; i++) {
    const ro = core.step(provoke, 1.5, true, 100 + i * 1.5);
    if (ro.yandereSpike) {
      firedAt = i;
      assert.equal(ro.motorU[0], 0, 'hard reset u_m[0] to 0 on spike');
      assert.equal(ro.yandereRefractoryLeft, REFRACTORY_STEPS, 'refractory_steps_left must start at 2');
      // Next 2 moves MUST remain locked at u_m=0, spike=0 even under heavy provocation
      const r1 = core.step(provoke, 1.5, true, 100 + (i + 1) * 1.5);
      assert.equal(r1.yandereSpike, false);
      assert.equal(r1.yandereRefractory, true);
      assert.equal(r1.motorU[0], 0);
      assert.equal(r1.yandereRefractoryLeft, 1);

      const r2 = core.step(provoke, 1.5, true, 100 + (i + 2) * 1.5);
      assert.equal(r2.yandereSpike, false);
      assert.equal(r2.yandereRefractory, true);
      assert.equal(r2.motorU[0], 0);
      assert.equal(r2.yandereRefractoryLeft, 0);
      break;
    }
  }
  assert.ok(firedAt >= 0, 'Expected m0 Yandere neuron to fire under sustained provocation');
});

test('Oja normalized Hebbian plasticity stays bounded across 200 simulated games', () => {
  const core = new ShiroNeuralCore();
  const sWin = buildSensoryVector({ deltaEval: 3.0, rewardPulse: 1.0, sweetTrapScore: 1.0 });
  const sLoss = buildSensoryVector({ deltaEval: -3.0, provokePulse: 1.0, secsLeft: 12 });

  for (let game = 0; game < 200; game++) {
    const isWin = game % 3 !== 0;
    const s = isWin ? sWin : sLoss;
    for (let ply = 0; ply < 4; ply++) {
      core.step(s, 2.5, true, 1000 + game * 60 + ply * 2.5);
    }
    core.applyOjaPlasticity(isWin ? 1.0 : -0.7);
  }

  const snap = core.toJSON();
  assert.equal(snap.ojaUpdates, 200);
  let maxDelta = 0;
  for (let i = 0; i < snap.wIn.length; i++) {
    assert.ok(Number.isFinite(snap.wIn[i]) && Math.abs(snap.wIn[i]) <= WEIGHT_CLIP);
    maxDelta = Math.max(maxDelta, Math.abs(snap.wIn[i] - W_IN_INIT[i]));
  }
  for (let i = 0; i < snap.wOut.length; i++) {
    assert.ok(Number.isFinite(snap.wOut[i]) && Math.abs(snap.wOut[i]) <= WEIGHT_CLIP);
    maxDelta = Math.max(maxDelta, Math.abs(snap.wOut[i] - W_OUT_INIT[i]));
  }
  assert.ok(maxDelta > 0.001, 'Oja rule should adapt weights measurably');

  // Factory reset restores exact initial weights
  core.resetFactory();
  const resetSnap = core.toJSON();
  assert.equal(resetSnap.totalSteps, 0);
  assert.equal(resetSnap.ojaUpdates, 0);
  assert.ok(Math.abs(resetSnap.wIn[0] - W_IN_INIT[0]) < 1e-4);
});

test('Offline Sleep Consolidation triggers only after >= 6h rest', () => {
  const core = new ShiroNeuralCore();
  const stress = buildSensoryVector({ deltaEval: -4.0, secsLeft: 10, provokePulse: 1.0 });
  for (let i = 0; i < 6; i++) {
    core.step(stress, 2.0, true, 5000 + i * 2);
  }
  const before = core.getReadout();

  const shortRest = core.applySleepConsolidation(5010, 5010 + 3600); // 1h
  assert.equal(shortRest.consolidated, false);

  const deepSleep = core.applySleepConsolidation(5010, 5010 + SLEEP_CONSOLIDATION_SEC + 600); // 6.17h
  assert.equal(deepSleep.consolidated, true);
  const after = core.getReadout();
  assert.deepEqual(after.motorU, [0, 0, 0, 0]);
  assert.deepEqual(after.motorSpikes, [0, 0, 0, 0]);
  assert.deepEqual(after.refractory, [0, 0, 0, 0]);
  assert.ok(after.lastSleepNote.length > 0);
  assert.ok(Math.abs(after.cortisol - 0.5) <= Math.abs(before.cortisol - 0.5) + 0.05);
});
