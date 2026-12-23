# -*- coding: utf-8 -*-
"""Unit tests for shiro_facets_plan.py & compact <220 token Qwen4 prompt ceiling."""

import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dataclasses import dataclass
import random
import re
import unittest

import shiro_facets_plan as sfp
import shiro_nim_client as snc


@dataclass
class _FakePiece:
    sym: str

    def symbol(self) -> str:
        return self.sym


@dataclass(frozen=True)
class _FakeMove:
    from_square: int
    to_square: int
    _uci: str
    _san: str
    is_cap: bool = False
    is_chk: bool = False
    is_cst: bool = False

    def uci(self) -> str:
        return self._uci


class _FakeBoard:
    """Minimal duck-typed board so unit tests run without python-chess installed."""

    def __init__(self, moves: list[_FakeMove], ply: int = 0):
        self._moves = list(moves)
        self.move_stack: list[_FakeMove] = []
        self._ply = ply

    @property
    def legal_moves(self):
        return list(self._moves)

    def copy(self, stack: bool = False):
        b = _FakeBoard(self._moves, self._ply)
        if stack:
            b.move_stack = list(self.move_stack)
        return b

    def piece_at(self, sq: int):
        return _FakePiece("N" if sq % 2 == 0 else "P")

    def is_capture(self, mv: _FakeMove) -> bool:
        return mv.is_cap

    def is_en_passant(self, mv: _FakeMove) -> bool:
        return False

    def is_castling(self, mv: _FakeMove) -> bool:
        return mv.is_cst

    def gives_check(self, mv: _FakeMove) -> bool:
        return mv.is_chk

    def san(self, mv: _FakeMove) -> str:
        return mv._san

    def push(self, mv: _FakeMove) -> None:
        self.move_stack.append(mv)
        self._ply += 1

    def is_check(self) -> bool:
        return bool(self.move_stack and self.move_stack[-1].is_chk)

    def is_game_over(self) -> bool:
        return False


