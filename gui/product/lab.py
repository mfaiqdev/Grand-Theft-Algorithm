"""
lab.py - The AI & DSA Lab, as the crew's planning room.

    LabScreen       the hub: every demonstration, with one line on what it shows
    CompareScreen   BFS, DFS, Greedy and A* on the same job at the same time

CompareScreen runs the project's four searches through GlassBrain
(algorithms/glassbrain.py), one expansion at a time and all four in step, so
the difference between a Queue, a Stack and a MinHeap can be watched.  The
numbers under each map are the searches' own.
"""

import pygame

from algorithms import astar, bfs, dfs, greedy
from algorithms.glassbrain import GlassBrain
from algorithms.grid_graph import GridGraph
from gui.product import kit
from gui.product.kit import Button, Screen
from gui.screens.base import MODE_HUMAN_VS_AI, MODE_AI_VS_AI, MODE_RACE
from gui.theme import WINDOW_WIDTH
from heist.levels import LEVELS

CX = WINDOW_WIDTH // 2
SCALE = 14                  # pixels per tile on the small maps
EXPANSIONS_PER_SECOND = 45
SEARCHES = [(bfs, "BFS", "Queue: first in, first out", kit.BLUE),
            (dfs, "DFS", "Stack: last in, first out", kit.PINK),
            (greedy, "GREEDY", "MinHeap on h (distance left)", kit.ORANGE),
            (astar, "A*", "MinHeap on f = g + h", kit.MINT)]
ROOMS = [
    ("SEARCH COMPARISON", "compare", "BFS, DFS, Greedy and A* search the same vault side by side."),
    ("HUMAN VS AI", MODE_HUMAN_VS_AI, "You play a vault, then the trained Thief AI plays the same one."),
    ("AI VS AI", MODE_AI_VS_AI, "The learning thief against the learning security. Both use Q-learning."),
    ("ALGORITHM RACE", MODE_RACE, "BFS, A*, Greedy and the learning thief run the whole heist at once."),
    ("LAB CONTROLS", "help", "Keys for GlassBrain, the risk map and the Trap Detector."),
    ("BACK TO THE GAME", "back", "The campaign is waiting."),
]


