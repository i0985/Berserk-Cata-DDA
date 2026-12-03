"""Regression checks for the sandbox scenario and one-time zombie pairs."""
import json
from pathlib import Path
import unittest

MOD = Path(__file__).resolve().parents[1] / "mods" / "Berserk"


def load(path):
    return json.loads((MOD / path).read_text())


class WorldPopulation(unittest.TestCase):
    def setUp(self):
        self.eocs = {row["id"]: row for row in load("effects/eclipse_era_eocs.json")}

    def test_sandbox_uses_the_vanilla_shelter_and_profession_rules(self):
        scenario = load("scenarios/berserk_evacuee_after_eclipse.json")[0]
        self.assertEqual(scenario["points"], 0)
        self.assertEqual(scenario["flags"], ["CITY_START"])
        self.assertEqual(
            scenario["allowed_locs"], ["sloc_shelter_a", "sloc_shelter_b", "sloc_shelter_c"]
        )
        self.assertNotIn("professions", scenario)
        self.assertEqual(scenario["eoc"], ["EOC_BERSERK_EVACUEE_AFTER_ECLIPSE"])
        start = load("effects/evacuee_after_eclipse.json")[0]
        self.assertEqual(start["effect"], [{"math": ["berserk_eclipse_era = 1"]}])
        self.assertFalse((MOD / "scenarios/berserk_lost_hand_start.json").exists())
        self.assertNotIn("berserk_prosthesis", {row["id"] for row in load("professions/professions.json")})

    def test_population_scans_are_throttled_and_have_a_one_time_pair_budget(self):
        scan = self.eocs["EOC_BERSERK_ERA_SCAN_ZOMBIES"]
        self.assertIn("time('now') >= berserk_era_next_scan", json.dumps(scan["condition"]))
        self.assertEqual(scan["effect"][0], {"math": ["berserk_era_next_scan = time('now') + 30"]})
        self.assertEqual(scan["effect"][-1]["monster_range"], 44)
        self.assertEqual(self.eocs["EOC_BERSERK_ERA_PERIODIC_SCAN"]["recurrence"], "30 seconds")

        inspect = self.eocs["EOC_BERSERK_ERA_INSPECT_ZOMBIE"]
        self.assertIn({"u_has_species": "ZOMBIE"}, inspect["condition"]["and"])
        self.assertIn({"math": ["u_berserk_era_accounted != 1"]}, inspect["condition"]["and"])
        self.assertIn({"math": ["berserk_era_spawned_this_scan < 8"]}, inspect["condition"]["and"])
        pair = inspect["effect"][-1]["then"]
        self.assertEqual(pair["if"], {"math": ["berserk_era_pending_zombie == 0"]})
        self.assertEqual(pair["then"], [
            {"run_eocs": "EOC_BERSERK_ERA_MARK_ZOMBIE"},
            {"math": ["berserk_era_pending_zombie = 1"]},
        ])
        sample = self.eocs["EOC_BERSERK_ERA_TRY_CELL"]["effect"][-1]["then"]
        for branch in ("then", "else"):
            self.assertEqual(sample[branch]["real_count"], 1)
            self.assertTrue(sample[branch]["outdoor_only"])
            self.assertEqual(sample[branch]["true_eocs"], ["EOC_BERSERK_ERA_SPAWN_DONE"])
        done = self.eocs["EOC_BERSERK_ERA_SPAWN_DONE"]["effect"]
        self.assertEqual(done[:2], [
            {"run_eocs": "EOC_BERSERK_ERA_MARK_ZOMBIE"},
            {"math": ["berserk_era_pending_zombie = 0"]},
        ])
        self.assertFalse((MOD / "mapgen/eclipse_era_spawns.json").exists())

    def test_groups_draw_only_one_weighted_background_demon(self):
        for group in load("monstergroups/eclipse_era_groups.json"):
            monsters = group["monsters"]
            self.assertEqual(sum(row["weight"] for row in monsters), 100)
            self.assertTrue(all(row["monster"].startswith("mon_berserk_world_") for row in monsters))
            self.assertTrue(all(row.get("pack_size", [1, 1]) == [1, 1] for row in monsters))
