"""Check recovery transactions and the geometry of fresh Eclipse fields."""

import json
import unittest
from collections import Counter, deque

from test_reference_journal_33 import Book, EOCS, MOD, TOPICS


def load(path):
    return json.loads((MOD / path).read_text(encoding="utf-8"))


class Forge(Book):
    def __init__(self):
        super().__init__()
        self.om = "berserk_godo_workshop"
        self.drops = Counter()
        self.overrides["EOC_BERSERK_GODO_AT_RICKERT_FORGE"] = True

    def effect(self, action):
        if isinstance(action, dict) and "map_spawn_item" in action:
            self.drops[action["map_spawn_item"]] += 1
        else:
            super().effect(action)


class Siege(Book):
    def __init__(self):
        super().__init__()
        self.values["berserk_flora_location"] = (0, 0, 0)
        self.escorts = Counter()
        self.map_updates = []

    def value(self, expression):
        return super().value(expression.replace("time('5 seconds')", "5"))

    def run(self, id_):
        if id_ in {
            "EOC_BERSERK_GRUNBELD_WITHDRAW_GROVE",
            "EOC_BERSERK_HUNT_GIVE_JOURNAL",
            "EOC_BERSERK_MISSIONS_SYNC",
            "EOC_BERSERK_NOV02_GRUNBELD_AFTER_ESCAPE",
            "EOC_BERSERK_CAMPAIGN_POST_FIRE",
        }:
            return  # These campaign events do not drive the fire or the siege waves.
        super().run(id_)

    def effect(self, action):
        if isinstance(action, dict) and "u_spawn_monster" in action:
            self.escorts[action["u_spawn_monster"]] += 1
        elif isinstance(action, dict) and "mapgen_update" in action:
            self.map_updates.append(action["mapgen_update"])
        elif isinstance(action, dict) and "location_variable_adjust" in action:
            pass  # The authored spawn cells are static offsets from the manor.
        else:
            super().effect(action)


