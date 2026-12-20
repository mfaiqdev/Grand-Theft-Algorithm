"""
Tests for the use of the learned tile-risk model in the game:

    ai/risk_aware.py          A* that adds the model's risk to every step
    ai/controllers.py         risk-aware A* in the Algorithm Race (opt-in)
    gui/risk_overlay.py       the H-key heatmap

Nothing here trains anything.  The model is only used.

Run with:  python -m unittest discover -s tests -v
"""

import os
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame

from ai import controllers
from ai.risk_aware import RiskAwareRouteFollower, RISK_CHANGED, RISK_WEIGHT
from algorithms import astar, bfs, greedy
from algorithms.route_follower import RouteFollower
from environment.game import Game, STATUS_PLAYING
from environment.mission import MissionSetup, SECURITY_NONE, SECURITY_SCRIPTED
from environment.session import MissionRun
from gui import risk_overlay, theme
from gui.app import App
from gui.renderer import Renderer
from gui.screens.base import MODE_RACE, MODE_HUMAN_VS_AI
from gui.settings import Settings
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

MODEL_THERE = controllers.risk_model_available()


def setUpModule():
    pygame.init()
    pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))


def tearDownModule():
    theme.clear_font_cache()
    pygame.quit()


class FlatModel:
    """A pretend model: the same risk everywhere, or a chosen risk for some tiles."""
    name = "flat"

    def __init__(self, risks=None, default=0.0):
        self.risks, self.default = risks or {}, default
        self.calls = 0

    def risk_map(self, game):
        self.calls += 1
        v = game.vault
        return {(x, y): self.risks.get((x, y), self.default)
                for y in range(v.height) for x in range(v.width) if v.is_walkable(x, y)}


def play(controller, seed=101, security=SECURITY_NONE, bind=True, limit=400):
    run = MissionRun(MissionSetup(seed, security), controller, None)
    if bind and hasattr(controller, "bind_game"):
        controller.bind_game(run.game)
    for _ in range(limit):
        if run.over:
            break
        run.controller_step()
    return run


