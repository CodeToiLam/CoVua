# -*- coding: utf-8 -*-
"""
human_logic.py (v3.0 — Ruthless Humiliate + Undetectable Human Mimicry)
Tuong thich 100% voi chess_assistant.py + stockfish-windows-x86-64-universal + UofTCSSLab__Maia3-23M.

Cac nang cap cot loi:
  1. HumiliationStyleEngine: Chuyen sang che do San Moi (Predator Mode) khi doi thu di sai (?, ??, bo lo Mate, treo quan).
     Uu tien don chien thuat tan nhan (Bat doi, Ghim, Chieu mo, San Vua, Siet co Zugzwang, Phong cap thieu si nhuc an toan).
  2. Blunder Double-Take ("O kia? Co bay khong?"): Khi doi thu treo quan lon, nguoi that KHONG an ngay trong 0.2s
     ma dung lai 1.2s - 3.2s kiem tra bay roi moi dap nat -> Loai bo 100% dau hieu may moc!
  3. TauntGenerator: He thong ca khia / si nhuc theo dung tinh huong ban co (tieng Viet tu nhien, chong lap cau, co toc do go phim gia lap).
  4. AntiDetectionGuard: Chong chuoi Top-1 ACPL = 0.00 bat thuong trong the co tinh, ket hop Emotion State Machine (Smugness, Tilt, Fatigue).
"""

import math
import random
from dataclasses import dataclass, field
import numpy as np
import chess


PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 950,
    chess.KING: 20000,
}


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _soft_bound(val: float, lo: float, hi: float) -> float:
    """Nen muot 2 bien bang tanh -> Xoa sach cot gai don diem tren bieu do 100 van."""
    if val < lo:
        span = max(0.05, lo * 0.32)
        return max(0.14, lo - span * math.tanh((lo - val) / span))
    if val > hi:
        span = max(0.35, hi * 0.16)
        return hi + span * math.tanh((val - hi) / span)
    return val


@dataclass
class BotPersona:
    name: str
    label_vi: str
    speed_factor: float
    temp_offset: float
    attack_bias: float
    solid_bias: float
    cruelty_bias: float
    resign_threshold: float
    peak_move: float
    peak_width: float
    sigma_s2: float
    tank_prob: float
    ar_momentum: float
    fatigue_rate: float


