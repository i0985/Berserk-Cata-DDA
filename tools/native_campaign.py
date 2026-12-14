#!/usr/bin/env python3
"""Run scripted campaign transitions or a timed 100-turn sample in CDDA 0.I-1."""

import argparse
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

import pexpect
import pyte

ROOT = Path(__file__).resolve().parents[1]
WORLD = "BerserkCI"
SEED = "EarlyGuts34"
ENGINE = "7b2efa5cea38e4d4d97dd0e63b28b9148623da59"
PACKAGES = ("Berserk", "Berserk_chibi_tileset")
START_POPUPS = ("You begin after the Eclipse:", "The Skull Knight waits nearby.", "Achievement completed!")
FORGE = ("MISSION_BERSERK_GODO", "berserk_godo_workshop")
HOLLOW = ("MISSION_BERSERK_FIRST_HUNT", "berserk_first_hunt_lair")
COUNT = ("MISSION_BERSERK_COUNT", "berserk_count_hall")
MISSION_TARGETS = {"suite": (FORGE, HOLLOW), "late": (HOLLOW,), "compact": (HOLLOW,), "count": (COUNT,)}
TESTS = {
    "suite": (
        ("early-start", "new world, early Guts, base STR/DEX 10/10"),
        ("forge-marked", "early Guts has an active mission to the woodland forge"),
        ("rescue-pending", "normal rescue pending, safe arrival unconfirmed"),
        ("rescue-complete", "normal rescue pending, safe arrival confirmed"),
        ("hollow-after-rescue", "first hunt is absent after rescue, before accepting Godo's order"),
        ("hollow-after-godo", "Godo assigns the first hunt at a valid hollow"),
        ("flora-escaped", "active siege, outside boundary at 29 seconds"),
        ("flora-ruins", "escape complete, fire timer aged to 600 seconds"),
        ("breach-retry", "ashen seal commit on a tile without closed furniture"),
        ("breach-confirmed", "native map update installed the closed furniture"),
    ),
    "alternate": (
        ("alternate-pending", "ordinary survivor, route 2 refusal, landing unconfirmed"),
        ("alternate-complete", "ordinary survivor, route 2 refusal, safe surface landing confirmed"),
    ),
    "late": (("late-start", "new world, late Guts, base STR/DEX 12/12"),
             ("hollow-at-start", "late Guts starts without the first hunt"),
             ("late-hollow-after-godo", "Godo assigns late Guts the first hunt at a valid hollow")),
    "compact": (("compact-before-godo", "late Guts has not yet accepted the first hunt"),
                ("compact-hollow", "Godo's order assigns the first hunt using the second placement variant")),
    "count": (("count-before-godo", "sealed breach leaves a journal lead for late Guts"),
              ("count-marked", "Godot's order locates the actual execution hall"),
              ("count-back-at-forge", "avatar reached the generated forge")),
}


def math(expression):
    return {"math": [expression]}


def invoke(stem):
    return {"run_eocs": "EOC_BERSERK_" + stem}


def marker(label):
    return {"u_message": label, "popup": True}


def probe(label, *conditions):
    return {
        "if": {"and": [math(c) if isinstance(c, str) else c for c in conditions]},
        "then": marker("PASS " + label),
        "else": marker("FAIL " + label),
    }


def location(name):
    return {"global_val": name}


def target(name, terrain, special):
    return {"u_location_variable": location(name), "target_params": {
        "om_terrain": terrain, "om_special": special, "random": True, "search_range": 140, "min_distance": 0, "z": 0,
    }}


def hollow_unassigned(label):
    return probe(label, {"not": {"u_has_mission": HOLLOW[0]}},
                 "u_berserk_godo_road_first != 1", "u_berserk_first_hunt_marked != 1",
                 {"test_eoc": "EOC_BERSERK_GODO_HUNT_ROAD_READY"})


