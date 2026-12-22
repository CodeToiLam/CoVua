/**
 * shiroNeuralCore.ts — Vi mạch Thần kinh Lai 24 Nơ-ron (Hybrid Liquid-Spiking Micro-Circuit)
 * Kiến trúc: 8 Sensory -> 12 LTC Liquid (Fused Semi-Implicit ODE) -> 4 LIF Spiking (with Refractory)
 * 0 dependency ngoài (pure Float32Array + Math), đồng bộ 1:1 với shiro_neural_core.py.
 *
 * Nguồn phương trình chuẩn:
 *   1. MIT CSAIL ncps/torch/ltc_cell.py (_ode_solver Fused Semi-Implicit, unfolds=4):
 *        f = sigmoid(W_in @ s + W_rec @ v + bias)
 *        v_next = (cm_t * v + gleak * vleak + f * E_rev) / (cm_t + gleak + f)
 *        với cm_t = cm / (dt / unfolds), cm > 0, gleak > 0, E_rev ∈ {+1.0, -1.0}
 *   2. snntorch/_neurons/leaky.py + Shikhargupta/Spiking-Neural-Network/Neuron.py:
 *        beta = exp(-dt / tau_mem)
 *        nếu refractory_steps_left > 0: u_m = 0.0, spike = 0.0, refractory_steps_left -= 1
 *        ngược lại: u_m = beta * u_m + I_syn; khi u_m >= threshold: spike = 1.0, u_m = 0.0, refractory = 2
 *   3. Oja's Normalized Hebbian Rule + weight_decay về W_init + clip [-1.5, 1.5]:
 *        dW_ij = lr * R_mod * y_i * (x_j - y_i * W_ij) - weight_decay * (W_ij - W_init_ij)
 */

export const N_SENSORY = 8;
export const N_LIQUID = 12;
export const N_MOTOR = 4;
export const N_TOTAL = N_SENSORY + N_LIQUID + N_MOTOR; // 24

export const ODE_UNFOLDS = 4;
export const REFRACTORY_STEPS = 2;
export const DT_MIN_PLAY_SEC = 0.1;
export const DT_MAX_PLAY_SEC = 60.0;

export const OJA_LR = 0.004;
export const OJA_WEIGHT_DECAY = 0.01;
export const WEIGHT_CLIP = 1.5;

export const SLEEP_CONSOLIDATION_HOURS = 6.0;
export const SLEEP_CONSOLIDATION_SEC = SLEEP_CONSOLIDATION_HOURS * 3600.0;
export const NEURAL_STORAGE_KEY = 'phantom_chess_neural_core_v1';

export const CM_INIT = new Float32Array([
  1.00, 1.10, 0.95, 1.00,   2.20, 2.50, 2.00, 1.80,   0.45, 0.40, 0.50, 0.48,
]);
export const GLEAK_INIT = new Float32Array([
  0.22, 0.20, 0.25, 0.28,   0.06, 0.05, 0.07, 0.08,   0.65, 0.72, 0.60, 0.68,
]);
export const VLEAK_INIT = new Float32Array([
  0.32, 0.28, 0.30, 0.00,   0.10, 0.08, 0.12, 0.00,   0.12, 0.10, 0.14, 0.00,
]);
export const E_REV_INIT = new Float32Array([
  1.0, 1.0, 1.0, -1.0,   1.0, 1.0, 1.0, -1.0,   1.0, 1.0, 1.0, -1.0,
]);
export const B_IN_INIT = new Float32Array([
  -0.95, -1.00, -0.90, -1.20,   -1.30, -1.35, -1.25, -1.20,   -1.15, -1.20, -1.10, -1.25,
]);

