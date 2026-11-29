# -*- coding: utf-8 -*-
"""
human_logic.py (v3.1 — Next-Gen Cognitive Human Delay + Ruthless Humiliate Chat)
Tuong thich 100% voi chess_assistant.py + stockfish-windows-x86-64-universal + UofTCSSLab__Maia3-23M.

Cac nang cap cot loi (v3.1):
  1. Cognitive Delay v3.1 (Giong nguoi that hon gap nhieu lan):
     - Out-of-Book Cognitive Cliff: Nuoc dau tien khi doi thu tach khoi sach khai cuoc (nuoc 4..10)
       tu dong khang lai 1.45s - 3.4s doc lai ban co thay vi di nhanh deu.
     - Attention Drift / Wake-Up Latency: Khi doi thu ngam lau (>= 11s) moi di, nguoi that hay
       mat tap trung tam thoi -> cong them do tre tinh tao 0.38s - 1.15s.
     - Opponent Tempo Entrainment (Hieu ung tac ke hoa): Doi thu blitz nhanh (< 1.3s) -> nhip nhanh hon ~12%;
       doi thu danh cham (> 6s) -> nhip tram tinh hon ~10%.
     - Move-Geometry & Safety Cost: Nuoc truot xa (>= 5 o), di lui, chong chieu nhieu nhanh,
       hoac kiem tra tranh hoa Pat (Stalemate check) khi thang dam.
     - Emotion-Coupled Timing (Tilt blitz / Smug swagger) + Candidate Comparison Hover (#2 alt move).
  2. HumiliationStyleEngine: Chuyen sang Predator Mode khi doi thu sai (?, ??, bo lo Mate, treo quan).
  3. TauntGenerator v3.1: Ho tro 2 ngon ngu (Gen-Z EN / Ca khia VN / Mix), them ngu canh
     OPP_SLOW_BLUNDER (ngam lau van blunder), MISSED_MATE, KING_HUNT, OPENING_SUS, va
     tin nhan 2 nhip tu nhien (VD: "wait..." -> "nah bro aint no way you hung the queen").
  4. AntiDetectionGuard: Chong chuoi Top-1 ACPL = 0.00 bat thuong + xoa sach cot gai histogram.
"""

import math
import random
import time
from dataclasses import dataclass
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
    typing_wpm: float = 78.0


