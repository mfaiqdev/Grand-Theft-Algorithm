"""
board.py - Draws a campaign vault.

The picture is built in layers, back to front:

    floor        tiles, red restricted rooms, door rails, the exit pad
    beams        what cameras (purple) and guards (yellow, red when chasing)
                 can see.  The coloured tiles ARE the rule: the game's own
                 visible_tiles sets are drawn, nothing is estimated.
    items        key, loot, energy cells
    rows         for every row from top to bottom: its wall blocks, then the
                 people standing in that row.  Blocks are a little taller than
                 a tile, so someone behind a block is partly hidden by it and
                 someone in front overlaps it.  That gives the room its depth.
    effects      smoke, stun stars, thrown shoes, the wind-up mouse, pop-up words
    darkness     on the Blackout job everything is dark except near the thief
                 and inside torch and camera beams; in a power cut the thief
                 sees only itself, the guards, the cameras and their beams

Board never changes the game.  It only reads it.
"""

import math
import random

import pygame

from environment.security import MODE_CHASE, MODE_RETURN
from environment.vault import WALL, DOOR, LOCKED_DOOR, OPEN_DOOR, ITEM_KEY, ITEM_GOLD, ITEM_GEM, ITEM_ENERGY
from gui.product import kit

TILE = 40
BOARD_X, BOARD_Y = 80, 40
COLUMNS, ROWS = 28, 16
BOARD_W, BOARD_H = COLUMNS * TILE, ROWS * TILE
LIFT = 8                    # how far a block's top is raised above the floor

FLOOR = (247, 180, 130)
FLOOR_ALT = (243, 172, 122)
FLOOR_RED = (240, 128, 112)
FLOOR_RED_ALT = (235, 120, 106)
PAINTS = {      # top, side, shine
    "teal": ((28, 180, 142), (14, 116, 96), (126, 236, 202)),
    "pink": ((240, 104, 152), (178, 56, 104), (255, 176, 206)),
    "frame": ((78, 92, 152), (44, 52, 98), (128, 144, 204)),
}
ITEM_ART = {ITEM_KEY: "props/key", ITEM_GOLD: "props/gold", ITEM_GEM: "props/gem", ITEM_ENERGY: "props/energy"}
SHOT_ART = {"laibah": ("props/heel", "THAK!"), "sarah": ("props/pin", "BONK!"), "faiq": ("props/gum", "POP!")}
THIEF_HEIGHT = 56
GUARD_HEIGHT = 60
BEAM_CAMERA = (176, 112, 255)       # what a camera sees
BEAM_GUARD = (255, 222, 64)         # a guard's torch
BEAM_CHASE = (255, 72, 72)          # the torch of a guard that is chasing
THIEF_GLOW = 46                     # in a power cut the thief only sees itself (pixels)
GUARD_GLOW = 84                     # ...and about two tiles around every guard
CAMERA_GLOW = 40


