import math
import random
from dataclasses import dataclass
import numpy as np
import chess


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _soft_bound(val: float, lo: float, hi: float) -> float:
    """Nen muot 2 bien bang tanh -> Xoa sach cot gai don diem tren bieu do 100 van."""
    if val < lo:
        span = max(0.05, lo * 0.32)
        return max(0.12, lo - span * math.tanh((lo - val) / span))
    if val > hi:
        span = max(0.35, hi * 0.16)
        return hi + span * math.tanh((val - hi) / span)
    return val


@dataclass
class BotPersona:
    name: str
    label_vi: str
    speed_factor: float       # Sinh lien tuc moi van (khong con 4 cum roi rac)
    temp_offset: float
    attack_bias: float
    solid_bias: float
    resign_threshold: float
    peak_move: float          # Dinh trung cuoc ngau nhien (10.5 .. 19.5)
    peak_width: float         # Do rong trung cuoc (11.0 .. 18.0)
    sigma_s2: float           # Do lech duoi nang System 2 (0.40 .. 0.62)
    tank_prob: float          # Xac suat ngam sau o buoc ngoat (0.16 .. 0.38)
    ar_momentum: float        # Tu tuong quan mem voi nuoc truoc (0.06 .. 0.16)
    fatigue_rate: float       # Do met moi nhe theo chieu dai van


_ARCHETYPES = (
    ("Aggressive", "Tấn công",    0.92, +0.05, +0.15, -0.06, 0.035),
    ("Solid",      "Chắc chắn",   1.08, -0.05, -0.04, +0.14, 0.050),
    ("Tactical",   "Chiến thuật", 1.00,  0.00, +0.12, +0.04, 0.040),
    ("Intuitive",  "Trực giác",   0.86, +0.06, +0.06, +0.02, 0.045),
)


@dataclass
class HumanDecision:
    move: chess.Move
    chosen_prob: float
    entropy: float
    think_secs: float
    pacing_label: str
    stime_label: str
    persona_name: str
    should_resign: bool = False
    can_accept_draw: bool = False
    is_book_bias: bool = False


