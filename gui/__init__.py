"""
gui package - everything the player sees and hears (Pygame).

    app.py        switches between screens, runs the main loop, plays the wipes
    screens/      one file per screen
    renderer.py   draws a vault as an isometric world, in depth order, with light
    iso.py        grid -> isometric picture: projection, boxes, walls, furniture, styles
    sprites.py    the characters and items, drawn by code
    backdrop.py   the midnight city behind the menus
    comic.py      the artwork of the story introduction
    hud.py        the in-mission display shared by the three modes
    panels.py     Sentinel, GlassBrain and Trap Detector panels
    menu.py       pause and mission-end pop-ups
    widgets.py    buttons, sliders, panels, bars
    fx.py         glows, gradients, particles, screen shake, easing
    theme.py      window size, colours, fonts
    audio.py      the one place that plays sound
    soundlab.py   builds every sound and music loop (not needed to play)
    settings.py   volumes and other choices kept between launches

Nothing in this package changes a game rule: it reads the game and shows it.
"""
