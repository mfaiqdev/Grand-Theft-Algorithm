"""
Tests for the presentation layer added in the cinematic overhaul: settings,
sound, the story, the settings screen, the heist-report verdict, the race
standings, and the promise that drawing never changes the game.

Run with:  python -m unittest discover -s tests -v
"""

import json
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from environment.game import (
    Game, ACTION_RIGHT, ACTION_WAIT, EVENT_KEY_COLLECTED, EVENT_SPOTTED_BY_GUARD,
    EVENT_CAUGHT, STATUS_CAUGHT, STATUS_WON,
)
from environment.mission import MissionSetup, SECURITY_NONE
from gui import hud, iso, sprites, theme
from gui.app import App
from gui.audio import AudioManager, SFX_DIR, MUSIC_DIR, MUSIC_SETS, SOUND_GAPS, audio
from gui.renderer import Renderer
from gui.screens.algorithm_race import AlgorithmRaceScreen
from gui.screens.base import MODE_RACE, MODE_AI_VS_AI
from gui.screens.main_menu import MainMenuScreen
from gui.screens.results import verdict
from gui.screens.settings_screen import SettingsScreen
from gui.screens.setup import presence
from gui.screens.story import StoryScreen
from gui import comic
from gui.settings import Settings, DEFAULTS
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT


def setUpModule():
    pygame.init()
    pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))


def tearDownModule():
    theme.clear_font_cache()        # fonts must not be used after quit()
    pygame.quit()


def result(outcome, loot=0, steps=10):
    """A mission result with only the fields the verdict looks at."""
    return {"outcome": outcome, "loot_value": loot, "steps": steps}


