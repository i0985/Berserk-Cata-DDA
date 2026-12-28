"""Exercise the actual post-Eclipse locators on three regression seeds in isolated CDDA worlds."""
import argparse
import json
from pathlib import Path
import tempfile

from native_campaign import Terminal, invoke, location, math, prepare, probe

TARGETS = {
    "rosine": ("berserk_rosine_nest", location("berserk_hunt_rosine_location")),
    "wyald": ("berserk_wyald_ring", location("berserk_hunt_wyald_location")),
    "breach": ("berserk_local_breach", {"u_val": "berserk_local_breach_location"}),
}
CASES = {
    "Site68f": ("rosine", "breach", "wyald"),
    "Site68d": ("wyald", "rosine", "breach"),
    "Site68b": ("breach", "wyald", "rosine"),
}


def exercise(game, seed):
    with tempfile.TemporaryDirectory(prefix="berserk-sites-") as directory:
        user = Path(directory)
        prepare(user, "alternate")
        path = user / "mods/BerserkCIProbe/probe.json"
        records = json.loads(path.read_text())
        effects = [math("berserk_eclipse_era = 1")]
        labels = []
        for key in CASES[seed]:
            terrain, point = TARGETS[key]
            prefix = "u_berserk_site_" + key
            # Exhaust the previous version's attempts without moving the avatar.
            effects.extend([
                math(prefix + "_tries = 2"),
                math(prefix + "_placement_v31 = 1"),
                math(prefix + "_locator_schema = 2"),
                {"u_location_variable": {"u_val": "berserk_site_" + key + "_search_origin"}},
                invoke(key.upper() + "_FIND"),
                probe(key + "_placed", {"overmap_at_point": terrain, "point": point},
                      prefix + "_tries == 1"),
                {"u_teleport": point, "force_safe": True},
                probe(key + "_arrived", {"u_at_om_location": terrain}),
            ])
            labels.extend([key + "_placed", key + "_arrived"])
        next(r for r in records if r["id"] == "EOC_BERSERK_CI_PROBE")["effect"] = effects
        path.write_text(json.dumps(records))
        terminal = Terminal(game, user, seed)
        try:
            terminal.start("survivor")
            terminal.use_probe()
            for label in labels:
                terminal.wait("PASS " + label, timeout=150)
                print(seed, label, "OK", flush=True)
                terminal.send(" ")
        finally:
            terminal.child.close(force=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", type=Path)
    parser.add_argument("--seed", choices=CASES)
    args = parser.parse_args()
    for seed in ([args.seed] if args.seed else CASES):
        exercise(args.game.resolve(), seed)
