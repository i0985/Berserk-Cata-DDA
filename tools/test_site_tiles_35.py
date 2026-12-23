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
        # Keep obsolete stone and palisade frames unused to preserve other indices.
        self.assertEqual(frames, set(range(476)) - {307, 396, 423})
        fence = next(o for o in read("00_hunt_location_details.json") if o["id"] == "t_berserk_campaign_palisade")
        self.assertNotIn(fence["id"], ids)
        self.assertEqual(fence["looks_like"], "t_palisade")
        self.assertEqual(fence["connect_groups"], "WALL")
        self.assertEqual(fence["connects_to"], "WALL")
        details = {o["id"]: o for o in read("00_grunbeld_stronghold_details.json")}
        for key in ("t_berserk_grunbeld_wall", "t_berserk_grunbeld_cover"):
            self.assertNotIn(key, ids)
            self.assertEqual(details[key]["looks_like"], "t_stone_masonry_wall_whitewashed")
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
        self.assertEqual(len(used), 60)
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
            ("berserk_sites", 32, 32, 402),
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
        self.assertEqual(len(bindings), 421)
        floor = bindings["t_berserk_grunbeld_scorched_inside"]
        self.assertEqual(len({entry["sprite"] for entry in floor}), 9)

    def test_rescue_against_both_workshop_levels(self):
        maps = [sector["object"] for sector in read("mapgen/godo_workshop.json")]
        events = {entry["id"]: entry for entry in read("effects/godo_eocs.json")}
        trial = events["EOC_BERSERK_FORGE_RESCUE_TRY_ROOM"]["effect"]
        x, y = [int(a["math"][0].split()[-1]) for a in trial[2:4]]
        symbol = maps[0]["rows"][y][x]
        self.assertEqual(maps[0]["terrain"][symbol], "t_floor")
        self.assertNotIn(symbol, maps[0]["furniture"])
        self.assertNotIn((x, y), {(a["x"], a["y"]) for a in maps[0]["place_furniture"]})
        checks = events["EOC_BERSERK_FORGE_RESCUE_CHECK_ROOM"]["effect"]
        examined = set()
        for index, step in enumerate(checks):
            if "map_terrain_id" not in str(step) or "godo_tile" not in str(step):
                continue
            x, y, z = [int(a["math"][0].split()[-1]) for a in checks[index-3:index]]
            level = maps[z]
            symbol = level["rows"][y][x]
            furniture = level["furniture"].get(symbol, "f_null")
            for placed in level.get("place_furniture", []):
                if (placed["x"], placed["y"]) == (x, y):
                    furniture = placed["furn"]
            examined.add(z)
            rules = step["if"]["not"]["and"]
            self.assertIn(level["terrain"][symbol], [a["map_terrain_id"] for a in rules[0]["or"]])
            self.assertIn(furniture, [a["map_furniture_id"] for a in rules[1].get("or", [rules[1]])])
            self.assertIn("fd_fire", str(rules))
        self.assertEqual(examined, {0, 1})

    def test_reports_have_targets_and_can_be_closed(self):
        reports = {m["id"]: m for m in read("missions/godo.json")
                   if m["id"].startswith("MISSION_BERSERK_REPORT_")}
        self.assertEqual(len(reports), 6)
        dialogue = read("effects/godo_dialogue_33_eocs.json")
        sync = next(e for e in dialogue if e["id"] == "EOC_BERSERK_GODO_DIALOGUE_SYNC")
        for mid, mission in reports.items():
            target = mission["start"]["assign_mission_target"]
            self.assertEqual(target["var"]["global_val"], "berserk_godo_location")
            self.assertIn('"finish_mission": "' + mid + '"', json.dumps(sync))
        board = next(t for t in read("dialogue/godo.json") if t["id"] == "TALK_BERSERK_GODO_HUNT_BOARD")
        for first, again in zip(board["responses"][::2], board["responses"][1::2]):
            self.assertIn("u_berserk_godo_news_at", str(first))
            self.assertNotIn("u_berserk_godo_news_at", str(again))

    def test_servants_alert_in_all_sectors(self):
        maps = read("mapgen/apostle_count.json")
        hook = next(o for o in read("effects/playtest_fixes_20261028_eocs.json")
                    if o["id"] == "EOC_BERSERK_FIX28_MOVE")["effect"][-1]
        self.assertEqual(hook["then"]["mtype_ids"], ["mon_berserk_count_servant"])
        self.assertIn("APOSTOL_COUNT_PAWN_LOYAL", str(hook["if"]))
        for sector in maps:
            for monster in sector["object"].get("place_monster", []):
                if monster["monster"] == "mon_berserk_count_servant":
                    self.assertIn(sector["om_terrain"][0], str(hook["if"]))
                    self.assertEqual(monster["chance"], 100)

    def test_low_roots_are_crossable_before_and_after_fire(self):
        palette = read("mapgen/flora_treehouse_palette.json")[0]
        self.assertEqual(palette["terrain"]["R"], "t_grass")
        self.assertEqual(palette["terrain"]["#"], "t_berserk_flora_living_wall")
        live = palette["furniture"]["R"]
        ash = next(rule["result"] for event in read("effects/flora_treehouse_eocs.json")
                   for rule in event.get("furniture", []) if live in rule["valid_furniture"])
        data = {x["id"]: x for path in ["00_flora_treehouse_details.json",
                "furniture/location_interactions.json", "furniture/behelit_adventure_details.json"]
                for x in read(path)}
        for id_ in (live, ash, "f_berserk_oak_root_wall", "f_berserk_oak_low_roots"):
            self.assertEqual(data[id_]["move_cost_mod"], 2)
            self.assertTrue({"TRANSPARENT", "SHORT"} <= set(data[id_]["flags"]))
        self.assertEqual(data["f_berserk_oak_great_trunk"]["move_cost_mod"], -1)
