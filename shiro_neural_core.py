# -*- coding: utf-8 -*-
"""
shiro_neural_core.py — Vi mach Than kinh Lai 24 No-ron (Hybrid Liquid-Spiking Micro-Circuit)
Kien truc: 8 Sensory -> 12 LTC Liquid (Fused Semi-Implicit ODE) -> 4 LIF Spiking (with Refractory)
0 dependency ngoai (pure Python stdlib: math, time) de dong goi gon nhe voi build.bat va chay moi moi truong.

Nguon phuong trinh chuan:
  1. MIT CSAIL ncps/torch/ltc_cell.py (_ode_solver Fused Semi-Implicit, unfolds=4):
       f = sigmoid(W_in @ s + W_rec @ v + bias)
       v_next = (cm_t * v + gleak * vleak + f * E_rev) / (cm_t + gleak + f)
       voi cm_t = cm / (dt / unfolds), cm > 0, gleak > 0, E_rev in {+1.0, -1.0}
  2. snntorch/_neurons/leaky.py + Shikhargupta/Spiking-Neural-Network/Neuron.py:
       beta = exp(-dt / tau_mem)
       neu refractory_steps_left > 0: u_m = 0.0, spike = 0.0, refractory_steps_left -= 1
       nguoc lai: u_m = beta * u_m + I_syn; neu u_m >= threshold: spike = 1.0, u_m = 0.0, refractory = 2
  3. Oja's Normalized Hebbian Rule + weight_decay ve W_init + clip [-1.5, 1.5]:
       dW_ij = lr * R_mod * y_i * (x_j - y_i * W_ij) - weight_decay * (W_ij - W_init_ij)
"""

from __future__ import annotations

import math
import time


# --- Hang so sinh hoc (dong bo 1:1 voi src/engine/shiroNeuralCore.ts) ---
N_SENSORY = 8
N_LIQUID = 12
N_MOTOR = 4
N_TOTAL = N_SENSORY + N_LIQUID + N_MOTOR  # 24

ODE_UNFOLDS = 4
REFRACTORY_STEPS = 2
DT_MIN_PLAY_SEC = 0.1
DT_MAX_PLAY_SEC = 60.0

OJA_LR = 0.004
OJA_WEIGHT_DECAY = 0.01
WEIGHT_CLIP = 1.5

SLEEP_CONSOLIDATION_HOURS = 6.0
SLEEP_CONSOLIDATION_SEC = SLEEP_CONSOLIDATION_HOURS * 3600.0

# Nhom 0..3: Dopamine (trung binh), 4..7: Cortisol (gleak nho, lau tan), 8..11: Adrenaline (gleak lon, nhanh)
CM_INIT = [1.00, 1.10, 0.95, 1.00, 2.20, 2.50, 2.00, 1.80, 0.45, 0.40, 0.50, 0.48]
GLEAK_INIT = [0.22, 0.20, 0.25, 0.28, 0.06, 0.05, 0.07, 0.08, 0.65, 0.72, 0.60, 0.68]
VLEAK_INIT = [0.32, 0.28, 0.30, 0.00, 0.10, 0.08, 0.12, 0.00, 0.12, 0.10, 0.14, 0.00]
# E_rev: +1.0 kich thich (excitatory), -1.0 uc che (inhibitory interneurons index 3, 7, 11)
E_REV_INIT = [1.0, 1.0, 1.0, -1.0, 1.0, 1.0, 1.0, -1.0, 1.0, 1.0, 1.0, -1.0]

# Bias ban dau cho 12 LTC neurons
B_IN_INIT = [-0.95, -1.00, -0.90, -1.20, -1.30, -1.35, -1.25, -1.20, -1.15, -1.20, -1.10, -1.25]