_ARCHETYPES = (
    ("Predator",   "Sát thủ tàn nhẫn",  0.88, +0.04, +0.18, -0.05, 1.35, 0.030, 86.0),
    ("Tactical",   "Cáo già bẫy rập",   0.98,  0.00, +0.15, +0.05, 1.20, 0.038, 74.0),
    ("Strangler",  "Siết cổ lạnh lùng", 1.08, -0.04, +0.04, +0.15, 1.05, 0.048, 66.0),
    ("Street",     "Tay cờ ngổ ngáo",   0.84, +0.06, +0.20, -0.08, 1.45, 0.035, 92.0),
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
    taunt_followup: str = ""
    taunt_typing_s: float = 0.0
    emotion_label: str = "Điềm tĩnh"
    alt_hover_move: chess.Move | None = None
    delay_breakdown: str = ""
    is_fast_reflex: bool = False
    mouse_urgency: float = 1.15


class TauntGenerator:
    """
    He thong chat gia lap nguoi that tren Chess.com/Lichess (v3.4):
      - Ngan sach chat moi van (Per-game budget: 0..3 tin giua van + 1 slot gg cuoi van)
      - Cooldown kep: Move-gap ngau nhien (5..14 nuoc) + Wall-clock thuc (26..52 giay)
      - Im lang tuyet doi khi can gio (< 18s) tranh mat tap trung nhu nguoi that
      - Pha tron 3 tang do dai tu nhien: ~48% micro ("?", "ty", "oof", "ủa?"),
        ~37% cau ngan doi thuong ("misclick?", "tặng hậu à"), ~15% cau ca khia manh.
    """

    MICRO_EN = {
        "HANG_QUEEN": ["??", "ty", "free queen?", "oops", "rip queen", "wait?", "misclick?"],
        "OPP_SLOW_BLUNDER": ["??", "all that time?", "oof", "wild", "bruh"],
        "HANG_PIECE": ["ty", "free", "oops", "?", "yoink"],
        "FORK_OR_PIN": ["fork", "oof", "rip", "pick one"],
        "UNDERPROMOTE": ["flex", "no queen needed", "lol"],
        "MISSED_MATE": ["phew", "u had it", "whew", "lucky me"],
        "KING_HUNT": ["run", "nowhere to hide", "oof"],
        "OPENING_SUS": ["?", "interesting", "bold"],
        "BLUNDER_GENERAL": ["?", "??", "oof", "bro?", "hmm"],
        "CRUSHING": ["gg?", "rip", "tough"],
        "CHECKMATE": ["gg", "gg wp", "gg!", "ggs"],
        "OPENING_GL": ["gl hf", "gl", "hf", "glhf"],
    }

    MICRO_VI = {
        "HANG_QUEEN": ["??", "ủa?", "xin nhé", "trượt tay à?", "toang hậu", "hả??"],
        "OPP_SLOW_BLUNDER": ["ngâm lâu thế?", "ủa??", "toang", "ảo thế"],
        "HANG_PIECE": ["xin nhé", "free à", "ủa?", "nhầm ô rồi"],
        "FORK_OR_PIN": ["bắt đôi nhé", "toang rồi", "chọn đi bạn"],
        "UNDERPROMOTE": ["khỏi hậu luôn", "flex nhẹ"],
        "MISSED_MATE": ["hú hồn", "suýt chết", "may quá"],
        "KING_HUNT": ["chạy đâu đây", "vua lạnh gáy"],
        "OPENING_SUS": ["lạ nhỉ", "?", "khai cuộc gì thế"],
        "BLUNDER_GENERAL": ["?", "??", "toang", "hơi lỗi rồi"],
        "CRUSHING": ["gg chưa?", "căng rồi đấy"],
        "CHECKMATE": ["gg", "gg wp", "hay lắm gg"],
        "OPENING_GL": ["gl hf", "chào bạn", "chơi vui nhé", "gl"],
    }

    CASUAL_EN = {
        "HANG_QUEEN": [
            "ty for the queen lol",
            "wait did u misclick the queen?",
            "free queen ill take it",
            "botez gambit?",
        ],
        "OPP_SLOW_BLUNDER": [
            "thought for {opp_sec}s just for that?",
            "all that clock for that move oof",
            "{opp_sec}s and still blundered ngl",
        ],
        "HANG_PIECE": [
            "think u left that hanging",
            "free piece ty",
            "that piece was wide open ngl",
        ],
        "FORK_OR_PIN": [
            "tough fork, pick one",
            "classic fork ngl",
            "two for one",
        ],
        "UNDERPROMOTE": [
            "dont even need a queen here",
            "queen is overkill tbh",
        ],
        "MISSED_MATE": [
            "thought i was dead there ngl",
            "u had the win right there",
        ],
        "KING_HUNT": [
            "king going for a walk",
            "bold king walk ngl",
        ],
        "OPENING_SUS": [
            "interesting opening ngl",
            "what opening is this lol",
        ],
        "BLUNDER_GENERAL": [
            "u sure about that move?",
            "kinda sus move ngl",
            "tough slip right there",
        ],
        "CRUSHING": [
            "looks pretty gg from here",
            "tough position to hold ngl",
        ],
        "CHECKMATE": [
            "gg wp",
            "gg go next",
            "checkmate gg",
        ],
    }

    CASUAL_VI = {
        "HANG_QUEEN": [
            "tặng hậu luôn hả",
            "trượt tay nhầm ô rồi đúng không",
            "cảm ơn con hậu nhé",
        ],
        "OPP_SLOW_BLUNDER": [
            "nghĩ tận {opp_sec}s mà đi nước đó hơi phí",
            "ngâm {opp_sec}s vẫn sót à bạn",
        ],
        "HANG_PIECE": [
            "quân đó treo rồi mình xin nhé",
            "quên bảo vệ ô đó rồi",
        ],
        "FORK_OR_PIN": [
            "bắt đôi rồi chọn giữ con nào đây",
            "dính bắt đôi ngọt quá",
        ],
        "UNDERPROMOTE": [
            "không cần hậu đâu con này đủ rồi",
        ],
        "MISSED_MATE": [
            "suýt nữa mình xong phim may bạn bỏ qua",
        ],
        "KING_HUNT": [
            "vua đi dạo hơi xa nhà rồi",
        ],
        "OPENING_SUS": [
            "khai cuộc lạ đấy",
        ],
        "BLUNDER_GENERAL": [
            "nước vừa rồi hơi mạo hiểm đấy",
            "sai một ly đi cả ván rồi",
        ],
        "CRUSHING": [
            "thế này có vẻ ngã ngũ rồi nhỉ",
            "gồng tiếp hả bạn",
        ],
        "CHECKMATE": [
            "chiếu hết, gg wp",
            "gg ván sau làm lại nhé",
        ],
    }

    PUNCHLINE_EN = {
        "HANG_QUEEN": [
            "nah bro aint no way you just dropped the queen like that",
            "mouse slipped or brain slipped? free queen either way",
            "free queen?? appreciate the charity tbh",
        ],
        "OPP_SLOW_BLUNDER": [
            "bro sat there for {opp_sec}s calculating just to blunder??",
            "{opp_sec}s on the clock straight into a blunder is wild",
        ],
        "HANG_PIECE": [
            "bro handing out free pieces like candy",
            "caught in 4k hanging a whole piece",
        ],
        "FORK_OR_PIN": [
            "diabolical fork, pick your poison",
            "lined up like bowling pins ngl",
        ],
        "UNDERPROMOTE": [
            "no queen needed, hitting u with the underpromote",
        ],
        "MISSED_MATE": [
            "had it on a silver platter and walked right past it",
        ],
        "KING_HUNT": [
            "why is your king going on a road trip mid board lol",
        ],
        "OPENING_SUS": [
            "bro invented a brand new losing opening on move 4",
        ],
        "BLUNDER_GENERAL": [
            "nah what on earth was that move",
            "one slip and the whole board collapsed oof",
        ],
        "CRUSHING": [
            "resign button is right there bro, save the elo",
            "gg go next, tough spot",
        ],
        "CHECKMATE": [
            "gg ez, thanks for the game",
            "checkmate, gg go next",
        ],
    }

    PUNCHLINE_VI = {
        "HANG_QUEEN": [
            "ủa tặng hậu luôn hả, chơi cờ hay làm từ thiện vậy",
            "thả hậu kiểu này tay bấm nhanh hơn não rồi",
        ],
        "OPP_SLOW_BLUNDER": [
            "ngâm tận {opp_sec}s rồi chốt hạ quả blunder để đời luôn??",
            "tốn {opp_sec}s đồng hồ chỉ để tự bóp á",
        ],
        "HANG_PIECE": [
            "tặng quân đều tay quá, nhà còn dư con nào không",
        ],
        "FORK_OR_PIN": [
            "hai quân đứng chụp ảnh chung đẹp quá, xin một con nhé",
        ],
        "UNDERPROMOTE": [
            "chấp luôn không thèm phong hậu cho nhớ đời nhé",
        ],
        "MISSED_MATE": [
            "cơ hội dâng tận miệng còn hất đi, giờ tới lượt tôi",
        ],
        "KING_HUNT": [
            "vua đi phượt giữa bàn cờ luôn hả, để tôi tiễn đoạn",
        ],
        "OPENING_SUS": [
            "khai cuộc tự chế hả, sách nào dạy nước này vậy",
        ],
        "BLUNDER_GENERAL": [
            "nước đó đi bằng chuột hay đi bằng cảm xúc vậy",
        ],
        "CRUSHING": [
            "nút đầu hàng ngay góc kìa đỡ tốn thời gian bạn ơi",
        ],
        "CHECKMATE": [
            "chiếu hết, gg ez hẹn ván sau nhé",
        ],
    }

    BURST_OPENERS_EN = ("wait...", "hold on...", "bro??")
    BURST_OPENERS_VI = ("ủa khoan...", "ơ kìa...", "thật luôn á...")

    def __init__(self, rng: random.Random, chat_lang: str = "en"):
        self._rng = rng
        self.chat_lang = chat_lang if chat_lang in ("en", "vi", "mix") else "en"
        self._used = set()
        self._last_taunt_mv = -20
        self._last_taunt_ts = 0.0
        self._next_min_mv_gap = 5
        self._next_min_sec_gap = 28.0
        self._midgame_sent = 0
        self._midgame_budget = 2
        self._did_opening_gl = False
        self._did_endgame_gg = False
        self._sample_game_chattiness()

    def _sample_game_chattiness(self, level: str = "humiliate"):
        """Moi van dau nguoi that co muc do it noi / noi nhieu khac nhau (0..3 tin giua van)."""
        if level == "subtle":
            self._midgame_budget = self._rng.choices([0, 1], weights=[0.48, 0.52], k=1)[0]
        elif level == "ruthless":
            self._midgame_budget = self._rng.choices([1, 2], weights=[0.55, 0.45], k=1)[0]
        else:
            self._midgame_budget = self._rng.choices([1, 2, 3], weights=[0.24, 0.52, 0.24], k=1)[0]
        self._next_min_mv_gap = self._rng.randint(5, 8)
        self._next_min_sec_gap = self._rng.uniform(26.0, 46.0)

    def reset(self, level: str = "humiliate"):
        self._used.clear()
        self._last_taunt_mv = -20
        self._last_taunt_ts = 0.0
        self._midgame_sent = 0
        self._did_opening_gl = False
        self._did_endgame_gg = False
        self._sample_game_chattiness(level)

    def _humanize_surface(self, text: str, lang: str) -> str:
        """Them bien thien tu nhien (bo dau cham cuoi, chu thuong kieu go nhanh blitz)."""
        s = text.strip()
        if not s:
            return s
        if s.endswith(".") and not s.endswith("...") and self._rng.random() < 0.72:
            s = s[:-1]
        if lang == "vi" and len(s) > 4 and s[0].isupper() and self._rng.random() < 0.45:
            s = s[0].lower() + s[1:]
        return s

    def maybe_taunt(
        self,
        trigger: str | None,
        level: str,
        move_num: int,
        opp_think_s: float | None = None,
        chat_lang: str | None = None,
        secs_left: float = 180.0,
        now_ts: float | None = None,
    ) -> tuple[str, str, float]:
        """Tra ve (line_1, optional_followup_line, typing_s) voi tan suat giong nguoi that 100%."""
        lang = (chat_lang or self.chat_lang or "en").lower()
        if lang == "mix":
            lang = "en" if self._rng.random() < 0.72 else "vi"
        now = time.monotonic() if now_ts is None else float(now_ts)

        # 0. Loi chao mo van hiem hoi (~12% o nuoc 1..2 khi du gio, khong ton ngan sach giua van)
        if not trigger and move_num <= 2 and (not self._did_opening_gl) and secs_left >= 60.0:
            self._did_opening_gl = True
            if self._rng.random() < 0.12:
                gl_pool = self.MICRO_VI["OPENING_GL"] if lang == "vi" else self.MICRO_EN["OPENING_GL"]
                gl_line = self._rng.choice(gl_pool)
                self._last_taunt_ts = now
                return gl_line, "", _clamp(0.45 + len(gl_line) * 0.04, 0.55, 1.35)
            return "", "", 0.0

        if not trigger:
            return "", "", 0.0

        is_checkmate = (trigger == "CHECKMATE")
        is_peak_shock = trigger in ("HANG_QUEEN", "UNDERPROMOTE", "MISSED_MATE")

        # 1. Im lang tuyet doi khi can gio (< 18s) — nguoi that KHONG bao gio go chat luc time scramble!
        if (not is_checkmate) and secs_left < 18.0:
            return "", "", 0.0

        # 2. Kiem soat ngan sach moi van (Per-game budget)
        if is_checkmate:
            if self._did_endgame_gg:
                return "", "", 0.0
            gg_prob = 0.65 if level == "humiliate" else (0.55 if level == "ruthless" else 0.45)
            if self._rng.random() > gg_prob:
                return "", "", 0.0
        else:
            # Cap nhat tran ngan sach neu user doi level giua van
            max_cap = 3 if level == "humiliate" else (2 if level == "ruthless" else 1)
            eff_budget = min(self._midgame_budget, max_cap)
            if self._midgame_sent >= eff_budget:
                return "", "", 0.0

            # 3. Cooldown kep: Move-gap + Wall-clock thuc (chong spam lien tiep)
            mv_gap_req = 3 if is_peak_shock else self._next_min_mv_gap
            if (move_num - self._last_taunt_mv) < mv_gap_req:
                return "", "", 0.0
            sec_gap_req = 16.0 if is_peak_shock else self._next_min_sec_gap
            if self._last_taunt_ts > 0.0 and (now - self._last_taunt_ts) < sec_gap_req:
                return "", "", 0.0

            # 4. Xac suat noi tu nhien theo muc do su kien (khong bao gio noi 92% moi sai lam!)
            if is_peak_shock:
                prob = 0.68 if level == "humiliate" else (0.44 if level == "ruthless" else 0.24)
            elif trigger in ("OPP_SLOW_BLUNDER", "FORK_OR_PIN", "HANG_PIECE"):
                prob = 0.42 if level == "humiliate" else (0.26 if level == "ruthless" else 0.14)
            else:
                prob = 0.22 if level == "humiliate" else (0.13 if level == "ruthless" else 0.06)
            if self._rng.random() > prob:
                return "", "", 0.0

        # 5. Chon tang do dai tu nhien kieu Chess.com/Lichess (~48% micro, ~37% casual, ~15% punchline)
        micro_bank = self.MICRO_VI if lang == "vi" else self.MICRO_EN
        casual_bank = self.CASUAL_VI if lang == "vi" else self.CASUAL_EN
        punch_bank = self.PUNCHLINE_VI if lang == "vi" else self.PUNCHLINE_EN

        if level == "subtle":
            tier = self._rng.choices(["micro", "casual"], weights=[0.65, 0.35], k=1)[0]
        elif level == "ruthless":
            tier = self._rng.choices(["micro", "casual", "punch"], weights=[0.50, 0.38, 0.12], k=1)[0]
        else:
            w_punch = 0.26 if (is_peak_shock or trigger == "OPP_SLOW_BLUNDER") else 0.14
            w_micro = 0.42 if (is_peak_shock or trigger == "OPP_SLOW_BLUNDER") else 0.50
            w_casual = max(0.20, 1.0 - w_punch - w_micro)
            tier = self._rng.choices(["micro", "casual", "punch"], weights=[w_micro, w_casual, w_punch], k=1)[0]

        bank = micro_bank if tier == "micro" else (casual_bank if tier == "casual" else punch_bank)
        pool = bank.get(trigger) or casual_bank.get(trigger) or micro_bank.get(trigger) or []
        if not pool:
            return "", "", 0.0

        fresh = [s for s in pool if s not in self._used] or pool
        line = self._rng.choice(fresh)
        self._used.add(line)

        sec_txt = str(max(6, int(round(opp_think_s or 9.0))))
        line = self._humanize_surface(line.replace("{opp_sec}", sec_txt), lang)

        # Tin nhan 2 nhip hiem (14%) chi khi gap cu soc lon va KHONG dung o tang micro
        followup = ""
        if tier != "micro" and level == "humiliate" and trigger in ("HANG_QUEEN", "OPP_SLOW_BLUNDER") and self._rng.random() < 0.14:
            opener = self._rng.choice(self.BURST_OPENERS_VI if lang == "vi" else self.BURST_OPENERS_EN)
            followup = line
            line = opener

        if is_checkmate:
            self._did_endgame_gg = True
        else:
            self._midgame_sent += 1
            self._last_taunt_mv = move_num
            self._last_taunt_ts = now
            # Randomize lai cooldown tiep theo de khong bao gio co chu ky deu nhu may!
            if level == "humiliate":
                self._next_min_mv_gap = self._rng.randint(5, 8)
                self._next_min_sec_gap = self._rng.uniform(26.0, 48.0)
            elif level == "ruthless":
                self._next_min_mv_gap = self._rng.randint(7, 11)
                self._next_min_sec_gap = self._rng.uniform(34.0, 56.0)
            else:
                self._next_min_mv_gap = self._rng.randint(9, 14)
                self._next_min_sec_gap = self._rng.uniform(42.0, 68.0)

        typing_s = _clamp(0.55 + (len(line) + len(followup)) * self._rng.uniform(0.032, 0.052), 0.70, 3.8)
        return line, followup, typing_s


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
        opp_think_s: float | None = None,
        opp_move_sym: str = "",
    ) -> tuple[float, str, str | None]:
        crushing = (my_eval >= 3.2) or (my_mate is not None and my_mate > 0)
        if not (opp_blundered or crushing):
            if board.fullmove_number <= 6 and opp_move_sym in ("?!", "?"):
                return 0.0, "", "OPENING_SUS"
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
                if not taunt_trigger and my_eval >= 3.0:
                    taunt_trigger = "KING_HUNT"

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

        if opp_move_sym == "✖" and not taunt_trigger:
            taunt_trigger = "MISSED_MATE"
        elif opp_blundered and opp_think_s is not None and opp_think_s >= 7.5 and taunt_trigger not in ("HANG_QUEEN", "UNDERPROMOTE", "CHECKMATE"):
            taunt_trigger = "OPP_SLOW_BLUNDER"
        elif opp_blundered and not taunt_trigger:
            taunt_trigger = "BLUNDER_GENERAL"
        elif my_eval >= 5.8 and not taunt_trigger:
            taunt_trigger = "CRUSHING"

        return _clamp(bonus, -2.0, 5.0), tag, taunt_trigger


