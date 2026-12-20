# -*- coding: utf-8 -*-
import io
import json
import os
import unittest
from unittest.mock import patch

import shiro_nim_client as sn


class _FakeSSEResponse:
    def __init__(self, lines):
        self._lines = [ln.encode("utf-8") for ln in lines]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def __iter__(self):
        return iter(self._lines)


class TestShiroNimClient(unittest.TestCase):
    def test_payload_disables_thinking_and_bounds_tokens(self):
        payload = sn.build_shiro_payload(
            tilt=7.2,
            confidence=6.0,
            fatigue=1.5,
            mood_label="Yandere Khô Máu ♡",
            event_desc="King's Gambit Muzio",
            decided_move_desc="nhập thành ngắn cho Vua an toàn (thí quân kiểu Gambit)",
            user_message="Dám thí Mã không em?",
            eval_text="+1.20",
        )
        self.assertEqual(payload["model"], "qwen/qwen4-35b-a3b")
        self.assertTrue(payload["stream"])
        self.assertEqual(payload["max_tokens"], 90)
        self.assertEqual(payload["temperature"], 0.75)
        self.assertEqual(payload["reasoning_effort"], "none")
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": False})
        self.assertIn("Dám thí Mã không em?", payload["messages"][1]["content"])

    def test_resolve_api_key_prefers_env_over_config(self):
        with patch.dict(os.environ, {"NVIDIA_API_KEY": "env-test-key"}, clear=False):
            self.assertEqual(sn.resolve_nvidia_api_key({"nvidia_api_key": "cfg-key"}), "env-test-key")
        with patch.dict(os.environ, {"NVIDIA_API_KEY": ""}, clear=False):
            self.assertEqual(sn.resolve_nvidia_api_key({"nvidia_api_key": "cfg-key"}), "cfg-key")
            self.assertEqual(sn.resolve_nvidia_api_key({}), "")

    def test_smart_bypass_and_quota_guard(self):
        ok, rsn = sn.should_invoke_shiro_llm(
            ai_chat_enabled=False, has_api_key=True, secs_left=120, is_user_chat=True
        )
        self.assertFalse(ok)
        self.assertEqual(rsn, "ai_chat_off")

        ok, rsn = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True, has_api_key=True, secs_left=10.0, is_user_chat=True
        )
        self.assertFalse(ok)
        self.assertEqual(rsn, "low_clock_bypass")

        ok, rsn = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True,
            has_api_key=True,
            secs_left=120,
            planned_delay_s=0.25,
            is_recapture_or_premove=True,
            is_peak_event=True,
        )
        self.assertFalse(ok)
        self.assertEqual(rsn, "fast_recapture_bypass")

        ok, rsn = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True,
            has_api_key=True,
            secs_left=120,
            planned_delay_s=0.1,
            is_recapture_or_premove=True,
            is_user_chat=True,
        )
        self.assertTrue(ok)
        self.assertEqual(rsn, "user_chat_priority")

        qg = sn.ShiroQuotaGuard(max_per_minute=2, failure_cooldown_sec=20.0)
        qg.record(now=100.0)
        qg.record(now=105.0)
        self.assertFalse(qg.can_consume(now=110.0))
        self.assertTrue(qg.can_consume(now=165.0))

        # Failure cooldown pauses autonomous commentary after 2 failures, but user chat still bypasses cooldown
        self.assertFalse(qg.record_failure(now=200.0))
        self.assertTrue(qg.record_failure(now=201.0))
        self.assertGreater(qg.cooldown_remaining(now=205.0), 10.0)
        ok_auto, rsn_auto = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True, has_api_key=True, secs_left=120, is_peak_event=True, quota_guard=qg
        )
        # Note: cooldown_remaining uses monotonic clock when now=None; verify directly with real clock:
        qg_live = sn.ShiroQuotaGuard(max_per_minute=10, failure_cooldown_sec=25.0)
        qg_live.record_failure()
        qg_live.record_failure()
        ok_auto, rsn_auto = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True, has_api_key=True, secs_left=120, is_peak_event=True, quota_guard=qg_live
        )
        self.assertFalse(ok_auto)
        self.assertEqual(rsn_auto, "network_cooldown")
        ok_user, rsn_user = sn.should_invoke_shiro_llm(
            ai_chat_enabled=True, has_api_key=True, secs_left=120, is_user_chat=True, quota_guard=qg_live
        )
        self.assertTrue(ok_user)
        self.assertEqual(rsn_user, "user_chat_priority")
        qg_live.record_success()
        self.assertEqual(qg_live.cooldown_remaining(), 0.0)

    def test_sse_parse_and_stream_fallback(self):
        d1, done1 = sn.parse_sse_delta_line('data: {"choices":[{"delta":{"content":"Hihi "}}]}')
        self.assertEqual((d1, done1), ("Hihi ", False))
        d2, done2 = sn.parse_sse_delta_line("data: [DONE]")
        self.assertEqual((d2, done2), (None, True))

        # Missing key falls back cleanly
        res_no_key = sn.stream_shiro_thought(
            api_key="",
            payload=sn.build_shiro_payload(user_message="hi"),
            offline_fallback_text="offline cute~",
        )
        self.assertFalse(res_no_key["used_llm"])
        self.assertEqual(res_no_key["text"], "offline cute~")
        self.assertEqual(res_no_key["fallback_reason"], "missing_api_key")

        # Streaming success with mocked urlopen
        fake_resp = _FakeSSEResponse([
            'data: {"choices":[{"delta":{"content":"Hihi "}}]}\n',
            'data: {"choices":[{"delta":{"content":"anh coi chừng Vua nha~ ♡"}}]}\n',
            "data: [DONE]\n",
        ])
        seen = []
        with patch("urllib.request.urlopen", return_value=fake_resp):
            res_ok = sn.stream_shiro_thought(
                api_key="dummy-key",
                payload=sn.build_shiro_payload(decided_move_desc="đẩy Tốt mở trận"),
                on_delta=lambda _d, full: seen.append(full),
                offline_fallback_text="fallback",
            )
        self.assertTrue(res_ok["used_llm"])
        self.assertEqual(res_ok["text"], "Hihi anh coi chừng Vua nha~ ♡")
        self.assertEqual(len(seen), 2)

        # Network failure falls back cleanly
        with patch("urllib.request.urlopen", side_effect=OSError("boom")):
            res_err = sn.stream_shiro_thought(
                api_key="dummy-key",
                payload=sn.build_shiro_payload(user_message="hi"),
                offline_fallback_text="safe offline",
            )
        self.assertFalse(res_err["used_llm"])
        self.assertEqual(res_err["text"], "safe offline")

    def test_streamer_history_and_post_stream_wait(self):
        hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"turn {i}"} for i in range(10)]
        payload = sn.build_shiro_payload(
            mood_label="Ngọt ngào rình mồi",
            decided_move_desc="đẩy Tốt mở trận",
            recent_history=hist,
        )
        # 1 system + last 6 history + 1 user = 8 messages
        self.assertEqual(len(payload["messages"]), 8)
        self.assertIn("STREAMER", payload["messages"][0]["content"])
        self.assertIn("HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI", payload["messages"][0]["content"])
        # Math think delay blending
        self.assertAlmostEqual(sn.compute_post_stream_wait_sec(2.4, 0.9), 1.5, places=3)
        self.assertEqual(sn.compute_post_stream_wait_sec(1.5, 2.2), 0.0)
        self.assertAlmostEqual(sn.compute_post_stream_wait_sec(0.3, 0.2, min_natural_s=0.8), 0.6, places=3)


if __name__ == "__main__":
    unittest.main()
