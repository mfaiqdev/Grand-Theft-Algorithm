"""
Tests for the campaign layer (heist/) and its screens (gui/product/).

They also guard the promise the campaign makes: the original rules, searches
and agents keep working, on the generated vaults and on the campaign maps.
"""

import os
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import heist                                                    # registers the campaign maps
from ai.controllers import LearnedThiefController, MODEL_PATH
from ai.security_controller import load_security_controller
from algorithms import astar, bfs
from algorithms.route_follower import RouteFollower
from algorithms.trap_detector import GameTrapDetector
from environment import vault_generator
from environment.game import (
    Game, ACTION_WAIT, ACTION_RIGHT, ACTION_DOWN, ACTION_UP, STATUS_WON, STATUS_CAUGHT, STATUS_PLAYING,
    ALERT_CALM, ALERT_ALARM, DOOR_LOCK_TICKS, DOOR_COOLDOWN_TICKS, EVENT_DOOR_UNLOCKED,
)
from environment.security import MODE_CHASE, MODE_PATROL
from environment.vault import Vault
from environment.vault_validator import find_problems
from heist import rating, writing
from gui.product import kit
from heist.coach import Coach
from heist.crew import CREW, CREW_BY_KEY, GADGETS
from heist.game import (
    HeistGame, LIVES, DAZE_TICKS, EVENT_LIFE_LOST, EVENT_POWER_OUT, EVENT_POWER_BACK,
    POWER_WARNING_TICKS, EVENT_LOCK_PUZZLE, EVENT_DOOR_RELOCKED, LOCK_PUZZLES,
)
from heist.levels import LEVELS, LEVELS_BY_NUMBER, daily_level, install
from heist.progress import Progress, earned_achievements, ACHIEVEMENTS

LAIBAH, SARAH, FAIQ = (CREW_BY_KEY[key] for key in ("laibah", "sarah", "faiq"))


def beside_guard(game, index=0):
    """Stand the thief right next to a guard (the next step is a capture)."""
    guard = game.security.guards[index]
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        if game.vault.is_walkable(guard.x + dx, guard.y + dy):
            game.thief.x, game.thief.y = guard.x + dx, guard.y + dy
            return
    raise AssertionError("no free tile beside the guard")


class LevelTests(unittest.TestCase):
    def test_eight_levels_pass_the_projects_own_validator(self):
        self.assertEqual(len(LEVELS), 8)
        for level in LEVELS:
            self.assertEqual(find_problems(level.build_vault()), [], level.name)

    def test_names_and_seeds_are_unique(self):
        self.assertEqual(len({level.name for level in LEVELS}), 8)
        self.assertEqual(len({level.seed for level in LEVELS}), 8)

    def test_seed_builds_the_hand_made_map(self):
        level = LEVELS_BY_NUMBER[4]
        vault = Vault(seed=level.seed)
        self.assertEqual(vault.start, level.start)
        self.assertEqual(vault.items[level.key], "key")
        self.assertEqual(len(vault.guard_routes), len(level.guard_routes))

    def test_generated_vaults_are_not_changed(self):
        original = vault_generator.generate_vault_data
        self.assertTrue(original.knows_campaign)
        install()                                               # a second call wraps nothing twice
        self.assertIs(vault_generator.generate_vault_data, original)
        first, second = Vault(seed=101), Vault(seed=101)
        self.assertEqual(first.grid, second.grid)
        self.assertEqual(find_problems(first), [])
        with self.assertRaises(ValueError):
            Vault(seed=-5)

    def test_every_level_teaches_something_and_is_written(self):
        for level in LEVELS:
            self.assertTrue(level.teaches and level.brief and level.tagline, level.name)
        self.assertEqual(len({level.teaches for level in LEVELS}), 8)

    def test_pin_codes_have_three_digits(self):
        for level in LEVELS:
            if level.pin:
                self.assertEqual(len(level.pin_code), 3)
                self.assertIn(tuple(level.pin["door"]), level.build_vault().locked_doors)

    def test_daily_level_is_the_generated_vault_of_the_date(self):
        import datetime
        level = daily_level(datetime.date(2026, 12, 21))
        self.assertEqual(level.seed, 20261221)
        self.assertEqual(find_problems(level.build_vault()), [])
        self.assertEqual(len(level.paint), 16)
        self.assertTrue(all(len(row) == 28 for row in level.paint))


class OriginalCodeStillWorksTests(unittest.TestCase):
    def test_astar_and_bfs_walk_every_campaign_job(self):
        for level in LEVELS:
            for algorithm in (astar, bfs):
                steps, _explored, won = rating.run_planner(level, algorithm)
                self.assertTrue(won, level.name)
                self.assertGreater(steps, 30)

    def test_astar_matches_bfs_length_on_every_job(self):
        for level in LEVELS:
            table = dict((name, steps) for name, steps, _explored in rating.planner_table(level))
            self.assertEqual(table["A*"], table["BFS"], level.name)
            self.assertEqual(rating.par_steps(level), table["A*"])

    def test_original_game_plays_a_campaign_seed(self):
        game = Game(seed=LEVELS[2].seed)
        state, _reward, done, _info = game.step(ACTION_WAIT)
        self.assertFalse(done)
        self.assertEqual(state["seed"], LEVELS[2].seed)

    def test_trap_detector_reads_campaign_maps(self):
        game = HeistGame(LEVELS[0], LAIBAH)
        self.assertTrue(GameTrapDetector().can_finish(game.get_state()))
        game.thief.energy = 1.0
        self.assertFalse(GameTrapDetector().can_finish(game.get_state()))


class LivesTests(unittest.TestCase):
    def setUp(self):
        self.game = HeistGame(LEVELS[0], LAIBAH)

    def test_a_capture_costs_one_life_and_the_job_goes_on(self):
        game = self.game
        beside_guard(game)
        spot = game.thief.position
        _state, _reward, done, info = game.step(ACTION_WAIT)
        self.assertFalse(done)
        self.assertEqual(game.status, STATUS_PLAYING)
        self.assertEqual(game.lives, LIVES - 1)
        self.assertIn(EVENT_LIFE_LOST, info["events"])
        self.assertEqual(game.thief.position, spot)             # the checkpoint is where it happened
        self.assertEqual(game.checkpoint, spot)

    def test_capture_keeps_progress_and_resets_the_chase(self):
        game = self.game
        game.thief.has_key = True
        game.thief.add_loot(100)
        game.thief.energy = 5.0
        game.alert_level = 2
        game.last_known_pos = (3, 3)
        game.security.guards[0].send_to((3, 3))
        beside_guard(game)
        game.step(ACTION_WAIT)
        self.assertTrue(game.thief.has_key)
        self.assertEqual(game.thief.loot_count, 1)
        self.assertGreaterEqual(game.thief.energy, 24.0)
        self.assertEqual(game.alert_level, ALERT_CALM)
        self.assertIsNone(game.last_known_pos)
        self.assertNotEqual(game.security.guards[0].mode, MODE_CHASE)
        self.assertTrue(all(game.security.is_stunned(i) for i in range(len(game.security.guards))))

    def test_dazed_guards_cannot_catch_and_then_wake_up(self):
        game = self.game
        beside_guard(game)
        game.step(ACTION_WAIT)
        for _tick in range(DAZE_TICKS - 2):
            game.step(ACTION_WAIT)
            self.assertEqual(game.lives, LIVES - 1)
        game.thief.x, game.thief.y = game.vault.start           # the player used the time to get away
        for _tick in range(6):
            game.step(ACTION_WAIT)
        self.assertFalse(game.security.is_stunned(0))
        self.assertEqual(game.lives, LIVES - 1)

    def test_the_third_capture_ends_the_job(self):
        game = self.game
        for _life in range(LIVES):
            game.grace = 0
            game.security.stun = [0] * len(game.security.guards)
            beside_guard(game)
            game.step(ACTION_WAIT)
        self.assertEqual(game.lives, 0)
        self.assertEqual(game.status, STATUS_CAUGHT)

    def test_reset_gives_three_lives_back(self):
        game = self.game
        beside_guard(game)
        game.step(ACTION_WAIT)
        game.reset()
        self.assertEqual((game.lives, game.captures, game.tick), (LIVES, 0, 0))


