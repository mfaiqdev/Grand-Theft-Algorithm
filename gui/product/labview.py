"""
labview.py - The AI & DSA Lab draws its vaults with the campaign's board.

The Lab screens (Human vs AI, AI vs AI, Algorithm Race, the setup preview) were
written around gui.renderer.Renderer.  ComicRenderer is that same class with
ONE method replaced: draw_view.  Everything the screens and the tests rely on
(update, handle_events, announce, toggle_risk, the path / explored / frontier
tile lists) is inherited untouched, so the demonstrations behave exactly as
before.  Only the picture changes: peach floor, teal and pink blocks, the
cartoon thief and guards, the same beams.  No screen shows the old look.
A search is shown by its path alone; the tiles it expanded are not drawn.
"""

from types import SimpleNamespace

import pygame

from gui import hires
from gui.product import kit
from gui.product.board import Board, BOARD_X, BOARD_Y, BOARD_W, BOARD_H, TILE
from gui.renderer import Renderer
from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT
from heist.levels import level_for_seed, generated_paint

LAB_THIEF = "faiq"          # the picture used for the thief in the Lab


class LabLevel:
    """What the board needs to know about a vault that is not a campaign job."""
    dark = False
    pin = None

    def __init__(self, vault):
        self.seed = vault.seed or 0
        self.job = level_for_seed(vault.seed)        # a campaign map keeps its own paint
        self.width, self.height = vault.width, vault.height

    def wall_paint(self, x, y):
        if self.job is not None:
            return self.job.wall_paint(x, y)
        return generated_paint(x, y, self.seed, self.width, self.height)


class _LabSecurity:
    """The original security system, answering the campaign-only questions with "no"."""
    jam = 0
    smoke = None

    def __init__(self, security):
        self._security = security

    def __getattr__(self, name):
        return getattr(self._security, name)

    @staticmethod
    def is_stunned(_index):
        return False

    @staticmethod
    def is_napping(_index):
        return False

    @staticmethod
    def kind(_index):
        from heist.crew import GUARD_KINDS_BY_KEY
        return GUARD_KINDS_BY_KEY["regular"]


class _LabGame:
    """The original Game, seen the way the campaign board expects a game to look."""
    grace = 0
    decoy = None

    def __init__(self, game):
        self._game = game
        self.security = _LabSecurity(game.security)
        self.character = SimpleNamespace(key=LAB_THIEF)

    def __getattr__(self, name):
        return getattr(self._game, name)


def _canvas():
    return kit.remember("lab_canvas", lambda: hires.Layer((WINDOW_WIDTH, WINDOW_HEIGHT)))


class ComicRenderer(Renderer):
    def set_game(self, game):
        super().set_game(game)
        self.board = Board(LabLevel(game.vault), game.vault)
        self._seen = self._positions()
        self._before = dict(self._seen)
        self._since = 0.0

    def _positions(self):
        places = {"thief": self.game.thief.position}
        for index, guard in enumerate(self.game.security.guards):
            places[("guard", index)] = guard.position
        return places

    def handle_events(self, events):
        super().handle_events(events)
        self._before, self._seen = self._seen, self._positions()    # one tick has passed
        self._since = 0.0

    def update(self, dt):
        super().update(dt)
        self._since += dt
        self.board.update(dt)

    def draw_view(self, screen, rect, show_messages=True):
        """Draw the vault with the campaign board, scaled into 'rect'."""
        rect = pygame.Rect(rect)
        canvas = _canvas()
        board = self.board
        board.before = self._before
        board.route_colour = self.path_color
        overlay = None
        if self.show_risk and self.risk_overlay is not None:
            def overlay(surface):
                self.risk_overlay.update((WINDOW_WIDTH, WINDOW_HEIGHT), lambda x, y: pygame.Rect(
                    BOARD_X + x * TILE, BOARD_Y + y * TILE, TILE, TILE))
                self.risk_overlay.draw(surface)
        alpha = min(1.0, self._since / max(0.01, self.tick_seconds))
        # Only the path is drawn on the map.  What the search expanded stays in the
        # GlassBrain panel (the numbers and the MinHeap rows), where it cannot be
        # mistaken for a route.
        board.draw(canvas, _LabGame(self.game), alpha, self.time, route=list(self.path_tiles) or None,
                   overlay=overlay)
        view = canvas.subsurface((BOARD_X, BOARD_Y, BOARD_W, BOARD_H))
        if rect.size == view.get_size():
            screen.blit(view, rect.topleft)
        else:
            screen.blit(pygame.transform.smoothscale(view, rect.size), rect.topleft)
        pygame.draw.rect(screen, COLORS["ink"], rect, 3, border_radius=4)
        if show_messages:
            for row, (text, colour, _age) in enumerate(self.toasts[-3:]):
                kit.text(screen, text, 17, colour, (rect.centerx, rect.y + 22 + row * 24), family="comic", outline=kit.INK)
