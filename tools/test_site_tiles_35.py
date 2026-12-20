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
            for part in tile.get("additional_tiles", []):
                part_fg = part["fg"]
                frames.update(part_fg if isinstance(part_fg, list) else [part_fg])
        self.assertEqual(frames, set(range(443)))
        wall = next(t for t in sheet["tiles"] if t["id"] == "t_berserk_flora_living_wall")
        self.assertTrue(wall["multitile"])
        self.assertEqual({p["id"] for p in wall["additional_tiles"]},
                         {"center", "corner", "edge", "t_connection", "end_piece", "unconnected"})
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

    def test_expedition_canvas(self):
        floor = next(o for o in read("furniture/behelit_site_surfaces.json")
                     if o["id"] == "t_berserk_expedition_groundsheet")
        gap = next(o for o in read("furniture/behelit_adventure_details.json")
                   if o["id"] == "f_berserk_expedition_torn_canvas")
        self.assertEqual(floor["looks_like"], "t_dirt")
        self.assertEqual(gap["looks_like"], "f_canvas_door_o")
        self.assertEqual(gap["connect_groups"], "CANVAS_WALL")
        self.assertEqual(gap["move_cost_mod"], 1)
        for t in read("berserk_sites_tileset.json")[0]["tiles-new"][0]["tiles"]:
            self.assertNotIn(t["id"], (floor["id"],gap["id"]))

    def test_road_states(self):
        sheet, = read("berserk_sites_tileset.json")[0]["tiles-new"]
        sprites = {obj["id"]: obj["fg"] for obj in sheet["tiles"]}
        objects = {o["id"] for o in read("furniture/road_stories.json")}
        self.assertEqual(len(objects), 9)
        self.assertEqual(len({sprites[obj] for obj in objects}), 9)
        self.assertEqual(sprites["f_berserk_shelter_ward"], 74)

    def test_expanded_scenery(self):
        sheet, = read("berserk_sites_tileset.json")[0]["tiles-new"]
        sprites = {obj["id"]: obj for obj in sheet["tiles"]}
        self.assertEqual(len(sprites["t_berserk_eclipse_ridge"]["fg"]), 5)
        self.assertTrue(sprites["t_berserk_flora_charred_timber"]["multitile"])
        for suffix in ("property", "clerk", "pantry", "physician", "family", "armory"):
            key = "f_berserk_location_count_" + suffix
            self.assertNotEqual(sprites[key]["fg"], sprites[key + "_empty"]["fg"])
        for suffix in ("c", "shut", "o"):
            self.assertNotIn("t_berserk_count_cell_gate_" + suffix, sprites)

    def test_environment_bindings(self):
        bindings = {}
        for name, width, height, count in (
            ("berserk_sites", 32, 32, 376),
            ("berserk_sites_48", 32, 48, 1),
            ("berserk_sites_64", 32, 64, 10),
            ("berserk_oak", 224, 192, 1),
            ("flora_oriented", 32, 64, 7),
        ):
            sheet, = read(name + "_tileset.json")[0]["tiles-new"]
            self.assertEqual(len(sheet["tiles"]), count)
            self.assertEqual(sheet["sprite_width"], width)
            self.assertEqual(sheet["sprite_height"], height)
            self.assertEqual(sheet.get("sprite_offset_y", 0), 32 - height)
            self.assertEqual(sheet.get("sprite_offset_x", 0), (32 - width) // 2)
            for tile in sheet["tiles"]:
                self.assertNotIn(tile["id"], bindings)
                bindings[tile["id"]] = tile["fg"]
        self.assertEqual(len(bindings), 395)
        floor = bindings["t_berserk_grunbeld_scorched_inside"]
        self.assertEqual(len({entry["sprite"] for entry in floor}), 9)
