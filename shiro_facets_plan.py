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
import json
import random
import re
import sqlite3
import time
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

BOND_GRUDGE_AFFINITY = -35
BOND_RIVAL_DERE_AFFINITY = 40
BOND_RIVAL_DERE_RESPECT = 50
EPISODIC_MAX_LRU = 80
EPISODIC_SUMMARY_MAX_WORDS = 18
HABITS_MAX_COUNT = 3
DEFAULT_OPPONENT_ID = "local_player"
SIGNATURE_GAMBITS: tuple[str, ...] = (
    "kings_gambit",
    "smith_morra",
    "stafford",
    "budapest",
)
SIGNATURE_GAMBIT_LABELS: dict[str, str] = {
    "kings_gambit": "King's/Muzio",
    "smith_morra": "Smith-Morra",
    "stafford": "Stafford/Rousseau",
    "budapest": "Budapest/Fajarowicz",
}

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
        "Developing with tempo, seeing if you bite on the tactic.",
        "Quiet move on the surface, plenty of venom underneath.",
        "Improving the piece, keeping the center slightly messy.",
    ],
    FACET_COLD_PRODIGY: [
        "Improving the piece. Zero weaknesses, keeping the tempo.",
        "Simple move. If you rush, the eval drops.",
        "Clean positional squeeze. Your move.",
    ],
    FACET_YANDERE_BERSERK: [
        "Pieces are lining up toward your king now.",
        "Safety later, opening files right now.",
        "Tick-tock. One slip and the whole flank opens up.",
    ],
    FACET_SLEEPY_DEREDERE: [
        "Just pushing a piece on autopilot, still feels okay.",
        "Too tired for deep math, solid tempo move for now.",
        "Keeping things simple and comfortable here.",
    ],
}

FACET_OFFLINE_EN: dict[str, dict[str, list[str]]] = {
    FACET_TRICKSTER: {
        "gambit_offer": [
            "Giving up a pawn for fast development—your call to grab it.",
            "That pawn looks tempting, sure you want to spend the tempo?",
        ],
        "sweet_trap": [
            "Knew that move looked too tempting—right into the tactic.",
            "Looks natural, right? Defending it gets messy though.",
        ],
        "opportunity": [
            "Ooh, that piece is hanging now. Switching plans to grab it.",
            "Missed a loose square there—taking the tempo cleanly.",
        ],
        "disrupted": [
            "Okay, detour off my line. Give me a second to re-check.",
            "Unexpected sideline—adjusting the plan from scratch.",
        ],
        "snap": [
            "Expected reply. Keeping the tempo moving.",
            "Right along the planned line, moving smoothly.",
        ],
        "generic": [
            "Position looks calm, plenty of sneaky ideas underneath.",
            "Keeping the pressure on while staying flexible.",
        ],
    },
    FACET_COLD_PRODIGY: {
        "gambit_offer": [
            "Sacrificing a pawn for initiative. Precision only.",
            "Compensation is clear. Take it if you want to defend.",
        ],
        "sweet_trap": [
            "Natural move, completely refuted. Checking the cleanest line.",
            "Walked right into the tactical point. Eval shifted.",
        ],
        "opportunity": [
            "Hanging material. Dropping the previous plan and taking it.",
            "Error spotted. Taking cleanly and consolidating.",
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
            "Opening the file toward your king—grab the pawn if you dare.",
            "Material can wait, I want an open line at the king.",
        ],
        "sweet_trap": [
            "Straight into the counterattack—good luck holding that wing.",
            "Greedy grab, expensive price.",
        ],
        "opportunity": [
            "Left a crack open, and I am pushing right through.",
            "Thanks for opening the board—turning up the pressure.",
        ],
        "disrupted": [
            "Taking a detour? Fine, I will look for another break.",
            "Dodged one line, still plenty of pressure on your king.",
        ],
        "snap": [
            "Right where I planned it. Keeping the attack going.",
            "Expected reply—pushing straight ahead.",
        ],
        "generic": [
            "No queen trade yet, plenty of attack left here.",
            "Keeping the tempo high, passive defense is tough.",
        ],
    },
    FACET_SLEEPY_DEREDERE: {
        "gambit_offer": [
            "Here, take the pawn if you want—opens the board nicely.",
            "Keeping things lively so I do not fall asleep in theory.",
        ],
        "sweet_trap": [
            "Even half asleep I spotted that little trap.",
            "Natural move, just landed on an awkward square.",
        ],
        "opportunity": [
            "Oh, free piece? Better grab it before I blink.",
            "Cannot sleep past a loose piece like that.",
        ],
        "disrupted": [
            "Oh, interesting detour—give me a moment to re-read.",
            "Lost my script for a second, checking again.",
        ],
        "snap": [
            "Just as expected, easy follow-up.",
            "Still on the planned line, moving calmly.",
        ],
        "generic": [
            "Safe move, no need to complicate things yet.",
            "Easy pace, we have plenty of game left.",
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
        affinity: Optional[float] = None,
        respect: Optional[float] = None,
    ) -> str:
        has_aff = affinity is not None
        has_res = respect is not None
        aff_v = float(affinity) if has_aff else 0.0
        res_v = float(respect) if has_res else 25.0
        is_grudge = has_aff and aff_v <= BOND_GRUDGE_AFFINITY
        is_rival_dere = has_aff and has_res and aff_v >= BOND_RIVAL_DERE_AFFINITY and res_v >= BOND_RIVAL_DERE_RESPECT

        if yandere_spike:
            return FACET_YANDERE_BERSERK
        if is_late_night_hour(hour) or yandere_refractory:
            return FACET_SLEEPY_DEREDERE
        if is_grudge:
            if float(cortisol) >= 0.42 or float(adrenaline) >= 0.48:
                return FACET_YANDERE_BERSERK
            return FACET_COLD_PRODIGY
        if (
            str(plan_status or "").upper() == "DISRUPTED"
            or (is_endgame and float(eval_abs) <= 2.2)
            or float(cortisol) >= 0.60
        ):
            return FACET_COLD_PRODIGY
        if is_rival_dere:
            if int(hour) % 24 >= 21 or float(dopamine) >= 0.72:
                return FACET_SLEEPY_DEREDERE
            return FACET_TRICKSTER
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
        affinity: Optional[float] = None,
        respect: Optional[float] = None,
    ) -> dict[str, Any]:
        h = datetime.now().hour if hour is None else int(hour) % 24
        seed = compute_daily_mood_seed() if daily_seed is None else float(daily_seed)
        is_grudge = affinity is not None and float(affinity) <= BOND_GRUDGE_AFFINITY
        is_rival_dere = (
            affinity is not None
            and respect is not None
            and float(affinity) >= BOND_RIVAL_DERE_AFFINITY
            and float(respect) >= BOND_RIVAL_DERE_RESPECT
        )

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
            affinity=affinity,
            respect=respect,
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
        badge_lbl = mods["badge_label"]
        if is_rival_dere:
            badge_lbl = f"{badge_lbl} · Rival-Dere"
        elif is_grudge:
            badge_lbl = f"{badge_lbl} · Grudge"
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
            "badge_label": badge_lbl,
            "is_rival_dere": is_rival_dere,
            "is_grudge": is_grudge,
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
            "is_rival_dere": False,
            "is_grudge": False,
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
    "en_passant": ["En passant, forced rule energy. Respect.", "Nice en passant catch right there."],
    "castling": ["Tucking the king away early, fair call.", "Smart castling, now the real middlegame starts."],
    "promotion": ["New queen on the board, things get sharp.", "Promotion changes everything on the spot."],
    "player_gives_check": ["Clean check, forced me to adjust my king.", "Sharp check right there, let me step back."],
    "player_forced_move": ["Only one legal move, zero choices left.", "Forced reply, tempo still on my side."],
    "enter_endgame": ["Endgame time. Fewer pieces, nowhere to hide.", "Queens off, welcome to the endgame grind."],
    "marathon_50_moves": ["Past move 50 already, stamina test now.", "50-move marathon, keeping focus."],
    "player_brilliant": ["Whoa, that tactic was genuinely nasty. Respect.", "Strong sacrifice, woke me right up."],
    "player_great": ["Nice find. Kept it tight.", "Sharp move, spotted the key square."],
    "player_book": ["Still in book theory, who leaves prep first?", "Textbook move, let's see where it turns."],
    "player_inaccuracy": ["Slightly loose there, I take the tempo.", "Small slip, opening a cleaner square for me."],
    "player_blunder": ["Wait, you dropped that? Taking it right away.", "Big blunder there, eval just swung hard."],
}

