"""
Headless GUI tests: every screen is drawn and every button is clicked, using
Pygame's "dummy" video driver (no window appears).
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame

from environment.game import ACTION_WAIT, STATUS_CAUGHT, STATUS_WON
from environment.mission import MissionSetup, SECURITY_SCRIPTED, SECURITY_LEARNING, SECURITY_NONE
from gui.app import App
from gui.screens.ai_vs_ai import AIvsAIScreen
from gui.screens.algorithm_race import AlgorithmRaceScreen
from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
from gui.screens.help import HelpScreen
from gui.screens.human_vs_ai import HumanVsAIScreen, PHASE_AI, PHASE_HUMAN
from gui.screens.main_menu import MainMenuScreen
from gui.screens.results import ResultsScreen, comparison_rows
from gui.screens.setup import SetupScreen
from gui import theme
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

MODES = {MODE_HUMAN_VS_AI: HumanVsAIScreen, MODE_AI_VS_AI: AIvsAIScreen,
         MODE_RACE: AlgorithmRaceScreen}


class OnlyForTests:
    """A stand-in controller used to check the plug-in points (tests only)."""

    def choose_action(self, state):
        return ACTION_WAIT


def setUpModule():
    pygame.init()
    pygame.display.set_mode((WINDOW_WIDTH, WINDOW_HEIGHT))


def tearDownModule():
    theme.clear_font_cache()        # fonts must not be used after quit()
    pygame.quit()


class GuiTest(unittest.TestCase):
    def setUp(self):
        self.window = pygame.display.get_surface()
        self.app = App(self.window)

    # -- helpers -----------------------------------------------------------
    def frames(self, count=3, dt=0.05):
        for _ in range(count):
            self.app.update(dt)
            self.app.draw()

    def click(self, label):
        """Click the button with this label on the current screen or pop-up."""
        screen = self.app.screen
        popup = getattr(screen, "popup", None)
        buttons = popup.buttons if popup is not None else screen.buttons
        for button in buttons:
            if button.label == label:
                self.app.handle_event(pygame.event.Event(
                    pygame.MOUSEBUTTONDOWN, button=1, pos=button.rect.center))
                self.frames(1)
                return
        self.fail(f"no button '{label}' on {type(screen).__name__}: "
                  f"{[b.label for b in buttons]}")

    def key(self, key, unicode=""):
        self.app.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, unicode=unicode))
        self.frames(1)

    def screen_is(self, kind):
        self.assertIsInstance(self.app.screen, kind)


class TestMenus(GuiTest):
    def test_main_menu_has_all_entries(self):
        self.frames()
        self.assertEqual([b.label for b in self.app.screen.buttons],
                         ["Human vs AI", "AI vs AI", "Algorithm Race", "How to Play", "Quit"])

    def test_every_mode_goes_setup_then_start_and_back(self):
        for mode, label in ((MODE_HUMAN_VS_AI, "Human vs AI"), (MODE_AI_VS_AI, "AI vs AI"),
                            (MODE_RACE, "Algorithm Race")):
            self.click(label)
            self.screen_is(SetupScreen)
            self.click("Back")
            self.screen_is(MainMenuScreen)
            self.click(label)
            self.click("Start")
            self.screen_is(MODES[mode])
            self.click("Main Menu")
            self.screen_is(MainMenuScreen)

    def test_help_and_back_and_quit(self):
        self.click("How to Play")
        self.screen_is(HelpScreen)
        self.click("Back")
        self.screen_is(MainMenuScreen)
        self.click("Quit")
        self.assertFalse(self.app.running)

    def test_keyboard_navigation(self):
        self.key(pygame.K_DOWN)
        self.key(pygame.K_RETURN)
        self.screen_is(SetupScreen)
        self.assertEqual(self.app.screen.mode, MODE_AI_VS_AI)
        self.key(pygame.K_ESCAPE)
        self.screen_is(MainMenuScreen)


class TestSetupScreen(GuiTest):
    def test_choosing_a_seed(self):
        self.click("Human vs AI")
        self.assertIsNone(self.app.screen.current_setup().seed)
        for digit in "202":
            self.key(getattr(pygame, "K_" + digit), digit)
        self.assertEqual(self.app.screen.current_setup().seed, 202)
        self.click("+")
        self.assertEqual(self.app.screen.current_setup().seed, 203)
        self.click("-")
        self.key(pygame.K_BACKSPACE)
        self.assertEqual(self.app.screen.current_setup().seed, 20)
        self.click("Start")
        self.assertEqual(self.app.screen.run.game.vault.seed, 20)

    def test_demo_random_and_learning_security_choice(self):
        self.click("Human vs AI")
        self.click("Random")
        self.assertIsNotNone(self.app.screen.current_setup().seed)
        self.click("Demo vault")
        self.assertIsNone(self.app.screen.current_setup().seed)
        learning = [b for b in self.app.screen.buttons if b.action == "learning"][0]
        self.assertTrue(learning.enabled)         # the trained Security AI is saved
        self.click("Seeded vault")
        self.assertIsNotNone(self.app.screen.current_setup().seed)


class TestSecurityChoicePerMode(GuiTest):
    def open_setup(self, label):
        self.app.show_main_menu()
        self.click(label)
        return self.app.screen

    def labels(self):
        return [button.label for button in self.app.screen.buttons]

    def test_ai_vs_ai_offers_no_security_choice(self):
        screen = self.open_setup("AI vs AI")
        self.assertFalse([label for label in self.labels() if "ecurity" in label])
        self.assertEqual(screen.current_setup().security, SECURITY_LEARNING)
        self.app.draw()
        self.click("Start")
        self.app.draw()
        self.click("Setup")                       # coming back keeps it that way
        self.assertNotIn("Scripted security", self.labels())

    def test_human_vs_ai_keeps_the_scripted_choice(self):
        screen = self.open_setup("Human vs AI")
        self.assertIn("Scripted security", self.labels())
        self.assertNotIn("No security  (pure race)", self.labels())
        self.assertEqual(screen.current_setup().security, SECURITY_SCRIPTED)

    def test_the_race_starts_as_a_pure_race_and_can_add_guards(self):
        screen = self.open_setup("Algorithm Race")
        self.assertEqual(screen.current_setup().security, SECURITY_NONE)
        self.click("Scripted security")
        self.assertEqual(screen.current_setup().security, SECURITY_SCRIPTED)
        self.click("No security  (pure race)")
        self.assertEqual(screen.current_setup().security, SECURITY_NONE)

    def test_a_pure_race_has_no_guards_or_cameras_in_any_panel(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        for panel in self.app.screen.panels:
            self.assertEqual(panel.run.game.security.guards, [])
            self.assertEqual(panel.run.game.security.cameras, [])
            self.assertIsNone(panel.run.security_controller)

    def test_the_race_with_scripted_security_still_has_guards(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_SCRIPTED))
        self.assertTrue(self.app.screen.panels[0].run.game.security.guards)

    def test_all_four_racers_finish_a_pure_race(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_NONE))
        screen = self.app.screen
        self.click("Start Race")
        self.frames(1500, 0.2)
        self.assertEqual([panel.run.game.status for panel in screen.panels],
                         ["won"] * 4)

    def test_learning_security_can_be_chosen_in_the_other_modes(self):
        for mode in ("Human vs AI", "Algorithm Race"):
            screen = self.open_setup(mode)
            self.click("Learning security")
            self.assertEqual(screen.current_setup().security, SECURITY_LEARNING)
            self.click("Scripted security")
            self.assertEqual(screen.current_setup().security, SECURITY_SCRIPTED)

    def test_learning_security_is_unavailable_without_a_saved_model(self):
        with mock.patch("gui.screens.setup.create_security_controller", return_value=None):
            screen = self.open_setup("Human vs AI")
            learning = [b for b in screen.buttons if b.action == "learning"][0]
            self.assertFalse(learning.enabled)
            self.assertIn("not yet available", learning.label)

    def test_chosen_learning_security_plays_in_both_human_vs_ai_turns(self):
        self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup(101, SECURITY_LEARNING))
        screen = self.app.screen
        self.assertIsNotNone(screen.run.security_controller)        # the human's turn
        screen.start_ai_turn()
        self.assertIsNotNone(screen.run.security_controller)        # the AI's turn: same security

    def test_scripted_choice_leaves_the_guards_on_their_own_rules(self):
        self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup(101, SECURITY_SCRIPTED))
        self.assertIsNone(self.app.screen.run.security_controller)

    def test_every_racer_faces_the_same_learning_security(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101, SECURITY_LEARNING))
        for panel in self.app.screen.panels:
            self.assertIsNotNone(panel.run.security_controller)

    def test_ai_vs_ai_header_names_the_missing_side(self):
        self.open_setup("AI vs AI")
        with mock.patch("gui.screens.ai_vs_ai.create_ai_vs_ai_thief", return_value=None):
            self.click("Start")           # the learning thief is not loaded
        screen = self.app.screen
        self.assertIn("Awaiting AI Integration", screen.matchup_text())
        screen.run.controller = OnlyForTests()
        screen.security_controller = None         # the trained Security AI is not loaded
        self.assertIn("built-in rules", screen.matchup_text())

    def test_ai_vs_ai_header_is_plain_when_both_sides_are_connected(self):
        self.open_setup("AI vs AI")
        self.click("Start")
        screen = self.app.screen
        screen.run.controller = OnlyForTests()
        self.assertIsNotNone(screen.security_controller)   # the saved Security AI
        self.assertNotIn("built-in rules", screen.matchup_text())

    def test_only_the_human_mode_talks_to_a_player_when_paused(self):
        for mode, expected in (("Human vs AI", "The facility waits for you."),
                               ("AI vs AI", "Simulation paused."),
                               ("Algorithm Race", "Simulation paused.")):
            self.open_setup(mode)
            self.click("Start")
            self.assertEqual(self.app.screen.pause_message, expected)


class TestCommonModeControls(GuiTest):
    def test_pause_resume_restart_setup_menu_help(self):
        for mode, kind in MODES.items():
            self.app.start_mode(mode, MissionSetup(101))
            self.click("Pause")
            self.assertTrue(self.app.screen.paused)
            self.click("Resume")
            self.assertIsNone(self.app.screen.popup)
            self.key(pygame.K_p)
            self.key(pygame.K_ESCAPE)
            self.assertFalse(self.app.screen.paused)
            self.key(pygame.K_ESCAPE)
            screen = self.app.screen
            self.click("How to Play")
            self.click("Back")
            self.assertIs(self.app.screen, screen)
            self.click("Restart Mission")
            self.assertFalse(self.app.screen.paused)
            self.click("Restart")
            self.click("Pause")
            self.click("Change Setup")
            self.screen_is(SetupScreen)
            self.assertEqual(self.app.screen.current_setup().seed, 101)
            self.app.start_mode(mode, MissionSetup())
            self.click("Setup")
            self.screen_is(SetupScreen)
            self.app.start_mode(mode, MissionSetup())
            self.click("Pause")
            self.click("Main Menu")
            self.screen_is(MainMenuScreen)

    def test_glass_brain_and_debug_view_draw(self):
        for mode in MODES:
            self.app.start_mode(mode, MissionSetup(202))
            self.key(pygame.K_g)
            self.key(pygame.K_F1)
            self.frames(80)
            self.assertIsNotNone(self.app.screen.glass.step)
            self.assertTrue(self.app.screen.glass.step.finished)
            self.key(pygame.K_g)                      # and off again
            self.assertIsNone(self.app.screen.glass.step)
            for renderer in self.app.screen.renderers():
                self.assertFalse(renderer.explored_tiles)


class TestHumanVsAI(GuiTest):
    def start(self):
        self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup())
        return self.app.screen

    def finish(self, screen, status):
        screen.run.game.status = status
        screen.waiting_for_input = False
        screen._finish_phase()
        self.frames(30)

    def test_nothing_moves_until_a_key_is_pressed(self):
        screen = self.start()
        self.frames(20)
        self.assertEqual(screen.run.game.tick, 0)
        self.key(pygame.K_UP)
        self.frames(5)
        self.assertGreater(screen.run.game.tick, 0)
        self.assertGreater(screen.run.game.thief.steps_taken, 0)

    def test_losing_focus_pauses(self):
        screen = self.start()
        self.app.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertTrue(screen.paused)

    @mock.patch("gui.screens.human_vs_ai.create_thief_controller", new=lambda setup: None)
    def test_full_flow_without_an_ai(self):      # no trained thief to play the AI turn
        screen = self.start()
        self.key(pygame.K_SPACE)
        self.finish(screen, STATUS_CAUGHT)
        self.assertEqual(screen.popup.title, "BUSTED")
        self.click("Continue to AI Turn")
        self.assertEqual(screen.phase, PHASE_AI)
        self.frames(20)
        self.assertEqual(screen.run.game.tick, 0)          # no fake AI play
        self.click("View Comparison")
        self.screen_is(ResultsScreen)
        self.assertIsNone(self.app.screen.ai)
        self.assertTrue(all(ai == "-" for _l, _h, ai in
                            comparison_rows(self.app.screen.human, None)))
        self.click("Replay Same Vault")
        self.assertEqual(self.app.screen.phase, PHASE_HUMAN)

    def test_win_screen_and_result_buttons(self):
        screen = self.start()
        self.finish(screen, STATUS_WON)
        self.assertEqual(screen.popup.title, "MISSION COMPLETE")
        self.click("Restart Mission")
        self.assertIsNone(screen.human_result)
        for label, kind in (("Change Setup", SetupScreen), ("Main Menu", MainMenuScreen)):
            self.app.show_results(self.start())
            self.click(label)
            self.screen_is(kind)

    def test_restarting_the_ai_turn_keeps_the_human_result(self):
        screen = self.start()
        self.finish(screen, STATUS_CAUGHT)
        self.click("Continue to AI Turn")
        self.click("Restart")
        self.assertEqual(screen.phase, PHASE_AI)
        self.assertEqual(screen.human_result["outcome"], STATUS_CAUGHT)

    @mock.patch("environment.session.MAX_EPISODE_STEPS", 50)   # keep the test short
    def test_connected_controller_plays_the_ai_turn(self):
        with mock.patch("gui.screens.human_vs_ai.create_thief_controller",
                        return_value=OnlyForTests()):
            screen = self.start()
            self.finish(screen, STATUS_CAUGHT)
            self.click("Continue to AI Turn")
            self.frames(100, 0.1)
            self.assertTrue(screen.run.over)
            self.click("View Comparison")
            self.assertEqual(self.app.screen.ai["ticks"], screen.run.game.tick)


class TestAIvsAI(GuiTest):
    def test_waits_for_agents(self):
        with mock.patch("gui.screens.ai_vs_ai.create_ai_vs_ai_thief", return_value=None):
            self.app.start_mode(MODE_AI_VS_AI, MissionSetup(101))
        run_button = self.app.screen.buttons[0]
        self.assertEqual((run_button.label, run_button.enabled), ("Run Episode", False))
        self.frames(20)
        self.assertEqual(self.app.screen.run.game.tick, 0)

    def test_connected_thief_can_run(self):
        with mock.patch("gui.screens.ai_vs_ai.create_ai_vs_ai_thief",
                        return_value=OnlyForTests()):
            self.app.start_mode(MODE_AI_VS_AI, MissionSetup(101))
            self.click("Run Episode")
            self.frames(10, 0.1)
            self.assertGreater(self.app.screen.run.game.tick, 0)
            self.click("Stop")
            tick = self.app.screen.run.game.tick
            self.frames(5, 0.1)
            self.assertEqual(self.app.screen.run.game.tick, tick)


class TestWatchingSpeed(GuiTest):
    """The two screens where the AIs play alone can be slowed down to watch."""

    def test_ai_vs_ai_starts_slower_than_the_old_speed_and_can_be_changed(self):
        from gui.screens.mission_screen import SPEED_LEVELS, STEP_INTERVAL
        self.app.start_mode(MODE_AI_VS_AI, MissionSetup(101))
        screen = self.app.screen
        self.assertGreater(screen.step_interval, STEP_INTERVAL)      # slower than before
        self.assertIn("Speed: Normal", [b.label for b in screen.buttons])
        seen = []
        for _ in SPEED_LEVELS:
            self.click("Speed: " + SPEED_LEVELS[screen.speed][0])
            seen.append(screen.step_interval)
        self.assertEqual(len(set(seen)), len(SPEED_LEVELS))
        self.assertEqual(screen.speed, 1)                              # back to Normal

    def test_slow_speed_really_takes_fewer_steps(self):
        from gui.screens.mission_screen import SPEED_LEVELS
        ticks = {}
        for index in (0, len(SPEED_LEVELS) - 1):                       # Slow and Fast
            with mock.patch("gui.screens.ai_vs_ai.create_ai_vs_ai_thief",
                            return_value=OnlyForTests()):
                self.app.start_mode(MODE_AI_VS_AI, MissionSetup(101))
            screen = self.app.screen
            screen.speed = index
            screen._make_buttons()
            self.click("Run Episode")
            self.frames(40, 0.1)
            ticks[index] = screen.run.game.tick
        self.assertLess(ticks[0], ticks[len(SPEED_LEVELS) - 1])

    def test_the_race_has_the_speed_button_but_human_vs_ai_keeps_its_pace(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101))
        self.assertIn("Speed: Normal", [b.label for b in self.app.screen.buttons])
        self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup(101))
        self.assertFalse([b for b in self.app.screen.buttons if b.label.startswith("Speed")])


class TestAlgorithmRace(GuiTest):
    def start(self):
        self.app.start_mode(MODE_RACE, MissionSetup(101))
        return self.app.screen

    def test_four_independent_panels(self):
        panels = self.start().panels
        self.assertEqual([p.title for p in panels], ["BFS", "A*", "Greedy", "Learning Thief"])
        self.assertEqual(len({id(p.run.game) for p in panels}), 4)
        self.assertEqual(len({id(p.run.game.vault) for p in panels}), 4)
        states = [p.run.game.get_state() for p in panels]
        self.assertTrue(all(s == states[0] for s in states))
        panels[0].run.step(ACTION_WAIT)
        self.assertEqual(panels[1].run.game.tick, 0)
        for first in panels:
            for second in panels:
                if first is not second:
                    self.assertFalse(first.rect.colliderect(second.rect))

    def test_no_numbers_before_anything_runs(self):
        for panel in self.start().panels:
            self.assertEqual(panel.numbers(), ("-", "-", "-", "-"))

    def test_preview_fills_only_the_classical_panels(self):
        screen = self.start()
        self.click("Preview Routes")
        for panel in screen.panels[:3]:
            self.assertNotIn("-", panel.numbers())
            self.assertTrue(panel.renderer.path_tiles)
        self.assertEqual(screen.panels[3].numbers(), ("-", "-", "-", "-"))
        self.click("Restart")
        self.assertEqual(screen.panels[0].numbers(), ("-", "-", "-", "-"))

    def test_race_runs_connected_controllers_only(self):
        def only_bfs(name, setup):
            return OnlyForTests() if name == "bfs" else None
        with mock.patch("ai.controllers.create_race_controller", only_bfs):
            screen = self.start()
            self.click("Start Race")
            self.frames(10, 0.1)
            ticks = [p.run.game.tick for p in screen.panels]
            self.assertGreater(ticks[0], 0)
            self.assertEqual(ticks[1:], [0, 0, 0])


class TestDemoTool(GuiTest):
    def test_guard_demo_still_installs_and_draws(self):
        """tools/guard_pathfinding_demo.py patches the game; keep it working."""
        from tools import guard_pathfinding_demo as demo
        try:
            demo.install(scenario=True)
            self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup())
            self.key(pygame.K_SPACE)
            self.frames(20, 0.1)
            self.app.start_mode(MODE_HUMAN_VS_AI, MissionSetup(101))
            self.frames(3)
        finally:
            demo.uninstall()        # puts back everything, including the guards' patience


if __name__ == "__main__":
    unittest.main()