class WithApp(unittest.TestCase):
    """An App whose settings live in a temporary file (never the player's own)."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "settings.json")
        self.window = pygame.display.get_surface()
        self.app = App(self.window, Settings(self.path))

    def tearDown(self):
        self.folder.cleanup()

    def frames(self, count=3, dt=0.05):
        for _ in range(count):
            self.app.update(dt)
            self.app.draw()

    def key(self, key, unicode=""):
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode))
        self.frames(1)

    def click(self, label):
        screen = self.app.screen
        buttons = list(screen.buttons) + list(getattr(screen, "extra_buttons", []))
        for button in buttons:
            if button.label == label:
                self.app.handle_event(pygame.event.Event(
                    pygame.MOUSEBUTTONDOWN, button=1, pos=button.rect.center))
                self.frames(1)
                return
        self.fail(f"no button '{label}': {[b.label for b in buttons]}")


# ---------------------------------------------------------------------------
class TestSettings(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.folder.name, "settings.json")

    def tearDown(self):
        self.folder.cleanup()

    def test_a_missing_file_gives_the_defaults(self):
        settings = Settings(self.path)
        self.assertEqual(settings.values, DEFAULTS)
        self.assertFalse(settings.get("story_seen"))      # so the story plays on first launch

    def test_changes_are_saved_and_read_back(self):
        settings = Settings(self.path)
        settings.set("music_volume", 0.25)
        settings.set("muted", True)
        again = Settings(self.path)
        self.assertEqual(again.get("music_volume"), 0.25)
        self.assertTrue(again.get("muted"))

    def test_volumes_stay_between_zero_and_one(self):
        settings = Settings(self.path)
        settings.set("master_volume", 7)
        self.assertEqual(settings.get("master_volume"), 1.0)
        settings.set("master_volume", -3)
        self.assertEqual(settings.get("master_volume"), 0.0)

    def test_a_damaged_file_is_ignored(self):
        with open(self.path, "w", encoding="utf-8") as file:
            file.write("{ this is not json")
        self.assertEqual(Settings(self.path).values, DEFAULTS)
        with open(self.path, "w", encoding="utf-8") as file:
            json.dump({"master_volume": "loud", "muted": 1, "unknown": 5}, file)
        settings = Settings(self.path)
        self.assertEqual(settings.get("master_volume"), DEFAULTS["master_volume"])
        self.assertIs(settings.get("muted"), True)

    def test_a_folder_that_cannot_be_written_does_not_crash(self):
        settings = Settings(os.path.join(self.folder.name, "no", "such", "folder", "s.json"))
        settings.set("muted", True)                        # must not raise
        self.assertTrue(settings.get("muted"))


# ---------------------------------------------------------------------------
class TestAudio(unittest.TestCase):
    def test_every_sound_the_game_asks_for_exists(self):
        files = {os.path.splitext(name)[0] for name in os.listdir(SFX_DIR)}
        wanted = set(hud.EVENT_SOUNDS.values()) | set(hud.ALERT_SOUNDS.values()) | set(SOUND_GAPS)
        wanted |= {"ui_hover", "ui_click", "ui_back", "ui_confirm", "ui_toggle", "whoosh", "notify",
                   "page_turn", "type_tick", "comic_hit", "mission_start", "door_relock",
                   "race_finish", "step_a", "step_b"}
        self.assertEqual(wanted - files, set())
        music = {os.path.splitext(name)[0] for name in os.listdir(MUSIC_DIR)}
        for loops in MUSIC_SETS.values():
            self.assertEqual(set(loops) - music, set())

    def test_sound_is_off_until_started(self):
        manager = AudioManager()
        self.assertFalse(manager.play("ui_click"))
        manager.set_music("heist")                         # none of these may raise
        manager.set_tension(2)
        manager.update(0.1)
        manager.step()
        self.assertFalse(manager.enabled)

    def test_the_shared_manager_is_silent_during_tests(self):
        self.assertFalse(audio.enabled)                    # only main.py switches it on

    def test_playing_with_a_sound_device(self):
        """Uses SDL's silent "dummy" sound card, so the test makes no noise."""
        folder = tempfile.TemporaryDirectory()
        settings = Settings(os.path.join(folder.name, "s.json"))
        manager = AudioManager()
        old_driver = os.environ.get("SDL_AUDIODRIVER")
        pygame.mixer.quit()
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        try:
            if not manager.start(settings):
                self.skipTest("no sound device, not even a dummy one")
            self.assertTrue(manager.play("ui_click"))
            self.assertFalse(manager.play("ui_click"))     # too soon: not stacked
            self.assertFalse(manager.play("no_such_sound"))   # a missing file is not an error
            settings.set("muted", True)
            manager.last_played.clear()
            self.assertFalse(manager.play("ui_click"))
            self.assertEqual(manager.music_volume(), 0.0)
            settings.set("muted", False)

            manager.set_music("heist")
            manager.set_tension(0)
            self.assertEqual(manager.targets[manager.bank], [1.0, 0.0, 0.0])
            manager.set_tension(2)                         # alarm: all three layers
            self.assertTrue(all(level > 0 for level in manager.targets[manager.bank]))
            for _ in range(200):
                manager.update(1 / 60)
            self.assertGreater(manager.volumes[manager.bank][2], 0.9)
            old = manager.bank
            manager.set_music("menu")                      # the old music fades out
            self.assertEqual(manager.targets[old], [0.0, 0.0, 0.0])
            for _ in range(300):
                manager.update(1 / 60)
            self.assertLess(max(manager.volumes[old]), 0.01)
        finally:
            manager.stop()
            pygame.mixer.quit()
            if old_driver is None:
                os.environ.pop("SDL_AUDIODRIVER", None)
            else:
                os.environ["SDL_AUDIODRIVER"] = old_driver
            folder.cleanup()

    def test_the_watcher_turns_game_changes_into_sounds(self):
        played = []
        real_play, real_step = audio.play, audio.step
        audio.play = lambda name, volume=1.0: played.append(name)
        audio.step = lambda volume=1.0: played.append("step")
        try:
            game = Game(with_security=False)
            watcher = hud.GameWatcher(game)
            watcher.after_step([EVENT_KEY_COLLECTED])
            self.assertEqual(played, ["key_pickup"])       # standing still: no footstep
            game.step(ACTION_RIGHT)
            watcher.after_step([])
            self.assertIn("step", played)
            game.alert_level = 2
            watcher.after_step([EVENT_SPOTTED_BY_GUARD])
            self.assertIn("spotted_guard", played)
            self.assertIn("alert_alarm", played)
            game.relocked_doors[(5, 5)] = 20               # as if security locked a door
            self.assertEqual(watcher.after_step([]), [(5, 5)])
            self.assertIn("door_relock", played)
            self.assertEqual(watcher.after_step([]), [])    # reported once
            quiet = hud.GameWatcher(game, footsteps=False, sounds={EVENT_CAUGHT: "fail"})
            played.clear()
            quiet.after_step([EVENT_CAUGHT])
            self.assertEqual(played, ["fail"])
        finally:
            audio.play, audio.step = real_play, real_step


