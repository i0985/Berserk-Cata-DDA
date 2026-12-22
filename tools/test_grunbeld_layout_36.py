"""Regression checks for the approved six-sector fortress map."""
import json
import re
import unittest
from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "mods/Berserk"

def read(name):
    return json.loads((MOD / name).read_text(encoding="utf-8"))

class GrunbeldLayout(unittest.TestCase):
    def setUp(self):
        sections = {m["om_terrain"][0]: m["object"] for m in read("mapgen/apostle_grunbeld.json") if "om_terrain" in m}
        palette = read("mapgen/grunbeld_detail_palette.json")[0]["terrain"]
        special = next(m for m in read("overmap/grunbeld_hunt.json") if "overmaps" in m)
        self.terrain, self.furniture, self.monsters = {}, {}, {}
        self.assertEqual(len(sections), 6)
        for block in special["overmaps"]:
            x0, y0, z = block["point"]
            self.assertEqual(z, 0)
            o = sections[block["overmap"]]
            symbols = {**palette, **o.get("terrain", {})}
            def pos(x, y):
                return x0 * 24 + x, y0 * 24 + y
            self.assertEqual(len(o["rows"]), 24)
            for y, row in enumerate(o["rows"]):
                self.assertEqual(len(row), 24)
                for x, ch in enumerate(row):
                    self.terrain[pos(x, y)] = symbols[ch]
            for f in o["place_furniture"]:
                p = pos(f["x"], f["y"])
                self.assertNotIn(p, self.furniture)
                self.furniture[p] = f["furn"]
            for m in o["place_monster"]:
                self.monsters[pos(m["x"], m["y"])] = m["monster"]
        self.assertEqual(len(self.terrain), 48 * 72)

    def test_openings_and_wall_cells(self):
        for (x, y), ter in self.terrain.items():
            if ter in {"t_bars", "t_door_o", "t_door_c"}:
                for dx, dy in [(0, 0), (1, 0), (-1, 0), (0, 1), (0, -1)]:
                    self.assertNotIn((x + dx, y + dy), self.furniture)
            if ter in {"t_berserk_grunbeld_wall", "t_berserk_grunbeld_cover", "t_rock", "t_tree", "t_shrub"}:
                self.assertNotIn((x, y), self.furniture)
                self.assertNotIn((x, y), self.monsters)

    def test_boss_spawn_candidates_and_breach(self):
        eocs = [e for e in read("effects/hunt_arena_eocs.json")
                if re.fullmatch(r"EOC_BERSERK_GRUNBELD_TRY_\d+", e.get("id", ""))]
        self.assertEqual(len(eocs), 4)
        for eoc in eocs:
            x, y = map(int, re.findall(r"pos_[xy]'\) \+ (\d+)", json.dumps(eoc["effect"])))
            p = (24 + x, 48 + y)
            self.assertEqual(self.terrain[p], "t_berserk_grunbeld_scorched_court")
            self.assertNotIn(p, self.furniture)
            self.assertNotIn(p, self.monsters)
        seal = read("mapgen/grunbeld_updates.json")[0]["object"]["set"][0]
        self.assertEqual(self.furniture[(24 + seal["x"], 48 + seal["y"])], "f_berserk_grunbeld_breach")

    def test_soldier_beds_and_bedside_storage(self):
        for x, cabinet_x in [(28,29), (34,33)]:
            for y in (32,35,40):
                self.assertEqual(self.furniture[(x,y)], "f_bed")
                self.assertEqual(self.furniture[(x,y+1)], "f_bed")
                self.assertEqual(self.furniture[(cabinet_x,y)], "f_dresser")
        self.assertEqual(self.furniture[(31,31)], "f_rack_coat")
        self.assertEqual(self.furniture[(31,43)], "f_rack_coat")
