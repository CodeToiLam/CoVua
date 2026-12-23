# -*- coding: utf-8 -*-
import os
import sqlite3
import sys
import tempfile
import unittest

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import shiro_facets_plan as sfp
import shiro_lichess_gate as slg
import shiro_nim_client as snc


class TestKatanaAndLocalFirst(unittest.TestCase):
    def test_dialogue_tag_parser_and_stripper(self):
        raw = "[shake]Wait![/shake] [pause] [wave]Free pawn~[/wave] [glitch]Mate in 2[/glitch]"
        stripped = sfp.strip_dialogue_tags(raw)
        self.assertEqual(stripped, "Wait! Free pawn~ Mate in 2")
        self.assertNotIn("[", stripped)

        segs = sfp.parse_dialogue_tags("[shake]Oops[/shake][pause][glitch]unclosed")
        self.assertEqual(segs[0], {"text": "Oops", "effect": "shake"})
        self.assertEqual(segs[1], {"text": "", "effect": "pause"})
        self.assertEqual(segs[2], {"text": "unclosed", "effect": "glitch"})

    def test_lichess_chat_never_leaks_katana_tags(self):
        raw = "[shake]Huge blunder![/shake] [pause] [wave]Thanks for the queen~[/wave] [glitch]gg[/glitch]"
        clean = slg.sanitize_lichess_chat(raw)
        for tok in ("[shake]", "[/shake]", "[wave]", "[/wave]", "[glitch]", "[/glitch]", "[pause]"):
            self.assertNotIn(tok, clean.lower())
        self.assertIn("Huge blunder!", clean)
        self.assertIn("Thanks for the queen~", clean)

    def test_sqlite_v4_migration_adds_gambit_history_and_tag_and_lru_80(self):
        self.assertEqual(sfp.EPISODIC_MAX_LRU, 80)
        with tempfile.TemporaryDirectory() as td:
            db_path = os.path.join(td, "legacy_v4.db")
            conn = sqlite3.connect(db_path)
            # Create older v4 schema missing gambit_history_json and gambit_tag
            conn.execute(
                "CREATE TABLE player_relationships ("
                "opponent_id TEXT PRIMARY KEY, games_played INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, "
                "losses INTEGER DEFAULT 0, draws INTEGER DEFAULT 0, streak INTEGER DEFAULT 0, "
                "affinity REAL DEFAULT 0.0, respect REAL DEFAULT 25.0, known_habits_json TEXT DEFAULT '[]', "
                "opening_counts_json TEXT DEFAULT '{}', queen_trade_opps INTEGER DEFAULT 0, "
                "queen_trade_taken INTEGER DEFAULT 0, blunder_phases_json TEXT DEFAULT '{}', updated_ts REAL DEFAULT 0.0)"
            )
            conn.execute(
                "CREATE TABLE episodic_memories ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, opponent_id TEXT DEFAULT 'local_player', "
                "opening_tag TEXT DEFAULT '', event_type TEXT DEFAULT 'game_end', summary_en TEXT DEFAULT '', "
                "salience_score REAL DEFAULT 1.0, created_at REAL DEFAULT 0.0, "
                "last_recalled_at REAL DEFAULT 0.0, last_recalled_game_key TEXT DEFAULT '')"
            )
            sfp.ensure_relational_schema_v4(conn.cursor())
            rel = sfp.db_record_game_relationship(
                conn,
                opponent_id="local_player",
                outcome="player_loss",
                opening_tag="King's Gambit Accepted",
                gambit_played=True,
                gambit_accepted=True,
            )
            self.assertEqual(rel["gambit_history"]["kings_gambit"]["seen"], 1)
            self.assertEqual(rel["gambit_history"]["kings_gambit"]["accepted"], 1)
            self.assertEqual(rel["gambit_history"]["kings_gambit"]["losses"], 1)

            lore = sfp.format_gambit_lore_block(rel, "kings_gambit")
            self.assertIn("[BOND]", lore)
            self.assertIn("[GAMBIT_LORE]", lore)
            self.assertIn("A1/D0", lore)

            # Insert 95 memories -> must prune strictly to 80
            for i in range(95):
                sfp.db_record_episodic_memory(
                    conn,
                    opponent_id="local_player",
                    opening_tag="Stafford Gambit",
                    summary_en=f"Match {i} Stafford tactic",
                    salience_score=float(1 + (i % 8)),
                    created_at=float(1000 + i),
                )
            cnt = conn.execute("SELECT COUNT(*) FROM episodic_memories").fetchone()[0]
            self.assertEqual(cnt, 80)
            row = conn.execute("SELECT gambit_tag FROM episodic_memories LIMIT 1").fetchone()
            self.assertEqual(row[0], "stafford")
            conn.close()

    def test_interrupt_affinity_delta(self):
        aff, res = sfp.apply_relational_interaction_delta(5.0, 40.0, "interrupt")
        self.assertEqual(aff, 4.0)
        self.assertEqual(res, 40.0)

    def test_pure_local_and_offline_fallback_never_calls_cloud(self):
        self.assertEqual(snc.LOCAL_TOKEN_CEILING, 380)
        self.assertEqual(snc.LOCAL_PROBE_TIMEOUT_SEC, 0.25)
        self.assertEqual(snc.normalize_llm_provider("auto"), "local")
        self.assertEqual(snc.normalize_llm_provider("nim_cloud"), "offline")

        called = {"cloud": 0, "local": 0}

        def fake_probe_down(_url, _model, _timeout):
            return {"ok": False, "model": "", "latency_ms": 250.0, "reason": "timeout"}

        def fake_cloud(**_kwargs):
            called["cloud"] += 1
            return {"text": "Cloud reply", "used_llm": True, "provider": "nim_cloud"}

        # Even when local is down, Pure Local mode MUST drop to Dynamic Offline Fallback (never touch cloud!)
        res_down = snc.stream_hybrid_shiro_thought(
            api_key="dummy-key",
            payload={"messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]},
            provider="local",
            offline_fallback_text="[wave]Offline banter~[/wave]",
            probe_fn=fake_probe_down,
            cloud_stream_fn=fake_cloud,
        )
        self.assertFalse(res_down["used_llm"])
        self.assertEqual(res_down["provider"], "offline")
        self.assertEqual(called["cloud"], 0)

        res_off = snc.stream_hybrid_shiro_thought(
            api_key="dummy-key",
            payload={"messages": []},
            provider="offline",
            offline_fallback_text="[shake]Offline line[/shake]",
            probe_fn=fake_probe_down,
            cloud_stream_fn=fake_cloud,
        )
        self.assertFalse(res_off["used_llm"])
        self.assertEqual(res_off["provider"], "offline")
        self.assertEqual(called["cloud"], 0)

        def fake_probe_up(_url, _model, _timeout):
            return {"ok": True, "model": "qwen3.5:4b", "latency_ms": 12.0, "reason": ""}

        def fake_local(**_kwargs):
            called["local"] += 1
            return {"text": "Local reply", "used_llm": True, "provider": "local"}

        res_loc = snc.stream_hybrid_shiro_thought(
            api_key="dummy-key",
            payload={"messages": [{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}]},
            provider="local",
            probe_fn=fake_probe_up,
            local_stream_fn=fake_local,
            cloud_stream_fn=fake_cloud,
        )
        self.assertEqual(res_loc["provider"], "local")
        self.assertEqual(called["local"], 1)
        self.assertEqual(called["cloud"], 0)

    def test_sketch_intent_arrows_finally_right_up_and_safety_locks(self):
        import threading
        import types
        from unittest import mock

        overrides = {}
        try:
            import chess  # noqa: F401
        except ModuleNotFoundError:
            fake_engine = types.SimpleNamespace(SimpleEngine=object, Limit=object)

            class _FakeMove:
                @staticmethod
                def from_uci(u):
                    return u

            fake_chess = types.SimpleNamespace(
                Move=_FakeMove,
                Board=object,
                parse_square=lambda s: s,
                engine=fake_engine,
            )
            overrides["chess"] = fake_chess
            overrides["chess.engine"] = fake_engine
        try:
            import human_logic  # noqa: F401
        except ModuleNotFoundError:
            overrides["human_logic"] = types.SimpleNamespace(
                HumanLogicEngine=object,
                HumanDecision=object,
            )

        with mock.patch.dict(sys.modules, overrides):
            sys.modules.pop("local_upgrade_bridge", None)
            import local_upgrade_bridge as lub
            self._run_sketch_intent_arrow_assertions(lub, threading)

    def _run_sketch_intent_arrow_assertions(self, lub, threading):

        roi = {"left": 100, "top": 100, "width": 800, "height": 800}

        class FakePlayer:
            _mouse_lock = threading.Lock()
            events = []
            fail_on_drag = False
            abort_during_drag = False

            @classmethod
            def square_to_screen_xy(cls, _sq, _roi, _flipped, jitter=0.0):
                return (300, 300)

            @classmethod
            def _send_mouse_input(cls, flag):
                cls.events.append(flag)

            @classmethod
            def smooth_move_to(cls, _x, _y, _dur, abort_check=None, **_kwargs):
                if cls.fail_on_drag and lub.MOUSEEVENTF_RIGHTDOWN in cls.events:
                    raise RuntimeError("Simulated mouse exception during drag")
                if cls.abort_during_drag and lub.MOUSEEVENTF_RIGHTDOWN in cls.events:
                    return False
                return True

        # 1) Lichess Bot Gate active -> hard blocked!
        ok_g, reason_g, _ = lub.sketch_intent_arrows(
            FakePlayer, [("e2", "e4")], roi, False, secs_left=120.0, lichess_gate_enabled=True, allow_non_nt_for_test=True
        )
        self.assertFalse(ok_g)
        self.assertEqual(reason_g, "blocked_lichess_gate_active")

        # 2) Low clock (<45s) -> auto disabled!
        ok_c, reason_c, _ = lub.sketch_intent_arrows(
            FakePlayer, [("e2", "e4")], roi, False, secs_left=30.0, allow_non_nt_for_test=True
        )
        self.assertFalse(ok_c)
        self.assertEqual(reason_c, "low_clock_auto_disabled")

        # 3) Abort during drag -> rightUp MUST still fire!
        FakePlayer.events = []
        FakePlayer.abort_during_drag = True
        ok_a, reason_a, _ = lub.sketch_intent_arrows(
            FakePlayer, [("e2", "e4")], roi, False, secs_left=120.0, allow_non_nt_for_test=True
        )
        self.assertFalse(ok_a)
        self.assertEqual(reason_a, "aborted_during_right_drag")
        self.assertEqual(FakePlayer.events, [lub.MOUSEEVENTF_RIGHTDOWN, lub.MOUSEEVENTF_RIGHTUP])

        # 4) Exception during drag -> rightUp MUST STILL fire via finally!
        FakePlayer.events = []
        FakePlayer.abort_during_drag = False
        FakePlayer.fail_on_drag = True
        with self.assertRaises(RuntimeError):
            lub.sketch_intent_arrows(
                FakePlayer, [("e2", "e4")], roi, False, secs_left=120.0, allow_non_nt_for_test=True
            )
        self.assertEqual(FakePlayer.events, [lub.MOUSEEVENTF_RIGHTDOWN, lub.MOUSEEVENTF_RIGHTUP])

        # 5) Normal draw -> returns [ARROW_DRAWN: e2->e4]
        FakePlayer.events = []
        FakePlayer.fail_on_drag = False
        ok_ok, reason_ok, tag = lub.sketch_intent_arrows(
            FakePlayer, [("e2", "e4")], roi, False, secs_left=120.0, allow_non_nt_for_test=True
        )
        self.assertTrue(ok_ok)
        self.assertEqual(reason_ok, "sketched")
        self.assertEqual(tag, "[ARROW_DRAWN: e2->e4]")
        self.assertEqual(FakePlayer.events, [lub.MOUSEEVENTF_RIGHTDOWN, lub.MOUSEEVENTF_RIGHTUP])

    def test_idle_chatter_and_arrow_tag_helpers(self):
        self.assertEqual(sfp.format_arrow_drawn_tag([("e4", "f7")]), "[ARROW_DRAWN: e4->f7]")
        all_t = sfp.IDLE_CHATTER_BANK_EN["TRICKSTER"]
        recent = all_t[:-1]
        picked = sfp.pick_idle_chatter_line("TRICKSTER", "en", recent_lines=recent)
        self.assertEqual(picked, all_t[-1])
        cold = sfp.pick_idle_chatter_line("COLD_PRODIGY", "en", is_late_night=True, affinity=80.0)
        self.assertNotIn("♡", cold)


if __name__ == "__main__":
    unittest.main()