SHIRO_TRIGGER_BANK_VI: dict[str, list[str]] = {
    "en_passant": ["Bắt Tốt qua đường luôn, chuẩn luật phết.", "En passant ngay thời điểm vàng luôn."],
    "castling": ["Nhập thành cất Vua sớm thế, chắc bài đấy.", "Vua vào góc rồi, giờ mới bắt đầu đánh trung cuộc."],
    "promotion": ["Phong Hậu rồi, ván cờ căng hẳn lên.", "Thêm một Hậu nữa là bàn cờ biến động mạnh luôn."],
    "player_gives_check": ["Chiếu bất ngờ phết, phải né Vua lại rồi.", "Nước chiếu gọn đấy, để xử lý đã."],
    "player_forced_move": ["Hết đường chọn rồi, đúng một nước duy nhất.", "Bị ép đi nước bắt buộc luôn rồi."],
    "enter_endgame": ["Vào tàn cuộc rồi, ít quân hơn càng phải soi kỹ.", "Đổi sang tàn cuộc rồi, đấu kỹ thuật thôi."],
    "marathon_50_moves": ["Qua 50 nước rồi mà chưa ngã ngũ.", "Marathon hơn 50 nước rồi, xem ai bền sức hơn."],
    "player_brilliant": ["Nước !! này sâu thật sự, nể đấy.", "Pha xử lý sắc nét quá, tỉnh ngủ hẳn luôn."],
    "player_great": ["Nước chuẩn lắm, không bị lạc nhịp.", "Bắt đúng ô nóng rồi đấy."],
    "player_book": ["Vẫn đang bám sách khai cuộc, xem ai rời bài trước.", "Nước bài bản, để xem đổi biến ở đâu."],
    "player_inaccuracy": ["Hơi lỏng tay chút rồi, mình lấy lại nhịp nhé.", "Lệch nhẹ một nhịp thôi là thấy khác ngay."],
    "player_blunder": ["Ôi pha đó rơi quân thật à, xin luôn nhé.", "Sai lầm lớn rồi, thế cờ đổi chiều hẳn."],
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
            ("GG WP — Rematch?", "Solid game! Ready for another round?")
            if is_en
            else ("GG — Phục thù nhé?", "Ván cờ hay đấy, đánh lại ván nữa không?")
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


# ==============================================================================
# LONG-TERM EPISODIC & RELATIONAL MEMORY (Pure Stdlib + SQLite Schema v4)
# Letta/MemGPT Core Memory Blocks — zero external dependencies.
# ==============================================================================

def normalize_opponent_id(raw: Optional[str]) -> str:
    cleaned = str(raw or "").strip()
    if not cleaned or cleaned.lower() == DEFAULT_OPPONENT_ID:
        return DEFAULT_OPPONENT_ID
    stripped = re.sub(r"[^a-zA-Z0-9_\-]", "", cleaned.lstrip("@")).lower()[:32]
    return f"@{stripped}" if stripped else DEFAULT_OPPONENT_ID


def clamp_affinity(val: float) -> float:
    try:
        v = float(val)
    except Exception:
        return 0.0
    return round(max(-100.0, min(100.0, v)), 1)


def clamp_respect(val: float) -> float:
    try:
        v = float(val)
    except Exception:
        return 25.0
    return round(max(0.0, min(100.0, v)), 1)


def resolve_relationship_tier(games_played: int, affinity: float, respect: float) -> dict[str, Any]:
    games = max(0, int(games_played or 0))
    aff = clamp_affinity(affinity)
    res = clamp_respect(respect)
    is_grudge = aff <= BOND_GRUDGE_AFFINITY
    is_rival_dere = aff >= BOND_RIVAL_DERE_AFFINITY and res >= BOND_RIVAL_DERE_RESPECT

    tier = "Stranger"
    if is_grudge:
        tier = "Arch-Nemesis"
    elif is_rival_dere:
        tier = "Worthy Rival"
    elif aff >= 45.0:
        tier = "Secretly Fond"
    elif games >= 1 and res >= 55.0:
        tier = "Worthy Rival"
    elif games >= 2 and res < 35.0:
        tier = "Toy"
    elif games >= 3 and aff >= 15.0:
        tier = "Secretly Fond"
    elif games == 0 and aff == 0.0:
        tier = "Stranger"

    return {
        "tier": tier,
        "is_rival_dere": is_rival_dere,
        "is_grudge": is_grudge,
        "label_short": "Rival-Dere" if is_rival_dere else ("Grudge" if is_grudge else tier),
    }


def extract_known_habits(
    opening_counts: Optional[dict[str, int]],
    queen_trade_opps: int = 0,
    queen_trade_taken: int = 0,
    blunder_phases: Optional[dict[str, int]] = None,
) -> list[str]:
    habits: list[str] = []
    if isinstance(opening_counts, dict) and opening_counts:
        ranked = sorted(
            ((str(k).strip(), int(v or 0)) for k, v in opening_counts.items() if str(k).strip() and int(v or 0) > 0),
            key=lambda kv: kv[1],
            reverse=True,
        )
        if ranked:
            habits.append(f"Loves {ranked[0][0][:22]}")

    opps = max(0, int(queen_trade_opps or 0))
    taken = max(0, int(queen_trade_taken or 0))
    if opps >= 2:
        rate = taken / float(opps)
        if rate >= 0.5:
            habits.append("Trades queens early")
        elif rate <= 0.15:
            habits.append("Avoids queen trades")

    if isinstance(blunder_phases, dict) and blunder_phases:
        bp_ranked = sorted(
            ((str(k).strip(), int(v or 0)) for k, v in blunder_phases.items() if str(k).strip() in ("opening", "middlegame", "endgame")),
            key=lambda kv: kv[1],
            reverse=True,
        )
        if bp_ranked and bp_ranked[0][1] >= 2:
            habits.append(f"Blunders in {bp_ranked[0][0]}")

    return habits[:HABITS_MAX_COUNT]


def apply_relational_interaction_delta(affinity: float, respect: float, event: str) -> tuple[float, float]:
    ev = str(event or "").strip().lower()
    deltas = {
        "pat": (6.0, 1.0),
        "praise": (5.0, 1.0),
        "gambit_played": (5.0, 3.0),
        "tease": (-7.0, 0.0),
        "stall": (-8.0, -2.0),
        "interrupt": (-1.0, 0.0),
        "brilliant_move": (2.0, 6.0),
        "great_move": (1.0, 3.0),
        "blunder": (0.0, -2.5),
    }
    da, dr = deltas.get(ev, (0.0, 0.0))
    return clamp_affinity(float(affinity) + da), clamp_respect(float(respect) + dr)


def trim_summary_words(summary: str, max_words: int = EPISODIC_SUMMARY_MAX_WORDS) -> str:
    words = [w for w in re.sub(r"\s+", " ", str(summary or "")).strip().split(" ") if w]
    if len(words) <= max_words:
        return " ".join(words)
    return " ".join(words[:max_words])


def build_episodic_summary_en(
    event_type: str,
    opening_tag: str = "",
    max_eval_swing: float = 0.0,
    streak: int = 0,
    opponent_id: str = DEFAULT_OPPONENT_ID,
    player_won: bool = False,
) -> tuple[str, float]:
    op_clean = re.sub(r"\s+", " ", str(opening_tag or "")).strip()[:22]
    op_phrase = op_clean or "sharp opening"
    swing = abs(float(max_eval_swing or 0.0))
    stk = abs(int(streak or 0))
    opp = normalize_opponent_id(opponent_id)
    who = "They" if opp == DEFAULT_OPPONENT_ID else opp
    ev = str(event_type or "game_end").strip().lower()

    if ev == "comeback":
        txt = (
            f"Pulled off wild {swing:.1f} swing comeback in {op_phrase}"
            if player_won
            else f"Flipped {swing:.1f} swing comeback on them in {op_phrase}"
        )
        salience = min(10.0, 7.5 + swing * 0.25)
    elif ev == "promotion_win":
        txt = (
            f"Promoted a pawn to win their {op_phrase} game"
            if player_won
            else f"Won via pawn promotion against them in {op_phrase}"
        )
        salience = 8.4
    elif ev == "streak_win":
        txt = f"{who} hit a {max(3, stk)}-game win streak vs Shiro"
        salience = min(9.6, 7.2 + stk * 0.35)
    elif ev == "streak_loss":
        txt = f"Shiro crushed them {max(3, stk)} games in a row"
        salience = min(9.0, 6.8 + stk * 0.3)
    elif ev == "rematch":
        txt = f"Rematched returning rival {who} in {op_phrase}"
        salience = 6.2
    elif ev == "upset_win":
        txt = f"Lost to their {op_phrase} trap"
        salience = 7.4
    elif ev == "dominant_loss":
        txt = f"Outplayed them cleanly in {op_phrase}"
        salience = 6.0
    else:
        txt = f"Lost a close battle in {op_phrase}" if player_won else f"Won a fun battle in {op_phrase}"
        salience = 3.8

    return trim_summary_words(txt, EPISODIC_SUMMARY_MAX_WORDS), round(salience, 2)


def format_bond_memory_block(relationship: dict[str, Any], memory: Optional[dict[str, Any]] = None) -> str:
    games = int(relationship.get("games_played", 0) or 0)
    wins = int(relationship.get("wins", 0) or 0)
    losses = int(relationship.get("losses", 0) or 0)
    aff = clamp_affinity(relationship.get("affinity", 0.0))
    res = clamp_respect(relationship.get("respect", 25.0))
    t_info = resolve_relationship_tier(games, aff, res)
    res_tag = "High-Respect" if res >= 60.0 else ("Low-Respect" if res < 30.0 else "Balanced")
    extra = ", Rival-Dere" if t_info["is_rival_dere"] else (", Grudge" if t_info["is_grudge"] else "")
    bond_part = f"[BOND] {games}g (You {wins}-{losses}), {t_info['tier']}, {res_tag}{extra}"
    if isinstance(memory, dict) and str(memory.get("summary_en", "")).strip():
        short_mem = trim_summary_words(str(memory["summary_en"]), 12)
        return f"{bond_part} | [MEMORY] {short_mem}"
    return bond_part


_KATANA_TAG_TOKEN_RE = re.compile(r"(\[(?:/)?(?:shake|wave|glitch|slam|whisper|accent|fast|slow)\]|\[pause\]|\[HESITATE\])", re.IGNORECASE)


def strip_dialogue_tags(text: str) -> str:
    """
    Strip ALL Katana ZERO dialogue tags cleanly so raw tags NEVER leak to Lichess public chat.
    Handles [shake], [wave], [glitch], [whisper], [accent], [fast], [slow], [pause], and [HESITATE].
    """
    if not text:
        return ""
    cleaned = _KATANA_TAG_TOKEN_RE.sub("", str(text))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    return cleaned


def parse_dialogue_tags(text: str) -> list[dict[str, str]]:
    """
    Safely parse Katana ZERO emotion and speed tags into typed segments:
      { "text": "...", "effect": "none"|"shake"|"wave"|"glitch"|"whisper"|"accent", "speed": "normal"|"fast"|"slow" }
      or { "text": "", "effect": "pause", "speed": "normal" }.
    Malformed/unclosed tags never raise and never leak raw bracket tokens.
    """
    raw = str(text or "")
    if not raw:
        return []
    tokens = _KATANA_TAG_TOKEN_RE.split(raw)
    segments: list[dict[str, str]] = []
    stack: list[str] = []
    speed_stack: list[str] = []
    for tok in tokens:
        if not tok:
            continue
        low = tok.lower()
        if low == "[pause]":
            segments.append({"text": "", "effect": "pause"})
            continue
        if low == "[hesitate]":
            continue
        if low in ("[fast]", "[slow]"):
            speed_stack.append(low[1:-1])
            continue
        if low in ("[/fast]", "[/slow]"):
            closing_sp = low[2:-1]
            for idx in range(len(speed_stack) - 1, -1, -1):
                if speed_stack[idx] == closing_sp:
                    speed_stack.pop(idx)
                    break
            continue
        if low in ("[shake]", "[wave]", "[glitch]", "[slam]", "[whisper]", "[accent]"):
            stack.append(low[1:-1])
            continue
        if low in ("[/shake]", "[/wave]", "[/glitch]", "[/slam]", "[/whisper]", "[/accent]"):
            closing = low[2:-1]
            if closing in stack:
                # Pop back to matching tag safely
                for idx in range(len(stack) - 1, -1, -1):
                    if stack[idx] == closing:
                        stack.pop(idx)
                        break
            continue
        cur_eff = stack[-1] if stack else "none"
        cur_spd = speed_stack[-1] if speed_stack else "normal"
        seg: dict[str, str] = {"text": tok, "effect": cur_eff}
        if cur_spd != "normal":
            seg["speed"] = cur_spd
        segments.append(seg)
    return segments


def detect_signature_gambit_tag(opening_tag: str = "") -> str:
    low = str(opening_tag or "").strip().lower()
    if not low:
        return ""
    if "king" in low or "muzio" in low or "falkbeer" in low:
        return "kings_gambit"
    if "morra" in low or "smith" in low:
        return "smith_morra"
    if "stafford" in low or "rousseau" in low or "petrov" in low:
        return "stafford"
    if "budapest" in low or "fajarowicz" in low:
        return "budapest"
    return ""


def default_gambit_history() -> dict[str, dict[str, int]]:
    return {
        gk: {"seen": 0, "accepted": 0, "declined": 0, "wins": 0, "losses": 0, "draws": 0}
        for gk in SIGNATURE_GAMBITS
    }


def _normalize_gambit_history(raw: Any) -> dict[str, dict[str, int]]:
    out = default_gambit_history()
    if not isinstance(raw, dict):
        return out
    for gk in SIGNATURE_GAMBITS:
        src = raw.get(gk)
        if not isinstance(src, dict):
            continue
        out[gk] = {
            "seen": max(0, int(src.get("seen", 0) or 0)),
            "accepted": max(0, int(src.get("accepted", 0) or 0)),
            "declined": max(0, int(src.get("declined", 0) or 0)),
            "wins": max(0, int(src.get("wins", 0) or 0)),
            "losses": max(0, int(src.get("losses", 0) or 0)),
            "draws": max(0, int(src.get("draws", 0) or 0)),
        }
    return out


def format_gambit_lore_block(
    relationship: dict[str, Any],
    active_gambit_tag: str = "",
    memory: Optional[dict[str, Any]] = None,
) -> str:
    """Compact [BOND] + [GAMBIT_LORE] + [MEMORY] block matching active signature gambit."""
    base = format_bond_memory_block(relationship, None)
    g_key = detect_signature_gambit_tag(active_gambit_tag) if active_gambit_tag not in SIGNATURE_GAMBITS else active_gambit_tag
    gh = _normalize_gambit_history(relationship.get("gambit_history"))
    parts = [base]
    if g_key and g_key in gh:
        st = gh[g_key]
        if st["seen"] > 0:
            lbl = SIGNATURE_GAMBIT_LABELS.get(g_key, g_key)
            parts.append(
                f"[GAMBIT_LORE] {lbl}: {st['seen']}g A{st['accepted']}/D{st['declined']} W{st['wins']}-L{st['losses']}"
            )
    if isinstance(memory, dict) and str(memory.get("summary_en", "")).strip():
        short_mem = trim_summary_words(str(memory["summary_en"]), 12)
        parts.append(f"[MEMORY] {short_mem}")
    return " | ".join(parts)


def _sqlite_ensure_col(cursor: sqlite3.Cursor, table: str, column: str, col_ddl: str) -> None:
    existing = {row[1] for row in cursor.execute(f"PRAGMA table_info({table})").fetchall()}
    if column not in existing:
        cursor.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_ddl}")


