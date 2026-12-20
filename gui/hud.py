"""
hud.py - Pieces of the in-mission display that several screens share.

Every number shown here is read from the real game at the moment of drawing:

    draw_objective_chain   KEY > DOOR > LOOT > EXIT, lit as far as the thief got
    draw_energy            the energy bar
    draw_stat              one "LABEL / value" cell
    draw_portrait          a framed picture of the thief, a guard or the Security AI
    GameWatcher            turns what changed in a game into sounds
"""

import math

import pygame

from environment.game import (
    ALERT_CALM, ALERT_SUSPICIOUS, ALERT_ALARM,
    EVENT_KEY_COLLECTED, EVENT_DOOR_UNLOCKED, EVENT_DOOR_LOCKED,
    EVENT_LOOT_COLLECTED, EVENT_ENERGY_COLLECTED, EVENT_ENTERED_RESTRICTED,
    EVENT_SPOTTED_BY_CAMERA, EVENT_SPOTTED_BY_GUARD, EVENT_NEED_LOOT,
    EVENT_ESCAPED, EVENT_CAUGHT, EVENT_EXHAUSTED, EVENT_TIMEOUT,
)
from gui import fx, sprites
from gui.audio import audio
from gui.theme import COLORS, WINDOW_WIDTH, WINDOW_HEIGHT, get_font, draw_text, mix_colors
from gui.widgets import draw_bar, energy_color

EVENT_SOUNDS = {
    EVENT_KEY_COLLECTED: "key_pickup",
    EVENT_DOOR_UNLOCKED: "door_unlock",
    EVENT_DOOR_LOCKED: "door_denied",
    EVENT_LOOT_COLLECTED: "loot_pickup",
    EVENT_ENERGY_COLLECTED: "energy_pickup",
    EVENT_ENTERED_RESTRICTED: "restricted",
    EVENT_SPOTTED_BY_CAMERA: "spotted_camera",
    EVENT_SPOTTED_BY_GUARD: "spotted_guard",
    EVENT_NEED_LOOT: "door_denied",
    EVENT_ESCAPED: "win",
    EVENT_CAUGHT: "caught",
    EVENT_EXHAUSTED: "fail",
    EVENT_TIMEOUT: "fail",
}
ALERT_SOUNDS = {ALERT_CALM: "alert_calm", ALERT_SUSPICIOUS: "alert_suspicious",
                ALERT_ALARM: "alert_alarm"}

STEPS = (("KEY", "gold"), ("DOOR", "red"), ("LOOT", "gold"), ("EXIT", "green"))


def hud_background():
    """The dark backdrop behind the mission screens (painted once)."""
    def build():
        picture = pygame.Surface((WINDOW_WIDTH, WINDOW_HEIGHT))
        picture.blit(fx.vertical_gradient((WINDOW_WIDTH, WINDOW_HEIGHT), (9, 13, 24), (5, 7, 14)),
                     (0, 0))
        for x in range(0, WINDOW_WIDTH, 32):
            pygame.draw.line(picture, (12, 17, 30), (x, 0), (x, WINDOW_HEIGHT))
        for y in range(0, WINDOW_HEIGHT, 32):
            pygame.draw.line(picture, (12, 17, 30), (0, y), (WINDOW_WIDTH, y))
        picture.blit(fx.vignette((WINDOW_WIDTH, WINDOW_HEIGHT), 120), (0, 0))
        return picture
    return fx.remember(("hud_background",), build)


def _step_icon(surface, index, center, lit):
    """The little picture inside one step of the objective chain."""
    cx, cy = center
    if index == 0:
        picture = sprites.item("key", 22)
    elif index == 1:
        picture = sprites.item("padlock", 22)
    elif index == 2:
        picture = sprites.item("gold", 22)
    else:
        color = COLORS["green"] if lit else COLORS["dim"]
        pygame.draw.lines(surface, color, False, [(cx - 6, cy - 6), (cx, cy), (cx - 6, cy + 6)], 3)
        pygame.draw.lines(surface, color, False, [(cx + 1, cy - 6), (cx + 7, cy), (cx + 1, cy + 6)], 3)
        return
    if not lit:
        picture = fx.remember(("dim_icon", index), lambda: fx.tinted(picture, (110, 120, 150)))
    surface.blit(picture, picture.get_rect(center=center))