def hollow_marked(label, *conditions):
    return probe(label, {"u_has_mission": HOLLOW[0]}, "u_berserk_first_hunt_marked == 1",
                 "u_berserk_godo_road_first == 1",
                 {"overmap_at_point": HOLLOW[1], "point": {"u_val": "berserk_first_hunt_location"}},
                 *conditions)


def suite():
    breach = {"context_val": "pos"}
    return [
        probe("early-start", {"u_profession": "berserk_before_eclipse"},
              {"u_has_item": "true_guts_early_sword"}, "u_val('strength') == 10",
              "u_val('dexterity') == 10", "berserk_eclipse_era == 0"),
        probe("forge-marked", {"u_has_mission": FORGE[0]},
              {"overmap_at_point": FORGE[1], "point": location("berserk_godo_location")}),
        math("u_berserk_eclipse_rescue_state = 1"), math("u_berserk_rescue_safety_schema = 1"),
        math("u_berserk_eclipse_trial_active = 1"),
        math("u_berserk_rescue_safe_arrival = 0"), invoke("ECLIPSE_RESCUE_COMMIT_IF_RETURNED"),
        probe("rescue-pending", "u_berserk_eclipse_rescue_state == 1",
              "u_berserk_hand_recipes_learned == 0"),
        math("u_berserk_rescue_safe_arrival = 1"), invoke("ECLIPSE_RESCUE_COMMIT_IF_RETURNED"),
        probe("rescue-complete", "u_berserk_eclipse_rescue_state == 2",
              "u_berserk_eclipse_trial_active == 0", "u_berserk_hand_recipes_learned == 1",
              {"u_has_bionics": "bio_berserk_brand_of_sacrifice"}),
        hollow_unassigned("hollow-after-rescue"),
        invoke("GODO_HUNT_TAKE_FIRST"),
        hollow_marked("hollow-after-godo"),
        {"u_location_variable": location("berserk_flora_location")},
        {"u_location_variable": location("berserk_flora_center"), "x_adjust": -40},
        math("berserk_flora_treehouse_layout = 4"), math("berserk_flora_siege_state = 2"),
        math("berserk_flora_siege_v2 = 1"), math("berserk_flora_fire_phase = 1"),
        math("berserk_flora_siege_started = time('now') - 29"), invoke("FLORA_SIEGE_TICK"),
        probe("flora-escaped", "berserk_flora_siege_state == 5", "u_berserk_flora_escaped == 1"),
        math("berserk_flora_siege_started = time('now') - 600"), invoke("FLORA_SIEGE_TICK"),
        probe("flora-ruins", "berserk_flora_siege_state == 5", "berserk_flora_fire_phase == 4",
              "berserk_flora_escort_started == 0", "berserk_flora_zodd_attempts == 0",
              "berserk_flora_grunbeld_attempts == 0"),
        {"u_location_variable": breach},
        math("_pos.x = floor(_pos.x / 24) * 24 + 11"),
        math("_pos.y = floor(_pos.y / 24) * 24 + 11"),
        invoke("BREACH_CLOSE_COMMIT"),
        probe("breach-retry", "u_berserk_breach_sealed == 0", "berserk_hunt_first_breach_state != 4"),
        {"mapgen_update": "berserk_local_breach_seal", "target_var": breach},
        invoke("BREACH_CLOSE_COMMIT"),
        probe("breach-confirmed", "u_berserk_breach_sealed == 1", "berserk_hunt_first_breach_state == 4",
              {"map_furniture_id": "f_berserk_sealed_breach", "loc": breach}),
    ]