# W_in (12 x 8 flat row-major): s0=eval, s1=clock, s2=mem, s3=sweet_trap, s4=reward, s5=provoke, s6=boredom, s7=opp_tempo
W_IN_INIT = [
    # Dopamine (0..3) — 3 is inhibitory brake
     0.90, -0.25,  0.30,  0.85,  1.25, -0.55, -0.70,  0.10,
     0.80, -0.20,  0.40,  0.95,  1.10, -0.45, -0.60,  0.15,
     0.70, -0.15,  0.25,  0.75,  1.30, -0.40, -0.55,  0.05,
    -0.45,  0.30, -0.10, -0.35, -0.80,  0.65,  0.85,  0.00,
    # Cortisol (4..7) — 7 is inhibitory brake
    -0.85,  0.70,  0.35, -0.15, -0.95,  1.35,  0.45,  0.25,
    -0.75,  0.60,  0.45, -0.10, -0.85,  1.25,  0.35,  0.20,
    -0.90,  0.55,  0.25, -0.20, -0.75,  1.40,  0.50,  0.30,
     0.55, -0.30, -0.10,  0.25,  0.90, -0.70, -0.20, -0.10,
    # Adrenaline (8..11) — 11 is inhibitory brake
     0.25,  1.40,  0.55,  0.70,  0.15,  0.85, -0.60,  0.90,
     0.30,  1.30,  0.45,  0.80,  0.20,  0.90, -0.50,  0.85,
     0.20,  1.45,  0.60,  0.65,  0.10,  0.75, -0.55,  0.95,
    -0.15, -0.85, -0.25, -0.30,  0.45, -0.45,  0.75, -0.50,
]

# W_rec (12 x 12 flat row-major): tuong tac hoi tiep sinh hoc giua Dopamine / Cortisol / Adrenaline
W_REC_INIT = [
     0.35,  0.18,  0.12, -0.42, -0.30, -0.20, -0.15,  0.18,  0.10,  0.08,  0.05, -0.05,
     0.16,  0.32,  0.18, -0.38, -0.25, -0.28, -0.12,  0.15,  0.12,  0.06,  0.08, -0.05,
     0.14,  0.16,  0.30, -0.35, -0.22, -0.18, -0.25,  0.20,  0.08,  0.10,  0.06, -0.04,
    -0.25, -0.22, -0.20,  0.10,  0.35,  0.30,  0.28, -0.15,  0.12,  0.10,  0.08,  0.05,
    -0.28, -0.20, -0.15,  0.22,  0.45,  0.24,  0.20, -0.45,  0.25,  0.18,  0.14, -0.08,
    -0.22, -0.26, -0.18,  0.20,  0.26,  0.42,  0.22, -0.42,  0.20,  0.22,  0.16, -0.08,
    -0.18, -0.16, -0.24,  0.24,  0.22,  0.20,  0.44, -0.40,  0.18,  0.16,  0.24, -0.10,
     0.30,  0.28,  0.25, -0.12, -0.28, -0.24, -0.22,  0.12, -0.12, -0.10, -0.08,  0.18,
     0.12,  0.10,  0.08, -0.06,  0.30,  0.25,  0.22, -0.18,  0.28,  0.16,  0.14, -0.40,
     0.10,  0.12,  0.08, -0.05,  0.24,  0.28,  0.20, -0.16,  0.16,  0.26,  0.15, -0.38,
     0.08,  0.08,  0.12, -0.05,  0.20,  0.22,  0.28, -0.15,  0.14,  0.15,  0.30, -0.36,
    -0.10, -0.08, -0.08,  0.12, -0.18, -0.15, -0.14,  0.25, -0.24, -0.22, -0.20,  0.10,
]

# W_out (4 x 12 flat row-major): m0=Yandere, m1=Tremor/Vel, m2=InnerVoiceGate, m3=EgoPersistence
W_OUT_INIT = [
    # m0: Yandere Berserk Spike (manh boi Cortisol + Adrenaline)
    -0.08, -0.06, -0.05,  0.12,  0.48,  0.46,  0.50, -0.22,  0.34,  0.32,  0.30, -0.15,
    # m1: Tremor & Velocity (Adrenaline + Dopamine)
     0.24,  0.22,  0.20, -0.10,  0.18,  0.15,  0.14, -0.08,  0.48,  0.45,  0.44, -0.20,
    # m2: Inner Voice Gate (phan ung cam xuc noi bat)
     0.26,  0.24,  0.22, -0.08,  0.32,  0.28,  0.30, -0.12,  0.28,  0.26,  0.24, -0.10,
    # m3: Ego Persistence (co chap / doi buong co)
     0.20,  0.18,  0.22, -0.10,  0.42,  0.40,  0.38, -0.18,  0.12,  0.10,  0.10, -0.05,
]
B_OUT_INIT = [-0.15, -0.05, -0.08, -0.10]

TAU_MEM_INIT = [18.0, 10.0, 12.0, 25.0]
LIF_THRESH_INIT = [1.05, 0.90, 0.85, 1.00]


def _clamp(v: float, lo: float, hi: float) -> float:
    return float(max(lo, min(hi, v)))


