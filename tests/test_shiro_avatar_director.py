# -*- coding: utf-8 -*-
import unittest

import shiro_avatar_director as sad


class TestShiroAvatarDirector(unittest.TestCase):
    def test_exact_14_unique_webp_clips(self):
        self.assertEqual(len(sad.ALL_AVATAR_CLIP_FILENAMES), sad.AVATAR_CLIP_COUNT)
        self.assertEqual(len(set(sad.ALL_AVATAR_CLIP_FILENAMES)), 14)
        for fn in sad.ALL_AVATAR_CLIP_FILENAMES:
            self.assertTrue(fn.endswith(".webp"))

    def test_priority_tiers_and_talk_hold_frame(self):
        d = sad.ShiroAvatarDirector("TRICKSTER")
        snap = d.step(0)
        self.assertEqual(snap.tier, sad.TIER_IDLE)
        self.assertEqual(snap.filename, "idle_trickster.webp")
        self.assertEqual(snap.mouth_shape, "closed")

        d.set_talking(True, 100)
        snap = d.step(150, 0.8)
        self.assertEqual(snap.tier, sad.TIER_TALK)
        self.assertEqual(snap.filename, "talk_trickster.webp")
        self.assertEqual(snap.mouth_shape, "open")

        d.set_talking(False, 200)
        snap = d.step(200 + sad.AVATAR_TALK_HOLD_MS - 10, 0.4)
        self.assertEqual(snap.tier, sad.TIER_TALK)
        self.assertTrue(snap.in_talk_hold)

        snap = d.step(200 + sad.AVATAR_TALK_HOLD_MS + 10, 0.4)
        self.assertEqual(snap.tier, sad.TIER_IDLE)
        self.assertFalse(snap.in_talk_hold)

        d.set_talking(True, 500)
        self.assertTrue(d.trigger_reaction("react_yandere_jumpscare", 500))
        snap = d.step(700)
        self.assertEqual(snap.tier, sad.TIER_REACTION)
        self.assertEqual(snap.clip_id, "react_yandere_jumpscare")
        self.assertEqual(snap.mouth_shape, "open")

        snap = d.step(500 + 1405)
        self.assertEqual(snap.tier, sad.TIER_TALK)

    def test_blink_reaction_mouth_and_fx(self):
        for i in range(1, 51):
            ms = sad.compute_blink_interval_ms(i * 31)
            self.assertGreaterEqual(ms, sad.AVATAR_BLINK_MIN_MS)
            self.assertLessEqual(ms, sad.AVATAR_BLINK_MAX_MS)

        self.assertEqual(sad.resolve_reaction_clip_id("muzio_gambit"), "react_yandere_jumpscare")
        self.assertEqual(sad.resolve_reaction_clip_id("bot_move", tilt=8.2), "react_yandere_jumpscare")
        self.assertEqual(sad.resolve_reaction_clip_id("victory"), "react_victory_smug")
        self.assertEqual(sad.resolve_reaction_clip_id("defeat"), "react_defeat_glitch")
        self.assertEqual(sad.resolve_reaction_clip_id("time_scramble"), "react_time_scramble_panic")
        self.assertEqual(sad.resolve_reaction_clip_id("player_blunder"), "react_player_blunder_taunt")
        self.assertEqual(sad.resolve_reaction_clip_id("brilliant"), "react_gambit_brilliant")

        self.assertEqual(sad.resolve_mouth_shape(False, 0.9, 100), "closed")
        self.assertEqual(sad.resolve_mouth_shape(True, 0.8, 100), "open")
        self.assertEqual(sad.resolve_mouth_shape(True, 0.4, 100), "half")

        self.assertEqual(
            sad.detect_fx_from_text("[shake]NO![/shake] [glitch]bug[/glitch]"),
            {"shake": True, "wave": False, "glitch": True},
        )


if __name__ == "__main__":
    unittest.main()