// Row-major (12 x 8)
export const W_IN_INIT = new Float32Array([
  // Dopamine (0..3) — index 3 is inhibitory brake
   0.90, -0.25,  0.30,  0.85,  1.25, -0.55, -0.70,  0.10,
   0.80, -0.20,  0.40,  0.95,  1.10, -0.45, -0.60,  0.15,
   0.70, -0.15,  0.25,  0.75,  1.30, -0.40, -0.55,  0.05,
  -0.45,  0.30, -0.10, -0.35, -0.80,  0.65,  0.85,  0.00,
  // Cortisol (4..7) — index 7 is inhibitory brake
  -0.85,  0.70,  0.35, -0.15, -0.95,  1.35,  0.45,  0.25,
  -0.75,  0.60,  0.45, -0.10, -0.85,  1.25,  0.35,  0.20,
  -0.90,  0.55,  0.25, -0.20, -0.75,  1.40,  0.50,  0.30,
   0.55, -0.30, -0.10,  0.25,  0.90, -0.70, -0.20, -0.10,
  // Adrenaline (8..11) — index 11 is inhibitory brake
   0.25,  1.40,  0.55,  0.70,  0.15,  0.85, -0.60,  0.90,
   0.30,  1.30,  0.45,  0.80,  0.20,  0.90, -0.50,  0.85,
   0.20,  1.45,  0.60,  0.65,  0.10,  0.75, -0.55,  0.95,
  -0.15, -0.85, -0.25, -0.30,  0.45, -0.45,  0.75, -0.50,
]);

// Row-major (12 x 12)
export const W_REC_INIT = new Float32Array([
   0.35,  0.18,  0.12, -0.42,  -0.30, -0.20, -0.15,  0.18,   0.10,  0.08,  0.05, -0.05,
   0.16,  0.32,  0.18, -0.38,  -0.25, -0.28, -0.12,  0.15,   0.12,  0.06,  0.08, -0.05,
   0.14,  0.16,  0.30, -0.35,  -0.22, -0.18, -0.25,  0.20,   0.08,  0.10,  0.06, -0.04,
  -0.25, -0.22, -0.20,  0.10,   0.35,  0.30,  0.28, -0.15,   0.12,  0.10,  0.08,  0.05,
  -0.28, -0.20, -0.15,  0.22,   0.45,  0.24,  0.20, -0.45,   0.25,  0.18,  0.14, -0.08,
  -0.22, -0.26, -0.18,  0.20,   0.26,  0.42,  0.22, -0.42,   0.20,  0.22,  0.16, -0.08,
  -0.18, -0.16, -0.24,  0.24,   0.22,  0.20,  0.44, -0.40,   0.18,  0.16,  0.24, -0.10,
   0.30,  0.28,  0.25, -0.12,  -0.28, -0.24, -0.22,  0.12,  -0.12, -0.10, -0.08,  0.18,
   0.12,  0.10,  0.08, -0.06,   0.30,  0.25,  0.22, -0.18,   0.28,  0.16,  0.14, -0.40,
   0.10,  0.12,  0.08, -0.05,   0.24,  0.28,  0.20, -0.16,   0.16,  0.26,  0.15, -0.38,
   0.08,  0.08,  0.12, -0.05,   0.20,  0.22,  0.28, -0.15,   0.14,  0.15,  0.30, -0.36,
  -0.10, -0.08, -0.08,  0.12,  -0.18, -0.15, -0.14,  0.25,  -0.24, -0.22, -0.20,  0.10,
]);

// Row-major (4 x 12)
export const W_OUT_INIT = new Float32Array([
  -0.08, -0.06, -0.05,  0.12,   0.48,  0.46,  0.50, -0.22,   0.34,  0.32,  0.30, -0.15,
   0.24,  0.22,  0.20, -0.10,   0.18,  0.15,  0.14, -0.08,   0.48,  0.45,  0.44, -0.20,
   0.26,  0.24,  0.22, -0.08,   0.32,  0.28,  0.30, -0.12,   0.28,  0.26,  0.24, -0.10,
   0.20,  0.18,  0.22, -0.10,   0.42,  0.40,  0.38, -0.18,   0.12,  0.10,  0.10, -0.05,
]);
export const B_OUT_INIT = new Float32Array([-0.15, -0.05, -0.08, -0.10]);

export const TAU_MEM_INIT = new Float32Array([18.0, 10.0, 12.0, 25.0]);
export const LIF_THRESH_INIT = new Float32Array([1.05, 0.90, 0.85, 1.00]);

export interface NeuralSensoryInput {
  deltaEval?: number;
  secsLeft?: number;
  memoryHitRetention?: number;
  sweetTrapScore?: number;
  rewardPulse?: number;
  provokePulse?: number;
  boredomScore?: number;
  oppTempoScore?: number;
}

