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

The place badges (1ST, 2ND ...) are worked out from the real games: a racer
that escaped beats one still running, the earlier escape beats the later one,
and among racers still running the one further along the mission is ahead.
"""

import pygame

from ai import controllers
from algorithms import astar, bfs, greedy
from environment.game import EVENT_ESCAPED, STATUS_PLAYING, STATUS_WON
from environment.mission import current_objective, objective_progress, SECURITY_LEARNING, SECURITY_NONE
from environment.route_preview import preview_route
from environment.session import MissionRun
from gui import fx, hud
from gui.audio import audio
from gui.panels import draw_sentinel, draw_trap_detector
from gui.product.labview import ComicRenderer as Renderer   # the campaign's board, in the Lab
from gui.screens.base import MODE_RACE
from gui.screens.mission_screen import ModeScreen
from gui.screens.results import OUTCOME_TEXT, OUTCOME_COLORS
from gui.theme import COLORS, get_font, draw_text, mix_colors
from gui.widgets import DASH, draw_panel, draw_rows

# (controller name, title, search module or None, colour)
COMPETITORS = [
    (controllers.RACE_BFS, "BFS", bfs, COLORS["accent"]),
    (controllers.RACE_ASTAR, "A*", astar, COLORS["purple"]),
    (controllers.RACE_GREEDY, "Greedy", greedy, COLORS["orange"]),
    (controllers.RACE_LEARNING, "Learning Thief", None, COLORS["green"]),
]
MAP_SIZE = (392, 224)           # 28 x 16 tiles of 14 pixels
PANEL_RECTS = [pygame.Rect(16, 60, 620, 262), pygame.Rect(644, 60, 620, 262),
               pygame.Rect(16, 326, 620, 262), pygame.Rect(644, 326, 620, 262)]
PLACE_NAMES = {1: "1ST", 2: "2ND", 3: "3RD", 4: "4TH"}
PLACE_COLORS = {1: COLORS["gold"], 2: (198, 208, 224), 3: (214, 142, 86), 4: COLORS["muted"]}
FAST_FRAME = 1 / 45.0           # quicker than this: refresh two maps per frame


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
        bind = getattr(self.run.controller, "bind_game", None)
        if bind is not None:                 # A* with the learned risk needs to read the game
            bind(self.run.game)
            self.title = title + " + Risk"
        self.renderer = Renderer(self.run.game)
        self.renderer.path_color = color
        self.watcher = hud.GameWatcher(self.run.game, volume=0.55, footsteps=False,
                                       sounds={EVENT_ESCAPED: "race_finish"})
        self.preview = None
        self.finish_flash = 0.0             # lights the panel when its racer finishes
        # Drawing four maps every frame is slow, so each panel keeps a picture
        # of its map and the screen refreshes one or two pictures per frame.
        self.picture = pygame.Surface(MAP_SIZE)
        self.picture_is_old = True

    def refresh_picture(self):
        self.renderer.draw_view(self.picture, (0, 0) + MAP_SIZE, show_messages=False)
        self.picture_is_old = False

    def preview_route(self):
        if self.algorithm is None:
            return
        self.preview = preview_route(self.run.game, self.algorithm)
        if self.preview and self.preview.result.path:
            self.renderer.path_tiles = self.preview.result.path

    def step(self):
        was_over = self.run.over
        events = self.run.controller_step()
        self.renderer.handle_events(events)
        self.watcher.after_step(events)
        if self.run.over and not was_over:
            self.finish_flash = 1.0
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

    def standing(self):
        """A tuple that is larger for a racer that is doing better (see the top of the file)."""
        game = self.run.game
        if game.status == STATUS_WON:
            return (3, 4, -game.tick)
        if game.status == STATUS_PLAYING:
            return (2, objective_progress(game), 0)
        return (1, objective_progress(game), 0)

    def draw(self, surface, place=None, clock=0.0):
        rect = self.rect
        game = self.run.game
        started = game.tick > 0
        draw_panel(surface, rect)
        if self.finish_flash > 0:
            edge = COLORS["green"] if game.status == STATUS_WON else COLORS["red"]
            fx.blit_glow(surface, rect.center, 260, edge, int(60 * self.finish_flash))
        # header strip: place, name, kind of planner
        pygame.draw.rect(surface, self.color, (rect.x, rect.y, rect.width, 3),
                         border_top_left_radius=6, border_top_right_radius=6)
        x = rect.x + 10
        if place is not None:
            out = game.status not in (STATUS_PLAYING, STATUS_WON)      # caught or exhausted
            badge = pygame.Rect(x, rect.y + 8, 40, 20)
            pygame.draw.rect(surface, COLORS["red"] if out else PLACE_COLORS[place], badge,
                             border_radius=4)
            draw_text(surface, "OUT" if out else PLACE_NAMES[place], get_font(13, True),
                      COLORS["ink"], badge.center, "center")
            x = badge.right + 8
        draw_text(surface, self.title.upper(), get_font(26, False, "display"), self.color,
                  (x, rect.y + 5))
        kind = "strategic agent (Q-learning)" if self.algorithm is None else "classical search"
        draw_text(surface, kind.upper(), get_font(11, True),
                  mix_colors(self.color, COLORS["muted"], 0.5), (rect.right - 12, rect.y + 12),
                  "topright")

        map_rect = pygame.Rect((rect.x + 8, rect.y + 32), MAP_SIZE)
        if self.picture_is_old:
            self.refresh_picture()
        surface.blit(self.picture, map_rect)
        pygame.draw.rect(surface, mix_colors((30, 40, 60), self.color, 0.4), map_rect, 1)
        if started and game.status != STATUS_PLAYING:          # the result, over the map
            won = game.status == STATUS_WON
            color = COLORS["green"] if won else COLORS["red"]
            band = pygame.Rect(map_rect.x, map_rect.bottom - 34, map_rect.width, 34)
            veil = pygame.Surface(band.size, pygame.SRCALPHA)
            veil.fill((6, 9, 16, 215))
            surface.blit(veil, band)
            pygame.draw.line(surface, color, band.topleft, band.topright, 2)
            text = (f"ESCAPED IN {game.tick} TICKS" if won
                    else OUTCOME_TEXT[game.status].upper() + f" AT TICK {game.tick}")
            draw_text(surface, text, get_font(24, False, "display"), color, band.center, "center")

        states, length, cost, elapsed = self.numbers()
        objective = self.preview.objective if self.preview and not started \
            else current_objective(game)
        area = pygame.Rect(map_rect.right + 12, map_rect.y + 2,
                           rect.right - map_rect.right - 24, MAP_SIZE[1])
        draw_rows(surface, area, [
            ("Explored", states),
            ("Path length", length),
            ("Path cost", cost),
            ("Search time", elapsed),
            ("Loot", f"${game.thief.loot_value}" if started else DASH, COLORS["gold"]),
            ("Steps", game.tick if started else DASH),
            ("Spotted", f"{self.run.recorder.times_spotted}x" if started else DASH),
            ("Outcome", OUTCOME_TEXT[game.status] if started else DASH,
             OUTCOME_COLORS[game.status]),
        ], line_height=19)
        y = area.y + 8 * 19 + 6
        hud.draw_objective_chain(surface, (area.x, y, area.width, 30), objective_progress(game),
                                 clock, compact=True)
        draw_text(surface, objective, get_font(13, True), self.color, (area.x, y + 36),
                  max_width=area.width)
        draw_text(surface, self.status_text(), get_font(11), COLORS["muted"],
                  (area.x, y + 55), max_width=area.width)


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
        self.frame_time = 1 / 60.0
        self.glass.clear()
        self._make_buttons()
        self.sync_renderers()

    def _make_buttons(self):
        can_race = any(p.run.controller is not None and not p.run.over for p in self.panels)
        self.buttons = self.header_buttons([
            self.risk_button(),
            ("Preview Routes", "preview", not self.running),
            ("Stop" if self.running else "Start Race", "race", can_race),
            self.speed_button(),
        ])

    def risk_button(self):
        """Switch the learned risk model on for A*: only worth it when guards exist."""
        guarded = self.setup.security != SECURITY_NONE
        usable = guarded and controllers.risk_model_available() and not self.running
        return ("A* Risk: " + ("On" if self.setup.risk_aware else "Off"), "risk", usable)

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
        elif action == "risk":
            self.setup.risk_aware = not self.setup.risk_aware
            audio.play("ui_toggle")
            self.restart()                       # the A* racer is built again, with or without it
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
        self.time += dt
        self.frame_time += (dt - self.frame_time) * 0.1
        self.follow_alert([panel.run.game for panel in self.panels])
        if self.glass.step is not None or self.glass.running:
            self.glass.update(dt)
            self.show_search_on(self.panels[1].renderer)
        for panel in self.panels:
            panel.renderer.update(dt)
            panel.finish_flash = max(0.0, panel.finish_flash - dt * 0.8)
        # Redraw two of the four maps on a fast computer, one on a slow one.
        for _ in range(2 if self.frame_time < FAST_FRAME else 1):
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

    # -- standings ---------------------------------------------------------
    def places(self):
        """{panel: place} once the race has started, else an empty dictionary."""
        if not any(panel.run.game.tick > 0 for panel in self.panels):
            return {}
        standings = {panel: panel.standing() for panel in self.panels}
        return {panel: 1 + sum(1 for other in standings.values() if other > mine)
                for panel, mine in standings.items()}

    def race_summary(self):
        """The header line: what is happening, from the real games."""
        started = [p for p in self.panels if p.run.game.tick > 0]
        if not started:
            return "Four independent runs of one vault"
        racing = [p for p in self.panels if p.run.controller is not None and not p.run.over]
        if racing:
            return f"Race in progress  |  {len(racing)} still running"
        winners = [p for p in self.panels if p.run.game.status == STATUS_WON]
        if not winners:
            return "Race over  |  no racer escaped"
        best = min(p.run.game.tick for p in winners)
        names = ", ".join(p.title for p in winners if p.run.game.tick == best)
        return f"Race complete  |  fastest: {names}  ({best} ticks)"

    def draw(self, surface):
        alert = max(panel.run.game.alert_level for panel in self.panels)
        self.draw_header(surface, self.race_summary(), alert)
        self.draw_buttons(surface)
        places = self.places()
        for panel in self.panels:
            panel.draw(surface, places.get(panel), self.time)
        draw_sentinel(surface, (16, 594, 456, 120), self.sentinel_entries())
        self.glass.draw(surface, (480, 594, 420, 120))
        draw_trap_detector(surface, (908, 594, 356, 120), self.panels[3].run.game)
        self.draw_popup(surface)