class TestShiroFacetsPlan(unittest.TestCase):
    def test_greedy_short_plan_capped_at_3_plies(self):
        m1 = _FakeMove(12, 28, "e2e4", "e4")
        m2 = _FakeMove(52, 36, "e7e5", "e5")
        m3 = _FakeMove(6, 21, "g1f3", "Nf3")
        board = _FakeBoard([m1, m2, m3])
        plan = sfp.build_greedy_short_plan(
            board,
            m1,
            max_ply=12,  # attempt to exceed cap
            current_eval=0.4,
            move_history_uci=["d2d4", "d7d5"],
        )
        self.assertEqual(len(plan.steps), sfp.MAX_PLAN_PLY)
        self.assertEqual([s.side for s in plan.steps], ["bot", "opp", "bot"])
        self.assertEqual(plan.move_history_uci, ["d2d4", "d7d5"])

    def test_opportunity_override_drops_old_plan(self):
        m1 = _FakeMove(12, 28, "e2e4", "e4")
        m2 = _FakeMove(52, 36, "e7e5", "e5")
        plan = sfp.build_greedy_short_plan(_FakeBoard([m1, m2]), m1, max_ply=3, current_eval=0.2)
        res = sfp.evaluate_plan_continuity(
            plan,
            opp_move_uci=plan.expected_opp_uci,
            is_followup_legal=True,
            followup_eval=8.5,
            opp_eval_jump=0.0,
            opp_hung_major=True,
        )
        self.assertEqual(res["status"], "OPPORTUNITY_OVERRIDE")
        self.assertFalse(res["keep_plan"])
        self.assertEqual(res["extra_pause_s"], 0.0)

    def test_disrupted_pause_and_snap_tempo(self):
        m1 = _FakeMove(12, 28, "e2e4", "e4")
        m2 = _FakeMove(52, 36, "e7e5", "e5")
        plan = sfp.build_greedy_short_plan(_FakeBoard([m1, m2]), m1, max_ply=3, current_eval=0.5)
        disrupted = sfp.evaluate_plan_continuity(
            plan,
            opp_move_uci="a7a6",
            is_followup_legal=True,
            followup_eval=0.5,
            opp_eval_jump=0.0,
            rng=random.Random(1),
        )
        self.assertEqual(disrupted["status"], "DISRUPTED")
        self.assertGreaterEqual(disrupted["extra_pause_s"], sfp.PLAN_DISRUPTED_PAUSE_MIN_S)
        self.assertLessEqual(disrupted["extra_pause_s"], sfp.PLAN_DISRUPTED_PAUSE_MAX_S)

        snap = sfp.evaluate_plan_continuity(
            plan,
            opp_move_uci=plan.expected_opp_uci,
            is_followup_legal=True,
            followup_eval=0.4,
            opp_eval_jump=0.0,
        )
        self.assertEqual(snap["status"], "SNAP")
        self.assertTrue(snap["keep_plan"])
        self.assertLess(snap["tempo_mult"], 0.8)

    def test_hysteresis_lock_and_yandere_spike_bypass(self):
        ctrl = sfp.FacetController("TRICKSTER", min_hold_moves=sfp.FACET_HYSTERESIS_MOVES)
        self.assertEqual(ctrl.update(cortisol=0.2, hour=14, daily_seed=0.5)["facet"], "TRICKSTER")
        for _ in range(3):
            st = ctrl.update(cortisol=0.95, hour=14, daily_seed=0.5)
            self.assertEqual(st["facet"], "TRICKSTER")
        st_switch = ctrl.update(cortisol=0.95, hour=14, daily_seed=0.5)
        self.assertEqual(st_switch["facet"], "COLD_PRODIGY")
        self.assertTrue(st_switch["switched"])
        # Emergency Spike bypasses lock immediately
        st_spike = ctrl.update(yandere_spike=True, cortisol=0.95, hour=14, daily_seed=0.5)
        self.assertEqual(st_spike["facet"], "YANDERE_BERSERK")
        self.assertTrue(st_spike["bypassed_lock"])

    def test_cold_prodigy_strips_all_emojis_and_cute_chars(self):
        raw = "Solid move~ ♡ ☆ ㅠㅠ 🔪 😈 Nice tempo!"
        cleaned = sfp.sanitize_facet_text(raw, "COLD_PRODIGY")
        self.assertIsNone(re.search(r"[~♡♥☆★♪♫♬ㅠㅠㅜㅜ🔪😈]", cleaned))
        for status in ("NONE", "SNAP", "DISRUPTED", "OPPORTUNITY_OVERRIDE"):
            reply = snc.build_offline_shiro_reply(
                tilt=8.5,
                is_move_context=True,
                facet="COLD_PRODIGY",
                plan_status=status,
                chat_language="en",
                rng=random.Random(2),
            )
            self.assertIsNone(re.search(r"[~♡♥☆★♪♫♬ㅠㅠㅜㅜ🔪😈🌸]", reply), f"Leaked in {reply}")

    def test_streamer_if_line_has_no_raw_uci_and_explicit_hypothetical(self):
        m1 = _FakeMove(6, 21, "g1f3", "Nf3")
        m2 = _FakeMove(52, 36, "e7e5", "e5")
        m3 = _FakeMove(21, 36, "f3e5", "Nxe5", is_cap=True, is_chk=True)
        plan = sfp.build_greedy_short_plan(
            _FakeBoard([m1, m2, m3]),
            m1,
            max_ply=3,
            reply_picker=lambda _b, side: m2 if side == "opp" else m3,
        )
        line = sfp.translate_if_line_en("Knight->f3 | cap:none", plan)
        self.assertIn("If-Plan: if opponent", line)
        self.assertIsNone(re.search(r"\b[a-h][1-8][a-h][1-8]\b", line, re.I))

    def test_qwen4_single_turn_prompt_under_220_tokens(self):
        payload = snc.build_shiro_payload(
            tilt=2.0,
            confidence=6.0,
            fatigue=1.0,
            eval_text="+0.8",
            facet="TRICKSTER",
            plan_status="SNAP",
            board_fact="Knight->f3 | cap:none | check:none | tactic:none",
            if_line="Move: Knight moves. If-Plan: if opponent Pawn moves, then Bishop moves.",
            user_message="why did you play that?",
            chat_language="en",
        )
        toks = snc.estimate_payload_tokens(payload)
        self.assertLess(toks, sfp.SINGLE_TURN_TOKEN_CEILING, f"Got {toks} tokens")

        history = [{"role": "user" if i % 2 == 0 else "assistant", "content": "x" * 140} for i in range(6)]
        multi = snc.build_shiro_payload(
            tilt=4.0,
            confidence=5.0,
            fatigue=3.0,
            eval_text="-0.4",
            facet="COLD_PRODIGY",
            plan_status="DISRUPTED",
            event_flag="SWEET_TRAP",
            maia_trap_prob=0.38,
            eval_drop=1.9,
            memory_tier="FADING_MEMORY",
            memory_retention=0.35,
            board_fact="Bishop->c4 | cap:Pawn | check:yes | tactic:fork",
            if_line="Move: Bishop takes, check. If-Plan: if opponent King moves, then Queen takes.",
            user_message="y" * 140,
            recent_history=history,
            chat_language="en",
        )
        self.assertLessEqual(snc.estimate_payload_tokens(multi), 1150)

    def test_chess_com_trigger_hooks_cooldown_and_mini_review(self):
        ep = sfp.detect_player_move_triggers(
            san="exd6", sym="★", legal_count_before=12, move_number=10, is_en_passant=True
        )
        self.assertEqual(ep["primary"], "en_passant")
        self.assertEqual(ep["prompt_tag"], "en_passant")

        cd = sfp.ShiroReactionCooldown(min_move_gap=2, min_sec_gap=6.5)
        r1 = sfp.build_instant_coach_reaction(
            trigger="castling", sym="📖", facet="TRICKSTER", lang="en", cooldown=cd, move_number=5, now_ts=10.0
        )
        self.assertFalse(r1["throttled"])
        r2 = sfp.build_instant_coach_reaction(
            trigger="player_inaccuracy", sym="?!", facet="TRICKSTER", lang="en", cooldown=cd, move_number=6, now_ts=12.0
        )
        self.assertTrue(r2["throttled"])
        r3 = sfp.build_instant_coach_reaction(
            trigger="player_gives_check", sym="!", facet="COLD_PRODIGY", lang="en", cooldown=cd, move_number=6, now_ts=12.5
        )
        self.assertFalse(r3["throttled"])
        self.assertIsNone(re.search(r"[~♡♥☆★♪♫♬ㅠㅠㅜㅜ]", r3["bubble_text"]))

        rev = sfp.build_post_game_mini_review(
            moves=[
                {"move_number": 4, "san": "Qh5", "sym": "!!", "ep_loss": 0.0, "cp_loss": 0.0, "accuracy": 99, "is_white": True},
                {"move_number": 4, "san": "g6", "sym": "??", "ep_loss": 0.44, "cp_loss": 6.5, "accuracy": 12, "is_white": False},
            ],
            player_is_white=True,
            player_outcome="win",
            player_accuracy=94.0,
            facet="COLD_PRODIGY",
            lang="en",
        )
        self.assertEqual(rev["best_moment"]["san"], "Qh5")
        self.assertEqual(rev["turning_point"]["san"], "g6")
        self.assertIsNone(re.search(r"[~♡♥☆★♪♫♬ㅠㅠㅜㅜ]", rev["summary_text"]))

        p = snc.build_shiro_payload(
            tilt=2.0,
            confidence=6.0,
            fatigue=1.0,
            eval_text="+0.8",
            facet="TRICKSTER",
            player_trigger_tag="player_check",
            chat_language="en",
        )
        self.assertIn("TRG:player_check", p["messages"][-1]["content"])
        self.assertLess(snc.estimate_payload_tokens(p), sfp.SINGLE_TURN_TOKEN_CEILING)


if __name__ == "__main__":
    unittest.main()