def draw_objective_chain(surface, rect, progress, clock, compact=False):
    """
    Four linked steps.  'progress' is how many are done (0-4), straight from
    environment.mission.objective_progress(game).
    """
    rect = pygame.Rect(rect)
    radius = 13 if compact else 16
    left = rect.x + radius + 2
    gap = (rect.width - 2 * radius - 4) / 3.0
    cy = rect.y + radius + 1
    for index in range(3):                                   # the links
        start = (left + gap * index + radius, cy)
        end = (left + gap * (index + 1) - radius, cy)
        done = index < progress - 0
        pygame.draw.line(surface, COLORS["accent"] if index < progress else (34, 46, 68),
                         start, end, 3 if done else 2)
    for index, (name, color_name) in enumerate(STEPS):
        center = (int(left + gap * index), cy)
        done = index < progress
        current = index == progress
        color = COLORS[color_name]
        if current:
            beat = 0.5 + 0.5 * math.sin(clock * 5)
            fx.blit_glow(surface, center, radius + 12, color, int(60 + 60 * beat))
        pygame.draw.circle(surface, mix_colors((14, 20, 32), color, 0.28 if done or current else 0.0),
                           center, radius)
        pygame.draw.circle(surface, color if (done or current) else (40, 54, 80), center, radius, 2)
        _step_icon(surface, index, center, done or current)
        if done:                                             # a small tick
            mark = (center[0] + radius - 4, center[1] - radius + 4)
            pygame.draw.circle(surface, COLORS["green"], mark, 6)
            pygame.draw.lines(surface, COLORS["ink"], False,
                              [(mark[0] - 3, mark[1]), (mark[0] - 1, mark[1] + 2),
                               (mark[0] + 3, mark[1] - 2)], 2)
        if not compact:
            draw_text(surface, name, get_font(10, True),
                      color if current else (COLORS["muted"] if done else COLORS["dim"]),
                      (center[0], cy + radius + 3), "midtop")


def draw_energy(surface, rect, energy, max_energy):
    rect = pygame.Rect(rect)
    ratio = energy / max_energy if max_energy else 0
    draw_text(surface, "ENERGY", get_font(11, True), COLORS["muted"], (rect.x, rect.centery),
              "midleft")
    bar = pygame.Rect(rect.x + 60, rect.centery - 6, rect.width - 104, 12)
    draw_bar(surface, bar, ratio, energy_color(ratio), segments=10)
    draw_text(surface, str(int(energy + 0.999)), get_font(16, True), COLORS["text"],
              (rect.right, rect.centery), "midright")


def draw_stat(surface, rect, label, value, color=None):
    """A small cell: a quiet label above a bold value."""
    rect = pygame.Rect(rect)
    pygame.draw.rect(surface, (14, 20, 32), rect, border_radius=4)
    pygame.draw.rect(surface, (30, 40, 60), rect, 1, border_radius=4)
    draw_text(surface, label.upper(), get_font(10, True), COLORS["muted"], (rect.x + 8, rect.y + 5),
              max_width=rect.width - 12)
    draw_text(surface, str(value), get_font(16, True), color or COLORS["text"],
              (rect.x + 8, rect.y + 17), max_width=rect.width - 12)


def draw_stats(surface, rect, cells):
    """A row of draw_stat cells.  cells = [(label, value) or (label, value, colour)]."""
    rect = pygame.Rect(rect)
    gap = 6
    width = (rect.width - gap * (len(cells) - 1)) // len(cells)
    for index, cell in enumerate(cells):
        box = (rect.x + index * (width + gap), rect.y, width, rect.height)
        draw_stat(surface, box, cell[0], cell[1], cell[2] if len(cell) > 2 else None)


def draw_security_eye(surface, center, radius, clock, color=None):
    """The mark of the Security AI: a watchful lens."""
    color = color or COLORS["red"]
    cx, cy = center
    beat = 0.6 + 0.4 * math.sin(clock * 3)
    fx.blit_glow(surface, center, int(radius * 1.8), color, int(80 * beat))
    pygame.draw.circle(surface, (16, 10, 16), center, radius)
    pygame.draw.circle(surface, color, center, radius, 2)
    pygame.draw.circle(surface, mix_colors((40, 10, 14), color, 0.6), center, int(radius * 0.58))
    pupil = (cx + int(math.sin(clock * 0.9) * radius * 0.18), cy)
    pygame.draw.circle(surface, (255, 235, 235), pupil, max(2, int(radius * 0.22)))
    for angle in (0.6, 2.54, 3.74, 5.68):                    # four ticks around the lens
        ax, ay = math.cos(angle), math.sin(angle)
        pygame.draw.line(surface, color, (cx + ax * (radius + 3), cy + ay * (radius + 3)),
                         (cx + ax * (radius + 8), cy + ay * (radius + 8)), 2)