export interface NeuralReadout {
  dopamine: number;
  cortisol: number;
  adrenaline: number;
  yandereSpike: boolean;
  yandereRefractory: boolean;
  yandereRefractoryLeft: number;
  tremorSpike: boolean;
  innerVoiceSpike: boolean;
  egoSpike: boolean;
  cursorVelocityMult: number;
  cursorTremorMult: number;
  egoPersistence: number;
  neuralTagVi: string;
  neuralTagEn: string;
  sensory: number[];
  liquid: number[];
  motorU: number[];
  motorSpikes: number[];
  refractory: number[];
  totalSteps: number;
  ojaUpdates: number;
  lastSleepNote: string;
}

export interface SerializedNeuralCore {
  version: 1;
  wIn: number[];
  wRec: number[];
  wOut: number[];
  s: number[];
  v: number[];
  uM: number[];
  spikes: number[];
  refractoryStepsLeft: number[];
  lastStepTs: number;
  totalSteps: number;
  ojaUpdates: number;
  lastSleepNote: string;
}

function clamp(v: number, lo: number, hi: number): number {
  return Math.max(lo, Math.min(hi, v));
}

function sanitize(v: number, fallback = 0): number {
  return Number.isFinite(v) ? v : fallback;
}

function sigmoidSafe(x: number): number {
  if (x >= 40) return 1.0;
  if (x <= -40) return 0.0;
  return 1.0 / (1.0 + Math.exp(-x));
}

export function buildSensoryVector(input: NeuralSensoryInput = {}): number[] {
  const s0 = Math.tanh((input.deltaEval ?? 0) / 2.0);
  const clk = Math.max(0, input.secsLeft ?? 180);
  const s1 =
    clk < 30
      ? clamp(Math.exp((30 - clk) / 10) / Math.exp(3), 0, 1)
      : clamp(0.12 * Math.exp(-(clk - 30) / 90), 0, 0.12);
  const s2 = clamp(input.memoryHitRetention ?? 0, 0, 1);
  const s3 = clamp(input.sweetTrapScore ?? 0, 0, 1);
  const s4 = clamp(input.rewardPulse ?? 0, 0, 1);
  const s5 = clamp(input.provokePulse ?? 0, 0, 1);
  const s6 = clamp(input.boredomScore ?? 0, 0, 1);
  const s7 = clamp(input.oppTempoScore ?? 0, -1, 1);
  return [s0, s1, s2, s3, s4, s5, s6, s7];
}

export class ShiroNeuralCore {
  public wIn: Float32Array;
  public wRec: Float32Array;
  public wOut: Float32Array;
  public s: Float32Array;
  public v: Float32Array;
  public uM: Float32Array;
  public spikes: Float32Array;
  public refractoryStepsLeft: Int32Array;
  public inRefractory: Int32Array;
  public lastStepTs: number;
  public totalSteps: number;
  public ojaUpdates: number;
  public lastSleepNote: string;

  constructor() {
    this.wIn = new Float32Array(N_LIQUID * N_SENSORY);
    this.wRec = new Float32Array(N_LIQUID * N_LIQUID);
    this.wOut = new Float32Array(N_MOTOR * N_LIQUID);
    this.s = new Float32Array(N_SENSORY);
    this.v = new Float32Array(N_LIQUID);
    this.uM = new Float32Array(N_MOTOR);
    this.spikes = new Float32Array(N_MOTOR);
    this.refractoryStepsLeft = new Int32Array(N_MOTOR);
    this.inRefractory = new Int32Array(N_MOTOR);
    this.lastStepTs = Date.now() / 1000;
    this.totalSteps = 0;
    this.ojaUpdates = 0;
    this.lastSleepNote = '';
    this.resetFactory();
  }

  public resetFactory(): void {
    this.wIn.set(W_IN_INIT);
    this.wRec.set(W_REC_INIT);
    this.wOut.set(W_OUT_INIT);
    this.s.fill(0);
    this.v.set(VLEAK_INIT);
    this.uM.fill(0);
    this.spikes.fill(0);
    this.refractoryStepsLeft.fill(0);
    this.inRefractory.fill(0);
    this.lastStepTs = Date.now() / 1000;
    this.totalSteps = 0;
    this.ojaUpdates = 0;
    this.lastSleepNote = '';
  }