class CampaignBalanceTests(unittest.TestCase):
    def test_recovery_menu_gives_supplies_once_after_rescue(self):
        forge = Forge()
        topic = "TALK_BERSERK_RICKERT_RECOVERY_SUPPLIES"
        response = next(r for r in TOPICS["TALK_BERSERK_RICKERT"]["responses"] if r["topic"] == topic)
        self.assertFalse(forge.condition(response["condition"]))
        forge.values["u_berserk_eclipse_rescue_state"] = 2
        forge.bionics.add("bio_berserk_hand_stump")
        self.assertTrue(forge.condition(response["condition"]))
        forge.enter(topic)
        forge.enter(topic)
        self.assertFalse(forge.condition(response["condition"]))
        self.assertEqual(forge.drops, {"berserk_forge_recovery_supplies": 1, "mc_arming_sword": 1})

        late_start = Forge()
        late_start.values["u_berserk_eclipse_rescue_state"] = 2
        late_start.bionics.update(("bio_berserk_hand_stump", "bio_berserk_arm_cannon"))
        late_start.enter(topic)
        self.assertEqual(late_start.drops, {"berserk_forge_recovery_supplies": 1})

    def test_forge_respite_ends_at_the_sealed_breach_on_either_route(self):
        shelter = EOCS["EOC_BERSERK_FORGE_RECOVERY_SHELTER"]["condition"]
        for entry in ("ordinary", "alternative"):
            with self.subTest(entry=entry):
                forge = Forge()
                self.assertFalse(forge.condition(shelter))
                if entry == "ordinary":
                    forge.values["u_berserk_eclipse_rescue_state"] = 2
                else:
                    forge.values.update(u_berserk_eclipse_route=2, u_berserk_apostol_return_state=2,
                                        u_berserk_apostol_outcome=2)
                    forge.traits.add("BERSERK_ECLIPSE_SCAR_SIGHT")
                    forge.enter("TALK_BERSERK_RICKERT_RECOVERY_SUPPLIES")
                    self.assertEqual(forge.drops["glasses_eye"], 1)
                    self.assertNotIn("mc_arming_sword", forge.drops)

                self.assertTrue(forge.condition(shelter))
                forge.values["u_berserk_first_hunt_done"] = 1
                self.assertTrue(forge.condition(shelter))
                forge.outside = True
                self.assertFalse(forge.condition(shelter))
                forge.outside = False
                forge.values["u_berserk_breach_sealed"] = 1
                self.assertFalse(forge.condition(shelter))
                self.assertFalse(forge.condition(EOCS["EOC_BERSERK_FORGE_RECOVERY_HELP_AVAILABLE"]["condition"]))

    def test_first_hunt_shelter_can_be_closed_off_the_western_retreat(self):
        site = load("mapgen/first_hunt.json")[0]["object"]
        rows = site["rows"]
        (stash,) = [(x, y) for y, row in enumerate(rows) for x, symbol in enumerate(row)
                    if site["furniture"].get(symbol) == "f_berserk_location_hunt_shelter"]
        terrain = site["terrain"]
        entrance = stash[0] - 1, stash[1]
        self.assertEqual(terrain[rows[entrance[1]][entrance[0]]], "t_door_o")

        interior = {stash}
        pending = deque(interior)
        while pending:
            x, y = pending.popleft()
            for nx, ny in ((x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                if not (0 <= ny < len(rows) and 0 <= nx < len(rows[ny])):
                    self.fail("the shelter can be reached without using its door")
                if (nx, ny) not in interior and terrain[rows[ny][nx]] not in {"t_rock", "t_door_o"}:
                    interior.add((nx, ny))
                    pending.append((nx, ny))
        self.assertEqual(len(interior), 4)
        self.assertTrue(all(terrain[rows[y][entrance[0] - 1]] == "t_dirt" for y in range(11, 17)))

    def test_world_seeding_uses_target_not_the_entered_tile(self):
        condition = EOCS["EOC_BERSERK_ECLIPSE_ERA_SCRIPTED_TARGET"]["condition"]
        field = Book()
        target = (24, -48, 0)
        field.values["_berserk_era_neighbor"] = target
        field.om = "forest"
        field.terrain[target] = "berserk_count_dungeon"
        self.assertTrue(field.condition(condition))
        field.om = "berserk_first_hunt_lair"
        field.terrain[target] = "forest"
        self.assertFalse(field.condition(condition))

    def test_siege_escort_does_not_catch_up_after_escape_or_reload(self):
        initial = "EOC_BERSERK_FLORA_SPAWN_ESCORT"
        next_wave = "EOC_BERSERK_FLORA_SPAWN_ESCORT_REINFORCEMENTS"
        for escape in (False, True):
            with self.subTest(escape=escape):
                siege = Siege()
                siege.values["berserk_flora_siege_state"] = 3
                siege.run(initial)
                siege.run(initial)
                siege.now += 19
                siege.run(next_wave)
                self.assertEqual(siege.escorts.total(), 3)
                siege.now += 1
                if escape:
                    siege.values["berserk_flora_siege_state"] = 5
                siege.run(next_wave)
                siege.run(next_wave)
                self.assertEqual(siege.escorts.total(), 3 if escape else 6)
        legacy = Siege()
        legacy.values.update(berserk_flora_siege_state=3, berserk_flora_escort_started=1)
        legacy.run(initial)
        legacy.run(next_wave)
        self.assertFalse(legacy.escorts)

    def test_siege_fire_continues_after_escape_without_new_enemies(self):
        tick = "EOC_BERSERK_FLORA_SIEGE_TICK"
        for escape_at in (29, 40):
            for reload in (False, True):
                with self.subTest(escape_at=escape_at, reload=reload):
                    siege = Siege()
                    started = siege.now
                    siege.values.update(
                        berserk_flora_siege_started=started,
                        berserk_flora_siege_state=2,
                        berserk_flora_siege_v2=1,
                        berserk_flora_fire_phase=1,
                        berserk_flora_center=(0, 0, 0),
                        berserk_flora_treehouse_layout=4,
                    )
                    if escape_at == 40:
                        siege.now = started + 30
                        siege.run(tick)
                        self.assertEqual(siege.values["berserk_flora_siege_state"], 3)
                        self.assertEqual(siege.escorts.total(), 5)
                    before_escape = siege.escorts.copy()
                    siege.now = started + escape_at
                    siege.pos = (33, 0, 0)
                    siege.run(tick)
                    self.assertEqual(siege.values["berserk_flora_siege_state"], 5)
                    self.assertEqual(siege.values["u_berserk_flora_escaped"], 1)
                    self.assertEqual(siege.escorts, before_escape)
                    map_updates = siege.map_updates.copy()
                    if reload:
                        saved_values = siege.values.copy()
                        siege = Siege()
                        siege.values.update(saved_values)
                    # A return to the manor must not restart the finished siege.
                    siege.pos = (0, 0, 0)
                    for elapsed, phase in ((41, 2), (50, 2), (90, 3), (600, 4)):
                        siege.now = started + elapsed
                        siege.run(tick)
                        self.assertEqual(siege.values["berserk_flora_fire_phase"], phase)
                        self.assertEqual(siege.values["berserk_flora_siege_state"], 5)
                    if reload:
                        self.assertFalse(siege.escorts)
                        map_updates.extend(siege.map_updates)
                    else:
                        self.assertEqual(siege.escorts, before_escape)
                        map_updates = siege.map_updates
                    self.assertEqual(map_updates.count("berserk_flora_treehouse_v4_assault_west"), 1)
                    self.assertEqual(map_updates.count("berserk_flora_treehouse_v4_collapse_east"), 1)

    def test_screen_can_physically_close_both_routes_to_cover(self):
        palettes = {p["id"]: p["terrain"] for path in ("eclipse_palettes", "z_apostol_palette")
                    for p in load(f"mapgen/{path}.json") if p["type"] == "palette"}
        for filename in ("eclipse_expanded", "apostol_eclipse"):
            maps = {name.split("_")[-1]: o["object"] for o in load(f"mapgen/{filename}.json")
                    for name in o.get("om_terrain", [])}
            for sector, interior in (("traces", (19, 8)), ("threshold", (5, 8))):
                with self.subTest(field=filename, sector=sector):
                    data = maps[sector]
                    rows = data["rows"]
                    glyphs = {glyph: terrain for palette in data["palettes"]
                              for glyph, terrain in palettes[palette].items()}
                    glyphs.update(data.get("terrain", {}))
                    self.assertEqual(glyphs["D"], "t_berserk_eclipse_cover_open")
                    for door_open in (False, True):
                        blocked = "#%&@pB" if door_open else "#%&@pBD"
                        reached, queue = {interior}, deque([interior])
                        while queue:
                            x, y = queue.popleft()
                            for ny in range(max(0, y - 1), min(24, y + 2)):
                                for nx in range(max(0, x - 1), min(24, x + 2)):
                                    if (nx, ny) not in reached and rows[ny][nx] not in blocked:
                                        reached.add((nx, ny))
                                        queue.append((nx, ny))
                        # Test diagonals too. A gap beside the screen lets hunters walk around it.
                        reached_trail = any(rows[y][x] in "ar" for x, y in reached)
                        self.assertEqual(reached_trail, door_open)

    def test_committed_attacks_keep_their_preparation_effect_until_release(self):
        states = {e["id"]: e for e in load("effects/wyald_rosine_combat_effects.json")}
        warnings = {s["id"]: s for s in load("spells/apostle_committed_attacks.json")}
        for enemy in ("wyald", "rosine"):
            with self.subTest(enemy=enemy):
                setup = EOCS[f"EOC_BERSERK_{enemy.upper()}_COMMITTED_BEGIN"]["effect"]
                state = f"berserk_{enemy}_ready"
                due = next(e["math"][0] for e in setup if e.get("math", [""])[0].startswith(
                    f"n_berserk_committed_{enemy}_due ="))
                delay = int(due.rsplit("+", 1)[1])
                duration = int(next(e["duration"] for e in setup if e.get("npc_add_effect") == state).split()[0])
                max_duration = int(states[state]["max_duration"].split()[0])
                self.assertGreater(min(duration, max_duration), delay)
                self.assertGreaterEqual(warnings[f"berserk_committed_{enemy}_warning"]["min_duration"], delay * 100)

    def test_eclipse_paths_and_placement_after_density_changes(self):
        for filename, expected in (("eclipse_expanded", 27), ("apostol_eclipse", 25)):
            with self.subTest(field=filename):
                maps = {name: o["object"] for o in load(f"mapgen/{filename}.json")
                        for name in o.get("om_terrain", [])}
                special = next(o for o in load(f"overmap/{filename}.json") if o["type"] == "overmap_special")
                passable, trail, positions = set(), set(), {}
                count = 0
                for tile in special["overmaps"]:
                    name = tile["overmap"]
                    data = maps[name]
                    ox, oy, _ = tile["point"]
                    blocked_furniture = {(f["x"], f["y"]) for f in data.get("place_furniture", [])
                                         if f["furn"].endswith(("heap_high", "cart_wreck", "shield_barricade"))}
                    for y, row in enumerate(data["rows"]):
                        for x, glyph in enumerate(row):
                            key = (24 * ox + x, 24 * oy + y)
                            if glyph not in "#%&@pB" and (x, y) not in blocked_furniture:
                                passable.add(key)
                            if glyph == "a":
                                trail.add(key)
                            if glyph in "S!" and key in passable:
                                positions[(name.split("_")[-1], glyph)] = key
                    for spawn in data.get("place_monster", []):
                        self.assertIn((24 * ox + spawn["x"], 24 * oy + spawn["y"]), passable, (name, spawn))
                        count += 1
                self.assertEqual(count, expected)
                start = positions[("arrival", "S")]
                reached, queue = {start}, deque([start])
                while queue:
                    x, y = queue.popleft()
                    for point in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if point in passable and point not in reached:
                            reached.add(point)
                            queue.append(point)
                self.assertGreater(len(reached & trail), 100)
                self.assertIn(positions[("ceremony", "!")], reached)