class LabScreen(Screen):
    backdrop = kit.PLUM

    def __init__(self, app):
        super().__init__(app)
        self.buttons = [Button(label, action, (150 + (index % 2) * 510, 190 + (index // 2) * 150, 470, 54), size=28)
                        for index, (label, action, _words) in enumerate(ROOMS)]

    def on_action(self, action):
        app = self.app
        if action == "back":
            app.show_home()
        elif action == "compare":
            app.show_compare()
        elif action == "help":
            app.show_help(self)
        else:
            app.show_setup(action)

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "AI & DSA LAB", 72, (CX, 60))
        kit.text(surface, "The planning room. Every heist in this game runs on what is on these tables.", 18,
                 kit.CREAM, (CX, 118), family="bubble")
        for button, (_label, _action, words) in zip(self.buttons, ROOMS):
            kit.paragraph(surface, words, 15, kit.CREAM, (button.rect.x + 10, button.rect.bottom + 14,
                                                          button.rect.width - 20, 60), anchor="midtop", line_gap=5)
        self.draw_buttons(surface)
        kit.text(surface, "Our own Queue, Stack and MinHeap   /   BFS, DFS, Greedy, A*   /   Q-learning thief and "
                 "security   /   Random Forest risk model", 14, kit.MINT, (CX, 690))


class CompareScreen(Screen):
    backdrop = kit.PLUM

    def __init__(self, app, job=0):
        super().__init__(app)
        self.job = job % len(LEVELS)
        self.buttons = [Button("REPLAY", "replay", (CX - 330, 654, 200, 44), size=22),
                        Button("PREVIOUS JOB", "previous", (CX - 110, 654, 220, 44), size=22),
                        Button("NEXT JOB", "next", (CX + 130, 654, 200, 44), size=22),
                        self.back_button()]
        self.start()

    def start(self):
        level = LEVELS[self.job]
        self.level = level
        self.vault = level.build_vault()
        graph = GridGraph(self.vault, through_locked_doors=True)
        self.brains = [GlassBrain(module, graph, level.start, level.key) for module, *_rest in SEARCHES]
        self.views = [brain.view() for brain in self.brains]
        self.budget = 0.0
        self.picture = self._map_picture()

    def _map_picture(self):
        level, vault = self.level, self.vault
        image = pygame.Surface((vault.width * SCALE, vault.height * SCALE))
        paint = {"teal": (28, 180, 142), "pink": (240, 104, 152), "frame": (78, 92, 152)}
        for y in range(vault.height):
            for x in range(vault.width):
                rect = (x * SCALE, y * SCALE, SCALE, SCALE)
                if vault.grid[y][x] == "#":
                    pygame.draw.rect(image, paint[level.wall_paint(x, y)], rect, border_radius=3)
                    pygame.draw.rect(image, kit.INK, rect, 1, border_radius=3)
                else:
                    pygame.draw.rect(image, (247, 180, 130) if (x + y) % 2 else (243, 172, 122), rect)
        return image

    def on_action(self, action):
        if action == "back":
            self.app.show_main_menu()
        elif action == "replay":
            self.start()
        else:
            self.job = (self.job + (1 if action == "next" else -1)) % len(LEVELS)
            self.start()

    def update(self, dt):
        super().update(dt)
        self.budget += dt * EXPANSIONS_PER_SECOND
        while self.budget >= 1.0:               # every search gets the same number of expansions
            self.budget -= 1.0
            for index, brain in enumerate(self.brains):
                if brain.step():
                    self.views[index] = brain.view()

    def draw(self, surface):
        surface.blit(kit.sunburst(kit.PLUM), (0, 0))
        kit.title(surface, "SEARCH COMPARISON", 56, (CX, 44))
        kit.text(surface, f"Job {self.level.number:02d}  {self.level.name}   /   from the start to the key   /   "
                 "no guards   /   all four get the same number of expansions per second", 15, kit.CREAM, (CX, 92))
        for index, ((_module, name, rule, colour), view) in enumerate(zip(SEARCHES, self.views)):
            card = pygame.Rect(40 + (index % 2) * 610, 116 + (index // 2) * 266, 590, 254)
            kit.panel(surface, card, kit.PLUM_DARK, radius=14, drop=4)
            origin = (card.x + 14, card.y + 15)
            surface.blit(self.picture, origin)

            def dot(tile, radius, fill, width=0):
                centre = (origin[0] + tile[0] * SCALE + SCALE // 2, origin[1] + tile[1] * SCALE + SCALE // 2)
                pygame.draw.circle(surface, fill, centre, radius, width)

            for tile in view.closed:
                dot(tile, 4, kit.INK)
                dot(tile, 3, colour)
            for entry in view.frontier:
                if not entry.stale:
                    dot(entry.tile, 5, kit.YELLOW, 2)
            if view.path:
                points = [(origin[0] + x * SCALE + SCALE // 2, origin[1] + y * SCALE + SCALE // 2) for x, y in view.path]
                pygame.draw.lines(surface, kit.INK, False, points, 6)
                pygame.draw.lines(surface, kit.WHITE, False, points, 3)
            for tile, art in ((self.level.start, None), (self.level.key, "props/key")):
                if art:
                    icon = kit.picture(art, 20)
                    surface.blit(icon, icon.get_rect(center=(origin[0] + tile[0] * SCALE + 7, origin[1] + tile[1] * SCALE + 7)))
                else:
                    dot(tile, 6, kit.WHITE)
                    dot(tile, 6, kit.INK, 2)
            x = card.x + 424
            kit.text(surface, name, 38, colour, (x, card.y + 36), "midleft", family="comic", outline=kit.INK)
            for row, line in enumerate(kit.wrap(rule, 13, 150)):
                kit.text(surface, line, 13, kit.CREAM, (x, card.y + 70 + row * 17), "midleft")
            kit.text(surface, "EXPANDED", 12, kit.GREY, (x, card.y + 122), "midleft", family="comic")
            kit.text(surface, str(view.nodes_expanded), 30, kit.CREAM, (x, card.y + 146), "midleft", family="comic")
            kit.text(surface, "PATH", 12, kit.GREY, (x, card.y + 180), "midleft", family="comic")
            steps = f"{len(view.path) - 1} steps" if view.path else ("searching..." if not view.finished else "none")
            kit.text(surface, steps, 24, kit.YELLOW if view.path else kit.CREAM, (x, card.y + 204), "midleft", family="comic")
        self.draw_buttons(surface)
