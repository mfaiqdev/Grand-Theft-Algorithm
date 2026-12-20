"""
COUNTERPLAY: Where AI Takes on AI
=================================
Run this file to start the game:

    python main.py

main.py only opens the window and starts the App (gui/app.py).  The screens
live in gui/screens/, and the game rules live in environment/.
"""

import os
import sys

import pygame

from gui.app import App
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT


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
    pygame.init()
    load_window_icon()
    pygame.display.set_caption("COUNTERPLAY - Where AI Takes on AI")
    screen = create_window()
    App(screen).run()
    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