# ---------------------------------------------------------------------------
class TestRendererOnlyLooks(unittest.TestCase):
    """Drawing, animating and reacting to events must never change the game."""

    def test_drawing_does_not_change_the_state(self):
        for seed in (None, 101, 202):
            game = Game(seed=seed)
            for _ in range(12):
                game.step(ACTION_WAIT)
            before = game.get_state()
            relocked = dict(game.relocked_doors)
            renderer = Renderer(game)
            surface = pygame.Surface((840, 480))
            renderer.show_debug_tiles = True
            renderer.path_tiles = [(1, 1), (2, 1), (2, 2)]
            renderer.explored_tiles = {(1, 1), (3, 3)}
            renderer.frontier_tiles = {(4, 4)}
            renderer.handle_events([EVENT_KEY_COLLECTED, EVENT_SPOTTED_BY_GUARD, EVENT_CAUGHT])
            renderer.announce("Security locked a door", (255, 0, 0), (3, 3))
            for _ in range(30):
                renderer.update(0.05)
                renderer.draw_view(surface, (0, 0, 840, 480))
                renderer.draw_view(surface, (0, 0, 392, 224), show_messages=False)
            self.assertEqual(game.get_state(), before)
            self.assertEqual(game.relocked_doors, relocked)

    def test_the_same_game_plays_the_same_with_or_without_a_renderer(self):
        actions = [ACTION_RIGHT, ACTION_WAIT, ACTION_RIGHT, ACTION_RIGHT, ACTION_WAIT] * 8
        plain, watched = Game(seed=101), Game(seed=101)
        renderer = Renderer(watched)
        surface = pygame.Surface((840, 480))
        for action in actions:
            plain.step(action)
            _state, _reward, _done, info = watched.step(action)
            renderer.handle_events(info["events"])
            renderer.update(0.12)
            renderer.draw_view(surface, (0, 0, 840, 480))
        self.assertEqual(plain.get_state(), watched.get_state())

    def test_a_restart_and_an_empty_facility_draw(self):
        game = Game(with_security=False, seed=5)
        renderer = Renderer(game)
        surface = pygame.Surface((420, 240))
        renderer.update(0.1)
        renderer.draw_view(surface, (0, 0, 420, 240))
        game.reset()
        renderer.set_game(game)
        renderer.draw_view(surface, (0, 0, 420, 240))
        self.assertEqual(renderer.visual_positions["thief"], [float(v) for v in game.thief.position])

    def test_light_stops_at_walls(self):
        """Rays are traced on the grid, so the picture agrees with the game's line of sight."""
        game = Game()
        renderer = Renderer(game)
        vault = game.vault
        x, y = vault.start
        origin = (x + 0.5, y + 0.5)
        for angle in (0.0, 1.57, 3.14, 4.71, 0.7, 2.4):
            end = renderer._trace_ray(origin, angle, 100)
            reached = (int(end[0]), int(end[1]))
            # the ray ends just inside the first tile that blocks sight
            self.assertTrue(vault.blocks_sight(*reached) or not vault.in_bounds(*reached),
                            (angle, reached))
            self.assertLess(abs(end[0] - origin[0]) + abs(end[1] - origin[1]), 60)
        short = renderer._trace_ray(origin, 0.3, 0.4)        # a short reach stops in open floor
        self.assertAlmostEqual(math.hypot(short[0] - origin[0], short[1] - origin[1]), 0.4)


