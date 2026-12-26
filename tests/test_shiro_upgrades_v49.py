# -*- coding: utf-8 -*-
"""Focused tests for v4.9 UX, Chained OS Arrows, Idle Streamer Mouse, Ollama Auto-Bind, 60FPS Katana & Looping Clips."""
import os
import random
import threading
import unittest
from pathlib import Path

import chess
from PIL import Image

import local_upgrade_bridge as lub
import shiro_commentary_director as cd
import shiro_facets_plan as fp
import shiro_nim_client as snc

CLIPS_DIR = Path(__file__).resolve().parent.parent / "public" / "assets" / "shiro_clips"


class TestShiroUpgradesV49(unittest.TestCase):
    def test_auto_inject_katana_tags_and_slam_parser(self):
        plain = "Big blunder Qxf7# checkmate!!"
        styled = cd.auto_inject_katana_tags(plain, "TRICKSTER", event_kind="blunder")
        self.assertTrue("[slam]" in styled or "[shake]" in styled)
        segs = fp.parse_dialogue_tags("[slam]BOOM[/slam] [wave]nice[/wave] [glitch]bug[/glitch]")
        effs = {s["effect"] for s in segs if s["text"].strip()}
        self.assertEqual(effs, {"slam", "wave", "glitch"})
        self.assertEqual(cd.auto_inject_katana_tags("[wave]Already tagged[/wave]", "TRICKSTER"), "[wave]Already tagged[/wave]")

    def test_rotated_few_shot_and_local_timeout_and_model_autobind(self):
        a = cd.select_rotated_few_shot(lang="en", tier="CASUAL_PRO", facet="TRICKSTER", rotation_seed=1, max_examples=3)
        b = cd.select_rotated_few_shot(lang="en", tier="OVERDRIVE_HYPE", facet="YANDERE_BERSERK", rotation_seed=99, max_examples=3)
        self.assertEqual(len(a), 3)
        self.assertEqual(len(b), 3)
        self.assertNotEqual([x["reply"] for x in a], [x["reply"] for x in b])

        self.assertEqual(snc.LOCAL_LLM_PROBE_TIMEOUT_SEC, 1.5)
        self.assertEqual(snc.LOCAL_LLM_HARD_TIMEOUT_SEC, 6.0)
        self.assertEqual(snc.RECENT_LINES_BUFFER_SIZE, 20)

        # Auto-pick skips embed models and falls back to best installed chat model
        picked = snc._pick_lightweight_local_model(
            ["nomic-embed-text:latest", "bge-m3:latest", "qwen2.5:7b-instruct", "mistral:7b"],
            "qwen3.5:4b",
        )
        self.assertEqual(picked, "qwen2.5:7b-instruct")

        ring = [f"Unique line number {i} on the board." for i in range(24)]
        payload = snc.build_shiro_payload(
            chat_language="en",
            recent_lines=ring,
            rotation_seed=7,
            use_few_shot_v47=True,
        )
        user_txt = payload["messages"][-1]["content"]
        self.assertIn("[RECENT_LINES_DO_NOT_REPEAT]:", user_txt)
        self.assertIn("Unique line number 23", user_txt)
        self.assertNotIn("Unique line number 0 ", user_txt)

    def test_strict_chesscom_arrow_trigger_and_5ply_os_chain(self):
        ok_routine, rsn_routine = lub.should_sketch_chesscom_arrows(
            move_sym="✓", eval_swing=0.1, eval_gap_cp=120, tension=0.15, is_deep_tank=False, secs_left=120.0
        )
        self.assertFalse(ok_routine)
        self.assertEqual(rsn_routine, "routine_skip")

        ok_brill, rsn_brill = lub.should_sketch_chesscom_arrows(move_sym="!!", secs_left=120.0)
        self.assertTrue(ok_brill)
        self.assertEqual(rsn_brill, "brilliant")

        ok_tank, rsn_tank = lub.should_sketch_chesscom_arrows(is_deep_tank=True, secs_left=120.0)
        self.assertFalse(ok_tank)
        self.assertEqual(rsn_tank, "routine_skip")

        ok_sac, rsn_sac = lub.should_sketch_chesscom_arrows(is_sacrifice=True, is_check=True, eval_swing=2.5, secs_left=120.0)
        self.assertFalse(ok_sac)
        self.assertEqual(rsn_sac, "routine_skip")

        ok_great, rsn_great = lub.should_sketch_chesscom_arrows(move_sym="!", secs_left=120.0)
        self.assertTrue(ok_great)
        self.assertEqual(rsn_great, "great")

        quiet_styled = cd.auto_inject_katana_tags("Holding the center steadily right now.", "TRICKSTER", event_kind="quiet")
        for bad_tag in ("[slow]", "[pause]", "[wave]", "[shake]", "[glitch]"):
            self.assertNotIn(bad_tag, quiet_styled)

        b = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 3 3")
        res = fp.build_chained_pv_arrows(b, ["g8f6", "f3g5", "d7d5", "e4d5", "c6a5"], max_plies=5)
        arrows = res["arrows"]
        self.assertGreaterEqual(len(arrows), 4)
        self.assertLessEqual(len(arrows), 5)
        for i in range(1, len(arrows)):
            self.assertNotEqual(arrows[i]["side"], arrows[i - 1]["side"])

        roi = {"left": 100, "top": 100, "width": 800, "height": 800}

        class FakeMouse:
            _mouse_lock = threading.Lock()
            events = []

            @classmethod
            def square_to_screen_xy(cls, _sq, _roi, _flipped, jitter=0.0):
                return (350, 350)

            @classmethod
            def _send_mouse_input(cls, flag):
                cls.events.append(flag)

            @classmethod
            def smooth_move_to(cls, _x, _y, _dur, abort_check=None, **_kw):
                return True

        pairs = [(a["from"], a["to"]) for a in arrows[:5]]
        ok, reason, _tag = lub.sketch_intent_arrows(
            FakeMouse,
            pairs,
            roi,
            False,
            secs_left=120.0,
            allow_non_nt_for_test=True,
            circles=["f7"],
            max_arrows=5,
            clear_with_left_click=True,
        )
        self.assertTrue(ok)
        self.assertEqual(reason, "sketched")
        # 1 circle + 5 arrows = 6 RIGHTDOWN/RIGHTUP pairs + 1 LEFTDOWN/LEFTUP clear click
        self.assertEqual(FakeMouse.events.count(lub.MOUSEEVENTF_RIGHTDOWN), 1 + len(pairs))
        self.assertEqual(FakeMouse.events.count(lub.MOUSEEVENTF_RIGHTUP), 1 + len(pairs))
        self.assertEqual(FakeMouse.events[-2:], [0x0002, 0x0004])

    def test_windmouse_and_gaussian_landing(self):
        pts = lub.generate_windmouse_turbulent_path(100, 600, 620, 180, rng=random.Random(42))
        self.assertGreaterEqual(len(pts), 6)
        self.assertEqual(pts[-1], (620, 180))

        lx, ly = lub.gaussian_square_landing((250.0, 250.0), 64.0, jitter=0.14, rng=random.Random(7))
        self.assertTrue(230 <= lx <= 270)
        self.assertTrue(230 <= ly <= 270)

    def test_all_14_webp_clips_animated_infinite_loop_under_80kb(self):
        files = sorted(p for p in CLIPS_DIR.glob("*.webp") if p.is_file())
        self.assertEqual(len(files), 14, f"Expected 14 WebP clips, found {len(files)}")
        for p in files:
            self.assertLessEqual(os.path.getsize(p), 80 * 1024, f"{p.name} exceeds 80KB")
            with Image.open(p) as im:
                self.assertTrue(getattr(im, "is_animated", False), f"{p.name} is not animated")
                self.assertEqual(im.info.get("loop", 0), 0, f"{p.name} loop must be 0")

    def test_streamer_mouse_emote_selector_and_acting_primitives(self):
        # Priority matches TS selectStreamerMouseEmote() 1:1
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=12, move_sym="!!", opp_sym="??", in_check=True),
            "time_scramble_jitter",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=90, move_sym="!!", opp_sym="??"),
            "brilliant_showman",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=90, has_mate=True, in_check=True),
            "brilliant_showman",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=90, opp_sym="??", in_check=True),
            "blunder_double_take",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=90, opp_eval_drop=2.4),
            "blunder_double_take",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(secs_left=90, in_check=True, is_deep_tank=True, has_alt_candidate=True),
            "check_danger_pointer",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(
                secs_left=90, is_deep_tank=True, has_alt_candidate=True, eval_gap_cp=32.0
            ),
            "candidate_reject_shake",
        )
        self.assertEqual(
            lub.select_streamer_mouse_emote(
                secs_left=90, is_deep_tank=True, has_alt_candidate=True, eval_gap_cp=90.0
            ),
            "calm_rest",
        )
        self.assertEqual(lub.select_streamer_mouse_emote(secs_left=90), "calm_rest")

        self.assertEqual(
            lub.extract_mentioned_squares_from_text("Wait, Nxf7+ hangs d5 and hits f7!", max_squares=2),
            ["f7", "d5"],
        )
        self.assertEqual(lub.extract_mentioned_squares_from_text("Just chilling here.", max_squares=2), [])

        shake = lub.build_head_shake_wiggle_path(400, 400, amplitude_px=16.0, cycles=3, steps_per_cycle=5)
        self.assertEqual(len(shake), 16)
        self.assertGreaterEqual(max(p[0] for p in shake) - min(p[0] for p in shake), 16)

        nod = lub.build_nod_path(400, 400, amplitude_px=8.0, cycles=2, steps_per_cycle=5)
        self.assertEqual(len(nod), 11)
        self.assertGreaterEqual(max(p[1] for p in nod) - min(p[1] for p in nod), 8)

        swirl = lub.build_victory_swirl_path(400, 400, radius_px=20.0, loops=1.5, steps=18)
        self.assertEqual(len(swirl), 19)

    def test_execute_streamer_mouse_emotes_and_show_and_tell_safety(self):
        roi = {"left": 100, "top": 100, "width": 800, "height": 800}

        class FakeActor:
            _mouse_lock = threading.Lock()
            events = []
            moves = []
            cursor = [400, 400]

            @classmethod
            def square_to_screen_xy(cls, sq, _roi, _flipped, jitter=0.0):
                idx = sq if isinstance(sq, int) else chess.parse_square(str(sq))
                f_idx = chess.square_file(idx)
                r_idx = chess.square_rank(idx)
                return (150 + f_idx * 90, 820 - r_idx * 90)

            @classmethod
            def get_cursor_pos(cls):
                return tuple(cls.cursor)

            @classmethod
            def set_cursor_pos(cls, x, y):
                cls.cursor = [x, y]
                cls.moves.append((x, y))

            @classmethod
            def _send_mouse_input(cls, flag):
                cls.events.append(flag)

            @classmethod
            def smooth_move_to(cls, x, y, _dur, abort_check=None, **_kw):
                cls.cursor = [x, y]
                cls.moves.append((x, y))
                return True

        # Lichess gate strictly blocks all emotes & Show-and-Tell
        ok_lg, rsn_lg, drew_lg = lub.execute_streamer_mouse_emote(
            FakeActor, "blunder_double_take", roi, False, blunder_sq="d5",
            lichess_gate_enabled=True, allow_non_nt_for_test=True,
        )
        self.assertFalse(ok_lg)
        self.assertEqual(rsn_lg, "blocked_lichess_gate")
        self.assertFalse(drew_lg)
        self.assertFalse(
            lub.point_at_commentary_square(
                FakeActor, "f7", roi, False, lichess_gate_enabled=True, allow_non_nt_for_test=True
            )
        )

        # Blunder double-take stays arrow/circle-free unless allow_shapes_on_non_brilliant=True
        FakeActor.events.clear()
        FakeActor.moves.clear()
        ok_dt, tag_dt, drew_dt = lub.execute_streamer_mouse_emote(
            FakeActor, "blunder_double_take", roi, False, blunder_sq="d5",
            secs_left=120.0, allow_non_nt_for_test=True,
        )
        self.assertTrue(ok_dt)
        self.assertEqual(tag_dt, "blunder_double_take")
        self.assertFalse(drew_dt)
        self.assertEqual(FakeActor.events.count(lub.MOUSEEVENTF_RIGHTDOWN), 0)

        # Candidate rejection shakes NO and nods YES without drawing right-click arrows
        FakeActor.events.clear()
        FakeActor.moves.clear()
        ok_rj, tag_rj, drew_rj = lub.execute_streamer_mouse_emote(
            FakeActor, "candidate_reject_shake", roi, False,
            primary_move=chess.Move.from_uci("e2e4"),
            alt_move=chess.Move.from_uci("d2d4"),
            secs_left=120.0, allow_non_nt_for_test=True,
        )
        self.assertTrue(ok_rj)
        self.assertEqual(tag_rj, "candidate_reject_shake")
        self.assertFalse(drew_rj)
        self.assertEqual(FakeActor.events.count(lub.MOUSEEVENTF_RIGHTDOWN), 0)

        # Under 15s: instant move priority skips slow jitter
        ok_inst, tag_inst, _d_inst = lub.execute_streamer_mouse_emote(
            FakeActor, "time_scramble_jitter", roi, False,
            primary_move=chess.Move.from_uci("e2e4"),
            alt_move=chess.Move.from_uci("d2d4"),
            secs_left=9.0, allow_non_nt_for_test=True,
        )
        self.assertTrue(ok_inst)
        self.assertEqual(tag_inst, "time_scramble_instant")

        # Dialogue Show & Tell points & circles mentioned square
        FakeActor.events.clear()
        FakeActor.moves.clear()
        self.assertTrue(
            lub.point_at_commentary_square(
                FakeActor, "f7", roi, False, circle_with_right_click=True,
                secs_left=120.0, allow_non_nt_for_test=True,
            )
        )
        self.assertEqual(FakeActor.events, [lub.MOUSEEVENTF_RIGHTDOWN, lub.MOUSEEVENTF_RIGHTUP])

    def test_autoplay_toggle_cross_thread_no_crash_and_clean_overlay(self):
        """Regression test for 0xc0000409 Qt6Core crash on Auto Play ON (missing `re` import in KatanaZeroDialogueWidget)."""
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtCore import QtMsgType, qInstallMessageHandler
        from PyQt6.QtGui import QImage
        from PyQt6.QtWidgets import QApplication
        import chess_assistant as ca

        qt_bad_msgs: list[str] = []

        def _handler(mode, _ctx, msg):
            if mode in (QtMsgType.QtFatalMsg, QtMsgType.QtCriticalMsg) or "Timers cannot be started from another thread" in msg:
                qt_bad_msgs.append(f"{mode}: {msg}")

        prev_handler = qInstallMessageHandler(_handler)
        app = QApplication.instance() or QApplication([])
        try:
            canvas = ca.BoardCanvasOverlay()
            drawer = ca.LogDrawerWindow()
            frame = ca.GlassFrameWindow(canvas, drawer)
            ctrl = ca.AssistantController(frame, drawer)
            try:
                # 1) Minimal Chess.com Review overlay ON: blank when no moves, renders arrow + eval badges when set
                self.assertTrue(canvas.show_arrows)
                canvas.resize(256, 256)
                canvas.best_move = None
                canvas.opp_last_move = None
                canvas.opp_sym = ""
                canvas.show_grid = False
                img_blank = QImage(256, 256, QImage.Format.Format_ARGB32)
                img_blank.fill(0)
                canvas.render(img_blank)
                raw_blank = bytes(img_blank.bits().asarray(img_blank.sizeInBytes()))
                self.assertEqual(raw_blank.count(b"\x00"), len(raw_blank), "Overlay must stay empty when no move/badge is active")

                canvas.is_my_turn = True
                canvas.best_move = chess.Move.from_uci("e2e4")
                canvas.best_sym = "★"
                canvas.best_color = "#10b981"
                canvas.opp_last_move = chess.Move.from_uci("e7e5")
                canvas.opp_sym = "??"
                canvas.opp_color = "#ef4444"
                img = QImage(256, 256, QImage.Format.Format_ARGB32)
                img.fill(0)
                canvas.render(img)
                raw = bytes(img.bits().asarray(img.sizeInBytes()))
                self.assertLess(raw.count(b"\x00"), len(raw), "Overlay must draw best-move arrow and Chess.com review badges")

                # 2) Toggle Auto Play ON & emit Katana/facet/avatar/fair-play/source updates from worker thread
                ctrl.is_on_chess_site = True
                ctrl.is_auto_hidden = False
                ctrl.vision.is_calibrated = True
                ctrl.flipped = False
                ctrl.board = chess.Board()
                ctrl.board_snapshot = ctrl.board.copy()
                frame.btn_autoplay.click()
                self.assertTrue(ctrl.auto_play)

                def _worker_burst():
                    # Even if someone directly calls Katana widget from worker thread, it must guard silently
                    drawer.lbl_shiro_hero_line.set_dialogue_segments([{"text": "bad", "effect": "shake"}], animate=True)
                    ctrl.signals.update_ui.emit({
                        "shiro_facet": ("Yandere", "YANDERE_BERSERK"),
                        "bark_text": "[slam]BOOM[/slam] Nxf7+!",
                        "avatar_state": {"thinking": False, "mood": "excited", "reaction": "react_player_blunder_taunt"},
                        "shiro_source_badge": ("offline", ""),
                        "shiro_msg": {"role": "assistant", "text": "Nxf7+!", "meta": "test", "id": "reg1"},
                    })
                    ctrl._trip_safety_lock("regression_test_trip")

                wt = threading.Thread(target=_worker_burst, daemon=True)
                wt.start()
                wt.join(timeout=3.0)
                for _ in range(15):
                    app.processEvents()
                    import time as _t
                    _t.sleep(0.015)

                # Confirm KatanaZeroDialogueWidget.setStyleSheet (uses `re.search`) works cleanly without NameError
                drawer.lbl_shiro_hero_line.setStyleSheet("border-left: 2.5px solid #ef4444;")
                self.assertEqual(drawer.lbl_shiro_hero_line._accent_hex, "#ef4444")
                # Confirm shared OS mouse lock identity
                self.assertIs(ca.HumanAutoPlayer._mouse_lock, lub._OS_MOUSE_ACTING_LOCK)
                # Confirm zero Qt fatal/critical/cross-thread timer warnings
                self.assertEqual(qt_bad_msgs, [], f"Qt cross-thread/fatal messages detected: {qt_bad_msgs}")

                # 3) RESPOND bar temporarily hidden + normal buttons preserved + glass shatter still works
                kw = drawer.lbl_shiro_hero_line
                kw.resize(280, 64)
                segs = fp.parse_dialogue_tags("[slow]Watch out...[/slow] [pause] [slam]BOOM[/slam] [shake]NOW![/shake] [wave]hehe[/wave]")
                kw.set_dialogue_segments(segs, animate=True)
                self.assertTrue(kw.is_typing())
                self.assertTrue(drawer.respond_bar.isHidden())
                self.assertFalse(drawer._in_red_respond_mode)
                self.assertEqual(drawer.btn_react_pat.text(), "Xoa đầu")
                self.assertEqual(drawer.btn_react_tease.text(), "Chọc quê")
                self.assertEqual(drawer.btn_react_draw.text(), "Xin hòa")
                kw.trigger_glass_shatter()
                self.assertTrue(len(kw._glass_shards) == 12)
                kw.repaint()

                # 4) cmb_tc widened + live countdown display + clean PGN without emojis
                self.assertGreaterEqual(frame.cmb_tc.width(), 110)
                frame.set_tc_live_display("02:41")
                self.assertIn("02:41", frame.cmb_tc.itemText(0))
                b_pgn = chess.Board()
                b_pgn.push_san("e4")
                b_pgn.push_san("e5")
                ctrl.move_review_history[1] = {"sym": "📖", "tag": "Sách"}
                ctrl.move_review_history[2] = {"sym": "★", "tag": "Tốt nhất"}
                pgn_clean = ctrl._format_live_pgn(b_pgn)
                self.assertEqual(pgn_clean, "1. e4 e5")
                for bad_emo in ("📖", "★", "✓", "👍", "✖", "□", "🏁", "📜"):
                    self.assertNotIn(bad_emo, pgn_clean)

                # 4) Low-clock scramble (< 28s) + panic jitter path
                self.assertEqual(lub.select_streamer_mouse_emote(secs_left=22.0), "time_scramble_jitter")
                pj = lub.build_panic_scramble_jitter_path(400, 400, amplitude_px=19.0, cycles=4, steps_per_cycle=4)
                self.assertEqual(len(pj), 17)
                self.assertGreaterEqual(max(p[0] for p in pj) - min(p[0] for p in pj), 24)
            finally:
                ctrl.shutdown()
                frame.close()
                drawer.close()
                canvas.close()
        finally:
            qInstallMessageHandler(prev_handler)

    def test_ollama_lifecycle_discovery_and_ndjson_diagnostics_and_clock_preset(self):
        import http.client
        import json
        import tempfile
        from unittest import mock

        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import chess_assistant as ca

        # 1) _find_ollama_exe finds sibling Ollama\ollama.exe two levels above build/
        with tempfile.TemporaryDirectory() as td:
            fake_base = Path(td) / "CoVua" / "build"
            fake_base.mkdir(parents=True)
            fake_ollama = Path(td) / "Ollama" / "ollama.exe"
            fake_ollama.parent.mkdir(parents=True)
            fake_ollama.write_bytes(b"")
            with mock.patch.object(ca, "BASE_DIR", str(fake_base)), mock.patch("shutil.which", return_value=None), mock.patch.dict(os.environ, {"OLLAMA_EXE": "", "LOCALAPPDATA": ""}, clear=False):
                found = ca._LocalOllamaLifecycle._find_ollama_exe({})
                self.assertEqual(os.path.normcase(found), os.path.normcase(str(fake_ollama)))

        # 2) NDJSON error / thinking-only / load-only diagnostics + repeat_penalty tuning
        captured_bodies: list[dict] = []

        def _make_fake_conn(lines: list[bytes]):
            class FakeResp:
                status = 200
                will_close = False

                def getheader(self, _k, default=None):
                    return "keep-alive" if default is None else default

                def read(self):
                    return b""

                def __iter__(self):
                    return iter(lines)

            class FakeConn:
                timeout = 10.0

                def request(self, _m, _p, body=None, headers=None):
                    if body:
                        captured_bodies.append(json.loads(body.decode("utf-8")))

                def getresponse(self):
                    return FakeResp()

                def close(self):
                    pass

            return FakeConn()

        snc._LOCAL_HTTP_POOL.close_all()
        base_payload = {"messages": [{"role": "user", "content": "hi"}], "max_tokens": 75, "temperature": 0.86}
        with mock.patch.object(snc._LOCAL_HTTP_POOL, "acquire", return_value=(_make_fake_conn([b'{"error":"model busy"}\n']), False)):
            r_err = snc.stream_local_llm_thought(base_url="http://127.0.0.1:11434", model="qwen3.5:4b", payload=base_payload, timeout_sec=5.0)
            self.assertFalse(r_err["used_llm"])
            self.assertIn("local_api_err:model busy", r_err["fallback_reason"])
            self.assertEqual(captured_bodies[-1]["options"]["repeat_penalty"], 1.08)
            self.assertEqual(captured_bodies[-1]["options"]["repeat_last_n"], 64)

        with mock.patch.object(snc._LOCAL_HTTP_POOL, "acquire", return_value=(_make_fake_conn([b'{"message":{"content":"","thinking":"hmm"},"done":true}\n']), False)):
            r_th = snc.stream_local_llm_thought(base_url="http://127.0.0.1:11434", model="qwen3.5:4b", payload=base_payload, timeout_sec=5.0)
            self.assertFalse(r_th["used_llm"])
            self.assertEqual(r_th["fallback_reason"], "local_thinking_only")

        with mock.patch.object(snc._LOCAL_HTTP_POOL, "acquire", return_value=(_make_fake_conn([b'{"message":{"content":""},"done":true,"done_reason":"load"}\n']), False)):
            r_ld = snc.stream_local_llm_thought(base_url="http://127.0.0.1:11434", model="qwen3.5:4b", payload=base_payload, timeout_sec=5.0)
            self.assertFalse(r_ld["used_llm"])
            self.assertEqual(r_ld["fallback_reason"], "local_load_only")

        # 3) stream_hybrid_shiro_thought retries once on RemoteDisconnected and logs failures
        calls = {"n": 0}
        logs: list[str] = []

        def _flaky_local(**_kw):
            calls["n"] += 1
            if calls["n"] == 1:
                return {"text": "", "used_llm": False, "provider": "local", "fallback_reason": "local_err:RemoteDisconnected", "model": "qwen3.5:4b", "elapsed_sec": 0.1}
            return {"text": "Clean central push.", "used_llm": True, "provider": "local", "fallback_reason": "", "model": "qwen3.5:4b", "elapsed_sec": 0.3}

        res_retry = snc.stream_hybrid_shiro_thought(
            api_key="",
            payload=base_payload,
            provider="local",
            probe_fn=lambda _u, _m, _t: {"ok": True, "model": "qwen3.5:4b", "latency_ms": 20.0},
            local_stream_fn=_flaky_local,
            log_fn=logs.append,
        )
        self.assertTrue(res_retry["used_llm"])
        self.assertEqual(calls["n"], 2)
        self.assertTrue(any("Retry local stream" in x for x in logs))

        # 4) _is_clock_verified distinguishes unverified default 180s Auto vs locked 15p / OCR-verified clock
        ctrl = ca.AssistantController.__new__(ca.AssistantController)
        ctrl.tc_presets = [None, 180.0, 600.0, 300.0, 60.0, 900.0]
        ctrl.tc_idx = 0
        ctrl.last_ocr_clock_t = 0.0
        self.assertFalse(ctrl._is_clock_verified())
        ctrl.last_ocr_clock_t = 123.4
        self.assertTrue(ctrl._is_clock_verified())
        ctrl.last_ocr_clock_t = 0.0
        ctrl.tc_idx = 5  # 15p
        self.assertEqual(ctrl.tc_presets[ctrl.tc_idx], 900.0)
        self.assertTrue(ctrl._is_clock_verified())

        # 5) compute_post_stream_wait_sec allows deep tanks up to max_cap_s (no longer hard-clamped to 4.5s)
        self.assertAlmostEqual(snc.compute_post_stream_wait_sec(11.0, 0.35, min_natural_s=0.8, max_cap_s=14.0), 10.65, places=2)
        self.assertAlmostEqual(snc.compute_post_stream_wait_sec(11.0, 0.35, min_natural_s=0.0, max_cap_s=2.2), 1.85, places=2)
        # 6) Anti-echo blocks literal few-shot bank replies
        self.assertTrue(snc.is_near_duplicate_reply("Trading queens keeps this way simpler, my brain appreciates it.", []))
        self.assertEqual(snc.LOCAL_PROMPT_RECENT_LINES_MAX, 8)

    def test_interactive_cursor_v2_thinking_hover_pulse_guards(self):
        import chess

        roi = {"left": 100, "top": 100, "width": 640, "height": 640}
        moved_pts: list[tuple[int, int]] = []

        class FakePlayer:
            _mouse_lock = None

            @staticmethod
            def get_cursor_pos():
                return (140, 140)

            @staticmethod
            def square_to_screen_xy(sq, _roi, _flipped, jitter=0.0):
                f = chess.square_file(sq)
                r = chess.square_rank(sq)
                return (140 + f * 80, 660 - r * 80)

            @staticmethod
            def smooth_move_to(tx, ty, _dur, **_kw):
                moved_pts.append((tx, ty))
                return True

        ok_lg, rsn_lg = lub.perform_thinking_hover_pulse(
            FakePlayer, roi, False, secs_left=120.0, lichess_gate_enabled=True, allow_non_nt_for_test=True
        )
        self.assertFalse(ok_lg)
        self.assertEqual(rsn_lg, "blocked_lichess_gate")

        ok_low, rsn_low = lub.perform_thinking_hover_pulse(
            FakePlayer, roi, False, secs_left=18.0, allow_non_nt_for_test=True
        )
        self.assertFalse(ok_low)
        self.assertEqual(rsn_low, "low_clock_skip")

        ok_mv, tag_mv = lub.perform_thinking_hover_pulse(
            FakePlayer,
            roi,
            False,
            primary_move=chess.Move.from_uci("e2e4"),
            alt_move=chess.Move.from_uci("d2d4"),
            last_opp_square=chess.E5,
            secs_left=120.0,
            allow_non_nt_for_test=True,
        )
        self.assertTrue(ok_mv)
        self.assertTrue(tag_mv in ("primary_from", "primary_to", "alt_from", "last_opp", "micro_drift"))
        self.assertEqual(len(moved_pts), 1)
        tx, ty = moved_pts[0]
        self.assertGreaterEqual(tx, roi["left"] + 24)
        self.assertLessEqual(tx, roi["left"] + roi["width"] - 24)
        self.assertGreaterEqual(ty, roi["top"] + 24)
        self.assertLessEqual(ty, roi["top"] + roi["height"] - 24)


if __name__ == "__main__":
    unittest.main()