def alternate():
    landing = {"u_val": "berserk_apostol_landing"}
    return [
        math("u_berserk_eclipse_rescue_state = 0"), math("u_berserk_eclipse_trial_active = 1"),
        math("u_berserk_eclipse_route = 2"), math("u_berserk_apostol_outcome = 2"),
        math("u_berserk_apostol_return_state = 1"), math("u_berserk_apostol_origin_z = u_val('pos_z')"),
        {"u_location_variable": landing}, math("u_berserk_apostol_landing_ok = 0"),
        invoke("APOSTOL_RETURN_COMMIT"),
        probe("alternate-pending", "u_berserk_apostol_return_state == 1",
              "u_berserk_apostol_continuation_started == 0"),
        math("u_berserk_apostol_landing_ok = 1"), invoke("APOSTOL_RETURN_COMMIT"),
        probe("alternate-complete", "u_berserk_apostol_return_state == 2",
              "u_berserk_eclipse_trial_active == 0", "u_berserk_apostol_continuation_started == 1"),
    ]


def late():
    return [
        probe("late-start", {"u_profession": "berserk"}, {"u_has_item": "true_guts_sword"},
              "u_val('strength') == 12", "u_val('dexterity') == 12", "berserk_eclipse_era == 1",
              "u_berserk_eclipse_rescue_state == 2", {"u_has_bionics": "bio_berserk_arm_cannon"}),
        hollow_unassigned("hollow-at-start"),
        invoke("GODO_HUNT_TAKE_FIRST"),
        hollow_marked("late-hollow-after-godo"),
    ]


def compact():
    return [
        hollow_unassigned("compact-before-godo"),
        # Skip the standard placement attempt, then accept Godo's actual order.
        math("u_berserk_first_hunt_placement_v34 = 1"), math("u_berserk_first_hunt_search_attempts = 1"),
        invoke("GODO_HUNT_TAKE_FIRST"),
        hollow_marked("compact-hollow", "u_berserk_first_hunt_search_attempts == 2"),
    ]


def count():
    marked = {"test_eoc": "EOC_BERSERK_JOURNAL_VALID_COUNT"}
    return [{
        "if": math("u_berserk_probe_count_prepared == 1"),
        "then": [
            invoke("GODO_HUNT_TAKE_COUNT"),
            probe("count-reloaded", marked, {"u_has_mission": COUNT[0]},
                  "distance(berserk_hunt_count_location, berserk_probe_count_target) == 0",
                  "u_berserk_site_count_tries == 1"),
        ],
        "else": [
            invoke("GODO_HUNT_TAKE_FIRST"),
            math("u_berserk_first_hunt_done = 1"), invoke("GODO_HUNT_TAKE_BREACH"),
            math("u_berserk_breach_sealed = 1"), math("berserk_hunt_first_breach_state = 4"),
            invoke("JOURNAL_LEARN_NAMED"), invoke("JOURNAL_LOCATE_COUNT"),
            probe("count-before-godo", {"not": {"u_has_mission": COUNT[0]}},
                  {"test_eoc": "EOC_BERSERK_JOURNAL_RETURN_TO_GODO_FOR_COUNT"}),
            invoke("GODO_HUNT_TAKE_COUNT"),
            probe("count-marked", marked, {"u_has_mission": COUNT[0]},
                  "u_berserk_site_count_tries == 1"),
            {"copy_var": location("berserk_hunt_count_location"),
             "target_var": location("berserk_probe_count_target")},
            {"u_teleport": location("berserk_godo_location"), "force_safe": True},
            probe("count-back-at-forge", {"u_at_om_location": FORGE[1]}),
            math("u_berserk_probe_count_prepared = 1"),
        ],
    }]