# ---------------------------------------------------------------------------
class TestIsometricView(unittest.TestCase):
    """The isometric picture is only a way of looking at the same grid."""

    def test_projection_puts_the_grid_on_the_diagonals(self):
        ox, oy = iso.project(0, 0)
        self.assertEqual(iso.project(1, 0), (ox + iso.HALF_W, oy + iso.HALF_H))     # +x: down-right
        self.assertEqual(iso.project(0, 1), (ox - iso.HALF_W, oy + iso.HALF_H))     # +y: down-left
        self.assertEqual(iso.project(0, 0, 10), (ox, oy - 10))                      # height: straight up
        top, right, bottom, left = iso.diamond(3, 4)
        self.assertEqual((right[0] - left[0], bottom[1] - top[1]), (iso.TILE_W, iso.TILE_H))

    def test_the_whole_vault_fits_on_the_map_picture(self):
        for seed in (None, 101, 202, 303):
            vault = Game(seed=seed).vault
            for x, y in ((0, 0), (vault.width, 0), (vault.width, vault.height), (0, vault.height)):
                px, py = iso.project(x, y)
                self.assertTrue(0 <= px <= 1120 and 0 <= py <= 640, (seed, x, y, px, py))
            self.assertGreaterEqual(iso.project(0, 0, iso.HEIGHT_FAR)[1], 0)

    def test_nearer_things_are_drawn_later(self):
        self.assertLess(iso.depth_of(2, 2), iso.depth_of(3, 2))
        self.assertLess(iso.depth_of(2, 2), iso.depth_of(2, 3))
        renderer = Renderer(Game(seed=101))
        depths = [entry[0] for entry in renderer._scenery]
        self.assertEqual(depths, sorted(depths))             # walls are kept back to front

    def test_every_wall_tile_is_scenery_and_nothing_else_is(self):
        for seed in (None, 101, 202, 303, 404):
            game = Game(seed=seed)
            renderer = Renderer(game)
            vault = game.vault
            walls = {(x, y) for y in range(vault.height) for x in range(vault.width)
                     if vault.is_wall(x, y)}
            self.assertEqual(set(renderer._kinds), walls)    # the picture has exactly the game's walls
            self.assertEqual(len(renderer._scenery), len(walls))
            for (x, y), kind in renderer._kinds.items():
                if kind == "prop":                           # furniture is never on the outer wall
                    self.assertTrue(0 < x < vault.width - 1 and 0 < y < vault.height - 1)

    def test_walls_between_doors_stay_walls(self):
        """A stretch of wall with a doorway at each end is part of the building, not furniture."""
        renderer = Renderer(Game())
        self.assertNotIn("prop", renderer._kinds.values())   # the demo vault has no loose blocks

    def test_each_seed_has_a_style_and_the_demo_is_steel(self):
        self.assertEqual(Renderer(Game()).theme_name, "MERIDIAN STEEL")
        names = {Renderer(Game(seed=seed)).theme_name for seed in (100, 101, 102, 103)}
        self.assertEqual(len(names), len(iso.THEMES))
        self.assertEqual(Renderer(Game(seed=101)).theme_name, Renderer(Game(seed=101)).theme_name)

    def test_the_tile_centre_is_where_marks_are_put(self):
        renderer = Renderer(Game())
        self.assertEqual(renderer._pixel_center(4, 7), iso.tile_center(4, 7))
        cx, cy = renderer._pixel_center(4, 7)
        self.assertTrue(renderer._tile_rect(4, 7).collidepoint(cx, cy))

    def test_characters_face_the_way_they_walk(self):
        self.assertEqual(sprites.iso_direction((1, 0)), (True, False))      # down-right: front
        self.assertEqual(sprites.iso_direction((0, 1)), (True, True))       # down-left: front, mirrored
        self.assertEqual(sprites.iso_direction((-1, 0)), (False, True))     # up-left: back, mirrored
        self.assertEqual(sprites.iso_direction((0, -1)), (False, False))    # up-right: back
        for facing in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            for frame in range(4):
                self.assertEqual(sprites.thief_iso(facing, frame, True).get_size(), sprites.ISO_SIZE)
                self.assertEqual(sprites.guard_iso(facing, frame, True).get_size(), sprites.ISO_SIZE)

    def test_a_guard_behind_a_wall_is_drawn_before_it(self):
        game = Game(seed=101)
        renderer = Renderer(game)
        renderer.update(0.01)
        renderer._draw_map()
        queue = sorted(renderer._scenery + renderer._queue)
        vx, vy = renderer.visual_positions["thief"]
        thief_at = [i for i, entry in enumerate(queue) if entry[4] is None
                    and abs(entry[0] - (vx + vy + 1.02)) < 1e-6]
        self.assertTrue(thief_at)
        for entry in queue[:thief_at[0]]:                    # everything before is not nearer
            self.assertLessEqual(entry[0], vx + vy + 1.02)


