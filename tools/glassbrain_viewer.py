"""
glassbrain_viewer.py - Watch our search algorithms think, and see the traps.

Run from the project folder:

    python tools/glassbrain_viewer.py
    python tools/glassbrain_viewer.py --algorithm astar
    python tools/glassbrain_viewer.py --traps --energy 30 --no-cells
    python tools/glassbrain_viewer.py --seed 5          a generated vault

What you see
------------
    blue tiles      CLOSED: already expanded, in order (press N for the numbers)
    amber tiles     OPEN: waiting in the frontier
    yellow outline  the tile expanded in the last step
    white ring      the tile the algorithm will expand NEXT
    orange dots     the final path
    red tiles       Trap Detector: standing here with this energy, the heist
                    can no longer be won (press T)
    green / red     around the start: each move judged SAFE or TRAP

The panel on the right is the open list itself, in the exact order the
algorithm will take it, with g, h and f.  Grey, crossed-out rows are STALE
copies (DFS duplicates, A* lazy deletion) that will be skipped.

Controls
--------
    SPACE        play / pause            RIGHT or S   one step
    F            finish instantly        R            restart
    1 2 3 4      BFS, DFS, Greedy, A*    + / -        faster / slower
    left click   move the start          right click  move the goal
    D            allow the locked vault door (plan "as if we had the key")
    W            risky tiles: restricted rooms cost extra (watch A* avoid them)
    N            show expansion numbers
    T            Trap Detector overlay   [ / ]        less / more energy
    C            energy cells used up / still there
    ESC          quit

Pictures for the report (no window needed):
    python tools/glassbrain_viewer.py --algorithm bfs --steps 60 --screenshot bfs.png

This tool only uses the algorithms/ package and the map from environment/.
It does not change any other part of the project.
"""

import argparse
import os
import sys

# Make the project folder importable (this file lives in tools/).
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

import pygame

from algorithms import BY_KEY
from algorithms.glassbrain import GlassBrain
from algorithms.grid_graph import GridGraph
from algorithms.trap_detector import TrapDetector, SAFE, TRAP, WIN
from environment.vault import (
    Vault, WALL, DOOR, LOCKED_DOOR, OPEN_DOOR,
    ITEM_KEY, ITEM_GOLD, ITEM_GEM, ITEM_ENERGY,
)

# ---------------------------------------------------------------------------
# Layout and colours
# ---------------------------------------------------------------------------
TILE = 32
TOP = 58                     # height of the title bar
PANEL = 390                  # width of the panel on the right
BOTTOM = 48                  # height of the help bar
RISK_COST = 4.0              # extra cost of a restricted tile when W is on
ROWS_SHOWN = 15              # open-list rows in the panel

BACKGROUND = (10, 14, 22)
PANEL_BG = (17, 23, 34)
WALL_COLOR = (30, 37, 51)
FLOOR_COLOR = (20, 27, 40)
FLOOR_ALT = (22, 30, 44)
DOOR_COLOR = (52, 64, 85)
LOCKED_COLOR = (127, 29, 29)
TEXT = (226, 232, 240)
MUTED = (148, 163, 184)
FAINT = (90, 104, 125)
CLOSED_TINT = (59, 130, 246, 95)
OPEN_TINT = (245, 158, 11, 120)
RISK_TINT = (168, 85, 247, 55)
TRAP_TINT = (220, 38, 38, 120)
CURRENT = (250, 204, 21)
NEXT = (241, 245, 249)
PATH = (251, 146, 60)
START_COLOR = (34, 197, 94)
GOAL_COLOR = (239, 68, 68)
SAFE_COLOR = (34, 197, 94)
TRAP_COLOR = (239, 68, 68)
ITEM_STYLE = {
    ITEM_KEY: ("K", (250, 204, 21)),
    ITEM_GOLD: ("$", (245, 158, 11)),
    ITEM_GEM: ("$", (56, 189, 248)),
    ITEM_ENERGY: ("+", (52, 211, 153)),
}
KEYS_TO_ALGORITHMS = {pygame.K_1: "bfs", pygame.K_2: "dfs", pygame.K_3: "greedy", pygame.K_4: "astar"}

_fonts = {}


def font(size, bold=False):
    if (size, bold) not in _fonts:
        _fonts[(size, bold)] = pygame.font.Font(None, size)
        _fonts[(size, bold)].set_bold(bold)
    return _fonts[(size, bold)]


def text(surface, words, size, color, position, bold=False, anchor="topleft"):
    image = font(size, bold).render(str(words), True, color)
    rect = image.get_rect(**{anchor: position})
    surface.blit(image, rect)
    return rect


def tint(surface, rect, rgba):
    layer = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
    layer.fill(rgba)
    surface.blit(layer, rect.topleft)