def ensure_relational_schema_v4(cursor: sqlite3.Cursor) -> None:
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS player_relationships ("
        "opponent_id TEXT PRIMARY KEY, "
        "games_played INTEGER DEFAULT 0, "
        "wins INTEGER DEFAULT 0, "
        "losses INTEGER DEFAULT 0, "
        "draws INTEGER DEFAULT 0, "
        "streak INTEGER DEFAULT 0, "
        "affinity REAL DEFAULT 0.0, "
        "respect REAL DEFAULT 25.0, "
        "known_habits_json TEXT DEFAULT '[]', "
        "opening_counts_json TEXT DEFAULT '{}', "
        "queen_trade_opps INTEGER DEFAULT 0, "
        "queen_trade_taken INTEGER DEFAULT 0, "
        "blunder_phases_json TEXT DEFAULT '{}', "
        "gambit_history_json TEXT DEFAULT '{}', "
        "updated_ts REAL DEFAULT 0.0)"
    )
    _sqlite_ensure_col(cursor, "player_relationships", "gambit_history_json", "TEXT DEFAULT '{}'")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS episodic_memories ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "opponent_id TEXT DEFAULT 'local_player', "
        "opening_tag TEXT DEFAULT '', "
        "gambit_tag TEXT DEFAULT '', "
        "event_type TEXT DEFAULT 'game_end', "
        "summary_en TEXT DEFAULT '', "
        "salience_score REAL DEFAULT 1.0, "
        "created_at REAL DEFAULT 0.0, "
        "last_recalled_at REAL DEFAULT 0.0, "
        "last_recalled_game_key TEXT DEFAULT '')"
    )
    _sqlite_ensure_col(cursor, "episodic_memories", "gambit_tag", "TEXT DEFAULT ''")