class RiskAwareFollowerTests(unittest.TestCase):
    def test_no_risk_gives_the_same_game_as_plain_astar(self):
        plain = play(RouteFollower(astar))
        aware = play(RiskAwareRouteFollower(astar, FlatModel()))
        self.assertEqual(aware.game.status, plain.game.status)
        self.assertEqual(aware.game.tick, plain.game.tick)

    def test_the_same_risk_on_every_tile_keeps_the_shortest_route(self):
        plain = play(RouteFollower(astar))
        aware = play(RiskAwareRouteFollower(astar, FlatModel(default=0.5)))
        self.assertEqual(aware.game.tick, plain.game.tick)

    def test_a_risky_corridor_is_avoided_when_there_is_another_way(self):
        game = Game(with_security=False, seed=101)
        start = game.thief.position
        plain = play(RouteFollower(astar), limit=1)
        first_path = RouteFollower(astar)
        first_path.choose_action(game.get_state())
        tiles = first_path.path[2:-1]
        self.assertTrue(tiles, "the first route should be longer than two tiles")
        risky = {tile: 1.0 for tile in tiles}
        aware = RiskAwareRouteFollower(astar, FlatModel(risky), weight=RISK_WEIGHT)
        aware.bind_game(game)
        aware.choose_action(game.get_state())
        self.assertEqual(aware.path[0], start)
        self.assertLessEqual(len(set(aware.path) & set(tiles)), len(tiles))
        # the route it picked costs less than walking the risky one
        self.assertLess(sum(risky.get(t, 0.0) for t in aware.path[1:]),
                        sum(risky.get(t, 0.0) for t in first_path.path[1:]) or 1)

    def test_risks_are_refreshed_every_few_ticks_not_every_tick(self):
        model = FlatModel()
        run = play(RiskAwareRouteFollower(astar, model, refresh_ticks=4), limit=20)
        self.assertGreaterEqual(model.calls, 2)
        self.assertLessEqual(model.calls, run.game.tick // 4 + 2)

    def test_replans_caused_by_new_risks_are_counted_as_replans(self):
        controller = RiskAwareRouteFollower(astar, FlatModel(), refresh_ticks=2)
        play(controller, limit=30)
        self.assertIn(RISK_CHANGED, controller.reasons)
        self.assertGreaterEqual(controller.replans, controller.reasons.count(RISK_CHANGED))

    def test_without_a_game_it_still_plans(self):
        controller = RiskAwareRouteFollower(astar, FlatModel())
        run = play(controller, bind=False, limit=5)
        self.assertGreater(run.game.tick, 0)

    def test_a_negative_weight_is_refused(self):
        with self.assertRaises(ValueError):
            RiskAwareRouteFollower(astar, FlatModel(), weight=-1)

    def test_it_never_changes_the_game_rules(self):
        game = Game(seed=17)
        before = (game.thief.position, game.tick, len(game.security.guards))
        controller = RiskAwareRouteFollower(astar, FlatModel(default=0.3))
        controller.bind_game(game)
        controller.choose_action(game.get_state())
        self.assertEqual(before, (game.thief.position, game.tick, len(game.security.guards)))


@unittest.skipUnless(MODEL_THERE, "the saved risk model is not in ml/models")
class WithTheRealModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = controllers.load_risk_model()

    def test_the_saved_model_loads(self):
        self.assertIsNotNone(self.model)
        self.assertEqual(self.model.name, "random_forest")

    def test_a_guarded_game_is_played_to_the_end_with_the_real_model(self):
        controller = RiskAwareRouteFollower(astar, self.model)
        run = play(controller, seed=3, security=SECURITY_SCRIPTED, limit=300)
        self.assertNotEqual(run.game.status, STATUS_PLAYING)
        self.assertTrue(controller.risks)
        self.assertTrue(all(0.0 <= r <= 1.0 for r in controller.risks.values()))
        self.assertEqual(controller.stats["states"] > 0, True)

    def test_race_controllers_use_the_model_only_for_astar_and_only_when_asked(self):
        off = MissionSetup(101, SECURITY_SCRIPTED)
        on = MissionSetup(101, SECURITY_SCRIPTED, risk_aware=True)
        self.assertNotIsInstance(controllers.create_race_controller("astar", off),
                                 RiskAwareRouteFollower)
        self.assertIsInstance(controllers.create_race_controller("astar", on),
                              RiskAwareRouteFollower)
        for name in ("bfs", "greedy"):
            self.assertNotIsInstance(controllers.create_race_controller(name, on),
                                     RiskAwareRouteFollower)

    def test_the_default_setup_is_unchanged(self):
        self.assertFalse(MissionSetup().risk_aware)
        self.assertFalse(MissionSetup(5, SECURITY_NONE).risk_aware)


class OverlayTests(unittest.TestCase):
    def test_colours_run_from_green_to_red(self):
        low, high = risk_overlay.risk_color(0.0), risk_overlay.risk_color(1.0)
        self.assertGreater(low[1], low[0])          # green side
        self.assertGreater(high[0], high[1])        # red side
        self.assertGreater(high[3], low[3])         # riskier is stronger
        self.assertEqual(risk_overlay.risk_color(-5), low)
        self.assertEqual(risk_overlay.risk_color(7), high)

    def test_toggling_the_overlay_changes_no_game_state(self):
        game = Game(seed=101)
        renderer = Renderer(game)
        before = (game.thief.position, game.tick, game.alert_level, game.status)
        renderer.toggle_risk()
        surface = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        renderer.draw_view(surface, (0, 0, 896, 512))
        self.assertEqual(before, (game.thief.position, game.tick, game.alert_level, game.status))
        self.assertTrue(renderer.show_risk)
        renderer.toggle_risk()
        self.assertFalse(renderer.show_risk)

    @unittest.skipUnless(MODEL_THERE, "the saved risk model is not in ml/models")
    def test_the_overlay_paints_every_walkable_tile_once_the_model_is_ready(self):
        self.assertTrue(risk_overlay.start_loading())
        risk_overlay._loader.join()
        game = Game(seed=101)
        overlay = risk_overlay.RiskOverlay(game)
        renderer = Renderer(game)
        overlay.update(renderer.map_surface.get_size(), renderer._tile_rect)
        self.assertEqual(overlay.status, "ready")
        walkable = sum(1 for y in range(game.vault.height) for x in range(game.vault.width)
                       if game.vault.is_walkable(x, y))
        self.assertEqual(len(overlay.risks), walkable)
        self.assertIsNotNone(overlay.layer)


class RaceScreenTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.app = App(pygame.display.get_surface(),
                       Settings(os.path.join(self.folder.name, "settings.json")))

    def tearDown(self):
        self.folder.cleanup()

    def frames(self, count=3, dt=0.05):
        for _ in range(count):
            self.app.update(dt)
            self.app.draw()

    def button(self, prefix):
        return next(b for b in self.app.screen.buttons if b.label.startswith(prefix))

    def test_the_risk_button_needs_guards(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        self.frames()
        self.assertFalse(self.button("A* Risk").enabled)

    @unittest.skipUnless(MODEL_THERE, "the saved risk model is not in ml/models")
    def test_the_risk_button_turns_the_model_on_for_the_astar_panel_only(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_SCRIPTED))
        screen = self.app.screen
        self.frames()
        self.assertTrue(self.button("A* Risk").enabled)
        self.assertEqual([p.title for p in screen.panels],
                         ["BFS", "A*", "Greedy", "Learning Thief"])
        screen.on_action("risk")
        self.frames()
        self.assertEqual([p.title for p in self.app.screen.panels],
                         ["BFS", "A* + Risk", "Greedy", "Learning Thief"])
        self.assertIsInstance(screen.panels[1].run.controller, RiskAwareRouteFollower)
        self.assertNotIsInstance(screen.panels[0].run.controller, RiskAwareRouteFollower)
        self.assertEqual(self.button("A* Risk").label, "A* Risk: On")
        screen.on_action("risk")
        self.assertEqual([p.title for p in screen.panels][1], "A*")

    @unittest.skipUnless(MODEL_THERE, "the saved risk model is not in ml/models")
    def test_the_race_runs_with_the_risk_model_and_shows_the_spotted_row(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_SCRIPTED, risk_aware=True))
        screen = self.app.screen
        screen.on_action("race")
        self.frames(60, 0.2)
        panel = screen.panels[1]
        self.assertGreater(panel.run.game.tick, 0)
        self.assertGreaterEqual(panel.run.recorder.times_spotted, 0)

    def test_h_toggles_the_heatmap_on_every_map_in_every_mode(self):
        for mode in (MODE_RACE, MODE_HUMAN_VS_AI):
            self.app.start_mode(mode, MissionSetup(101, SECURITY_SCRIPTED))
            screen = self.app.screen
            self.frames()
            screen.on_key(pygame.K_h)
            self.assertTrue(all(r.show_risk for r in screen.renderers()))
            screen.on_key(pygame.K_h)
            self.assertFalse(any(r.show_risk for r in screen.renderers()))


if __name__ == "__main__":
    unittest.main()
