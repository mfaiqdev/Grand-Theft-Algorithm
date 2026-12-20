"""
GRAND THEFT ALGORITHM: Cache Me If You Can
==========================================
Run this file to start the game:

    python main.py

main.py only opens the window, switches the sound on and starts the App
(gui/app.py).  The screens live in gui/screens/, and the game rules live in
environment/.

The comic-book introduction plays by itself the first time the game is
started.  After that it can be watched again with "Story" on the title screen.
"""

import os
import sys

import pygame

from gui.app import App
from gui.audio import audio
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT

WINDOW_TITLE = "GRAND THEFT ALGORITHM - Cache Me If You Can"


def load_window_icon():
    """Use assets/icon.png as the window icon if it exists."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "icon.png")
    try:
        pygame.display.set_icon(pygame.image.load(path))
    except (pygame.error, FileNotFoundError):
        pass                                    # the icon is optional


def create_window():
    """
    Open the game window.  SCALED lets the window be resized (the picture
    scales to fit) and vsync keeps the motion smooth.  If the computer does not
    support that, fall back to a plain fixed-size window.
    """
    size = (WINDOW_WIDTH, WINDOW_HEIGHT)
    try:
        return pygame.display.set_mode(size, pygame.SCALED | pygame.RESIZABLE, vsync=1)
    except pygame.error:
        return pygame.display.set_mode(size)


def main():
    try:
        pygame.mixer.pre_init(44100, -16, 2, 512)   # a small buffer: sounds play without delay
    except pygame.error:
        pass
    pygame.init()
    load_window_icon()
    pygame.display.set_caption(WINDOW_TITLE)
    screen = create_window()
    app = App(screen)
    audio.start(app.settings)                   # no sound card? the game simply stays silent
    audio.preload()
    if not app.settings.get("story_seen"):
        app.show_story()                        # first launch: tell the story once
    app.run()
    audio.stop()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