def db_get_relationship(conn: sqlite3.Connection, opponent_id: str = DEFAULT_OPPONENT_ID) -> dict[str, Any]:
    opp = normalize_opponent_id(opponent_id)
    ensure_relational_schema_v4(conn.cursor())
    row = conn.execute(
        "SELECT opponent_id, games_played, wins, losses, draws, streak, affinity, respect, "
        "known_habits_json, opening_counts_json, queen_trade_opps, queen_trade_taken, "
        "blunder_phases_json, gambit_history_json, updated_ts "
        "FROM player_relationships WHERE opponent_id=?",
        (opp,),
    ).fetchone()
    if not row:
        t_info = resolve_relationship_tier(0, 0.0, 25.0)
        return {
            "opponent_id": opp,
            "games_played": 0,
            "wins": 0,
            "losses": 0,
            "draws": 0,
            "streak": 0,
            "affinity": 0.0,
            "respect": 25.0,
            "known_habits": [],
            "opening_counts": {},
            "queen_trade_opps": 0,
            "queen_trade_taken": 0,
            "blunder_phases": {"opening": 0, "middlegame": 0, "endgame": 0},
            "gambit_history": default_gambit_history(),
            "updated_ts": 0.0,
            **t_info,
        }
    try:
        habits = json.loads(row[8] or "[]")
        if not isinstance(habits, list):
            habits = []
    except Exception:
        habits = []
    try:
        op_counts = json.loads(row[9] or "{}")
        if not isinstance(op_counts, dict):
            op_counts = {}
    except Exception:
        op_counts = {}
    try:
        bp = json.loads(row[12] or "{}")
        if not isinstance(bp, dict):
            bp = {}
    except Exception:
        bp = {}
    try:
        gh_raw = json.loads(row[13] or "{}")
    except Exception:
        gh_raw = {}
    games_played = int(row[1] or 0)
    aff = clamp_affinity(row[6] or 0.0)
    res = clamp_respect(row[7] if row[7] is not None else 25.0)
    t_info = resolve_relationship_tier(games_played, aff, res)
    return {
        "opponent_id": str(row[0]),
        "games_played": games_played,
        "wins": int(row[2] or 0),
        "losses": int(row[3] or 0),
        "draws": int(row[4] or 0),
        "streak": int(row[5] or 0),
        "affinity": aff,
        "respect": res,
        "known_habits": [str(h) for h in habits][:HABITS_MAX_COUNT],
        "opening_counts": op_counts,
        "queen_trade_opps": int(row[10] or 0),
        "queen_trade_taken": int(row[11] or 0),
        "blunder_phases": {
            "opening": int(bp.get("opening", 0) or 0),
            "middlegame": int(bp.get("middlegame", 0) or 0),
            "endgame": int(bp.get("endgame", 0) or 0),
        },
        "gambit_history": _normalize_gambit_history(gh_raw),
        "updated_ts": float(row[14] or 0.0),
        **t_info,
    }


def _db_upsert_relationship(conn: sqlite3.Connection, rel: dict[str, Any]) -> None:
    ensure_relational_schema_v4(conn.cursor())
    conn.execute(
        "INSERT INTO player_relationships "
        "(opponent_id, games_played, wins, losses, draws, streak, affinity, respect, "
        "known_habits_json, opening_counts_json, queen_trade_opps, queen_trade_taken, "
        "blunder_phases_json, gambit_history_json, updated_ts) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?) "
        "ON CONFLICT(opponent_id) DO UPDATE SET "
        "games_played=excluded.games_played, wins=excluded.wins, losses=excluded.losses, draws=excluded.draws, "
        "streak=excluded.streak, affinity=excluded.affinity, respect=excluded.respect, "
        "known_habits_json=excluded.known_habits_json, opening_counts_json=excluded.opening_counts_json, "
        "queen_trade_opps=excluded.queen_trade_opps, queen_trade_taken=excluded.queen_trade_taken, "
        "blunder_phases_json=excluded.blunder_phases_json, gambit_history_json=excluded.gambit_history_json, "
        "updated_ts=excluded.updated_ts",
        (
            rel["opponent_id"],
            int(rel["games_played"]),
            int(rel["wins"]),
            int(rel["losses"]),
            int(rel["draws"]),
            int(rel["streak"]),
            float(rel["affinity"]),
            float(rel["respect"]),
            json.dumps(list(rel.get("known_habits") or [])[:HABITS_MAX_COUNT], ensure_ascii=False),
            json.dumps(dict(rel.get("opening_counts") or {}), ensure_ascii=False),
            int(rel.get("queen_trade_opps", 0)),
            int(rel.get("queen_trade_taken", 0)),
            json.dumps(dict(rel.get("blunder_phases") or {}), ensure_ascii=False),
            json.dumps(_normalize_gambit_history(rel.get("gambit_history")), ensure_ascii=False),
            float(rel.get("updated_ts", time.time())),
        ),
    )
    conn.commit()


def db_apply_relationship_interaction(
    conn: sqlite3.Connection,
    opponent_id: str,
    event: str,
    now_ts: Optional[float] = None,
) -> dict[str, Any]:
    rel = db_get_relationship(conn, opponent_id)
    aff, res = apply_relational_interaction_delta(rel["affinity"], rel["respect"], event)
    rel["affinity"] = aff
    rel["respect"] = res
    rel["updated_ts"] = float(time.time() if now_ts is None else now_ts)
    _db_upsert_relationship(conn, rel)
    return db_get_relationship(conn, opponent_id)


