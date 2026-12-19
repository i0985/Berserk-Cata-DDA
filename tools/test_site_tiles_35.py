"""Check the location atlas and the positional parts of multi-cell trees."""
import json
import unittest
from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "mods" / "Berserk"


def read(path):
    return json.loads((MOD / path).read_text(encoding="utf-8"))


class SiteTiles(unittest.TestCase):
    def test_atlas(self):
        sheet, = read("berserk_sites_tileset.json")[0]["tiles-new"]
        ids = set()
        frames = set()
        for tile in sheet["tiles"]:
            self.assertNotIn(tile["id"], ids)
            ids.add(tile["id"])
            fg = tile["fg"]
            if isinstance(fg, list):
                for choice in fg:
                    self.assertGreater(choice["weight"], 0)
                    frames.add(choice["sprite"])
            else:
                frames.add(fg)
        self.assertEqual(frames, set(range(115)))
        self.assertTrue({obj["id"] for obj in read("01_tree_sections.json")} <= ids)

    def test_trunk_placement_and_fire(self):
        parts = {obj["id"] for obj in read("01_tree_sections.json")
                 if obj["copy-from"] == "t_berserk_flora_spiritual_trunk"}
        used = set()
        count = 0
        for sector in read("mapgen/flora_manor.json"):
            obj = sector["object"]
            cells = {(x, y) for y, row in enumerate(obj["rows"])
                     for x, char in enumerate(row) if char == "G"}
            points = [p for p in obj.get("set", []) if p["id"] in parts]
            self.assertEqual(len(points), len(cells))
            self.assertEqual({(p["x"], p["y"]) for p in points}, cells)
            used.update(p["id"] for p in points)
            count += len(points)
        self.assertEqual(count, 60)
        self.assertEqual(len(used), 34)
        self.assertEqual(used, parts)
        burned = set()
        for transform in read("effects/flora_treehouse_eocs.json"):
            for entry in transform.get("terrain", []):
                if entry.get("result") == "t_berserk_flora_charred_trunk":
                    burned.update(entry["valid_terrain"])
        self.assertTrue(parts <= burned)