# ---------------------------------------------------------------------------
class TestStory(WithApp):
    def test_the_title_screen_is_first_and_the_story_can_be_opened(self):
        self.assertIsInstance(self.app.screen, MainMenuScreen)
        self.click("Story")
        self.assertIsInstance(self.app.screen, StoryScreen)

    def test_continue_previous_and_the_last_page(self):
        self.app.show_story()
        story = self.app.screen
        self.assertEqual([b.label for b in story.buttons], ["Previous", "Skip", "Continue"])
        self.assertFalse(story.buttons[0].enabled)          # nothing before the first page
        self.frames(3)
        self.key(pygame.K_RIGHT)                            # first press: finish the text
        self.assertEqual(story.index, 0)
        self.assertTrue(story.text_finished())
        self.key(pygame.K_RIGHT)                            # second press: turn the page
        self.assertEqual(story.index, 1)
        self.key(pygame.K_LEFT)
        self.assertEqual(story.index, 0)
        for _ in range(len(comic.PANELS) - 1):
            story.advance()
            story.advance()
        self.assertTrue(story.last_page)
        self.assertEqual([b.label for b in story.buttons],
                         ["Previous", "Replay Story", "Begin the Heist"])
        self.frames(20)
        self.click("Replay Story")
        self.assertEqual(story.index, 0)

    def test_every_page_paints_and_animates(self):
        self.app.show_story()
        story = self.app.screen
        for index in range(len(comic.PANELS)):
            self.assertEqual(story.index, index)
            self.assertGreaterEqual(len(comic.layers_of(index)), 2)     # real artwork, not the fallback
            self.frames(30, 0.1)                           # page turn, typing, animation
            story.advance()
            self.frames(2)
            if not story.last_page:
                story.advance()
        self.assertTrue(story.last_page)

    def test_skip_leaves_at_once_and_is_remembered(self):
        self.assertFalse(self.app.settings.get("story_seen"))
        self.app.show_story()
        self.key(pygame.K_ESCAPE)
        self.assertIsInstance(self.app.screen, MainMenuScreen)
        self.assertTrue(Settings(self.path).get("story_seen"))

    def test_finishing_the_story_goes_to_the_title_screen(self):
        self.app.show_story()
        story = self.app.screen
        for _ in range(len(comic.PANELS) * 2):
            story.advance()
        self.assertIsInstance(self.app.screen, MainMenuScreen)
        self.assertTrue(self.app.settings.get("story_seen"))

    def test_a_click_on_the_picture_continues(self):
        self.app.show_story()
        story = self.app.screen
        for _ in range(2):
            self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                     pos=(640, 300)))
        self.assertEqual(story.index, 1)

    def test_the_plan_page_uses_the_real_vault_and_a_real_route(self):
        from environment.vault import Vault
        route, stops = comic._plan_route(Vault())
        vault = Vault()
        self.assertEqual(route[0], vault.start)
        self.assertEqual(route[-1], vault.exit_pos)
        self.assertEqual(len(stops), 4)                     # key, door, loot, exit
        for a, b in zip(route, route[1:]):                  # one tile at a time, never through a wall
            self.assertEqual(abs(a[0] - b[0]) + abs(a[1] - b[1]), 1)
            self.assertFalse(vault.is_wall(*b))