def db_record_game_relationship(
    conn: sqlite3.Connection,
    opponent_id: str = DEFAULT_OPPONENT_ID,
    outcome: str = "draw",
    opening_tag: str = "",
    queen_trade_opps: int = 0,
    queen_trade_taken: int = 0,
    blunder_phase: str = "",
    gambit_played: bool = False,
    gambit_tag: str = "",
    gambit_accepted: Optional[bool] = None,
    brilliant_cnt: int = 0,
    blunder_cnt: int = 0,
    now_ts: Optional[float] = None,
) -> dict[str, Any]:
    rel = db_get_relationship(conn, opponent_id)
    out = str(outcome or "draw").strip().lower()
    rel["games_played"] += 1
    if out in ("player_win", "win"):
        rel["wins"] += 1
        rel["streak"] = rel["streak"] + 1 if rel["streak"] >= 0 else 1
        rel["respect"] += 8.0
        rel["affinity"] += 1.5
    elif out in ("player_loss", "loss"):
        rel["losses"] += 1
        rel["streak"] = rel["streak"] - 1 if rel["streak"] <= 0 else -1
        rel["respect"] -= 1.0
        rel["affinity"] += 0.5
    else:
        rel["draws"] += 1
        rel["streak"] = 0
        rel["respect"] += 2.0
        rel["affinity"] += 2.0

    if gambit_played:
        rel["affinity"] += 4.0
        rel["respect"] += 2.0
    rel["respect"] += min(3, max(0, int(brilliant_cnt or 0))) * 4.0
    rel["respect"] -= min(3, max(0, int(blunder_cnt or 0))) * 2.0
    rel["affinity"] = clamp_affinity(rel["affinity"])
    rel["respect"] = clamp_respect(rel["respect"])

    op_clean = str(opening_tag or "").strip()[:28]
    if op_clean:
        rel["opening_counts"][op_clean] = int(rel["opening_counts"].get(op_clean, 0) or 0) + 1
    g_key = gambit_tag if gambit_tag in SIGNATURE_GAMBITS else detect_signature_gambit_tag(gambit_tag or op_clean)
    gh = _normalize_gambit_history(rel.get("gambit_history"))
    if g_key in gh:
        entry = gh[g_key]
        entry["seen"] += 1
        if gambit_accepted is True:
            entry["accepted"] += 1
        elif gambit_accepted is False:
            entry["declined"] += 1
        if out in ("player_win", "win"):
            entry["wins"] += 1
        elif out in ("player_loss", "loss"):
            entry["losses"] += 1
        else:
            entry["draws"] += 1
    rel["gambit_history"] = gh
    rel["queen_trade_opps"] += max(0, int(queen_trade_opps or 0))
    rel["queen_trade_taken"] += max(0, int(queen_trade_taken or 0))
    bp_key = str(blunder_phase or "").strip().lower()
    if bp_key in ("opening", "middlegame", "endgame"):
        rel["blunder_phases"][bp_key] = int(rel["blunder_phases"].get(bp_key, 0) or 0) + 1
    rel["known_habits"] = extract_known_habits(
        rel["opening_counts"],
        rel["queen_trade_opps"],
        rel["queen_trade_taken"],
        rel["blunder_phases"],
    )
    rel["updated_ts"] = float(time.time() if now_ts is None else now_ts)
    _db_upsert_relationship(conn, rel)
    return db_get_relationship(conn, opponent_id)


def db_record_episodic_memory(
    conn: sqlite3.Connection,
    opponent_id: str = DEFAULT_OPPONENT_ID,
    event_type: str = "game_end",
    opening_tag: str = "",
    gambit_tag: str = "",
    summary_en: str = "",
    salience_score: Optional[float] = None,
    max_eval_swing: float = 0.0,
    streak: int = 0,
    player_won: bool = False,
    created_at: Optional[float] = None,
    max_lru: int = EPISODIC_MAX_LRU,
) -> dict[str, Any]:
    ensure_relational_schema_v4(conn.cursor())
    opp = normalize_opponent_id(opponent_id)
    op_tag = str(opening_tag or "").strip()[:28]
    g_tag = gambit_tag if gambit_tag in SIGNATURE_GAMBITS else detect_signature_gambit_tag(gambit_tag or op_tag)
    built_sum, built_sal = build_episodic_summary_en(
        event_type=event_type,
        opening_tag=op_tag,
        max_eval_swing=max_eval_swing,
        streak=streak,
        opponent_id=opp,
        player_won=player_won,
    )
    final_sum = trim_summary_words(summary_en or built_sum, EPISODIC_SUMMARY_MAX_WORDS)
    final_sal = float(built_sal if salience_score is None else max(0.5, min(10.0, float(salience_score))))
    ts = float(time.time() if created_at is None else created_at)
    cur = conn.execute(
        "INSERT INTO episodic_memories "
        "(opponent_id, opening_tag, gambit_tag, event_type, summary_en, salience_score, created_at, last_recalled_at, last_recalled_game_key) "
        "VALUES (?,?,?,?,?,?,?,0.0,'')",
        (opp, op_tag, g_tag, str(event_type or "game_end").strip().lower(), final_sum, round(final_sal, 2), ts),
    )
    new_id = int(cur.lastrowid or 0)
    # LRU prune: keep max_lru (80) highest-salience (tie-break newest created_at, id)
    cap = max(1, int(max_lru or EPISODIC_MAX_LRU))
    conn.execute(
        "DELETE FROM episodic_memories WHERE id NOT IN ("
        "SELECT id FROM episodic_memories ORDER BY salience_score DESC, created_at DESC, id DESC LIMIT ?)",
        (cap,),
    )
    conn.commit()
    return {
        "id": new_id,
        "opponent_id": opp,
        "opening_tag": op_tag,
        "gambit_tag": g_tag,
        "event_type": str(event_type or "game_end").strip().lower(),
        "summary_en": final_sum,
        "salience_score": round(final_sal, 2),
        "created_at": ts,
        "last_recalled_at": 0.0,
        "last_recalled_game_key": "",
    }


def db_get_relevant_episodic_memory(
    conn: sqlite3.Connection,
    opponent_id: str = DEFAULT_OPPONENT_ID,
    opening_tag: str = "",
    gambit_tag: str = "",
    game_key: str = "",
    exclude_ids: Optional[set[int]] = None,
) -> Optional[dict[str, Any]]:
    ensure_relational_schema_v4(conn.cursor())
    opp = normalize_opponent_id(opponent_id)
    op_low = str(opening_tag or "").strip().lower()
    g_match = gambit_tag if gambit_tag in SIGNATURE_GAMBITS else detect_signature_gambit_tag(gambit_tag or opening_tag)
    g_key = str(game_key or "").strip()
    excl = set(exclude_ids or ())
    rows = conn.execute(
        "SELECT id, opponent_id, opening_tag, gambit_tag, event_type, summary_en, salience_score, created_at, last_recalled_at, last_recalled_game_key "
        "FROM episodic_memories ORDER BY salience_score DESC, created_at DESC"
    ).fetchall()
    best: Optional[dict[str, Any]] = None
    best_rank = -999.0
    for r in rows:
        mid = int(r[0])
        if mid in excl:
            continue
        if g_key and str(r[9] or "") == g_key:
            continue
        r_opp = str(r[1] or DEFAULT_OPPONENT_ID)
        r_op = str(r[2] or "")
        r_gt = str(r[3] or "")
        rank = float(r[6] or 0.0)
        if r_opp == opp:
            rank += 5.0
        elif opp != DEFAULT_OPPONENT_ID and r_opp != opp:
            rank -= 2.0
        if g_match and r_gt == g_match:
            rank += 4.0
        elif op_low and r_op and (op_low in r_op.lower() or r_op.lower() in op_low):
            rank += 3.0
        if rank > best_rank:
            best_rank = rank
            best = {
                "id": mid,
                "opponent_id": r_opp,
                "opening_tag": r_op,
                "gambit_tag": r_gt,
                "event_type": str(r[4] or "game_end"),
                "summary_en": str(r[5] or ""),
                "salience_score": float(r[6] or 0.0),
                "created_at": float(r[7] or 0.0),
                "last_recalled_at": float(r[8] or 0.0),
                "last_recalled_game_key": str(r[9] or ""),
            }
    return best


def db_mark_memory_recalled(
    conn: sqlite3.Connection,
    memory_id: int,
    game_key: str = "",
    now_ts: Optional[float] = None,
) -> None:
    ts = float(time.time() if now_ts is None else now_ts)
    conn.execute(
        "UPDATE episodic_memories SET last_recalled_at=?, last_recalled_game_key=? WHERE id=?",
        (ts, str(game_key or ""), int(memory_id)),
    )
    conn.commit()


