"""
algorithm_race.py - Mode 3: four independent simulations side by side.

Each panel owns its OWN game of the same vault, so nothing one competitor does
can change another panel.

    "Preview Routes"  runs the real BFS, A* and Greedy searches from the start
                      to the first objective and shows their paths and numbers.
    "Start Race"      steps every panel that has a controller connected in
                      ai/controllers.py.

A controller may offer a 'stats' dictionary with any of: states, path_length,
path_cost, time_ms, path, status.  The panel shows whatever is there.
"""

import pygame

from ai import controllers
from algorithms import astar, bfs, greedy
from environment.mission import current_objective, SECURITY_LEARNING
from environment.route_preview import preview_route
from environment.session import MissionRun
from gui.panels import draw_sentinel, draw_trap_detector
from gui.renderer import Renderer
from gui.screens.base import MODE_RACE
from gui.screens.mission_screen import ModeScreen
from gui.screens.results import OUTCOME_TEXT, OUTCOME_COLORS
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import DASH, draw_panel, draw_rows

# (controller name, title, search module or None, colour)
COMPETITORS = [
    (controllers.RACE_BFS, "BFS", bfs, COLORS["accent"]),
    (controllers.RACE_ASTAR, "A*", astar, COLORS["purple"]),
    (controllers.RACE_GREEDY, "Greedy", greedy, COLORS["orange"]),
    (controllers.RACE_LEARNING, "Learning Thief", None, COLORS["green"]),
]
MAP_SIZE = (380, 217)
PANEL_RECTS = [pygame.Rect(16, 60, 620, 254), pygame.Rect(644, 60, 620, 254),
               pygame.Rect(16, 320, 620, 254), pygame.Rect(644, 320, 620, 254)]


class RacePanel:
    """One competitor: its own game, map, event log and controller."""

    def __init__(self, rect, name, title, algorithm, color, setup):
        self.rect = rect
        self.name = name
        self.title = title
        self.algorithm = algorithm          # None for the Q-learning thief
        self.color = color
        security = (controllers.create_security_controller(setup)
                    if setup.security == SECURITY_LEARNING else None)   # same for every racer
        self.run = MissionRun(setup, controllers.create_race_controller(name, setup), security)
        self.renderer = Renderer(self.run.game)
        self.preview = None
        # Drawing four maps every frame is slow, so each panel keeps a picture
        # of its map and the screen refreshes one picture per frame.
        self.picture = pygame.Surface((MAP_SIZE[0] + 4, MAP_SIZE[1] + 4))
        self.picture_is_old = True

    def refresh_picture(self):
        self.picture.fill(COLORS["panel"])
        self.renderer.draw_view(self.picture, (2, 2) + MAP_SIZE, show_messages=False)
        self.picture_is_old = False

    def preview_route(self):
        if self.algorithm is None:
            return
        self.preview = preview_route(self.run.game, self.algorithm)
        if self.preview and self.preview.result.path:
            self.renderer.path_tiles = self.preview.result.path

    def step(self):
        self.renderer.handle_events(self.run.controller_step())
        path = self.stats().get("path")
        self.renderer.path_tiles = path or []

    def stats(self):
        return getattr(self.run.controller, "stats", {})

    def numbers(self):
        """(states, length, cost, time) as text.  Only real values are shown."""
        stats = self.stats()
        if not stats and self.preview is not None:       # before the race: the preview
            result = self.preview.result
            stats = {"states": result.nodes_expanded, "time_ms": result.time_ms}
            if result.found:
                stats.update(path_length=result.steps, path_cost=result.path_cost)
        states = str(stats.get("states", DASH))
        length = str(stats.get("path_length", DASH))
        cost = f"{stats['path_cost']:.1f}" if "path_cost" in stats else DASH
        elapsed = f"{stats['time_ms']:.2f} ms" if "time_ms" in stats else DASH
        return states, length, cost, elapsed

    def status_text(self):
        if self.run.controller is not None:
            if not self.stats() and self.preview is not None:
                return "Route preview (race not started)"
            return self.stats().get("status", "Agent connected")
        if self.preview is not None:
            return "Route preview only"
        return "Awaiting AI Integration"

    def draw(self, surface):
        kind = "strategic agent (Q-learning)" if self.algorithm is None else "classical search"
        area = draw_panel(surface, self.rect, self.title, kind, self.color)
        map_rect = pygame.Rect((self.rect.x + 8, area.y), MAP_SIZE)
        if self.picture_is_old:
            self.refresh_picture()
        surface.blit(self.picture, (map_rect.x - 2, map_rect.y - 2))

        game = self.run.game
        started = game.tick > 0
        states, length, cost, elapsed = self.numbers()
        objective = self.preview.objective if self.preview and not started \
            else current_objective(game)
        stats_area = pygame.Rect(map_rect.right + 10, area.y,
                                 self.rect.right - map_rect.right - 20, area.height)
        draw_rows(surface, stats_area, [
            ("Explored", states),
            ("Path length", length),
            ("Path cost", cost),
            ("Search time", elapsed),
            ("Loot", f"${game.thief.loot_value}" if started else DASH),
            ("Outcome", OUTCOME_TEXT[game.status] if started else DASH,
             OUTCOME_COLORS[game.status]),
            ("Steps", game.tick if started else DASH),
        ], line_height=21)
        y = stats_area.y + 7 * 21 + 4
        draw_text(surface, objective, get_font(13, True), self.color, (stats_area.x, y),
                  max_width=stats_area.width)
        draw_text(surface, self.status_text(), get_font(12), COLORS["muted"],
                  (stats_area.x, y + 18), max_width=stats_area.width)