def benchmark(scene):
    position = location("probe_bench_position")
    effects = []
    if scene == "eclipse":
        effects += [
            target("probe_bench_position", "berserk_eclipse_expanded_arrival", "berserk_eclipse_expanded_special"),
            {"u_teleport": position, "force_safe": True},
            probe("benchmark-eclipse-site", {"u_at_om_location": "berserk_eclipse_expanded_arrival"}),
            math("u_berserk_eclipse_trial_active = 1"),
        ]
    elif scene == "siege":
        effects += [
            target("probe_bench_position", "berserk_flora_manor_west", "berserk_flora_manor_special"),
            {"u_teleport": position, "force_safe": True},
            probe("benchmark-siege-site", {"u_at_om_location": "berserk_flora_manor"}),
            {"u_location_variable": location("berserk_flora_location")},
            {"u_location_variable": location("berserk_flora_center")},
            math("berserk_flora_treehouse_layout = 4"), math("berserk_flora_siege_state = 2"),
            math("berserk_flora_siege_v2 = 1"), math("berserk_flora_fire_phase = 1"),
            math("berserk_flora_siege_started = time('now')"),
            # Keep the avatar stationary for a repeatable sample of the active handlers.
            math("berserk_flora_zodd_spawned = 1"), math("berserk_flora_grunbeld_spawned = 1"),
            math("berserk_flora_escort_started = 1"),
        ]
    return effects + [math("u_probe_bench_start = time('now')"), math("u_probe_bench_pending = 1"),
                      marker("BENCH READY"), {"u_assign_activity": "ACT_WAIT", "duration": "2 minutes"}]


def prepare(user, mode):
    config = user / "config"
    config.mkdir()
    (config / "options.json").write_text(json.dumps([{"name": "USE_LANG", "value": "en"}]))
    for name in PACKAGES:
        shutil.copytree(ROOT / "mods" / name, user / "mods" / name)
    world = user / "save" / WORLD
    world.mkdir(parents=True)
    (world / "mods.json").write_text(json.dumps(["dda", *PACKAGES, "BerserkCIProbe"]))
    (world / "worldoptions.json").write_text(json.dumps([
        {"name": "CHARACTER_POINT_POOLS", "value": "story_teller"},
        {"name": "WANDER_SPAWNS", "value": "false"},
    ]))
    probe_dir = user / "mods" / "BerserkCIProbe"
    probe_dir.mkdir()
    give_probe = [{"u_spawn_item": "berserk_ci_probe"}]
    if mode in ("late", "compact", "count"):
        give_probe.insert(0, {"u_spawn_item": "backpack", "force_equip": True, "suppress_message": True})
    test_effects = {"suite": suite, "alternate": alternate, "late": late, "compact": compact, "count": count}
    records = [
        {"type": "MOD_INFO", "id": "BerserkCIProbe", "name": "Berserk CI Probe",
         "description": "Isolated native test fixture", "category": "content", "dependencies": ["Berserk"]},
        {"type": "effect_on_condition", "id": "EOC_BERSERK_CI_GIVE_PROBE", "eoc_type": "EVENT",
         "required_event": "game_start", "condition": "u_is_avatar", "effect": give_probe},
        {"type": "ITEM", "id": "berserk_ci_probe", "copy-from": "paper", "name": {"str": "campaign probe"},
         "volume": "1 ml", "use_action": {"type": "effect_on_conditions", "description": "Run campaign test",
                                         "effect_on_conditions": ["EOC_BERSERK_CI_PROBE"]}},
        {"type": "effect_on_condition", "id": "EOC_BERSERK_CI_PROBE",
         "effect": test_effects[mode]() if mode in TESTS else benchmark(mode)},
    ]
    if mode not in TESTS:
        records.append({"type": "effect_on_condition", "id": "EOC_BERSERK_CI_BENCH_END",
                        "recurrence": "1 second", "global": True, "condition": {"and": [
                            math("u_probe_bench_pending == 1"),
                            math("time('now') - u_probe_bench_start >= 100"),
                        ]}, "effect": [math("u_probe_bench_pending = 0"), marker("BENCH 100")]})
    (probe_dir / "modinfo.json").write_text(json.dumps([records[0]]))
    (probe_dir / "probe.json").write_text(json.dumps(records[1:]))