def db_get_bond_memory_snapshot(
    conn: sqlite3.Connection,
    opponent_id: str = DEFAULT_OPPONENT_ID,
    top_k: int = 3,
) -> dict[str, Any]:
    ensure_relational_schema_v4(conn.cursor())
    rel = db_get_relationship(conn, opponent_id)
    opp = rel["opponent_id"]
    rows = conn.execute(
        "SELECT id, opponent_id, opening_tag, gambit_tag, event_type, summary_en, salience_score, created_at, last_recalled_at, last_recalled_game_key "
        "FROM episodic_memories WHERE opponent_id=? ORDER BY salience_score DESC, created_at DESC LIMIT ?",
        (opp, max(1, int(top_k))),
    ).fetchall()
    if not rows:
        rows = conn.execute(
            "SELECT id, opponent_id, opening_tag, gambit_tag, event_type, summary_en, salience_score, created_at, last_recalled_at, last_recalled_game_key "
            "FROM episodic_memories ORDER BY salience_score DESC, created_at DESC LIMIT ?",
            (max(1, int(top_k)),),
        ).fetchall()
    mems = [
        {
            "id": int(r[0]),
            "opponent_id": str(r[1]),
            "opening_tag": str(r[2]),
            "gambit_tag": str(r[3]),
            "event_type": str(r[4]),
            "summary_en": str(r[5]),
            "salience_score": float(r[6] or 0.0),
            "created_at": float(r[7] or 0.0),
            "last_recalled_at": float(r[8] or 0.0),
            "last_recalled_game_key": str(r[9] or ""),
        }
        for r in rows
    ]
    return {"relationship": rel, "top_memories": mems}


def db_clear_relational_memory(conn: sqlite3.Connection) -> None:
    conn.execute("DELETE FROM player_relationships")
    conn.execute("DELETE FROM episodic_memories")
    conn.commit()


IDLE_CHATTER_BANK_EN: dict[str, list[str]] = {
    "TRICKSTER": [
        "Still calculating, or did the mouse go on break?",
        "Take your time [pause] I am spotting two tactical ideas already.",
        "Staring hard at that diagonal? Pick a square already.",
        "Clock is quietly ticking, waiting on your move.",
    ],
    "YANDERE_BERSERK": [
        "[shake]Hurry up.[/shake] My patience is wearing thin.",
        "Do not stall too long [pause] I already picked the sacrifice.",
        "Tick. Tock. Every second makes the kingside look softer.",
    ],
    "SLEEPY_DEREDERE": [
        "Quiet lull right here [pause] take your time.",
        "Kinda craving warm tea while you think through this one.",
        "No rush, just keeping an eye on the pawn structure.",
    ],
    "COLD_PRODIGY": [
        "Silence does not alter the evaluation.",
        "Time spent hesitating [pause] only lowers accuracy.",
        "An empty clock says nothing. Make your decision.",
        "Hesitation is just fear disguised as calculation.",
    ],
}

IDLE_CHATTER_BANK_VI: dict[str, list[str]] = {
    "TRICKSTER": [
        "Vẫn đang tính sâu hay đứng hình luôn rồi?",
        "Cứ thong thả [pause] mình đang nhắm sẵn hai nhánh phản đòn rồi.",
        "Nhìn kỹ đường chéo đó thế, chọn nước đi nào.",
        "Đồng hồ vẫn chạy đều đấy nhé.",
    ],
    "YANDERE_BERSERK": [
        "[shake]Nhanh tay lên chút.[/shake] Chờ hơi sốt ruột rồi.",
        "Đừng câu giờ lâu quá [pause] nước tấn công chọn sẵn rồi.",
        "Cứ do dự mãi là cánh Vua hở thêm đấy.",
    ],
    "SLEEPY_DEREDERE": [
        "Nhịp ván cờ êm ghê [pause] cứ từ từ tính.",
        "Ngồi chờ chút làm ngụm trà cho tỉnh táo.",
        "Không vội đâu, tranh thủ soi lại cấu trúc Tốt.",
    ],
    "COLD_PRODIGY": [
        "Im lặng không làm thay đổi thế cờ.",
        "Suy nghĩ quá lâu [pause] chỉ làm tăng sai số.",
        "Chiếc đồng hồ không chờ đợi. Hãy chọn nước đi.",
    ],
}

ARROW_BANTER_BANK_EN: dict[str, list[str]] = {
    "TRICKSTER": ["See this arrow? Watch that diagonal.", "Just sketched an idea [pause] keep an eye on it."],
    "YANDERE_BERSERK": ["[shake]Look at that arrow.[/shake] Target locked right there.", "Right on that square. Defend it if you can."],
    "SLEEPY_DEREDERE": ["Drew a quick arrow so the plan stays clear."],
    "COLD_PRODIGY": ["Note the marked line. It is the critical axis."],
}

ARROW_BANTER_BANK_VI: dict[str, list[str]] = {
    "TRICKSTER": ["Thấy mũi tên này không? Để ý đường chéo đó.", "Vẽ nhanh ý đồ [pause] xem cản kiểu gì nhé."],
    "YANDERE_BERSERK": ["[shake]Nhìn mũi tên đó đi.[/shake] Khóa đúng mục tiêu rồi.", "Đúng ô này đấy, đỡ được thì đỡ."],
    "SLEEPY_DEREDERE": ["Vẽ tạm mũi tên nhỏ cho dễ nhìn hướng đi."],
    "COLD_PRODIGY": ["Chú ý đường vừa đánh dấu. Đó là trục chính."],
}


def format_arrow_drawn_tag(arrows: Optional[list[tuple[str, str]]]) -> str:
    if not arrows:
        return ""
    f_sq, t_sq = str(arrows[0][0] or "").strip().lower(), str(arrows[0][1] or "").strip().lower()
    if len(f_sq) == 2 and len(t_sq) == 2 and f_sq != t_sq:
        return f"[ARROW_DRAWN: {f_sq}->{t_sq}]"
    return ""


def pick_idle_chatter_line(
    facet: str = "TRICKSTER",
    lang: str = "en",
    recent_lines: Optional[list[str]] = None,
    affinity: float = 0.0,
    is_late_night: bool = False,
    arrow_tag: str = "",
) -> str:
    f_key = str(facet or "TRICKSTER").upper()
    if f_key not in IDLE_CHATTER_BANK_EN:
        f_key = "TRICKSTER"
    is_vi = str(lang or "en").lower() == "vi"
    recent_set = {str(x or "").strip().lower() for x in (recent_lines or [])}

    if arrow_tag:
        src_arrow = (ARROW_BANTER_BANK_VI if is_vi else ARROW_BANTER_BANK_EN)[f_key]
        fresh_a = [x for x in src_arrow if x.strip().lower() not in recent_set]
        pool_a = fresh_a or src_arrow
        return random.choice(pool_a)

    pool = list((IDLE_CHATTER_BANK_VI if is_vi else IDLE_CHATTER_BANK_EN)[f_key])
    if is_late_night and f_key != "COLD_PRODIGY":
        pool.append(
            "Khuya rồi đấy, đánh nốt ván này rồi nghỉ sớm nhé."
            if is_vi
            else "Getting late, wrap this game up and get some sleep."
        )
    if float(affinity or 0.0) >= 40.0 and f_key != "COLD_PRODIGY":
        pool.append(
            "Quen nhịp đánh của nhau rồi [pause] đánh ván này cuốn phết."
            if is_vi
            else "Used to your style now [pause] makes these games way more fun."
        )
    fresh = [x for x in pool if x.strip().lower() not in recent_set]
    return random.choice(fresh or pool)


# ==============================================================================
# v4.6 / v5: WEAKNESS & GRUDGE PUZZLES (SQLite user_version = 5, LRU 120)
# ==============================================================================

WEAKNESS_MOTIFS: tuple[str, ...] = (
    "HUNG_PIECE",
    "MISSED_FORK_OR_PIN",
    "BACK_RANK_WEAKNESS",
    "GREEDY_PAWN_GRAB",
    "KING_SAFETY_COLLAPSE",
    "TIME_SCRAMBLE_BLUNDER",
)
WEAKNESS_PUZZLES_MAX_LRU = 120
EBBINGHAUS_STAGES_DAYS: tuple[int, ...] = (1, 3, 7, 14)