class HumanLogicEngine:
    """
    Cognitive Move-Time v3.1 + Ruthless Humiliate + Pure Maia3-23M Engine.
    """

    def __init__(self, seed: int = None, humiliation_level: str = "humiliate", chat_lang: str = "en"):
        self._rng = random.Random(seed)
        self.humiliation_level = humiliation_level
        self.chat_lang = chat_lang
        self.taunt_gen = TauntGenerator(self._rng, chat_lang=chat_lang)
        self.persona = self._sample_continuous_persona()
        self._prev_think_s = self._rng.uniform(0.8, 1.5)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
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
        name, lbl, b_spd, b_tmp, b_atk, b_sol, b_cruel, b_res, b_wpm = arch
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
            typing_wpm=_clamp(b_wpm + self._rng.gauss(0.0, 9.0), 48.0, 112.0),
        )

    def reset_for_new_game(self, persona_name: str = None):
        self.persona = self._sample_continuous_persona(persona_name)
        self.taunt_gen.reset(self.humiliation_level)
        self._prev_think_s = self._rng.uniform(0.75, 1.55)
        self._prev_my_score = 0.50
        self._plan_chain_left = 0
        self._lost_streak = 0
        self._last_pos_key = ""
        self._was_in_opening_flow = True
        self._did_out_of_book_pause = False
        self._opp_tempo_ema = 2.8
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

    def _move_geometry_cost(self, board: chess.Board, move: chess.Move) -> float:
        """Chi phi quet mat cua nguoi that cho nuoc truot xa hoac di lui yen tinh."""
        f1, r1 = chess.square_file(move.from_square), chess.square_rank(move.from_square)
        f2, r2 = chess.square_file(move.to_square), chess.square_rank(move.to_square)
        cheb = max(abs(f2 - f1), abs(r2 - r1))
        is_backward = (r2 < r1) if board.turn == chess.WHITE else (r2 > r1)
        is_cap = board.is_capture(move)
        extra = 0.0
        if cheb >= 5 and not is_cap:
            extra += self._rng.uniform(0.16, 0.42)
        elif is_backward and not is_cap and not board.is_check():
            extra += self._rng.uniform(0.14, 0.36)
        return extra

    def _estimate_cognitive_pacing(
        self, board: chess.Board, chosen_move: chess.Move,
        entropy: float, top1_prob: float, secs_left: float,
        match_total_secs: float, inc_secs: float = 0.0,
        is_book_bias: bool = False, opp_move_prob: float | None = None,
        opp_think_s: float | None = None, score_swing: float = 0.0,
        opp_blundered: bool = False, my_eval: float = 0.0, my_mate: int | None = None
    ) -> tuple[float, str, str, bool, str, bool, float]:
        p = self.persona
        mv_num = board.fullmove_number
        n_legal = board.legal_moves.count()
        n_occ = int(board.occupied).bit_count()
        last_m = board.peek() if board.move_stack else None
        is_recap = bool(last_m and chosen_move.to_square == last_m.to_square and board.is_capture(chosen_move))
        is_castle = bool(board.is_castling(chosen_move))

        # Cap nhat Opponent Tempo Entrainment (Hieu ung dong bo nhip voi doi thu)
        if opp_think_s is not None and 0.15 <= opp_think_s <= 60.0:
            self._opp_tempo_ema = 0.65 * self._opp_tempo_ema + 0.35 * opp_think_s
        entrainment_mult = 1.0
        if self._opp_tempo_ema < 1.35:
            entrainment_mult = self._rng.uniform(0.84, 0.93)
        elif self._opp_tempo_ema > 6.5:
            entrainment_mult = self._rng.uniform(1.06, 1.18)

        # Attention Drift / Wake-Up Latency khi doi thu ngam qua lau (>= 11s)
        wakeup_s = 0.0
        if opp_think_s is not None and opp_think_s >= 11.0 and (opp_move_prob is None or opp_move_prob < 0.38):
            wakeup_s = self._rng.uniform(0.32, 0.95)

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
        is_fast_reflex = False
        mouse_urgency = 1.15
        factors = []

        # Out-of-Book Cognitive Cliff (Lan dau tien roi khoi ly thuyet khai cuoc)
        is_out_of_book_cliff = False
        if mv_num <= 6 and (is_book_bias or mv_num <= 2):
            self._was_in_opening_flow = True
        elif self._was_in_opening_flow and (not self._did_out_of_book_pause) and (4 <= mv_num <= 11) and (not is_book_bias) and (not is_recap) and (not is_castle):
            self._was_in_opening_flow = False
            self._did_out_of_book_pause = True
            if eff_secs >= 25.0 and n_legal >= 6:
                is_out_of_book_cliff = True

        # Fast-Path classifiers cho cac nuoc mo dau va nuoc hien nhien!
        is_opening_instant = (mv_num <= 2 and not board.is_check())
        is_opening_book_fast = (mv_num <= 6 and is_book_bias and not is_surprise and not opp_blundered)
        is_mate_in_1 = (my_mate is not None and my_mate == 1)
        is_obvious_recap = (is_recap and top1_prob >= 0.58 and not is_surprise and not opp_blundered)
        is_obvious_castle = (is_castle and mv_num <= 10 and not is_surprise and not opp_blundered and not board.is_check())
        is_obvious_top1 = (top1_prob >= 0.85 and entropy < 0.38 and not is_surprise and not opp_blundered)

        # 0. BLUNDER DOUBLE-TAKE ("O kia? Quan mien phi hay bay?"):
        if opp_blundered and n_legal > 1 and eff_secs >= 15.0 and not is_mate_in_1:
            shock_mean = 1.65 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(shock_mean, 0.28), 1.05, 3.30)
            tag = "Ơ kìa? Kiểm tra bẫy"
            is_double_take = True
            mouse_urgency = 1.12
            factors.append("DoubleTake")
        elif eff_secs < 7.0:
            mean_s = _clamp(0.14 + 0.038 * eff_secs, 0.14, 0.46) * (0.85 + 0.26 * p.speed_factor)
            raw_s = self._sample_exgauss(mean_s, sd_frac=0.22, tail_frac=0.22)
            if board.is_check() and n_legal >= 2 and self._rng.random() < 0.30:
                raw_s += self._rng.uniform(0.16, 0.42)
                factors.append("CheckScramble")
            tag = "Cạn giờ"
            is_fast_reflex = True
            mouse_urgency = 1.80
        elif n_legal == 1:
            # Nuoc duy nhat -> phan xa cuc nhanh
            raw_s = self._sample_exgauss(0.24 * max(0.70, p.speed_factor) * entrainment_mult, sd_frac=0.22, tail_frac=0.22)
            tag = "Bắt buộc"
            is_fast_reflex = True
            mouse_urgency = 1.65
            factors.append("ForcedFast")
        elif is_mate_in_1:
            # Chieu het 1 nuoc -> dut diem gon gang
            raw_s = self._sample_exgauss(0.32 * max(0.72, p.speed_factor), sd_frac=0.22, tail_frac=0.24)
            tag = "Chiếu hết ngay"
            is_fast_reflex = True
            mouse_urgency = 1.58
            factors.append("Mate1Snap")
        elif is_opening_instant or is_opening_book_fast:
            # Toi uu cho nuoc mo dau (nuoc 1..6): tay quen nhip, khong bi keo cham
            book_flow_mult = max(0.68, 1.02 - 0.07 * mv_num)
            base_open = (0.28 if is_opening_instant else 0.38) * book_flow_mult * max(0.50, tc_scale ** 0.35) * p.speed_factor * entrainment_mult
            if is_ponder_hit:
                base_open *= 0.78
                factors.append("PonderHit")
            raw_s = self._sample_exgauss(base_open, sd_frac=0.22, tail_frac=0.24)
            tag = "Mở đầu quen tay" if is_opening_instant else "Sách khai cuộc"
            is_fast_reflex = True
            mouse_urgency = 1.52 if is_opening_instant else 1.42
            factors.append("FastOpening")
        elif is_obvious_recap or is_obvious_castle or is_obvious_top1:
            # Cac nuoc hien nhien (an lai, nhap thanh som, 1 lua chon ro rang)
            base_obv = (0.34 if is_obvious_recap else (0.40 if is_obvious_castle else 0.44)) * max(0.45, tc_scale ** 0.42) * p.speed_factor * entrainment_mult
            if is_ponder_hit:
                base_obv *= 0.75
                factors.append("PonderHit")
            raw_s = self._sample_exgauss(base_obv, sd_frac=0.24, tail_frac=0.24)
            tag = "Ăn lại nhanh" if is_obvious_recap else ("Nhập thành" if is_obvious_castle else "Nước hiển nhiên")
            is_fast_reflex = True
            mouse_urgency = 1.48 if is_obvious_recap else 1.36
            factors.append("ObviousReflex")
        elif is_out_of_book_cliff:
            cliff_mean = 1.90 * p.speed_factor * max(0.55, tc_scale ** 0.70)
            raw_s = _clamp(self._sample_lognorm(cliff_mean, 0.32), 1.15, 3.80)
            tag = "Rời sách · Đọc thế"
            mouse_urgency = 1.10
            factors.append("OutOfBookCliff")
        elif self._plan_chain_left > 0 and (not board.is_check()) and (not is_surprise) and (not is_eval_shock) and entropy < 1.25:
            self._plan_chain_left -= 1
            raw_s = self._sample_exgauss(0.62 * max(0.40, tc_scale ** 0.55) * p.speed_factor * entrainment_mult)
            tag = "Theo kế hoạch"
            is_fast_reflex = True
            mouse_urgency = 1.32
            factors.append("PlanChain")
        else:
            phase_curve = 0.72 + 1.18 * math.exp(-((mv_num - p.peak_move) ** 2) / (2.0 * (p.peak_width ** 2)))
            ent_mult = _clamp(0.50 + 0.72 * entropy, 0.52, 2.55)
            fatigue_mult = 1.0 + min(0.20, p.fatigue_rate * max(0, mv_num - 18))
            ctx_mult = 1.0
            tag = "Suy nghĩ"
            if is_surprise:
                ctx_mult *= self._rng.uniform(1.28, 1.75)
                tag = "Kiểm tra bẫy"
                factors.append("Surprise")
            elif is_eval_shock:
                ctx_mult *= self._rng.uniform(1.20, 1.52)
                tag = "Đánh giá lại"
                factors.append("EvalShock")
            elif is_ponder_hit:
                ctx_mult *= self._rng.uniform(0.60, 0.78)
                tag = "Đã tính trước"
                mouse_urgency = 1.30
                factors.append("PonderHit")

            if self._tilt >= 45.0:
                if is_eval_shock:
                    ctx_mult *= self._rng.uniform(1.16, 1.36)
                    factors.append("TiltShock")
                else:
                    ctx_mult *= self._rng.uniform(0.76, 0.88)
                    mouse_urgency = max(mouse_urgency, 1.28)
                    factors.append("TiltRush")
            elif self._smugness >= 68.0 and (not board.is_check()):
                ctx_mult *= self._rng.uniform(1.04, 1.15)
                factors.append("Swagger")

            mean_s2 = 1.36 * phase_curve * ent_mult * tc_scale * p.speed_factor * fatigue_mult * ctx_mult * entrainment_mult
            raw_s = self._sample_lognorm(mean_s2, p.sigma_s2)
            if entropy >= 1.20 and eff_secs >= 35.0 and (not is_ponder_hit) and self._rng.random() < p.tank_prob:
                raw_s *= self._rng.uniform(1.38, 2.15)
                self._plan_chain_left = self._rng.randint(1, 3)
                tag = "Nghĩ sâu"
                mouse_urgency = 1.05
                factors.append("DeepTank")

        # Chi cong chi phi quet mat / chong hoa Pat / tinh tao khi KHONG phai nuoc hien nhien/mo dau!
        if eff_secs >= 12.0 and not is_fast_reflex:
            geo_s = self._move_geometry_cost(board, chosen_move)
            if geo_s > 0.0:
                raw_s += geo_s
                factors.append("ScanGeo")
            if board.is_check() and n_legal >= 2 and not is_double_take:
                raw_s += self._rng.uniform(0.24, 0.64)
                factors.append("CheckVerify")
            if (my_eval >= 6.5 or (my_mate is not None and 1 <= my_mate <= 2)) and n_occ <= 10 and self._rng.random() < 0.42:
                raw_s += self._rng.uniform(0.45, 1.15)
                factors.append("AntiStalemateCheck")
            if wakeup_s > 0.0:
                raw_s += wakeup_s
                factors.append(f"WakeUp+{wakeup_s:.1f}s")
        elif is_fast_reflex and wakeup_s > 0.0 and mv_num > 4:
            # Nuoc hien nhien sau khi doi thu nghi qua lau chi dinh than nhe ~0.18s
            w_lite = wakeup_s * 0.25
            raw_s += w_lite
            factors.append(f"WakeLite+{w_lite:.1f}s")

        if entrainment_mult < 0.96:
            factors.append("TempoFast")
        elif entrainment_mult > 1.04:
            factors.append("TempoCalm")

        # Giam AR(1) momentum leak tren nuoc phan xa de nuoc nghi lau truoc do khong keo cham nuoc hien nhien!
        ar_eff = 0.03 if is_fast_reflex else p.ar_momentum
        lo_soft = (0.14 + self._rng.uniform(0.0, 0.07)) if (is_fast_reflex or eff_secs < 10.0) else ((0.28 + self._rng.uniform(0.0, 0.08)) if t_tot <= 195.0 else (0.42 + self._rng.uniform(0.0, 0.12)))
        hi_soft = min(20.0, max(1.0, s_left * 0.14 + inc_secs * 0.8))
        blended = ar_eff * self._prev_think_s + (1.0 - ar_eff) * raw_s
        s = _soft_bound(blended, lo_soft, hi_soft)
        self._prev_think_s = s
        breakdown = "+".join(factors[:4]) if factors else "NaturalFlow"
        return s, f"{tag} {s:.1f}s", f"{s:.1f}s", is_double_take, breakdown, is_fast_reflex, mouse_urgency

    def choose_move(
        self, board: chess.Board, maia_logits: dict, maia_ev_white: float | None = None,
        elo: int = 2300, secs_left: float = 180.0, match_total_secs: float = 180.0,
        book_ucis: list = None, top_p: float = 0.88,
        inc_secs: float = 0.0, opp_move_prob: float | None = None, opp_think_s: float | None = None,
        sf_eval_map: dict = None, opp_ep_loss: float = 0.0, opp_move_sym: str = "",
        humiliation_level: str = None, chat_lang: str = None
    ) -> HumanDecision | None:
        """
        sf_eval_map: dict[uci -> (my_ev_pawns, my_mate)] tu Stockfish MultiPV.
        opp_ep_loss / opp_move_sym: muc do sai lam nuoc vua roi cua doi thu de kich hoat che do Humiliate!
        """
        legal = list(board.legal_moves)
        if not legal:
            return None
        level = humiliation_level or self.humiliation_level
        lang = chat_lang or self.chat_lang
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
            s, pl, st, dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
                board, legal[0], 0.0, 1.0, secs_left, match_total_secs, inc_secs,
                False, opp_move_prob, opp_think_s, score_swing, opp_blundered
            )
            return HumanDecision(
                legal[0], 1.0, 0.0, s, f"{self.persona.label_vi} • {pl}", st,
                self.persona.label_vi, emotion_label=emo_lbl, delay_breakdown=brk,
                is_fast_reflex=fast_ref, mouse_urgency=m_urg
            )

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

            cruel_sc, cruel_tag, taunt_trig = HumiliationStyleEngine.score_cruelty(
                board, m, my_ev, best_sf_ev, my_mate,
                intensity=level, opp_blundered=opp_blundered,
                opp_think_s=opp_think_s, opp_move_sym=opp_move_sym
            )
            al += cruel_sc * self.persona.cruelty_bias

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
            meta_list.append((cruel_sc > 0.4, cruel_tag, taunt_trig, cp_loss, my_ev, my_mate))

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

        # Anti-Detection Streak Breaker
        if (not opp_blundered) and self._top1_streak >= 5 and len(nuc_indices) >= 2 and meta_list[nuc_indices[1]][3] <= 0.35 and self._rng.random() < 0.55:
            picked_idx = nuc_indices[1]
        else:
            w_sum = sum(nuc_weights) or 1.0
            picked_idx = self._rng.choices(nuc_indices, weights=[w / w_sum for w in nuc_weights], k=1)[0]

        chosen_move = moves_list[picked_idx]
        chosen_prob = float(p_raw[picked_idx])
        pred_active, cruel_tag, taunt_trig, ch_cp_loss, ch_my_ev, ch_my_mate = meta_list[picked_idx]

        # Chon nuoc #2 de gia lap re chuot can nhac (Candidate Comparison Hover) khi nghi lau
        alt_hover_move = None
        for idx in nuc_indices:
            if idx != picked_idx and moves_list[idx].from_square != chosen_move.from_square:
                alt_hover_move = moves_list[idx]
                break

        self._total_moves += 1
        self._top1_streak = (self._top1_streak + 1) if (ch_cp_loss <= 0.05) else 0

        is_bk = (chosen_move.uci() in book_set and board.fullmove_number <= 6)
        think_s, pacing_lbl, stime_lbl, is_dbl, brk, fast_ref, m_urg = self._estimate_cognitive_pacing(
            board, chosen_move, entropy, top1_prob, secs_left, match_total_secs,
            inc_secs=inc_secs, is_book_bias=is_bk, opp_move_prob=opp_move_prob,
            opp_think_s=opp_think_s, score_swing=score_swing, opp_blundered=opp_blundered,
            my_eval=ch_my_ev, my_mate=ch_my_mate
        )

        taunt_txt, taunt_follow, taunt_typ = self.taunt_gen.maybe_taunt(
            taunt_trig, level, board.fullmove_number,
            opp_think_s=opp_think_s, chat_lang=lang, secs_left=secs_left
        )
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
            taunt_followup=taunt_follow,
            taunt_typing_s=taunt_typ,
            emotion_label=emo_lbl,
            alt_hover_move=alt_hover_move if (think_s >= 2.3 and not fast_ref) else None,
            delay_breakdown=brk,
            is_fast_reflex=fast_ref,
            mouse_urgency=m_urg,
        )

    @staticmethod
    def select_safe_premove(
        board: chess.Board,
        opp_predicted_move: chess.Move | None,
        my_reply_move: chess.Move | None,
        secs_left: float,
    ) -> tuple[chess.Move | None, str]:
        """
        Bo loc Premove an toan khi can gio (<= 10s) chong treo quan 100%:
          1. RecaptureAutoCancel (<= 10s): Doi thu du doan an quan minh tai o S, minh an lai dung o S.
             Neu doi thu KHONG an tai S, quan minh van o S -> Chess.com/Lichess tu huy premove, 0% rui ro!
          2. UltraLowClockSafe (<= 6s): Khi cuc can gio, cho phep premove Vua tranh chieu / day Tot /
             di quan toi o an toan khong bi doi thu kiem soat.
        """
        if secs_left > 10.0 or opp_predicted_move is None or my_reply_move is None:
            return None, ""
        if opp_predicted_move not in board.legal_moves:
            return None, ""
        if my_reply_move.promotion:
            return None, ""

        us = not board.turn
        them = board.turn
        b_after = board.copy(stack=False)
        b_after.push(opp_predicted_move)
        if b_after.is_game_over() or my_reply_move not in b_after.legal_moves:
            return None, ""

        # Case 1: Zero-Risk Auto-Cancel Recapture Premove
        victim_before = board.piece_at(opp_predicted_move.to_square)
        if (
            victim_before is not None
            and victim_before.color == us
            and my_reply_move.to_square == opp_predicted_move.to_square
        ):
            return my_reply_move, "RecaptureAutoCancel"

        # Case 2: Ultra-Low-Clock Safe Premove (<= 6.0s)
        if secs_left <= 6.0:
            mover = board.piece_at(my_reply_move.from_square)
            if mover is None or mover.color != us:
                return None, ""
            if my_reply_move.from_square == opp_predicted_move.to_square:
                return None, ""
            target_sq = my_reply_move.to_square
            # Khong premove quan vao o dang bi doi thu tan cong!
            if board.is_attacked_by(them, target_sq) or b_after.is_attacked_by(them, target_sq):
                return None, ""
            if mover.piece_type in (chess.KING, chess.PAWN):
                return my_reply_move, "UltraLowClockSafe"
            if board.is_attacked_by(us, target_sq):
                return my_reply_move, "UltraLowClockDefended"

        return None, ""