class HumanLogicEngine:
    """
    Cognitive Move-Time & Pure Maia-3 Engine (v2):
    - Tham so nhan cach sinh lien tuc moi van (khong trung lap cum qua 50-100 tran)
    - Ngan sach thoi gian lien tuc + Sigmoid Time Pressure (bo cat cung 15s, ho tro +inc)
    - Tron 2 che do nhan thuc: System 1 (Ex-Gaussian nhanh) + System 2 (Mixed Lognormal duoi nang)
    - Day du ngu canh: Out-of-Book Pause, Opponent Surprise, Ponder Credit, Eval-Swing Shock, Soft-Bounding
    """
    def __init__(self, seed: int = None):
        self._rng = random.Random(seed)
        self.persona = self._sample_continuous_persona()
        self._prev_think_s = self._rng.uniform(0.8, 1.5)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False

    def _sample_continuous_persona(self, persona_name: str = None) -> BotPersona:
        if persona_name:
            found = [a for a in _ARCHETYPES if a[0].lower() == persona_name.lower()]
            arch = found[0] if found else self._rng.choice(_ARCHETYPES)
        else:
            arch = self._rng.choice(_ARCHETYPES)
        name, lbl, b_spd, b_tmp, b_atk, b_sol, b_res = arch
        spd = _soft_bound(b_spd * self._rng.lognormvariate(0.0, 0.16), 0.68, 1.48)
        return BotPersona(
            name=name,
            label_vi=lbl,
            speed_factor=spd,
            temp_offset=_clamp(b_tmp + self._rng.gauss(0.0, 0.035), -0.10, 0.12),
            attack_bias=_clamp(b_atk + self._rng.gauss(0.0, 0.03), -0.12, 0.22),
            solid_bias=_clamp(b_sol + self._rng.gauss(0.0, 0.03), -0.12, 0.22),
            resign_threshold=_clamp(b_res + self._rng.gauss(0.0, 0.008), 0.020, 0.065),
            peak_move=self._rng.uniform(10.5, 19.5),
            peak_width=self._rng.uniform(11.0, 18.0),
            sigma_s2=self._rng.uniform(0.40, 0.62),
            tank_prob=self._rng.uniform(0.16, 0.38),
            ar_momentum=self._rng.uniform(0.06, 0.16),
            fatigue_rate=self._rng.uniform(0.0005, 0.0040),
        )

    def reset_for_new_game(self, persona_name: str = None):
        self.persona = self._sample_continuous_persona(persona_name)
        self._prev_think_s = self._rng.uniform(0.75, 1.55)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False

    @staticmethod
    def _expected_score_from_ev(maia_ev_white: float | None, turn: chess.Color) -> float:
        if maia_ev_white is None:
            return 0.5
        ws = 1.0 / (1.0 + math.exp(-_clamp(float(maia_ev_white), -9.5, 9.5) / 2.6))
        return ws if turn == chess.WHITE else (1.0 - ws)

    @staticmethod
    def _softmax_np(arr: np.ndarray) -> np.ndarray:
        shifted = arr - float(np.max(arr))
        exps = np.exp(np.clip(shifted, -30.0, 0.0))
        z = float(np.sum(exps))
        return exps / (z if z > 1e-12 else 1.0)

    def _persona_logit_bias(self, board: chess.Board, move: chess.Move, my_score: float, book_ucis: set) -> float:
        p = self.persona
        bias = 0.0
        if move.uci() in book_ucis and board.fullmove_number <= 6:
            bias += 0.42
        if board.gives_check(move) or board.is_capture(move):
            bias += p.attack_bias
        if board.is_castling(move):
            bias += p.solid_bias
        mover = board.piece_at(move.from_square)
        victim = board.piece_at(move.to_square)
        if mover and victim and mover.piece_type == chess.QUEEN and victim.piece_type == chess.QUEEN:
            if my_score >= 0.65:
                bias += p.solid_bias
            elif board.fullmove_number <= 14:
                bias -= p.attack_bias * 0.8
        return _clamp(bias, -0.35, 0.50)

    def _compute_temperature(self, board: chess.Board, n_legal: int, secs_left: float, inc_secs: float = 0.0) -> float:
        eff_secs = secs_left + inc_secs * 5.0
        # Chuyen tiep Temperature muot khi can gio thay vi cat cung o 15s
        panic = 1.0 / (1.0 + math.exp((eff_secs - 14.0) / 4.5))
        if board.is_check() or n_legal <= 3:
            base_t = 0.42 + 0.30 * panic
        elif board.fullmove_number <= 8:
            base_t = 0.96 + 0.20 * panic
        else:
            base_t = 0.78 + 0.42 * panic
        return _clamp(base_t + self.persona.temp_offset, 0.35, 1.38)

    def _sample_exgauss(self, mean_s: float, sd_frac: float = 0.24, tail_frac: float = 0.28) -> float:
        """System 1: Phan phoi Ex-Gaussian (Gaussian + duoi mu nhe)."""
        g_mu = max(0.12, mean_s * (1.0 - tail_frac))
        g_sd = max(0.04, g_mu * sd_frac)
        tau = max(0.05, mean_s * tail_frac)
        return max(0.14, self._rng.gauss(g_mu, g_sd) + self._rng.expovariate(1.0 / tau))

    def _sample_lognorm(self, mean_s: float, sigma: float) -> float:
        """System 2: Phan phoi Lognormal duoi nang."""
        m = max(0.16, mean_s)
        mu = math.log(m) - 0.5 * (sigma ** 2)
        return self._rng.lognormvariate(mu, sigma)

    def _estimate_cognitive_pacing(
        self, board: chess.Board, chosen_move: chess.Move,
        entropy: float, top1_prob: float, secs_left: float,
        match_total_secs: float, inc_secs: float = 0.0,
        is_book_bias: bool = False, opp_move_prob: float | None = None,
        opp_think_s: float | None = None, score_swing: float = 0.0
    ) -> tuple[float, str, str]:
        p = self.persona
        mv_num = board.fullmove_number
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))

        # 1. Ngan sach thoi gian lien tuc + Sigmoid Time Pressure (bo cat cung 15s)
        s_left = max(0.5, float(secs_left))
        t_tot = max(30.0, float(match_total_secs))
        eff_secs = s_left + inc_secs * 6.0
        n_rem = max(7.0, min(38.0, (44.0 - mv_num) if n_occ > 10 else (5.5 + n_occ * 1.4)))
        budget = (s_left + n_rem * inc_secs) / n_rem

        # Sigmoid muot: ~0.96 o 45s -> ~0.70 o 25s -> ~0.50 o 18s -> ~0.25 o 9s -> ~0.12 o 2s
        pressure_mult = 0.10 + 0.90 / (1.0 + math.exp(-(eff_secs - 18.0) / 8.0))
        ratio_mult = _clamp((s_left / t_tot) ** 0.25, 0.45, 1.12)
        tc_scale = _clamp(budget / 4.2, 0.18, 2.40) * (0.45 + 0.55 * pressure_mult) * ratio_mult

        # 2. Phat hien ngu canh: Out-of-Book, Opponent Surprise, Ponder Credit, Eval-Swing
        is_surprise = bool(opp_move_prob is not None and opp_move_prob < 0.08 and mv_num >= 4)
        is_ponder_hit = bool(opp_move_prob is not None and opp_move_prob >= 0.42 and (opp_think_s is not None and opp_think_s >= 3.8))
        is_eval_shock = (score_swing >= 0.18 and mv_num >= 5)

        is_out_of_book = False
        if mv_num <= 6 and (is_book_bias or top1_prob >= 0.42):
            self._was_in_opening_flow = True
        elif self._was_in_opening_flow and (not self._did_out_of_book_pause) and 5 <= mv_num <= 13 and (not is_book_bias) and entropy >= 0.85:
            is_out_of_book = True
            self._did_out_of_book_pause = True
            self._was_in_opening_flow = False

        # Tempo mirroring rat nhe theo doi thu
        tempo_mult = 1.0
        if opp_think_s is not None:
            if opp_think_s < 1.2:
                tempo_mult = 0.90
            elif opp_think_s > 9.0 and not is_ponder_hit:
                tempo_mult = 1.07

        # 3. Xac dinh Che do Nhan thuc: System 1 (Nhanh) vs System 2 (Tinh toan sau)
        sys1_obvious = (
            n_legal == 1
            or (top1_prob >= 0.85 and entropy < 0.38 and not is_surprise)
            or (is_recap and top1_prob >= 0.68 and not is_surprise)
            or (mv_num <= 5 and is_book_bias and not is_surprise)
        )
        in_plan = (self._plan_chain_left > 0 and (not board.is_check()) and (not is_surprise) and (not is_eval_shock) and entropy < 1.25)

        if eff_secs < 7.0:
            # Siet nhip muot khi sat 0s (van khong dung clamp cung)
            mean_s = _clamp(0.18 + 0.045 * eff_secs, 0.18, 0.55) * (0.85 + 0.30 * p.speed_factor)
            raw_s = self._sample_exgauss(mean_s, sd_frac=0.22, tail_frac=0.24)
            tag = "Cạn giờ"
        elif sys1_obvious:
            base_s1 = (0.58 if is_book_bias else 0.66) * max(0.32, tc_scale ** 0.55) * p.speed_factor * tempo_mult
            if is_ponder_hit:
                base_s1 *= 0.78
            raw_s = self._sample_exgauss(base_s1, sd_frac=0.24, tail_frac=0.26)
            tag = "Bắt buộc" if n_legal == 1 else ("Sách" if is_book_bias else ("Ăn lại" if is_recap else "Phản xạ"))
        elif in_plan:
            self._plan_chain_left -= 1
            base_pl = 0.82 * max(0.38, tc_scale ** 0.65) * p.speed_factor * tempo_mult
            raw_s = self._sample_exgauss(base_pl, sd_frac=0.25, tail_frac=0.28)
            tag = "Theo kế hoạch"
        else:
            # System 2: Duong cong trung cuoc ngau nhien hoa tung van (khong dinh co dinh o nuoc 17)
            phase_curve = 0.72 + 1.18 * math.exp(-((mv_num - p.peak_move) ** 2) / (2.0 * (p.peak_width ** 2)))
            ent_mult = _clamp(0.50 + 0.72 * entropy, 0.52, 2.55)
            fatigue_mult = 1.0 + min(0.18, p.fatigue_rate * max(0, mv_num - 18))

            ctx_mult = 1.0
            tag = "Suy nghĩ"
            if is_surprise:
                ctx_mult *= self._rng.uniform(1.30, 1.80)
                tag = "Kiểm tra bẫy"
            elif is_eval_shock:
                ctx_mult *= self._rng.uniform(1.22, 1.55)
                tag = "Đánh giá lại"
            elif is_out_of_book:
                ctx_mult *= self._rng.uniform(1.28, 1.72)
                tag = "Lập kế hoạch"
            elif is_ponder_hit:
                ctx_mult *= self._rng.uniform(0.62, 0.80)
                tag = "Đã tính trước"

            if n_occ <= 7 and entropy < 0.65 and not is_surprise:
                ctx_mult *= 0.72

            mean_s2 = 1.45 * phase_curve * ent_mult * tc_scale * p.speed_factor * fatigue_mult * ctx_mult * tempo_mult
            raw_s = self._sample_lognorm(mean_s2, p.sigma_s2)

            # Long-Tank (5-8% tong so nuoc): Ngam sau o buoc ngoat roi bat chuoi plan_chain
            if entropy >= 1.20 and eff_secs >= 35.0 and (not is_ponder_hit) and self._rng.random() < p.tank_prob:
                raw_s *= self._rng.uniform(1.40, 2.25)
                self._plan_chain_left = self._rng.randint(1, 3)
                tag = "Nghĩ sâu"

        # 4. Tu tuong quan mem AR(1) + Soft-Bounding (khong bao gio tao vach gai histogram)
        lo_soft = 0.20 if eff_secs < 10.0 else (0.34 if t_tot <= 195.0 else 0.52)
        hi_soft = min(22.0, max(1.2, s_left * 0.14 + inc_secs * 0.8))
        blended = p.ar_momentum * self._prev_think_s + (1.0 - p.ar_momentum) * raw_s
        s = _soft_bound(blended, lo_soft, hi_soft)
        self._prev_think_s = s

        if tag == "Suy nghĩ":
            if s >= 4.5:
                tag = "Nghĩ sâu"
            elif entropy >= 1.15:
                tag = "Phân vân"
            elif s <= 0.95:
                tag = "Nhịp nhanh"
        return s, f"{tag} {s:.1f}s", f"{s:.1f}s"

    def choose_move(
        self, board: chess.Board, maia_logits: dict, maia_ev_white: float | None = None,
        elo: int = 2300, secs_left: float = 180.0, match_total_secs: float = 180.0,
        book_ucis: list = None, top_p: float = 0.90,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None
    ) -> HumanDecision | None:
        legal = list(board.legal_moves)
        if not legal:
            return None
        if len(legal) == 1:
            s, pl, st = self._estimate_cognitive_pacing(
                board, legal[0], 0.0, 1.0, secs_left, match_total_secs,
                inc_secs=inc_secs, opp_move_prob=opp_move_prob, opp_think_s=opp_think_s
            )
            return HumanDecision(legal[0], 1.0, 0.0, s, f"{self.persona.label_vi} • {pl}", st, self.persona.label_vi)

        if not maia_logits:
            return None

        my_score = self._expected_score_from_ev(maia_ev_white, board.turn)
        pos_key = f"{board.board_fen()}_{int(board.turn)}"
        score_swing = 0.0
        if pos_key != self._last_pos_key:
            score_swing = abs(my_score - self._prev_my_score)
            self._prev_my_score = my_score
            self._last_pos_key = pos_key
            if elo >= 1400 and board.fullmove_number >= 16 and my_score < self.persona.resign_threshold and not board.is_check():
                self._lost_streak += 1
            else:
                self._lost_streak = 0

        should_resign = (self._lost_streak >= 4)
        can_accept_draw = (board.fullmove_number >= 28 and 0.44 <= my_score <= 0.56 and board.halfmove_clock >= 12)

        book_set = set(book_ucis or [])
        moves_list, raw_vec, adj_vec = [], [], []
        for m in legal:
            u = m.uci()
            if u not in maia_logits:
                continue
            rl = float(maia_logits[u])
            al = rl + self._persona_logit_bias(board, m, my_score, book_set)
            if elo >= 1800 and secs_left >= 5.0 and board.gives_check(m):
                board.push(m)
                is_m1 = board.is_checkmate()
                board.pop()
                if is_m1:
                    al += 6.0
            moves_list.append(m)
            raw_vec.append(rl)
            adj_vec.append(al)

        if not moves_list:
            return None

        p_raw = self._softmax_np(np.asarray(raw_vec, dtype=np.float64))
        entropy = float(-np.sum(p_raw * np.log(np.clip(p_raw, 1e-9, 1.0))))
        top1_prob = float(np.max(p_raw))

        temp = self._compute_temperature(board, len(moves_list), secs_left, inc_secs=inc_secs)
        p_adj = self._softmax_np(np.asarray(adj_vec, dtype=np.float64) / temp)

        order = np.argsort(p_adj)[::-1]
        nuc_moves, nuc_weights = [], []
        cum = 0.0
        for idx in order:
            pr = float(p_adj[idx])
            if nuc_moves and pr < 0.014:
                break
            nuc_moves.append(moves_list[idx])
            nuc_weights.append(pr)
            cum += pr
            if cum >= top_p:
                break

        w_sum = sum(nuc_weights) or 1.0
        nuc_probs = [w / w_sum for w in nuc_weights]
        chosen_idx = self._rng.choices(range(len(nuc_moves)), weights=nuc_probs, k=1)[0]
        chosen_move = nuc_moves[chosen_idx]
        chosen_prob = float(p_raw[moves_list.index(chosen_move)])
        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 6)

        think_s, pacing_lbl, stime_lbl = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk,
            opp_move_prob=opp_move_prob, opp_think_s=opp_think_s, score_swing=score_swing
        )
        return HumanDecision(
            move=chosen_move,
            chosen_prob=chosen_prob,
            entropy=entropy,
            think_secs=think_s,
            pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
            stime_label=stime_lbl,
            persona_name=self.persona.label_vi,
            should_resign=should_resign,
            can_accept_draw=can_accept_draw,
            is_book_bias=is_bk,
        )