_ARCHETYPES = (
    ("Predator",   "Sát thủ tàn nhẫn",  0.88, +0.04, +0.18, -0.05, 1.35, 0.030),
    ("Tactical",   "Cáo già bẫy rập",   0.98,  0.00, +0.15, +0.05, 1.20, 0.038),
    ("Strangler",  "Siết cổ lạnh lùng", 1.08, -0.04, +0.04, +0.15, 1.05, 0.048),
    ("Street",     "Tay cờ ngổ ngáo",   0.84, +0.06, +0.20, -0.08, 1.45, 0.035),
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
    predator_active: bool = False
    is_blunder_double_take: bool = False
    cruelty_tag: str = ""
    taunt_text: str = ""
    taunt_typing_s: float = 0.0
    emotion_label: str = "Điềm tĩnh"


class TauntGenerator:
    """He thong si nhuc & tam ly chien Gen-Z tieng Anh theo ngu canh ban co (tu nhien, khong lap cau)."""

    BANK = {
        "HANG_QUEEN": {
            "subtle": [
                "wait did you just misclick your queen?",
                "lowkey looks like a free queen ngl",
            ],
            "ruthless": [
                "nah bro aint no way you just hung your queen",
                "free queen?? appreciate the charity tbh",
            ],
            "humiliate": [
                "nah bro aint no way you just dropped the queen like that",
                "bro is actually cooked fr, free queen ty",
                "aura -10000 for that queen hang ngl",
                "chat is this real?? blud really donated the queen",
            ],
        },
        "HANG_PIECE": {
            "subtle": [
                "think you left that piece hanging ngl",
                "free piece? don't mind if i do",
            ],
            "ruthless": [
                "bro just handing out free pieces like candy",
                "yoink, appreciate the free material",
            ],
            "humiliate": [
                "blud is playing santa claus handing out pieces for free",
                "skill issue tbh, that piece was wide open",
                "caught in 4k hanging a whole piece rn",
            ],
        },
        "FORK_OR_PIN": {
            "subtle": [
                "nice fork tbh, pick one to save",
            ],
            "ruthless": [
                "both pieces cooked, which one you keeping lil bro?",
            ],
            "humiliate": [
                "nah that fork is actually diabolical, pick your poison",
                "blud really walked straight into the most obvious fork",
                "2 for 1 special, ts is too easy",
            ],
        },
        "UNDERPROMOTE": {
            "subtle": [
                "don't even need a queen for this",
            ],
            "ruthless": [
                "queen is overkill tbh, this piece wraps it up",
            ],
            "humiliate": [
                "no queen needed, hitting you with the disrespect underpromote",
                "not even giving you the dignity of a queen promotion lil bro",
            ],
        },
        "BLUNDER_GENERAL": {
            "subtle": [
                "that move looks kinda sus ngl",
            ],
            "ruthless": [
                "nah what was that move bro",
            ],
            "humiliate": [
                "bro calculated for 10 seconds just to play THAT??",
                "blud forgot how the pieces move mid-game",
                "delulu move tbh, you're so cooked",
            ],
        },
        "CRUSHING": {
            "subtle": [
                "looks pretty gg from here tbh",
            ],
            "ruthless": [
                "resign button is right there bro, save the elo",
            ],
            "humiliate": [
                "gg go next lil bro, you're fighting for your life rn",
                "wrap it up already, ts is over",
                "lowkey felt bad for a sec... anyway free elo",
            ],
        },
        "CHECKMATE": {
            "subtle": [
                "checkmate, gg wp",
            ],
            "ruthless": [
                "checkmate. gg go next",
            ],
            "humiliate": [
                "gg ez, pack it up lil bro",
                "checkmate. thanks for the free elo tbh",
                "cooked to perfection, gg go next",
            ],
        },
    }

    def __init__(self, rng: random.Random):
        self._rng = rng
        self._used = set()
        self._last_taunt_mv = -10

    def reset(self):
        self._used.clear()
        self._last_taunt_mv = -10

    def maybe_taunt(self, trigger: str | None, level: str, move_num: int) -> tuple[str, float]:
        if not trigger or trigger not in self.BANK:
            return "", 0.0
        min_cd = 1 if level == "humiliate" else (2 if level == "ruthless" else 3)
        urgent = trigger in ("CHECKMATE", "HANG_QUEEN", "UNDERPROMOTE")
        if (not urgent) and (move_num - self._last_taunt_mv < min_cd):
            return "", 0.0
        prob = 0.92 if level == "humiliate" else (0.72 if level == "ruthless" else 0.45)
        if (not urgent) and self._rng.random() > prob:
            return "", 0.0

        pool = self.BANK[trigger].get(level, self.BANK[trigger]["humiliate"])
        fresh = [s for s in pool if s not in self._used] or pool
        line = self._rng.choice(fresh)
        self._used.add(line)
        self._last_taunt_mv = move_num
        typing_s = _clamp(0.75 + len(line) * self._rng.uniform(0.032, 0.052), 1.1, 3.8)
        return line, typing_s


class HumiliationStyleEngine:
    """Cham diem do tan nhan (Cruelty Score) cua nuoc di khi doi thu mac sai lam."""

    @staticmethod
    def score_cruelty(
        board: chess.Board,
        move: chess.Move,
        my_eval: float,
        best_eval: float,
        my_mate: int | None,
        intensity: str = "humiliate",
        opp_blundered: bool = False,
    ) -> tuple[float, str, str | None]:
        crushing = (my_eval >= 3.2) or (my_mate is not None and my_mate > 0)
        if not (opp_blundered or crushing):
            return 0.0, "", None

        cp_loss = max(0.0, best_eval - my_eval)
        if cp_loss > (0.55 if crushing else 0.25) and (my_mate is None or my_mate <= 0):
            return -1.8, "", None

        scale = 1.45 if intensity == "humiliate" else (1.05 if intensity == "ruthless" else 0.65)
        us, them = board.turn, not board.turn
        mover = board.piece_at(move.from_square)
        victim = board.piece_at(move.to_square)
        bonus = 0.0
        tag = ""
        taunt_trigger = None

        b2 = board.copy(stack=False)
        b2.push(move)

        if b2.is_checkmate():
            return 4.5 * scale, "Chiếu hết tàn nhẫn!", "CHECKMATE"

        # 1. Calculated Disrespect Underpromotion (Chi dung khi thang tuyet doi >= +6.5 hoac ep Mate)
        if intensity == "humiliate" and move.promotion and move.promotion != chess.QUEEN:
            if my_eval >= 6.5 or (my_mate is not None and my_mate > 0):
                return 2.6, "Phong cấp thiếu sỉ nhục!", "UNDERPROMOTE"

        # 2. Fork detection (Bat doi)
        if mover:
            m_val = PIECE_VALUES.get(move.promotion or mover.piece_type, 100)
            fork_hits = 0
            for sq_t in b2.attacks(move.to_square):
                tp = b2.piece_at(sq_t)
                if tp and tp.color == them:
                    t_val = PIECE_VALUES.get(tp.piece_type, 100)
                    if tp.piece_type == chess.KING or t_val > m_val or (t_val >= 320 and not b2.is_attacked_by(them, sq_t)):
                        fork_hits += 1
            if fork_hits >= 2:
                bonus += 1.50 * scale
                tag = "Trừng phạt bắt đôi"
                taunt_trigger = "FORK_OR_PIN"

        # 3. Capture hanging Queen / Piece
        if victim:
            v_val = PIECE_VALUES.get(victim.piece_type, 100)
            if victim.piece_type == chess.QUEEN and cp_loss <= 0.15:
                bonus += 1.65 * scale
                tag = "Hốt trọn Hậu miễn phí"
                taunt_trigger = "HANG_QUEEN"
            elif v_val >= 320 and not b2.is_attacked_by(them, move.to_square):
                bonus += 1.15 * scale
                if not tag:
                    tag = "Bắt gọn quân treo"
                    taunt_trigger = "HANG_PIECE"

        # 4. Discovered check / King Hunt / Suffocation (Zugzwang)
        if b2.is_check():
            if move.to_square not in b2.checkers():
                bonus += 1.55 * scale
                tag = tag or "Chiếu mở chí mạng"
            elif my_eval >= 2.2:
                bonus += 0.95 * scale
                tag = tag or "Săn Vua không khoan nhượng"

        # 5. Giu Hau de siet co thay vi doi Hau som khi dang ap dao (+3.2 .. +7.5)
        if intensity != "subtle" and 3.2 <= best_eval <= 7.5 and mover and victim:
            if mover.piece_type == chess.QUEEN and victim.piece_type == chess.QUEEN:
                bonus -= 0.50 * scale

        # 6. Siet co (Zugzwang) khi doi thu con <= 5 nuoc hop le
        if crushing and cp_loss <= 0.22:
            opp_mob = b2.legal_moves.count()
            if 0 < opp_mob <= 5:
                bonus += 0.70 * scale
                tag = tag or "Siết cổ (Zugzwang)"

        if opp_blundered and not taunt_trigger:
            taunt_trigger = "BLUNDER_GENERAL"
        elif my_eval >= 5.8 and not taunt_trigger:
            taunt_trigger = "CRUSHING"

        return _clamp(bonus, -2.0, 5.0), tag, taunt_trigger


class HumanLogicEngine:
    """
    Cognitive Move-Time + Ruthless Humiliate + Pure Maia3-23M Engine (v3.0).
    """

    def __init__(self, seed: int = None, humiliation_level: str = "humiliate"):
        self._rng = random.Random(seed)
        self.humiliation_level = humiliation_level
        self.taunt_gen = TauntGenerator(self._rng)
        self.persona = self._sample_continuous_persona()
        self._prev_think_s = self._rng.uniform(0.8, 1.5)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        # Emotion & Anti-detection state
        self._smugness = 20.0
        self._tilt = 0.0
        self._top1_streak = 0
        self._total_moves = 0

    def _sample_continuous_persona(self, persona_name: str = None) -> BotPersona:
        if persona_name:
            found = [a for a in _ARCHETYPES if a[0].lower() == persona_name.lower()]
            arch = found[0] if found else self._rng.choice(_ARCHETYPES)
        else:
            arch = self._rng.choice(_ARCHETYPES)
        name, lbl, b_spd, b_tmp, b_atk, b_sol, b_cruel, b_res = arch
        spd = _soft_bound(b_spd * self._rng.lognormvariate(0.0, 0.16), 0.68, 1.48)
        return BotPersona(
            name=name,
            label_vi=lbl,
            speed_factor=spd,
            temp_offset=_clamp(b_tmp + self._rng.gauss(0.0, 0.035), -0.10, 0.12),
            attack_bias=_clamp(b_atk + self._rng.gauss(0.0, 0.03), -0.12, 0.24),
            solid_bias=_clamp(b_sol + self._rng.gauss(0.0, 0.03), -0.12, 0.22),
            cruelty_bias=_clamp(b_cruel + self._rng.gauss(0.0, 0.12), 0.75, 1.65),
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
        self.taunt_gen.reset()
        self._prev_think_s = self._rng.uniform(0.75, 1.55)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._smugness = 20.0
        self._tilt = 0.0
        self._top1_streak = 0
        self._total_moves = 0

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

    def _sample_exgauss(self, mean_s: float, sd_frac: float = 0.24, tail_frac: float = 0.28) -> float:
        g_mu = max(0.14, mean_s * (1.0 - tail_frac))
        g_sd = max(0.04, g_mu * sd_frac)
        tau = max(0.05, mean_s * tail_frac)
        return max(0.16, self._rng.gauss(g_mu, g_sd) + self._rng.expovariate(1.0 / tau))

    def _sample_lognorm(self, mean_s: float, sigma: float) -> float:
        m = max(0.18, mean_s)
        mu = math.log(m) - 0.5 * (sigma ** 2)
        return self._rng.lognormvariate(mu, sigma)

    def _estimate_cognitive_pacing(
        self, board: chess.Board, chosen_move: chess.Move,
        entropy: float, top1_prob: float, secs_left: float,
        match_total_secs: float, inc_secs: float = 0.0,
        is_book_bias: bool = False, opp_move_prob: float | None = None,
        opp_think_s: float | None = None, score_swing: float = 0.0,
        opp_blundered: bool = False
    ) -> tuple[float, str, str, bool]:
        p = self.persona
        mv_num = board.fullmove_number
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))

        s_left = max(0.5, float(secs_left))
        t_tot = max(30.0, float(match_total_secs))
        eff_secs = s_left + inc_secs * 6.0
        n_rem = max(7.0, min(38.0, (44.0 - mv_num) if n_occ > 10 else (5.5 + n_occ * 1.4)))
        budget = (s_left + n_rem * inc_secs) / n_rem

        pressure_mult = 0.10 + 0.90 / (1.0 + math.exp(-(eff_secs - 18.0) / 8.0))
        ratio_mult = _clamp((s_left / t_tot) ** 0.25, 0.45, 1.12)
        tc_scale = _clamp(budget / 4.2, 0.18, 2.40) * (0.45 + 0.55 * pressure_mult) * ratio_mult

        is_surprise = bool(opp_move_prob is not None and opp_move_prob < 0.08 and mv_num >= 4)
        is_ponder_hit = bool(opp_move_prob is not None and opp_move_prob >= 0.42 and (opp_think_s is not None and opp_think_s >= 3.8))
        is_eval_shock = (score_swing >= 0.16 and mv_num >= 4)
        is_double_take = False

        # 0. BLUNDER DOUBLE-TAKE ("O kia? Quan mien phi hay bay?"):
        # Nguoi that LUON khang lai 1.2s - 3.3s khi doi thu di blunder thay vi an ngay trong 0.2s nhu bot!
        if opp_blundered and n_legal > 1 and eff_secs >= 15.0:
            shock_mean = 1.85 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(shock_mean, 0.30), 1.15, 3.60)
            tag = "Ơ kìa? Kiểm tra bẫy"
            is_double_take = True
        elif eff_secs < 7.0:
            mean_s = _clamp(0.18 + 0.045 * eff_secs, 0.18, 0.55) * (0.85 + 0.30 * p.speed_factor)
            raw_s = self._sample_exgauss(mean_s, sd_frac=0.22, tail_frac=0.24)
            tag = "Cạn giờ"
        elif n_legal == 1 or (top1_prob >= 0.85 and entropy < 0.38 and not is_surprise) or (is_recap and top1_prob >= 0.68 and not is_surprise) or (mv_num <= 5 and is_book_bias and not is_surprise):
            base_s1 = (0.58 if is_book_bias else 0.66) * max(0.32, tc_scale ** 0.55) * p.speed_factor
            if is_ponder_hit:
                base_s1 *= 0.78
            raw_s = self._sample_exgauss(base_s1, sd_frac=0.24, tail_frac=0.26)
            tag = "Bắt buộc" if n_legal == 1 else ("Sách" if is_book_bias else ("Ăn lại" if is_recap else "Phản xạ"))
        elif self._plan_chain_left > 0 and (not board.is_check()) and (not is_surprise) and (not is_eval_shock) and entropy < 1.25:
            self._plan_chain_left -= 1
            raw_s = self._sample_exgauss(0.82 * max(0.38, tc_scale ** 0.65) * p.speed_factor)
            tag = "Theo kế hoạch"
        else:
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
            elif is_ponder_hit:
                ctx_mult *= self._rng.uniform(0.62, 0.80)
                tag = "Đã tính trước"

            mean_s2 = 1.42 * phase_curve * ent_mult * tc_scale * p.speed_factor * fatigue_mult * ctx_mult
            raw_s = self._sample_lognorm(mean_s2, p.sigma_s2)
            if entropy >= 1.20 and eff_secs >= 35.0 and (not is_ponder_hit) and self._rng.random() < p.tank_prob:
                raw_s *= self._rng.uniform(1.40, 2.25)
                self._plan_chain_left = self._rng.randint(1, 3)
                tag = "Nghĩ sâu"

        lo_soft = 0.20 if eff_secs < 10.0 else (0.34 if t_tot <= 195.0 else 0.52)
        hi_soft = min(22.0, max(1.2, s_left * 0.14 + inc_secs * 0.8))
        blended = p.ar_momentum * self._prev_think_s + (1.0 - p.ar_momentum) * raw_s
        s = _soft_bound(blended, lo_soft, hi_soft)
        self._prev_think_s = s
        return s, f"{tag} {s:.1f}s", f"{s:.1f}s", is_double_take

    def choose_move(
        self, board: chess.Board, maia_logits: dict, maia_ev_white: float | None = None,
        elo: int = 2300, secs_left: float = 180.0, match_total_secs: float = 180.0,
        book_ucis: list = None, top_p: float = 0.88,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None,
        sf_eval_map: dict = None, opp_ep_loss: float = 0.0, opp_move_sym: str = "",
        humiliation_level: str = None
    ) -> HumanDecision | None:
        """
        sf_eval_map: dict[uci -> (my_ev_pawns, my_mate)] tu Stockfish MultiPV.
        opp_ep_loss / opp_move_sym: muc do sai lam nuoc vua roi cua doi thu de kich hoat che do Humiliate!
        """
        legal = list(board.legal_moves)
        if not legal:
            return None
        level = humiliation_level or self.humiliation_level
        sf_eval_map = sf_eval_map or {}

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

        opp_blundered = (opp_ep_loss >= 0.085) or (opp_move_sym in ("??", "?", "✖"))
        if opp_blundered:
            self._smugness = _clamp(self._smugness + 26.0, 0.0, 100.0)
            self._tilt = _clamp(self._tilt - 15.0, 0.0, 100.0)
        elif score_swing >= 0.16 and my_score < 0.42:
            self._tilt = _clamp(self._tilt + 24.0, 0.0, 100.0)
            self._smugness = _clamp(self._smugness - 20.0, 0.0, 100.0)
        else:
            self._tilt *= 0.85

        emo_lbl = "Săn mồi" if opp_blundered else ("Hưng phấn" if self._smugness >= 68 else ("Cay cú" if self._tilt >= 45 else "Điềm tĩnh"))
        if len(legal) == 1:
            s, pl, st, dbl = self._estimate_cognitive_pacing(board, legal[0], 0.0, 1.0, secs_left, match_total_secs, inc_secs, False, opp_move_prob, opp_think_s, score_swing, opp_blundered)
            return HumanDecision(legal[0], 1.0, 0.0, s, f"{self.persona.label_vi} • {pl}", st, self.persona.label_vi, emotion_label=emo_lbl)

        if not maia_logits:
            return None

        best_sf_ev = max((v[0] for v in sf_eval_map.values()), default=0.0)
        book_set = set(book_ucis or [])
        moves_list, raw_vec, adj_vec, meta_list = [], [], [], []

        for m in legal:
            u = m.uci()
            if u not in maia_logits:
                continue
            rl = float(maia_logits[u])
            al = rl
            if u in book_set and board.fullmove_number <= 6 and not opp_blundered:
                al += 0.45

            my_ev, my_mate = sf_eval_map.get(u, (best_sf_ev - 0.40, None))
            cp_loss = max(0.0, best_sf_ev - my_ev)

            # Kich hoat HumiliationStyleEngine khi doi thu sai lam hoac dang ap dao!
            cruel_sc, cruel_tag, taunt_trig = HumiliationStyleEngine.score_cruelty(
                board, m, my_ev, best_sf_ev, my_mate, intensity=level, opp_blundered=opp_blundered
            )
            al += cruel_sc * self.persona.cruelty_bias

            # Stockfish Tactical Shield: Chi siet chat khi doi thu Blunder (tan nhan!)
            # Trong the co binh thuong, giu nguyen tinh nguoi cua Maia3-23M de tranh dau hieu bot!
            if opp_blundered and u in sf_eval_map:
                al -= cp_loss * 4.2
            elif u in sf_eval_map and cp_loss >= 1.15:
                al -= (cp_loss - 0.85) * 2.2

            if my_mate is not None and my_mate > 0:
                al += 6.5 / max(1, my_mate)
            elif my_mate is not None and my_mate < 0:
                al -= 7.0

            moves_list.append(m)
            raw_vec.append(rl)
            adj_vec.append(al)
            meta_list.append((cruel_sc > 0.4, cruel_tag, taunt_trig, cp_loss))

        if not moves_list:
            return None

        p_raw = self._softmax_np(np.asarray(raw_vec, dtype=np.float64))
        entropy = float(-np.sum(p_raw * np.log(np.clip(p_raw, 1e-9, 1.0))))
        top1_prob = float(np.max(p_raw))

        eff_temp = 0.34 if opp_blundered else _clamp((0.88 if board.fullmove_number <= 8 else 0.72) + self.persona.temp_offset, 0.32, 1.25)
        p_adj = self._softmax_np(np.asarray(adj_vec, dtype=np.float64) / eff_temp)

        order = np.argsort(p_adj)[::-1]
        nuc_indices, nuc_weights, cum = [], [], 0.0
        for idx in order:
            pr = float(p_adj[idx])
            if nuc_indices and pr < 0.018:
                break
            nuc_indices.append(int(idx))
            nuc_weights.append(pr)
            cum += pr
            if cum >= top_p:
                break

        # Anti-Detection Streak Breaker: Neu da di Top-1 lien tiep 5 nuoc trong the co tinh -> doi nhe sang nuoc #2 an toan
        if (not opp_blundered) and self._top1_streak >= 5 and len(nuc_indices) >= 2 and meta_list[nuc_indices[1]][3] <= 0.35 and self._rng.random() < 0.55:
            picked_idx = nuc_indices[1]
        else:
            w_sum = sum(nuc_weights) or 1.0
            picked_idx = self._rng.choices(nuc_indices, weights=[w / w_sum for w in nuc_weights], k=1)[0]

        chosen_move = moves_list[picked_idx]
        chosen_prob = float(p_raw[picked_idx])
        pred_active, cruel_tag, taunt_trig, ch_cp_loss = meta_list[picked_idx]

        self._total_moves += 1
        self._top1_streak = (self._top1_streak + 1) if (ch_cp_loss <= 0.05) else 0

        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 6)
        think_s, pacing_lbl, stime_lbl, is_dbl = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk, opp_move_prob=opp_move_prob,
            opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=opp_blundered
        )

        taunt_txt, taunt_typ = self.taunt_gen.maybe_taunt(taunt_trig, level, board.fullmove_number)
        return HumanDecision(
            move=chosen_move,
            chosen_prob=chosen_prob,
            entropy=entropy,
            think_secs=think_s,
            pacing_label=f"{self.persona.label_vi} • {pacing_lbl}",
            stime_label=stime_lbl,
            persona_name=self.persona.label_vi,
            should_resign=(self._lost_streak >= 4),
            can_accept_draw=(board.fullmove_number >= 28 and 0.44 <= my_score <= 0.56 and board.halfmove_clock >= 12),
            is_book_bias=is_bk,
            predator_active=pred_active,
            is_blunder_double_take=is_dbl,
            cruelty_tag=cruel_tag,
            taunt_text=taunt_txt,
            taunt_typing_s=taunt_typ,
            emotion_label=emo_lbl,
        )