# ---------------------------------------------------------------------------
class TestSettingsScreen(WithApp):
    def open(self):
        self.click("Settings")
        self.assertIsInstance(self.app.screen, SettingsScreen)
        return self.app.screen

    def test_arrow_keys_change_a_volume_and_it_is_saved(self):
        self.open()
        before = self.app.settings.get("master_volume")
        self.key(pygame.K_LEFT)
        self.key(pygame.K_LEFT)
        self.assertAlmostEqual(self.app.settings.get("master_volume"), before - 0.10)
        self.assertAlmostEqual(Settings(self.path).get("master_volume"), before - 0.10)
        for _ in range(40):
            self.key(pygame.K_RIGHT)
        self.assertEqual(self.app.settings.get("master_volume"), 1.0)

    def test_dragging_a_slider(self):
        screen = self.open()
        slider = screen.sliders[1]                           # music
        track = slider.track()
        self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                 pos=(track.x, track.centery)))
        self.assertEqual(self.app.settings.get("music_volume"), 0.0)
        self.app.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=(track.right, track.centery),
                                                 rel=(1, 0), buttons=(1, 0, 0)))
        self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONUP, button=1,
                                                 pos=(track.right, track.centery)))
        self.assertEqual(self.app.settings.get("music_volume"), 1.0)
        self.assertFalse(slider.dragging)

    def test_switches_and_the_mute_key(self):
        screen = self.open()
        self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                 pos=screen.toggle_rects[0].center))
        self.assertTrue(self.app.settings.get("muted"))
        self.key(pygame.K_m)                                 # M works on every screen
        self.assertFalse(self.app.settings.get("muted"))
        from gui import fx
        self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                 pos=screen.toggle_rects[1].center))
        self.assertFalse(self.app.settings.get("screen_shake"))
        self.assertFalse(fx.Shake.enabled)
        self.app.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                                 pos=screen.toggle_rects[1].center))
        self.assertTrue(fx.Shake.enabled)

    def test_back_returns_to_where_it_was_opened(self):
        self.open()
        self.click("Back")
        self.assertIsInstance(self.app.screen, MainMenuScreen)
        self.app.start_mode(MODE_AI_VS_AI, MissionSetup(101))
        mission = self.app.screen
        self.key(pygame.K_p)
        self.assertIn("Settings", [b.label for b in mission.popup.buttons])
        mission.on_action("settings")
        self.frames(2)
        self.key(pygame.K_ESCAPE)
        self.assertIs(self.app.screen, mission)
        self.assertTrue(mission.paused)                      # still paused, as it was left

    def test_replay_story_from_the_settings(self):
        self.open()
        self.click("Replay Story")
        self.assertIsInstance(self.app.screen, StoryScreen)


# ---------------------------------------------------------------------------
class TestScreenChanges(WithApp):
    def test_the_new_screen_is_current_at_once_and_the_wipe_ends(self):
        self.frames(2)
        self.app.show_help(self.app.screen)
        self.assertLess(self.app.wipe, 1.0)                  # only a picture of the old screen
        self.assertIsNotNone(self.app.old_picture)
        self.frames(20)
        self.assertEqual(self.app.wipe, 1.0)
        self.assertIsNone(self.app.old_picture)

    def test_each_kind_of_screen_asks_for_its_music(self):
        self.assertEqual(self.app.screen.music, "menu")
        self.app.show_story()
        self.assertEqual(self.app.screen.music, "story")
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        mission = self.app.screen
        self.assertEqual(mission.music, "heist")
        self.app.show_help(mission)
        self.assertEqual(self.app.screen.music, "heist")     # help keeps the music of its caller

    def test_the_live_feed_plays_a_real_game(self):
        menu = self.app.screen
        self.frames(40, 0.1)
        feed = menu.feed
        self.assertIsNotNone(feed.renderer)
        if feed.live:                                        # the trained models are present
            self.assertGreater(feed.run.game.tick, 0)
            self.assertIsNotNone(feed.run.controller)
            self.assertIsNotNone(feed.run.security_controller)


