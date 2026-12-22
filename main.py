"""
GRAND THEFT ALGORITHM: Cache Me If You Can
==========================================
Run this file to start the game:

    python main.py

main.py only opens the window (gui/window.py and gui/hires.py keep the
picture sharp), switches the sound on and starts the App (gui/app.py).  The campaign screens live in gui/product/, the campaign rules in
heist/, the original screens (now the "AI & DSA Lab") in gui/screens/, and the
game rules in environment/.

The comic "The Career Plan" plays by itself the first time the game is
started.  After that it can be watched again from the home screen.
"""

import os
import sys

import pygame

from gui.app import App
from gui.audio import audio
from gui.settings import Settings
from gui.window import open_window, stay_sharp_on_windows

WINDOW_TITLE = "GRAND THEFT ALGORITHM - Cache Me If You Can"


def load_window_icon():
    """assets/icon.png as a picture, or None if it is not there (the icon is optional)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    try:
        return pygame.image.load(path)
    except (pygame.error, FileNotFoundError):
        return None


def main():
    try:
        pygame.mixer.pre_init(44100, -16, 2, 512)   # a small buffer: sounds play without delay
    except pygame.error:
        pass
    stay_sharp_on_windows()                     # before the window exists, or Windows stretches it
    pygame.init()
    settings = Settings()
    screen, present = open_window(settings, WINDOW_TITLE, load_window_icon())
    app = App(screen, settings, present)
    audio.start(app.settings)                   # no sound card? the game simply stays silent
    audio.preload()
    app.start_product()                         # the campaign home screen
    if not app.settings.get("story_seen"):
        app.show_comic()                        # first launch: tell the story once
    app.run()
    audio.stop()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
