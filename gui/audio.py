"""
audio.py - The one place that plays sound.

Screens never touch pygame.mixer themselves; they say what happened:

    audio.play("key_pickup")        a sound effect
    audio.set_music("heist")        which music should be playing
    audio.set_tension(2)            0 calm, 1 suspicious, 2 alarm (heist music only)

The heist music is three loops playing together (base, tension, alarm).  They
have the same tempo and chords, so fading the upper two in and out with the
alert level changes the mood without ever restarting the song.

Nothing here can crash the game: if there is no sound card, or a file is
missing, the call simply does nothing.  Sound is off until start() is called
(main.py does that), so the tests run silently.
"""

import os
import time

import pygame

from gui.theme import ASSET_DIR

SFX_DIR = os.path.join(ASSET_DIR, "audio", "sfx")
MUSIC_DIR = os.path.join(ASSET_DIR, "audio", "music")

MUSIC_SETS = {
    "menu": ("menu",),
    "story": ("story",),
    "comic": ("comic",),
    "heist": ("heist_base", "heist_tension", "heist_alarm"),
}
# How loud each heist layer is at alert level 0, 1 and 2
TENSION_MIX = {0: (1.0, 0.0, 0.0), 1: (0.9, 0.85, 0.0), 2: (0.7, 0.9, 1.0)}
LAYERS = 3                  # the most loops one piece of music has
FADE_SHARPNESS = 2.2        # how quickly music volumes follow their target
DUCK_LEVEL = 0.35           # music volume while a pause menu is open

# The shortest time between two plays of the same effect (seconds).  Anything
# not listed uses DEFAULT_GAP.  This stops sounds stacking into noise.
DEFAULT_GAP = 0.05
SOUND_GAPS = {"ui_hover": 0.04, "step_a": 0.08, "step_b": 0.08, "type_tick": 0.035,
              "spotted_camera": 0.8, "spotted_guard": 0.8, "restricted": 1.5,
              "door_denied": 0.5, "alert_alarm": 1.5, "alert_suspicious": 1.0,
              "alert_calm": 1.0, "whoosh": 0.15, "race_finish": 0.3}


