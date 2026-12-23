# -*- coding: utf-8 -*-
import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import io
import json
import os
import unittest
from unittest.mock import patch

import shiro_nim_client as sn


class _FakeKeepAliveResponse:
    def __init__(self, lines, status=200, will_close=False):
        self._lines = [ln.encode("utf-8") for ln in lines]
        self.status = status
        self.will_close = will_close

    def __iter__(self):
        return iter(self._lines)

    def read(self):
        return b""


class _FakeHTTPSConnection:
    def __init__(self, response_plan):
        self._plan = response_plan
        self.closed = False
        self.requests = []
        self.timeout = None

    def request(self, method, path, body=None, headers=None):
        self.requests.append((method, path, body, dict(headers or {})))

    def getresponse(self):
        step = self._plan.pop(0)
        if isinstance(step, Exception):
            raise step
        return step

    def close(self):
        self.closed = True


def _build_minimal_chess_stub():
    import types

    chess = types.ModuleType("chess")
    chess.WHITE = True
    chess.BLACK = False
    chess.PAWN, chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN, chess.KING = 1, 2, 3, 4, 5, 6
    chess.SQUARES = list(range(64))
    chess.BB_SQUARES = [1 << sq for sq in range(64)]
    chess.square = lambda f, r: r * 8 + f
    chess.square_file = lambda sq: sq % 8
    chess.square_rank = lambda sq: sq // 8
    chess.square_name = lambda sq: f"{'abcdefgh'[sq % 8]}{sq // 8 + 1}"

    def _king_attacks(sq):
        f0, r0 = sq % 8, sq // 8
        bb = 0
        for df in (-1, 0, 1):
            for dr in (-1, 0, 1):
                if df == 0 and dr == 0:
                    continue
                nf, nr = f0 + df, r0 + dr
                if 0 <= nf <= 7 and 0 <= nr <= 7:
                    bb |= 1 << (nr * 8 + nf)
        return bb

    chess.BB_KING_ATTACKS = [_king_attacks(sq) for sq in range(64)]

    def _scan_forward(bb):
        sq = 0
        while bb:
            if bb & 1:
                yield sq
            bb >>= 1
            sq += 1

    chess.scan_forward = _scan_forward
    chess.between = lambda a, b: 0
    chess.ray = lambda a, b: 0

    class _Piece:
        def __init__(self, sym):
            self.color = sym.isupper()
            low = sym.lower()
            self.piece_type = {"p": 1, "n": 2, "b": 3, "r": 4, "q": 5, "k": 6}[low]
            self._sym = sym

        def symbol(self):
            return self._sym

    class _Move:
        def __init__(self, from_sq, to_sq, promotion=None):
            self.from_square = from_sq
            self.to_square = to_sq
            self.promotion = promotion

        @classmethod
        def from_uci(cls, uci):
            files = "abcdefgh"
            f1, r1 = files.index(uci[0]), int(uci[1]) - 1
            f2, r2 = files.index(uci[2]), int(uci[3]) - 1
            return cls(r1 * 8 + f1, r2 * 8 + f2)

    class _Board:
        def __init__(self, fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"):
            parts = fen.split(" ")
            self._pieces = {}
            rows = parts[0].split("/")
            for r_idx, row in enumerate(rows):
                rank = 7 - r_idx
                f_idx = 0
                for ch in row:
                    if ch.isdigit():
                        f_idx += int(ch)
                    else:
                        self._pieces[rank * 8 + f_idx] = _Piece(ch)
                        f_idx += 1
            self.turn = (parts[1] == "w") if len(parts) > 1 else True
            self.occupied_co = {True: 0, False: 0}
            self._rebuild_occ()

        def _rebuild_occ(self):
            self.occupied_co = {True: 0, False: 0}
            for sq, pc in self._pieces.items():
                self.occupied_co[pc.color] |= 1 << sq

        def piece_at(self, sq):
            return self._pieces.get(sq)

        def king(self, color):
            for sq, pc in self._pieces.items():
                if pc.color == color and pc.piece_type == chess.KING:
                    return sq
            return None

        def is_castling(self, move):
            pc = self.piece_at(move.from_square)
            return bool(pc and pc.piece_type == chess.KING and abs(chess.square_file(move.to_square) - chess.square_file(move.from_square)) == 2)

        def is_en_passant(self, _move):
            return False

        def is_capture(self, move):
            return move.to_square in self._pieces

        def copy(self, stack=False):
            b = _Board.__new__(_Board)
            b._pieces = dict(self._pieces)
            b.turn = self.turn
            b._rebuild_occ()
            return b

        def push(self, move):
            pc = self._pieces.pop(move.from_square, None)
            if pc is not None:
                self._pieces[move.to_square] = pc
            self.turn = not self.turn
            self._rebuild_occ()

        def _attacks_from(self, sq):
            pc = self._pieces.get(sq)
            if pc is None:
                return 0
            f0, r0 = sq % 8, sq // 8
            bb = 0
            if pc.piece_type == chess.KNIGHT:
                for df, dr in ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
                    nf, nr = f0 + df, r0 + dr
                    if 0 <= nf <= 7 and 0 <= nr <= 7:
                        bb |= 1 << (nr * 8 + nf)
            elif pc.piece_type == chess.PAWN:
                dr = 1 if pc.color else -1
                for df in (-1, 1):
                    nf, nr = f0 + df, r0 + dr
                    if 0 <= nf <= 7 and 0 <= nr <= 7:
                        bb |= 1 << (nr * 8 + nf)
            elif pc.piece_type == chess.KING:
                bb = chess.BB_KING_ATTACKS[sq]
            else:
                dirs = ()
                if pc.piece_type in (chess.BISHOP, chess.QUEEN):
                    dirs += ((1, 1), (1, -1), (-1, 1), (-1, -1))
                if pc.piece_type in (chess.ROOK, chess.QUEEN):
                    dirs += ((1, 0), (-1, 0), (0, 1), (0, -1))
                for df, dr in dirs:
                    for step in range(1, 8):
                        nf, nr = f0 + df * step, r0 + dr * step
                        if not (0 <= nf <= 7 and 0 <= nr <= 7):
                            break
                        tsq = nr * 8 + nf
                        bb |= 1 << tsq
                        if tsq in self._pieces:
                            break
            return bb

        def attacks(self, sq):
            return self._attacks_from(sq)

        def is_attacked_by(self, color, sq):
            for s, pc in self._pieces.items():
                if pc.color == color and (self._attacks_from(s) & (1 << sq)):
                    return True
            return False

        def is_check(self):
            ksq = self.king(self.turn)
            return bool(ksq is not None and self.is_attacked_by(not self.turn, ksq))

        def is_checkmate(self):
            return False

        def is_pinned(self, _color, _sq):
            return False

    chess.Move = _Move
    chess.Board = _Board
    return chess


class TestShiroNimClient(unittest.TestCase):
    def setUp(self):
        sn._DEFAULT_CIRCUIT_BREAKER.reset()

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
        self.assertEqual(payload["model"], "nvidia/nemotron-3.5-lightning-30b-a3b")
        self.assertTrue(payload["stream"])
        self.assertEqual(payload["max_tokens"], 75)
        self.assertEqual(payload["temperature"], 0.78)
        self.assertEqual(payload["top_p"], 0.9)
        self.assertEqual(payload["frequency_penalty"], 0.35)
        self.assertEqual(payload["presence_penalty"], 0.15)
        self.assertNotIn("enable_thinking", payload)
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

        # Streaming success + HTTP Keep-Alive reuse across 2 requests
        plan = [
            _FakeKeepAliveResponse([
                'data: {"choices":[{"delta":{"content":"Hihi "}}]}\n',
                'data: {"choices":[{"delta":{"content":"anh coi chừng Vua nha~ ♡"}}]}\n',
                "data: [DONE]\n",
            ]),
            _FakeKeepAliveResponse([
                'data: {"choices":[{"delta":{"content":"Nước hai mượt luôn~"}}]}\n',
                "data: [DONE]\n",
            ]),
        ]
        created = []

        def _factory(_host, _port, _timeout):
            c = _FakeHTTPSConnection(plan)
            created.append(c)
            return c

        ka_client = sn._NimKeepAliveClient(connection_factory=_factory)
        seen = []
        res_ok = sn.stream_shiro_thought(
            api_key="dummy-key",
            payload=sn.build_shiro_payload(decided_move_desc="đẩy Tốt mở trận"),
            on_delta=lambda _d, full: seen.append(full),
            offline_fallback_text="fallback",
            keep_alive_client=ka_client,
        )
        self.assertTrue(res_ok["used_llm"])
        self.assertEqual(res_ok["text"], "Hihi anh coi chừng Vua nha~ ♡")
        self.assertEqual(len(seen), 2)
        self.assertEqual(res_ok["elapsed_sec"] >= 0.0, True)

        res_ok2 = sn.stream_shiro_thought(
            api_key="dummy-key",
            payload=sn.build_shiro_payload(decided_move_desc="lên Mã áp sát"),
            offline_fallback_text="fallback",
            keep_alive_client=ka_client,
        )
        self.assertTrue(res_ok2["used_llm"])
        self.assertEqual(ka_client.created_connections, 1)
        self.assertEqual(created[0].requests[0][3].get("Connection"), "keep-alive")
        self.assertEqual(len(created[0].requests), 2)

        # Network failure falls back cleanly
        err_client = sn._NimKeepAliveClient(connection_factory=lambda _h, _p, _t: _FakeHTTPSConnection([OSError("boom")]))
        res_err = sn.stream_shiro_thought(
            api_key="dummy-key",
            payload=sn.build_shiro_payload(user_message="hi"),
            offline_fallback_text="safe offline",
            keep_alive_client=err_client,
        )
        self.assertFalse(res_err["used_llm"])
        self.assertEqual(res_err["text"], "safe offline")
        self.assertEqual(sn.HARD_TIMEOUT_SEC, 3.5)

    def test_keep_alive_stale_socket_reconnects_and_move60_token_ceiling(self):
        import http.client

        attempts = [0]
        plan1 = [http.client.RemoteDisconnected("stale")]
        plan2 = [
            _FakeKeepAliveResponse([
                'data: {"choices":[{"delta":{"content":"Vào lại rồi nè~"}}]}\n',
                "data: [DONE]\n",
            ])
        ]

        def _factory(_h, _p, _t):
            attempts[0] += 1
            return _FakeHTTPSConnection(plan1 if attempts[0] == 1 else plan2)

        ka = sn._NimKeepAliveClient(connection_factory=_factory)
        ka._conn = _factory("h", 443, 3.5)
        res = sn.stream_shiro_thought(
            api_key="dummy-key",
            payload=sn.build_shiro_payload(user_message="hello"),
            offline_fallback_text="offline",
            keep_alive_client=ka,
        )
        self.assertTrue(res["used_llm"])
        self.assertEqual(res["text"], "Vào lại rồi nè~")
        self.assertEqual(attempts[0], 2)

        # Move-60 worst-case token ceiling test (6 max history turns + all cognitive grounding tags + milestone_tag)
        long_hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": "a" * 260} for i in range(12)]
        payload = sn.build_shiro_payload(
            tilt=8.5,
            confidence=7.0,
            fatigue=6.2,
            mood_label="Yandere Khô Máu ♡",
            event_desc="Cao trào nước 60 tàn cuộc Xe Hậu",
            event_flag="SWEET_TRAP",
            maia_trap_prob=0.38,
            eval_drop=2.4,
            memory_tier="FADING_MEMORY",
            memory_retention=0.34,
            memory_motif_label="hàng ngang cuối",
            king_zone_summary="cụm Vua 3x3 nguy hiểm (5 ô bị ép, khiên 0 Tốt)",
            board_fact="Xe→d8 | ăn:không | chiếu:có | chiến thuật:ghim",
            milestone_tag="[Bắt bài: Anh lại hở đòn đòn ghim quen thuộc]",
            decided_move_desc="đưa Xe xuống chiếu ép hàng cuối",
            user_message="x" * 300,
            eval_text="+3.40",
            recent_history=long_hist,
            chat_language="vi",
        )
        self.assertEqual(len(payload["messages"]), 8)
        est_tokens = sn.estimate_payload_tokens(payload)
        self.assertLessEqual(est_tokens, 1150)
        self.assertIn("[Bắt bài:", payload["messages"][-1]["content"])

    def test_streamer_history_and_post_stream_wait(self):
        hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"turn {i}"} for i in range(10)]
        payload = sn.build_shiro_payload(
            mood_label="Ngọt ngào rình mồi",
            decided_move_desc="đẩy Tốt mở trận",
            recent_history=hist,
            chat_language="vi",
        )
        # 1 system + last 6 history + 1 user = 8 messages
        self.assertEqual(len(payload["messages"]), 8)
        self.assertIn("STREAMER", payload["messages"][0]["content"])
        self.assertIn("HẠN CHẾ TỐI ĐA ĐẶT CÂU HỎI", payload["messages"][0]["content"])
        # Math think delay blending
        self.assertAlmostEqual(sn.compute_post_stream_wait_sec(2.4, 0.9), 1.5, places=3)
        self.assertEqual(sn.compute_post_stream_wait_sec(1.5, 2.2), 0.0)
        self.assertAlmostEqual(sn.compute_post_stream_wait_sec(0.3, 0.2, min_natural_s=0.8), 0.6, places=3)

    def test_cognitive_streamer_sweet_trap_fading_memory_and_grounding(self):
        # 1) Human Trap Detector (SWEET_TRAP)
        trap_hit = sn.detect_sweet_trap(0.31, 1.45)
        self.assertTrue(trap_hit["is_sweet_trap"])
        self.assertEqual(trap_hit["event_flag"], "SWEET_TRAP")
        self.assertFalse(sn.detect_sweet_trap(0.24, 2.0)["is_sweet_trap"])
        self.assertFalse(sn.detect_sweet_trap(0.40, 1.1)["is_sweet_trap"])

        # 2) Ebbinghaus Fading Memory cue
        c_clear = sn.classify_fading_memory(0.68, motif_label="Bắt đôi")
        self.assertEqual(c_clear["tier"], "CLEAR_MEMORY")
        self.assertFalse(c_clear["requires_hesitate"])
        c_fade = sn.classify_fading_memory(0.34, motif_label="Hở Vua", is_king_zone_chunk=True)
        self.assertEqual(c_fade["tier"], "FADING_MEMORY")
        self.assertTrue(c_fade["requires_hesitate"])
        self.assertGreater(c_fade["extra_pause_s"], 0.4)
        self.assertEqual(sn.classify_fading_memory(0.15)["tier"], "NONE")

        # 3) VI backup payload keeps pure streaming text (NO JSON) and includes grounding lines
        payload = sn.build_shiro_payload(
            event_flag="SWEET_TRAP",
            maia_trap_prob=0.31,
            eval_drop=1.45,
            memory_tier="FADING_MEMORY",
            memory_retention=0.34,
            memory_motif_label="Hở Vua",
            king_zone_summary="cụm Vua 3x3 nguy hiểm (4 ô bị ép, khiên 1 Tốt)",
            board_fact="Tốt→e4 | ăn:không | chiếu:không | chiến thuật:không",
            decided_move_desc="đẩy Tốt mở trận",
            chat_language="vi",
        )
        self.assertTrue(payload["stream"])
        self.assertIn("KHÔNG dùng JSON", payload["messages"][0]["content"])
        user_msg = payload["messages"][1]["content"]
        self.assertIn("SWEET_TRAP", user_msg)
        self.assertIn("KÝ ỨC MỜ NHẠT 34%", user_msg)
        self.assertIn("SỰ THẬT BÀN CỜ", user_msg)

        # 4) [HESITATE] marker stripped smoothly during streaming
        clean, has_hes = sn.extract_hesitate_marker("Ủa thế này quen quen [HESITATE] mà quên mất nhánh sau rồi~")
        self.assertTrue(has_hes)
        self.assertNotIn("[HESITATE]", clean)
        self.assertIn("...", clean)

        # 5) Caïssa-Lite & CHREST 3x3 King-zone test (zero-skip: uses real python-chess or faithful stub)
        import sys
        prev_chess = sys.modules.get("chess")
        need_stub = prev_chess is None or not hasattr(prev_chess, "BB_KING_ATTACKS")
        if need_stub:
            chess = _build_minimal_chess_stub()
            sys.modules["chess"] = chess
        else:
            chess = prev_chess
        try:
            b = chess.Board()
            fact = sn.extract_caissa_lite_fact(b, chess.Move.from_uci("e2e4"))
            self.assertEqual(fact, "Tốt→e4 | ăn:không | chiếu:không | chiến thuật:không")

            fact_en = sn.extract_caissa_lite_fact(b, chess.Move.from_uci("e2e4"), lang="en")
            self.assertEqual(fact_en, "Pawn→e4 | cap:none | check:none | tactic:none")

            fork_b = chess.Board("r1bqk2r/pppp1ppp/2n2n2/2b1p1N1/2B1P3/8/PPPP1PPP/RNBQK2R w KQkq - 4 4")
            fork_fact = sn.extract_caissa_lite_fact(fork_b, chess.Move.from_uci("g5f7"))
            self.assertIn("Mã→f7 | ăn:Tốt", fork_fact)
            self.assertIn("bắt đôi", fork_fact)

            pin_b = chess.Board("r1bqkbnr/ppp2ppp/2n5/3pp3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3")
            pin_fact = sn.extract_caissa_lite_fact(pin_b, chess.Move.from_uci("f1b5"))
            self.assertIn("ghim", pin_fact)

            kz_danger = sn.extract_king_zone_chunk(
                chess.Board("r4rk1/ppp2ppp/8/8/6n1/5q2/PPPP3P/RNBQR1K1 w - - 0 12"),
                chess.WHITE,
            )
            self.assertGreaterEqual(kz_danger["danger_score"], 4.2)
            self.assertIn("King 3x3 danger", kz_danger["summary_en"])
        finally:
            if need_stub:
                if prev_chess is None:
                    sys.modules.pop("chess", None)
                else:
                    sys.modules["chess"] = prev_chess

    def test_english_default_and_voice_off(self):
        self.assertEqual(sn.DEFAULT_CHAT_LANGUAGE, "en")
        self.assertFalse(sn.DEFAULT_VOICE_ENABLED)

        with open(os.path.join(_ROOT, "chess_overlay_config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg.get("chat_language"), "en")
        self.assertIs(cfg.get("voice_enabled"), False)

        payload_en = sn.build_shiro_payload(
            event_flag="SWEET_TRAP",
            maia_trap_prob=0.35,
            eval_drop=1.7,
            memory_tier="FADING_MEMORY",
            memory_retention=0.32,
            memory_motif_label="fork",
            neural_tag="[Brain: Yandere spike!]",
            board_fact="Knight→f7 | cap:Pawn | check:none | tactic:fork",
            decided_move_desc=sn.describe_move_natural(san="Nxf7", uci="g5f7", is_capture=True, is_gambit_sac=True),
            user_message="danh hay qua em oi",
        )
        self.assertIn("English Chess VTuber", payload_en["messages"][0]["content"])
        self.assertIn("Vietnamese", payload_en["messages"][0]["content"])
        self.assertIn("SWEET_TRAP(", payload_en["messages"][1]["content"])
        self.assertIn("[FACT]:", payload_en["messages"][1]["content"])
        self.assertLess(sn.estimate_payload_tokens(payload_en), 220)

        for key in sn.OFFLINE_FALLBACK_EN:
            reply = sn.build_offline_shiro_reply(event_key=key)
            self.assertTrue(len(reply) > 10, f"Empty EN reply for {key}")

    def test_en_mode_strips_vietnamese_prompts_and_history(self):
        # Dialogue angle seeds in EN must never contain Vietnamese
        for _ in range(20):
            angle = sn.pick_next_dialogue_angle("en")
            self.assertFalse(sn.contains_vietnamese_text(angle), f"VI leak in EN angle: {angle}")

        # Passing Vietnamese mood/milestone/neural/event/history into EN payload must not leak VI
        payload = sn.build_shiro_payload(
            mood_label="🔪 Yandere Khô Máu ♡",
            memory_tier="CLEAR_MEMORY",
            memory_retention=0.80,
            memory_motif_label="hàng ngang cuối",
            milestone_tag="[Bắt bài: Anh lại hở đòn ghim]",
            neural_tag="[Não: Bùng nổ Yandere!]",
            event_desc="Phát hiện bẫy/lỗi đắt giá",
            decided_move_desc="đưa Xe xuống chiếu ép hàng cuối",
            board_fact="Xe→d8 | ăn:không | chiếu:có | chiến thuật:ghim",
            recent_history=[
                {"role": "user", "content": "hi shiro"},
                {"role": "assistant", "content": "Hihi em nhớ rõ bẫy cũ này rồi nha~ không sập lần hai đâu ♡"},
                {"role": "assistant", "content": "Ooh nice try, senpai~ ☆"},
            ],
            chat_language="en",
        )
        # System prompt mentions "Vietnamese" only as an instruction; check user message + assistant history
        self.assertEqual(len(payload["messages"]), 4)
        self.assertEqual(payload["messages"][2]["content"], "Ooh nice try, senpai~ ☆")
        user_msg = payload["messages"][-1]["content"]
        self.assertFalse(sn.contains_vietnamese_text(user_msg), f"VI leaked into EN user prompt: {user_msg}")
        self.assertIn("Yandere Berserk", user_msg)
        self.assertIn("back rank", user_msg)
        self.assertIn("[Brain: Yandere spike!]", user_msg)

        # Loanwords like "déjà vu" must NOT trigger Vietnamese detector
        self.assertFalse(sn.contains_vietnamese_text("Hmm, déjà vu hit me hard..."))
        self.assertTrue(sn.contains_vietnamese_text("Ủa thế này quen quen mà quên mất nhánh sau rồi"))
        self.assertTrue(sn.contains_vietnamese_text("Hihi anh coi chừng Vua nha~"))

    def test_think_strip_retry_drop_reasoning_effort_and_safe_warning(self):
        # 1) <think>...</think> and unclosed <think> stripping
        self.assertEqual(
            sn.strip_thinking_blocks("<think>hidden plan</think>Sharp move on f7!"),
            "Sharp move on f7!",
        )
        self.assertEqual(
            sn.strip_thinking_blocks("Locking Knight to f7.<think>unclosed tail..."),
            "Locking Knight to f7.",
        )
        self.assertEqual(
            sn.strip_thinking_blocks("Ready <thi", hide_partial_tag=True),
            "Ready",
        )

        # 2) HTTP 400 rejecting reasoning_effort drops it and retries cleanly once without leaking API key
        class _ErrResp:
            status = 400
            will_close = True
            def read(self):
                return b'{"error":"Extra inputs are not permitted: reasoning_effort"}'

        sent_bodies = []
        plan = [
            _ErrResp(),
            _FakeKeepAliveResponse([
                'data: {"choices":[{"delta":{"content":"<think>let me think</think>"}}]}\n',
                'data: {"choices":[{"delta":{"content":"Clean fork on f7!"}}]}\n',
                "data: [DONE]\n",
            ]),
        ]

        class _RecordingConn(_FakeHTTPSConnection):
            def request(self, method, path, body=None, headers=None):
                sent_bodies.append(json.loads(body.decode("utf-8")))
                super().request(method, path, body=body, headers=headers)

        ka = sn._NimKeepAliveClient(connection_factory=lambda _h, _p, _t: _RecordingConn(plan))
        logs = []
        deltas = []
        res = sn.stream_shiro_thought(
            api_key="nvapi-SECRET-KEY-XYZ",
            payload=sn.build_shiro_payload(decided_move_desc="sending knight to f7"),
            on_delta=lambda _d, full: deltas.append(full),
            offline_fallback_text="fallback",
            keep_alive_client=ka,
            log_fn=logs.append,
        )
        self.assertTrue(res["used_llm"])
        self.assertEqual(res["text"], "Clean fork on f7!")
        self.assertEqual(len(sent_bodies), 2)
        self.assertIn("reasoning_effort", sent_bodies[0])
        self.assertNotIn("reasoning_effort", sent_bodies[1])
        self.assertNotIn("enable_thinking", sent_bodies[0])
        self.assertEqual(sent_bodies[1]["chat_template_kwargs"], {"enable_thinking": False})
        self.assertTrue(all("<think>" not in d.lower() for d in deltas))
        self.assertTrue(any("HTTP 400" in ln for ln in logs))
        self.assertTrue(all("SECRET-KEY-XYZ" not in ln for ln in logs))

    def test_move_first_sync_plan_high_salience_and_anti_repetition(self):
        # Move-First / Talk-Async plan
        p_rich = sn.compute_talk_sync_plan(95.0, is_first_move=False)
        self.assertFalse(p_rich["move_first_immediate"])
        self.assertAlmostEqual(p_rich["wait_budget_sec"], 1.8)
        self.assertAlmostEqual(p_rich["async_timeout_sec"], 4.5)

        p_low = sn.compute_talk_sync_plan(42.0, is_first_move=False)
        self.assertTrue(p_low["move_first_immediate"])
        self.assertEqual(p_low["wait_budget_sec"], 0.0)
        self.assertAlmostEqual(p_low["async_timeout_sec"], 4.5)

        p_first = sn.compute_talk_sync_plan(180.0, is_first_move=True)
        self.assertTrue(p_first["move_first_immediate"])
        self.assertEqual(p_first["wait_budget_sec"], 0.0)

        # High-salience gating suppresses routine quiet moves until interval 4
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, quiet_moves_since_last_talk=2),
            (False, "calm_move_throttled"),
        )
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, quiet_moves_since_last_talk=4),
            (True, "periodic_quiet_talk"),
        )
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, move_badge="??"),
            (True, "salience_badge"),
        )
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, is_gambit_sac=True),
            (True, "salience_gambit_sac"),
        )
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, eval_swing=-1.1),
            (True, "salience_eval_swing"),
        )
        self.assertEqual(
            sn.should_invoke_shiro_llm(ai_chat_enabled=True, has_api_key=True, secs_left=120, facet_switched=True),
            (True, "salience_facet_shift"),
        )

        # 4-line [RECENT_LINES_DO_NOT_REPEAT] injection
        hist = [
            {"role": "assistant", "content": "Line one knight push."},
            {"role": "assistant", "content": "Line two bishop pin."},
            {"role": "assistant", "content": "Line three rook lift."},
            {"role": "assistant", "content": "Line four queen check."},
            {"role": "assistant", "content": "Line five pawn storm."},
        ]
        pl = sn.build_shiro_payload(
            board_fact="Knight->f7 | cap:Pawn | check:none | tactic:fork",
            recent_history=hist,
            chat_language="en",
        )
        u_txt = pl["messages"][-1]["content"]
        self.assertIn("[RECENT_LINES_DO_NOT_REPEAT]:", u_txt)
        self.assertIn("Line five pawn storm.", u_txt)
        self.assertIn("Line two bishop pin.", u_txt)
        self.assertNotIn("Line one knight push.", u_txt)

    def test_dynamic_offline_fallback_and_25_turn_non_repeating_shuffle_bag(self):
        # Context-rich dynamic templates inject real piece/square/gambit/eval/plan
        dyn_en = sn.build_offline_shiro_reply(
            is_move_context=True,
            board_fact="Knight→f7 | cap:Pawn | check:none | tactic:fork",
            gambit_name="Muzio Gambit",
            eval_text="+2.10",
            if_line="If-Plan: if King moves, Rook swings.",
            chat_language="en",
        )
        self.assertIn("Knight to f7", dyn_en)
        self.assertIn("Pawn", dyn_en)
        self.assertIn("+2.10", dyn_en)

        # 25 consecutive EN dynamic fallback draws must produce 25 distinct lines
        seen_en = {
            sn.build_offline_shiro_reply(
                is_move_context=True,
                board_fact="Bishop→c4 | cap:none | check:none | tactic:none",
                gambit_name="King's Gambit",
                eval_text="+0.8",
                chat_language="en",
            )
            for _ in range(25)
        }
        self.assertEqual(len(seen_en), 25)

        # 25 consecutive VI dynamic fallback draws must produce 25 distinct lines
        seen_vi = {
            sn.build_offline_shiro_reply(
                is_move_context=True,
                board_fact="Mã→f3 | ăn:không | chiếu:không | chiến thuật:không",
                gambit_name="Stafford Gambit",
                eval_text="+0.5",
                chat_language="vi",
            )
            for _ in range(25)
        }
        self.assertEqual(len(seen_vi), 25)

    def test_multi_model_circuit_breaker_failover_and_overrides(self):
        # 1) Default priority list & env/config override
        self.assertEqual(
            list(sn.DEFAULT_NIM_MODELS),
            [
                "nvidia/nemotron-3.5-lightning-30b-a3b",
                "nvidia/nemotron-3.5-bolt-e4b",
                "nvidia/nemotron-3.5-super-vl-120b-a12b",
            ],
        )
        self.assertEqual(sn.SHIRO_MODEL, sn.DEFAULT_NIM_MODELS[0])
        old_env = os.environ.pop("NVIDIA_NIM_MODEL", None)
        try:
            self.assertEqual(
                sn.resolve_nim_models({"shiro_nim_model": "custom/fast-model"})[0],
                "custom/fast-model",
            )
            os.environ["NVIDIA_NIM_MODEL"] = "env/priority-model"
            resolved = sn.resolve_nim_models({"shiro_nim_model": "custom/fast-model"})
            self.assertEqual(resolved[0], "env/priority-model")
            self.assertEqual(resolved[1:], list(sn.DEFAULT_NIM_MODELS))
        finally:
            if old_env is not None:
                os.environ["NVIDIA_NIM_MODEL"] = old_env
            else:
                os.environ.pop("NVIDIA_NIM_MODEL", None)

        # 2) Circuit breaker cools down for 3 minutes and auto-reopens #1 afterwards
        cb = sn.NimModelCircuitBreaker(cooldown_sec=180.0)
        cb.mark_failed(sn.DEFAULT_NIM_MODELS[0], "http_503", now=1000.0)
        self.assertTrue(cb.is_open(sn.DEFAULT_NIM_MODELS[0], now=1050.0))
        self.assertEqual(cb.get_active_model(list(sn.DEFAULT_NIM_MODELS), now=1050.0), sn.DEFAULT_NIM_MODELS[1])
        self.assertFalse(cb.is_open(sn.DEFAULT_NIM_MODELS[0], now=1181.0))
        self.assertEqual(cb.get_active_model(list(sn.DEFAULT_NIM_MODELS), now=1181.0), sn.DEFAULT_NIM_MODELS[0])

        # 3) Live stream failover #1 (HTTP 202 pending) -> #2 (HTTP 503) -> #3 (success)
        class _StatusResp:
            def __init__(self, status: int, body: bytes = b""):
                self.status = status
                self._body = body
                self.will_close = True
            def read(self):
                return self._body

        sent_models = []
        class _RecordingConn(_FakeHTTPSConnection):
            def request(self, method, path, body=None, headers=None):
                sent_models.append(json.loads(body.decode("utf-8"))["model"])
                super().request(method, path, body=body, headers=headers)

        plan_ok_on_3 = [
            _StatusResp(202, b'{"status":"pending"}'),
            _StatusResp(503, b'{"error":"overloaded"}'),
            _FakeKeepAliveResponse([
                'data: {"choices":[{"delta":{"content":"Super-VL got your back!"}}]}\n',
                "data: [DONE]\n",
            ]),
        ]
        ka = sn._NimKeepAliveClient(connection_factory=lambda _h, _p, _t: _RecordingConn(plan_ok_on_3))
        cb_live = sn.NimModelCircuitBreaker(cooldown_sec=180.0)
        res = sn.stream_shiro_thought(
            api_key="nvapi-TEST-KEY",
            payload=sn.build_shiro_payload(decided_move_desc="knight to f7"),
            offline_fallback_text="Offline fallback text",
            keep_alive_client=ka,
            circuit_breaker=cb_live,
            models=list(sn.DEFAULT_NIM_MODELS),
        )
        self.assertTrue(res["used_llm"])
        self.assertEqual(res["text"], "Super-VL got your back!")
        self.assertEqual(res["active_model"], sn.DEFAULT_NIM_MODELS[2])
        self.assertEqual(sent_models, list(sn.DEFAULT_NIM_MODELS))
        self.assertTrue(cb_live.is_open(sn.DEFAULT_NIM_MODELS[0]))
        self.assertTrue(cb_live.is_open(sn.DEFAULT_NIM_MODELS[1]))
        self.assertFalse(cb_live.is_open(sn.DEFAULT_NIM_MODELS[2]))

        # 4) All 3 models failing (429, 502, 504) -> Dynamic Offline Fallback
        sent_models_all_fail = []
        class _RecordingConnFail(_FakeHTTPSConnection):
            def request(self, method, path, body=None, headers=None):
                sent_models_all_fail.append(json.loads(body.decode("utf-8"))["model"])
                super().request(method, path, body=body, headers=headers)

        plan_all_fail = [
            _StatusResp(429, b'{"error":"rate limit"}'),
            _StatusResp(502, b'{"error":"bad gateway"}'),
            _StatusResp(504, b'{"error":"gateway timeout"}'),
        ]
        ka_fail = sn._NimKeepAliveClient(connection_factory=lambda _h, _p, _t: _RecordingConnFail(plan_all_fail))
        cb_fail = sn.NimModelCircuitBreaker(cooldown_sec=180.0)
        res_off = sn.stream_shiro_thought(
            api_key="nvapi-TEST-KEY",
            payload=sn.build_shiro_payload(decided_move_desc="knight to f7"),
            offline_fallback_text="Dynamic offline line",
            keep_alive_client=ka_fail,
            circuit_breaker=cb_fail,
            models=list(sn.DEFAULT_NIM_MODELS),
        )
        self.assertFalse(res_off["used_llm"])
        self.assertEqual(res_off["text"], "Dynamic offline line")
        self.assertEqual(sent_models_all_fail, list(sn.DEFAULT_NIM_MODELS))
        self.assertEqual(cb_fail.get_candidate_models(list(sn.DEFAULT_NIM_MODELS)), [])


if __name__ == "__main__":
    unittest.main()