class MoveAndGadgetTests(unittest.TestCase):
    def game(self, thief=LAIBAH, kit=(), level=0):
        return HeistGame(LEVELS[level], thief, kit)

    def test_signature_move_needs_a_guard_in_reach(self):
        game = self.game()
        self.assertEqual(game.use_move(), [])                   # the guard is far away
        self.assertTrue(game.move_ready())
        guard = game.security.guards[0]
        game.thief.x, game.thief.y = guard.x - 3, guard.y
        self.assertEqual(game.use_move(), [0])
        self.assertTrue(game.security.is_stunned(0))
        self.assertFalse(game.move_ready())
        self.assertEqual(game.use_move(), [])                   # cooling down

    def test_a_wall_blocks_the_move(self):
        game = self.game(FAIQ)
        guard = game.security.guards[0]                         # in the hallway, row 7
        game.thief.x, game.thief.y = guard.x, 4                 # a room above: walls in between
        self.assertEqual(game.move_targets(), [])

    def test_cooldown_runs_out(self):
        game = self.game()
        guard = game.security.guards[0]
        game.thief.x, game.thief.y = guard.x - 3, guard.y
        game.use_move()
        game.thief.x, game.thief.y = game.vault.start
        for _tick in range(LAIBAH.move["cooldown"]):
            game.step(ACTION_WAIT)
        self.assertTrue(game.move_ready())

    def test_sarah_hits_every_guard_nearby(self):
        game = self.game(SARAH, level=3)
        a, b = game.security.guards[0], game.security.guards[1]
        b.x, b.y = a.x + 2, a.y
        game.thief.x, game.thief.y = a.x + 1, a.y
        self.assertEqual(sorted(game.use_move()), [0, 1])

    def test_each_gadget_works_once(self):
        game = self.game(kit=["drink"])
        game.thief.energy = 40.0
        self.assertTrue(game.use_gadget("drink"))
        self.assertEqual(game.thief.energy, 85.0)
        self.assertFalse(game.use_gadget("drink"))
        self.assertFalse(game.use_gadget("emp"))                # not packed

    def test_smoke_hides_the_thief(self):
        game = self.game(kit=["smoke"], level=1)
        camera = game.security.cameras[0]
        tile = sorted(camera.visible_tiles)[len(camera.visible_tiles) // 2]
        game.thief.x, game.thief.y = tile
        game.use_gadget("smoke")
        game.step(ACTION_WAIT)
        self.assertFalse(game.seen_now)
        self.assertEqual(game.alert_level, ALERT_CALM)

    def test_without_smoke_the_same_tile_is_seen(self):
        game = self.game(level=1)
        camera = game.security.cameras[0]
        tile = sorted(camera.visible_tiles)[len(camera.visible_tiles) // 2]
        game.thief.x, game.thief.y = tile
        game.step(ACTION_WAIT)
        self.assertTrue(game.seen_now)

    def test_jammer_blinds_cameras_for_a_while(self):
        game = self.game(kit=["jammer"], level=1)
        game.use_gadget("jammer")
        game.step(ACTION_WAIT)
        self.assertTrue(all(not camera.visible_tiles for camera in game.security.cameras))
        for _tick in range(80):
            game.step(ACTION_WAIT)
        self.assertTrue(any(camera.visible_tiles for camera in game.security.cameras))

    def test_emp_freezes_every_guard(self):
        game = self.game(kit=["emp"], level=3)
        before = [guard.position for guard in game.security.guards]
        game.use_gadget("emp")
        for _tick in range(20):
            game.step(ACTION_WAIT)
        self.assertEqual([guard.position for guard in game.security.guards], before)

    def test_keycard_cancels_the_alarm(self):
        game = self.game(kit=["id"])
        game.alert_level = 2
        game.last_known_pos = (5, 5)
        game.security.guards[0].send_to((5, 5))
        game.use_gadget("id")
        self.assertEqual(game.alert_level, ALERT_CALM)
        self.assertNotEqual(game.security.guards[0].mode, MODE_CHASE)

    def test_mouse_sends_a_guard_with_the_original_chase(self):
        game = self.game(kit=["mouse"])
        guard = game.security.guards[0]
        game.thief.x, game.thief.y = guard.x - 2, guard.y
        game.thief.facing = (-1, 0)
        game.use_gadget("mouse")
        self.assertEqual(guard.mode, MODE_CHASE)
        self.assertLess(guard.target[0], game.thief.x)

    def test_traits(self):
        self.assertEqual(FAIQ.gadget_slots, 4)
        sarah, laibah = self.game(SARAH), self.game(LAIBAH)
        for game in (sarah, laibah):
            game.step(ACTION_RIGHT)
        self.assertGreater(sarah.thief.energy, laibah.thief.energy)
        self.assertEqual(laibah.security.notice_range, 4)

    def test_gadget_list_is_complete(self):
        self.assertEqual(len(GADGETS), 8)
        unlocks = [level.unlocks for level in LEVELS if level.unlocks]
        self.assertEqual(sorted(unlocks), sorted(gadget.key for gadget in GADGETS))


class LockPuzzleTests(unittest.TestCase):
    """Job 1: the red lock is at (11, 8); the thief stands above it in the hallway with the key."""

    def at_the_lock(self, level=1, **options):
        game = HeistGame(LEVELS_BY_NUMBER[level], LAIBAH, **options)
        game.grace = 10 ** 6
        game.thief.has_key = True
        door = sorted(game.vault.locked_doors)[0]
        return game, door

    def test_the_key_alone_does_not_open_the_lock(self):
        game, door = self.at_the_lock()
        game.thief.x, game.thief.y = door[0], door[1] - 1
        _state, _reward, _done, info = game.step(ACTION_DOWN)
        self.assertIn(EVENT_LOCK_PUZZLE, info["events"])
        self.assertIn(door, game.vault.locked_doors)
        self.assertTrue(game.thief.has_key)
        self.assertEqual(game.puzzle_door, door)

    def test_wrong_code_raises_the_alert_and_right_code_opens(self):
        game, door = self.at_the_lock()
        game.thief.x, game.thief.y = door[0], door[1] - 1
        game.step(ACTION_DOWN)
        wrong = "0000" if game.lock_answer() != "0000" else "1111"
        self.assertFalse(game.solve_lock(wrong))
        self.assertEqual(game.alert_level, 1)
        self.assertIn(door, game.vault.locked_doors)
        self.assertTrue(game.solve_lock(game.lock_answer()))
        self.assertNotIn(door, game.vault.locked_doors)
        self.assertFalse(game.thief.has_key)                    # the key is used up, as in the original
        self.assertIn(EVENT_DOOR_UNLOCKED, game.events)

    def test_no_key_no_puzzle(self):
        game, door = self.at_the_lock()
        game.thief.has_key = False
        game.thief.x, game.thief.y = door[0], door[1] - 1
        _state, _reward, _done, info = game.step(ACTION_DOWN)
        self.assertNotIn(EVENT_LOCK_PUZZLE, info["events"])
        self.assertFalse(game.solve_lock(game.lock_answer()))

    def test_each_kind_of_puzzle(self):
        answers = {"copy": "3190", "reverse": "0913", "sort": "0139", "plus1": "4201"}
        self.assertEqual(sorted(answers), sorted(LOCK_PUZZLES))
        for level in LEVELS:
            game = HeistGame(level, LAIBAH)
            game.code = "3190"
            self.assertEqual(game.lock_answer(), answers[level.lock_puzzle], level.name)
            self.assertTrue(game.lock_question())
        self.assertEqual(LEVELS_BY_NUMBER[1].lock_puzzle, "copy")       # the first job is the plain one

    def test_codes_differ_between_tries_but_can_be_fixed(self):
        first = HeistGame(LEVELS[0], LAIBAH, code_seed=5).code
        self.assertEqual(first, HeistGame(LEVELS[0], LAIBAH, code_seed=5).code)
        self.assertEqual(len(first), 4)
        self.assertTrue(first.isdigit())

    def test_ai_players_open_the_lock_with_the_key_alone(self):
        game, door = self.at_the_lock(auto_locks=True)
        game.thief.x, game.thief.y = door[0], door[1] - 1
        game.step(ACTION_DOWN)
        self.assertNotIn(door, game.vault.locked_doors)

    def test_uv_torch_shows_the_answer_the_lock_accepts(self):
        """On every job: what the torch shows is exactly what opens the lock."""
        for level in LEVELS:
            game = HeistGame(level, LAIBAH, ["uv"], code_seed=level.number)
            self.assertEqual(game.uv_answers(), {})                 # off: nothing is shown
            self.assertTrue(game.use_gadget("uv"))
            door = game.code_locks()[0]
            shown = game.uv_answers()
            self.assertEqual(sorted(shown), game.code_locks(), level.name)
            if level.pin:                                           # no key yet: the keypad's riddle
                self.assertEqual(shown[tuple(level.pin["door"])], level.pin_code)
            else:
                self.assertEqual(shown[door], game.lock_answer())
            game.thief.has_key = True                               # with the key it is the code on the tag
            self.assertEqual(game.uv_answers()[door], game.lock_answer())
            self.assertTrue(game.solve_lock(game.uv_answers()[door], door), level.name)
            self.assertNotIn(door, game.uv_answers())               # that lock is open: nothing to show on it
            self.assertTrue(game.code_revealed)

    def test_uv_torch_opens_a_keypad_without_the_key(self):
        for level in (LEVELS[4], LEVELS[7]):
            game = HeistGame(level, LAIBAH, ["uv"])
            door = tuple(level.pin["door"])
            game.use_gadget("uv")
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                if game.vault.is_walkable(door[0] + dx, door[1] + dy):
                    game.thief.x, game.thief.y = door[0] + dx, door[1] + dy
                    break
            self.assertTrue(game.try_pin(game.uv_answers()[door]), level.name)
            self.assertNotIn(door, game.vault.locked_doors)

    def test_uv_torch_is_not_wasted_and_ignores_lockdown_doors(self):
        game = HeistGame(LEVELS[3], LAIBAH, ["uv"])
        door = game.code_locks()[0]
        game.vault.unlock_door(*door)
        self.assertEqual(game.code_locks(), [])
        self.assertFalse(game.use_gadget("uv"))                     # no lock left: the charge is kept
        self.assertEqual(game.charges["uv"], 1)
        self.assertFalse(game.code_revealed)
        game.vault.grid[door[1]][door[0]] = "D"
        game.vault.locked_doors.add(door)
        game.relocked_doors[door] = 10                              # shut by security: it has no code
        self.assertEqual(game.code_locks(), [])
        del game.relocked_doors[door]
        self.assertTrue(game.use_gadget("uv"))
        self.assertEqual(game.charges["uv"], 0)
        self.assertFalse(game.use_gadget("uv"))                     # one use per job

    def test_uv_torch_and_decoy(self):
        game = HeistGame(LEVELS[3], LAIBAH, ["uv", "decoy"])
        self.assertFalse(game.code_revealed)
        game.use_gadget("uv")
        self.assertTrue(game.code_revealed)
        guard = game.security.guards[0]
        game.thief.x, game.thief.y = guard.x - 5, guard.y
        game.use_gadget("decoy")
        self.assertEqual((guard.mode, guard.target), (MODE_CHASE, game.thief.position))
        self.assertIsNotNone(game.decoy)
        game.thief.x, game.thief.y = game.vault.start
        for _tick in range(60):
            game.grace = 99
            game.step(ACTION_WAIT)
        self.assertIsNone(game.decoy)


class LockdownTests(unittest.TestCase):
    """Security shuts the opened door for a while, it reopens, and then it needs a rest."""

    def alarm_with_a_chase(self, game):
        game.grace = 99
        game.alert_level = ALERT_ALARM
        game.alert_timer = 40
        game.last_known_pos = game.thief.position
        guard = game.security.guards[0]
        guard.mode = MODE_CHASE
        guard.target = guard.position                           # chasing, but staying put

    def opened(self, number):
        game = HeistGame(LEVELS_BY_NUMBER[number], LAIBAH)
        door = sorted(game.vault.locked_doors)[0]
        game.thief.has_key = True
        self.assertTrue(game.solve_lock(game.lock_answer(), door))
        return game, door

    def test_lock_then_reopen_then_cooldown_then_lock_again(self):
        game, door = self.opened(3)
        self.alarm_with_a_chase(game)
        _state, _reward, _done, info = game.step(ACTION_WAIT)
        self.assertIn(EVENT_DOOR_RELOCKED, info["events"])
        self.assertIn(door, game.vault.locked_doors)
        self.assertEqual(game.relock_ticks(door), DOOR_LOCK_TICKS)
        shut = 0
        while door in game.vault.locked_doors:
            self.alarm_with_a_chase(game)
            game.step(ACTION_WAIT)
            shut += 1
        self.assertEqual(shut, DOOR_LOCK_TICKS)                 # it opened again by itself
        self.assertIn(door, game.door_cooldowns)
        for _tick in range(DOOR_COOLDOWN_TICKS - 1):            # resting: it cannot be shut
            self.alarm_with_a_chase(game)
            game.step(ACTION_WAIT)
            self.assertNotIn(door, game.vault.locked_doors)
        for _tick in range(3):
            self.alarm_with_a_chase(game)
            game.step(ACTION_WAIT)
        self.assertIn(door, game.vault.locked_doors)            # and after the rest it is shut again

    def test_no_lockdown_without_a_chase_or_on_a_job_without_it(self):
        game, door = self.opened(3)
        game.grace = 99
        for _tick in range(10):                                 # calm: nothing happens
            game.step(ACTION_WAIT)
        self.assertNotIn(door, game.vault.locked_doors)
        game, door = self.opened(1)                             # job 1 has no lockdown
        for _tick in range(10):
            self.alarm_with_a_chase(game)
            game.step(ACTION_WAIT)
        self.assertNotIn(door, game.vault.locked_doors)

    def test_which_jobs_have_lockdown(self):
        self.assertEqual([level.number for level in LEVELS if level.lockdown], [3, 4, 5, 7])
        self.assertEqual([level.number for level in LEVELS if level.learning_security], [6, 8])


class VentTests(unittest.TestCase):
    def setUp(self):
        self.level = LEVELS_BY_NUMBER[3]
        self.game = HeistGame(self.level, LAIBAH)
        self.game.grace = 10 ** 6
        self.one, self.other = self.level.vents[0]

    def test_a_vent_leads_to_its_twin_and_back(self):
        game = self.game
        self.assertIsNone(game.vent_here())
        self.assertFalse(game.use_vent())                       # not standing on a grate
        game.thief.x, game.thief.y = self.one
        energy = game.thief.energy
        self.assertEqual(game.vent_here(), self.other)
        self.assertTrue(game.use_vent())
        self.assertEqual(game.thief.position, self.other)
        self.assertLess(game.thief.energy, energy)
        self.assertFalse(game.use_vent())                       # it needs a rest first
        self.assertEqual(game.thief.position, self.other)
        for _tick in range(40):
            game.grace = 99
            game.step(ACTION_WAIT)
        self.assertTrue(game.use_vent())
        self.assertEqual(game.thief.position, self.one)
        self.assertEqual(game.vents_used, 2)

    def test_no_vent_skips_the_red_lock(self):
        """Both ends of every vent can be walked to from the start without opening a lock."""
        from environment.vault import FLOOR
        for level in LEVELS:
            vault = level.build_vault()
            reached, frontier = {vault.start}, [vault.start]
            while frontier:
                x, y = frontier.pop()
                for step in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    tile = (x + step[0], y + step[1])
                    if tile not in reached and vault.is_walkable(*tile):
                        reached.add(tile)
                        frontier.append(tile)
            for pair in level.vents:
                for tile in pair:
                    self.assertIn(tile, reached, level.name)
                    self.assertEqual(vault.grid[tile[1]][tile[0]], FLOOR, level.name)
                    self.assertNotIn(tile, vault.items, level.name)
        self.assertEqual([level.number for level in LEVELS if level.vents], [2, 3, 4, 5, 6, 7, 8])


class GuardKindTests(unittest.TestCase):
    """One guard of one kind on job 1's hallway route, with the thief parked far away."""

    def walk(self, kind, ticks=120, alert=0):
        game = HeistGame(LEVELS[0], LAIBAH)
        game.security.kinds = [kind]
        game.grace = 10 ** 6
        moves, last = 0, game.security.guards[0].position
        for _tick in range(ticks):
            game.alert_level = alert
            game.alert_timer = 40
            game.step(ACTION_WAIT)
            here = game.security.guards[0].position
            moves += here != last
            last = here
        return moves, game

    def test_heavy_is_slower_and_slim_is_faster(self):
        regular, _game = self.walk("regular")
        heavy, _game = self.walk("heavy")
        slim, _game = self.walk("slim")
        self.assertEqual(regular, 40)                           # the original pace: one tile every 3 ticks
        self.assertLess(heavy, regular * 0.75)
        self.assertGreater(slim, regular * 1.25)

    def test_sleepy_naps_sees_nothing_and_catches_nobody(self):
        game = HeistGame(LEVELS[0], LAIBAH)
        game.security.kinds = ["sleepy"]
        naps = 0
        for _tick in range(240):
            game.grace = 99
            game.step(ACTION_WAIT)
            if game.security.is_napping(0):
                naps += 1
                self.assertEqual(game.security.guards[0].visible_tiles, set())
                beside_guard(game)
                self.assertFalse(game.security.guard_is_touching(game.thief.position, game.vault))
                game.thief.x, game.thief.y = game.vault.start
        self.assertEqual(naps, 64)                              # two naps of 32 ticks in 240 ticks

    def test_the_countdown_to_a_nap_agrees_with_the_nap(self):
        game = HeistGame(LEVELS[0], LAIBAH)
        game.security.kinds = ["sleepy"]
        game.security.notice_range = 0                          # nobody is seen: a plain patrol
        seen = []
        for _tick in range(240):
            game.grace = 99
            game.step(ACTION_WAIT)
            left = game.security.ticks_to_nap(0)
            self.assertEqual(left == 0, game.security.is_napping(0))
            seen.append(left)
        for earlier, later in zip(seen, seen[1:]):              # it counts down one tick at a time
            if earlier and later:
                self.assertEqual(later, earlier - 1)
        game.security.stun_guard(0, 8)
        self.assertIsNone(game.security.ticks_to_nap(0))        # knocked out is not asleep
        self.assertIsNone(HeistGame(LEVELS[0], LAIBAH).security.ticks_to_nap(0))    # the heavy guard never naps

    def test_an_alarm_keeps_the_sleepy_guard_awake(self):
        _moves, game = self.walk("sleepy", ticks=240, alert=2)
        self.assertFalse(game.security.is_napping(0))
        moves_awake, _game = self.walk("sleepy", ticks=240, alert=2)
        moves_dozing, _game = self.walk("sleepy", ticks=240, alert=0)
        self.assertGreater(moves_awake, moves_dozing)

    def test_nervous_calls_every_guard(self):
        game = HeistGame(LEVELS[3], LAIBAH)                     # three guards
        game.security.kinds = ["nervous", "regular", "regular"]
        game.grace = 10 ** 6
        guard = game.security.guards[0]
        game.thief.x, game.thief.y = guard.x + guard.facing[0] * 2, guard.y + guard.facing[1] * 2
        game.security.refresh_views(game.vault)
        self.assertIn(game.thief.position, guard.visible_tiles)
        game.step(ACTION_WAIT)
        self.assertTrue(all(other.mode == MODE_CHASE for other in game.security.guards))
        self.assertTrue(any(effect["kind"] == "backup" for effect in game.pop_effects()))

    def test_veteran_sees_seven_tiles_and_slim_sees_four(self):
        for kind, reach in (("veteran", 7), ("slim", 4), ("regular", 5)):
            _moves, game = self.walk(kind, ticks=4)
            guard = game.security.guards[0]
            furthest = max(max(abs(x - guard.x), abs(y - guard.y)) for x, y in guard.visible_tiles)   # straight ahead
            self.assertEqual(furthest, reach, kind)

    def test_every_job_names_its_guards(self):
        from heist.crew import GUARD_KINDS, GUARD_KINDS_BY_KEY
        self.assertEqual(len(GUARD_KINDS), 6)
        used = set()
        for level in LEVELS:
            self.assertEqual(len(level.guard_kinds), len(level.guard_routes), level.name)
            for kind in level.guard_kinds:
                self.assertIn(kind, GUARD_KINDS_BY_KEY)
                used.add(kind)
        self.assertEqual(used, set(GUARD_KINDS_BY_KEY))         # every kind appears somewhere


class GuardsGoHomeTests(unittest.TestCase):
    """Guards that found nobody stop searching and go back to their rounds."""

    def false_alarm(self, level, ticks=600):
        """The thief stands hidden at the start; the alarm goes off for a spot on a guard's route."""
        game = HeistGame(level, LAIBAH)
        game.security.notice_range = 0                          # a guard walking past the start does not notice her
        security_ai = load_security_controller() if level.learning_security else None
        route = game.security.guards[0].route
        game.alert_level, game.alert_timer, game.last_known_pos = ALERT_ALARM, 40, route[len(route) // 2]
        trips = [0] * len(game.security.guards)
        before = [guard.mode for guard in game.security.guards]
        off_patrol_last = -1
        for tick in range(ticks):
            game.step(ACTION_WAIT, security_ai.choose_action(game) if security_ai else None)
            self.assertFalse(game.seen_now)                     # nobody ever sees the thief in this test
            now = [guard.mode for guard in game.security.guards]
            for index, (old, new) in enumerate(zip(before, now)):
                trips[index] += new == MODE_CHASE and old != MODE_CHASE
            before = now
            if any(mode != MODE_PATROL for mode in now):
                off_patrol_last = tick
        return game, trips, off_patrol_last

    def test_a_checked_spot_is_not_checked_again_and_again(self):
        # With the learning Security AI (jobs 6 and 8) the alarm is raised again every
        # time it dies down, and guards used to be sent back to the same empty spot
        # for as long as the job lasted (up to 67 trips by one guard in 800 ticks).
        for level in LEVELS:
            game, trips, off_patrol_last = self.false_alarm(level)
            self.assertLessEqual(max(trips), 2, level.name)
            self.assertLess(off_patrol_last, 300, level.name)   # then everybody is back on patrol for good
            self.assertIsNone(game.last_known_pos, level.name)
            if level.learning_security:                         # there the alarm never dies down by itself
                self.assertGreaterEqual(game.sightings_cleared, 1, level.name)

    def test_a_real_sighting_still_brings_the_guards(self):
        game, _trips, _last = self.false_alarm(LEVELS_BY_NUMBER[6], ticks=400)
        guard = game.security.guards[0]
        game.grace = 99
        game.security.notice_range = None
        game.thief.x, game.thief.y = guard.x + guard.facing[0], guard.y + guard.facing[1]    # right in his beam
        game.step(ACTION_WAIT)
        self.assertTrue(game.seen_now)
        self.assertEqual(guard.mode, MODE_CHASE)
        self.assertEqual(game.last_known_pos, game.thief.position)

    def chase_around(self, game, guard, stops):
        """Send one guard from stop to stop (nobody is seen) and return how many tiles he walked."""
        walked = 0
        for stop in stops:
            guard.send_to(stop)
            for _tick in range(120):
                here = guard.position
                game.step(ACTION_WAIT)
                walked += guard.position != here
                if guard.position == stop:
                    break
        return walked

    def test_a_guard_who_gives_up_goes_straight_home(self):
        from environment.security import MODE_RETURN, MODE_PATROL, GUARD_CHASE_INTERVAL
        level = LEVELS_BY_NUMBER[3]
        game = HeistGame(level, LAIBAH)
        game.security.kinds = ["regular"] * len(game.security.guards)
        game.security.notice_range = 0
        guard, other = game.security.guards[0], game.security.guards[1]
        home = guard.position
        far, back = other.route[0], guard.route[len(guard.route) // 2]
        walked = self.chase_around(game, guard, [far, back, far, back, far])
        self.assertEqual(len(guard.trail), walked)              # the original guard remembers every step...
        for _tick in range(200):
            game.step(ACTION_WAIT)
            if guard.mode == MODE_RETURN:
                break
        self.assertEqual(guard.mode, MODE_RETURN)
        way_home = astar.find_path(game.vault, guard.position, home)
        self.assertEqual(guard.trail, list(reversed(way_home[1:])))     # ...and now walks the shortest way back
        self.assertLess(len(guard.trail), walked // 2)
        ticks = 0
        while guard.mode != MODE_PATROL:
            game.step(ACTION_WAIT)
            ticks += 1
            self.assertTrue(game.vault.is_walkable(*guard.position))
            self.assertLess(ticks, 400)
        self.assertLessEqual(ticks, (len(way_home) + 1) * GUARD_CHASE_INTERVAL)
        self.assertEqual(guard.position, home)                  # back where he left his route

    def test_with_no_way_round_he_keeps_his_trail_without_the_loops(self):
        from unittest import mock
        game = HeistGame(LEVELS_BY_NUMBER[3], LAIBAH)
        guard = game.security.guards[0]
        guard.x, guard.y = 9, 9
        guard.trail = [(1, 1), (2, 1), (3, 1), (3, 2), (3, 1), (4, 1), (5, 1), (4, 1), (4, 2)]
        with mock.patch("heist.game.astar.find_path", return_value=None):
            game.security._straight_home(guard)
        self.assertEqual(guard.trail, [(1, 1), (2, 1), (3, 1), (4, 1), (4, 2)])

    def test_the_keycard_sends_guards_straight_home_too(self):
        level = LEVELS_BY_NUMBER[3]
        game = HeistGame(level, LAIBAH)
        game.security.notice_range = 0
        guard, other = game.security.guards[0], game.security.guards[1]
        home = guard.position
        walked = self.chase_around(game, guard, [other.route[0], guard.route[len(guard.route) // 2], other.route[0]])
        game.security.call_off()
        self.assertLess(len(guard.trail), walked)
        self.assertEqual(guard.trail[0], home)


class KeypadTests(unittest.TestCase):
    def setUp(self):
        self.level = LEVELS_BY_NUMBER[5]
        self.game = HeistGame(self.level, LAIBAH)
        door = self.level.pin["door"]
        self.game.thief.x, self.game.thief.y = door[0], door[1] + 1

    def test_right_code_opens_the_lock(self):
        self.assertIsNotNone(self.game.pin_door_in_reach())
        self.assertTrue(self.game.try_pin(self.level.pin_code))
        self.assertNotIn(tuple(self.level.pin["door"]), self.game.vault.locked_doors)
        self.assertIsNone(self.game.pin_door_in_reach())

    def test_wrong_code_raises_the_alert(self):
        self.assertFalse(self.game.try_pin("999"))
        self.assertEqual(self.game.alert_level, 1)
        self.assertFalse(self.game.try_pin("998"))
        self.assertEqual(self.game.alert_level, 2)
        self.assertEqual(self.game.pin_fails, 2)

    def test_far_from_the_lock_nothing_happens(self):
        self.game.thief.x, self.game.thief.y = self.game.vault.start
        self.assertFalse(self.game.try_pin(self.level.pin_code))


class PowerCutTests(unittest.TestCase):
    def test_lights_go_out_and_come_back_on_schedule(self):
        level = LEVELS_BY_NUMBER[4]
        first, length, every = level.power_cut
        game = HeistGame(level, LAIBAH)
        seen = []
        for _tick in range(first + every + length + 5):
            game.grace = 99                                     # keep the thief alive: only the clock matters
            _state, _reward, _done, info = game.step(ACTION_WAIT)
            for event in info["events"]:
                if event in (EVENT_POWER_OUT, EVENT_POWER_BACK):
                    seen.append((game.tick, event))
        self.assertEqual(seen, [(first, EVENT_POWER_OUT), (first + length, EVENT_POWER_BACK),
                                (first + every, EVENT_POWER_OUT), (first + every + length, EVENT_POWER_BACK)])

    def test_warning_and_countdown(self):
        level = LEVELS_BY_NUMBER[4]
        first, length, _every = level.power_cut
        game = HeistGame(level, LAIBAH)
        game.tick = first - POWER_WARNING_TICKS - 1
        self.assertFalse(game.lights_warning() or game.lights_out())
        game.tick = first - 3
        self.assertTrue(game.lights_warning())
        game.tick = first + 10
        self.assertTrue(game.lights_out())
        self.assertEqual(game.power_ticks_left(), length - 10)
        game.tick = first + length
        self.assertFalse(game.lights_out())

    def test_a_power_cut_changes_no_rule(self):
        """The same moves give the same game with and without a power cut."""
        level = LEVELS_BY_NUMBER[4]
        with_cut, without = HeistGame(level, LAIBAH), HeistGame(level, LAIBAH)
        saved, level.power_cut = level.power_cut, None
        try:
            for _tick in range(200):
                with_cut_state = None
                level.power_cut = saved
                a = with_cut.step(ACTION_WAIT)[0]
                level.power_cut = None
                b = without.step(ACTION_WAIT)[0]
                self.assertEqual((a["guards"], a["cameras"], a["alert_level"], a["status"]),
                                 (b["guards"], b["cameras"], b["alert_level"], b["status"]))
        finally:
            level.power_cut = saved

    def test_power_cuts_come_early_and_often(self):
        """Nobody finishes before the first cut, and the wait for the next one is short."""
        for level in LEVELS + [daily_level()]:
            if not level.power_cut:
                continue
            first, length, every = level.power_cut
            self.assertGreater(first, POWER_WARNING_TICKS, level.name)      # room for the flicker
            self.assertLessEqual(first, 64, level.name)                     # within 8 seconds
            self.assertLess(first, rating.par_steps(level), level.name)     # before a perfect run ends
            self.assertLessEqual(every, 160, level.name)                    # again within 20 seconds
            self.assertGreaterEqual(every - length, 80, level.name)         # but 10 seconds of light between

    def test_which_jobs_have_power_cuts(self):
        for number in (1, 3, 7):
            self.assertIsNone(LEVELS_BY_NUMBER[number].power_cut)
        for number in (2, 4, 5, 6, 8):
            self.assertIsNotNone(LEVELS_BY_NUMBER[number].power_cut)


class CoachTests(unittest.TestCase):
    @unittest.skipUnless(MODEL_PATH.is_file(), "no trained thief model")
    def test_the_trained_thief_finishes_every_job_with_every_thief(self):
        for level in LEVELS:
            security = load_security_controller() if level.learning_security else None
            for thief in CREW:
                game = HeistGame(level, thief)
                coach = Coach(game)
                for _tick in range(2500):
                    coach.act(security.choose_action(game) if security else None)
                    if game.is_over():
                        break
                self.assertEqual(game.status, STATUS_WON, f"{level.name} / {thief.name}")

    @unittest.skipUnless(MODEL_PATH.is_file(), "no trained thief model")
    def test_coach_moves_come_from_the_real_agent(self):
        game = HeistGame(LEVELS[0], LAIBAH)
        coach = Coach(game)
        self.assertIsInstance(coach.controller, LearnedThiefController)
        coach.act()
        notes = coach.explain()
        self.assertEqual(len(notes["state"]), 6)
        self.assertIn(notes["goal"], ("KEY", "DOOR", "LOOT", "EXIT", "ENERGY", "WAIT", "FLEE"))


class RatingTests(unittest.TestCase):
    def test_stars(self):
        self.assertEqual(rating.stars(False, 0, 10, 100), 0)
        self.assertEqual(rating.stars(True, 2, 500, 100), 1)
        self.assertEqual(rating.stars(True, 0, 500, 100), 2)
        self.assertEqual(rating.stars(True, 0, 160, 100), 3)
        self.assertEqual(rating.stars(True, 0, 100, 100, assisted=True), 1)

    def test_grades(self):
        self.assertEqual(rating.grade(100, 100)[0], "A* GRADE")
        self.assertEqual(rating.grade(150, 100)[0], "GREEDY")
        self.assertEqual(rating.grade(900, 100)[0], "DFS TOURIST")


class ProgressTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "save.json")

    def tearDown(self):
        self.folder.cleanup()

    def test_jobs_unlock_in_order_and_are_saved(self):
        progress = Progress(self.path)
        self.assertTrue(progress.is_unlocked(1))
        self.assertFalse(progress.is_unlocked(2))
        self.assertEqual(progress.record_clear(1, 2, 90), "smoke")
        self.assertIsNone(progress.record_clear(1, 3, 80))      # nothing new the second time
        again = Progress(self.path)
        self.assertTrue(again.is_unlocked(2))
        self.assertEqual((again.stars(1), again.best_steps(1)), (3, 80))
        self.assertEqual(again.gadgets, ["smoke"])
        self.assertEqual(again.next_job(), 2)

    def test_a_worse_replay_does_not_lower_the_record(self):
        progress = Progress(self.path)
        progress.record_clear(1, 3, 80)
        progress.record_clear(1, 1, 300)
        self.assertEqual((progress.stars(1), progress.best_steps(1)), (3, 80))

    def test_damaged_file_starts_a_new_career(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        progress = Progress(self.path)
        self.assertEqual(progress.cleared_count(), 0)
        progress.record_fail(1)
        progress.record_fail(1)
        self.assertTrue(Progress(self.path).help_offered(1))

    def test_kit_is_exactly_what_was_packed(self):
        progress = Progress(self.path)
        progress.gadgets = ["smoke", "mouse", "jammer", "drink"]
        self.assertEqual(progress.packed_kit(LAIBAH), [])         # nothing packs itself behind your back
        for key in ("smoke", "mouse", "jammer", "drink"):
            progress.toggle_gadget(key, 3)
        self.assertEqual(progress.kit, ["smoke", "mouse", "jammer"])
        self.assertEqual(progress.packed_kit(LAIBAH), ["smoke", "mouse", "jammer"])
        progress.toggle_gadget("mouse", 3)
        self.assertEqual(progress.packed_kit(FAIQ), ["smoke", "jammer"])

    def test_a_new_gadget_packs_itself_only_into_a_free_pocket(self):
        progress = Progress(self.path)                           # Laibah: three pockets
        for number in (1, 2, 3, 4):
            progress.record_clear(number, 1, 100)
        self.assertEqual(progress.gadgets, ["smoke", "mouse", "jammer", "drink"])
        self.assertEqual(progress.kit, ["smoke", "mouse", "jammer"])
        self.assertEqual(Progress(self.path).kit, ["smoke", "mouse", "jammer"])

    def test_nonsense_values_in_the_file_start_a_new_career(self):
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write('{"thief": "sarah", "jobs": {"1": {"stars": "many"}}, "fails": {"1": "x"}}')
        progress = Progress(self.path)
        self.assertEqual(progress.cleared_count(), 0)
        self.assertEqual(progress.thief, "laibah")

    def test_achievements(self):
        progress = Progress(self.path)
        progress.record_clear(1, 3, 70)
        summary = {"won": True, "level": 1, "lives": 3, "assisted": False, "times_seen": 0, "steps": 70, "par": 75,
                   "loot_left": 0, "gadgets_used": 0, "moves_used": 0, "pin_opened": False,
                   "pin_fails": 0}
        earned = earned_achievements(progress, summary)
        for key in ("hello_world", "o1_escape", "a_star", "greedy", "no_dependencies"):
            self.assertIn(key, earned)
        self.assertNotIn("human_in_loop", earned)               # that one is for the last job...
        last = dict(summary, level=LEVELS[-1].number)
        self.assertIn("human_in_loop", earned_achievements(progress, last))
        self.assertNotIn("human_in_loop", earned_achievements(progress, dict(last, assisted=True)))   # ...played by hand
        self.assertEqual(progress.award(earned), earned)
        self.assertEqual(progress.award(earned), [])
        lost = dict(summary, won=False, lives=0)
        self.assertEqual(earned_achievements(progress, lost), ["stack_overflow"])
        self.assertEqual(len(ACHIEVEMENTS), 13)


class ChallengeAndCareerTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "save.json")
        self.summary = {"won": True, "assisted": False, "captures": 0, "times_seen": 2, "loot_left": 0,
                        "gadgets_used": 1, "moves_used": 2, "steps": 90, "par": 75, "pin_fails": 0,
                        "ticks": 400, "loot_count": 2, "loot_value": 350, "lives": 3}

    def tearDown(self):
        self.folder.cleanup()

    def test_medals_are_judged_from_the_run(self):
        from heist import challenges
        self.assertEqual(challenges.earned(1, self.summary), ["clean", "greedy", "swift"])
        self.assertEqual(challenges.earned(1, dict(self.summary, captures=1, steps=200)), ["greedy"])
        self.assertEqual(challenges.earned(2, self.summary), ["clean"])            # seen twice, used a gadget
        self.assertEqual(challenges.earned(1, dict(self.summary, assisted=True)), [])
        self.assertEqual(challenges.earned(1, dict(self.summary, won=False)), [])
        self.assertEqual(challenges.TOTAL_MEDALS, 24)
        self.assertEqual(sorted(challenges.JOB_CHALLENGES), [level.number for level in LEVELS])

    def test_medals_are_saved_once(self):
        progress = Progress(self.path)
        self.assertEqual(progress.record_medals(1, ["clean", "greedy"]), ["clean", "greedy"])
        self.assertEqual(progress.record_medals(1, ["clean", "swift"]), ["swift"])
        self.assertEqual(progress.record_medals(0, ["clean"]), [])                  # the Daily Heist has none
        self.assertEqual(Progress(self.path).medal_count(), 3)

    def test_career_totals_come_from_recorded_runs(self):
        progress = Progress(self.path)
        self.assertEqual(progress.stats["runs"], 0)
        self.assertIsNone(progress.favourite_thief())
        progress.record_run(self.summary, "sarah")
        progress.record_run(dict(self.summary, won=False, captures=3, loot_count=0, loot_value=0), "sarah")
        progress.record_run(self.summary, "faiq")
        again = Progress(self.path)
        self.assertEqual((again.stats["runs"], again.stats["escapes"], again.stats["game_overs"]), (3, 2, 1))
        self.assertEqual((again.stats["captures"], again.stats["loot"], again.stats["loot_value"]), (3, 4, 700))
        self.assertEqual(again.stats["gadgets"], 3)
        self.assertEqual(again.thief_runs["sarah"], [2, 1])
        self.assertEqual(again.favourite_thief(), "sarah")
        self.assertGreater(again.completion(), -0.001)


class ResetProgressTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "save.json")

    def tearDown(self):
        self.folder.cleanup()

    def played(self):
        progress = Progress(self.path)
        progress.choose_thief("faiq")
        for number in (1, 2, 3):
            progress.record_clear(number, 3, 80)
        progress.record_fail(4)
        progress.award(["hello_world", "a_star"])
        progress.record_medals(1, ["clean"])
        progress.record_run({"won": True, "assisted": False, "captures": 1, "times_seen": 0, "loot_left": 0,
                             "gadgets_used": 1, "moves_used": 0, "steps": 80, "par": 75, "pin_fails": 0,
                             "ticks": 300, "loot_count": 1, "loot_value": 100}, "faiq")
        return progress

    def assert_first_day(self, progress):
        self.assertEqual(progress.thief, "laibah")
        self.assertEqual((progress.cleared_count(), progress.total_stars(), progress.medal_count()), (0, 0, 0))
        self.assertEqual((progress.gadgets, progress.kit, progress.achievements, progress.fails), ([], [], [], {}))
        self.assertTrue(all(value == 0 for value in progress.stats.values()))
        self.assertTrue(progress.is_unlocked(1))
        self.assertFalse(progress.is_unlocked(2))
        self.assertEqual(progress.next_job(), 1)

    def test_reset_clears_everything_and_the_file(self):
        progress = self.played()
        self.assertEqual(progress.cleared_count(), 3)
        progress.reset()
        self.assert_first_day(progress)
        self.assert_first_day(Progress(self.path))              # a restart does not bring it back

    def test_reset_with_no_file_and_with_a_damaged_file(self):
        progress = Progress(self.path)                           # no file yet
        progress.reset()
        self.assertTrue(os.path.exists(self.path))
        self.assert_first_day(Progress(self.path))
        with open(self.path, "w", encoding="utf-8") as handle:
            handle.write("{{{ not a save file")
        progress = Progress(self.path)
        progress.reset()
        self.assert_first_day(Progress(self.path))

    def test_the_dialog_needs_the_word_and_keeps_the_settings(self):
        import pygame
        from gui.app import App
        from gui.settings import Settings
        from gui.product.career import SettingsScreen
        from gui.product import screens
        pygame.init()
        window = pygame.display.set_mode((1280, 720))
        settings_path = os.path.join(self.folder.name, "settings.json")
        settings = Settings(settings_path)
        settings.set("music_volume", 0.35)
        settings.set("story_seen", True)
        app = App(window, settings)
        app.start_product(self.played())

        def press(key, text=""):
            app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=text, mod=0))

        app.show_settings()
        screen = app.screen
        self.assertIsInstance(screen, SettingsScreen)
        screen.choose("ask_reset")
        self.assertTrue(screen.confirming)
        app.draw()
        press(pygame.K_RETURN)                                  # Enter on the default button = Cancel
        self.assertFalse(screen.confirming)
        self.assertEqual(app.progress.cleared_count(), 3)
        screen.choose("ask_reset")
        press(pygame.K_RIGHT)
        press(pygame.K_RETURN)                                  # RESET is still locked: nothing happens
        self.assertEqual(app.progress.cleared_count(), 3)
        for letter in "rese":
            press(getattr(pygame, "K_" + letter), letter)
        self.assertFalse(screen.dialog[1].enabled)
        press(pygame.K_t, "t")
        self.assertTrue(screen.dialog[1].enabled)
        screen.dialog_choice = 1
        press(pygame.K_RETURN)
        self.assertFalse(screen.confirming)
        self.assert_first_day(app.progress)
        self.assert_first_day(Progress(self.path))
        self.assertEqual(Settings(settings_path).get("music_volume"), 0.35)     # preferences are kept
        self.assertFalse(Settings(settings_path).get("story_seen"))             # the intro plays again
        screen.choose("back")
        self.assertIsInstance(app.screen, screens.HomeScreen)
        self.assertEqual(app.screen.buttons[0].label, "START YOUR CAREER")

    def test_restarting_a_job_is_not_a_reset(self):
        import pygame
        from gui.app import App
        from gui.settings import Settings
        pygame.init()
        window = pygame.display.set_mode((1280, 720))
        app = App(window, Settings(os.path.join(self.folder.name, "settings.json")))
        app.start_product(self.played())
        app.play_job(2)
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="", mod=0))
        app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_p, unicode="", mod=0))
        app.screen._menu_action("retry")
        self.assertEqual(app.screen.level.number, 2)
        self.assertEqual(app.screen.game.tick, 0)
        self.assertEqual((app.progress.cleared_count(), app.progress.total_stars()), (3, 9))


class ScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pygame
        pygame.init()
        cls.pygame = pygame
        cls.window = pygame.display.set_mode((1280, 720))

    def setUp(self):
        from gui.app import App
        from gui.settings import Settings
        self.folder = tempfile.TemporaryDirectory()
        settings = Settings(os.path.join(self.folder.name, "settings.json"))
        self.app = App(self.window, settings)
        self.app.start_product(Progress(os.path.join(self.folder.name, "save.json")))

    def tearDown(self):
        self.folder.cleanup()

    def frames(self, count=20):
        for _frame in range(count):
            self.app.update(1 / 30)
            self.app.draw()

    def key(self, key, text=""):
        self.app.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=key, unicode=text, mod=0))

    def test_plain_app_still_opens_the_original_menu(self):
        from gui.app import App
        from gui.screens.main_menu import MainMenuScreen
        app = App(self.window, self.app.settings)
        self.assertIsInstance(app.screen, MainMenuScreen)
        self.assertEqual(app.screen.buttons[-1].label, "Quit")

    def test_every_menu_screen_draws(self):
        from gui.product import screens
        app = self.app
        self.assertIsInstance(app.screen, screens.HomeScreen)
        for show, kind in ((app.show_crew, screens.CrewScreen), (app.show_jobs, screens.JobsScreen),
                           (app.show_kit, screens.KitScreen), (app.show_trophies, screens.TrophiesScreen),
                           (app.show_credits, screens.CreditsScreen), (app.show_comic, screens.ComicScreen)):
            show()
            self.assertIsInstance(app.screen, kind)
            self.frames(8)
        app.show_how(app.screen)
        self.frames(4)

    def test_comic_ends_at_home_and_is_remembered(self):
        from gui.product import screens
        self.app.show_comic()
        for _page in range(10):
            self.key(self.pygame.K_RETURN)
        self.assertIsInstance(self.app.screen, screens.HomeScreen)
        self.assertTrue(self.app.settings.get("story_seen"))

    def test_lab_hub_leads_everywhere_and_back_home(self):
        from gui.product import screens
        from gui.product.lab import LabScreen, CompareScreen, ROOMS
        from gui.screens.setup import SetupScreen
        from gui.screens.help import HelpScreen
        wanted = {"compare": CompareScreen, "help": HelpScreen, "back": screens.HomeScreen}
        for _label, action, _words in ROOMS:
            self.app.show_main_menu()
            self.assertIsInstance(self.app.screen, LabScreen)       # not the old menu
            self.app.screen.choose(action)
            self.assertIsInstance(self.app.screen, wanted.get(action, SetupScreen), action)
            self.frames(3)
        self.assertTrue(self.app.running)

    def test_locked_job_cannot_be_opened_from_the_jobs_screen(self):
        self.app.show_jobs()
        self.assertTrue(self.app.screen.buttons[0].enabled)
        self.assertFalse(self.app.screen.buttons[1].enabled)

    def test_player_walks_and_pauses(self):
        self.app.play_job(1)
        screen = self.app.screen
        self.assertEqual(screen.phase, "brief")
        self.key(self.pygame.K_RETURN)
        start = screen.game.thief.position
        self.key(self.pygame.K_d)
        self.frames(12)
        self.assertGreater(screen.game.thief.position[0], start[0])
        self.key(self.pygame.K_p)
        self.assertEqual(screen.phase, "paused")
        tick = screen.game.tick
        self.frames(10)
        self.assertEqual(screen.game.tick, tick)                # nothing moves while paused

    def test_click_walks_with_astar(self):
        from gui.product.board import centre
        self.app.play_job(1)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        self.app.handle_event(self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1, pos=centre((5, 4))))
        self.assertEqual(screen.path[-1], (5, 4))
        self.frames(60)
        self.assertEqual(screen.game.thief.position, (5, 4))

    @unittest.skipUnless(MODEL_PATH.is_file(), "no trained thief model")
    def test_coached_job_reaches_the_debrief_and_unlocks_the_next(self):
        self.app.play_job(1, coached=True)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        for _frame in range(6000):
            self.app.update(1 / 30)
            if screen.phase == "over":
                break
        self.app.draw()
        self.assertTrue(screen.summary["won"])
        self.assertEqual(screen.summary["stars"], 1)            # assisted
        self.assertTrue(self.app.progress.is_unlocked(2))
        self.assertIn("pair_programming", self.app.progress.achievements)
        stats = self.app.progress.stats                         # the career board counts this run
        self.assertEqual((stats["runs"], stats["escapes"], stats["coach_runs"]), (1, 1, 1))
        self.assertEqual(stats["steps"], screen.summary["steps"])
        self.assertEqual(self.app.progress.thief_runs["laibah"], [1, 1])
        self.assertEqual(self.app.progress.medal_count(), 0)    # no medals for a coached run

    def test_keypad_on_screen(self):
        self.app.play_job(5)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        door = LEVELS_BY_NUMBER[5].pin["door"]
        screen.game.thief.x, screen.game.thief.y = door[0], door[1] + 1
        self.key(self.pygame.K_e)
        self.assertEqual(screen.phase, "pin")
        for digit in LEVELS_BY_NUMBER[5].pin_code:
            self.key(getattr(self.pygame, "K_" + digit), digit)
        self.key(self.pygame.K_RETURN)
        self.assertTrue(screen.game.pin_opened)
        self.assertEqual(screen.phase, "play")

    def test_power_cut_darkens_the_screen_and_lifts_again(self):
        self.app.play_job(4)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        first, length, _every = LEVELS_BY_NUMBER[4].power_cut
        screen.game.grace = 10 ** 6                             # nobody interrupts the test
        screen.game.tick = first - 1
        self.frames(30)
        self.assertTrue(screen.game.lights_out())
        self.assertGreater(screen.dark_amount, 0.9)
        screen.game.tick = first + length + 1
        self.frames(30)
        self.assertLess(screen.dark_amount, 0.05)

    def test_click_route_continues_through_a_door_it_unlocks(self):
        from gui.product.board import centre
        self.app.play_job(1)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        game = screen.game
        game.grace = 10 ** 6
        game.thief.has_key = True
        game.thief.x, game.thief.y = 11, 6                      # in the hallway, above the red lock
        self.app.handle_event(self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1, pos=centre((11, 10))))
        self.frames(20)
        self.assertEqual((screen.phase, screen.pin_mode), ("pin", "code"))     # the lock asks for its code
        buttons = dict(screen._keypad_buttons())
        for digit in game.lock_answer():                        # click it in on the keypad
            self.app.handle_event(self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1,
                                                          pos=buttons[digit].center))
        self.app.handle_event(self.pygame.event.Event(self.pygame.MOUSEBUTTONDOWN, button=1, pos=buttons["OK"].center))
        self.assertEqual(screen.phase, "play")
        self.frames(40)
        self.assertEqual(game.thief.position, (11, 10))         # and the walk carries on

    def test_glassbrain_in_a_job_is_the_real_astar(self):
        from algorithms import astar as astar_module
        self.app.play_job(1)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        screen.game.grace = 10 ** 6
        self.key(self.pygame.K_g)
        self.frames(6)
        view = screen.brain
        self.assertEqual(view.algorithm, "A*")
        self.assertTrue(view.finished)
        self.assertGreater(view.nodes_expanded, 5)
        self.assertEqual(view.path[0], screen.game.thief.position)
        self.assertEqual(view.path[-1], LEVELS[0].key)             # the first objective is the key
        plain = astar_module.find_path(screen.game.vault, screen.game.thief.position, LEVELS[0].key,
                                       through_locked_doors=True)
        self.assertEqual(len(view.path), len(plain))
        self.assertEqual(screen.route, view.path)                  # the route is there at once, whole
        self.key(self.pygame.K_t)
        self.frames(4)

    def test_glassbrain_draws_the_path_and_nothing_else(self):
        """The tiles A* expanded on the way are not drawn: only the path could be walked."""
        from gui.product.board import Board, centre
        self.app.play_job(1)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        screen.game.grace = 10 ** 6
        self.frames(2)
        screen.time = 5.0                                       # one moment, so both pictures can be compared
        screen.speech_time = 0.0
        screen.draw(self.window)
        before = self.window.copy()
        self.key(self.pygame.K_g)
        screen.time = 5.0
        screen.speech_time = 0.0
        screen.draw(self.window)
        on_path = set(screen.brain.path)
        expanded_only = [tile for tile in screen.brain.closed if tile not in on_path]
        self.assertGreater(len(expanded_only), 10)              # A* did look at tiles beside the path
        seen = set()
        for watcher in screen.game.security.guards:
            seen |= watcher.visible_tiles
        for tile in expanded_only:
            if tile in seen:
                continue                                        # a beam pulses: not a fair comparison
            self.assertEqual(self.window.get_at(centre(tile)), before.get_at(centre(tile)), tile)
        changed = sum(1 for tile in screen.brain.path[1:-1]
                      if any(self.window.get_at((centre(tile)[0] + dx, centre(tile)[1])) !=
                             before.get_at((centre(tile)[0] + dx, centre(tile)[1])) for dx in range(-19, 20)))
        self.assertGreater(changed, len(screen.brain.path) // 2)    # the path itself is drawn
        self.assertFalse(hasattr(Board, "_draw_brain"))

    def test_risk_map_changes_what_astar_plans(self):
        """With H on, A* pays 1 + RISK_WEIGHT x risk per tile: the same rule as "A* Risk" in the Lab."""
        from ai.risk_aware import RISK_WEIGHT
        self.app.play_job(4)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        screen.game.grace = 10 ** 6
        self.assertIsNone(screen._risk_cost())
        self.key(self.pygame.K_h)
        self.key(self.pygame.K_g)
        target = screen.brain.path[-1]
        plain = screen.brain.path_cost
        screen.risk.risks = {tile: 1.0 for tile in screen.brain.path[1:-1]}   # the model fears the direct route
        cost = screen._risk_cost()
        self.assertEqual(cost(screen.brain.path[1]), RISK_WEIGHT)
        self.assertEqual(cost((1, 1)), 0.0)
        screen._plan_route()
        self.assertEqual(screen.brain.path[-1], target)
        self.assertGreater(screen.brain.path_cost, plain)           # the safe way costs more than the short one
        self.assertLess(screen.brain.path_cost, plain + RISK_WEIGHT * (len(screen.brain.path) - 2))
        self.frames(4)

    def test_settings_work_and_persist(self):
        from gui.product import kit
        from gui.product.career import SettingsScreen, SLIDERS, SWITCHES
        from gui.settings import Settings
        self.app.show_settings()
        screen = self.app.screen
        self.assertIsInstance(screen, SettingsScreen)
        self.frames(3)
        screen.change(1, value=0.2)                             # music
        screen.change(0, amount=-0.05)                          # master
        reduced = len(SLIDERS) + [key for _label, key in SWITCHES].index("reduced_effects")
        try:
            screen.change(reduced)
            self.assertTrue(kit.reduced)
            saved = Settings(self.app.settings.path)
            self.assertEqual((saved.get("music_volume"), saved.get("master_volume")), (0.2, 0.75))
            self.assertTrue(saved.get("reduced_effects"))
            self.app.play_job(2)
            self.key(self.pygame.K_RETURN)
            self.app.screen.board.flash((255, 0, 0))
            self.assertEqual(self.app.screen.board.effects, [])     # no flashes with reduced effects
        finally:
            self.app.settings.set("reduced_effects", False)
            kit.reduced = False

    def test_the_lab_draws_with_the_campaign_board(self):
        from environment.mission import MissionSetup
        from gui.product.labview import ComicRenderer
        from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
        from gui.theme import COLORS
        from gui.product import kit
        for mode in (MODE_HUMAN_VS_AI, MODE_AI_VS_AI):
            self.app.start_mode(mode, MissionSetup(seed=101))
            self.assertIsInstance(self.app.screen.renderer, ComicRenderer, mode)
            self.frames(6)
        self.app.start_mode(MODE_RACE, MissionSetup(seed=LEVELS[3].seed))       # a campaign map in the race
        panels = [value for value in vars(self.app.screen).values() if isinstance(value, list) and value
                  and hasattr(value[0], "renderer")]
        self.assertTrue(panels)
        self.assertTrue(all(isinstance(panel.renderer, ComicRenderer) for panel in panels[0]))
        self.frames(6)
        self.app.show_setup(MODE_RACE)
        self.frames(3)
        self.assertEqual(COLORS["ink"], kit.INK)                # one palette for both halves of the game

    def test_search_comparison_shows_the_real_searches(self):
        from algorithms import astar as astar_module, bfs as bfs_module, dfs as dfs_module, greedy as greedy_module
        from algorithms.grid_graph import GridGraph
        self.app.show_compare(3)
        screen = self.app.screen
        for _frame in range(900):
            self.app.update(1 / 30)
            if all(view.finished for view in screen.views):
                break
        self.app.draw()
        level = LEVELS[3]
        graph = GridGraph(level.build_vault(), through_locked_doors=True)
        for view, module in zip(screen.views, (bfs_module, dfs_module, greedy_module, astar_module)):
            self.assertTrue(view.finished)
            result = None
            for result in module.search(graph, level.start, level.key):    # the search itself, run to its end
                pass
            self.assertEqual(view.path, result.path, module.NAME)
            self.assertEqual(view.nodes_expanded, result.nodes_expanded, module.NAME)
        bfs_view, _dfs_view, _greedy_view, astar_view = screen.views
        self.assertEqual(len(bfs_view.path), len(astar_view.path))
        self.assertLess(astar_view.nodes_expanded, bfs_view.nodes_expanded)
        screen.choose("next")
        self.assertEqual(screen.level.number, 5)

    def test_career_board_draws_from_real_numbers(self):
        from gui.product.career import CareerScreen
        self.app.show_career()
        self.assertIsInstance(self.app.screen, CareerScreen)
        self.frames(3)

    def test_walk_frames_have_no_slivers_of_other_drawings(self):
        """A piece of the neighbouring sprite used to show beside Faiq on the home screen."""
        import glob
        folder = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "art")
        frames = sorted(glob.glob(os.path.join(folder, "crew", "*walk*.png"))
                        + glob.glob(os.path.join(folder, "guard", "walk*.png"))
                        + glob.glob(os.path.join(folder, "crew", "*taunt*.png")))
        self.assertEqual(len(frames), 15)
        for path in frames:
            image = self.pygame.image.load(path).convert_alpha()
            parts = self.pygame.mask.from_surface(image, 0).connected_components()
            biggest = max(part.count() for part in parts)
            for part in parts:
                if part.count() == biggest:
                    continue
                box = part.get_bounding_rects()[0]
                at_the_edge = box.left <= 0 or box.right >= image.get_width()
                self.assertFalse(at_the_edge and part.count() < 0.05 * biggest, os.path.basename(path))

    def test_pictures_are_large_enough_for_where_they_are_shown(self):
        """A picture drawn larger than its file is blurred.  The biggest use of each kind is checked."""
        from gui.product import kit
        needs = {"crew/{}_walk0": 330, "crew/{}_walk1": 330, "crew/{}_walk2": 330,      # home screen
                 "crew/{}_pose": 400, "crew/{}_caught": 300}                             # debrief cards
        for thief in CREW:
            for name, shown in needs.items():
                self.assertGreaterEqual(kit.picture(name.format(thief.key)).get_height(), shown, name.format(thief.key))
        for name, shown in (("guard/walk0", 330), ("guard/walk1", 330), ("guard/walk2", 330), ("guard/laugh", 250),
                            ("guard/dazed0", 150), ("props/padlock", 40), ("props/trophy", 52), ("props/key", 54)):
            self.assertGreaterEqual(kit.picture(name).get_height(), shown, name)

    def test_walk_frames_of_one_figure_are_one_height_and_complete(self):
        """The three walk pictures of a figure stand on one line, and no shoe is cut off at the edge."""
        from gui.product import kit
        for stem in [f"crew/{thief.key}_walk" for thief in CREW] + ["guard/walk"]:
            frames = [kit.picture(f"{stem}{index}") for index in range(3)]
            self.assertEqual(len({frame.get_height() for frame in frames}), 1, stem)
            for frame in frames:
                width, height = frame.get_size()
                for x in (0, width - 1):                        # a shoe cut by the edge is a long flat line there;
                    solid = sum(1 for y in range(height // 2, height) if frame.get_at((x, y))[3] > 128)
                    self.assertLess(solid, height * 0.04, stem)    # a toe that just reaches it is a few pixels

    def test_vault_tiles_follow_the_reference_build(self):
        from gui.product import board
        from gui.product.board import Board, TILE, LIFT, PAINTS, PLATE
        level = LEVELS[0]
        vault = level.build_vault()
        picture = Board(level, vault).still()
        self.assertEqual(picture.get_size(), (board.BOARD_W, board.BOARD_H))

        def top_of(x, y):
            return tuple(picture.get_at((x * TILE + 4, y * TILE + 14)))[:3]     # a corner of the lid, clear of any mark
        frame, teal, pink = (PAINTS[name][2] for name in ("frame", "teal", "pink"))
        for x in range(board.COLUMNS):                          # the outer ring is the navy frame
            self.assertEqual(top_of(x, 0), frame)
            self.assertEqual(top_of(x, board.ROWS - 1), frame)
        for y in range(1, board.ROWS - 1):
            self.assertEqual(top_of(0, y), frame)
            self.assertEqual(top_of(board.COLUMNS - 1, y), frame)
        self.assertEqual(top_of(6, 1), teal)                    # "t" and "p" in the job's map
        self.assertEqual(top_of(6, 4), pink)
        plates = sum(1 for x in range(board.COLUMNS)
                     if tuple(picture.get_at((x * TILE + 20, (board.ROWS - 1) * TILE + 12)))[:3] == PLATE)
        self.assertEqual(plates, len([x for x in range(board.COLUMNS) if (x + board.ROWS - 1) % 4 == 1]))
        floor = tuple(picture.get_at((2 * TILE + 30, 6 * TILE + 30)))[:3]       # plain floor, no wall near it
        self.assertEqual(floor[0], board.FLOOR_FILL[0])
        self.assertLessEqual(abs(floor[1] - board.FLOOR_FILL[1]), 4)
        red = tuple(picture.get_at((12 * TILE + 30, 12 * TILE + 30)))[:3]       # inside the restricted room
        self.assertEqual(red[0], board.RED_FILL[0])
        shaded = tuple(picture.get_at((2 * TILE + 20, 6 * TILE + 1)))[:3]       # right under a wall: its shadow
        self.assertLess(sum(shaded), sum(floor))

    def test_generated_vaults_are_painted_like_the_jobs(self):
        """Walls of a generated vault (the Lab, the Daily Heist) change paint in the same 6 x 4 patches."""
        from heist.levels import generated_paint
        self.assertEqual(generated_paint(0, 5, 101), "frame")
        self.assertEqual(generated_paint(27, 15, 101), "frame")
        self.assertEqual({generated_paint(x, y, 8) for x in range(6, 12) for y in range(4, 8)}, {"pink"})   # (1 + 1 + 8) % 3 == 1
        self.assertEqual({generated_paint(x, y, 8) for x in range(12, 18) for y in range(4, 8)}, {"teal"})
        zip_seeds = {1: 641, 2: 200, 3: 571, 4: 451, 5: 31, 6: 9, 7: 524, 8: 590}       # the seeds behind the hand-built maps
        for level in LEVELS:
            for y, row in enumerate(level.paint):
                for x, letter in enumerate(row):
                    if letter in "tp#":
                        self.assertEqual(level.wall_paint(x, y), generated_paint(x, y, zip_seeds[level.number]), level.name)
        daily = daily_level()
        vault = daily.build_vault()
        for y in range(vault.height):
            for x in range(vault.width):
                if vault.grid[y][x] == "#":
                    self.assertEqual(daily.wall_paint(x, y), generated_paint(x, y, daily.seed), (x, y))

    def test_all_trophies_fit_on_the_screen(self):
        from gui.product.screens import TrophiesScreen
        from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
        self.app.show_trophies()
        screen = self.app.screen
        self.assertIsInstance(screen, TrophiesScreen)
        cards = screen.cards()
        self.assertEqual(len(cards), len(ACHIEVEMENTS))
        window = self.pygame.Rect(0, 0, WINDOW_WIDTH, WINDOW_HEIGHT)
        for index, (_trophy, card) in enumerate(cards):
            self.assertTrue(window.contains(card.inflate(0, 12)), index)       # with its drop shadow
            for _other, other in cards[index + 1:]:
                self.assertFalse(card.colliderect(other))
        self.frames(4)

    def test_credits_roll_in_one_column_above_the_runners(self):
        from gui.product.screens import CreditsScreen
        self.app.show_credits()
        screen = self.app.screen
        self.assertIsInstance(screen, CreditsScreen)
        self.assertEqual(len([line for line in screen.lines if line[1] != "body"]), len(writing.CREDITS))
        for _down, _kind, words in screen.lines:                # every line fits the column
            self.assertLessEqual(kit.font(17, "bubble").size(words)[0] if _kind == "body" else 0, screen.WIDTH)
        tallest = max(kit.picture(f"guard/walk{frame}", 124).get_height() for frame in range(3))
        self.assertLessEqual(screen.BOTTOM, screen.GROUND - tallest)        # the text ends above their heads
        self.frames(200)                                        # far enough for every line to pass

    def test_buttons_and_cards_have_smooth_edges(self):
        from gui import fx
        box = fx.smooth_box((120, 40), kit.CREAM, kit.INK, radius=12, width=3)
        self.assertEqual(box.get_size(), (120, 40))
        self.assertIs(box, fx.smooth_box((120, 40), kit.CREAM, kit.INK, radius=12, width=3))    # built once
        self.assertEqual(box.get_at((0, 0))[3], 0)                      # outside the corner: clear
        self.assertEqual(tuple(box.get_at((60, 20)))[:3], kit.CREAM)    # the middle: the fill
        self.assertEqual(tuple(box.get_at((60, 1))), kit.INK + (255,))  # the outline
        corner = [box.get_at((x, y))[3] for x in range(6) for y in range(6)]
        self.assertTrue(any(0 < alpha < 255 for alpha in corner))       # part-covered pixels on the curve
        plain = fx.smooth_box((120, 40), kit.CREAM, radius=12)          # no outline: no dark rim either
        rim = [tuple(plain.get_at((x, 2))) for x in range(120) if 0 < plain.get_at((x, 2))[3] < 255]
        self.assertTrue(rim and all(sum(pixel[:3]) > 600 for pixel in rim))
        self.app.show_home()
        self.frames(3)

    def test_backdrop_has_no_level_or_upright_line_through_the_middle(self):
        """Ray edges lying exactly level and upright looked like the sides of a box behind the credits."""
        from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
        burst = kit.sunburst(kit.TEAL)
        cx, cy = WINDOW_WIDTH // 2, WINDOW_HEIGHT // 2 - 40

        def step(a, b):         # a ray edge changes every colour by 22; the halftone dots change them by 5
            return sum(abs(one - other) for one, other in zip(tuple(burst.get_at(a))[:3], tuple(burst.get_at(b))[:3]))
        for x in (60, 200, 420, 860, 1080, 1220):
            self.assertLess(step((x, cy - 3), (x, cy + 3)), 30, x)
        for y in (30, 120, 220, 420, 560, 690):
            self.assertLess(step((cx - 3, y), (cx + 3, y)), 30, y)

    def test_backdrop_darkens_smoothly_with_no_frame(self):
        """The edge darkening was twelve nested rectangles: their edges showed as a box behind the credits."""
        from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
        burst = kit.sunburst(kit.PLUM, kit.PLUM)        # one flat colour: only the darkening and the dots remain
        for y in range(4, WINDOW_HEIGHT - 4):           # down a column: never more than a dot's worth at once
            a, b = burst.get_at((101, y)), burst.get_at((101, y + 1))
            self.assertLessEqual(sum(abs(a[c] - b[c]) for c in range(3)), 12, y)
        for x in range(4, WINDOW_WIDTH - 4):
            a, b = burst.get_at((x, 101)), burst.get_at((x + 1, 101))
            self.assertLessEqual(sum(abs(a[c] - b[c]) for c in range(3)), 12, x)
        middle, corner = burst.get_at((640, 320)), burst.get_at((3, 3))
        self.assertGreater(sum(middle[:3]), sum(corner[:3]))        # and it does still get darker

    def test_credits_headings_are_not_dark_bars(self):
        """An outline round narrow letters closes the gaps: the line became a bar, like a box round the text."""
        self.app.show_credits()
        heading = next(words for _down, kind, words in self.app.screen.lines if kind == "head")
        for words in (heading, "MUHAMMAD FAIQ"):
            box = kit.text(None, words, 32, kit.YELLOW, (0, 0), family="comic", shadow=kit.INK)
            image = kit._texts[(words, 32, kit.YELLOW, "comic", None, kit.INK, True)]
            covered = self.pygame.mask.from_surface(image).count() / float(box.width * box.height)
            self.assertLess(covered, 0.62, words)
        source = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                   "gui", "product", "screens.py"), encoding="utf-8").read()
        credits = source[source.index("class CreditsScreen"):]
        self.assertNotIn("outline=", credits)

    def test_job_eight_has_one_thief_on_the_board(self):
        """Nobody else robs the vault beside you: not in a normal run, not in the AI walkthrough."""
        level = LEVELS_BY_NUMBER[8]
        self.assertFalse(hasattr(level, "rival"))
        for words in (level.brief, level.teaches, level.tagline, " ".join(text for _when, text in level.tutorial)):
            self.assertNotIn("rival", words.lower())
            self.assertNotIn("ghost", words.lower())
        for coached in (False, True):
            self.app.play_job(8, coached=coached)
            screen = self.app.screen
            self.assertFalse(hasattr(screen, "rival"))
            self.key(self.pygame.K_RETURN)
            screen.game.grace = 10 ** 6
            self.frames(60)
            self.assertEqual(set(screen.board.walkers), {("guard", index) for index in range(4)})
            self.assertEqual(screen.coach is not None, coached)

    def test_uv_torch_in_a_job_writes_the_answer_on_the_lock(self):
        from gui.product.board import centre
        self.app.progress.gadgets = ["uv"]
        self.app.progress.kit = ["uv"]
        self.app.play_job(5)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        game = screen.game
        game.grace = 10 ** 6
        door = tuple(LEVELS_BY_NUMBER[5].pin["door"])
        screen.time = 5.0
        screen.draw(self.window)
        spot = (centre(door)[0], centre(door)[1] - 38)          # where the answer is written
        before = self.window.get_at(spot)
        self.key(self.pygame.K_1)
        self.assertTrue(game.code_revealed)
        self.assertEqual(game.uv_answers(), {door: LEVELS_BY_NUMBER[5].pin_code})
        screen.time = 5.0
        screen.draw(self.window)
        self.assertNotEqual(self.window.get_at(spot), before)
        game.vault.unlock_door(*door)                           # the lock is open: the answer goes away
        self.frames(3)
        self.assertEqual(game.uv_answers(), {})
        self.app.play_job(5)                                    # a new run: use it when there is nothing to read
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        screen.game.vault.unlock_door(*door)
        self.key(self.pygame.K_1)
        self.assertEqual(screen.game.charges["uv"], 1)
        self.assertIn("No lock left", screen.speech)

    def test_window_stays_sharp(self):
        from gui import window
        from gui.product.career import SWITCHES
        from gui.settings import DEFAULTS
        self.assertTrue(DEFAULTS["sharp_picture"])              # the 1920 x 1080 picture, unless switched off
        self.assertFalse(DEFAULTS["fill_screen"])               # the plain window: whole-number scaling
        saved = {name: os.environ.get(name) for name in ("SDL_RENDER_SCALE_QUALITY", "SDL_HINT_RENDER_SCALE_QUALITY")}
        try:
            window.choose_scaling(fill_screen=False)
            self.assertEqual(os.environ["SDL_RENDER_SCALE_QUALITY"], "nearest")
            self.assertNotIn("SDL_HINT_RENDER_SCALE_QUALITY", os.environ)
            window.choose_scaling(fill_screen=True)
            self.assertEqual(os.environ["SDL_RENDER_SCALE_QUALITY"], "linear")
            self.assertEqual(os.environ["SDL_HINT_RENDER_SCALE_QUALITY"], "1")
        finally:
            for name, value in saved.items():
                if value is None:
                    os.environ.pop(name, None)
                else:
                    os.environ[name] = value
        if not sys.platform.startswith("win"):
            self.assertFalse(window.stay_sharp_on_windows())    # nothing to do, and nothing breaks
        self.assertEqual((round(1280 * window.SHARP_SCALE), round(720 * window.SHARP_SCALE)), (1920, 1080))
        self.app.show_settings(self.app.screen)
        self.assertIn("sharp_picture", [key for _label, key in SWITCHES])
        self.frames(3)

    def test_vent_key_and_guards_screen(self):
        from gui.product.screens import GuardsScreen
        self.app.show_guards()
        self.assertIsInstance(self.app.screen, GuardsScreen)
        self.frames(6)
        self.app.show_home()
        self.assertIn("THE GUARDS", [button.label for button in self.app.screen.buttons])
        self.app.play_job(3)
        screen = self.app.screen
        self.key(self.pygame.K_RETURN)
        screen.game.grace = 10 ** 6
        one, other = LEVELS_BY_NUMBER[3].vents[0]
        screen.game.thief.x, screen.game.thief.y = one
        self.key(self.pygame.K_v)
        self.assertEqual(screen.game.thief.position, other)
        self.frames(6)

    def test_every_kind_of_guard_looks_different(self):
        from gui.product import kit
        from gui.product.board import guard_picture
        from heist.crew import GUARD_KINDS, GUARD_KINDS_BY_KEY

        def uniform_colour(image):
            """The average colour of the shirt area (the middle of the picture)."""
            width, height = image.get_size()
            return tuple(self.pygame.transform.average_color(
                image, (width // 4, height * 2 // 5, width // 2, height // 4)))[:3]

        plain = kit.picture("guard/walk0", 60)
        looks = {}
        for kind in GUARD_KINDS:
            image = guard_picture("guard/walk0", kind)
            looks[kind.key] = (uniform_colour(image), image.get_size())
        self.assertEqual(looks["regular"], (uniform_colour(plain), plain.get_size()))    # the original drawing
        colours = [look[0] for look in looks.values()]
        for index, one in enumerate(colours):
            for other in colours[index + 1:]:
                self.assertGreater(sum(abs(a - b) for a, b in zip(one, other)), 40)       # clearly not the same
        self.assertGreater(looks["heavy"][1][0], looks["regular"][1][0] * 1.5)           # really fat
        self.assertLess(looks["slim"][1][0], looks["regular"][1][0] * 0.85)              # thin (torch arm included)
        self.assertGreater(looks["slim"][1][1], looks["regular"][1][1] * 1.15)           # and tall
        self.assertLess(looks["nervous"][1][1], looks["regular"][1][1] * 0.85)           # small
        self.assertGreater(looks["veteran"][1][1], looks["regular"][1][1] * 1.1)         # tall

        def belly_to_head(kind):
            """Width at the belt against width at the cap: the heavy guard is fat, not just scaled up."""
            image = guard_picture("guard/walk0", GUARD_KINDS_BY_KEY[kind])
            mask = self.pygame.mask.from_surface(image)
            width, height = image.get_size()
            row = lambda y: sum(mask.get_at((x, y)) for x in range(width))
            return row(int(height * 0.62)) / float(max(1, row(int(height * 0.14))))

        self.assertGreater(belly_to_head("heavy"), belly_to_head("regular") * 1.3)
        self.assertLess(belly_to_head("slim"), belly_to_head("regular") * 0.8)
        for kind in GUARD_KINDS:                                                         # still a whole guard
            self.assertGreater(self.pygame.mask.from_surface(guard_picture("guard/walk0", kind)).count(), 600)

    # -- how the guards move and what they are seen doing -----------------------------
    def _watch_guards(self, level, ticks=150, warm=30, pictures=8):
        """
        Play 'ticks' of a job with nobody noticed and draw 'pictures' pictures a tick.
        Gives, for every guard, his kind, how often his drawing did not move between
        two pictures (new way, old tile-to-tile way) and how far he was ever drawn
        behind his real tile.
        """
        from gui.product.board import Board, BOARD_X, BOARD_Y, TILE
        game = HeistGame(level, LAIBAH)
        game.security.notice_range = 0
        board = Board(level, game.vault)
        guards = game.security.guards
        drawn = [[] for _guard in guards]
        jumped = [[] for _guard in guards]
        behind = [0.0 for _guard in guards]
        time = 0.0
        for tick in range(ticks):
            before = [guard.position for guard in guards]
            game.grace = 99
            game.step(ACTION_WAIT)
            for picture in range(pictures):
                alpha = picture / float(pictures)
                time += 0.125 / pictures
                board._people(game, alpha, time)
                for index, guard in enumerate(guards):
                    if tick < warm:
                        continue
                    drawn[index].append(board.spots[("guard", index)])
                    jumped[index].append((before[index][0] + (guard.x - before[index][0]) * alpha,
                                          before[index][1] + (guard.y - before[index][1]) * alpha))
                    real = (BOARD_X + guard.x * TILE + TILE // 2, BOARD_Y + guard.y * TILE + TILE - 3)
                    here = board.spots[("guard", index)]
                    behind[index] = max(behind[index], (abs(here[0] - real[0]) + abs(here[1] - real[1])) / float(TILE))

        def still(points):
            pairs = list(zip(points, points[1:]))
            return sum(1 for a, b in pairs if a == b) / float(len(pairs))
        return [(game.security.kind(index).key, still(drawn[index]), still(jumped[index]), behind[index])
                for index in range(len(guards))], game, board

    def test_guards_walk_at_an_even_pace_instead_of_stop_and_go(self):
        kinds = set()
        for number in (1, 3, 4, 5, 8):
            watched, _game, _board = self._watch_guards(LEVELS_BY_NUMBER[number])
            for kind, still, still_before, behind in watched:
                if kind == "sleepy":
                    continue                                    # he really does stop: he lies down
                kinds.add(kind)
                self.assertGreater(still_before, 0.5, (number, kind))   # tile to tile: standing over half the time
                self.assertLess(still, 0.03, (number, kind))            # now: always on the move
                self.assertLess(behind, 1.5, (number, kind))            # and never far from his real tile
        self.assertEqual(kinds, {"regular", "heavy", "slim", "nervous", "veteran"})

    def test_a_guard_is_drawn_on_his_real_tile_when_the_game_stops(self):
        from gui.product.board import Board, BOARD_X, BOARD_Y, TILE
        _watched, game, board = self._watch_guards(LEVELS_BY_NUMBER[4], ticks=40)
        time = 100.0
        for _picture in range(40):                              # paused: alpha stays at 1
            time += 1 / 60.0
            board._people(game, 1.0, time)
        for index, guard in enumerate(game.security.guards):
            self.assertEqual(board.spots[("guard", index)],
                             (BOARD_X + guard.x * TILE + TILE // 2, BOARD_Y + guard.y * TILE + TILE - 3))

    def test_the_walker_follows_the_tiles_and_does_not_walk_a_jump(self):
        from gui.product.board import Walker
        walker = Walker((2, 2))
        walker.follow((3, 2))
        self.assertAlmostEqual(walker.walk(0.25), 0.25)
        self.assertEqual(walker.spot(), (2.25, 2.0))
        self.assertTrue(walker.moving and walker.faces_right)
        walker.follow((4, 3), is_floor=lambda tile: tile != (4, 2))     # two steps in a tick, round a corner
        self.assertEqual(walker.path, [(2, 2), (3, 2), (3, 3), (4, 3)])
        self.assertAlmostEqual(walker.walk(10.0), 2.75)                 # it stops at the real tile
        self.assertEqual(walker.spot(), (4.0, 3.0))
        self.assertEqual(walker.walk(0.5), 0.0)                         # nowhere further to go
        self.assertFalse(walker.moving)
        walker.follow((20, 9))                                          # a vent: he is simply there
        self.assertEqual((walker.spot(), walker.remaining()), ((20.0, 9.0), 0.0))

    def test_the_sleepy_guard_lies_down_to_sleep_and_gets_up_again(self):
        from gui.product.board import draw_guard, GUARD_HEIGHT
        from heist.crew import GUARD_KINDS_BY_KEY
        sleepy = GUARD_KINDS_BY_KEY["sleepy"]
        canvas = self.pygame.Surface((300, 300), self.pygame.SRCALPHA)
        standing = draw_guard(canvas, (150, 200), sleepy, 1.0)
        asleep = draw_guard(canvas, (150, 200), sleepy, 1.0, lying=1.0)
        self.assertGreater(asleep.width, asleep.height * 1.1)           # flat on his back: longer than he is high
        self.assertLess(asleep.height, standing.height * 0.95)          # and lower than when he stands
        self.assertLessEqual(asleep.bottom, 200)

        level = LEVELS_BY_NUMBER[2]                                     # the job with the sleepy guard
        from gui.product.board import Board
        game = HeistGame(level, LAIBAH)
        game.security.notice_range = 0
        board = Board(level, game.vault)
        time, lying = 0.0, {}
        for _tick in range(100):
            game.grace = 99
            game.step(ACTION_WAIT)
            for picture in range(8):
                time += 0.125 / 8
                board._people(game, picture / 8.0, time)
            lying[game.security.clock] = (game.security.is_napping(0), board.lying[("guard", 0)])
        naps = [clock for clock, (napping, _down) in lying.items() if napping]
        self.assertEqual(len(naps), 32)
        self.assertTrue(all(down == 1.0 for clock, (_n, down) in lying.items() if naps[0] + 8 <= clock <= naps[-1]))
        self.assertTrue(all(down == 0.0 for clock, (_n, down) in lying.items()
                            if clock < naps[0] or clock > naps[-1] + 4))

    def test_the_nervous_guard_shivers_and_the_others_stand_firm(self):
        from gui.product.board import draw_guard
        from heist.crew import GUARD_KINDS_BY_KEY
        canvas = self.pygame.Surface((300, 300), self.pygame.SRCALPHA)

        def places(kind):
            return {draw_guard(canvas, (150, 200), GUARD_KINDS_BY_KEY[kind], frame / 60.0).x for frame in range(30)}
        self.assertGreater(len(places("nervous")), 1)                   # he trembles...
        self.assertLessEqual(max(places("nervous")) - min(places("nervous")), 2)       # ...by a pixel, not a rattle

        def card_places(chasing):                                       # on his card he is drawn 2.5 times bigger
            return {draw_guard(canvas, (150, 250), GUARD_KINDS_BY_KEY["nervous"], frame / 60.0, height=150,
                               chasing=chasing).x for frame in range(240)}
        self.assertLessEqual(max(card_places(False)) - min(card_places(False)), 2)     # and trembles no harder
        self.assertLessEqual(max(card_places(True)) - min(card_places(True)), 4)
        for kind in ("regular", "heavy", "slim", "veteran"):
            self.assertEqual(len(places(kind)), 1, kind)

    def test_every_guard_can_be_drawn_doing_everything(self):
        from gui.product.board import draw_guard
        from heist.crew import GUARD_KINDS
        canvas = self.pygame.Surface((400, 400), self.pygame.SRCALPHA)
        for kind in GUARD_KINDS:
            for flip in (False, True):
                for frame in range(24):
                    time, walked = frame / 12.0, frame * 0.11
                    for options in ({}, {"moving": True}, {"moving": True, "chasing": True}, {"stunned": True},
                                    {"lying": frame / 23.0}, {"drowsy": True}):
                        box = draw_guard(canvas, (200, 300), kind, time, walked, flip=flip, **options)
                        self.assertTrue(canvas.get_rect().contains(box), (kind.key, options))

    def test_text_cache_stays_bounded(self):
        from gui.product import kit
        for number in range(kit.TEXT_LIMIT + 200):
            kit.text(None, f"tick {number}", 12, kit.CREAM, (0, 0))
        self.assertLessEqual(len(kit._texts), kit.TEXT_LIMIT)

    def test_daily_heist_and_dark_job_draw(self):
        self.app.show_daily()
        self.key(self.pygame.K_RETURN)
        self.frames(10)
        self.app.play_job(7)
        self.key(self.pygame.K_RETURN)
        self.key(self.pygame.K_g)
        self.key(self.pygame.K_t)
        self.frames(10)


if __name__ == "__main__":
    unittest.main()


class SharpPictureTests(unittest.TestCase):
    """gui/hires.py: the same drawing code on a picture 1.5 times larger (1920 x 1080)."""

    @classmethod
    def setUpClass(cls):
        import pygame
        from gui import hires
        pygame.init()
        pygame.display.set_mode((1280, 720))
        cls.pygame, cls.hires = pygame, hires
        hires.set_scale(1.5)

    @classmethod
    def tearDownClass(cls):
        cls.hires.set_scale(1.0)                # everything after this is ordinary Pygame again

    def test_a_layer_is_measured_in_game_pixels_and_painted_larger(self):
        pygame, hires = self.pygame, self.hires
        layer = hires.Layer((1280, 720))
        self.assertEqual(layer.get_size(), (1280, 720))
        self.assertEqual(pygame.Surface.get_size(layer), (1920, 1080))
        self.assertEqual(layer.get_rect(center=(640, 360)).size, (1280, 720))
        layer.fill((0, 0, 0))
        layer.fill((10, 200, 30), (100, 100, 40, 40))
        pygame.draw.rect(layer, (200, 10, 30), (140, 100, 40, 40))
        real = pygame.Surface.get_at
        self.assertEqual(tuple(real(layer, (150, 150)))[:3], (10, 200, 30))     # game (100, 100) is real (150, 150)
        self.assertEqual(tuple(real(layer, (209, 209)))[:3], (10, 200, 30))     # 40 game pixels are 60 real ones
        self.assertEqual(tuple(real(layer, (210, 150)))[:3], (200, 10, 30))     # the next tile starts right there
        self.assertEqual(tuple(real(layer, (149, 149)))[:3], (0, 0, 0))
        self.assertEqual(tuple(layer.get_at((120, 120)))[:3], (10, 200, 30))    # get_at takes game pixels too
        part = layer.subsurface((100, 100, 80, 40))
        self.assertEqual((part.get_size(), pygame.Surface.get_size(part)), ((80, 40), (120, 60)))
        copy = layer.copy()
        self.assertEqual((copy.get_size(), pygame.Surface.get_size(copy)), ((1280, 720), (1920, 1080)))
        small = pygame.transform.smoothscale(layer, (640, 360))                # stays a Layer, stays sharp
        self.assertIsInstance(small, hires.Layer)
        self.assertEqual(pygame.Surface.get_size(small), (960, 540))

    def test_text_and_pictures_carry_a_sharp_version(self):
        pygame, hires = self.pygame, self.hires
        box = kit.text(None, "SHARP", 40, kit.CREAM, (0, 0), "topleft", family="comic")
        image = kit._texts[("SHARP", 40, kit.CREAM, "comic", None, None, True)]
        self.assertIsInstance(image, hires.Picture)
        self.assertEqual(image.get_size(), box.size)                    # the layout still sees game pixels
        self.assertAlmostEqual(image.hi.get_height() / float(image.get_height()), 1.5, delta=0.06)
        thief = kit.picture("crew/faiq_pose", 200)
        self.assertEqual((thief.get_height(), thief.hi.get_height()), (200, 300))
        flipped = pygame.transform.flip(thief, True, False)
        self.assertEqual(flipped.hi.get_size(), thief.hi.get_size())    # a change is made to both versions
        dark = kit.dimmed("crew/faiq_pose", 200)
        spot = (thief.hi.get_width() // 2, thief.hi.get_height() // 2)
        self.assertLess(sum(dark.hi.get_at(spot)[:3]), sum(thief.hi.get_at(spot)[:3]))
        layer = hires.Layer((400, 300), pygame.SRCALPHA)
        layer.blit(thief, (100, 50))
        inked = pygame.mask.from_surface(layer).get_bounding_rects()[0]  # in real pixels
        self.assertAlmostEqual(inked.height, 300, delta=4)              # the sharp version was painted, full size
        self.assertAlmostEqual(inked.top, 75, delta=3)
        plain = pygame.Surface((400, 300), pygame.SRCALPHA)
        plain.blit(thief, (100, 50))                                    # elsewhere: the ordinary one
        self.assertAlmostEqual(pygame.mask.from_surface(plain).get_bounding_rects()[0].height, 200, delta=3)

    def test_a_plain_surface_is_enlarged_into_the_right_place(self):
        pygame, hires = self.pygame, self.hires
        layer = hires.Layer((200, 100))
        layer.fill((0, 0, 0))
        patch = pygame.Surface((20, 10))
        patch.fill((250, 250, 0))
        self.assertEqual(layer.blit(patch, (40, 20)), pygame.Rect(40, 20, 20, 10))
        real = pygame.Surface.get_at
        self.assertEqual(tuple(real(layer, (60, 30)))[:3], (250, 250, 0))
        self.assertEqual(tuple(real(layer, (89, 44)))[:3], (250, 250, 0))
        self.assertEqual(tuple(real(layer, (90, 45)))[:3], (0, 0, 0))

    def test_the_mouse_is_translated_to_game_pixels(self):
        from gui.app import App
        from gui.product.board import centre
        from gui.settings import Settings
        pygame, hires = self.pygame, self.hires
        with tempfile.TemporaryDirectory() as folder:
            app = App(hires.Layer((1280, 720)), Settings(os.path.join(folder, "settings.json")))
            app.start_product(Progress(os.path.join(folder, "save.json")))
            app.play_job(1)
            app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="", mod=0))
            x, y = centre((5, 4))
            app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(int(x * 1.5), int(y * 1.5))))
            self.assertEqual(app.screen.path[-1], (5, 4))               # the click landed on the tile it was aimed at
            app.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(300, 150), rel=(0, 0), buttons=(0, 0, 0)))
            self.assertEqual(hires.pointer(), (200, 100))

    def test_every_screen_draws_on_the_large_picture(self):
        from environment.mission import MissionSetup
        from gui.app import App
        from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
        from gui.settings import Settings
        pygame, hires = self.pygame, self.hires
        with tempfile.TemporaryDirectory() as folder:
            window = hires.Layer((1280, 720))
            app = App(window, Settings(os.path.join(folder, "settings.json")))
            progress = Progress(os.path.join(folder, "save.json"))
            for level in LEVELS[:-1]:
                progress.record_clear(level.number, 2, 90)             # every job open, every gadget owned
            progress.kit = ["uv", "smoke", "decoy"]
            app.start_product(progress)

            def frames(count):
                for _frame in range(count):
                    app.update(1 / 30)
                    app.draw()

            def key(code):
                app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=code, unicode="", mod=0))

            for show in (app.show_home, app.show_crew, app.show_guards, app.show_jobs, app.show_kit, app.show_trophies,
                         app.show_credits, app.show_career, app.show_comic, app.show_main_menu,
                         lambda: app.show_settings(app.screen), lambda: app.show_how(app.screen),
                         lambda: app.show_compare(3)):
                show()
                frames(5)
            self.assertEqual(pygame.Surface.get_size(window), (1920, 1080))
            self.assertEqual(window.get_size(), (1280, 720))
            for number in (1, 4, 7, 8):                                 # plain, three guards, the dark one, the last one
                app.play_job(number)
                frames(2)                                               # the briefing card
                key(pygame.K_RETURN)
                app.screen.game.grace = 10 ** 6
                for code in (pygame.K_g, pygame.K_h, pygame.K_t, pygame.K_1, pygame.K_2, pygame.K_q, pygame.K_d):
                    key(code)
                frames(50)                                              # far enough for a power cut to start
                key(pygame.K_p)
                frames(2)                                               # the pause menu over the board
            app.play_job(5)
            key(pygame.K_RETURN)
            game = app.screen.game
            door = tuple(LEVELS_BY_NUMBER[5].pin["door"])
            game.thief.x, game.thief.y = door[0], door[1] + 1
            key(pygame.K_e)
            self.assertEqual(app.screen.phase, "pin")
            frames(3)                                                   # the keypad
            for mode in (MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE):   # the Lab
                app.start_mode(mode, MissionSetup(seed=101))
                frames(4)
                key(pygame.K_g)
                frames(4)