class AudioManager:
    def __init__(self):
        self.enabled = False
        self.settings = None
        self.sounds = {}            # name -> Sound or None (None = could not load)
        self.last_played = {}       # name -> time
        self.music = None           # name of the current music set
        self.bank = 0               # two banks of channels, so old music can fade out
        self.volumes = [[0.0] * LAYERS, [0.0] * LAYERS]     # current volume per channel
        self.targets = [[0.0] * LAYERS, [0.0] * LAYERS]
        self.tension = 0
        self.ducked = False
        self.step_toggle = False

    # -- switching on and off --------------------------------------------------
    def start(self, settings):
        """Open the sound device.  Returns True if sound is available."""
        self.settings = settings
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(44100, -16, 2, 512)
            pygame.mixer.set_num_channels(24)
            pygame.mixer.set_reserved(LAYERS * 2)       # channels 0-5 belong to the music
            self.enabled = True
        except pygame.error:
            self.enabled = False
        if self.enabled and self.music is not None:     # music that was asked for before now
            wanted, self.music = self.music, None
            self.set_music(wanted)
        return self.enabled

    def stop(self):
        if self.enabled:
            try:
                pygame.mixer.stop()
            except pygame.error:
                pass
        self.enabled = False
        self.music = None

    # -- volumes ---------------------------------------------------------------
    def _setting(self, key, default):
        return self.settings.get(key) if self.settings is not None else default

    def sfx_volume(self):
        if self._setting("muted", False):
            return 0.0
        return self._setting("master_volume", 0.8) * self._setting("sfx_volume", 0.8)

    def music_volume(self):
        if self._setting("muted", False):
            return 0.0
        volume = self._setting("master_volume", 0.8) * self._setting("music_volume", 0.6)
        return volume * (DUCK_LEVEL if self.ducked else 1.0)

    # -- loading ---------------------------------------------------------------
    def _load(self, folder, name):
        key = (folder, name)
        if key not in self.sounds:
            sound = None
            for extension in (".ogg", ".wav"):
                path = os.path.join(folder, name + extension)
                if os.path.exists(path):
                    try:
                        sound = pygame.mixer.Sound(path)
                    except (pygame.error, OSError):
                        sound = None
                    break
            self.sounds[key] = sound
        return self.sounds[key]

    def preload(self):
        """Read every sound now, so nothing has to be loaded in the middle of the game."""
        if not self.enabled:
            return
        for folder in (SFX_DIR, MUSIC_DIR):
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                continue
            for name in names:
                if name.endswith((".ogg", ".wav")):
                    self._load(folder, os.path.splitext(name)[0])

    # -- sound effects -----------------------------------------------------------
    def play(self, name, volume=1.0):
        """Play an effect once.  Repeats inside its 'gap' are skipped."""
        if not self.enabled:
            return False
        now = time.monotonic()
        if now - self.last_played.get(name, -10.0) < SOUND_GAPS.get(name, DEFAULT_GAP):
            return False
        level = self.sfx_volume() * volume
        if level <= 0.001:
            return False
        sound = self._load(SFX_DIR, name)
        if sound is None:
            return False
        try:
            channel = sound.play()
            if channel is not None:
                channel.set_volume(min(1.0, level))
        except pygame.error:
            return False
        self.last_played[name] = now
        return True

    def step(self, volume=1.0):
        """A footstep; left and right foot sound slightly different."""
        self.step_toggle = not self.step_toggle
        self.play("step_a" if self.step_toggle else "step_b", volume)

    # -- music ---------------------------------------------------------------------
    def set_music(self, name):
        """Fade to another piece of music (None = silence)."""
        if name == self.music:
            return
        self.music = name
        if not self.enabled:
            return
        old = self.bank
        self.targets[old] = [0.0] * LAYERS                 # the old music fades away
        self.bank = 1 - self.bank
        self.volumes[self.bank] = [0.0] * LAYERS
        self.targets[self.bank] = [0.0] * LAYERS
        if name is None:
            return
        try:
            for layer, loop_name in enumerate(MUSIC_SETS[name]):
                sound = self._load(MUSIC_DIR, loop_name)
                channel = pygame.mixer.Channel(self.bank * LAYERS + layer)
                channel.stop()
                if sound is not None:
                    channel.set_volume(0.0)
                    channel.play(sound, loops=-1)
        except (pygame.error, KeyError):
            return
        self._aim()

    def set_tension(self, level):
        self.tension = max(0, min(2, int(level)))
        self._aim()

    def set_ducked(self, ducked):
        self.ducked = bool(ducked)

    def _aim(self):
        """Work out how loud each layer of the current music should be."""
        if self.music is None:
            return
        layers = len(MUSIC_SETS.get(self.music, ()))
        mix = TENSION_MIX[self.tension] if layers == LAYERS else (1.0, 0.0, 0.0)
        self.targets[self.bank] = [mix[i] if i < layers else 0.0 for i in range(LAYERS)]

    def update(self, dt):
        """Glide the music volumes toward their targets.  Call once per frame."""
        if not self.enabled:
            return
        overall = self.music_volume()
        blend = min(1.0, FADE_SHARPNESS * dt)
        try:
            for bank in (0, 1):
                for layer in range(LAYERS):
                    current = self.volumes[bank][layer]
                    current += (self.targets[bank][layer] - current) * blend
                    self.volumes[bank][layer] = current
                    channel = pygame.mixer.Channel(bank * LAYERS + layer)
                    if bank != self.bank and current < 0.01 and channel.get_busy():
                        channel.stop()                      # the old music has faded out
                    else:
                        channel.set_volume(min(1.0, current * overall))
        except pygame.error:
            self.enabled = False


audio = AudioManager()
