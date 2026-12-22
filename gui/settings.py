"""
settings.py - The player's choices that are kept between launches:
volumes, mute, screen shake, and whether the story intro was already seen.

They are stored in user_settings.json next to main.py (not in git).  A missing
or damaged file is simply replaced by the defaults; saving never crashes the
game.  The environment variable GTA_SETTINGS_FILE can point somewhere else
(the tests use this so they never touch a real player's file).
"""

import json
import os

DEFAULTS = {
    "master_volume": 0.8,
    "music_volume": 0.6,
    "sfx_volume": 0.8,
    "muted": False,
    "screen_shake": True,
    "story_seen": False,
    "fullscreen": False,
    "reduced_effects": False,       # no screen flashes, no flicker, no pulsing beams
    "sharp_picture": True,          # draw on a 1920 x 1080 picture (gui/window.py, gui/hires.py)
    "fill_screen": False,           # plain window only: stretch the picture to the whole window (softer)
}
VOLUME_KEYS = ("master_volume", "music_volume", "sfx_volume")


def default_path():
    custom = os.environ.get("GTA_SETTINGS_FILE")
    if custom:
        return custom
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "user_settings.json")


class Settings:
    def __init__(self, path=None):
        self.path = path or default_path()
        self.values = dict(DEFAULTS)
        self.load()

    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as file:
                stored = json.load(file)
        except (OSError, ValueError):
            return
        if not isinstance(stored, dict):
            return
        for key, default in DEFAULTS.items():
            value = stored.get(key, default)
            if isinstance(default, bool):
                self.values[key] = bool(value)
            elif isinstance(value, (int, float)) and not isinstance(value, bool):
                self.values[key] = max(0.0, min(1.0, float(value)))

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as file:
                json.dump(self.values, file, indent=2)
        except OSError:
            pass                    # a read-only folder must not stop the game

    def get(self, key):
        return self.values.get(key, DEFAULTS.get(key))

    def set(self, key, value, save=True):
        if key in VOLUME_KEYS:
            value = round(max(0.0, min(1.0, float(value))), 2)
        self.values[key] = value
        if save:
            self.save()