def _sanitize(v: float, fallback: float = 0.0) -> float:
    fv = float(v)
    return fv if math.isfinite(fv) else fallback


def _sigmoid_safe(x: float) -> float:
    if x >= 40.0:
        return 1.0
    if x <= -40.0:
        return 0.0
    return 1.0 / (1.0 + math.exp(-x))


def build_sensory_vector(
    delta_eval: float = 0.0,
    secs_left: float = 180.0,
    memory_hit_retention: float = 0.0,
    sweet_trap_score: float = 0.0,
    reward_pulse: float = 0.0,
    provoke_pulse: float = 0.0,
    boredom_score: float = 0.0,
    opp_tempo_score: float = 0.0,
) -> list[float]:
    """Chuan hoa 8 no-ron cam giac s0..s7."""
    s0 = math.tanh(_sanitize(delta_eval, 0.0) / 2.0)
    clk = max(0.0, _sanitize(secs_left, 180.0))
    if clk < 30.0:
        s1 = _clamp(math.exp((30.0 - clk) / 10.0) / math.exp(3.0), 0.0, 1.0)
    else:
        s1 = _clamp(0.12 * math.exp(-(clk - 30.0) / 90.0), 0.0, 0.12)
    s2 = _clamp(_sanitize(memory_hit_retention, 0.0), 0.0, 1.0)
    s3 = _clamp(_sanitize(sweet_trap_score, 0.0), 0.0, 1.0)
    s4 = _clamp(_sanitize(reward_pulse, 0.0), 0.0, 1.0)
    s5 = _clamp(_sanitize(provoke_pulse, 0.0), 0.0, 1.0)
    s6 = _clamp(_sanitize(boredom_score, 0.0), 0.0, 1.0)
    s7 = _clamp(_sanitize(opp_tempo_score, 0.0), -1.0, 1.0)
    return [s0, s1, s2, s3, s4, s5, s6, s7]