GRUDGE_ROAST_LINES_VI: dict[str, list[str]] = {
    "HUNG_PIECE": [
        "Lại treo quân ngay chỗ hở này rồi, nhớ để ý kỹ hơn nhé.",
        "Đúng lỗi cũ từ ván trước luôn, kiểm tra quân không có bảo vệ đã.",
    ],
    "MISSED_FORK_OR_PIN": [
        "Lại dính bắt đôi với ghim rồi, trước khi đi ngó lại đường chéo chút.",
        "Vẫn đúng điểm mù chiến thuật hôm trước chưa sửa đâu đấy.",
    ],
    "BACK_RANK_WEAKNESS": [
        "Hàng ngang cuối lại kẹt cứng rồi, mở ô thở cho Vua sớm đi.",
        "Vua không có chỗ thoát hàng 8, bị chiếu ngang là xong ngay.",
    ],
    "GREEDY_PAWN_GRAB": [
        "Lại tham ăn con Tốt lẻ rồi, y hệt ván trước chưa chừa à?",
        "Tốt cánh đó có độc mà, ăn xong mất hết nhịp phát triển.",
    ],
    "KING_SAFETY_COLLAPSE": [
        "Vua lại đứng giữa bàn cờ quá lâu rồi, nhập thành sớm cho đỡ toang.",
        "Phá khiên Tốt trước mặt Vua thế này thì khó đỡ lắm.",
    ],
    "TIME_SCRAMBLE_BLUNDER": [
        "Cạn giờ lại bấm vội rồi, dưới 15 giây giữ tay thật chắc nhé.",
        "Áp lực đồng hồ làm rớt nước nữa rồi, lần này nhìn kỹ hơn đi.",
    ],
}

GRUDGE_ROAST_LINES_EN: dict[str, list[str]] = {
    "HUNG_PIECE": [
        "Hanging another piece right there—check undefended squares first.",
        "Same mistake as last game, keep everything protected.",
    ],
    "MISSED_FORK_OR_PIN": [
        "Walked into the fork/pin pattern again. Scan diagonals first.",
        "Same tactical blind spot showed up twice.",
    ],
    "BACK_RANK_WEAKNESS": [
        "Back rank is sealed shut again. Give your king some luft.",
        "No escape square on the back rank—easy target.",
    ],
    "GREEDY_PAWN_GRAB": [
        "Grabbing that side pawn again? Same habit as last game.",
        "That pawn eats too much tempo—develop first instead.",
    ],
    "KING_SAFETY_COLLAPSE": [
        "King stayed stuck in the center too long again. Castle earlier.",
        "Opening the pawn shield in front of your king makes defense rough.",
    ],
    "TIME_SCRAMBLE_BLUNDER": [
        "Low clock rushed your click again. Stay steady under 15 seconds.",
        "Clock pressure cost another move—keep it simple next time.",
    ],
}


def pick_grudge_roast_line(motif_tag: str, lang: str = "vi", rng: Optional[random.Random] = None) -> str:
    m_key = str(motif_tag or "HUNG_PIECE").strip().upper()
    if m_key not in WEAKNESS_MOTIFS:
        m_key = "HUNG_PIECE"
    bank = GRUDGE_ROAST_LINES_VI if str(lang or "vi").lower() == "vi" else GRUDGE_ROAST_LINES_EN
    pool = bank.get(m_key, bank["HUNG_PIECE"])
    r = rng if rng is not None else random
    return pool[int(r.random() * len(pool)) % len(pool)]


def compute_ebbinghaus_next_due(current_stage: int, solved: bool, now_ts: int) -> tuple[int, int]:
    """
    Returns (next_stage, next_due_ts):
    - solved: increments stage (0->1: +1d, 1->2: +3d, 2->3: +7d, 3->4: +14d, cap 4)
    - failed: resets stage = 0 (due immediately / +0s)
    """
    if not solved:
        return 0, int(now_ts)
    stage_idx = max(0, min(len(EBBINGHAUS_STAGES_DAYS) - 1, int(current_stage)))
    next_stage = min(len(EBBINGHAUS_STAGES_DAYS), int(current_stage) + 1)
    delay_sec = EBBINGHAUS_STAGES_DAYS[stage_idx] * 86400
    return next_stage, int(now_ts) + delay_sec


def ensure_relational_schema_v5(cursor: sqlite3.Cursor) -> None:
    """Safe idempotent migration v0..v4 -> v5 without losing existing data."""
    ensure_relational_schema_v4(cursor)
    _sqlite_ensure_col(cursor, "player_relationships", "weakness_profile_json", "TEXT DEFAULT '{}'")
    cursor.execute(
        "CREATE TABLE IF NOT EXISTS weakness_puzzles ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "player_id TEXT DEFAULT 'local_player', "
        "fen_before TEXT NOT NULL, "
        "player_blunder_uci TEXT NOT NULL, "
        "best_solution_pv TEXT DEFAULT '', "
        "motif_tag TEXT NOT NULL, "
        "phase TEXT DEFAULT 'middlegame', "
        "eval_drop_cp INTEGER DEFAULT 0, "
        "ebbinghaus_stage INTEGER DEFAULT 0, "
        "next_due_ts INTEGER DEFAULT 0, "
        "solved_count INTEGER DEFAULT 0, "
        "fail_count INTEGER DEFAULT 0, "
        "created_ts INTEGER DEFAULT 0)"
    )


def _normalize_weakness_profile(raw: Any) -> dict[str, int]:
    out = {m: 0 for m in WEAKNESS_MOTIFS}
    if isinstance(raw, dict):
        for m in WEAKNESS_MOTIFS:
            try:
                out[m] = max(0, int(raw.get(m, 0) or 0))
            except Exception:
                out[m] = 0
    return out


def db_get_weakness_profile(conn: sqlite3.Connection, player_id: str = DEFAULT_OPPONENT_ID) -> dict[str, int]:
    ensure_relational_schema_v5(conn.cursor())
    opp = normalize_opponent_id(player_id)
    row = conn.execute(
        "SELECT weakness_profile_json FROM player_relationships WHERE opponent_id=?",
        (opp,),
    ).fetchone()
    if not row or not row[0]:
        return {m: 0 for m in WEAKNESS_MOTIFS}
    try:
        parsed = json.loads(row[0])
    except Exception:
        parsed = {}
    return _normalize_weakness_profile(parsed)


def db_record_weakness_puzzle(
    conn: sqlite3.Connection,
    *,
    player_id: str = DEFAULT_OPPONENT_ID,
    fen_before: str,
    player_blunder_uci: str,
    best_solution_pv: str,
    motif_tag: str,
    phase: str = "middlegame",
    eval_drop_cp: int = 180,
    now_ts: Optional[int] = None,
    max_lru: int = WEAKNESS_PUZZLES_MAX_LRU,
) -> dict[str, Any]:
    ensure_relational_schema_v5(conn.cursor())
    opp = normalize_opponent_id(player_id)
    m_key = str(motif_tag or "HUNG_PIECE").strip().upper()
    if m_key not in WEAKNESS_MOTIFS:
        m_key = "HUNG_PIECE"
    ts = int(time.time() if now_ts is None else now_ts)
    fen_clean = str(fen_before or "").strip()
    blunder_clean = str(player_blunder_uci or "").strip().lower()
    pv_clean = str(best_solution_pv or "").strip()
    phase_clean = str(phase or "middlegame").strip().lower()
    drop_i = max(0, int(round(eval_drop_cp)))

    # Ensure player_relationships row exists and bump motif frequency
    cur_rel = conn.execute(
        "SELECT weakness_profile_json FROM player_relationships WHERE opponent_id=?",
        (opp,),
    ).fetchone()
    if not cur_rel:
        prof = {m: 0 for m in WEAKNESS_MOTIFS}
        prof[m_key] = 1
        conn.execute(
            "INSERT INTO player_relationships (opponent_id, weakness_profile_json, updated_ts) VALUES (?,?,?)",
            (opp, json.dumps(prof, ensure_ascii=False), float(ts)),
        )
    else:
        try:
            prof = _normalize_weakness_profile(json.loads(cur_rel[0] or "{}"))
        except Exception:
            prof = {m: 0 for m in WEAKNESS_MOTIFS}
        prof[m_key] = prof.get(m_key, 0) + 1
        conn.execute(
            "UPDATE player_relationships SET weakness_profile_json=?, updated_ts=? WHERE opponent_id=?",
            (json.dumps(prof, ensure_ascii=False), float(ts), opp),
        )

    cur = conn.execute(
        "INSERT INTO weakness_puzzles "
        "(player_id, fen_before, player_blunder_uci, best_solution_pv, motif_tag, phase, "
        "eval_drop_cp, ebbinghaus_stage, next_due_ts, solved_count, fail_count, created_ts) "
        "VALUES (?,?,?,?,?,?,?,0,?,0,0,?)",
        (opp, fen_clean, blunder_clean, pv_clean, m_key, phase_clean, drop_i, ts, ts),
    )
    new_id = int(cur.lastrowid or 0)

    cap = max(1, int(max_lru or WEAKNESS_PUZZLES_MAX_LRU))
    conn.execute(
        "DELETE FROM weakness_puzzles WHERE id NOT IN ("
        "SELECT id FROM weakness_puzzles ORDER BY eval_drop_cp DESC, created_ts DESC, id DESC LIMIT ?)",
        (cap,),
    )
    conn.commit()
    return {
        "id": new_id,
        "player_id": opp,
        "fen_before": fen_clean,
        "player_blunder_uci": blunder_clean,
        "best_solution_pv": pv_clean,
        "motif_tag": m_key,
        "phase": phase_clean,
        "eval_drop_cp": drop_i,
        "ebbinghaus_stage": 0,
        "next_due_ts": ts,
        "solved_count": 0,
        "fail_count": 0,
        "created_ts": ts,
    }


