"""
risk_overlay.py - Colour the vault by the learned tile risk (press H).

The numbers come from the trained Random Forest in ml/ (the same model whose
report is in ml/reports).  This only READS the game: it never changes a rule,
and nothing here is trained.

    green   the model expects the thief to be fine here
    yellow  some danger
    red     the thief is probably seen or caught soon after stepping here

Guards and cameras move, so the picture is refreshed after the game ticks, at
most a few times a second.  The model takes a few seconds to load the first
time, so it loads in the background and the colours appear when it is ready.
"""

import threading
import time

import pygame

from gui import hires

from ai.controllers import load_risk_model, risk_model_available

MIN_SECONDS_BETWEEN_REFRESHES = 0.25
_loader = None


def start_loading():
    """Load the model in the background (once).  Returns False if it cannot exist."""
    global _loader
    if not risk_model_available():
        return False
    if _loader is None:
        _loader = threading.Thread(target=load_risk_model, daemon=True)
        _loader.start()
    return True


def model_if_ready():
    if _loader is None or _loader.is_alive():
        return None
    return load_risk_model()


def risk_color(risk):
    """green -> yellow -> red for a risk from 0 to 1, with its own see-through level."""
    risk = max(0.0, min(1.0, risk))
    if risk < 0.5:
        mix = risk / 0.5
        color = (int(60 + 195 * mix), int(210 + 10 * mix), int(110 - 60 * mix))
    else:
        mix = (risk - 0.5) / 0.5
        color = (255, int(220 - 160 * mix), int(50 + 10 * mix))
    return color + (int(55 + 115 * risk),)


class RiskOverlay:
    """The risk picture for ONE game."""

    def __init__(self, game):
        self.game = game
        self.risks = {}
        self.tick = None
        self.stamp = 0.0
        self.layer = None
        self.status = "loading"          # "loading", "ready" or "unavailable"

    def update(self, map_size, tile_rect):
        """Refresh the picture when the game has moved on.  tile_rect(x, y) -> pygame.Rect."""
        if not start_loading():
            self.status = "unavailable"
            return
        model = model_if_ready()
        if model is None:
            self.status = "loading" if _loader is not None and _loader.is_alive() else "unavailable"
            return
        self.status = "ready"
        game = self.game
        now = time.monotonic()
        if self.layer is not None and (game.tick == self.tick
                                       or now - self.stamp < MIN_SECONDS_BETWEEN_REFRESHES):
            return
        self.tick, self.stamp = game.tick, now
        self.risks = model.risk_map(game)
        layer = hires.Layer(map_size, pygame.SRCALPHA)
        for (x, y), risk in self.risks.items():
            pygame.draw.rect(layer, risk_color(risk), tile_rect(x, y).inflate(-2, -2))
        self.layer = layer

    def draw(self, surface):
        if self.layer is not None:
            surface.blit(self.layer, (0, 0))
