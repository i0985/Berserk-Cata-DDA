"""Mistvale map invariants including the two routes and the cocoon bypass."""
import json
from pathlib import Path
import unittest
from collections import deque

ROOT = Path(__file__).resolve().parents[1] / "mods/Berserk"
def load(name):
    return json.loads((ROOT / (name + ".json")).read_text())

def adjacent(p):
    x, y = p
    return ((x-1,y),(x+1,y),(x,y-1),(x,y+1))

class Mistvale(unittest.TestCase):
    def setUp(self):
        self.map, self.furn, self.mon = {}, {}, {}
        data = load("mapgen/apostle_rosine")
        special = next(a for a in load("overmap/wyald_rosine_hunts") if a["id"] == "berserk_rosine_valley_special")
        for sector in special["overmaps"]:
            dx,dy,_ = sector["point"]
            o = next(a["object"] for a in data if sector["overmap"] in a["om_terrain"])
            self.assertEqual(len(o["rows"]),24)
            for y,row in enumerate(o["rows"]):
                self.assertEqual(len(row),24)
                for x,c in enumerate(row):
                    self.map[dx*24+x,dy*24+y] = c
            for key,field,store in [("place_furniture","furn",self.furn),("place_monster","monster",self.mon)]:
                for a in o[key]:
                    k = dx*24+a["x"],dy*24+a["y"]
                    self.assertNotIn(k,store)
                    store[k] = a[field]
        self.assertEqual(len(self.map),48*48)
        self.open = {p for p,c in self.map.items() if c in ".ldsM" and (p not in self.furn or self.furn[p].startswith(("f_flower", "f_berserk_hunt_arena_tracks")))}

    def flood(self, allowed):
        start = (10,0)
        self.assertIn(start,allowed)
        queue,seen = deque([start]),{start}
        while queue:
            for k in adjacent(queue.popleft()):
                if k in allowed and k not in seen:
                    queue.append(k)
                    seen.add(k)
        return seen

    def test_routes(self):
        danger = {p for p,id in self.furn.items() if id.endswith("cocoon_watchful")}
        self.assertEqual(len(danger),4)
        safe = {p for p in self.open if all(max(abs(p[0]-x),abs(p[1]-y))>3 for x,y in danger)}
        west = self.flood({(x,y) for x,y in safe if x<13 or y>=38 or x>=31 and y>=33})
        self.assertIn((36,36),west)
        east = self.flood({(x,y) for x,y in self.open if (y<19 or x>=39 or y>30 and x>=32) and self.map[x,y]!='s'})
        self.assertIn((36,36),east)
        self.assertIn((34,14),east)
        self.assertIn((25,40),west)

    def test_arena(self):
        seen = self.flood(self.open)
        self.assertTrue(self.mon.keys() <= seen)
        self.assertFalse(self.mon.keys() & self.furn.keys())
        for p,id in self.furn.items():
            if id.startswith(("f_berserk_","f_straw_bed","f_firering")):
                self.assertTrue(set(adjacent(p)) & seen,(p,id))
        self.assertEqual(self.furn[36,36],"f_berserk_hunt_arena_tracks")
        seal = next(a["object"]["set"][0] for a in load("mapgen/wyald_rosine_updates") if a["update_mapgen_id"]=="berserk_rosine_breach_seal")
        self.assertEqual(self.furn[24+seal["x"],24+seal["y"]],"f_berserk_rosine_breach")
        effects = {a["id"]:a for a in load("effects/hunt_arena_eocs")}
        for n in range(1,5):
            args = effects[f"EOC_BERSERK_ROSINE_TRY_{n}"]["effect"][0]
            p = tuple(24+int(args[k+"_adjust"]["math"][0].split()[-1]) for k in "xy")
            self.assertIn(p,seen)
            self.assertNotIn(p,self.furn)
        self.assertEqual(sum(c=="G" for c in self.map.values()),6)
        self.assertTrue(all(self.map[24+r["x"],24+r["y"]]=="G" for r in load("mapgen/apostle_rosine")[3]["object"]["set"] if "giant_trunk" in r["id"]))
        parts = load("mapgen/apostle_rosine")[3]["object"]["set"]
        self.assertEqual(len(parts),8)
        self.assertEqual({(r["x"],r["y"]) for r in parts if "root_screen" in r["id"]},{(9,2),(13,2)})
        self.assertTrue(all(self.map[24+r["x"],24+r["y"]]=="R" for r in parts if "root_screen" in r["id"]))