class Terminal:
    def __init__(self, game, user, seed):
        self.screen = pyte.Screen(173, 75)
        self.stream = pyte.ByteStream(self.screen)
        env = dict(os.environ, TERM="xterm-256color", LC_ALL="C.UTF-8", LANGUAGE="en")
        self.child = pexpect.spawn(str(game / "cataclysm"),
            ["--userdir", str(user), "--seed", seed, "--disable-ascii-art"], cwd=str(game),
            env=env, dimensions=(75, 173))

    def drain(self, seconds):
        until = time.monotonic() + seconds
        while time.monotonic() < until:
            try:
                self.stream.feed(self.child.read_nonblocking(65536, timeout=.08))
            except pexpect.TIMEOUT:
                pass

    def screen_text(self, width=None):
        return "\n".join(line[:width].rstrip() for line in self.screen.display)

    def wait(self, label, timeout=20, width=None, dismiss=()):
        until = time.monotonic() + timeout
        while True:
            full_view = self.screen_text()
            if "DEBUG :" in full_view or "not found in mods folder" in full_view or "FAIL " in full_view:
                raise RuntimeError(f"Missing {label!r}:\n{full_view}")
            if label in full_view:
                return
            if time.monotonic() >= until:
                raise RuntimeError(f"Timed out waiting for {label!r}:\n{full_view}")
            # Keep narrative popups distinct from their copies in the sidebar log.
            if any(note in self.screen_text(width) for note in dismiss):
                self.send(" ")
            else:
                self.drain(.10)

    def send(self, keys):
        self.child.send(keys.encode())
        self.drain(.30)

    def start(self, start):
        self.wait("Dark Days Ahead")
        self.send("n")
        self.wait("Custom Character")
        self.send("\r")
        self.wait("POINTS", 120)
        self.send("\t")
        self.wait("sort")
        if start in ("early", "late"):
            self.send("/")
            self.send("Guts\r")
            self.wait("Berserk: Guts")
            self.send("\r")
            self.send("\t")
            self.wait("Berserk: Guts before the Eclipse")
            increases = 2
            if start == "late":
                self.send("/")
                self.send("after the Eclipse\r")
                self.wait("Berserk: Guts after the Eclipse")
                increases = 4
            self.send("\r")
            self.send("\t")
            self.send("\t")
            self.wait("Dexterity")
            for key in ["l"] * increases + ["j"] + ["l"] * increases:
                self.send(key)
        else:
            self.send("\t")
            self.wait("Survivor")
            self.send("\t")
            self.send("\t")
            self.wait("Dexterity")
        for _ in range(4):
            self.send("\t")
        self.send("Y")
        self.wait("Wield:", 120, width=125, dismiss=START_POPUPS)

    def use_probe(self):
        self.send("a")
        self.send("/")
        self.send("campaign probe\r")
        self.wait("campaign probe")
        self.send("\r")

    def reload_saved_world(self):
        # After saving, the main menu defaults to Load with the last world selected.
        self.send("\r")
        self.wait(f'Load character from "{WORLD}"')
        self.send("\r")
        self.wait("Wield:", 90, dismiss=START_POPUPS)

    def cpu_seconds(self):
        fields = Path(f"/proc/{self.child.pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(fields[11]) + int(fields[12])) / os.sysconf("SC_CLK_TCK")

    def save_and_quit(self):
        self.send("S")
        self.wait("Save and quit?")
        self.send("Y")
        self.wait("Dark Days Ahead", 60)


def read_save(path):
    with path.open() as stream:
        stream.readline()  # CDDA save format version header.
        return json.load(stream)


def check_saved_targets(world, expected):
    # CDDA 0.I-1 stores surface tiles in layer 10 of each 180×180 overmap.
    missions = read_save(world / "master.gsav")["active_missions"]
    targets = {}
    for mission_id, expected_terrain in expected:
        (mission,) = [entry for entry in missions if entry["type_id"] == mission_id]
        x, y, z = mission["target"]
        if z != 0:
            raise RuntimeError(f"{mission_id} has no surface target: {mission['target']}")
        om_x, tile_x = divmod(x, 180)
        om_y, tile_y = divmod(y, 180)
        tile_index = 180 * tile_y + tile_x
        surface = read_save(world / f"o.{om_x}.{om_y}")["layers"][10]
        for terrain, count in surface:
            if tile_index < count:
                if terrain != expected_terrain:
                    raise RuntimeError(f"{mission_id} points to {terrain}, expected {expected_terrain}")
                print(f"PASS saved-mission-target: {mission_id} -> {expected_terrain} at {(x, y, z)}", flush=True)
                targets[mission_id] = (x, y, z)
                break
            tile_index -= count
        else:
            raise RuntimeError(f"{mission_id} target is outside its saved overmap")
    return targets


def run_campaign(game, mode, seed):
    print(f"engine={ENGINE} seed={seed} packages={','.join(PACKAGES)} mode={mode}", flush=True)
    with tempfile.TemporaryDirectory(prefix="berserk-native-") as folder:
        user = Path(folder)
        prepare(user, mode)
        terminal = Terminal(game, user, seed)
        try:
            terminal.start({"alternate": "survivor", "compact": "late", "late": "late",
                            "count": "late"}.get(mode, "early"))
            if mode not in TESTS and "Safe: On" in terminal.screen_text():
                terminal.send("!")  # Prevent safe mode from stopping the timed wait.
            terminal.use_probe()
            if mode in TESTS:
                for label, state in TESTS[mode]:
                    terminal.wait("PASS " + label, 45, width=125, dismiss=(
                        "You returned human.", "The Skull Knight waits nearby.",
                        "Smoke stings your eyes", "The seal did not take hold.",
                    ))
                    print(f"PASS {label}: {state}", flush=True)
                    terminal.send(" ")
                if mode in MISSION_TARGETS:
                    terminal.save_and_quit()
                    world = user / "save" / WORLD
                    targets = check_saved_targets(world, MISSION_TARGETS[mode])
                    if mode == "count":
                        terminal.reload_saved_world()
                        terminal.use_probe()
                        terminal.wait("PASS count-reloaded", 45)
                        terminal.send(" ")
                        terminal.save_and_quit()
                        if check_saved_targets(world, (COUNT,)) != targets:
                            raise RuntimeError("The Count's mission target changed after reload")
                        print("PASS count-reloaded: Godot retains one mission at the same hall", flush=True)
            else:
                if mode != "normal":
                    terminal.wait("PASS benchmark-" + mode, 75, width=125)
                    terminal.send(" ")
                terminal.wait("BENCH READY", width=125)
                before_cpu = terminal.cpu_seconds()
                start = time.perf_counter()
                # Dismiss the probe to start the native waiting activity.
                terminal.child.send(b" ")
                terminal.wait("BENCH 100", 45, width=125, dismiss=("The smoke thickens.",))
                print(json.dumps({"scene": mode, "turns": 100,
                                  "wall_seconds": round(time.perf_counter() - start, 4),
                                  "engine_cpu_seconds": round(terminal.cpu_seconds() - before_cpu, 4)}), flush=True)
        finally:
            terminal.child.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--mode", default="suite", choices=(*TESTS, "normal", "eclipse", "siege"))
    parser.add_argument("--seed", help="Run only the selected mode with this seed")
    args = parser.parse_args()
    game = args.game.resolve()
    version = (game / "VERSION.txt").read_text()
    if f"commit sha: {ENGINE}\n" not in version:
        raise SystemExit("Wrong CDDA revision for the pinned native fixture")
    run_campaign(game, args.mode, args.seed or SEED)
    if args.mode == "suite" and args.seed is None:
        for seed in (SEED, "ForestCrossing341"):
            run_campaign(game, "late", seed)
        run_campaign(game, "compact", SEED)


if __name__ == "__main__":
    main()