# ---------------------------------------------------------------------------
class TestVerdict(unittest.TestCase):
    def test_whoever_escaped_wins(self):
        self.assertEqual(verdict(result("won"), result("caught"))[3], "human")
        self.assertEqual(verdict(result("exhausted"), result("won"))[3], "ai")

    def test_nobody_escaped(self):
        headline, _text, _color, winner = verdict(result("caught"), result("timeout"))
        self.assertEqual((headline, winner), ("NO ESCAPE", None))

    def test_both_escaped_then_loot_then_steps(self):
        self.assertEqual(verdict(result("won", 300), result("won", 100))[3], "human")
        self.assertEqual(verdict(result("won", 100, 5), result("won", 300, 90))[3], "ai")
        self.assertEqual(verdict(result("won", 100, 40), result("won", 100, 60))[3], "human")
        self.assertEqual(verdict(result("won", 100, 40), result("won", 100, 40))[0], "DRAW")

    def test_a_missing_result_is_never_guessed(self):
        headline, _text, _color, winner = verdict(result("won"), None)
        self.assertEqual((headline, winner), ("REPORT INCOMPLETE", None))


class TestRaceStandings(WithApp):
    def test_places_come_from_the_real_games(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        race = self.app.screen
        self.assertIsInstance(race, AlgorithmRaceScreen)
        self.assertEqual(race.places(), {})                  # nothing has started: no badges
        self.assertIn("Four independent runs", race.race_summary())
        first, second, third, fourth = race.panels
        for panel in race.panels:
            panel.run.game.tick = 5
        first.run.game.status = STATUS_WON
        first.run.game.tick = 60
        second.run.game.status = STATUS_WON
        second.run.game.tick = 70
        fourth.run.game.status = STATUS_CAUGHT
        places = race.places()
        self.assertEqual([places[p] for p in race.panels], [1, 2, 3, 4])
        second.run.game.tick = 60                            # a tie shares the place
        places = race.places()
        self.assertEqual((places[first], places[second], places[third]), (1, 1, 3))
        self.frames(2)                                       # badges, bands and "OUT" all draw

    def test_the_summary_names_the_fastest(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        race = self.app.screen
        for index, panel in enumerate(race.panels):
            panel.run.game.status = STATUS_WON
            panel.run.game.tick = 64 if index < 2 else 70
        self.assertIn("BFS, A*", race.race_summary())
        self.assertIn("64 ticks", race.race_summary())
        for panel in race.panels:
            panel.run.game.status = STATUS_CAUGHT
        self.assertIn("no racer escaped", race.race_summary())


class TestBriefing(unittest.TestCase):
    def test_security_presence_follows_the_counts(self):
        self.assertEqual(presence(0, 0)[0], "NONE")
        self.assertEqual(presence(1, 2)[0], "LIGHT")
        self.assertEqual(presence(2, 4)[0], "GUARDED")
        self.assertEqual(presence(4, 4)[0], "HEAVY")


class TestFonts(unittest.TestCase):
    def test_a_missing_font_falls_back_instead_of_crashing(self):
        font = theme._load_font(16, False, "no-such-family")
        self.assertGreater(font.size("Grand Theft Algorithm")[0], 0)
        broken = dict(theme.FONT_FILES)
        theme.FONT_FILES["ui"] = ("missing.ttf", "missing.ttf")
        try:
            self.assertGreater(theme._load_font(16, True, "ui").size("ok")[0], 0)
        finally:
            theme.FONT_FILES.update(broken)

    def test_long_text_is_cut_and_wrapped(self):
        font = theme.get_font(14)
        cut = theme.fit_text("a very long line of text that cannot fit", font, 80)
        self.assertTrue(cut.endswith(".."))
        self.assertLessEqual(font.size(cut)[0], 80)
        lines = theme.wrap_text("one two three four five six seven", font, 90)
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(font.size(line)[0] <= 90 for line in lines))


if __name__ == "__main__":
    unittest.main()