  private computeChemicals(): [number, number, number] {
    const dopa = (this.v[0] + this.v[1] + this.v[2]) / 3.0 - 0.15 * Math.max(0, -this.v[3]);
    const cort = (this.v[4] + this.v[5] + this.v[6]) / 3.0 - 0.15 * Math.max(0, -this.v[7]);
    const adre = (this.v[8] + this.v[9] + this.v[10]) / 3.0 - 0.15 * Math.max(0, -this.v[11]);
    return [clamp(dopa, 0, 1), clamp(cort, 0, 1), clamp(adre, 0, 1)];
  }

  /**
   * [MIT CSAIL ncps/torch/ltc_cell.py] Fused Semi-Implicit ODE Solver:
   *   f = sigmoid(W_in @ s + W_rec @ v + bias)
   *   v_next = (cm_t * v + gleak * vleak + f * E_rev) / (cm_t + gleak + f)
   */
  public stepLiquidOde(sensoryVec: ArrayLike<number>, dtSeconds: number, unfolds = ODE_UNFOLDS): Float32Array {
    const dtSafe = Math.max(1e-4, Number.isFinite(dtSeconds) ? dtSeconds : DT_MIN_PLAY_SEC);
    const nUnf = Math.max(1, Math.floor(unfolds));
    const h = dtSafe / nUnf;

    const inDrive = new Float32Array(N_LIQUID);
    for (let i = 0; i < N_LIQUID; i++) {
      let acc = B_IN_INIT[i];
      const rowOff = i * N_SENSORY;
      for (let j = 0; j < N_SENSORY; j++) {
        const sv = clamp(sanitize(sensoryVec[j] ?? 0, 0), -1, 1);
        acc += this.wIn[rowOff + j] * sv;
      }
      inDrive[i] = acc;
    }

    const vCur = new Float32Array(N_LIQUID);
    for (let i = 0; i < N_LIQUID; i++) {
      vCur[i] = clamp(sanitize(this.v[i], 0), -1, 1);
    }
    const vNext = new Float32Array(N_LIQUID);

    for (let step = 0; step < nUnf; step++) {
      for (let i = 0; i < N_LIQUID; i++) {
        let recAcc = 0;
        const rowOff = i * N_LIQUID;
        for (let k = 0; k < N_LIQUID; k++) {
          recAcc += this.wRec[rowOff + k] * vCur[k];
        }
        const f = sigmoidSafe(inDrive[i] + recAcc);
        const cmT = CM_INIT[i] / h;
        const num = cmT * vCur[i] + GLEAK_INIT[i] * VLEAK_INIT[i] + f * E_REV_INIT[i];
        const den = cmT + GLEAK_INIT[i] + f;
        vNext[i] = clamp(sanitize(num / den, 0), -1, 1);
      }
      vCur.set(vNext);
    }

    this.v.set(vCur);
    return this.v;
  }

  /**
   * [snntorch leaky.py + Shikhargupta refractory_time]
   * LIF spiking voi beta = exp(-dt / tau_mem) va ky tro 2 nuoc.
   */
  public stepLifSpiking(dtSeconds: number): { uM: Float32Array; spikes: Float32Array } {
    const dtSafe = Math.max(1e-4, Number.isFinite(dtSeconds) ? dtSeconds : DT_MIN_PLAY_SEC);
    for (let k = 0; k < N_MOTOR; k++) {
      if (this.refractoryStepsLeft[k] > 0) {
        this.uM[k] = 0;
        this.spikes[k] = 0;
        this.inRefractory[k] = 1;
        this.refractoryStepsLeft[k] = this.refractoryStepsLeft[k] - 1;
      } else {
        this.inRefractory[k] = 0;
        const beta = Math.exp(-dtSafe / TAU_MEM_INIT[k]);
        let iSyn = B_OUT_INIT[k];
        const rowOff = k * N_LIQUID;
        for (let i = 0; i < N_LIQUID; i++) {
          iSyn += this.wOut[rowOff + i] * this.v[i];
        }
        const uNext = clamp(sanitize(beta * this.uM[k] + iSyn, 0), 0, 3);
        if (uNext >= LIF_THRESH_INIT[k]) {
          this.spikes[k] = 1;
          this.uM[k] = 0;
          this.refractoryStepsLeft[k] = REFRACTORY_STEPS;
        } else {
          this.spikes[k] = 0;
          this.uM[k] = uNext;
        }
      }
    }
    return { uM: this.uM, spikes: this.spikes };
  }