class WordsStayInPlaceTests(unittest.TestCase):
    """Words fit the room they are given, stay off the pictures, and a 1 never looks like a 7."""

    @classmethod
    def setUpClass(cls):
        import pygame
        pygame.init()
        cls.pygame = pygame
        cls.window = pygame.display.set_mode((1280, 720))

    def setUp(self):
        from gui.app import App
        from gui.settings import Settings
        self.folder = tempfile.TemporaryDirectory()
        self.app = App(self.window, Settings(os.path.join(self.folder.name, "settings.json")))
        self.app.start_product(Progress(os.path.join(self.folder.name, "save.json")))

    def tearDown(self):
        self.folder.cleanup()

    def written(self, draw):
        """Every line kit.text puts on the screen while draw() runs: [(words, where)]."""
        from unittest import mock
        lines, real = [], kit.text

        def text(surface, words, *rest, **named):
            box = real(surface, words, *rest, **named)
            if surface is not None:
                lines.append((str(words), box))
            return box
        with mock.patch.object(kit, "text", text):
            draw()
        return lines

    def end_job(self, number, thief, won):
        """Play job 'number' straight to its result card, with as much on the card as it can hold."""
        from heist import challenges
        progress = self.app.progress
        progress.reset(save=False)
        progress.thief = thief
        for earlier in range(1, number):
            progress.record_clear(earlier, 1, 500)
        self.app.play_job(number)
        self.app.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN, unicode="", mod=0))
        screen = self.app.screen
        screen.game.status = STATUS_WON if won else "exhausted"
        screen.game.thief.steps_taken = 11118
        screen.game.times_seen = 17
        progress.fails[number] = 5                       # so the "Stuck?" line is offered on a lost job
        screen._finish()
        screen.phase_time = 9.0
        from heist.progress import ACHIEVEMENT_NAMES
        longest = sorted(ACHIEVEMENT_NAMES, key=lambda key: -len("".join(ACHIEVEMENT_NAMES[key])))
        screen.new_trophies = longest[:2]
        screen.medals_now = [key for key, _name, _words in challenges.for_job(number)]
        screen.new_medals = list(screen.medals_now)
        screen.summary["assisted"] = True
        return screen

    def test_one_and_seven_are_told_apart(self):
        """In the heading font the 1 stands on a foot and the 7 has a bar through its middle."""
        def widths(digit):
            picture = kit.font(160, "comic").render(digit, True, (255, 255, 255))
            mask = self.pygame.mask.from_surface(picture)
            boxes = mask.get_bounding_rects()
            box = boxes[0].unionall(boxes[1:])

            def band(top, bottom):                      # how wide the ink is between two heights
                columns = {x for y in range(box.y + int(box.h * top), box.y + int(box.h * bottom))
                           for x in range(box.x, box.right) if mask.get_at((x, y))}
                return len(columns)
            return band(0.42, 0.62), band(0.88, 1.0)
        one_middle, one_foot = widths("1")
        seven_middle, seven_foot = widths("7")
        self.assertGreater(one_foot, one_middle * 1.4)          # a foot under the 1
        self.assertGreater(seven_middle, seven_foot * 1.3)      # a bar through the 7, no foot
        from gui import theme
        for family in ("comic", "display"):                     # both heading families use the redrawn font
            self.assertEqual(theme.FONT_FILES[family][0], "Bangers-ClearDigits.ttf")
            self.assertTrue(os.path.exists(os.path.join(theme.ASSET_DIR, "fonts", theme.FONT_FILES[family][0])))

    def test_a_fitted_line_stays_inside_its_room(self):
        short = kit.fitted(None, "Short", 20, kit.INK, (0, 0), width=300)
        self.assertEqual(short.height, kit.text(None, "Short", 20, kit.INK, (0, 0)).height)     # left alone
        words = "A hologram of you. Guards nearby go and arrest it, every single time."
        self.assertGreater(kit.text(None, words, 20, kit.INK, (0, 0)).width, 300)
        self.assertLessEqual(kit.fitted(None, words, 20, kit.INK, (0, 0), width=300, smallest=6).width, 300)
        outlined = kit.fitted(None, "OUT OF ENERGY", 84, kit.RED, (0, 0), width=300, family="comic",
                              outline=kit.INK, shadow=kit.INK, smallest=10)
        self.assertLessEqual(outlined.width, 300)
        wide = kit.fit_picture("props/id", 44, 30)                 # a wide picture is fitted by its width
        self.assertLessEqual(wide.get_width(), 44)
        self.assertLessEqual(wide.get_height(), 30)

    def test_result_card_keeps_words_and_figures_apart(self):
        """Won or lost, any job, any thief: every word is inside the card, in the words' column
        (or above the figure), above the buttons, and no two lines touch."""
        from gui.product import play
        card, stage, column = play.RESULT_CARD, play.RESULT_STAGE, play.RESULT_WORDS
        self.assertFalse(stage.colliderect(column))
        for thief in CREW:
            for level in LEVELS:
                for won in (True, False):
                    with self.subTest(job=level.number, thief=thief.key, won=won):
                        screen = self.end_job(level.number, thief.key, won)
                        lines = self.written(lambda: screen._draw_debrief(self.window))
                        buttons = [button.rect for button in screen.menu]
                        self.assertEqual({button.centerx for button in buttons}, {column.centerx})
                        loose = [(words, box) for words, box in lines if not any(b.contains(box) for b in buttons)]
                        self.assertGreater(len(loose), 6)
                        figure_top = stage.bottom - (400 if won else 280)
                        for words, box in loose:
                            self.assertTrue(card.contains(box), words)
                            if column.contains(box):
                                self.assertLessEqual(box.bottom, buttons[0].top, words)
                            else:                       # the thief's one-liner, above their figure
                                self.assertTrue(stage.contains(box), words)
                                self.assertLessEqual(box.bottom, figure_top, words)
                        for index, (words, box) in enumerate(loose):
                            for other_words, other in loose[index + 1:]:
                                self.assertFalse(box.inflate(-4, -6).colliderect(other.inflate(-4, -6)),
                                                 (words, other_words))
                        if won:                         # the figure itself stays on its side
                            pose = kit.fit_picture(f"crew/{thief.key}_pose", stage.width, 400)
                            self.assertLessEqual(pose.get_width(), stage.width)

    def test_timers_shouts_and_tech_notes_have_room(self):
        from gui.product.board import BOARD_X, BOARD_Y, BOARD_W
        progress = self.app.progress
        progress.gadgets = [gadget.key for gadget in GADGETS]
        progress.thief = "faiq"
        progress.kit = ["uv", "smoke", "jammer", "decoy"]
        for number in range(1, 5):
            progress.record_clear(number, 3, 70)
        self.app.play_job(5)
        self.app.handle_event(self.pygame.event.Event(self.pygame.KEYDOWN, key=self.pygame.K_RETURN, unicode="", mod=0))
        screen = self.app.screen
        game = screen.game
        for key in progress.kit:
            self.assertTrue(game.use_gadget(key))
        screen.show_risk = True
        board = self.pygame.Rect(BOARD_X, BOARD_Y, BOARD_W, 640)
        chips = self.written(lambda: screen._draw_chips(self.window))
        self.assertEqual(len(chips), 5)                         # cameras, smoke, decoy, UV answer, risk map
        for index, (words, box) in enumerate(chips):
            self.assertTrue(board.contains(box), words)
            for other_words, other in chips[index + 1:]:
                self.assertFalse(box.colliderect(other), (words, other_words))
        # Three shouts from the same tile in the same moment: each gets its own line.
        screen.board.effects.clear()
        for words in ("SPOTTED!", "CAMERAS OFFLINE", "OVER HERE!"):
            screen.board.say(words, (0, 0))
        shouts = self.written(lambda: screen.board._draw_effects(self.window))
        self.assertEqual(len(shouts), 3)
        for index, (words, box) in enumerate(shouts):
            self.assertGreaterEqual(box.left, BOARD_X - 4, words)        # tile (0, 0): pulled in from the side panel
            self.assertGreaterEqual(box.top, BOARD_Y + 36, words)        # and kept under the row of timers
            for other_words, other in shouts[index + 1:]:
                self.assertFalse(box.colliderect(other), (words, other_words))
        # The tech notes box grows with its longest line.
        screen.tech, screen.show_route = True, True
        for _frame in range(30):
            self.app.update(1 / 30)
        frames = []
        real = self.pygame.draw.rect

        def rect(surface, colour, area, width=0, *rest, **named):
            if width == 2:
                frames.append(self.pygame.Rect(area))
            return real(surface, colour, area, width, *rest, **named)
        from unittest import mock
        with mock.patch.object(self.pygame.draw, "rect", rect):
            notes = self.written(lambda: screen._draw_tech(self.window))
        self.assertEqual(len(frames), 1)
        self.assertGreater(len(notes), 3)
        for words, box in notes:
            self.assertTrue(frames[0].contains(box), words)
