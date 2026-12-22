"""
window.py - Opens the game window so the picture stays sharp.

Every position in the game is written for a 1280 x 720 picture.  Shown on a
1920 x 1080 laptop screen that picture has to be enlarged, and an enlarged
picture is soft: every letter is smeared over more pixels than it was drawn
with.  Three things are done about it here.

  1. Sharp picture (the default on screens 900 pixels high or more).
     The game is drawn on a 1920 x 1080 picture instead: gui/hires.py lets the
     same drawing code paint 1.5 times larger, so the text, the buttons and
     the figures have the pixels they need.  The graphics card then fits that
     picture to the window (SharpWindow below).  In fullscreen on a
     1920 x 1080 screen one pixel of the picture is one pixel of the screen.

  2. Windows display scaling.  Most laptops run at 125 % or 150 %.  A program
     that does not tell Windows it understands that is drawn small and then
     stretched by Windows, which blurs everything.  stay_sharp_on_windows()
     tells Windows.

  3. The plain window (small screens, "Sharp picture" switched off in
     Settings, or a computer where the sharp window cannot be opened).
     The 1280 x 720 picture is shown by Pygame's SCALED mode and only enlarged
     by whole numbers, so it is never smeared.  "fill_screen" in the settings
     file stretches it to the whole window with a smooth filter instead.

open_window() returns the surface every screen draws on and the function that
puts a finished picture on the screen.  Nothing else in the game knows which
of the two windows it got.
"""

import os
import sys

import pygame

from gui import hires
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

SHARP_SCALE = 1.5           # the sharp picture is 1920 x 1080
SHARP_FROM_HEIGHT = 900     # screens lower than this gain nothing from it
_sharp = None               # the SharpWindow, when that is how the game was opened


def stay_sharp_on_windows():
    """Ask Windows not to stretch the window (see 2 above).  Does nothing on other systems."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)      # Windows 8.1 and later: per monitor
        except (AttributeError, OSError):
            ctypes.windll.user32.SetProcessDPIAware()           # older Windows
        return True
    except (ImportError, AttributeError, OSError):
        return False                                            # the game still runs, only softer


def choose_scaling(fill_screen):
    """
    Set how the plain window enlarges the picture; call before it is opened.

    Pygame reads two names from the environment when it creates the window:
    SDL_RENDER_SCALE_QUALITY picks the filter, and SDL_HINT_RENDER_SCALE_QUALITY
    (Pygame's own switch) allows sizes that are not whole multiples.
    """
    if fill_screen:
        os.environ["SDL_HINT_RENDER_SCALE_QUALITY"] = "1"
        os.environ["SDL_RENDER_SCALE_QUALITY"] = "linear"
    else:
        os.environ.pop("SDL_HINT_RENDER_SCALE_QUALITY", None)
        os.environ["SDL_RENDER_SCALE_QUALITY"] = "nearest"


def screen_size():
    """The size of the screen in real pixels, or None if it cannot be asked."""
    try:
        return pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError, AttributeError):
        return None


class SharpWindow:
    """
    A window whose picture is 1920 x 1080.

    'canvas' is the Layer the game draws on (1280 x 720 game pixels, really 1.5
    times larger).  present() hands it to the graphics card as a texture, and
    the card fits it to the window, whatever size the window has: the same size
    in fullscreen on a 1920 x 1080 screen, a little smaller in a window.  The
    card also reports the mouse in the picture's own pixels (logical_size).
    """

    def __init__(self, title, icon=None, fullscreen=False):
        from pygame._sdl2 import video              # Pygame's access to the graphics card
        os.environ["SDL_RENDER_SCALE_QUALITY"] = "linear"       # smooth when the window is not 1920 x 1080
        real = (round(WINDOW_WIDTH * SHARP_SCALE), round(WINDOW_HEIGHT * SHARP_SCALE))
        screen = screen_size() or real
        fit = min(1.0, screen[0] * 0.9 / real[0], screen[1] * 0.84 / real[1])       # room for the title bar
        self.window = video.Window(title, size=(int(real[0] * fit), int(real[1] * fit)), resizable=True)
        try:
            if icon is not None:
                self.window.set_icon(icon)
            try:
                self.renderer = video.Renderer(self.window, vsync=True)
            except (RuntimeError, pygame.error):    # no vsync on this card: the clock keeps the pace
                self.renderer = video.Renderer(self.window)
            self.renderer.logical_size = real
            self.texture = video.Texture(self.renderer, real, streaming=True)
        except (RuntimeError, pygame.error):
            self.window.destroy()                   # half a window is worse than the plain one
            raise
        self.fullscreen = False
        hires.set_scale(SHARP_SCALE)
        self.canvas = hires.Layer((WINDOW_WIDTH, WINDOW_HEIGHT))
        if fullscreen:
            self.toggle_fullscreen()

    def present(self):
        self.texture.update(self.canvas)
        self.renderer.clear()
        self.texture.draw()
        self.renderer.present()

    def toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        if self.fullscreen:
            self.window.set_fullscreen(True)        # the whole screen, at the screen's own resolution
        else:
            self.window.set_windowed()


def open_window(settings=None, title="", icon=None):
    """
    Open the game window.  Returns (surface, present): the surface every screen
    draws on, and the function that shows a finished picture.
    """
    global _sharp
    get = settings.get if settings is not None else (lambda _key: None)
    screen = screen_size()
    wanted = get("sharp_picture") is not False and os.environ.get("SDL_VIDEODRIVER") != "dummy"
    if wanted and screen is not None and screen[1] >= SHARP_FROM_HEIGHT:
        try:
            _sharp = SharpWindow(title, icon, fullscreen=bool(get("fullscreen")))
            return _sharp.canvas, _sharp.present
        except (ImportError, AttributeError, RuntimeError, OSError, pygame.error):
            _sharp = None                           # no driver for it, or an old Pygame: the plain window
            hires.set_scale(1.0)
    return open_plain_window(bool(get("fill_screen")), title, icon, bool(get("fullscreen"))), pygame.display.flip


def open_plain_window(fill_screen=False, title="", icon=None, fullscreen=False):
    """The 1280 x 720 window (see 3 above).  SCALED lets it be resized; vsync keeps the motion smooth."""
    choose_scaling(fill_screen)
    if icon is not None:
        pygame.display.set_icon(icon)
    if title:
        pygame.display.set_caption(title)
    size = (WINDOW_WIDTH, WINDOW_HEIGHT)
    try:
        surface = pygame.display.set_mode(size, pygame.SCALED | pygame.RESIZABLE, vsync=1)
    except pygame.error:
        surface = pygame.display.set_mode(size)
    if fullscreen:
        toggle_fullscreen()
    return surface


def toggle_fullscreen():
    """F11 and the Fullscreen switch in Settings, for whichever window is open."""
    try:
        if _sharp is not None:
            _sharp.toggle_fullscreen()
        else:
            pygame.display.toggle_fullscreen()
    except pygame.error:
        pass