def db_list_due_weakness_puzzles(
    conn: sqlite3.Connection,
    player_id: str = DEFAULT_OPPONENT_ID,
    *,
    now_ts: Optional[int] = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    ensure_relational_schema_v5(conn.cursor())
    opp = normalize_opponent_id(player_id)
    ts = int(time.time() if now_ts is None else now_ts)
    rows = conn.execute(
        "SELECT id, player_id, fen_before, player_blunder_uci, best_solution_pv, motif_tag, phase, "
        "eval_drop_cp, ebbinghaus_stage, next_due_ts, solved_count, fail_count, created_ts "
        "FROM weakness_puzzles WHERE player_id=? AND next_due_ts <= ? "
        "ORDER BY next_due_ts ASC, eval_drop_cp DESC, id DESC LIMIT ?",
        (opp, ts, max(1, int(limit))),
    ).fetchall()
    return [
        {
            "id": int(r[0]),
            "player_id": str(r[1]),
            "fen_before": str(r[2]),
            "player_blunder_uci": str(r[3]),
            "best_solution_pv": str(r[4]),
            "motif_tag": str(r[5]),
            "phase": str(r[6]),
            "eval_drop_cp": int(r[7] or 0),
            "ebbinghaus_stage": int(r[8] or 0),
            "next_due_ts": int(r[9] or 0),
            "solved_count": int(r[10] or 0),
            "fail_count": int(r[11] or 0),
            "created_ts": int(r[12] or 0),
        }
        for r in rows
    ]


def db_grade_weakness_puzzle(
    conn: sqlite3.Connection,
    puzzle_id: int,
    solved: bool,
    *,
    now_ts: Optional[int] = None,
    lang: str = "vi",
) -> Optional[dict[str, Any]]:
    ensure_relational_schema_v5(conn.cursor())
    ts = int(time.time() if now_ts is None else now_ts)
    row = conn.execute(
        "SELECT id, player_id, fen_before, player_blunder_uci, best_solution_pv, motif_tag, phase, "
        "eval_drop_cp, ebbinghaus_stage, next_due_ts, solved_count, fail_count, created_ts "
        "FROM weakness_puzzles WHERE id=?",
        (int(puzzle_id),),
    ).fetchone()
    if not row:
        return None
    opp = str(row[1] or DEFAULT_OPPONENT_ID)
    motif_tag = str(row[5] or "HUNG_PIECE")
    cur_stage = int(row[8] or 0)
    solved_cnt = int(row[10] or 0)
    fail_cnt = int(row[11] or 0)

    next_stage, next_due = compute_ebbinghaus_next_due(cur_stage, bool(solved), ts)
    if solved:
        solved_cnt += 1
        rel = db_get_relationship(conn, opp)
        rel["respect"] = clamp_respect(rel["respect"] + 3.0)
        rel["affinity"] = clamp_affinity(rel["affinity"] + 2.0)
        rel["updated_ts"] = float(ts)
        _db_upsert_relationship(conn, rel)
        roast = ""
    else:
        fail_cnt += 1
        roast = pick_grudge_roast_line(motif_tag, lang=lang)

    conn.execute(
        "UPDATE weakness_puzzles SET ebbinghaus_stage=?, next_due_ts=?, solved_count=?, fail_count=? WHERE id=?",
        (next_stage, next_due, solved_cnt, fail_cnt, int(puzzle_id)),
    )
    conn.commit()
    return {
        "id": int(row[0]),
        "player_id": opp,
        "motif_tag": motif_tag,
        "ebbinghaus_stage": next_stage,
        "next_due_ts": next_due,
        "solved_count": solved_cnt,
        "fail_count": fail_cnt,
        "solved": bool(solved),
        "roast": roast,
    }


def build_chained_pv_arrows(
    board: Any,
    seed_pv_uci: Optional[list[str]] = None,
    *,
    max_plies: int = 6,
    facet: str = FACET_TRICKSTER,
) -> dict[str, Any]:
    """
    Build a coherent 4-6 ply connected variation chain (alternating our move ->
    opponent reply -> follow-up) plus focal target circle squares for Desktop
    BoardCanvasOverlay so desktop matches Web streamer-style calculation arrows.
    """
    cap = max(4, min(6, int(max_plies or 6)))
    if board is None:
        return {"arrows": [], "circles": [], "summary_san": ""}
    arrows: list[dict[str, Any]] = []
    circles: list[dict[str, str]] = []
    sans: list[str] = []
    seeds = [str(u or "").strip().lower() for u in (seed_pv_uci or []) if str(u or "").strip()]
    sim = board.copy(stack=False)
    our_turn = sim.turn
    seen_undir: dict[str, int] = {}

    for ply in range(cap):
        if sim.is_game_over():
            break
        chosen = None
        if ply < len(seeds):
            try:
                import chess  # type: ignore
                mv_c = chess.Move.from_uci(seeds[ply])
                if mv_c in sim.legal_moves:
                    chosen = mv_c
            except Exception:
                chosen = None
        if chosen is None:
            chosen = _heuristic_pick_reply(sim)
        if chosen is None:
            break
        is_us = sim.turn == our_turn
        try:
            san = sim.san(chosen)
        except Exception:
            san = chosen.uci()
        uci = chosen.uci()
        from_sq = uci[:2]
        to_sq = uci[2:4]
        is_cap = bool(sim.is_capture(chosen))
        sim.push(chosen)
        is_chk = bool(sim.is_check())
        key = "-".join(sorted((from_sq, to_sq)))
        occ = seen_undir.get(key, 0)
        seen_undir[key] = occ + 1
        curve_off = 0 if occ == 0 else (22 if occ % 2 == 1 else -22)
        if is_us:
            color = "#EF4444" if (facet == FACET_YANDERE_BERSERK or is_chk) else "#F59E0B"
            dashed = False
        else:
            color = "#FB7185"
            dashed = True
        arrows.append({
            "move": chosen,
            "from": from_sq,
            "to": to_sq,
            "side": "shiro" if is_us else "opponent",
            "step": ply + 1,
            "san": san,
            "color": color,
            "dashed": dashed,
            "is_capture": is_cap,
            "is_check": is_chk,
            "curve_offset": curve_off,
        })
        sans.append(san)

    if arrows:
        circles.append({"sq": arrows[0]["to"], "color": arrows[0]["color"], "kind": "target"})
        last_to = arrows[-1]["to"]
        if last_to != arrows[0]["to"]:
            circles.append({"sq": last_to, "color": "#FB7185", "kind": "threat"})
    return {
        "arrows": arrows,
        "circles": circles,
        "summary_san": " → ".join(sans),
    }





