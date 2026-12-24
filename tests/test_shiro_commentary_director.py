"""Unit tests for Shiro Natural Commentary v4.7 (Python parity mirror + Lichess tag stripping)."""

from __future__ import annotations

import re
import unittest

import shiro_commentary_director as cd
import shiro_facets_plan as fp
import shiro_lichess_gate as lg
import shiro_nim_client as nim


class TestShiroCommentaryDirectorV47(unittest.TestCase):
    def test_bank_schema_size_and_zero_pollution(self) -> None:
        self.assertEqual(cd.DIALOGUE_SCHEMA_VERSION, "4.7.0")
        self.assertEqual(cd.SHIRO_DIALOGUE_BANK_V47["schemaVersion"], "4.7.0")

        all_lines = cd.list_all_bank_lines_v47()
        self.assertGreaterEqual(len(all_lines), 160)

        polluted = []
        for line in all_lines:
            hits = cd.find_banned_dialogue_terms(line)
            if hits:
                polluted.append((line, hits))
        self.assertEqual(polluted, [], f"Polluted lines found: {polluted}")

    def test_casual_pro_has_no_shake_or_glitch_tags(self) -> None:
        for lang in ("vi", "en"):
            for facet_map in cd.SHIRO_DIALOGUE_BANK_V47["tiers"]["CASUAL_PRO"][lang].values():
                for sit, lines in facet_map.items():
                    for line in lines:
                        self.assertIsNone(
                            re.search(r"\[(?:shake|glitch)\]", line, re.IGNORECASE),
                            f"CASUAL_PRO {lang}/{sit} leaked shake/glitch: {line}",
                        )

    def test_facets_plan_banks_zero_legacy_glyphs(self) -> None:
        for bank in (
            fp.FACET_QUIET_STREAMER_EN,
            fp.SHIRO_TRIGGER_BANK_EN,
            fp.SHIRO_TRIGGER_BANK_VI,
            fp.IDLE_CHATTER_BANK_EN,
            fp.IDLE_CHATTER_BANK_VI,
            fp.ARROW_BANTER_BANK_EN,
            fp.ARROW_BANTER_BANK_VI,
        ):
            for lines in bank.values():
                for line in lines:
                    self.assertEqual(cd.find_banned_dialogue_terms(line), [], f"Banned term in {line}")
                    self.assertIsNone(re.search(r"[♡☆ㅠㅠ]", line), f"Legacy glyph in {line}")

    def test_silence_budget_and_cooldown_breakers(self) -> None:
        d = cd.ShiroCommentaryDirector()
        rng = lambda: 0.25

        first = d.decide(ply=2, eval_delta_cp=10, facet="TRICKSTER", lang="vi", rng_fn=rng)
        self.assertTrue(first.should_speak)
        self.assertEqual(first.tier, "CASUAL_PRO")
        expected_cd = cd.compute_silence_cooldown_ply(2)
        self.assertTrue(3 <= expected_cd <= 5)
        self.assertEqual(first.cooldown_remaining, expected_cd)

        for i in range(1, expected_cd + 1):
            quiet = d.decide(ply=2 + i, eval_delta_cp=20, facet="TRICKSTER", lang="vi", rng_fn=rng)
            self.assertFalse(quiet.should_speak)
            self.assertEqual(quiet.tier, "SILENT")
            self.assertEqual(quiet.reason, "silence_budget")

        after = d.decide(ply=2 + expected_cd + 1, eval_delta_cp=5, facet="TRICKSTER", lang="vi", rng_fn=rng)
        self.assertTrue(after.should_speak)
        self.assertEqual(after.tier, "CASUAL_PRO")

        # High salience breaks cooldown immediately
        blunder = d.decide(ply=10, eval_drop_cp=180, lang="vi", rng_fn=rng)
        self.assertEqual(blunder.tier, "SPICY_REACT")
        self.assertEqual(blunder.reason, "salience_break")

        brilliant = d.decide(ply=11, is_brilliant_opp=True, lang="vi", rng_fn=rng)
        self.assertEqual(brilliant.tier, "SPICY_REACT")
        self.assertEqual(brilliant.situation, "brilliant_opp")

        # Overdrive capped at 2 per game
        od1 = d.decide(ply=12, is_sacrifice=True, lang="vi", rng_fn=rng)
        self.assertEqual(od1.tier, "OVERDRIVE_HYPE")
        self.assertTrue(od1.avatar_reaction)
        self.assertEqual(od1.overdrive_count, 1)

        od2 = d.decide(ply=13, is_forced_mate=True, lang="vi", rng_fn=rng)
        self.assertEqual(od2.tier, "OVERDRIVE_HYPE")
        self.assertTrue(od2.avatar_reaction)
        self.assertEqual(od2.overdrive_count, cd.OVERDRIVE_MAX_PER_GAME)

        od3 = d.decide(ply=14, is_hung_queen=True, lang="vi", rng_fn=rng)
        self.assertEqual(od3.tier, "SPICY_REACT")
        self.assertEqual(od3.reason, "overdrive_capped_downgrade")
        self.assertFalse(od3.avatar_reaction)
        self.assertEqual(od3.overdrive_count, cd.OVERDRIVE_MAX_PER_GAME)

    def test_v47_prompt_and_nim_payload_wiring(self) -> None:
        for lang in ("vi", "en"):
            self.assertEqual(len(cd.SHIRO_DIALOGUE_BANK_V47["fewShot"][lang]), 6)
            prompt = cd.build_v47_system_prompt(lang=lang, tier="SPICY_REACT", facet="COLD_PRODIGY")
            self.assertIn("SPICY_REACT", prompt)
            self.assertIn("COLD_PRODIGY", prompt)
            for ex in cd.SHIRO_DIALOGUE_BANK_V47["fewShot"][lang]:
                self.assertIn(ex["reply"], prompt)

        payload = nim.build_shiro_payload(
            mood_label="Calm",
            tilt=2.0,
            confidence=6.0,
            fatigue=1.0,
            chat_language="vi",
            facet="YANDERE_BERSERK",
            commentary_tier="OVERDRIVE_HYPE",
            use_few_shot_v47=True,
        )
        self.assertIn("OVERDRIVE_HYPE", payload["messages"][0]["content"])
        self.assertIn("YANDERE_BERSERK", payload["messages"][0]["content"])
        self.assertIn("[TẦNG:OVERDRIVE_HYPE|MẶT_NẠ:YANDERE_BERSERK]", payload["messages"][1]["content"])

    def test_lichess_gate_strips_all_katana_tags(self) -> None:
        raw = "[shake]Big[/shake] [wave]idea[/wave] [glitch]here![/glitch] [fast]go[/fast] [slow]now[/slow] [whisper]psst[/whisper] [accent]mate[/accent] [pause] [HESITATE]"
        clean = lg.sanitize_lichess_chat(raw)
        for tag in ("[shake]", "[/shake]", "[wave]", "[/wave]", "[glitch]", "[/glitch]", "[fast]", "[slow]", "[whisper]", "[accent]", "[pause]", "[HESITATE]"):
            self.assertNotIn(tag, clean)
        self.assertIn("Big", clean)
        self.assertIn("idea", clean)
        self.assertIn("mate", clean)


if __name__ == "__main__":
    unittest.main()
