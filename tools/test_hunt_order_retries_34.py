"""Exercise Godot's actual orders with unavailable overmap placements."""

import re
import unittest

from test_reference_journal_33 import Book


PREFIX = 'EOC_BERSERK_'


class UnavailableSites(Book):
    def __init__(self):
        super().__init__()
        self.guts = True
        self.values.update(
            berserk_eclipse_era=1, u_berserk_eclipse_rescue_state=2,
            u_berserk_first_hunt_done=1, u_berserk_breach_sealed=1,
            u_berserk_flora_escaped=1,
        )
        self.overrides[PREFIX + 'EARLY_HUNTS_CLOSED'] = True
        self.overrides[PREFIX + 'APOSTOL_HUMAN_ROUTE'] = True
        self.lookups = []

    def value(self, expression):
        expression = expression.replace("time('30 minutes')", '1800')
        return super().value(re.sub(r'ceil\((.*)\)$', r'-floor(-(\1))', expression))

    def effect(self, action):
        if isinstance(action, dict) and 'target_params' in action:
            self.lookups.append(action['target_params']['om_special'])
            for eoc in action['false_eocs']:
                self.run(eoc)
            return
        super().effect(action)


class HuntOrderRetries(unittest.TestCase):
    def test_count_search_runs_once_until_player_moves_to_a_new_area(self):
        world = UnavailableSites()
        for _ in range(4):
            world.run(PREFIX + 'GODO_HUNT_TAKE_COUNT')
        self.assertEqual(world.lookups, ['berserk_count_residence_special'])
        self.assertFalse(world.missions)
        world.pos = (191, 0, 0)
        world.run(PREFIX + 'GODO_HUNT_TAKE_COUNT')
        self.assertEqual(len(world.lookups), 1)
        world.pos = (192, 0, 0)
        world.run(PREFIX + 'GODO_HUNT_TAKE_COUNT')
        self.assertEqual(len(world.lookups), 2)

    def test_four_requests_spend_one_grunbeld_attempt_at_the_same_time(self):
        world = UnavailableSites()
        world.values['u_berserk_grunbeld_search_after'] = world.now + 1800
        for _ in range(4):
            world.run(PREFIX + 'GODO_HUNT_TAKE_GRUNBELD')
        self.assertEqual(world.lookups, ['berserk_grunbeld_stronghold_special'])
        self.assertEqual(world.values['u_berserk_grunbeld_attempts02'], 1)
        self.assertEqual(world.values['u_berserk_grunbeld_retry_at'], world.now + 1800)
        # A recurring new-area check cannot reset the search at its own origin.
        world.run(PREFIX + 'NOV02_GRUNBELD_NEW_AREA')
        self.assertEqual(world.values['u_berserk_grunbeld_attempts02'], 1)
        for expected in (2, 3, 3):
            world.now += 1800
            world.run(PREFIX + 'GODO_HUNT_TAKE_GRUNBELD')
            self.assertEqual(len(world.lookups), expected)
        world.pos = (1152, 0, 0)
        world.run(PREFIX + 'NOV02_GRUNBELD_NEW_AREA')
        world.run(PREFIX + 'GODO_HUNT_TAKE_GRUNBELD')
        self.assertEqual(len(world.lookups), 4)


if __name__ == '__main__':
    unittest.main()