def draw_portrait(surface, rect, kind, clock, color=None, carrying=False, chasing=False):
    """A framed picture: 'thief', 'guard' or 'security'."""
    rect = pygame.Rect(rect)
    color = color or (COLORS["red"] if kind == "security" else COLORS["accent"])
    pygame.draw.rect(surface, mix_colors((10, 14, 24), color, 0.10), rect, border_radius=6)
    pygame.draw.rect(surface, mix_colors((10, 14, 24), color, 0.75), rect, 1, border_radius=6)
    if kind == "security":
        draw_security_eye(surface, rect.center, min(rect.width, rect.height) // 2 - 12, clock, color)
        return
    frame = int(clock * 5) % 4 if kind == "thief" else 0
    picture = sprites.character_icon(kind, rect.height - 6, facing=(0, 1), frame=frame,
                                     **({"carrying": carrying} if kind == "thief"
                                        else {"chasing": chasing}))
    old_clip = surface.get_clip()
    surface.set_clip(rect.clip(old_clip) if old_clip else rect)
    surface.blit(picture, picture.get_rect(midbottom=(rect.centerx, rect.bottom + 2)))
    surface.set_clip(old_clip)


def draw_iso_compass(surface, center, held=()):
    """
    Which way each movement key goes on the isometric map.  The grid's axes
    run along the diagonals of the screen, so W is up-right, D is down-right,
    S is down-left and A is up-left.  'held' lists the keys being pressed.
    """
    cx, cy = center
    reach_x, reach_y = 34, 17
    pygame.draw.polygon(surface, (12, 18, 30), [(cx, cy - reach_y - 6), (cx + reach_x + 12, cy),
                                                (cx, cy + reach_y + 6), (cx - reach_x - 12, cy)])
    pygame.draw.polygon(surface, (44, 58, 86), [(cx, cy - reach_y - 6), (cx + reach_x + 12, cy),
                                                (cx, cy + reach_y + 6), (cx - reach_x - 12, cy)], 1)
    for key, dx, dy in (("W", 1, -1), ("D", 1, 1), ("S", -1, 1), ("A", -1, -1)):
        lit = key in held
        color = COLORS["accent"] if lit else COLORS["muted"]
        tip = (cx + dx * reach_x * 0.5, cy + dy * reach_y * 0.5)
        pygame.draw.line(surface, color, (cx, cy), tip, 2)
        ax, ay = dx * 2.0, dy * 1.0                                # along the arrow
        length = math.hypot(ax, ay)
        ax, ay = ax / length, ay / length
        pygame.draw.polygon(surface, color, [
            (tip[0] + ax * 6, tip[1] + ay * 6),
            (tip[0] - ay * 4, tip[1] + ax * 4), (tip[0] + ay * 4, tip[1] - ax * 4)])
        box = pygame.Rect(0, 0, 18, 18)
        box.center = (cx + dx * (reach_x * 0.5 + 22), cy + dy * (reach_y * 0.5 + 15))
        pygame.draw.rect(surface, mix_colors((16, 22, 36), COLORS["accent"], 0.5 if lit else 0.0),
                         box, border_radius=3)
        pygame.draw.rect(surface, color, box, 1, border_radius=3)
        draw_text(surface, key, get_font(12, True), COLORS["text"], box.center, "center")


class GameWatcher:
    """
    Listens to one game and plays its sounds.  It never changes the game; it
    remembers what it saw last time and reacts to the difference.
    """

    def __init__(self, game, volume=1.0, footsteps=True, sounds=None):
        self.game = game
        self.volume = volume
        self.footsteps = footsteps
        self.sounds = dict(EVENT_SOUNDS)
        self.sounds.update(sounds or {})    # a screen may swap a sound (the race does)
        self.alert = game.alert_level
        self.position = game.thief.position
        self.relocked = set(game.relocked_doors)
        self.new_locks = []             # doors security has just locked (for the screen)

    def after_step(self, events):
        """Call after every game step with the events that step returned."""
        game = self.game
        for event in events:
            sound = self.sounds.get(event)
            if sound:
                audio.play(sound, self.volume)
        if self.footsteps and game.thief.position != self.position:
            audio.step(0.55 * self.volume)
        self.position = game.thief.position
        if game.alert_level != self.alert:
            audio.play(ALERT_SOUNDS[game.alert_level], self.volume)
            self.alert = game.alert_level
        locked_now = set(game.relocked_doors)
        self.new_locks = sorted(locked_now - self.relocked)
        if self.new_locks:
            audio.play("door_relock", self.volume)
        self.relocked = locked_now
        return self.new_locks