  public step(
    sensory: ArrayLike<number>,
    dtSeconds = 1.5,
    clampDt = true,
    nowTs?: number
  ): NeuralReadout {
    const dtUse = !Number.isFinite(dtSeconds) || dtSeconds <= 0
      ? DT_MIN_PLAY_SEC
      : clampDt
        ? clamp(dtSeconds, DT_MIN_PLAY_SEC, DT_MAX_PLAY_SEC)
        : dtSeconds;

    for (let j = 0; j < N_SENSORY; j++) {
      this.s[j] = clamp(sanitize(sensory[j] ?? 0, 0), -1, 1);
    }

    this.stepLiquidOde(this.s, dtUse, ODE_UNFOLDS);
    this.stepLifSpiking(dtUse);
    this.totalSteps += 1;
    this.lastStepTs = nowTs ?? Date.now() / 1000;
    return this.getReadout();
  }

  /**
   * [Oja's Normalized Hebbian Rule] Chuan hoa tu dong + keo nhe ve W_init:
   *   dW_ij = lr * R_mod * y_i * (x_j - y_i * W_ij) - weight_decay * (W_ij - W_init_ij)
   */
  public applyOjaPlasticity(rewardMod: number, lr = OJA_LR, weightDecay = OJA_WEIGHT_DECAY): void {
    const rMod = clamp(sanitize(rewardMod, 0), -1, 1);

    // W_in (12 x 8)
    for (let i = 0; i < N_LIQUID; i++) {
      const y = this.v[i];
      const rowOff = i * N_SENSORY;
      for (let j = 0; j < N_SENSORY; j++) {
        const idx = rowOff + j;
        const w = this.wIn[idx];
        const dw = lr * rMod * y * (this.s[j] - y * w) - weightDecay * (w - W_IN_INIT[idx]);
        this.wIn[idx] = clamp(sanitize(w + dw, W_IN_INIT[idx]), -WEIGHT_CLIP, WEIGHT_CLIP);
      }
    }

    // W_out (4 x 12)
    for (let k = 0; k < N_MOTOR; k++) {
      const y = Math.max(this.spikes[k], clamp(this.uM[k], 0, 1));
      const rowOff = k * N_LIQUID;
      for (let i = 0; i < N_LIQUID; i++) {
        const idx = rowOff + i;
        const w = this.wOut[idx];
        const dw = lr * rMod * y * (this.v[i] - y * w) - weightDecay * (w - W_OUT_INIT[idx]);
        this.wOut[idx] = clamp(sanitize(w + dw, W_OUT_INIT[idx]), -WEIGHT_CLIP, WEIGHT_CLIP);
      }
    }

    this.ojaUpdates += 1;
  }

  public applySleepConsolidation(
    lastPlayedAtSec: number,
    nowTsSec?: number
  ): { consolidated: boolean; hoursSlept: number } {
    const nowV = nowTsSec ?? Date.now() / 1000;
    const elapsed = Math.max(0, nowV - (lastPlayedAtSec || 0));
    if (lastPlayedAtSec <= 0 || elapsed < SLEEP_CONSOLIDATION_SEC) {
      return { consolidated: false, hoursSlept: Number((elapsed / 3600).toFixed(2)) };
    }
    const hours = Number((elapsed / 3600).toFixed(1));
    for (let i = 4; i < 12; i++) {
      this.v[i] = VLEAK_INIT[i] + 0.12 * (this.v[i] - VLEAK_INIT[i]);
    }
    for (let i = 0; i < 4; i++) {
      this.v[i] = VLEAK_INIT[i] + 0.40 * (this.v[i] - VLEAK_INIT[i]);
    }
    this.uM.fill(0);
    this.spikes.fill(0);
    this.refractoryStepsLeft.fill(0);
    this.inRefractory.fill(0);
    this.lastStepTs = nowV;
    this.lastSleepNote = `Ngủ sâu ${hours}h: đã hạ Cortisol/Adrenaline & củng cố 2 bẫy chính`;
    return { consolidated: true, hoursSlept: hours };
  }

