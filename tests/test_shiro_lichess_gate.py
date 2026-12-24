# -*- coding: utf-8 -*-
"""Mock unit tests for shiro_lichess_gate.py (ND-JSON, rate-limit, chat sanitize, upgrade, Homemade, UCI)."""

import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from dataclasses import dataclass
import io
import json
import unittest

import shiro_lichess_gate as slg


class _FakeLichessClient:
    """In-memory mock of LichessHttpClient recording all API calls in order."""

    def __init__(self, account_title: str = "", online_bots=None):
        self.calls: list[tuple[str, tuple, dict]] = []
        self.account_title = account_title
        self.online_bots = list(online_bots or [])
        self._ch_seq = 0

    def get_account(self):
        self.calls.append(("get_account", (), {}))
        return {"ok": True, "data": {"username": "ShiroTestBot", "title": self.account_title}}

    def upgrade_to_bot(self):
        self.calls.append(("upgrade_to_bot", (), {}))
        return {"ok": True, "data": {"ok": True}}

    def accept_challenge(self, cid: str):
        self.calls.append(("accept_challenge", (cid,), {}))
        return {"ok": True}

    def decline_challenge(self, cid: str, reason: str = "later"):
        self.calls.append(("decline_challenge", (cid,), {"reason": reason}))
        return {"ok": True}

    def send_move(self, game_id: str, uci: str, offering_draw: bool = False):
        self.calls.append(("send_move", (game_id, uci), {"offering_draw": offering_draw}))
        return {"ok": True}

    def send_chat(self, game_id: str, text: str, room: str = "player"):
        self.calls.append(("send_chat", (game_id, text), {"room": room}))
        return {"ok": True}

    def resign_game(self, game_id: str):
        self.calls.append(("resign_game", (game_id,), {}))
        return {"ok": True}

    def list_online_bots(self, nb: int = 100, stop_event=None):
        self.calls.append(("list_online_bots", (nb,), {}))
        return list(self.online_bots)

    def create_challenge(self, username: str, *, rated: bool = True, clock_limit: int = 180, clock_increment: int = 2, variant: str = "standard", color: str = "random"):
        self._ch_seq += 1
        cid = f"ch_out_{self._ch_seq}"
        self.calls.append(("create_challenge", (username,), {"rated": rated, "clock_limit": clock_limit, "clock_increment": clock_increment}))
        return {"ok": True, "data": {"challenge": {"id": cid}}}

    def cancel_challenge(self, challenge_id: str):
        self.calls.append(("cancel_challenge", (challenge_id,), {}))
        return {"ok": True}


class _FakeClock:
    def __init__(self, start: float = 100.0):
        self.t = start

    def __call__(self) -> float:
        return self.t

    def advance(self, sec: float) -> None:
        self.t += sec


