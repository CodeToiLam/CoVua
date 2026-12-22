# -*- coding: utf-8 -*-
"""
shiro_facets_plan.py — Pure stdlib module for Kurogane Shiro:
  1. Short-Horizon Plan (Greedy 1-Line Rollout, strictly <= 3 plies, NO branching tree)
     + Continuity guardrails: SNAP (keep plan), DISRUPTED (+0.9..1.4s replan pause),
       OPPORTUNITY_OVERRIDE (drop plan immediately to grab blundered piece/win).
  2. 4 Dynamic Facets (TRICKSTER | COLD_PRODIGY | YANDERE_BERSERK | SLEEPY_DEREDERE)
     + Hysteresis Lock (hold >= 4 Shiro moves, except emergency YANDERE_BERSERK Spike).
  3. Streamer If-Line translator (0 LLM tokens, piece names only, explicit "If..." framing).
  4. COLD_PRODIGY emoji/cute-symbol stripper & Hikaru/Levy quiet-move streamer one-liners.

Zero external dependencies (works with or without python-chess / numpy).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import hashlib
import random
import re
from typing import Any, Callable, Optional

MAX_PLAN_PLY = 3
FACET_HYSTERESIS_MOVES = 4
PLAN_DISRUPTED_PAUSE_MIN_S = 0.9
PLAN_DISRUPTED_PAUSE_MAX_S = 1.4
OPPORTUNITY_BLUNDER_EVAL_JUMP = 1.8
PLAN_SAFE_EVAL_TOL = 0.8
LATE_NIGHT_START_HOUR = 23
LATE_NIGHT_END_HOUR = 4
SINGLE_TURN_TOKEN_CEILING = 220

FACET_TRICKSTER = "TRICKSTER"
FACET_COLD_PRODIGY = "COLD_PRODIGY"
FACET_YANDERE_BERSERK = "YANDERE_BERSERK"
FACET_SLEEPY_DEREDERE = "SLEEPY_DEREDERE"

ALL_FACETS = (
    FACET_TRICKSTER,
    FACET_COLD_PRODIGY,
    FACET_YANDERE_BERSERK,
    FACET_SLEEPY_DEREDERE,
)

_PIECE_NAME_EN = {
    "p": "Pawn",
    "n": "Knight",
    "b": "Bishop",
    "r": "Rook",
    "q": "Queen",
    "k": "King",
}

_PIECE_VALUES = {
    "p": 1.0,
    "n": 3.2,
    "b": 3.3,
    "r": 5.0,
    "q": 9.5,
    "k": 100.0,
}

# Strip all unicode emoji / dingbats / hearts / stars / Korean crying / tildes for COLD_PRODIGY
_COLD_STRIP_RE = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\U00002600-\U000027BF"
    "\U00002300-\U000023FF"
    "\U00002B00-\U00002BFF"
    "\U0000FE0F"
    "\U0000200D"
    "~♡♥☆★♪♫♬ㅠㅠㅜㅜ"
    "]+",
    flags=re.UNICODE,
)

_RAW_UCI_RE = re.compile(r"\b[a-h][1-8][a-h][1-8][qrbn]?\b", flags=re.IGNORECASE)

FACET_QUIET_STREAMER_EN: dict[str, list[str]] = {
    FACET_TRICKSTER: [
        "Developing with tempo, setting up a juicy little trap~",
        "Looks innocent, right? Wait till you miss the tactic~ ☆",
        "Quiet move, maximum hope chess bait. Your turn!",
    ],
    FACET_COLD_PRODIGY: [
        "Improving the piece. Zero weaknesses, keeping the tempo.",
        "Simple move. If you rush, you are dead lost.",
        "Clean positional squeeze. Your move.",
    ],
    FACET_YANDERE_BERSERK: [
        "Every piece stares at your king now~ nowhere to hide ♡",
        "Forget safety, I am sacking whatever opens the file~",
        "Tick-tock. One slip and it is takes, takes, check, game over.",
    ],
    FACET_SLEEPY_DEREDERE: [
        "Yawn... just pushing a piece on autopilot, still winning~",
        "Too late for deep math, simple tempo move for me~",
        "Sleepy brain says solid square... let me nap soon.",
    ],
}

FACET_OFFLINE_EN: dict[str, dict[str, list[str]]] = {
    FACET_TRICKSTER: {
        "gambit_offer": [
            "Take the juicer, senpai~ totally not poisoned prep ♡",
            "Free pawn? Go ahead, bite the hope chess bait~ ☆",
        ],
        "sweet_trap": [
            "Caught you! Everyone plays that move straight into the trap~ ☆",
            "Boom, textbook hope chess! My eval bar is dancing~",
        ],
        "opportunity": [
            "Ooh, a hanging piece! Dropping my old plan—yoink, free juicer~ ☆",
            "Wait, did you just hang that? New plan: takes, takes, win!",
        ],
        "disrupted": [
            "Huh, sneaky detour! Gimme a sec to cook a fresh trap~",
            "Okay, plot twist off my line—recalculating the mischief now~",
        ],
        "snap": [
            "Right on script~ snapping my plan move in!",
            "Exactly what I wanted. Keeping the tempo rolling~ ☆",
        ],
        "generic": [
            "Ooh, juicy position~ setting a sneaky trap for you ☆",
            "Watch this tempo move, senpai~ ♡",
        ],
    },
    FACET_COLD_PRODIGY: {
        "gambit_offer": [
            "Sacrificing a pawn for initiative. Precision only.",
            "Compensation is clear. Take it if you want to defend.",
        ],
        "sweet_trap": [
            "Natural human move, completely refuted. Checking the punishment line.",
            "You walked straight into the tactical trap. Eval just spiked.",
        ],
        "opportunity": [
            "Hanging material. Dropping the previous plan and taking the win.",
            "Blunder spotted. Takes, takes, game over.",
        ],
        "disrupted": [
            "Unexpected move. Pausing to recalculate from scratch.",
            "Off my plan. Re-evaluating the position cleanly.",
        ],
        "snap": [
            "Predicted reply. Continuing the plan with tempo.",
            "On script. Executing the follow-up immediately.",
        ],
        "generic": [
            "Calculated cleanly. Keeping pressure on the weak squares.",
            "No fluff, just solid tempo.",
        ],
    },
    FACET_YANDERE_BERSERK: {
        "gambit_offer": [
            "Sacking everything for your king~ take it, I dare you ♡",
            "Material is boring—your king is the only juicer I want~",
        ],
        "sweet_trap": [
            "Yes, fall right in~ now it is takes, takes, check, goodnight ♡",
            "You stepped into the slaughter line. No escapes left~",
        ],
        "opportunity": [
            "You left that hanging right in front of me? Old plan gone—shredding now ♡",
            "Oh, thank you for the gift! Full king hunt engaged~",
        ],
        "disrupted": [
            "Trying to run from my line? Fine—I will hunt your king a nastier way~",
            "Cute detour. Doesn't save your king, just delays the checkmate ♡",
        ],
        "snap": [
            "Hook, line, and sinker~ straight down the mating net!",
            "Exactly where I wanted you. No mercy now~",
        ],
        "generic": [
            "No more playing nice—every piece aims at your king ♡",
            "All-in attack mode. Try to survive the next three moves~",
        ],
    },
    FACET_SLEEPY_DEREDERE: {
        "gambit_offer": [
            "Yawn... here, take a pawn, maybe it opens something~",
            "Sleepy gambit time. Too tired to play boring lines~",
        ],
        "sweet_trap": [
            "Whoa, wait—you walked into a free trap while I'm half asleep~",
            "Nice, even sleepy Shiro spotted that blunder...",
        ],
        "opportunity": [
            "Yawn... oh, free juicer? Dropping my plan and snatching it~",
            "Can't sleep past a hanging piece. Thanks!",
        ],
        "disrupted": [
            "Huh? You moved somewhere weird... lemme blink and re-read...",
            "Wait, my sleepy brain lost the script. Checking again...",
        ],
        "snap": [
            "Just as expected... fast autopilot move done~",
            "Mm, on my line. Clicking fast so I can rest~",
        ],
        "generic": [
            "Yawn... simple move, still fine. Wake me up in the endgame~",
            "Running on sleepy autopilot right now...",
        ],
    },
}


def compute_daily_mood_seed(date_str: str = "") -> float:
    """Deterministic daily seed in [0.0, 1.0) so Shiro has subtle day-to-day mood shifts."""
    key = (date_str or datetime.now().strftime("%Y-%m-%d")).strip()
    digest = hashlib.sha256(f"shiro-daily:{key}".encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") / float(2**32)


def sanitize_facet_text(text: str, facet: str) -> str:
    """
    Hard output filter for COLD_PRODIGY:
    Strips 100% of emojis and cute characters (~, heart, star, cryinghangul) and collapses spaces.
    Other facets pass through trimmed.
    """
    s = str(text or "")
    if str(facet or "").upper() != FACET_COLD_PRODIGY:
        return s.strip()
    cleaned = _COLD_STRIP_RE.sub("", s)
    # Remove any lingering trailing whitespace before punctuation or double spaces
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    cleaned = re.sub(r"\s+([,.!?;:])", r"\1", cleaned)
    return cleaned.strip()


def _facet_modifiers(facet: str, moves_held: int, locked: bool) -> dict[str, Any]:
    if facet == FACET_YANDERE_BERSERK:
        return {
            "sac_bias_mult": 1.65,
            "king_hunt_bias_mult": 1.55,
            "tempo_mult": 0.86,
            "allow_easy_draw": False,
            "is_cold_no_emoji": False,
            "badge_label": f"YANDERE_BERSERK {moves_held}/{FACET_HYSTERESIS_MOVES}" if locked else "YANDERE_BERSERK",
        }
    if facet == FACET_COLD_PRODIGY:
        return {
            "sac_bias_mult": 0.65,
            "king_hunt_bias_mult": 0.90,
            "tempo_mult": 1.08,
            "allow_easy_draw": False,
            "is_cold_no_emoji": True,
            "badge_label": f"COLD_PRODIGY {moves_held}/{FACET_HYSTERESIS_MOVES}" if locked else "COLD_PRODIGY",
        }
    if facet == FACET_SLEEPY_DEREDERE:
        return {
            "sac_bias_mult": 0.78,
            "king_hunt_bias_mult": 0.80,
            "tempo_mult": 0.74,
            "allow_easy_draw": True,
            "is_cold_no_emoji": False,
            "badge_label": f"SLEEPY_DEREDERE {moves_held}/{FACET_HYSTERESIS_MOVES}" if locked else "SLEEPY_DEREDERE",
        }
    return {
        "sac_bias_mult": 1.20,
        "king_hunt_bias_mult": 1.15,
        "tempo_mult": 0.95,
        "allow_easy_draw": False,
        "is_cold_no_emoji": False,
        "badge_label": f"TRICKSTER {moves_held}/{FACET_HYSTERESIS_MOVES}" if locked else "TRICKSTER",
    }


def is_late_night_hour(hour: int) -> bool:
    h = int(hour) % 24
    return h >= LATE_NIGHT_START_HOUR or h < LATE_NIGHT_END_HOUR


class FacetController:
    """
    Hysteresis-locked controller for Shiro's 4 Dynamic Facets.
    Lock holds a newly entered facet for minimum `FACET_HYSTERESIS_MOVES` (4) Shiro moves.
    Emergency `yandere_spike=True` ALWAYS bypasses the lock immediately into YANDERE_BERSERK.
    """

    def __init__(self, initial_facet: str = FACET_TRICKSTER, min_hold_moves: int = FACET_HYSTERESIS_MOVES):
        init = initial_facet if initial_facet in ALL_FACETS else FACET_TRICKSTER
        self.current_facet: str = init
        self.min_hold_moves: int = max(1, int(min_hold_moves))
        self.moves_held: int = 0

    def _select_candidate(
        self,
        *,
        dopamine: float,
        cortisol: float,
        adrenaline: float,
        yandere_spike: bool,
        yandere_refractory: bool,
        hour: int,
        plan_status: str,
        is_endgame: bool,
        eval_abs: float,
        daily_seed: float,
    ) -> str:
        if yandere_spike:
            return FACET_YANDERE_BERSERK
        if is_late_night_hour(hour) or yandere_refractory:
            return FACET_SLEEPY_DEREDERE
        if (
            str(plan_status or "").upper() == "DISRUPTED"
            or (is_endgame and float(eval_abs) <= 2.2)
            or float(cortisol) >= 0.60
        ):
            return FACET_COLD_PRODIGY
        # Mild daily mood nudge only when borderline
        if daily_seed >= 0.86 and float(dopamine) < 0.55 and float(adrenaline) < 0.55:
            return FACET_COLD_PRODIGY
        if daily_seed <= 0.12 and float(adrenaline) < 0.45 and int(hour) % 24 >= 21:
            return FACET_SLEEPY_DEREDERE
        return FACET_TRICKSTER

    def update(
        self,
        *,
        dopamine: float = 0.5,
        cortisol: float = 0.2,
        adrenaline: float = 0.3,
        yandere_spike: bool = False,
        yandere_refractory: bool = False,
        hour: Optional[int] = None,
        plan_status: str = "NONE",
        is_endgame: bool = False,
        eval_abs: float = 0.0,
        daily_seed: Optional[float] = None,
    ) -> dict[str, Any]:
        h = datetime.now().hour if hour is None else int(hour) % 24
        seed = compute_daily_mood_seed() if daily_seed is None else float(daily_seed)

        desired = self._select_candidate(
            dopamine=dopamine,
            cortisol=cortisol,
            adrenaline=adrenaline,
            yandere_spike=bool(yandere_spike),
            yandere_refractory=bool(yandere_refractory),
            hour=h,
            plan_status=plan_status,
            is_endgame=bool(is_endgame),
            eval_abs=float(eval_abs),
            daily_seed=seed,
        )

        bypassed_lock = False
        switched = False
        if bool(yandere_spike) and self.current_facet != FACET_YANDERE_BERSERK:
            # Emergency Spike bypasses Hysteresis Lock immediately
            self.current_facet = FACET_YANDERE_BERSERK
            self.moves_held = 1
            bypassed_lock = True
            switched = True
        elif desired != self.current_facet and self.moves_held >= self.min_hold_moves:
            self.current_facet = desired
            self.moves_held = 1
            switched = True
        else:
            self.moves_held += 1

        locked = self.moves_held < self.min_hold_moves
        mods = _facet_modifiers(self.current_facet, min(self.moves_held, self.min_hold_moves), locked)
        return {
            "facet": self.current_facet,
            "desired_facet": desired,
            "moves_held": self.moves_held,
            "min_hold_moves": self.min_hold_moves,
            "locked": locked,
            "switched": switched,
            "bypassed_lock": bypassed_lock,
            "daily_seed": round(seed, 4),
            **mods,
        }

    def snapshot(self) -> dict[str, Any]:
        locked = self.moves_held < self.min_hold_moves
        mods = _facet_modifiers(self.current_facet, min(max(1, self.moves_held), self.min_hold_moves), locked)
        return {
            "facet": self.current_facet,
            "moves_held": self.moves_held,
            "min_hold_moves": self.min_hold_moves,
            "locked": locked,
            **mods,
        }


@dataclass
class PlanStep:
    ply: int
    side: str  # "bot" | "opp"
    uci: str
    san: str
    piece: str
    is_capture: bool = False
    is_check: bool = False
    is_castle: bool = False


@dataclass
class ActivePlan:
    steps: list[PlanStep] = field(default_factory=list)
    expected_opp_uci: str = ""
    followup_bot_uci: str = ""
    target_eval: float = 0.0
    move_history_uci: list[str] = field(default_factory=list)
    created_ply: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "steps": [s.__dict__.copy() for s in self.steps],
            "expected_opp_uci": self.expected_opp_uci,
            "followup_bot_uci": self.followup_bot_uci,
            "target_eval": round(float(self.target_eval), 2),
            "move_history_uci": list(self.move_history_uci),
            "created_ply": self.created_ply,
        }


def _heuristic_pick_reply(board: Any) -> Optional[Any]:
    """Tiny greedy 1-ply picker (0.1ms CPU, NO branching tree) when no external picker is passed."""
    try:
        legal = list(board.legal_moves)
    except Exception:
        return None
    if not legal:
        return None

    best_mv = legal[0]
    best_sc = -1e9
    for mv in legal:
        sc = 0.0
        try:
            pc = board.piece_at(mv.from_square)
            cap = board.piece_at(mv.to_square)
            if cap is not None:
                sc += _PIECE_VALUES.get(cap.symbol().lower(), 1.0) * 1.1
            elif board.is_en_passant(mv):
                sc += 1.0
            if board.gives_check(mv):
                sc += 1.4
            if board.is_castling(mv):
                sc += 1.1
            if pc is not None:
                sym = pc.symbol().lower()
                if sym in ("n", "b"):
                    sc += 0.35
                # Prefer central squares
                to_sq = mv.to_square
                f_idx = to_sq & 7
                r_idx = to_sq >> 3
                if 2 <= f_idx <= 5 and 2 <= r_idx <= 5:
                    sc += 0.25
        except Exception:
            pass
        if sc > best_sc:
            best_sc = sc
            best_mv = mv
    return best_mv


def build_greedy_short_plan(
    board: Any,
    first_move: Any,
    max_ply: int = MAX_PLAN_PLY,
    current_eval: float = 0.0,
    reply_picker: Optional[Callable[[Any, str], Any]] = None,
    move_history_uci: Optional[list[str]] = None,
) -> ActivePlan:
    """
    Greedy 1-Line Rollout strictly capped at MAX_PLAN_PLY (3 plies: bot -> opp -> bot).
    NEVER performs a branching tree search (CPU safe).
    """
    capped_ply = max(1, min(MAX_PLAN_PLY, int(max_ply)))
    if board is None or first_move is None:
        return ActivePlan(target_eval=float(current_eval), move_history_uci=list(move_history_uci or []))

    hist = list(move_history_uci) if move_history_uci is not None else [
        m.uci() for m in getattr(board, "move_stack", [])
    ]
    steps: list[PlanStep] = []
    b_sim = board.copy(stack=False)

    cur_mv = first_move
    for i in range(capped_ply):
        if cur_mv is None or cur_mv not in b_sim.legal_moves:
            break
        side = "bot" if i % 2 == 0 else "opp"
        pc = b_sim.piece_at(cur_mv.from_square)
        piece_name = _PIECE_NAME_EN.get(pc.symbol().lower(), "Piece") if pc is not None else "Piece"
        is_cap = bool(b_sim.is_capture(cur_mv))
        is_castle = bool(b_sim.is_castling(cur_mv))
        try:
            san = b_sim.san(cur_mv)
        except Exception:
            san = cur_mv.uci()
        uci = cur_mv.uci()
        b_sim.push(cur_mv)
        is_chk = bool(b_sim.is_check())
        steps.append(
            PlanStep(
                ply=i + 1,
                side=side,
                uci=uci,
                san=san,
                piece=piece_name,
                is_capture=is_cap,
                is_check=is_chk,
                is_castle=is_castle,
            )
        )
        if b_sim.is_game_over() or i + 1 >= capped_ply:
            break
        next_side = "bot" if (i + 1) % 2 == 0 else "opp"
        if callable(reply_picker):
            cur_mv = reply_picker(b_sim, next_side)
        else:
            cur_mv = _heuristic_pick_reply(b_sim)

    expected_opp = steps[1].uci if len(steps) >= 2 else ""
    followup_bot = steps[2].uci if len(steps) >= 3 else ""
    return ActivePlan(
        steps=steps,
        expected_opp_uci=expected_opp,
        followup_bot_uci=followup_bot,
        target_eval=float(current_eval),
        move_history_uci=hist,
        created_ply=len(hist),
    )


def evaluate_plan_continuity(
    plan: Optional[ActivePlan],
    *,
    opp_move_uci: str,
    is_followup_legal: bool,
    followup_eval: float,
    opp_eval_jump: float = 0.0,
    opp_hung_major: bool = False,
    rng: Optional[random.Random] = None,
) -> dict[str, Any]:
    """
    Next-turn continuity check for Short-Horizon Plan:
      1. OPPORTUNITY_OVERRIDE: opponent blundered/hung a major piece or huge eval jump (>= 1.8)
         outside our plan -> cancel old plan immediately and grab the juicer (no replan pause).
      2. DISRUPTED: opponent deviated from expected reply OR follow-up unsafe/illegal
         -> cancel plan and pause +0.9s..1.4s to recalculate.
      3. SNAP: opponent walked right into our plan AND follow-up is Stockfish-safe -> keep plan & move fast!
    """
    if plan is None or not plan.steps:
        return {
            "status": "NONE",
            "keep_plan": False,
            "extra_pause_s": 0.0,
            "tempo_mult": 1.0,
            "reason": "no_active_plan",
        }

    # Priority 1: Opportunity Override ALWAYS wins over clinging to an old plan
    if opp_hung_major or float(opp_eval_jump) >= OPPORTUNITY_BLUNDER_EVAL_JUMP:
        return {
            "status": "OPPORTUNITY_OVERRIDE",
            "keep_plan": False,
            "extra_pause_s": 0.0,
            "tempo_mult": 0.78,
            "reason": "hanging_major_or_huge_blunder",
        }

    opp_uci = str(opp_move_uci or "").strip().lower()
    exp_uci = str(plan.expected_opp_uci or "").strip().lower()
    safe_floor = float(plan.target_eval) - PLAN_SAFE_EVAL_TOL
    if not exp_uci or opp_uci != exp_uci or not is_followup_legal or float(followup_eval) < safe_floor:
        r = rng.random() if rng is not None else random.random()
        pause_s = round(
            PLAN_DISRUPTED_PAUSE_MIN_S + r * (PLAN_DISRUPTED_PAUSE_MAX_S - PLAN_DISRUPTED_PAUSE_MIN_S),
            3,
        )
        return {
            "status": "DISRUPTED",
            "keep_plan": False,
            "extra_pause_s": pause_s,
            "tempo_mult": 1.0,
            "reason": "unexpected_reply" if opp_uci != exp_uci else "followup_unsafe_or_illegal",
        }

    return {
        "status": "SNAP",
        "keep_plan": True,
        "extra_pause_s": 0.0,
        "tempo_mult": 0.68,
        "reason": "expected_reply_safe",
    }


def _describe_step_no_uci(step: PlanStep) -> str:
    if step.is_castle:
        base = "castles kingside" if step.san in ("O-O", "0-0") else "castles queenside"
    elif step.is_capture:
        base = f"{step.piece} takes"
    else:
        base = f"{step.piece} moves"
    if step.is_check:
        base += ", check"
    return base


def translate_if_line_en(first_move_fact: str, plan: Optional[ActivePlan]) -> str:
    """
    0-token Streamer If-Line translator:
      - Current move uses human piece phrasing (no raw UCI coords).
      - Future plies (2..3) are ALWAYS wrapped as hypothetical "If-Plan: if ...".
    """
    clean_fact = _RAW_UCI_RE.sub("", str(first_move_fact or "")).strip()
    if plan is None or not plan.steps:
        return clean_fact

    first = plan.steps[0]
    head = f"Move: {_describe_step_no_uci(first)}."
    if len(plan.steps) == 1:
        return _RAW_UCI_RE.sub("", head).strip()

    opp = plan.steps[1]
    opp_clause = f"if opponent {_describe_step_no_uci(opp)}"
    if len(plan.steps) >= 3:
        bot2 = plan.steps[2]
        out = f"{head} If-Plan: {opp_clause}, then {_describe_step_no_uci(bot2)}."
    else:
        out = f"{head} If-Plan: {opp_clause}."
    return _RAW_UCI_RE.sub("", out).strip()


def pick_facet_quiet_line_en(facet: str, rng: Optional[random.Random] = None) -> str:
    f = facet if facet in FACET_QUIET_STREAMER_EN else FACET_TRICKSTER
    arr = FACET_QUIET_STREAMER_EN[f]
    idx = int((rng.random() if rng is not None else random.random()) * len(arr)) % len(arr)
    return sanitize_facet_text(arr[idx], f)


def pick_facet_offline_en(facet: str, bucket: str, rng: Optional[random.Random] = None) -> str:
    f = facet if facet in FACET_OFFLINE_EN else FACET_TRICKSTER
    f_bank = FACET_OFFLINE_EN[f]
    arr = f_bank.get(bucket) or f_bank["generic"]
    idx = int((rng.random() if rng is not None else random.random()) * len(arr)) % len(arr)
    return sanitize_facet_text(arr[idx], f)


def get_facet_prompt_style_en(facet: str) -> str:
    if facet == FACET_COLD_PRODIGY:
        return "COLD_PRODIGY: crisp Hikaru cadence, NO emoji, NO ~, NO cute symbols."
    if facet == FACET_YANDERE_BERSERK:
        return "YANDERE_BERSERK: max king-hunt, sweetly dangerous, spicy sacrifice vibe."
    if facet == FACET_SLEEPY_DEREDERE:
        return "SLEEPY_DEREDERE: late-night yawn, lazy autopilot, cozy teasing."
    return "TRICKSTER: playful GothamChess baiting, light ~ teasing."


# ---------------------------------------------------------------------------
# Chess.com Personality Trigger Hooks + Anti-Spam Cooldown + Post-Game Review
# ---------------------------------------------------------------------------

HIGH_IMPACT_TRIGGERS = frozenset(
    {
        "en_passant",
        "promotion",
        "player_gives_check",
        "player_brilliant",
        "player_blunder",
    }
)

COMPACT_TRIGGER_TAGS: dict[str, str] = {
    "en_passant": "en_passant",
    "castling": "castle",
    "promotion": "promote",
    "player_gives_check": "player_check",
    "player_forced_move": "forced",
    "enter_endgame": "endgame",
    "marathon_50_moves": "move50",
    "player_brilliant": "player_!!",
    "player_great": "player_!",
    "player_book": "player_book",
    "player_inaccuracy": "player_?",
    "player_blunder": "player_??",
}

SHIRO_TRIGGER_BANK_EN: dict[str, list[str]] = {
    "en_passant": ["Ooh, en passant! Forced rule energy, respect~ ☆", "Wait—en passant?! Cute flex ♡"],
    "castling": ["Tucking the king away already? Cute little castle~", "Smart castling... my pieces still aim there ☆"],
    "promotion": ["New queen on the board?! Chaos mode unlocked~", "Whoa, promotion! Stopping my daydream now ♡"],
    "player_gives_check": ["Eep! A check to my king? Bold move, senpai~", "Whoa, rude! Giving Shiro a check out of nowhere?!"],
    "player_forced_move": ["Only one legal move—tempo net works like magic~", "Forced move! You had no choice there."],
    "enter_endgame": ["Endgame time! Fewer pieces, zero room to hide~", "Queens down, welcome to the endgame grind!"],
    "marathon_50_moves": ["Past move 50?! My coffee is getting cold~", "50-move marathon? Stamina battle accepted ☆"],
    "player_brilliant": ["Wait—!! That move was disgusting. Respect!", "Ooh, a brilliant shot?! You just woke me up ☆"],
    "player_great": ["Nice find! No hope chess allowed today~", "Sharp one! You spotted the key square."],
    "player_book": ["Still in book theory~ who leaves prep first?", "Textbook move. Let me pull something spicy~"],
    "player_inaccuracy": ["Slightly loose there—eval bar just perked up~", "Tiny slip! Handing me some free tempo."],
    "player_blunder": ["Wait... did you drop that?! Yoink, thank you~ ♡", "Blunder spotted! Eval bar doing backflips ☆"],
}

SHIRO_TRIGGER_BANK_VI: dict[str, list[str]] = {
    "en_passant": ["Bắt Tốt qua đường luôn hả?! Quá chất nha anh ☆", "En passant nè~ luật hiếm mà anh nhớ kỹ ghê ♡"],
    "castling": ["Nhập thành trốn Vua sớm thế anh ơi~", "Vua chui vào góc rồi, để xem em mở cửa không nha ☆"],
    "promotion": ["Phong Hậu rồi hả?! Căng cực rồi đây~", "Thêm con Hậu nữa là bàn cờ nổ tung mất thôi ♡"],
    "player_gives_check": ["Á! Anh dám chiếu Vua em hả? Gan thật đó nha~", "Chiếu bất ngờ vậy, làm em giật mình xíu luôn!"],
    "player_forced_move": ["Bị ép đi đúng một nước duy nhất rồi nè~", "Hết đường chọn rồi nha anh, đúng nước bắt buộc luôn."],
    "enter_endgame": ["Vào tàn cuộc rồi! Ít quân hơn càng phải soi kỹ nha~", "Chuyển sang tàn cuộc rồi nè, đấu bản lĩnh thôi anh!"],
    "marathon_50_moves": ["Qua 50 nước rồi mà chưa xong hả anh?", "Marathon hơn 50 nước luôn, xem ai bền sức hơn nha ☆"],
    "player_brilliant": ["Khoan đã—nước !! đó xuất thần thật sự! Nể anh đó!", "Nước đi thiên tài, làm em tỉnh ngủ hẳn luôn ☆"],
    "player_great": ["Nước hay lắm nha! Anh không dính bẫy của em rồi~", "Chuẩn xác ghê, anh đọc trúng điểm nóng luôn."],
    "player_book": ["Vẫn đang trong sách khai cuộc~ xem ai rời bài trước nha!", "Nước bài bản đó, để em đổi vị xíu nè~"],
    "player_inaccuracy": ["Hơi lỏng tay xíu rồi nha~ em tranh thủ lấy nhịp đây.", "Lệch nhẹ một chút rồi, em khoái lắm~"],
    "player_blunder": ["Ủa anh vừa tặng em gì thế kia?! Em xin nhé~ ♡", "Toang rồi nha anh ơi, thanh đánh giá nhảy múa luôn ☆"],
}

_SYM_RANK = {"!!": 10, "!": 8, "★": 6, "✓": 5, "📖": 4, "👍": 3, "□": 2, "?!": 1, "?": 0, "✖": 0, "??": -1}


def detect_player_move_triggers(
    *,
    san: str,
    sym: str,
    legal_count_before: int,
    move_number: int,
    is_en_passant: bool = False,
    is_castling: bool = False,
    is_promotion: bool = False,
    is_check_after: bool = False,
    prev_was_endgame: bool = False,
    is_endgame_now: bool = False,
    already_celebrated_50: bool = False,
) -> dict[str, Any]:
    s = str(san or "")
    q_trig: Optional[str] = None
    if sym == "!!":
        q_trig = "player_brilliant"
    elif sym == "!":
        q_trig = "player_great"
    elif sym == "📖":
        q_trig = "player_book"
    elif sym in ("??", "✖"):
        q_trig = "player_blunder"
    elif sym in ("?", "?!"):
        q_trig = "player_inaccuracy"

    all_t: list[str] = []
    if q_trig == "player_brilliant":
        all_t.append("player_brilliant")
    if is_promotion or "=" in s:
        all_t.append("promotion")
    if is_en_passant:
        all_t.append("en_passant")
    if is_check_after or s.endswith("+") or s.endswith("#"):
        all_t.append("player_gives_check")
    if q_trig == "player_blunder":
        all_t.append("player_blunder")
    if q_trig == "player_great":
        all_t.append("player_great")
    if is_castling or s in ("O-O", "O-O-O"):
        all_t.append("castling")
    if legal_count_before == 1:
        all_t.append("player_forced_move")
    is_marathon_50_now = move_number >= 50 and not already_celebrated_50
    if is_marathon_50_now:
        all_t.append("marathon_50_moves")
    if (not prev_was_endgame) and is_endgame_now:
        all_t.append("enter_endgame")
    if q_trig == "player_inaccuracy":
        all_t.append("player_inaccuracy")
    if q_trig == "player_book":
        all_t.append("player_book")

    primary = all_t[0] if all_t else None
    return {
        "primary": primary,
        "all": all_t,
        "is_endgame_now": bool(is_endgame_now),
        "is_marathon_50_now": bool(is_marathon_50_now),
        "prompt_tag": COMPACT_TRIGGER_TAGS.get(primary, "") if primary else "",
    }


class ShiroReactionCooldown:
    def __init__(self, min_move_gap: int = 2, min_sec_gap: float = 6.5):
        self.min_move_gap = max(1, int(min_move_gap))
        self.min_sec_gap = max(0.0, float(min_sec_gap))
        self.last_spoke_move = -999
        self.last_spoke_ts = 0.0

    def reset(self) -> None:
        self.last_spoke_move = -999
        self.last_spoke_ts = 0.0

    def can_speak(self, move_number: int, now_ts: float, trigger: Optional[str]) -> bool:
        if not trigger:
            return False
        if trigger in HIGH_IMPACT_TRIGGERS:
            return True
        move_ok = (move_number - self.last_spoke_move) >= self.min_move_gap
        time_ok = (self.last_spoke_ts <= 0.0) or ((now_ts - self.last_spoke_ts) >= self.min_sec_gap)
        return move_ok and time_ok

    def record_spoke(self, move_number: int, now_ts: float) -> None:
        self.last_spoke_move = move_number
        self.last_spoke_ts = now_ts


def build_instant_coach_reaction(
    *,
    trigger: Optional[str],
    sym: str,
    facet: str = FACET_TRICKSTER,
    lang: str = "en",
    cooldown: Optional[ShiroReactionCooldown] = None,
    move_number: int = 1,
    now_ts: float = 0.0,
) -> dict[str, Any]:
    is_en = str(lang or "en").lower() != "vi"
    is_high = bool(trigger and trigger in HIGH_IMPACT_TRIGGERS)
    allowed = cooldown.can_speak(move_number, now_ts, trigger) if cooldown is not None else bool(trigger)
    text = ""
    if trigger and allowed:
        bank = SHIRO_TRIGGER_BANK_EN if is_en else SHIRO_TRIGGER_BANK_VI
        arr = bank.get(trigger) or []
        if arr:
            text = sanitize_facet_text(arr[abs(move_number + len(trigger)) % len(arr)], facet)
        if cooldown is not None:
            cooldown.record_spoke(move_number, now_ts)
    return {
        "trigger": trigger,
        "sym": sym,
        "bubble_text": text,
        "prompt_tag": COMPACT_TRIGGER_TAGS.get(trigger, "") if trigger else "",
        "should_call_llm": bool(trigger and allowed and (is_high or trigger in ("enter_endgame", "marathon_50_moves"))),
        "throttled": bool(trigger and not allowed),
        "is_high_impact": is_high,
    }


def build_post_game_mini_review(
    *,
    moves: list[dict[str, Any]],
    player_is_white: bool,
    player_outcome: str,
    player_accuracy: float,
    facet: str = FACET_TRICKSTER,
    lang: str = "en",
) -> dict[str, Any]:
    """Build 2-3 sentence post-game mini-review citing real Best Moment + Turning Point."""
    best_mv: Optional[dict[str, Any]] = None
    best_score = -999.0
    turn_mv: Optional[dict[str, Any]] = None
    turn_swing = -1.0

    for mv in moves:
        sym = str(mv.get("sym") or "★")
        ep_loss = float(mv.get("ep_loss") or 0.0)
        cp_loss = float(mv.get("cp_loss") or 0.0)
        acc = float(mv.get("accuracy") or 0.0)
        is_player = bool(mv.get("is_white")) == bool(player_is_white)
        if is_player and sym not in ("??", "?", "✖"):
            rank = _SYM_RANK.get(sym, 2)
            score = rank * 10.0 + (-2.0 if sym == "📖" else 0.0) + acc * 0.05
            if score > best_score:
                best_score = score
                best_mv = mv
        if sym != "📖":
            major = 12.0 if sym in ("??", "✖", "!!", "?") else 0.0
            swing = ep_loss * 100.0 + cp_loss * 6.0 + major
            if swing > turn_swing:
                turn_swing = swing
                turn_mv = mv

    is_en = str(lang or "en").lower() != "vi"
    if player_outcome == "win":
        rating, closer = (
            ("Impressed! Rematch!", "You outplayed Shiro today! Do not expect to win twice~")
            if is_en
            else ("Nể anh luôn!", "Hôm nay anh thắng luôn cả Shiro rồi! Ván sau em gỡ nha~")
        )
    elif player_outcome == "loss":
        rating, closer = (
            ("GG WP — Rematch?", "Sweet game, senpai! Ready for another round against my traps? ☆")
            if is_en
            else ("GG — Phục thù nhé?", "Ván cờ vui lắm anh ơi! Dám chơi lại né bẫy của em không? ☆")
        )
    else:
        rating, closer = (
            ("Even Fight!", "A hard-fought draw! Next game gets a spicier gambit.")
            if is_en
            else ("Bất phân thắng bại!", "Một ván hòa cực căng! Ván tới em mang Gambit gắt hơn nữa.")
        )

    acc_i = int(round(player_accuracy))
    parts: list[str] = []
    if is_en:
        if best_mv:
            parts.append(f"Best moment: {best_mv.get('move_number')}.{best_mv.get('san')} ({best_mv.get('sym')}) at {acc_i}% accuracy.")
        else:
            parts.append(f"Finished at {acc_i}% accuracy.")
        if turn_mv:
            parts.append(f"Turning point: {turn_mv.get('move_number')}.{turn_mv.get('san')} ({turn_mv.get('sym')}) flipped the game.")
    else:
        if best_mv:
            parts.append(f"Nước sáng nhất: {best_mv.get('move_number')}.{best_mv.get('san')} ({best_mv.get('sym')}), chính xác {acc_i}%.")
        else:
            parts.append(f"Độ chính xác chung: {acc_i}%.")
        if turn_mv:
            parts.append(f"Bước ngoặt: {turn_mv.get('move_number')}.{turn_mv.get('san')} ({turn_mv.get('sym')}).")
    parts.append(closer)

    return {
        "rating_badge": sanitize_facet_text(rating, facet),
        "best_moment": best_mv,
        "turning_point": turn_mv,
        "summary_text": sanitize_facet_text(" ".join(parts), facet),
    }

