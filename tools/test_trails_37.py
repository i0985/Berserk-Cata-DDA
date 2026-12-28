"""One-sided forest approaches for the woodland stops."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "mods/Berserk"

def load(folder):
    return json.loads((ROOT / folder / "road_stories.json").read_text())

class Trails(unittest.TestCase):
    def test_connections(self):
        specials = {o["id"]: o for o in load("overmap")}
        for name in ("berserk_road_camp", "berserk_road_scout", "berserk_road_caravan"):
            s = specials[name + "_special"]
            self.assertEqual(set(s["locations"]), {"forest_edge", "forest_center"})
            self.assertFalse(s["rotate"])
            self.assertEqual(s["occurrences"], [4 if name.endswith("caravan") else 8, 100])
            self.assertIn("OVERMAP_UNIQUE", s["flags"])
            connection, = s["connections"]
            self.assertEqual(connection["point"], [0, -1, 0])
            self.assertEqual(connection["connection"], "forest_trail")
            self.assertFalse(connection.get("existing", False))

    def test_trail_access(self):
        maps = {o["om_terrain"]:o["object"] for o in load("mapgen")}
        for key, targets in (("scout", [(15,13),(7,12),(14,7)]),
                             ("caravan", [(9,7),(9,8),(9,9),(16,12),(16,13),(16,14),(15,10),(16,11),(11,9),(17,9),(17,16)]),
                             ("camp", [(17,11),(16,10),(15,12),(16,13),(15,14)])):
            a = maps["berserk_road_" + key]
            rows = a["rows"]
            blocked = {(o["x"],o["y"]) for o in a["place_furniture"]}
            free = {(x,y) for y,row in enumerate(rows) for x,ch in enumerate(row)
                    if ch in ".pd" and (x,y) not in blocked}
            self.assertEqual(rows[0][11:13], "pp")
            self.assertFalse(any("p" in row for row in rows[-6:]))
            queue = [(11,0)]
            seen = set(queue)
            for x,y in queue:
                for q in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                    if q in free and q not in seen:
                        seen.add(q)
                        queue.append(q)
            self.assertTrue(set(targets) <= seen, (key,set(targets)-seen))
