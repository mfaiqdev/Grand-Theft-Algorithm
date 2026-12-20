"""
panels.py - The "extra tool" panels: Sentinel, GlassBrain and Trap Detector.

They only SHOW things:
    Sentinel       messages from environment/event_log.py (real game events)
    GlassBrain     steps of the real A* generator in algorithms/astar.py
    Trap Detector  algorithms/trap_detector.py: which moves would make the
                   heist impossible (DFS over plans, with backtracking)
"""

import pygame

from algorithms import astar
from algorithms.trap_detector import GameTrapDetector
from environment.event_log import KIND_GOOD, KIND_WARNING, KIND_DANGER, KIND_INFO
from environment.mission import objective_target
from environment.route_preview import planning_graph
from gui.theme import COLORS, get_font, draw_text
from gui.widgets import draw_panel, draw_lines, draw_placeholder

KIND_COLORS = {
    KIND_GOOD: COLORS["green"],
    KIND_WARNING: COLORS["orange"],
    KIND_DANGER: COLORS["red"],
    KIND_INFO: COLORS["muted"],
}


def draw_sentinel(screen, rect, entries):
    """The newest events at the bottom.  entries = [(tick, kind, message)]."""
    area = draw_panel(screen, rect, "Sentinel", "live events")
    if not entries:
        draw_lines(screen, area, ["No events yet.  The facility is quiet."])
        return
    line_height = 18
    visible = max(1, area.height // line_height)
    shown = entries[-visible:]
    for index, (tick, kind, message) in enumerate(shown):
        y = area.y + index * line_height
        newest = index == len(shown) - 1
        color = KIND_COLORS[kind]
        pygame.draw.circle(screen, color, (area.x + 4, y + 9), 3)
        draw_text(screen, "t" + str(tick), get_font(11, True), COLORS["dim"], (area.x + 14, y + 2))
        draw_text(screen, message, get_font(13, newest), color, (area.x + 52, y),
                  max_width=area.width - 52)


# One shared detector: it builds each vault's distance maps only once.
TRAPS = GameTrapDetector()


def draw_trap_detector(screen, rect, game=None):
    """Which moves would make the heist impossible, for the thief of 'game'."""
    area = draw_panel(screen, rect, "Trap Detector", "DFS", COLORS["orange"])
    if game is None:
        draw_placeholder(screen, area, detail="Dangerous / unsolvable choices will be explained here")
        return
    if game.is_over():
        # The detector plans from the thief's position; once the mission has
        # ended there is nothing left to plan, so say that instead of
        # showing "still winnable" under a finished game.
        won = game.status == "won"
        draw_text(screen, "Mission over: " + game.status.upper(), get_font(13, True),
                  COLORS["green"] if won else COLORS["red"], (area.x, area.y))
        draw_lines(screen, pygame.Rect(area.x, area.y + 20, area.width, area.height - 20),
                   ["No moves left to check.", "Restart to analyse this vault again."])
        return
    report = TRAPS.report(game.get_state())
    for index, line in enumerate(report.lines):
        if index == 0:
            color = COLORS["green"] if report.winnable else COLORS["red"]
        elif line.startswith("Avoid"):
            color = COLORS["orange"]
        else:
            color = COLORS["muted"]
        y = area.y + index * 18
        if y + 16 > area.bottom + 4:
            break
        draw_text(screen, line, get_font(13), color, (area.x, y), max_width=area.width)


class GlassBrain:
    """
    Watches A* think, a few expansions per frame.

    start(game) takes a snapshot of the map and plans from the thief to the
    current objective.  It only looks: nobody is moved.
    """

    STEPS_PER_SECOND = 40

    def __init__(self):
        self.clear()

    def clear(self):
        self.search = None          # the running A* generator
        self.step = None            # the latest SearchStep
        self.goal = None
        self.expanded = set()
        self.timer = 0.0

    def start(self, game):
        self.clear()
        target = objective_target(game)
        if target is None:
            return
        self.goal = target
        graph = planning_graph(game, target)
        self.search = astar.search(graph, game.thief.position, target)

    @property
    def running(self):
        return self.search is not None

    def update(self, dt):
        """Advance the search.  Call once per frame."""
        if not self.running:
            return
        self.timer += dt
        while self.timer >= 1.0 / self.STEPS_PER_SECOND and self.running:
            self.timer -= 1.0 / self.STEPS_PER_SECOND
            self.advance()

    def advance(self):
        """Expand exactly one tile."""
        self.step = next(self.search)
        if self.step.current is not None:
            self.expanded.add(self.step.current)
        if self.step.finished:
            self.search = None

    def values(self, tile):
        """(g, h, f) of a discovered tile."""
        g = self.step.cost_so_far[tile]
        h = astar.manhattan(tile, self.goal)
        return g, h, g + h

    def frontier_rows(self):
        """
        The waiting tiles as (f, h, g, tile), best first.  The heap may still
        hold old, worse copies of a tile ("lazy deletion"); they are skipped.
        """
        if self.step is None:
            return []
        rows = {}
        for f, h, _order, tile in self.step.frontier:
            g = self.step.cost_so_far[tile]
            if tile not in self.expanded and f - h <= g:
                rows[tile] = (f, h, g, tile)
        return sorted(rows.values())

    def draw(self, screen, rect):
        area = draw_panel(screen, rect, "GlassBrain", "A* live view  (G)", COLORS["purple"])
        if self.step is None:
            draw_lines(screen, area, [
                "Press G to watch A* plan from the thief",
                "to the current objective.",
                "Shows current node, frontier, g, h, f.",
            ])
            return
        rows = self.frontier_rows()
        state = "searching" if self.running else (
            "path found" if self.step.path else "no path")
        lines = [(f"Expanded {len(self.expanded)}   Frontier {len(rows)}   {state}",
                  COLORS["text"])]
        if self.step.current is not None:
            g, h, f = self.values(self.step.current)
            lines.append((f"Current {self.step.current}   g={g:.0f}  h={h:.0f}  f={f:.0f}",
                          COLORS["accent"]))
        for f, h, g, tile in rows:
            lines.append((f"  waiting {tile}   g={g:.0f}  h={h:.0f}  f={f:.0f}", COLORS["muted"]))
        for index, (text, color) in enumerate(lines):
            y = area.y + index * 17
            if y + 15 > area.bottom + 4:
                break
            draw_text(screen, text, get_font(13), color, (area.x, y), max_width=area.width)
