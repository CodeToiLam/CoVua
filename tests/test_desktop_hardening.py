# -*- coding: utf-8 -*-
"""Tests for Desktop hardening, extracted config_store/overlay_widgets, locks, Fair-Play timing & Local AI trimming."""

import json
import os
import tempfile
import threading
import unittest
from pathlib import Path

import config_store
import shiro_nim_client as snc


class TestDesktopHardening(unittest.TestCase):
    def test_config_store_atomic_concurrent_writes_and_mtime_cache(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_path = os.path.join(td, "test_cfg.json")
            config_store.clear_config_cache()
            errors = []

            def _writer(wid: int):
                try:
                    for i in range(15):
                        ok = config_store.save_config(cfg_path, {f"w{wid}": i, "shared": f"{wid}-{i}"})
                        if not ok:
                            errors.append(f"save failed {wid}-{i}")
                except Exception as exc:
                    errors.append(str(exc))

            threads = [threading.Thread(target=_writer, args=(w,)) for w in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=5.0)

            self.assertEqual(errors, [])
            leftovers = [p for p in Path(td).iterdir() if p.name.endswith(".tmp")]
            self.assertEqual(leftovers, [], "No temporary files should remain after atomic os.replace")
            data = config_store.load_config(cfg_path)
            for w in range(6):
                self.assertEqual(data[f"w{w}"], 14)

            # Mutating returned dict must not mutate internal cache
            data["local_llm_model"] = "mutated"
            self.assertEqual(config_store.load_config(cfg_path)["local_llm_model"], "qwen3.5:4b")

            # External file update invalidates mtime cache cleanly
            with open(cfg_path, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
            raw["local_llm_model"] = "qwen2.5:7b"
            with open(cfg_path, "w", encoding="utf-8") as fh:
                json.dump(raw, fh)
            # Bump mtime explicitly in case filesystem resolution is coarse
            st = os.stat(cfg_path)
            os.utime(cfg_path, ns=(st.st_atime_ns, st.st_mtime_ns + 5_000_000))
            self.assertEqual(config_store.load_config(cfg_path)["local_llm_model"], "qwen2.5:7b")

    def test_auto_moving_refcount_guard_and_analysis_version_lock(self):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        from PyQt6.QtWidgets import QApplication
        import chess_assistant as ca
        import overlay_widgets as ow

        self.assertIs(ca.BoardCanvasOverlay, ow.BoardCanvasOverlay)
        self.assertIs(ca.KatanaZeroDialogueWidget, ow.KatanaZeroDialogueWidget)
        self.assertIs(ca.RespondBarWidget, ow.RespondBarWidget)

        _app = QApplication.instance() or QApplication([])
        ctrl = ca.AssistantController.__new__(ca.AssistantController)
        ctrl._auto_moving_lock = threading.Lock()
        ctrl._auto_moving_count = 0
        ctrl.analysis_lock = threading.Lock()
        ctrl.analysis_version = 0

        self.assertFalse(ctrl.auto_moving)
        with ctrl._auto_moving_guard():
            self.assertTrue(ctrl.auto_moving)
            try:
                with ctrl._auto_moving_guard():
                    self.assertTrue(ctrl.auto_moving)
                    raise RuntimeError("boom")
            except RuntimeError:
                pass
            # Outer guard is still active!
            self.assertTrue(ctrl.auto_moving)
        self.assertFalse(ctrl.auto_moving)

        def _bumper():
            for _ in range(100):
                ctrl._bump_analysis_version()

        ts = [threading.Thread(target=_bumper) for _ in range(4)]
        for t in ts:
            t.start()
        for t in ts:
            t.join(timeout=5.0)
        self.assertEqual(ctrl.analysis_version, 400)

        ar = ca.AnalysisResult(move_meta={"sym": "!!", "tag": "Brilliant", "color": "#06b6d4"})
        self.assertEqual(ar.move_meta["sym"], "!!")

    def test_trim_payload_drops_oldest_recent_lines_gradually(self):
        ring = [f"Unique comment number {i} on this square." for i in range(14)]
        payload = snc.build_shiro_payload(
            chat_language="en",
            board_fact="Knight->f3 | cap:none | check:none | tactic:none",
            eval_text="+0.20",
            commentary_tier="CASUAL_PRO",
            facet="TRICKSTER",
            use_few_shot_v47=True,
            recent_lines=ring,
        )
        # Budget big enough for system prompt + newest lines, too small for all 14 lines
        trimmed = snc.trim_payload_to_ceiling(payload, 650)
        u_txt = trimmed["messages"][-1]["content"]
        self.assertIn("[RECENT_LINES_DO_NOT_REPEAT]:", u_txt)
        self.assertIn("Unique comment number 13", u_txt)
        self.assertNotIn("Unique comment number 0 ", u_txt)

    def test_is_near_duplicate_reply_checks_persisted_recent_lines(self):
        # Empty short chat history, duplicate lives only in persisted 20-line ring
        ring = [f"Line {i} something totally unrelated." for i in range(15)]
        ring[12] = "Keeping that knight centralized stops counterplay."
        self.assertTrue(
            snc.is_near_duplicate_reply(
                "Keeping that knight centralized stops all counterplay!",
                [],
                recent_lines=ring,
            )
        )
        self.assertFalse(
            snc.is_near_duplicate_reply(
                "Fresh pawn push cracks open the queenside file.",
                [],
                recent_lines=ring,
            )
        )


if __name__ == "__main__":
    unittest.main()