  public getReadout(): NeuralReadout {
    const [dopa, cort, adre] = this.computeChemicals();
    const yandereSpike = this.spikes[0] >= 0.5;
    const yandereRef = (this.inRefractory[0] > 0 || this.refractoryStepsLeft[0] > 0) && !yandereSpike;
    const tremorSpike = this.spikes[1] >= 0.5;
    const innerVoiceSpike = this.spikes[2] >= 0.5;
    const egoSpike = this.spikes[3] >= 0.5;

    const cursorVelocityMult = clamp(0.88 + 0.30 * adre + 0.14 * dopa - (yandereRef ? 0.14 : 0), 0.80, 1.35);
    const cursorTremorMult = clamp(0.82 + 0.55 * adre + 0.25 * cort + (tremorSpike ? 0.15 : 0), 0.75, 1.65);
    const egoPersistence = clamp(cort * 0.55 + dopa * 0.45 + (egoSpike ? 0.20 : 0), 0, 1);

    let neuralTagVi = '';
    let neuralTagEn = '';
    if (yandereSpike) {
      neuralTagVi = '[Não: Bùng nổ Yandere!]';
      neuralTagEn = '[Brain: Yandere spike!]';
    } else if (yandereRef) {
      neuralTagVi = '[Não: Trơ sau xung Yandere]';
      neuralTagEn = '[Brain: Refractory cooldown]';
    } else if (adre >= 0.65) {
      neuralTagVi = '[Não: Adrenaline dồn]';
      neuralTagEn = '[Brain: Adrenaline surge]';
    } else if (cort >= 0.62) {
      neuralTagVi = '[Não: Cortisol âm ỉ]';
      neuralTagEn = '[Brain: Cortisol simmering]';
    } else if (dopa >= 0.62) {
      neuralTagVi = '[Não: Dopamine cao]';
      neuralTagEn = '[Brain: Dopamine high]';
    }

    const round4 = (x: number) => Number(x.toFixed(4));
    return {
      dopamine: round4(dopa),
      cortisol: round4(cort),
      adrenaline: round4(adre),
      yandereSpike,
      yandereRefractory: yandereRef,
      yandereRefractoryLeft: this.refractoryStepsLeft[0],
      tremorSpike,
      innerVoiceSpike,
      egoSpike,
      cursorVelocityMult: Number(cursorVelocityMult.toFixed(3)),
      cursorTremorMult: Number(cursorTremorMult.toFixed(3)),
      egoPersistence: Number(egoPersistence.toFixed(3)),
      neuralTagVi,
      neuralTagEn,
      sensory: Array.from(this.s, round4),
      liquid: Array.from(this.v, round4),
      motorU: Array.from(this.uM, round4),
      motorSpikes: Array.from(this.spikes, (x) => (x >= 0.5 ? 1 : 0)),
      refractory: Array.from(this.refractoryStepsLeft),
      totalSteps: this.totalSteps,
      ojaUpdates: this.ojaUpdates,
      lastSleepNote: this.lastSleepNote,
    };
  }

  public toJSON(): SerializedNeuralCore {
    const r5 = (arr: ArrayLike<number>) => Array.from({ length: arr.length }, (_, i) => Number((arr[i] ?? 0).toFixed(5)));
    return {
      version: 1,
      wIn: r5(this.wIn),
      wRec: r5(this.wRec),
      wOut: r5(this.wOut),
      s: r5(this.s),
      v: r5(this.v),
      uM: r5(this.uM),
      spikes: Array.from(this.spikes),
      refractoryStepsLeft: Array.from(this.refractoryStepsLeft),
      lastStepTs: this.lastStepTs,
      totalSteps: this.totalSteps,
      ojaUpdates: this.ojaUpdates,
      lastSleepNote: this.lastSleepNote,
    };
  }