class TestShiroLichessGate(unittest.TestCase):
    def test_default_off_and_ndjson_parser(self):
        self.assertFalse(slg.DEFAULT_LICHESS_GATE_ENABLED)
        self.assertIsNone(slg.parse_ndjson_line(""))
        self.assertIsNone(slg.parse_ndjson_line(b"   \n"))
        self.assertIsNone(slg.parse_ndjson_line("{not-json"))
        obj = slg.parse_ndjson_line(json.dumps({"type": "challenge", "challenge": {"id": "abc"}}))
        self.assertEqual(obj["type"], "challenge")

    def test_sanitize_chat_single_line_and_under_140_chars(self):
        raw = "Hello!\n\r\tline two   with spaces " + ("juicer " * 35)
        clean = slg.sanitize_lichess_chat(raw)
        self.assertNotIn("\n", clean)
        self.assertNotIn("\r", clean)
        self.assertNotIn("\t", clean)
        self.assertLess(len(clean), slg.MAX_LICHESS_CHAT_CHARS)
        self.assertTrue(clean.startswith("Hello! line two"))

    def test_challenge_accept_and_decline_when_busy_or_variant(self):
        std_blitz = {"type": "challenge", "challenge": {"id": "ch1", "speed": "blitz", "variant": {"key": "standard"}}}
        chess960 = {"type": "challenge", "challenge": {"id": "ch2", "speed": "rapid", "variant": {"key": "chess960"}}}

        cli = _FakeLichessClient()
        gate = slg.ShiroLichessGate(client=cli, bot_username="ShiroTestBot")

        r1 = gate.handle_event(std_blitz)
        self.assertEqual(r1["action"], "accepted")
        self.assertEqual(cli.calls[-1][0], "accept_challenge")

        r2 = gate.handle_event(chess960)
        self.assertEqual(r2["action"], "declined")
        self.assertEqual(r2["reason"], "standard")

        # Mark busy via gameStart -> next standard challenge must be politely declined ("later")
        gate.handle_event({"type": "gameStart", "game": {"gameId": "g1", "opponent": {"username": "HikaruFan"}}})
        r3 = gate.handle_event(std_blitz)
        self.assertEqual(r3["action"], "declined")
        self.assertEqual(r3["reason"], "later")

    def test_game_full_state_talk_then_move_and_opponent_tracking(self):
        cli = _FakeLichessClient()
        clock = _FakeClock(100.0)
        sleeps: list[float] = []
        seen_opponents: list[str] = []

        def _move_cb(ctx):
            seen_opponents.append(ctx["opponent_username"])
            return slg.ShiroGateDecision(
                uci="e7e5",
                comment="Ooh, 1.e4!\nLet us play something spicy~",
                planned_wait_s=1.2,
                offer_draw=True,
            )

        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            move_callback=_move_cb,
            sleep_fn=sleeps.append,
            clock_fn=clock,
        )

        # gameFull where bot is Black, no moves yet -> waiting for White
        gf = {
            "type": "gameFull",
            "id": "game1",
            "initialFen": "startpos",
            "white": {"name": "SenpaiPlayer"},
            "black": {"name": "ShiroTestBot"},
            "state": {"type": "gameState", "moves": "", "wtime": 180000, "btime": 180000, "status": "started"},
        }
        res_wait = gate.handle_game_event("game1", gf)
        self.assertEqual(res_wait["action"], "waiting_opponent")
        self.assertEqual(gate.opponent_username, "SenpaiPlayer")

        # White plays e2e4 -> now bot's turn: should send chat FIRST, sleep, then send move
        gs = {"type": "gameState", "moves": "e2e4", "wtime": 178000, "btime": 180000, "status": "started"}
        res_mv = gate.handle_game_event("game1", gs)
        self.assertEqual(res_mv["action"], "moved")
        self.assertEqual(res_mv["uci"], "e7e5")
        self.assertTrue(res_mv["offer_draw"])
        self.assertEqual(seen_opponents, ["SenpaiPlayer"])
        self.assertEqual([c[0] for c in cli.calls], ["send_chat", "send_move"])
        self.assertNotIn("\n", cli.calls[0][1][1])
        self.assertTrue(sleeps and sleeps[0] > 0.0)

        # Duplicate ply event must NOT double-move
        dup = gate.handle_game_event("game1", gs)
        self.assertEqual(dup["action"], "duplicate_ply")

    def test_low_clock_fuse_skips_wait_and_talk(self):
        cli = _FakeLichessClient()
        sleeps: list[float] = []
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            move_callback=lambda _ctx: slg.ShiroGateDecision(uci="e2e4", comment="Slow banter", planned_wait_s=3.0),
            sleep_fn=sleeps.append,
        )
        gf = {
            "type": "gameFull",
            "id": "g_low",
            "initialFen": "startpos",
            "white": {"name": "ShiroTestBot"},
            "black": {"name": "Speedy"},
            "state": {"type": "gameState", "moves": "", "wtime": 9000, "btime": 60000, "status": "started"},
        }
        res = gate.handle_game_event("g_low", gf)
        self.assertEqual(res["action"], "moved")
        self.assertEqual(res["waited_s"], 0.0)
        self.assertEqual(sleeps, [])
        self.assertEqual([c[0] for c in cli.calls], ["send_move"])

    def test_chat_line_filters_and_rate_limit(self):
        cli = _FakeLichessClient()
        clock = _FakeClock(50.0)
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            chat_callback=lambda ctx: "Nice try!\n" + ("ha " * 60),
            clock_fn=clock,
        )
        gate.opponent_username = "Rival"

        # Ignore spectator room
        r_spec = gate.handle_game_event("g1", {"type": "chatLine", "room": "spectator", "username": "Fan", "text": "hi"})
        self.assertEqual(r_spec["action"], "ignored")

        # Ignore self message
        r_self = gate.handle_game_event("g1", {"type": "chatLine", "room": "player", "username": "ShiroTestBot", "text": "hi"})
        self.assertEqual(r_self["action"], "ignored")

        # Valid opponent chat -> sends sanitized <140 char reply
        r1 = gate.handle_game_event("g1", {"type": "chatLine", "room": "player", "username": "Rival", "text": "gl hf"})
        self.assertEqual(r1["action"], "chatted")
        self.assertLess(len(r1["text"]), slg.MAX_LICHESS_CHAT_CHARS)
        self.assertNotIn("\n", r1["text"])

        # Immediate second chat (< 6s) -> rate limited!
        clock.advance(2.5)
        r2 = gate.handle_game_event("g1", {"type": "chatLine", "room": "player", "username": "Rival", "text": "hello?"})
        self.assertEqual(r2["action"], "rate_limited")

        # After 6s -> allowed again
        clock.advance(4.0)
        r3 = gate.handle_game_event("g1", {"type": "chatLine", "room": "player", "username": "Rival", "text": "rematch?"})
        self.assertEqual(r3["action"], "chatted")

    def test_resign_and_upgrade_bot_confirmation(self):
        cli_resign = _FakeLichessClient()
        gate = slg.ShiroLichessGate(
            client=cli_resign,
            bot_username="ShiroTestBot",
            move_callback=lambda _ctx: slg.ShiroGateDecision(uci="", resign=True),
        )
        gate.bot_is_white = True
        r = gate.handle_game_event("g_res", {"type": "gameState", "moves": "", "wtime": 50000, "status": "started"})
        self.assertEqual(r["action"], "resigned")
        self.assertEqual(cli_resign.calls[-1][0], "resign_game")

        already = slg.upgrade_bot_account(_FakeLichessClient(account_title="BOT"))
        self.assertTrue(already["already_bot"])

        cancelled = slg.upgrade_bot_account(_FakeLichessClient(account_title=""), input_fn=lambda _p: "NO")
        self.assertTrue(cancelled["cancelled"])

        cli_up = _FakeLichessClient(account_title="")
        ok_up = slg.upgrade_bot_account(cli_up, confirm=True)
        self.assertTrue(ok_up["upgraded"])
        self.assertEqual(cli_up.calls[-1][0], "upgrade_to_bot")

    def test_user_agent_header_and_url_helpers(self):
        cli = slg.LichessHttpClient(token="dummy_tok")
        self.assertEqual(cli._headers(stream=False)["User-Agent"], "ShiroBot/1.0")
        self.assertEqual(cli._headers(stream=True)["User-Agent"], "ShiroBot/1.0")
        self.assertEqual(slg.build_game_url("AbCdEf12"), "https://lichess.org/AbCdEf12")
        self.assertEqual(slg.format_clock_mmss(185000), "03:05")
        self.assertEqual(slg.format_clock_mmss(9000), "00:09")

    def test_lock_a_legality_and_promotion_suffix_repair(self):
        import chess

        # Pawn on a7 can promote to a8q
        board = chess.Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
        fixed, repaired = slg.ensure_legal_move_uci(board, "a7a8")
        self.assertEqual(fixed, "a7a8q")
        self.assertTrue(repaired)
        self.assertIn(chess.Move.from_uci(fixed), board.legal_moves)

        # Illegal proposed move falls back cleanly to a verified legal move
        fb_uci, fb_repaired = slg.ensure_legal_move_uci(board, "e1e8", fallback_ucis=["a7a8q"])
        self.assertEqual(fb_uci, "a7a8q")
        self.assertTrue(fb_repaired)

        # Even with no fallback list, falls back to first legal move
        any_uci, any_repaired = slg.ensure_legal_move_uci(board, "z9z9")
        self.assertTrue(any_repaired)
        self.assertIn(chess.Move.from_uci(any_uci), board.legal_moves)

    def test_lock_b_first_move_under_2s_anti_abort(self):
        cli = _FakeLichessClient()
        sleeps: list[float] = []
        clock = _FakeClock(10.0)
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            move_callback=lambda _ctx: slg.ShiroGateDecision(
                uci="e2e4",
                comment="GL HF!",
                planned_wait_s=4.2,
            ),
            sleep_fn=sleeps.append,
            clock_fn=clock,
        )
        gf = {
            "type": "gameFull",
            "id": "g_first",
            "initialFen": "startpos",
            "white": {"name": "ShiroTestBot"},
            "black": {"name": "Op"},
            "state": {"type": "gameState", "moves": "", "wtime": 180000, "btime": 180000, "status": "started"},
        }
        r1 = gate.handle_game_event("g_first", gf)
        self.assertEqual(r1["action"], "moved")
        self.assertLess(r1["waited_s"], 2.0)
        self.assertLessEqual(r1["waited_s"], slg.FIRST_MOVE_MAX_SEC)

    def test_lock_c_three_tier_rescue_retry_on_400_429_timeout(self):
        import chess

        class _FlakyClient(_FakeLichessClient):
            def __init__(self, responses):
                super().__init__()
                self.responses = list(responses)
                self.attempted_ucis: list[str] = []

            def send_move(self, game_id: str, uci: str, offering_draw: bool = False):
                self.attempted_ucis.append(uci)
                self.calls.append(("send_move", (game_id, uci), {"offering_draw": offering_draw}))
                resp = self.responses.pop(0) if self.responses else {"ok": True}
                if isinstance(resp, Exception):
                    raise resp
                return resp

        board = chess.Board()
        sleeps: list[float] = []

        # HTTP 400 switches to alternate legal move; HTTP 429 retries; Tier 3 succeeds
        flaky = _FlakyClient([
            {"ok": False, "status": 400, "error": "illegal"},
            {"ok": False, "status": 429, "error": "rate_limit"},
            {"ok": True, "status": 200},
        ])
        gate = slg.ShiroLichessGate(client=flaky, bot_username="ShiroTestBot", sleep_fn=sleeps.append)
        res = gate.send_move_with_rescue(
            "g_retry",
            board,
            "e2e4",
            fallback_ucis=["d2d4", "g1f3"],
            secs_left=60.0,
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["tier"], 3)
        self.assertTrue(res["used_fallback"])
        self.assertEqual(flaky.attempted_ucis[0], "e2e4")
        self.assertEqual(flaky.attempted_ucis[1], "d2d4")
        self.assertEqual(flaky.attempted_ucis[2], "g1f3")

        # Network timeout exception recovered on Tier 2
        net_flaky = _FlakyClient([TimeoutError("socket timeout"), {"ok": True, "status": 200}])
        gate2 = slg.ShiroLichessGate(client=net_flaky, bot_username="ShiroTestBot", sleep_fn=sleeps.append)
        res2 = gate2.send_move_with_rescue("g_net", board, "e2e4", secs_left=60.0)
        self.assertTrue(res2["ok"])
        self.assertEqual(res2["tier"], 2)

    def test_lock_d_watchdog_auto_reconnect_on_dropped_stream(self):
        class _DropOnceClient(_FakeLichessClient):
            def __init__(self):
                super().__init__(account_title="BOT")
                self.stream_calls = 0

            def iter_ndjson(self, path: str, stop_event=None):
                self.stream_calls += 1
                if self.stream_calls == 1:
                    raise ConnectionResetError("network dropped")
                # Second connection emits gameFinish then stops
                yield {"type": "gameState", "moves": "e2e4", "wtime": 10000, "btime": 10000, "status": "mate"}

        cli = _DropOnceClient()
        sleeps: list[float] = []
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            sleep_fn=sleeps.append,
            reconnect_base_delay_s=0.1,
            max_reconnect_attempts=3,
        )
        gate.active_game_id = "g_watch"
        reconnects = gate._run_game_stream("g_watch")
        self.assertGreaterEqual(reconnects, 1)
        self.assertEqual(cli.stream_calls, 2)
        self.assertTrue(len(sleeps) >= 1)

    def test_mirror_callback_emits_live_spectator_state(self):
        cli = _FakeLichessClient()
        mirrors: list[dict] = []
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            move_callback=lambda _ctx: slg.ShiroGateDecision(
                uci="e7e5",
                comment="Spicy!",
                planned_wait_s=0.0,
                bubble_text="Bringing the heat~",
                move_badge="!!",
                facet="TRICKSTER",
                plan_status="SNAP",
                neural_readout={"dopamine": 0.72, "cortisol": 0.15},
            ),
            mirror_callback=mirrors.append,
            sleep_fn=lambda _s: None,
        )
        gf = {
            "type": "gameFull",
            "id": "spec123",
            "initialFen": "startpos",
            "white": {"name": "Challenger99"},
            "black": {"name": "ShiroTestBot"},
            "state": {"type": "gameState", "moves": "e2e4", "wtime": 175000, "btime": 180000, "status": "started"},
        }
        gate.handle_game_event("spec123", gf)
        gate.handle_game_event("spec123", {"type": "chatLine", "room": "player", "username": "Challenger99", "text": "nice game!"})

        self.assertTrue(len(mirrors) >= 2)
        last_move_snap = next(m for m in mirrors if m.get("last_move_uci") == "e7e5")
        self.assertEqual(last_move_snap["game_url"], "https://lichess.org/spec123")
        self.assertEqual(last_move_snap["opponent_username"], "Challenger99")
        self.assertEqual(last_move_snap["wtime_text"], "02:55")
        self.assertEqual(last_move_snap["move_badge"], "!!")
        self.assertEqual(last_move_snap["facet"], "TRICKSTER")
        self.assertEqual(last_move_snap["neural_readout"]["dopamine"], 0.72)

        chat_snaps = [m for m in mirrors if m.get("chat_entry")]
        self.assertTrue(any(m["chat_entry"]["role"] == "opponent" and m["chat_entry"]["sender"] == "Challenger99" for m in chat_snaps))

    def test_clock_aware_anti_timeout_pacing(self):
        # < 15s -> 0.0
        self.assertEqual(slg.compute_talk_then_move_wait(3.0, 0.0, 12.0), 0.0)
        # First move -> strictly < 2.0s anti-abort
        self.assertLess(slg.compute_talk_then_move_wait(4.5, 0.0, 180.0, is_first_move=True), 2.0)
        # 15..35s -> capped <= 1.8s
        self.assertLessEqual(slg.compute_talk_then_move_wait(3.0, 0.0, 25.0), 1.80)
        # 35..60s -> capped <= 4.0s
        self.assertLessEqual(slg.compute_talk_then_move_wait(6.0, 0.0, 45.0), 4.00)
        # 60..90s -> capped <= 8.5s
        self.assertLessEqual(slg.compute_talk_then_move_wait(12.0, 0.0, 75.0), 8.50)
        # >= 90s -> allows up to 14.0s deep tank
        self.assertAlmostEqual(slg.compute_talk_then_move_wait(9.5, 0.0, 180.0), 9.50, places=3)
        self.assertLessEqual(slg.compute_talk_then_move_wait(20.0, 0.0, 180.0), 14.00)
        # Elapsed time subtracted
        self.assertAlmostEqual(slg.compute_talk_then_move_wait(4.5, 0.8, 120.0), 3.70, places=3)

    def test_filter_online_bots_strict_bot_only_and_elo_window(self):
        sample = [
            {"username": "RandomHuman", "perfs": {"blitz": {"rating": 1750}}},
            {"username": "SomeGM", "title": "GM", "perfs": {"blitz": {"rating": 1750}}},
            {"username": "ShiroTestBot", "title": "BOT", "perfs": {"blitz": {"rating": 1750}}},
            {"username": "StockfishGod", "title": "BOT", "perfs": {"blitz": {"rating": 3200}}},
            {"username": "RandomMoverBot", "title": "BOT", "perfs": {"blitz": {"rating": 1000}}},
            {"username": "BusyBot", "title": "BOT", "playing": True, "perfs": {"blitz": {"rating": 1700}}},
            {"username": "MaxedOutBot", "title": "BOT", "botGames": {"maxedOut": True}, "perfs": {"blitz": {"rating": 1755}}},
            {"username": "MaiaBot1900", "title": "BOT", "perfs": {"blitz": {"rating": 1900}}},
            {"username": "CasualBot1720", "title": "BOT", "perfs": {"blitz": {"rating": 1720}}},
            {"username": "JustPlayedBot", "title": "BOT", "perfs": {"blitz": {"rating": 1760}}},
        ]
        cands = slg.filter_online_bots(
            sample,
            bot_username="ShiroTestBot",
            shiro_elo=None,
            speed="blitz",
            exclude_usernames={"JustPlayedBot"},
            shuffle=False,
        )
        self.assertEqual([c["_match_username"] for c in cands], ["CasualBot1720", "MaiaBot1900"])
        cands2 = slg.filter_online_bots(
            sample,
            bot_username="ShiroTestBot",
            shiro_elo=1850,
            speed="blitz",
            rating_window=350,
            shuffle=False,
        )
        self.assertEqual([c["_match_username"] for c in cands2], ["MaiaBot1900", "JustPlayedBot", "CasualBot1720"])

    def test_online_bots_ndjson_short_timeout_and_early_close(self):
        captured: dict = {}
        closed = {"flag": False}

        def _fake_iter(path, stop_event=None, timeout=None):
            captured["path"] = path
            captured["timeout"] = timeout
            try:
                yield {"username": "BotOne", "title": "BOT"}
                yield {"username": "BotTwo", "title": "BOT"}
                yield {"username": "BotThree", "title": "BOT"}
            finally:
                closed["flag"] = True

        cli = slg.LichessHttpClient(token="tok")
        cli.iter_ndjson = _fake_iter  # type: ignore[method-assign]
        bots = cli.list_online_bots(nb=2)
        self.assertEqual(len(bots), 2)
        self.assertEqual(captured["path"], "/bot/online?nb=2")
        self.assertEqual(captured["timeout"], (5.0, 10.0))
        self.assertNotEqual(captured["timeout"], slg.STREAM_TIMEOUT_SEC)
        self.assertTrue(closed["flag"])

    def test_filter_online_bots_provisional_and_group_shuffle(self):
        sample = [
            {"username": "NearA", "title": "BOT", "perfs": {"blitz": {"rating": 1800}}},
            {"username": "NearB", "title": "BOT", "perfs": {"blitz": {"rating": 1820}}},
            {"username": "MidA", "title": "BOT", "perfs": {"blitz": {"rating": 2050}}},
            {"username": "FarProvOnly", "title": "BOT", "perfs": {"blitz": {"rating": 2300}}},
            {"username": "DisabledBot", "title": "BOT", "disabled": True, "perfs": {"blitz": {"rating": 1800}}},
            {"username": "TosBot", "title": "BOT", "tosViolation": True, "perfs": {"blitz": {"rating": 1800}}},
            {"username": "QuotaFullBot", "title": "BOT", "botGames": {"maxedOut": True}, "perfs": {"blitz": {"rating": 1800}}},
        ]
        # Stable rating -> ±350 excludes FarProvOnly (+500)
        stable = slg.filter_online_bots(
            sample,
            shiro_elo=1800,
            shiro_elo_provisional=False,
            speed="blitz",
            shuffle_fn=lambda lst: lst.reverse(),
        )
        names_stable = [c["_match_username"] for c in stable]
        # Group 0 (NearA, NearB) comes before Group 1 (MidA), and Near group was reversed by shuffle_fn
        self.assertEqual(names_stable, ["NearB", "NearA", "MidA"])
        self.assertNotIn("FarProvOnly", names_stable)

        # Provisional rating -> ±600 includes FarProvOnly (+500) in furthest bucket
        prov = slg.filter_online_bots(
            sample,
            shiro_elo=1800,
            shiro_elo_provisional=True,
            speed="blitz",
            shuffle_fn=lambda lst: None,
        )
        self.assertIn("FarProvOnly", [c["_match_username"] for c in prov])

    def test_auto_match_http_400_fast_retry_and_45min_blacklist(self):
        class _Quota400Client(_FakeLichessClient):
            def create_challenge(self, username: str, **kwargs):
                self.calls.append(("create_challenge", (username,), kwargs))
                if username == "BotQuotaFull":
                    return {"ok": False, "status": 400, "error": {"error": "Opponent exceeded 100 bot games today"}}
                return {"ok": True, "data": {"challenge": {"id": "ch_ok_1"}}}

        bots = [
            {"username": "BotQuotaFull", "title": "BOT", "perfs": {"blitz": {"rating": 1750}}},
            {"username": "BotReady", "title": "BOT", "perfs": {"blitz": {"rating": 1760}}},
        ]
        cli = _Quota400Client(online_bots=bots)
        clock = _FakeClock(500.0)
        logs: list[str] = []
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            auto_matchmaking=True,
            shiro_elo=1750,
            clock_fn=clock,
            rng_fn=lambda lo, hi: 3.0,
            log_callback=logs.append,
        )
        # Force deterministic candidate order via monkeypatch of random.shuffle inside module
        orig_shuffle = slg.random.shuffle
        slg.random.shuffle = lambda _lst: None  # type: ignore[assignment]
        try:
            r1 = gate.matchmaker_tick()
            self.assertEqual(r1["action"], "challenge_failed")
            self.assertEqual(r1["target"], "BotQuotaFull")
            self.assertEqual(r1["status"], 400)
            self.assertIn("botquotafull", gate.declined_or_unavailable_bots)
            self.assertAlmostEqual(gate.declined_or_unavailable_bots["botquotafull"], 500.0 + 45 * 60.0)
            self.assertAlmostEqual(gate.get_cooldown_remaining(), 3.0)
            self.assertTrue(any("HTTP 400" in m and "blacklist 45 phút" in m for m in logs))

            # Fast-retry after 3.1s picks BotReady (NOT waiting 25-35s!)
            clock.advance(3.1)
            r2 = gate.matchmaker_tick()
            self.assertEqual(r2["action"], "challenged")
            self.assertEqual(r2["target"], "BotReady")
            self.assertTrue(any("[Auto-Match] Đã tải 2 bot online (1 bot hợp lệ) -> Đang thách đấu @BotReady (3+2, rated)..." in m for m in logs))
        finally:
            slg.random.shuffle = orig_shuffle  # type: ignore[assignment]

    def test_auto_match_http_429_daily_limit_and_rate_limit_backoff(self):
        class _Client429(_FakeLichessClient):
            def __init__(self, online_bots, err_payload):
                super().__init__(online_bots=online_bots)
                self.err_payload = err_payload

            def create_challenge(self, username: str, **kwargs):
                self.calls.append(("create_challenge", (username,), kwargs))
                return {"ok": False, "status": 429, "error": self.err_payload}

        bots = [{"username": "BotTarget", "title": "BOT", "perfs": {"blitz": {"rating": 1750}}}]
        clock = _FakeClock(1000.0)
        logs: list[str] = []
        statuses: list[dict] = []

        # Daily limit bot.vsBot.day -> stops Auto-Match immediately with clear UI message
        gate = slg.ShiroLichessGate(
            client=_Client429(bots, {"error": "Limit reached: bot.vsBot.day"}),
            bot_username="ShiroTestBot",
            auto_matchmaking=True,
            clock_fn=clock,
            log_callback=logs.append,
            status_callback=statuses.append,
        )
        r_day = gate.matchmaker_tick()
        self.assertEqual(r_day["action"], "daily_limit_reached")
        self.assertTrue(r_day["daily_limit_hit"])
        self.assertFalse(gate.auto_matchmaking)
        self.assertEqual(gate.status_text, "Đã chạm giới hạn 100 ván Bot-vs-Bot/ngày của Lichess")
        self.assertTrue(any("100 ván Bot-vs-Bot/ngày" in m for m in logs))
        self.assertTrue(statuses[-1]["daily_limit_hit"])

        # Regular HTTP 429 -> stays ON, backs off 60s
        logs2: list[str] = []
        gate2 = slg.ShiroLichessGate(
            client=_Client429(bots, {"error": "Too many requests"}),
            bot_username="ShiroTestBot",
            auto_matchmaking=True,
            clock_fn=clock,
            log_callback=logs2.append,
        )
        r_rl = gate2.matchmaker_tick()
        self.assertEqual(r_rl["action"], "challenge_failed")
        self.assertFalse(r_rl["daily_limit_hit"])
        self.assertTrue(gate2.auto_matchmaking)
        self.assertAlmostEqual(gate2.get_cooldown_remaining(), 60.0)
        self.assertTrue(any("backoff 60s" in m for m in logs2))

    def test_auto_match_decline_reason_blacklist_and_rated_auto_flip(self):
        clock = _FakeClock(2000.0)
        logs: list[str] = []
        gate = slg.ShiroLichessGate(
            client=_FakeLichessClient(),
            bot_username="ShiroTestBot",
            auto_matchmaking=True,
            rated=True,
            rated_locked=False,
            clock_fn=clock,
            log_callback=logs.append,
        )
        # 4 consecutive declines with declineReasonKey="casual" -> auto-flips rated True -> False
        for i in range(1, 5):
            ch = gate.challenge_player(f"BotDecline{i}", is_auto=True, now_ts=clock())
            self.assertTrue(ch["ok"])
            r = gate.handle_event(
                {
                    "type": "challengeDeclined",
                    "challenge": {"id": ch["challenge_id"], "declineReasonKey": "casual"},
                },
                now_ts=clock(),
            )
            self.assertEqual(r["reason"], "casual")
            self.assertEqual(r["cooldown_s"], 2.5)
            self.assertEqual(r["blacklisted_s"], 30 * 60)
            self.assertIn(f"botdecline{i}", gate.declined_or_unavailable_bots)
            clock.advance(3.0)
        self.assertFalse(gate.rated)
        self.assertTrue(any("tự động đảo rated -> casual" in m for m in logs))

        # When rated_locked=True, MUST NOT auto-flip even after 4 declines
        gate_locked = slg.ShiroLichessGate(
            client=_FakeLichessClient(),
            bot_username="ShiroTestBot",
            auto_matchmaking=True,
            rated=True,
            rated_locked=True,
            clock_fn=clock,
        )
        for i in range(1, 5):
            ch = gate_locked.challenge_player(f"BotLock{i}", is_auto=True, now_ts=clock())
            gate_locked.handle_event(
                {"type": "challengeDeclined", "challenge": {"id": ch["challenge_id"], "declineReasonKey": "casual"}},
                now_ts=clock(),
            )
            clock.advance(3.0)
        self.assertTrue(gate_locked.rated)

    def test_auto_matchmaker_cooldowns_timeout_and_human_priority(self):
        bots = [
            {"username": "HumanBait", "perfs": {"blitz": {"rating": 1750}}},
            {"username": "BotAlpha", "title": "BOT", "perfs": {"blitz": {"rating": 1740}}},
            {"username": "BotBeta", "title": "BOT", "perfs": {"blitz": {"rating": 1790}}},
        ]
        cli = _FakeLichessClient(online_bots=bots)
        clock = _FakeClock(1000.0)
        spectator_events: list[dict] = []
        chat_logs: list[dict] = []
        logs: list[str] = []
        gate = slg.ShiroLichessGate(
            client=cli,
            bot_username="ShiroTestBot",
            auto_matchmaking=False,
            time_control="5+3",
            clock_fn=clock,
            rng_fn=lambda lo, hi: 3.0,
            spectator_callback=spectator_events.append,
            chat_log_callback=chat_logs.append,
            log_callback=logs.append,
        )
        orig_shuffle = slg.random.shuffle
        slg.random.shuffle = lambda _lst: None  # type: ignore[assignment]
        try:
            self.assertEqual(gate.matchmaker_tick()["action"], "disabled")
            gate.set_auto_matchmaking(True)
            r1 = gate.matchmaker_tick()
            self.assertEqual(r1["action"], "challenged")
            self.assertEqual(r1["target"], "BotAlpha")
            self.assertTrue(any("[Auto-Match] Đã tải 3 bot online (2 bot hợp lệ) -> Đang thách đấu @BotAlpha (5+3, rated)..." in m for m in logs))
            clock.advance(8.0)
            self.assertEqual(gate.matchmaker_tick()["action"], "waiting_accept")
            # At 12s -> auto-cancel ghost challenge + blacklist 20m + fast-retry 2.5s
            clock.advance(4.0)
            r_to = gate.matchmaker_tick()
            self.assertEqual(r_to["action"], "cancelled")
            self.assertEqual(r_to["cooldown_s"], 2.5)
            self.assertEqual(r_to["blacklisted_s"], 20 * 60)
            self.assertIn(("cancel_challenge", (r1["challenge_id"],), {}), cli.calls)
            clock.advance(1.5)
            self.assertEqual(gate.matchmaker_tick()["action"], "cooldown")
            clock.advance(1.5)
            r2 = gate.matchmaker_tick()
            self.assertEqual(r2["action"], "challenged")
            self.assertEqual(r2["target"], "BotBeta")
            r_dec = gate.handle_event({"type": "challengeDeclined", "challenge": {"id": r2["challenge_id"], "declineReasonKey": "timeControl"}})
            self.assertEqual(r_dec["action"], "outgoing_closed")
            self.assertEqual(r_dec["reason"], "timeControl")
            r_start = gate.handle_event({"type": "gameStart", "game": {"gameId": "AbCd1234", "opponent": {"username": "BotBeta"}}})
            self.assertEqual(r_start["live_game_url"], "https://lichess.org/AbCd1234")
            self.assertTrue(gate.spectator_active)
            self.assertEqual(gate.matchmaker_tick()["action"], "busy")
            gate.handle_game_event("AbCd1234", {"type": "gameFull", "id": "AbCd1234", "initialFen": "startpos", "white": {"name": "ShiroTestBot"}, "black": {"name": "BotBeta"}, "state": {"type": "gameState", "moves": "e2e4", "wtime": 295000, "btime": 298000, "status": "started"}})
            self.assertIn("e2e4", gate.current_moves)
            self.assertTrue(gate.current_pgn)
            gate.handle_game_event("AbCd1234", {"type": "chatLine", "room": "player", "username": "BotBeta", "text": "gl hf"})
            self.assertTrue(any(e["role"] == "user" and e["text"] == "gl hf" for e in chat_logs))
            r_fin = gate.handle_event({"type": "gameFinish", "game": {"gameId": "AbCd1234"}})
            self.assertEqual(r_fin["cooldown_s"], 20.0)
            self.assertFalse(gate.spectator_active)
            r_human = gate.handle_event({"type": "challenge", "challenge": {"id": "hum1", "speed": "blitz", "variant": {"key": "standard"}}})
            self.assertEqual(r_human["action"], "accepted")
        finally:
            slg.random.shuffle = orig_shuffle  # type: ignore[assignment]

    def test_manual_challenge_specific_username_validation(self):
        cli = _FakeLichessClient()
        gate = slg.ShiroLichessGate(client=cli, bot_username="ShiroTestBot", time_control="3+2")
        self.assertEqual(gate.challenge_player("bad name!!")["error"], "invalid_username")
        self.assertEqual(gate.challenge_player("ShiroTestBot")["error"], "cannot_challenge_self")
        res = gate.challenge_player("MyFriend_99")
        self.assertTrue(res["ok"])
        self.assertEqual(res["target"], "MyFriend_99")

    def test_enhanced_resignation_and_overlay_detection(self):
        import subprocess
        import sys

        script = r"""
import chess
import numpy as np
import cv2
import chess_assistant as ca

vis = ca.BoardVision()
vis.is_calibrated = True
vis.bg_0 = np.array([211.0, 236.0, 234.0])
vis.bg_1 = np.array([90.0, 148.0, 121.0])

def _make_board(bg_bgr=(120, 160, 130)):
    img = np.zeros((512, 512, 3), dtype=np.uint8)
    img[:, :] = bg_bgr
    return img

board = chess.Board("7k/8/8/8/8/8/8/4K3 w - - 0 1")

# 1) Clean board -> None
assert vis.detect_king_resign_or_flag_ex(_make_board(), board, False) is None, "clean board false positive"

# 2) Right-click full-square red highlight on e1 -> MUST be rejected
rc = _make_board()
rc[7 * 64:8 * 64, 4 * 64:5 * 64] = (60, 60, 220)
assert vis.detect_king_resign_or_flag_ex(rc, board, False) is None, "right-click red square false positive"

# 3) Edge-clipped King h8 with desaturated crimson badge + white flag glyph -> detected!
edge_img = _make_board()
cv2.circle(edge_img, (7 * 64 + 52, 12), 10, (55, 55, 195), -1)
cv2.rectangle(edge_img, (7 * 64 + 49, 8), (7 * 64 + 55, 14), (245, 245, 245), -1)
r_edge = vis.detect_king_resign_or_flag_ex(edge_img, board, False)
assert r_edge is not None and r_edge["loser"] == chess.BLACK and r_edge["confidence"] == "medium", f"edge badge failed: {r_edge}"

# 4) Dual-king badge (Black red loser + White green crown winner) -> confidence='high'
dual_img = edge_img.copy()
cv2.circle(dual_img, (4 * 64 + 52, 7 * 64 + 12), 10, (70, 190, 95), -1)
r_dual = vis.detect_king_resign_or_flag_ex(dual_img, board, False)
assert r_dual is not None and r_dual["loser"] == chess.BLACK and r_dual["confidence"] == "high" and r_dual["signal"] == "dual_king_badge", f"dual badge failed: {r_dual}"

# 5) Dimmed board + centered Game-Over modal card -> confidence='overlay'
ov_img = _make_board(bg_bgr=(65, 70, 68))
cv2.rectangle(ov_img, (150, 170), (362, 342), (225, 225, 225), -1)
cv2.rectangle(ov_img, (175, 200), (337, 232), (80, 140, 80), -1)
r_ov = vis.detect_king_resign_or_flag_ex(ov_img, board, False)
assert r_ov is not None and r_ov["confidence"] == "overlay" and r_ov["signal"] == "modal_overlay", f"overlay failed: {r_ov}"
print("RESIGN_VISION_OK")
"""
        proc = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, f"stderr={proc.stderr}\nstdout={proc.stdout}")
        self.assertIn("RESIGN_VISION_OK", proc.stdout)

    def test_homemade_adapter_and_uci_protocol(self):
        @dataclass
        class _TL:
            white_clock: float = 120.0
            black_clock: float = 120.0

        @dataclass
        class _FakeBoard:
            turn: bool = True
            legal_moves: list[str] = None  # type: ignore

        adapter = slg.ShiroLichessHomemade(
            move_callback=lambda _ctx: slg.ShiroGateDecision(uci="f2f4", comment="King's Gambit!", offer_draw=False)
        )
        res = adapter.search(_FakeBoard(turn=True, legal_moves=["e2e4", "f2f4"]), time_limit=_TL())
        self.assertEqual(str(res.move), "f2f4")
        self.assertEqual(res.info["string"], "King's Gambit!")

        inp = io.StringIO("uci\nisready\nucinewgame\nposition startpos moves e2e4 e7e5\ngo wtime 60000 btime 60000\nquit\n")
        out = io.StringIO()
        slg.run_uci_loop(
            stdin=inp,
            stdout=out,
            move_callback=lambda ctx: slg.ShiroGateDecision(uci="f2f4" if "e7e5" in ctx["moves_list"] else "e2e4"),
        )
        lines = [ln.strip() for ln in out.getvalue().splitlines() if ln.strip()]
        self.assertIn("id name Kurogane Shiro", lines)
        self.assertIn("uciok", lines)
        self.assertIn("readyok", lines)
        self.assertIn("bestmove f2f4", lines)


if __name__ == "__main__":
    unittest.main()