class ShiroNeuralCore:
    """
    Vi mach Than kinh Lai 24 No-ron (8 Sensory -> 12 LTC Liquid -> 4 LIF Spiking).
    Thuan Python stdlib (0 dependency ngoai, dong bo so hoc 1:1 voi TypeScript Float32Array).
    """

    def __init__(self):
        self.reset_factory()

    def reset_factory(self) -> None:
        self.w_in = list(W_IN_INIT)
        self.w_rec = list(W_REC_INIT)
        self.w_out = list(W_OUT_INIT)
        self.b_in = list(B_IN_INIT)
        self.b_out = list(B_OUT_INIT)
        self.s = [0.0] * N_SENSORY
        self.v = list(VLEAK_INIT)
        self.u_m = [0.0] * N_MOTOR
        self.spikes = [0.0] * N_MOTOR
        self.refractory_steps_left = [0] * N_MOTOR
        self.in_refractory = [0] * N_MOTOR
        self.last_step_ts = time.time()
        self.total_steps = 0
        self.oja_updates = 0
        self.last_sleep_note = ""

    def _compute_chemicals(self) -> tuple[float, float, float]:
        dopa = (self.v[0] + self.v[1] + self.v[2]) / 3.0 - 0.15 * max(0.0, -self.v[3])
        cort = (self.v[4] + self.v[5] + self.v[6]) / 3.0 - 0.15 * max(0.0, -self.v[7])
        adre = (self.v[8] + self.v[9] + self.v[10]) / 3.0 - 0.15 * max(0.0, -self.v[11])
        return _clamp(dopa, 0.0, 1.0), _clamp(cort, 0.0, 1.0), _clamp(adre, 0.0, 1.0)

    def step_liquid_ode(self, sensory_vec: list[float], dt_seconds: float, unfolds: int = ODE_UNFOLDS) -> list[float]:
        """
        [MIT CSAIL ncps/torch/ltc_cell.py] Fused Semi-Implicit ODE Solver:
          f = sigmoid(W_in @ s + W_rec @ v + bias)
          v_next = (cm_t * v + gleak * vleak + f * E_rev) / (cm_t + gleak + f)
        On dinh tuyet doi voi moi dt > 0 (tu 0.05s den 300s+), khong bao gio NaN/Inf.
        """
        dt_safe = max(1e-4, _sanitize(dt_seconds, DT_MIN_PLAY_SEC))
        n_unf = max(1, int(unfolds))
        h = dt_safe / float(n_unf)

        s_vec = [_clamp(_sanitize(sensory_vec[j], 0.0), -1.0, 1.0) if j < len(sensory_vec) else 0.0 for j in range(N_SENSORY)]
        in_drive = [0.0] * N_LIQUID
        for i in range(N_LIQUID):
            acc = self.b_in[i]
            row_off = i * N_SENSORY
            for j in range(N_SENSORY):
                acc += self.w_in[row_off + j] * s_vec[j]
            in_drive[i] = acc

        v_cur = [_clamp(_sanitize(self.v[i], 0.0), -1.0, 1.0) for i in range(N_LIQUID)]
        v_next = [0.0] * N_LIQUID
        for _ in range(n_unf):
            for i in range(N_LIQUID):
                rec_acc = 0.0
                row_off = i * N_LIQUID
                for k in range(N_LIQUID):
                    rec_acc += self.w_rec[row_off + k] * v_cur[k]
                f = _sigmoid_safe(in_drive[i] + rec_acc)
                cm_t = CM_INIT[i] / h
                num = cm_t * v_cur[i] + GLEAK_INIT[i] * VLEAK_INIT[i] + f * E_REV_INIT[i]
                den = cm_t + GLEAK_INIT[i] + f
                v_next[i] = _clamp(_sanitize(num / den, 0.0), -1.0, 1.0)
            v_cur = list(v_next)

        self.v = v_cur
        return self.v

    def step_lif_spiking(self, dt_seconds: float) -> tuple[list[float], list[float]]:
        """
        [snntorch leaky.py + Shikhargupta refractory_time]
        LIF spiking voi thoi gian thuc beta = exp(-dt / tau_mem) va ky tro 2 nuoc.
        """
        dt_safe = max(1e-4, _sanitize(dt_seconds, DT_MIN_PLAY_SEC))
        for k in range(N_MOTOR):
            if self.refractory_steps_left[k] > 0:
                self.u_m[k] = 0.0
                self.spikes[k] = 0.0
                self.in_refractory[k] = 1
                self.refractory_steps_left[k] = int(self.refractory_steps_left[k]) - 1
            else:
                self.in_refractory[k] = 0
                beta = math.exp(-dt_safe / TAU_MEM_INIT[k])
                i_syn = self.b_out[k]
                row_off = k * N_LIQUID
                for i in range(N_LIQUID):
                    i_syn += self.w_out[row_off + i] * self.v[i]
                u_next = _clamp(_sanitize(beta * self.u_m[k] + i_syn, 0.0), 0.0, 3.0)
                if u_next >= LIF_THRESH_INIT[k]:
                    self.spikes[k] = 1.0
                    self.u_m[k] = 0.0
                    self.refractory_steps_left[k] = REFRACTORY_STEPS
                else:
                    self.spikes[k] = 0.0
                    self.u_m[k] = u_next
        return self.u_m, self.spikes

    def step(
        self,
        sensory: list[float],
        dt_seconds: float = 1.5,
        clamp_dt: bool = True,
        now_ts: float | None = None,
    ) -> dict:
        if not math.isfinite(dt_seconds) or dt_seconds <= 0.0:
            dt_use = DT_MIN_PLAY_SEC
        elif clamp_dt:
            dt_use = _clamp(float(dt_seconds), DT_MIN_PLAY_SEC, DT_MAX_PLAY_SEC)
        else:
            dt_use = float(dt_seconds)

        s_arr = [_clamp(_sanitize(sensory[j], 0.0), -1.0, 1.0) if j < len(sensory) else 0.0 for j in range(N_SENSORY)]
        self.s = s_arr

        self.step_liquid_ode(s_arr, dt_use, ODE_UNFOLDS)
        self.step_lif_spiking(dt_use)
        self.total_steps += 1
        self.last_step_ts = float(now_ts if now_ts is not None else time.time())
        return self.get_readout()

    def apply_oja_plasticity(
        self,
        reward_mod: float,
        lr: float = OJA_LR,
        weight_decay: float = OJA_WEIGHT_DECAY,
    ) -> None:
        """
        [Oja's Normalized Hebbian Rule] Chuan hoa tu dong + keo nhe ve W_init:
          dW_ij = lr * R_mod * y_i * (x_j - y_i * W_ij) - weight_decay * (W_ij - W_init_ij)
        """
        r_mod = _clamp(_sanitize(reward_mod, 0.0), -1.0, 1.0)
        lr_f = float(lr)
        wd_f = float(weight_decay)

        # Cap nhat W_in (12 x 8)
        for i in range(N_LIQUID):
            y = self.v[i]
            row_off = i * N_SENSORY
            for j in range(N_SENSORY):
                idx = row_off + j
                w = self.w_in[idx]
                dw = lr_f * r_mod * y * (self.s[j] - y * w) - wd_f * (w - W_IN_INIT[idx])
                self.w_in[idx] = _clamp(_sanitize(w + dw, W_IN_INIT[idx]), -WEIGHT_CLIP, WEIGHT_CLIP)

        # Cap nhat W_out (4 x 12)
        for k in range(N_MOTOR):
            y = max(self.spikes[k], _clamp(self.u_m[k], 0.0, 1.0))
            row_off = k * N_LIQUID
            for i in range(N_LIQUID):
                idx = row_off + i
                w = self.w_out[idx]
                dw = lr_f * r_mod * y * (self.v[i] - y * w) - wd_f * (w - W_OUT_INIT[idx])
                self.w_out[idx] = _clamp(_sanitize(w + dw, W_OUT_INIT[idx]), -WEIGHT_CLIP, WEIGHT_CLIP)

        self.oja_updates += 1

    def apply_sleep_consolidation(self, last_played_at: float, now_ts: float | None = None) -> dict:
        """Offline Sleep Consolidation sau >= 6 tieng nghi: ha Cortisol/Adrenaline, reset LIF."""
        now_v = float(now_ts if now_ts is not None else time.time())
        elapsed = max(0.0, now_v - float(last_played_at or 0.0))
        if last_played_at <= 0.0 or elapsed < SLEEP_CONSOLIDATION_SEC:
            return {"consolidated": False, "hours_slept": round(elapsed / 3600.0, 2)}

        hours = round(elapsed / 3600.0, 1)
        for i in range(4, 12):
            self.v[i] = VLEAK_INIT[i] + 0.12 * (self.v[i] - VLEAK_INIT[i])
        for i in range(0, 4):
            self.v[i] = VLEAK_INIT[i] + 0.40 * (self.v[i] - VLEAK_INIT[i])
        self.u_m = [0.0] * N_MOTOR
        self.spikes = [0.0] * N_MOTOR
        self.refractory_steps_left = [0] * N_MOTOR
        self.in_refractory = [0] * N_MOTOR
        self.last_step_ts = now_v
        self.last_sleep_note = f"Ngủ sâu {hours}h: đã hạ Cortisol/Adrenaline & củng cố 2 bẫy chính"
        return {"consolidated": True, "hours_slept": hours}

    def get_readout(self) -> dict:
        dopa, cort, adre = self._compute_chemicals()
        yandere_spike = bool(self.spikes[0] >= 0.5)
        yandere_ref = (int(self.in_refractory[0]) > 0 or int(self.refractory_steps_left[0]) > 0) and not yandere_spike
        tremor_spike = bool(self.spikes[1] >= 0.5)
        inner_voice_spike = bool(self.spikes[2] >= 0.5)
        ego_spike = bool(self.spikes[3] >= 0.5)

        cursor_velocity_mult = _clamp(0.88 + 0.30 * adre + 0.14 * dopa - (0.14 if yandere_ref else 0.0), 0.80, 1.35)
        cursor_tremor_mult = _clamp(0.82 + 0.55 * adre + 0.25 * cort + (0.15 if tremor_spike else 0.0), 0.75, 1.65)
        ego_persistence = _clamp((cort * 0.55 + dopa * 0.45) + (0.20 if ego_spike else 0.0), 0.0, 1.0)

        if yandere_spike:
            neural_tag = "[Não: Bùng nổ Yandere!]"
            neural_tag_en = "[Brain: Yandere spike!]"
        elif yandere_ref:
            neural_tag = "[Não: Trơ sau xung Yandere]"
            neural_tag_en = "[Brain: Refractory cooldown]"
        elif adre >= 0.65:
            neural_tag = "[Não: Adrenaline dồn]"
            neural_tag_en = "[Brain: Adrenaline surge]"
        elif cort >= 0.62:
            neural_tag = "[Não: Cortisol âm ỉ]"
            neural_tag_en = "[Brain: Cortisol simmering]"
        elif dopa >= 0.62:
            neural_tag = "[Não: Dopamine cao]"
            neural_tag_en = "[Brain: Dopamine high]"
        else:
            neural_tag = ""
            neural_tag_en = ""

        return {
            "dopamine": round(dopa, 4),
            "cortisol": round(cort, 4),
            "adrenaline": round(adre, 4),
            "yandere_spike": yandere_spike,
            "yandere_refractory": yandere_ref,
            "yandere_refractory_left": int(self.refractory_steps_left[0]),
            "tremor_spike": tremor_spike,
            "inner_voice_spike": inner_voice_spike,
            "ego_spike": ego_spike,
            "cursor_velocity_mult": round(cursor_velocity_mult, 3),
            "cursor_tremor_mult": round(cursor_tremor_mult, 3),
            "ego_persistence": round(ego_persistence, 3),
            "neural_tag_vi": neural_tag,
            "neural_tag_en": neural_tag_en,
            "sensory": [round(float(x), 4) for x in self.s],
            "liquid": [round(float(x), 4) for x in self.v],
            "motor_u": [round(float(x), 4) for x in self.u_m],
            "motor_spikes": [int(x >= 0.5) for x in self.spikes],
            "refractory": [int(x) for x in self.refractory_steps_left],
            "total_steps": int(self.total_steps),
            "oja_updates": int(self.oja_updates),
            "last_sleep_note": self.last_sleep_note,
        }

    def to_dict(self) -> dict:
        return {
            "version": 1,
            "w_in": [round(float(x), 5) for x in self.w_in],
            "w_rec": [round(float(x), 5) for x in self.w_rec],
            "w_out": [round(float(x), 5) for x in self.w_out],
            "s": [round(float(x), 5) for x in self.s],
            "v": [round(float(x), 5) for x in self.v],
            "u_m": [round(float(x), 5) for x in self.u_m],
            "spikes": [float(x) for x in self.spikes],
            "refractory_steps_left": [int(x) for x in self.refractory_steps_left],
            "last_step_ts": float(self.last_step_ts),
            "total_steps": int(self.total_steps),
            "oja_updates": int(self.oja_updates),
            "last_sleep_note": str(self.last_sleep_note or ""),
        }

    def load_dict(self, data: dict | None) -> bool:
        if not isinstance(data, dict):
            return False
        try:
            if isinstance(data.get("w_in"), list) and len(data["w_in"]) == N_LIQUID * N_SENSORY:
                self.w_in = [_clamp(_sanitize(data["w_in"][i], W_IN_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP) for i in range(N_LIQUID * N_SENSORY)]
            if isinstance(data.get("w_rec"), list) and len(data["w_rec"]) == N_LIQUID * N_LIQUID:
                self.w_rec = [_clamp(_sanitize(data["w_rec"][i], W_REC_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP) for i in range(N_LIQUID * N_LIQUID)]
            if isinstance(data.get("w_out"), list) and len(data["w_out"]) == N_MOTOR * N_LIQUID:
                self.w_out = [_clamp(_sanitize(data["w_out"][i], W_OUT_INIT[i]), -WEIGHT_CLIP, WEIGHT_CLIP) for i in range(N_MOTOR * N_LIQUID)]
            if isinstance(data.get("s"), list) and len(data["s"]) == N_SENSORY:
                self.s = [_clamp(_sanitize(data["s"][i], 0.0), -1.0, 1.0) for i in range(N_SENSORY)]
            if isinstance(data.get("v"), list) and len(data["v"]) == N_LIQUID:
                self.v = [_clamp(_sanitize(data["v"][i], 0.0), -1.0, 1.0) for i in range(N_LIQUID)]
            if isinstance(data.get("u_m"), list) and len(data["u_m"]) == N_MOTOR:
                self.u_m = [_clamp(_sanitize(data["u_m"][i], 0.0), 0.0, 3.0) for i in range(N_MOTOR)]
            if isinstance(data.get("spikes"), list) and len(data["spikes"]) == N_MOTOR:
                self.spikes = [1.0 if float(data["spikes"][i]) >= 0.5 else 0.0 for i in range(N_MOTOR)]
            if isinstance(data.get("refractory_steps_left"), list) and len(data["refractory_steps_left"]) == N_MOTOR:
                self.refractory_steps_left = [max(0, min(5, int(data["refractory_steps_left"][i] or 0))) for i in range(N_MOTOR)]
            if "last_step_ts" in data:
                self.last_step_ts = float(data["last_step_ts"] or time.time())
            if "total_steps" in data:
                self.total_steps = max(0, int(data["total_steps"] or 0))
            if "oja_updates" in data:
                self.oja_updates = max(0, int(data["oja_updates"] or 0))
            if "last_sleep_note" in data:
                self.last_sleep_note = str(data["last_sleep_note"] or "")
            return True
        except Exception:
            return False