class AlgorithmRaceScreen(ModeScreen):
    mode = MODE_RACE

    def __init__(self, app, setup):
        super().__init__(app, setup)
        self.restart()

    def restart(self):
        self.panels = [RacePanel(rect, *competitor, self.setup)
                       for rect, competitor in zip(PANEL_RECTS, COMPETITORS)]
        self.popup = None
        self.paused = False
        self.running = False
        self.step_timer = 0.0
        self.next_picture = 0
        self.glass.clear()
        self._make_buttons()

    def _make_buttons(self):
        can_race = any(p.run.controller is not None and not p.run.over for p in self.panels)
        self.buttons = self.header_buttons([
            ("Preview Routes", "preview", not self.running),
            ("Stop" if self.running else "Start Race", "race", can_race),
            self.speed_button(),
        ])

    def renderers(self):
        return [panel.renderer for panel in self.panels]

    def on_action(self, action):
        if action == "preview":
            self.glass.clear()
            for panel in self.panels:
                panel.renderer.explored_tiles = set()
                panel.renderer.frontier_tiles = set()
                panel.preview_route()
                panel.picture_is_old = True
        elif action == "race":
            self.running = not self.running
            self._make_buttons()
        else:
            super().on_action(action)

    def start_glass_brain(self):
        """The GlassBrain draws on the A* panel."""
        self.glass.start(self.panels[1].run.game)

    def on_glass_brain_closed(self):
        """Give the A* panel its own picture back."""
        panel = self.panels[1]
        panel.renderer.explored_tiles = set()
        panel.renderer.frontier_tiles = set()
        preview = panel.preview.result.path if panel.preview else None
        panel.renderer.path_tiles = preview or []

    def update(self, dt):
        if self.paused:
            return
        if self.glass.step is not None or self.glass.running:
            self.glass.update(dt)
            self.show_search_on(self.panels[1].renderer)
        for panel in self.panels:
            panel.renderer.update(dt)
        self.next_picture = (self.next_picture + 1) % len(self.panels)
        self.panels[self.next_picture].picture_is_old = True
        if not self.running:
            return
        self.step_timer += dt
        while self.step_timer >= self.step_interval:
            self.step_timer -= self.step_interval
            for panel in self.panels:
                panel.step()
        if all(p.run.controller is None or p.run.over for p in self.panels):
            self.running = False
            self._make_buttons()

    def sentinel_entries(self):
        """Events of all four panels together, oldest first."""
        entries = [(tick, kind, panel.title + ": " + message)
                   for panel in self.panels
                   for tick, kind, message in panel.run.log.entries]
        return sorted(entries, key=lambda entry: entry[0])

    def draw(self, surface):
        self.draw_header(surface, "Four independent runs of one vault")
        self.draw_buttons(surface)
        for panel in self.panels:
            panel.draw(surface)
        draw_sentinel(surface, (16, 580, 456, 132), self.sentinel_entries())
        self.glass.draw(surface, (480, 580, 420, 132))
        draw_trap_detector(surface, (908, 580, 356, 132), self.panels[3].run.game)
        self.draw_popup(surface)