def centre(tile):
    return (BOARD_X + tile[0] * TILE + TILE // 2, BOARD_Y + tile[1] * TILE + TILE // 2)


def tile_at(pixel):
    x = (pixel[0] - BOARD_X) // TILE
    y = (pixel[1] - BOARD_Y) // TILE
    return (x, y) if 0 <= x < COLUMNS and 0 <= y < ROWS else None


UNIFORM_HUES = (220.0, 300.0)       # the lavender shirt and the purple trousers and cap of the drawing


def dye_uniform(image, hue):
    """
    A copy of a guard picture with the uniform dyed to another hue (degrees).
    Only the uniform's own colours are touched: skin, shoes, torch, badge and
    the black face keep theirs.  Light and dark stay as drawn, so the shirt is
    still lighter than the trousers.  Without numpy the picture is returned as it is.
    """
    try:
        import numpy
        dyed = image.copy()
        pixels = pygame.surfarray.pixels3d(dyed)
    except (ImportError, pygame.error):
        return image
    colour = pixels.astype(numpy.float32) / 255.0
    red, green, blue = colour[..., 0], colour[..., 1], colour[..., 2]
    high, low = colour.max(axis=2), colour.min(axis=2)
    spread = high - low
    safe = numpy.where(spread == 0, 1.0, spread)
    old_hue = numpy.where(high == red, ((green - blue) / safe) % 6.0,
                          numpy.where(high == green, (blue - red) / safe + 2.0, (red - green) / safe + 4.0)) * 60.0
    strength = numpy.where(high == 0, 0.0, spread / numpy.where(high == 0, 1.0, high))
    uniform = (strength > 0.15) & (high > 0.12) & (old_hue >= UNIFORM_HUES[0]) & (old_hue <= UNIFORM_HUES[1])
    strength = numpy.minimum(1.0, strength * 1.7 + 0.12)       # bolder than the pale original, so kinds stand apart
    sector = (hue % 360.0) / 60.0
    part = sector - int(sector)
    p, q, t = high * (1 - strength), high * (1 - part * strength), high * (1 - (1 - part) * strength)
    new = [(high, t, p), (q, high, p), (p, high, t), (p, q, high), (t, p, high), (high, p, q)][int(sector) % 6]
    for channel in range(3):
        pixels[..., channel] = numpy.where(uniform, numpy.clip(new[channel] * 255.0, 0, 255),
                                           pixels[..., channel]).astype(pixels.dtype)
    del pixels
    return dyed


def reshape(image, shape):
    """
    A copy of a picture with a different physique.  'shape' is a list of
    (how far down, how wide) points; every row of the picture is widened or
    narrowed about the middle by the width found between the two nearest points.
    """
    width, height = image.get_size()
    widest = max(factor for _where, factor in shape)
    canvas = pygame.Surface((int(width * widest) + 2, height), pygame.SRCALPHA)
    for y in range(height):
        where = y / float(max(1, height - 1))
        factor = shape[-1][1]
        for (top, top_factor), (bottom, bottom_factor) in zip(shape, shape[1:]):
            if top <= where <= bottom:
                factor = top_factor + (bottom_factor - top_factor) * (where - top) / max(1e-6, bottom - top)
                break
        row = pygame.transform.smoothscale(image.subsurface((0, y, width, 1)), (max(1, int(width * factor)), 1))
        canvas.blit(row, ((canvas.get_width() - row.get_width()) // 2, y))
    box = canvas.get_bounding_rect()
    return canvas.subsurface((box.x, 0, max(1, box.width), height)).copy()


def guard_picture(name, kind, flip=False, height=GUARD_HEIGHT):
    """A guard picture for his kind: its own uniform colour and its own build
    (the heavy one wide, the runner tall and thin, the new boy small)."""
    def build():
        image = kit.picture(name, int(height * kind.tall), flip)
        if kind.uniform is not None:
            image = dye_uniform(image, kind.uniform)
        if kind.shape:
            return reshape(image, kind.shape)       # a real belly, real thin legs, real shoulders
        if kind.wide == 1.0:
            return image
        return pygame.transform.smoothscale(image, (int(image.get_width() * kind.wide), image.get_height()))
    return kit.remember(("guard_build", name, kind.key, flip, height), build)


def mix(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


class Board:
    def __init__(self, level, vault):
        self.level = level
        self.effects = []
        self.before = {}            # who stood where before the last tick
        self.facing = {}            # last left/right direction of each actor
        self.moving = {}
        self.floor = self._build_floor(vault)
        self.rows = [self._build_row(vault, y) for y in range(ROWS)]
        self.light = None
        self.route_colour = kit.MINT    # the Lab's race gives every searcher its own colour

    # -- static layers --------------------------------------------------------------
    def _build_floor(self, vault):
        image = pygame.Surface((BOARD_W, BOARD_H))
        speck = random.Random(self.level.seed)
        for y in range(ROWS):
            for x in range(COLUMNS):
                red = vault.is_restricted(x, y)
                even = (x + y) % 2 == 0
                colour = (FLOOR_RED if even else FLOOR_RED_ALT) if red else (FLOOR if even else FLOOR_ALT)
                rect = pygame.Rect(x * TILE, y * TILE, TILE, TILE)
                pygame.draw.rect(image, colour, rect)
                if speck.random() < 0.3:
                    dot = (rect.x + speck.randint(6, 32), rect.y + speck.randint(6, 32))
                    pygame.draw.circle(image, tuple(max(0, c - 22) for c in colour), dot, 2)
        for y in range(ROWS):
            for x in range(COLUMNS):
                if vault.grid[y][x] in (DOOR, LOCKED_DOOR, OPEN_DOOR):
                    self._draw_rail(image, vault, x, y)
        for pair in getattr(self.level, "vents", ()):          # grates in the floor
            for (vx, vy) in pair:
                grate = pygame.Rect(vx * TILE + 4, vy * TILE + 4, TILE - 8, TILE - 8)
                pygame.draw.rect(image, (44, 36, 56), grate, border_radius=6)
                for slat in range(4):
                    pygame.draw.rect(image, (112, 104, 128), (grate.x + 4, grate.y + 5 + slat * 7, grate.width - 8, 3),
                                     border_radius=2)
                pygame.draw.rect(image, kit.INK, grate, 3, border_radius=6)
        ex, ey = vault.exit_pos
        pad = pygame.Rect(ex * TILE + 3, ey * TILE + 3, TILE - 6, TILE - 6)
        pygame.draw.rect(image, (22, 70, 66), pad, border_radius=7)
        pygame.draw.rect(image, kit.INK, pad, 2, border_radius=7)
        kit.text(image, ">>>", 13, kit.MINT, (pad.centerx, pad.y + 10))
        kit.text(image, "EXIT", 12, kit.MINT, (pad.centerx, pad.y + 24))
        return image

    @staticmethod
    def _door_is_sideways(vault, x, y):
        """True when the walls are left and right of the door (you walk up or down through it)."""
        return vault.grid[y][x - 1] == WALL and vault.grid[y][x + 1] == WALL

    def _draw_rail(self, image, vault, x, y):
        if self._door_is_sideways(vault, x, y):
            rail = pygame.Rect(x * TILE + 2, y * TILE + 13, TILE - 4, 14)
        else:
            rail = pygame.Rect(x * TILE + 13, y * TILE + 2, 14, TILE - 4)
        pygame.draw.rect(image, (52, 60, 110), rail, border_radius=5)
        pygame.draw.rect(image, kit.INK, rail, 2, border_radius=5)
        pygame.draw.circle(image, kit.YELLOW, rail.center, 3)

    def _build_row(self, vault, y):
        strip = pygame.Surface((BOARD_W, TILE + LIFT), pygame.SRCALPHA)
        for x in range(COLUMNS):
            if vault.grid[y][x] != WALL:
                continue
            top, side, shine = PAINTS[self.level.wall_paint(x, y)]
            block = pygame.Rect(x * TILE, 0, TILE, TILE + LIFT)
            pygame.draw.rect(strip, side, block, border_radius=8)
            face = pygame.Rect(x * TILE, 0, TILE, TILE)
            pygame.draw.rect(strip, top, face, border_radius=8)
            pygame.draw.rect(strip, shine, (face.x + 6, face.y + 5, TILE - 16, 5), border_radius=3)
            pygame.draw.rect(strip, kit.INK, block, 2, border_radius=8)
            frame = self.level.wall_paint(x, y) == "frame"
            if frame and (x + y) % 4 == 1:
                pygame.draw.rect(strip, kit.YELLOW, (face.x + 12, face.y + 15, 16, 10), border_radius=5)
                pygame.draw.rect(strip, kit.INK, (face.x + 12, face.y + 15, 16, 10), 2, border_radius=5)
            elif not frame and (x * 7 + y * 3) % 5 == 0:
                gem = [(face.centerx, face.y + 12), (face.centerx + 7, face.centery),
                       (face.centerx, face.bottom - 12), (face.centerx - 7, face.centery)]
                pygame.draw.polygon(strip, shine, gem)
        return strip

    # -- movement between ticks -------------------------------------------------------
    def snap(self, game, rival=None):
        """Call just before game.step(): remembers where everybody stands."""
        self.before = {"thief": game.thief.position}
        for index, guard in enumerate(game.security.guards):
            self.before[("guard", index)] = guard.position
        if rival is not None:
            self.before["rival"] = rival.thief.position

    def _place(self, who, now, alpha):
        old = self.before.get(who, now)
        if abs(old[0] - now[0]) + abs(old[1] - now[1]) > 2:
            old = now
        self.moving[who] = old != now
        if now[0] != old[0]:
            self.facing[who] = now[0] > old[0]
        spot = mix(old, now, min(1.0, alpha))
        return (BOARD_X + spot[0] * TILE + TILE // 2, BOARD_Y + spot[1] * TILE + TILE - 3)

    # -- effects ------------------------------------------------------------------------
    def say(self, words, tile, colour=kit.YELLOW, size=26):
        self.effects.append({"kind": "word", "text": words, "at": centre(tile), "age": 0.0,
                             "life": 1.0, "colour": colour, "size": size})

    def ring(self, tile, colour, reach=220, life=0.7):
        self.effects.append({"kind": "ring", "at": centre(tile), "age": 0.0, "life": life,
                             "colour": colour, "reach": reach})

    def burst(self, tile, colour, count=10):
        rng = random.Random()
        for _spark in range(count):
            angle = rng.uniform(0, math.tau)
            self.effects.append({"kind": "spark", "at": centre(tile), "age": 0.0, "life": 0.5,
                                 "colour": colour, "angle": angle, "speed": rng.uniform(40, 120)})

    def throw(self, art, start, end, word):
        self.effects.append({"kind": "throw", "art": art, "from": centre(start), "to": centre(end),
                             "age": 0.0, "life": 0.22, "word": word, "tile": end})

    def run_mouse(self, start, end):
        self.effects.append({"kind": "throw", "art": "props/mouse", "from": centre(start),
                             "to": centre(end), "age": 0.0, "life": 0.9, "word": "SQUEAK!", "tile": end})

    def flash(self, colour, life=0.35):
        if kit.reduced:
            return
        self.effects.append({"kind": "flash", "age": 0.0, "life": life, "colour": colour})

    def show(self, effect, thief_key):
        """Turn one entry of HeistGame.effects into pictures."""
        kind = effect["kind"]
        if kind == "move":
            art, word = SHOT_ART.get(thief_key, SHOT_ART["faiq"])
            for target in effect["targets"]:
                self.throw(art, effect["from"], target, word)
        elif kind == "mouse_run":
            self.run_mouse(effect["from"], effect["to"])
        elif kind == "smoke":
            self.say("KHAK KHAK!", effect["at"], kit.CREAM)
        elif kind == "jammer":
            self.ring(effect["at"], kit.BLUE, 520, 1.0)
            self.say("CAMERAS OFFLINE", effect["at"], kit.BLUE, 22)
        elif kind == "emp":
            self.ring(effect["at"], kit.BLUE, 700, 0.9)
            self.ring(effect["at"], kit.WHITE, 500, 0.7)
            self.flash((180, 220, 255), 0.25)
            self.say("SYSTEM FREEZE", effect["at"], kit.BLUE, 22)
        elif kind == "drink":
            self.burst(effect["at"], kit.GREEN, 14)
            self.say("+45", effect["at"], kit.GREEN)
        elif kind == "id":
            self.ring(effect["at"], kit.GREEN, 420, 0.8)
            self.say("ACCESS GRANTED", effect["at"], kit.GREEN, 22)
        elif kind == "uv":
            self.ring(effect["at"], kit.PURPLE, 420, 0.8)
            self.say("UV ON", effect["at"], kit.PURPLE, 22)
        elif kind == "decoy":
            self.ring(effect["at"], kit.BLUE, 300, 0.6)
            self.say("OVER HERE!", effect["at"], kit.BLUE)
        elif kind == "vent":
            for end in (effect["from"], effect["to"]):
                self.burst(end, kit.CREAM, 10)
                self.ring(end, kit.CREAM, 70, 0.4)
            self.say("WHOOSH!", effect["to"], kit.CREAM)
        elif kind == "backup":
            self.ring(effect["at"], kit.PINK, 360, 0.7)
            self.say("BACKUP! BACKUP!", effect["at"], kit.PINK, 22)
        elif kind == "pin_open":
            self.burst(effect["at"], kit.YELLOW, 16)
            self.say("CRACKED!", effect["at"], kit.GREEN)
        elif kind == "pin_wrong":
            self.say("WRONG!", effect["at"], kit.RED)

    def update(self, dt):
        current, self.effects = self.effects, []
        for effect in current:
            effect["age"] += dt
            if effect["age"] < effect["life"]:
                self.effects.append(effect)
            elif effect["kind"] == "throw":         # it landed
                self.say(effect["word"], effect["tile"], kit.YELLOW)
                self.burst(effect["tile"], kit.YELLOW, 8)

    # -- drawing --------------------------------------------------------------------------
    def draw(self, surface, game, alpha, time, route=None, rival=None, cursor=None, power_cut=0.0,
             overlay=None, brain=None):
        """power_cut: 0 = lights on ... 1 = a power cut in full darkness."""
        darkness = 1.0 if self.level.dark else power_cut
        surface.blit(self.floor, (BOARD_X, BOARD_Y))
        self._draw_locks(surface, game, time)
        self._draw_beams(surface, game, time)
        if overlay is not None:
            overlay(surface)                        # the risk heat map, under the people
        if darkness < 0.02:
            if brain:
                self._draw_brain(surface, *brain)
            if route:
                self._draw_route(surface, route, time)
        if cursor is not None:
            rect = pygame.Rect(BOARD_X + cursor[0] * TILE, BOARD_Y + cursor[1] * TILE, TILE, TILE)
            pygame.draw.rect(surface, kit.WHITE, rect.inflate(-4, -4), 2, border_radius=8)
        self._draw_items(surface, game, time)
        people = self._people(game, alpha, time, rival)
        for y in range(ROWS):
            surface.blit(self.rows[y], (BOARD_X, BOARD_Y + y * TILE - LIFT))
            for row, draw in people:
                if row == y:
                    draw(surface)
        self._draw_smoke(surface, game, time)
        if game.security.smoke is not None:         # keep "you are here" readable inside the cloud
            self._marker(surface, self._place("thief", game.thief.position, alpha), time)
        if darkness >= 0.02:
            self._draw_darkness(surface, game, alpha, darkness, spotlight=self.level.dark)
            if brain:                               # A* does not need the lights on
                self._draw_brain(surface, *brain)
            if route:
                self._draw_route(surface, route, time)
        self._draw_effects(surface)

    def _draw_locks(self, surface, game, time):
        """Red = needs the key.  Orange with a countdown = shut by security, opens by itself."""
        for (x, y) in game.vault.locked_doors:
            rect = pygame.Rect(BOARD_X + x * TILE + 2, BOARD_Y + y * TILE + 2, TILE - 4, TILE - 4)
            ticks = game.relocked_doors.get((x, y), 0)
            pygame.draw.rect(surface, kit.INK, rect.move(0, 3), border_radius=8)
            pygame.draw.rect(surface, kit.ORANGE if ticks else kit.RED, rect, border_radius=8)
            pygame.draw.rect(surface, kit.INK, rect, 2, border_radius=8)
            if ticks:
                kit.text(surface, f"{ticks / 8.0:.1f}", 15, kit.INK, rect.center, family="comic")
                kit.text(surface, "LOCKDOWN", 11, kit.ORANGE, (rect.centerx, rect.y - 6), outline=kit.INK)
            else:
                lock = kit.picture("props/padlock", 22)
                surface.blit(lock, lock.get_rect(center=rect.center))
                if self.level.pin and tuple(self.level.pin["door"]) == (x, y):
                    kit.text(surface, "PIN", 11, kit.CREAM, (rect.centerx, rect.y - 6), outline=kit.INK)
        for (x, y), ticks in game.door_cooldowns.items():      # just reopened: cannot be shut yet
            cx, cy = centre((x, y))
            share = ticks / 40.0
            pygame.draw.arc(surface, kit.GREEN, (cx - 15, cy - 15, 30, 30), 0, math.tau * share, 4)

    def _draw_beams(self, surface, game, time):
        """What every camera and guard sees: a bright fill with a brighter rim."""
        veil = kit.remember("beam_layer", lambda: pygame.Surface((BOARD_W, BOARD_H), pygame.SRCALPHA))
        veil.fill((0, 0, 0, 0))
        pulse = 0 if kit.reduced else int(14 * math.sin(time * 5))
        groups = [(BEAM_CAMERA, camera.visible_tiles) for camera in game.security.cameras]
        groups += [(BEAM_CHASE if guard.mode == MODE_CHASE else BEAM_GUARD, guard.visible_tiles)
                   for guard in game.security.guards]
        for colour, tiles in groups:
            fill = colour + (150 + pulse,)
            for (x, y) in tiles:
                pygame.draw.rect(veil, fill, (x * TILE, y * TILE, TILE, TILE))
        for colour, tiles in groups:
            rim = tuple(min(255, part + 45) for part in colour) + (255,)
            for (x, y) in tiles:
                left, top, right, bottom = x * TILE, y * TILE, x * TILE + TILE - 1, y * TILE + TILE - 1
                if (x, y - 1) not in tiles:
                    pygame.draw.line(veil, rim, (left, top + 1), (right, top + 1), 3)
                if (x, y + 1) not in tiles:
                    pygame.draw.line(veil, rim, (left, bottom - 1), (right, bottom - 1), 3)
                if (x - 1, y) not in tiles:
                    pygame.draw.line(veil, rim, (left + 1, top), (left + 1, bottom), 3)
                if (x + 1, y) not in tiles:
                    pygame.draw.line(veil, rim, (right - 1, top), (right - 1, bottom), 3)
        surface.blit(veil, (BOARD_X, BOARD_Y))

    def _draw_brain(self, surface, closed, frontier):
        """GlassBrain: every tile A* expanded (filled dot) and its frontier (ring)."""
        for index, tile in enumerate(closed):
            cx, cy = centre(tile)
            newest = index >= len(closed) - 3
            pygame.draw.circle(surface, kit.INK, (cx, cy), 7)
            pygame.draw.circle(surface, kit.WHITE if newest else (90, 200, 235), (cx, cy), 5)
        for tile in frontier:
            cx, cy = centre(tile)
            pygame.draw.circle(surface, kit.INK, (cx, cy), 9, 4)
            pygame.draw.circle(surface, kit.YELLOW, (cx, cy), 8, 2)

    def _draw_route(self, surface, route, time):
        points = [centre(tile) for tile in route]
        for index in range(len(points) - 1):
            a, b = points[index], points[index + 1]
            for dash in range(4):
                t = ((dash + (time * 3) % 1) / 4)
                x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                pygame.draw.circle(surface, kit.INK, (x, y), 5)
                pygame.draw.circle(surface, self.route_colour, (x, y), 3)
        if points:
            pygame.draw.circle(surface, self.route_colour, points[-1], 15 + int(3 * math.sin(time * 6)), 3)

    def _draw_items(self, surface, game, time):
        for (x, y), kind in game.vault.items.items():
            image = kit.picture(ITEM_ART[kind], 30)
            cx, cy = centre((x, y))
            bob = int(3 * math.sin(time * 3 + x))
            pygame.draw.ellipse(surface, (150, 96, 70), (cx - 11, cy + 11, 22, 7))
            surface.blit(image, image.get_rect(center=(cx, cy - 2 + bob)))
        if game.thief.has_loot:
            ex, ey = centre(game.vault.exit_pos)
            pygame.draw.circle(surface, kit.MINT, (ex, ey), 22 + int(4 * math.sin(time * 5)), 3)

    def _people(self, game, alpha, time, rival):
        people = []
        key = game.character.key
        frame = int(time * 10) % 3
        for index, camera in enumerate(game.security.cameras):
            people.append((camera.y, self._camera_drawer(game, camera)))
        for index, guard in enumerate(game.security.guards):
            who = ("guard", index)
            feet = self._place(who, guard.position, alpha)
            people.append((guard.y, self._guard_drawer(game, index, guard, feet, frame, time)))
        if rival is not None and not rival.is_over():
            feet = self._place("rival", rival.thief.position, alpha)
            people.append((rival.thief.y, self._rival_drawer(key, feet, frame)))
        if game.decoy is not None:
            people.append((game.decoy[0][1], self._decoy_drawer(key, game.decoy, time)))
        feet = self._place("thief", game.thief.position, alpha)
        people.append((game.thief.y, self._thief_drawer(game, key, feet, frame, time)))
        return people

    def _thief_drawer(self, game, key, feet, frame, time):
        moving = self.moving.get("thief", False)
        flip = not self.facing.get("thief", True)
        image = kit.picture(f"crew/{key}_walk{frame if moving else 1}", THIEF_HEIGHT, flip)
        blink = game.grace > 0 and int(time * 12) % 2 == 0

        def draw(surface):
            pygame.draw.ellipse(surface, (120, 76, 60), (feet[0] - 15, feet[1] - 6, 30, 10))
            if not blink:
                surface.blit(image, image.get_rect(midbottom=(feet[0], feet[1] + (0 if moving else int(math.sin(time * 4) * 1.5)))))
            self._marker(surface, feet, time)
        return draw

    @staticmethod
    def _marker(surface, feet, time):
        """The white arrow above the thief: "this one is you"."""
        tip = (feet[0], feet[1] - THIEF_HEIGHT - 8 + int(math.sin(time * 5) * 2))
        pygame.draw.polygon(surface, kit.INK, [(tip[0] - 8, tip[1] - 9), (tip[0] + 8, tip[1] - 9), (tip[0], tip[1] + 3)])
        pygame.draw.polygon(surface, kit.WHITE, [(tip[0] - 5, tip[1] - 7), (tip[0] + 5, tip[1] - 7), (tip[0], tip[1])])

    def _decoy_drawer(self, key, decoy, time):
        """The hologram: a flickering blue copy of the thief."""
        def build():
            ghost = kit.picture(f"crew/{key}_walk1", THIEF_HEIGHT).copy()
            ghost.fill((110, 220, 255, 190), special_flags=pygame.BLEND_RGBA_MULT)
            return ghost
        image = kit.remember(("decoy", key), build)
        cx, cy = centre(decoy[0])

        def draw(surface):
            if int(time * 18) % 5:
                surface.blit(image, image.get_rect(midbottom=(cx, cy + TILE // 2 - 3)))
            pygame.draw.ellipse(surface, kit.BLUE, (cx - 18, cy + 8, 36, 12), 3)
        return draw

    def _rival_drawer(self, key, feet, frame):
        def build():
            ghost = kit.picture("crew/faiq_walk1", THIEF_HEIGHT).copy()
            ghost.fill((90, 170, 255, 150), special_flags=pygame.BLEND_RGBA_MULT)
            return ghost
        image = kit.remember("rival_ghost", build)

        def draw(surface):
            surface.blit(image, image.get_rect(midbottom=feet))
            kit.text(surface, "AI", 13, kit.BLUE, (feet[0], feet[1] - THIEF_HEIGHT - 6), outline=kit.INK)
        return draw

    def _guard_drawer(self, game, index, guard, feet, frame, time):
        who = ("guard", index)
        stunned = game.security.is_stunned(index)
        napping = game.security.is_napping(index)
        kind = game.security.kind(index)
        flip = not self.facing.get(who, guard.facing[0] >= 0)
        if stunned:
            image = guard_picture(f"guard/dazed{int(time * 8) % 3}", kind, flip)
        else:
            image = guard_picture(f"guard/walk{frame if self.moving.get(who) and not napping else 0}", kind, flip)

        def draw(surface):
            pygame.draw.ellipse(surface, (120, 76, 60), (feet[0] - 17, feet[1] - 6, 34, 11))
            surface.blit(image, image.get_rect(midbottom=feet))
            top = (feet[0], feet[1] - image.get_height() - 10)
            if kind.key != "regular":            # a badge says which sort of guard this is
                spot = (feet[0] + 20, feet[1] - image.get_height() + 6)
                pygame.draw.circle(surface, kit.INK, spot, 10)
                pygame.draw.circle(surface, kind.colour, spot, 8)
                kit.text(surface, kind.badge, 12, kit.INK, spot)
            if kind.calls_backup and not stunned:        # the nervous one sweats
                for drop in range(2):
                    fall = (time * 1.6 + drop * 0.5) % 1.0
                    side = -15 if drop == 0 else 15
                    centre_x, centre_y = feet[0] + side, feet[1] - image.get_height() + 12 + fall * 14
                    pygame.draw.circle(surface, kit.INK, (centre_x, centre_y), 4)
                    pygame.draw.circle(surface, (150, 214, 255), (centre_x, centre_y), 3)
            if napping:
                for z in range(3):
                    rise = (time * 0.8 + z * 0.33) % 1.0
                    kit.text(surface, "Z", 14 + z * 4, kit.CREAM, (top[0] + 10 + z * 8, top[1] + 12 - rise * 26),
                             family="comic", outline=kit.INK)
            elif stunned:
                for spin in range(3):
                    angle = time * 6 + spin * math.tau / 3
                    kit.star(surface, (top[0] + math.cos(angle) * 14, top[1] + 8 + math.sin(angle) * 5), 6, kit.YELLOW)
                seconds = game.security.stun[index] / 8.0
                kit.text(surface, f"{seconds:.1f}s", 14, kit.CREAM, (top[0], top[1] - 10), outline=kit.INK)
            elif guard.mode == MODE_CHASE:
                kit.text(surface, "!", 30, kit.RED, (top[0], top[1] + int(math.sin(time * 14) * 2)), family="comic", outline=kit.INK)
            elif guard.mode == MODE_RETURN:
                kit.text(surface, "?", 24, kit.CREAM, top, family="comic", outline=kit.INK)
        return draw

    def _camera_drawer(self, game, camera):
        jammed = game.security.jam > 0
        fx, fy = camera.facing
        image = kit.picture("props/camera", 30, flip=fx > 0)
        if fy:
            image = kit.remember(("camera_turn", fy), lambda: pygame.transform.rotate(
                kit.picture("props/camera", 30), 90 if fy > 0 else -90))
        cx, cy = centre(camera.position)

        def draw(surface):
            surface.blit(image, image.get_rect(center=(cx, cy - 6)))
            if jammed:
                pygame.draw.line(surface, kit.RED, (cx - 12, cy - 18), (cx + 12, cy + 6), 5)
                pygame.draw.line(surface, kit.RED, (cx + 12, cy - 18), (cx - 12, cy + 6), 5)
        return draw

    def _draw_smoke(self, surface, game, time):
        smoke = game.security.smoke
        if smoke is None:
            return
        (sx, sy), radius, ticks = smoke
        puff = kit.remember("smoke_puff", lambda: self._puff())
        fade = min(1.0, ticks / 6.0)
        rng = random.Random(7)
        for _cloud in range(26):
            dx, dy = rng.uniform(-radius - 0.3, radius + 0.3), rng.uniform(-radius - 0.3, radius + 0.3)
            wobble = math.sin(time * 2 + dx * 3) * 5
            cx, cy = centre((sx, sy))
            puff.set_alpha(int(125 * fade))
            surface.blit(puff, puff.get_rect(center=(cx + dx * TILE + wobble, cy + dy * TILE - wobble)))

    @staticmethod
    def _puff():
        image = pygame.Surface((76, 76), pygame.SRCALPHA)
        pygame.draw.circle(image, (60, 40, 70), (38, 38), 37)
        pygame.draw.circle(image, (236, 226, 232), (38, 38), 34)
        pygame.draw.circle(image, (255, 250, 252), (30, 30), 18)
        return image

    @staticmethod
    def _lamp(radius):
        """A round patch of light that is cut out of the darkness."""
        def build():
            lamp = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
            for ring in range(radius, 0, -3):
                level = int(250 * (1 - ring / float(radius)) ** 0.7)
                pygame.draw.circle(lamp, (0, 0, 0, level), (radius, radius), ring)
            return lamp
        return kit.remember(("lamp", radius), build)

    def _draw_darkness(self, surface, game, alpha, amount, spotlight):
        """
        Cover the vault in darkness and cut the lights out of it.

        spotlight=True   the Blackout job: the thief carries a light
        spotlight=False  a power cut: the thief sees only itself, the guards
                         with a little floor around them, the cameras, and
                         whatever their beams fall on
        'amount' fades the darkness in and out (0 = lights on, 1 = pitch dark).
        """
        dark = kit.remember("dark_layer", lambda: pygame.Surface((BOARD_W, BOARD_H), pygame.SRCALPHA))
        dark.fill((8, 6, 22, int(253 * amount)))

        def light(feet, radius, lift=20):
            lamp = self._lamp(radius)
            dark.blit(lamp, (feet[0] - BOARD_X - radius, feet[1] - BOARD_Y - radius - lift),
                      special_flags=pygame.BLEND_RGBA_SUB)

        light(self._place("thief", game.thief.position, alpha), 180 if spotlight else THIEF_GLOW)
        lit = set()
        for watcher in list(game.security.cameras) + list(game.security.guards):
            lit |= watcher.visible_tiles
        for (x, y) in lit:
            dark.fill((0, 0, 0, 205), (x * TILE, y * TILE, TILE, TILE), special_flags=pygame.BLEND_RGBA_SUB)
        for index, guard in enumerate(game.security.guards):
            light(self._place(("guard", index), guard.position, alpha), GUARD_GLOW)
        for camera in game.security.cameras:
            light(centre(camera.position), CAMERA_GLOW, lift=6)
        if spotlight:
            ex, ey = game.vault.exit_pos
            dark.fill((0, 0, 0, 120), (ex * TILE, ey * TILE, TILE, TILE), special_flags=pygame.BLEND_RGBA_SUB)
        surface.blit(dark, (BOARD_X, BOARD_Y))

    def _draw_effects(self, surface):
        for effect in self.effects:
            t = effect["age"] / effect["life"]
            kind = effect["kind"]
            if kind == "word":
                x, y = effect["at"]
                grow = min(1.0, t * 6)
                kit.text(surface, effect["text"], int(effect["size"] * (0.6 + 0.4 * grow)), effect["colour"],
                         (x, y - 34 - t * 26), family="comic", outline=kit.INK)
            elif kind == "ring":
                radius = int(effect["reach"] * t) + 6
                pygame.draw.circle(surface, effect["colour"], effect["at"], radius, max(1, int(6 * (1 - t))))
            elif kind == "spark":
                x = effect["at"][0] + math.cos(effect["angle"]) * effect["speed"] * t
                y = effect["at"][1] + math.sin(effect["angle"]) * effect["speed"] * t
                kit.star(surface, (x, y), max(2, int(7 * (1 - t))), effect["colour"])
            elif kind == "throw":
                x, y = mix(effect["from"], effect["to"], t)
                image = kit.picture(effect["art"], 26)
                surface.blit(image, image.get_rect(center=(x, y - 14 - math.sin(t * math.pi) * 18)))
            elif kind == "flash":
                veil = kit.remember("flash_layer", lambda: pygame.Surface((BOARD_W, BOARD_H)))
                veil.fill(effect["colour"])
                veil.set_alpha(int(170 * (1 - t)))
                surface.blit(veil, (BOARD_X, BOARD_Y))
