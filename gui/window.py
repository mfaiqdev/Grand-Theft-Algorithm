"""
window.py - Opens the game window so the picture stays sharp.

Every screen is drawn on one 1280 x 720 picture.  Two things used to make that
picture look soft on a laptop, and both are dealt with here before the window
is opened:

  1. Windows display scaling.  Most laptops run at 125 % or 150 %.  A program
     that does not tell Windows it understands that is drawn small and then
     stretched by Windows, which blurs every edge.  stay_sharp_on_windows()
     tells Windows, so one pixel of the game is one pixel of the screen.

  2. Stretching to a bigger window.  Pygame's SCALED mode only enlarges the
     picture by whole numbers (1x, 2x, 3x), so it is never smeared: on a
     1920 x 1080 screen the game is shown at its own size with a dark frame
     around it in fullscreen.  That is the default ("sharp").

     The setting "Fill the screen" trades that for size: the picture is
     stretched to the whole window with a smooth filter.  1280 x 720 does not
     go into 1920 x 1080 a whole number of times, so this is a little softer.

Nothing else in the game knows about any of this: mouse positions, the size of
the picture and vsync are handled by SCALED exactly as before.
"""

import os
import sys

import pygame

from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT


def stay_sharp_on_windows():
    """Ask Windows not to stretch the window (see 1 above).  Does nothing on other systems."""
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
    Set how SCALED enlarges the picture; call before the window is opened.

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


def open_window(fill_screen=False):
    """
    Open the game window.  SCALED keeps the 1280 x 720 picture and lets the
    window be resized; vsync keeps the motion smooth.  If the computer does not
    support that, fall back to a plain fixed-size window.
    """
    choose_scaling(fill_screen)
    size = (WINDOW_WIDTH, WINDOW_HEIGHT)
    try:
        return pygame.display.set_mode(size, pygame.SCALED | pygame.RESIZABLE, vsync=1)
    except pygame.error:
        return pygame.display.set_mode(size)