def item_position(vault, kind):
    for position, item in vault.items.items():
        if item == kind:
            return position
    return None


# ---------------------------------------------------------------------------
# The viewer
# ---------------------------------------------------------------------------
class Viewer:
    def __init__(self, options):
        self.vault = Vault() if options.seed is None else Vault(seed=options.seed)
        self.algorithm = BY_KEY[options.algorithm]
        self.start = options.start or self.vault.start
        self.goal = options.goal or item_position(self.vault, ITEM_KEY)
        self.through_doors = options.doors
        self.risky = options.risky
        self.show_traps = options.traps
        self.energy = options.energy
        self.cells_used = options.no_cells
        self.show_numbers = options.numbers
        self.playing = False
        self.speed = 12.0                       # expansions per second
        self.detector = TrapDetector(self.vault)
        self._trap_cache = {}
        self.width = self.vault.width * TILE + PANEL
        self.height = TOP + self.vault.height * TILE + BOTTOM
        self.restart()

    # ---------------- search control ----------------
    def graph(self):
        extra = (lambda tile: RISK_COST if self.vault.is_restricted(*tile) else 0.0) if self.risky else None
        return GridGraph(self.vault, through_locked_doors=self.through_doors, extra_cost=extra)

    def restart(self):
        self.brain = GlassBrain(self.algorithm, self.graph(), self.start, self.goal)
        self.progress = 0.0

    def update(self, seconds):
        if not self.playing:
            return
        self.progress += seconds * self.speed
        while self.progress >= 1.0 and not self.brain.finished:
            self.brain.step()
            self.progress -= 1.0
        if self.brain.finished:
            self.playing = False

    # ---------------- Trap Detector ----------------
    def items_for_traps(self):
        if not self.cells_used:
            return dict(self.vault.items)
        return {t: k for t, k in self.vault.items.items() if k != ITEM_ENERGY}

    def traps(self):
        """(trap tiles, verdict for each move from the start, plan) for the current settings."""
        key = (self.start, self.energy, self.cells_used)
        if key not in self._trap_cache:
            items = self.items_for_traps()
            tiles = self.detector.trap_tiles(self.energy, items=items, reachable_from=self.start)
            moves = self.detector.check_moves(self.start, self.energy, items=items)
            plan = self.detector.find_plan(self.start, self.energy, items=items)
            self._trap_cache[key] = (tiles, moves, plan)
        return self._trap_cache[key]

    # ---------------- input ----------------
    def handle(self, event):
        if event.type == pygame.KEYDOWN:
            key = event.key
            if key == pygame.K_ESCAPE:
                return False
            if key == pygame.K_SPACE:
                if self.brain.finished:
                    self.restart()
                self.playing = not self.playing
            elif key in (pygame.K_RIGHT, pygame.K_s):
                self.playing = False
                self.brain.step()
            elif key == pygame.K_f:
                self.brain.run_to_end()
            elif key == pygame.K_r:
                self.restart()
            elif key in KEYS_TO_ALGORITHMS:
                self.algorithm = BY_KEY[KEYS_TO_ALGORITHMS[key]]
                self.restart()
            elif key in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
                self.speed = min(240.0, self.speed * 1.5)
            elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
                self.speed = max(1.0, self.speed / 1.5)
            elif key == pygame.K_d:
                self.through_doors = not self.through_doors
                self.restart()
            elif key == pygame.K_w:
                self.risky = not self.risky
                self.restart()
            elif key == pygame.K_n:
                self.show_numbers = not self.show_numbers
            elif key == pygame.K_t:
                self.show_traps = not self.show_traps
            elif key == pygame.K_LEFTBRACKET:
                self.energy = max(1.0, self.energy - 2.0)
            elif key == pygame.K_RIGHTBRACKET:
                self.energy = min(100.0, self.energy + 2.0)
            elif key == pygame.K_c:
                self.cells_used = not self.cells_used
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
            tile = ((event.pos[0]) // TILE, (event.pos[1] - TOP) // TILE)
            if tile in self.graph():
                if event.button == 1:
                    self.start = tile
                else:
                    self.goal = tile
                self.restart()
        return True

    # ---------------- drawing ----------------
    def tile_rect(self, tile):
        return pygame.Rect(tile[0] * TILE, TOP + tile[1] * TILE, TILE, TILE)

    def center(self, tile):
        return self.tile_rect(tile).center

    def draw(self, screen):
        screen.fill(BACKGROUND)
        view = self.brain.view(limit=ROWS_SHOWN)
        full = self.brain.view()
        self.draw_map(screen)
        if self.risky:
            for tile in self.graph().nodes:
                if self.vault.is_restricted(*tile):
                    tint(screen, self.tile_rect(tile), RISK_TINT)
        for tile in full.closed:
            tint(screen, self.tile_rect(tile), CLOSED_TINT)
        for entry in full.frontier:
            if not entry.stale:
                tint(screen, self.tile_rect(entry.tile), OPEN_TINT)
        if self.show_traps:
            self.draw_traps(screen)
        if self.show_numbers:
            for number, tile in enumerate(full.closed, start=1):
                text(screen, number, 15, TEXT, self.center(tile), anchor="center")
        self.draw_items(screen)
        if view.path:
            for tile in view.path:
                pygame.draw.circle(screen, PATH, self.center(tile), 5)
        if view.current is not None:
            pygame.draw.rect(screen, CURRENT, self.tile_rect(view.current), 3, border_radius=4)
        if view.next_tile is not None and not view.finished:
            pygame.draw.circle(screen, NEXT, self.center(view.next_tile), TILE // 2 - 4, 2)
        self.draw_marker(screen, self.start, "S", START_COLOR)
        self.draw_marker(screen, self.goal, "G", GOAL_COLOR)
        self.draw_title(screen, view)
        self.draw_panel(screen, view)
        self.draw_help(screen)

    def draw_map(self, screen):
        for y in range(self.vault.height):
            for x in range(self.vault.width):
                symbol = self.vault.tile_at(x, y)
                rect = self.tile_rect((x, y))
                if symbol == WALL:
                    color = WALL_COLOR
                elif symbol == LOCKED_DOOR:
                    color = LOCKED_COLOR
                elif symbol in (DOOR, OPEN_DOOR):
                    color = DOOR_COLOR
                else:
                    color = FLOOR_COLOR if (x + y) % 2 else FLOOR_ALT
                pygame.draw.rect(screen, color, rect)
        exit_rect = self.tile_rect(self.vault.exit_pos).inflate(-6, -6)
        pygame.draw.rect(screen, START_COLOR, exit_rect, 2, border_radius=4)
        text(screen, "EXIT", 13, START_COLOR, exit_rect.center, anchor="center")

    def draw_items(self, screen):
        for tile, kind in self.vault.items.items():
            if kind == ITEM_ENERGY and self.cells_used:
                continue
            symbol, color = ITEM_STYLE.get(kind, ("?", TEXT))
            text(screen, symbol, 26, color, self.center(tile), bold=True, anchor="center")

    def draw_marker(self, screen, tile, letter, color):
        pygame.draw.circle(screen, color, self.center(tile), TILE // 2 - 6)
        text(screen, letter, 20, BACKGROUND, self.center(tile), bold=True, anchor="center")

    def draw_traps(self, screen):
        tiles, moves, _plan = self.traps()
        for tile in tiles:
            tint(screen, self.tile_rect(tile), TRAP_TINT)
        offsets = {"UP": (0, -1), "DOWN": (0, 1), "LEFT": (-1, 0), "RIGHT": (1, 0)}
        for name, (dx, dy) in offsets.items():
            verdict = moves.get(name)
            if verdict not in (SAFE, TRAP, WIN):
                continue
            rect = self.tile_rect((self.start[0] + dx, self.start[1] + dy)).inflate(-8, -8)
            color = TRAP_COLOR if verdict == TRAP else SAFE_COLOR
            pygame.draw.rect(screen, color, rect, 3, border_radius=4)

    def draw_title(self, screen, view):
        text(screen, "GlassBrain", 34, TEXT, (14, 12), bold=True)
        text(screen, view.algorithm, 34, PATH, (170, 12), bold=True)
        status = "finished" if view.finished else ("playing" if self.playing else "paused")
        details = [
            "expanded " + str(view.nodes_expanded),
            "open " + str(view.frontier_size),
            status,
            "speed " + str(int(self.speed)) + "/s",
        ]
        if self.through_doors:
            details.append("vault door allowed")
        if self.risky:
            details.append("risky rooms cost +" + str(int(RISK_COST)))
        text(screen, "   |   ".join(details), 20, MUTED, (14, 40))

    def draw_panel(self, screen, view):
        left = self.vault.width * TILE
        pygame.draw.rect(screen, PANEL_BG, (left, 0, PANEL, self.height))
        x = left + 18
        y = 14
        text(screen, "Open list", 28, TEXT, (x, y), bold=True)
        y += 26
        text(screen, "takes: " + view.rule, 20, MUTED, (x, y))
        y += 30
        columns = (x, x + 34, x + 140, x + 212, x + 276)
        for heading, cx in zip(("#", "tile", "g", "h", "f"), columns):
            text(screen, heading, 20, FAINT, (cx, y), bold=True)
        y += 22
        rows_top = y
        upcoming = None if view.finished else view.next_tile
        for number, entry in enumerate(view.frontier, start=1):
            color = FAINT if entry.stale else (NEXT if entry.tile == upcoming else TEXT)
            values = (number, entry.tile, fmt(entry.g), fmt(entry.h), fmt(entry.f))
            for value, cx in zip(values, columns):
                text(screen, value, 20, color, (cx, y))
            if entry.stale:
                pygame.draw.line(screen, FAINT, (x, y + 7), (x + 320, y + 7), 1)
            if entry.tile == upcoming:
                pygame.draw.rect(screen, NEXT, (x - 6, y - 3, 340, 20), 1, border_radius=3)
            y += 21
        y = rows_top + ROWS_SHOWN * 21 + 2
        if view.frontier_size > len(view.frontier):
            text(screen, "... " + str(view.frontier_size - len(view.frontier)) + " more", 18, FAINT, (x, y))
        y += 22
        if view.finished:
            if view.path:
                summary = "path: " + str(len(view.path) - 1) + " steps, cost " + fmt(view.path_cost)
            else:
                summary = "no path exists"
            text(screen, summary, 22, PATH, (x, y), bold=True)
        y += 28
        self.draw_trap_summary(screen, x, y)

    def draw_trap_summary(self, screen, x, y):
        text(screen, "Trap Detector", 24, TEXT, (x, y), bold=True)
        y += 22
        if not self.show_traps:
            text(screen, "press T to show", 18, FAINT, (x, y))
            return
        tiles, moves, plan = self.traps()
        cells = "used up" if self.cells_used else "still there"
        text(screen, "energy " + fmt(self.energy) + ", cells " + cells, 18, MUTED, (x, y))
        y += 18
        text(screen, str(len(tiles)) + " trap tiles", 18, TRAP_COLOR if tiles else SAFE_COLOR, (x, y))
        y += 18
        if plan:
            words = " > ".join(step.action for step in plan)
            text(screen, "plan from S: " + words, 18, SAFE_COLOR, (x, y))
        else:
            text(screen, "from S: the heist is already lost", 18, TRAP_COLOR, (x, y))

    def draw_help(self, screen):
        y = self.height - BOTTOM + 8
        line1 = ("SPACE play/pause   RIGHT step   F finish   R restart   1-4 algorithm   "
                 "+/- speed   N numbers   ESC quit")
        line2 = ("left click: start   right click: goal   D vault door   W risky rooms   "
                 "T traps   [ ] energy   C cells")
        text(screen, line1, 18, FAINT, (14, y))
        text(screen, line2, 18, FAINT, (14, y + 18))


def fmt(number):
    if number is None:
        return "-"
    number = float(number)
    return str(int(number)) if number == int(number) else ("%.2f" % number).rstrip("0")


def tile_argument(value):
    x, y = value.split(",")
    return (int(x), int(y))


def main():
    parser = argparse.ArgumentParser(description="GlassBrain: watch the searches think.")
    parser.add_argument("--algorithm", choices=sorted(BY_KEY), default="astar")
    parser.add_argument("--seed", type=int, help="a generated vault (default: the demo vault)")
    parser.add_argument("--start", type=tile_argument, help="start tile, e.g. 2,13")
    parser.add_argument("--goal", type=tile_argument, help="goal tile, e.g. 26,14")
    parser.add_argument("--doors", action="store_true", help="allow the locked vault door")
    parser.add_argument("--risky", action="store_true", help="restricted rooms cost extra")
    parser.add_argument("--numbers", action="store_true", help="show expansion numbers")
    parser.add_argument("--traps", action="store_true", help="show the Trap Detector overlay")
    parser.add_argument("--energy", type=float, default=30.0, help="energy for the Trap Detector")
    parser.add_argument("--no-cells", action="store_true", help="pretend the energy cells are used up")
    parser.add_argument("--steps", type=int, default=0, help="expand this many tiles before showing")
    parser.add_argument("--finish", action="store_true", help="run the search to the end first")
    parser.add_argument("--screenshot", help="save a picture to this file and quit")
    options = parser.parse_args()

    if options.screenshot:
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    viewer = Viewer(options)
    for _ in range(options.steps):
        viewer.brain.step()
    if options.finish:
        viewer.brain.run_to_end()

    screen = pygame.display.set_mode((viewer.width, viewer.height))
    pygame.display.set_caption("COUNTERPLAY - GlassBrain")

    if options.screenshot:
        viewer.draw(screen)
        pygame.image.save(screen, options.screenshot)
        print("saved", options.screenshot)
        pygame.quit()
        return

    clock = pygame.time.Clock()
    running = True
    while running:
        seconds = clock.tick(60) / 1000.0
        for event in pygame.event.get():
            if event.type == pygame.QUIT or not viewer.handle(event):
                running = False
        viewer.update(seconds)
        viewer.draw(screen)
        pygame.display.flip()
    pygame.quit()


if __name__ == "__main__":
    main()
