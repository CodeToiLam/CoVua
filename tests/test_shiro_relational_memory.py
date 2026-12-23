# -*- coding: utf-8 -*-
import os, sys
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

import os
import sqlite3
import tempfile
import unittest

import shiro_facets_plan as sfp
import shiro_nim_client as snc


class TestShiroRelationalMemory(unittest.TestCase):
    def _create_v3_db(self, db_path: str) -> None:
        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("PRAGMA journal_mode=WAL;")
        c.execute(
            "CREATE TABLE IF NOT EXISTS game_history ("
            "id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, side TEXT, result TEXT, "
            "moves_cnt INTEGER, my_acc REAL, opp_acc REAL, note TEXT)"
        )
        c.execute(
            "INSERT INTO game_history (ts, side, result, moves_cnt, my_acc, opp_acc, note) "
            "VALUES (1000.0, 'WHITE', '1-0', 28, 88.5, 76.2, 'v3-row')"
        )
        c.execute("PRAGMA user_version = 3;")
        conn.commit()
        conn.close()

    def test_sqlite_v3_to_v4_migration_preserves_existing_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = os.path.join(tmp, "memory.db")
            self._create_v3_db(db_path)

            conn = sqlite3.connect(db_path)
            c = conn.cursor()
            sfp.ensure_relational_schema_v4(c)
            c.execute("PRAGMA user_version = 4;")
            conn.commit()

            ver = int(c.execute("PRAGMA user_version;").fetchone()[0])
            self.assertEqual(ver, 4)

            old_row = c.execute("SELECT note FROM game_history LIMIT 1").fetchone()
            self.assertIsNotNone(old_row)
            self.assertEqual(old_row[0], "v3-row")

            tables = {
                row[0]
                for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            self.assertIn("player_relationships", tables)
            self.assertIn("episodic_memories", tables)
            conn.close()

    def test_relationship_crud_habits_and_tiers(self):
        conn = sqlite3.connect(":memory:")
        sfp.ensure_relational_schema_v4(conn.cursor())

        rel0 = sfp.db_get_relationship(conn, "local_player")
        self.assertEqual(rel0["tier"], "Stranger")

        # Pat repeatedly -> affinity rises; tease -> drops
        for _ in range(7):
            sfp.db_apply_relationship_interaction(conn, "local_player", "pat")
        rel_pat = sfp.db_get_relationship(conn, "local_player")
        self.assertGreaterEqual(rel_pat["affinity"], 40.0)

        rel_g = sfp.db_record_game_relationship(
            conn,
            opponent_id="local_player",
            outcome="player_win",
            opening_tag="Smith-Morra",
            queen_trade_opps=2,
            queen_trade_taken=2,
            blunder_phase="middlegame",
            gambit_played=True,
            brilliant_cnt=3,
        )
        sfp.db_record_game_relationship(
            conn,
            opponent_id="local_player",
            outcome="player_win",
            opening_tag="Smith-Morra",
            blunder_phase="middlegame",
            brilliant_cnt=2,
        )
        rel_final = sfp.db_get_relationship(conn, "local_player")
        self.assertEqual(rel_final["games_played"], 2)
        self.assertEqual(rel_final["wins"], 2)
        self.assertEqual(rel_final["streak"], 2)
        self.assertLessEqual(len(rel_final["known_habits"]), sfp.HABITS_MAX_COUNT)
        self.assertEqual(rel_final["known_habits"][0], "Loves Smith-Morra")
        self.assertTrue(rel_final["is_rival_dere"])
        self.assertEqual(rel_g["games_played"], 1)
        conn.close()

    def test_episodic_lru_100_and_recall_once_per_game(self):
        conn = sqlite3.connect(":memory:")
        sfp.ensure_relational_schema_v4(conn.cursor())

        high_rec = sfp.db_record_episodic_memory(
            conn,
            opponent_id="@lichess_rival",
            event_type="comeback",
            opening_tag="Stafford Gambit",
            max_eval_swing=6.5,
            salience_score=9.9,
            created_at=100.0,
        )
        self.assertLessEqual(len(high_rec["summary_en"].split()), sfp.EPISODIC_SUMMARY_MAX_WORDS)

        for i in range(120):
            sfp.db_record_episodic_memory(
                conn,
                opponent_id="local_player",
                event_type="game_end",
                opening_tag=f"Line {i}",
                salience_score=1.0 + (i % 4) * 0.5,
                created_at=200.0 + i,
            )
        cnt = int(conn.execute("SELECT COUNT(*) FROM episodic_memories").fetchone()[0])
        self.assertEqual(cnt, sfp.EPISODIC_MAX_LRU)

        # High salience entry must survive pruning
        pick1 = sfp.db_get_relevant_episodic_memory(
            conn,
            opponent_id="@lichess_rival",
            opening_tag="Stafford Gambit",
            game_key="game-99",
        )
        self.assertIsNotNone(pick1)
        self.assertEqual(pick1["id"], high_rec["id"])

        # Mark recalled for game-99 -> must not return same ID again in game-99
        sfp.db_mark_memory_recalled(conn, pick1["id"], game_key="game-99")
        pick2 = sfp.db_get_relevant_episodic_memory(
            conn,
            opponent_id="@lichess_rival",
            opening_tag="Stafford Gambit",
            game_key="game-99",
        )
        self.assertIsNotNone(pick2)
        self.assertNotEqual(pick2["id"], high_rec["id"])

        # Clear relational memory removes both tables' rows
        sfp.db_clear_relational_memory(conn)
        self.assertEqual(int(conn.execute("SELECT COUNT(*) FROM episodic_memories").fetchone()[0]), 0)
        self.assertEqual(int(conn.execute("SELECT COUNT(*) FROM player_relationships").fetchone()[0]), 0)
        conn.close()

    def test_persona_drift_grudge_and_rival_dere(self):
        fc = sfp.FacetController(sfp.FACET_TRICKSTER, min_hold_moves=1)
        fc.update(hour=14, daily_seed=0.5)
        g_cold = fc.update(affinity=-40, respect=20, cortisol=0.2, adrenaline=0.2, hour=14, daily_seed=0.5)
        self.assertEqual(g_cold["facet"], sfp.FACET_COLD_PRODIGY)
        self.assertTrue(g_cold["is_grudge"])

        g_fierce = fc.update(affinity=-45, respect=20, cortisol=0.55, adrenaline=0.6, hour=14, daily_seed=0.5)
        self.assertEqual(g_fierce["facet"], sfp.FACET_YANDERE_BERSERK)
        self.assertTrue(g_fierce["is_grudge"])

        rd = fc.update(affinity=50, respect=65, dopamine=0.5, cortisol=0.2, adrenaline=0.2, hour=14, daily_seed=0.5)
        self.assertTrue(rd["is_rival_dere"])
        self.assertIn("Rival-Dere", rd["badge_label"])
        self.assertIn(rd["facet"], (sfp.FACET_TRICKSTER, sfp.FACET_SLEEPY_DEREDERE))

    def test_en_payload_stays_strictly_under_220_tokens_with_bond_memory(self):
        rel = {
            "games_played": 14,
            "wins": 9,
            "losses": 5,
            "affinity": 55.0,
            "respect": 74.0,
        }
        mem = {"summary_en": "Lost to their Smith-Morra trap 2 games ago"}
        bond_line = sfp.format_bond_memory_block(rel, mem)
        self.assertIn("[BOND]", bond_line)
        self.assertIn("[MEMORY]", bond_line)

        payload = snc.build_shiro_payload(
            tilt=3.0,
            confidence=7.0,
            fatigue=2.0,
            mood_label="Sweet Gambit Hunter",
            eval_text="+1.40",
            board_fact="Knight→f7 | cap:pawn | check:yes | tactic:fork",
            if_line="If-Plan: takes, takes, fork on the queen",
            facet="TRICKSTER",
            bond_memory_line=bond_line,
            user_message="Do you remember my trap from last game?",
            recent_history=[
                {"role": "user" if i % 2 == 0 else "assistant", "content": f"Long turn {i} talking about gambits and sharp attacks on the king."}
                for i in range(6)
            ],
            chat_language="en",
        )
        tokens = snc.estimate_payload_tokens(payload)
        self.assertLess(tokens, sfp.SINGLE_TURN_TOKEN_CEILING)


if __name__ == "__main__":
    unittest.main()