  public loadJSON(data: Partial<SerializedNeuralCore> | null | undefined): boolean {
    if (!data || typeof data !== 'object') return false;
    try {
      if (Array.isArray(data.wIn) && data.wIn.length === N_LIQUID * N_SENSORY) {
        for (let i = 0; i < data.wIn.length; i++) this.wIn[i] = clamp(sanitize(data.wIn[i], W_IN_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP);
      }
      if (Array.isArray(data.wRec) && data.wRec.length === N_LIQUID * N_LIQUID) {
        for (let i = 0; i < data.wRec.length; i++) this.wRec[i] = clamp(sanitize(data.wRec[i], W_REC_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP);
      }
      if (Array.isArray(data.wOut) && data.wOut.length === N_MOTOR * N_LIQUID) {
        for (let i = 0; i < data.wOut.length; i++) this.wOut[i] = clamp(sanitize(data.wOut[i], W_OUT_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP);
      }
      if (Array.isArray(data.s) && data.s.length === N_SENSORY) {
        for (let i = 0; i < data.s.length; i++) this.s[i] = clamp(sanitize(data.s[i], 0), -1, 1);
      }
      if (Array.isArray(data.v) && data.v.length === N_LIQUID) {
        for (let i = 0; i < data.v.length; i++) this.v[i] = clamp(sanitize(data.v[i], 0), -1, 1);
      }
      if (Array.isArray(data.uM) && data.uM.length === N_MOTOR) {
        for (let i = 0; i < data.uM.length; i++) this.uM[i] = clamp(sanitize(data.uM[i], 0), 0, 3);
      }
      if (Array.isArray(data.spikes) && data.spikes.length === N_MOTOR) {
        for (let i = 0; i < data.spikes.length; i++) this.spikes[i] = data.spikes[i] >= 0.5 ? 1 : 0;
      }
      if (Array.isArray(data.refractoryStepsLeft) && data.refractoryStepsLeft.length === N_MOTOR) {
        for (let i = 0; i < data.refractoryStepsLeft.length; i++) this.refractoryStepsLeft[i] = Math.max(0, Math.min(5, Math.floor(data.refractoryStepsLeft[i] || 0)));
      }
      if (typeof data.lastStepTs === 'number' && Number.isFinite(data.lastStepTs)) this.lastStepTs = data.lastStepTs;
      if (typeof data.totalSteps === 'number' && Number.isFinite(data.totalSteps)) this.totalSteps = Math.max(0, Math.floor(data.totalSteps));
      if (typeof data.ojaUpdates === 'number' && Number.isFinite(data.ojaUpdates)) this.ojaUpdates = Math.max(0, Math.floor(data.ojaUpdates));
      if (typeof data.lastSleepNote === 'string') this.lastSleepNote = data.lastSleepNote;
      return true;
    } catch {
      return false;
    }
  }
}

export function loadNeuralCore(): ShiroNeuralCore {
  const core = new ShiroNeuralCore();
  const storage = typeof window !== 'undefined' ? window.localStorage : null;
  if (!storage) return core;
  try {
    const raw = storage.getItem(NEURAL_STORAGE_KEY);
    if (raw) {
      core.loadJSON(JSON.parse(raw) as Partial<SerializedNeuralCore>);
    }
  } catch {
    // Fallback cleanly to factory weights
  }
  return core;
}

export function saveNeuralCore(core: ShiroNeuralCore): void {
  const storage = typeof window !== 'undefined' ? window.localStorage : null;
  if (!storage) return;
  try {
    storage.setItem(NEURAL_STORAGE_KEY, JSON.stringify(core.toJSON()));
  } catch {
    // Ignore quota errors
  }
}

export function resetStoredNeuralCore(): ShiroNeuralCore {
  const core = new ShiroNeuralCore();
  saveNeuralCore(core);
  return core;
}

export const SENSORY_LABELS_VI = [
  'EvalΔ',
  'Áp giờ',
  'Ký ức',
  'Bẫy ngọt',
  'Thưởng',
  'Chọc quê',
  'Chán',
  'Nhịp đối',
] as const;

export const LIQUID_LABELS_VI = [
  'D1', 'D2', 'D3', 'D−',
  'C1', 'C2', 'C3', 'C−',
  'A1', 'A2', 'A3', 'A−',
] as const;

export const MOTOR_LABELS_VI = [
  'Yandere',
  'Run tay',
  'Thoại',
  'Cái tôi',
] as const;
