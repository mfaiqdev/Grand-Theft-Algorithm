"""
soundlab.py - Builds every sound and music loop of the game from maths.

The game itself never runs this file: the finished audio is already saved in
assets/audio/.  It is kept so the team can change a sound and rebuild it:

    python -m gui.soundlab            # rebuild everything
    python -m gui.soundlab sfx        # only the sound effects
    python -m gui.soundlab music      # only the music loops

Everything is original: sine waves, noise and envelopes, written with numpy.
Files are saved as OGG when ffmpeg is installed, otherwise as WAV (the game
plays either).

Music is written in D minor.  The three "heist" loops share one tempo and one
chord progression, so the game can fade them in and out on top of each other
as the alert level changes.
"""

import os
import shutil
import subprocess
import sys
import wave

import numpy as np

RATE = 44100
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SFX_DIR = os.path.join(ROOT, "assets", "audio", "sfx")
MUSIC_DIR = os.path.join(ROOT, "assets", "audio", "music")
RNG = np.random.default_rng(1976)

# Note names -> frequencies (A4 = 440 Hz)
NOTE_INDEX = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3,
              "G": -2, "G#": -1, "A": 0, "A#": 1, "Bb": 1, "B": 2}


def hz(name):
    """hz("D4") -> 293.66"""
    letter, octave = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((NOTE_INDEX[letter] + (octave - 4) * 12) / 12)


# ---------------------------------------------------------------------------
# Building blocks
# ---------------------------------------------------------------------------
def seconds(duration):
    return np.arange(int(RATE * duration), dtype=np.float64) / RATE


def envelope(count, attack=0.005, release=0.05, curve=1.0):
    """Fade in over 'attack' seconds and out over 'release' seconds."""
    shape = np.ones(count)
    a = min(count, max(1, int(attack * RATE)))
    r = min(count, max(1, int(release * RATE)))
    shape[:a] *= np.linspace(0, 1, a)
    shape[-r:] *= np.linspace(1, 0, r) ** curve
    return shape


def decay(count, half_life):
    """An exponential fade: half as loud every 'half_life' seconds."""
    return 0.5 ** (np.arange(count) / (half_life * RATE))


def sweep(start, end, duration, curve=1.0):
    """A sine wave gliding from one frequency to another."""
    t = seconds(duration)
    amount = (t / max(duration, 1e-6)) ** curve
    frequency = start + (end - start) * amount
    return np.sin(2 * np.pi * np.cumsum(frequency) / RATE)


def sine(frequency, duration):
    return np.sin(2 * np.pi * frequency * seconds(duration))


def rich(frequency, duration, harmonics=8, detune=0.0):
    """A saw-like tone made of a few harmonics (soft, no harsh top end)."""
    t = seconds(duration)
    out = np.zeros_like(t)
    for shift in ((-detune, 0.0, detune) if detune else (0.0,)):
        f = frequency * (1 + shift)
        for k in range(1, harmonics + 1):
            if f * k > RATE / 2.2:
                break
            out += np.sin(2 * np.pi * f * k * t + k * 1.7 + shift * 900) / k
    return out / (3 if detune else 1)


def square(frequency, duration, harmonics=9):
    t = seconds(duration)
    out = np.zeros_like(t)
    for k in range(1, harmonics * 2, 2):
        out += np.sin(2 * np.pi * frequency * k * t) / k
    return out


def bell(frequency, duration, half_life=0.25, brightness=2.0, ratio=3.5):
    """A struck, glassy note (FM synthesis)."""
    t = seconds(duration)
    fade = decay(len(t), half_life)
    wobble = brightness * fade * np.sin(2 * np.pi * frequency * ratio * t)
    return np.sin(2 * np.pi * frequency * t + wobble) * fade * envelope(len(t), 0.002, 0.02)


def keys(frequency, duration, half_life=0.5):
    """An electric-piano note: warm, with a soft bell on the attack."""
    t = seconds(duration)
    fade = decay(len(t), half_life)
    wobble = 1.4 * decay(len(t), half_life * 0.35) * np.sin(2 * np.pi * frequency * 2 * t)
    tone = np.sin(2 * np.pi * frequency * t + wobble)
    tone += 0.25 * np.sin(2 * np.pi * frequency * 2 * t) * fade
    return tone * fade * envelope(len(t), 0.004, 0.05)


def noise(duration):
    return RNG.uniform(-1, 1, int(RATE * duration))


def filtered(signal, low=None, high=None, order=2):
    """Keep only the frequencies between 'low' and 'high' (Hz)."""
    spectrum = np.fft.rfft(signal, axis=0)
    freq = np.fft.rfftfreq(signal.shape[0], 1 / RATE)
    gain = np.ones_like(freq)
    if high is not None:
        gain /= np.sqrt(1 + (freq / high) ** (2 * order))
    if low is not None:
        gain *= 1 - 1 / np.sqrt(1 + (freq / low) ** (2 * order))
    if signal.ndim == 2:
        gain = gain[:, None]
    return np.fft.irfft(spectrum * gain, n=signal.shape[0], axis=0)


def kick(duration=0.28, start=120, end=42, punch=0.25):
    count = int(RATE * duration)
    body = sweep(start, end, duration, 0.35) * decay(count, 0.07)
    click = noise(duration) * decay(count, 0.004) * punch
    return (body + filtered(click, high=3000)) * envelope(count, 0.001, 0.03)


def snare(duration=0.2):
    count = int(RATE * duration)
    hiss = filtered(noise(duration), low=1200, high=7000) * decay(count, 0.035)
    tone = sine(190, duration) * decay(count, 0.03) * 0.6
    return (hiss + tone) * envelope(count, 0.001, 0.02)


def hat(duration=0.05, half_life=0.008):
    count = int(RATE * duration)
    return filtered(noise(duration), low=6500, order=3) * decay(count, half_life)


def rim(duration=0.08):
    count = int(RATE * duration)
    tick = sine(1150, duration) * decay(count, 0.006)
    snap = filtered(noise(duration), low=2000, high=6000) * decay(count, 0.004)
    return tick * 0.7 + snap


def echo(signal, delay=0.12, feedback=0.35, repeats=3):
    out = np.concatenate([signal, np.zeros(int(RATE * delay * repeats))])
    for index in range(1, repeats + 1):
        offset = int(RATE * delay * index)
        out[offset:offset + len(signal)] += signal * feedback ** index
    return out


def room(signal, length=0.9, mix=0.22, tail=True):
    """A simple reverb: the sound convolved with a burst of fading noise."""
    count = int(RATE * length)
    impulse = RNG.normal(0, 1, count) * decay(count, length / 7)
    impulse = filtered(impulse, low=250, high=5200)
    impulse /= np.sqrt(np.sum(impulse ** 2))
    padded = np.concatenate([signal, np.zeros(count if tail else 0)])
    size = len(padded) + count
    wet = np.fft.irfft(np.fft.rfft(padded, size) * np.fft.rfft(impulse, size), size)[:len(padded)]
    return padded + wet * mix


def place(target, start, signal, gain=1.0):
    """Add 'signal' into 'target' at 'start' seconds (growing is not needed)."""
    offset = int(start * RATE)
    end = min(len(target), offset + len(signal))
    if end > offset:
        target[offset:end] += signal[:end - offset] * gain


def blank(duration):
    return np.zeros(int(RATE * duration))


def finish(signal, peak=0.8, fade=0.01):
    """Set the loudness and make sure the sound starts and ends in silence."""
    signal = np.asarray(signal, dtype=np.float64)
    signal = signal * envelope(len(signal), 0.001, fade)
    loudest = np.max(np.abs(signal)) or 1.0
    return signal / loudest * peak


# ---------------------------------------------------------------------------
# Sound effects.  Each function returns one mono sound.
# ---------------------------------------------------------------------------
def sfx_ui_hover():
    return finish(sine(1500, 0.03) * decay(int(RATE * 0.03), 0.006), 0.25)


def sfx_ui_click():
    count = int(RATE * 0.07)
    tone = sweep(1100, 620, 0.07) * decay(count, 0.014)
    tick = filtered(noise(0.07), low=2500) * decay(count, 0.002) * 0.5
    return finish(tone + tick, 0.5)


def sfx_ui_confirm():
    out = blank(0.42)
    place(out, 0.0, bell(hz("E5"), 0.2, 0.06, 1.2))
    place(out, 0.075, bell(hz("A5"), 0.3, 0.09, 1.2))
    return finish(room(out, 0.4, 0.15), 0.55)


def sfx_ui_back():
    out = blank(0.36)
    place(out, 0.0, bell(hz("A4"), 0.18, 0.05, 1.0))
    place(out, 0.07, bell(hz("E4"), 0.26, 0.08, 1.0))
    return finish(room(out, 0.3, 0.12), 0.45)


def sfx_ui_toggle():
    return finish(bell(hz("C6"), 0.14, 0.035, 0.8), 0.4)


def sfx_whoosh():
    count = int(RATE * 0.42)
    air = noise(0.42)
    low = filtered(air, low=200, high=900) * np.linspace(1, 0.2, count)
    high = filtered(air, low=900, high=4200) * np.linspace(0.1, 1, count)
    shape = np.sin(np.linspace(0, np.pi, count)) ** 1.5
    return finish((low + high) * shape, 0.4, 0.05)


def sfx_notify():
    out = blank(0.5)
    place(out, 0.0, bell(hz("G5"), 0.3, 0.09, 1.6))
    place(out, 0.09, bell(hz("D6"), 0.4, 0.11, 1.6), 0.8)
    return finish(room(out, 0.5, 0.2), 0.5)


def _step(pitch):
    count = int(RATE * 0.07)
    thud = filtered(noise(0.07), high=420) * decay(count, 0.012)
    body = sine(pitch, 0.07) * decay(count, 0.014) * 0.7
    return finish(thud + body, 0.32)


def sfx_step_a():
    return _step(96)


def sfx_step_b():
    return _step(82)


def sfx_key_pickup():
    out = blank(0.6)
    for index, note in enumerate(("B5", "E6", "G#6")):
        place(out, index * 0.055, bell(hz(note), 0.36, 0.08, 2.4, 2.76), 0.9)
    jingle = filtered(noise(0.12), low=6000) * decay(int(RATE * 0.12), 0.02) * 0.25
    place(out, 0.0, jingle)
    return finish(room(out, 0.5, 0.2), 0.62)


def sfx_loot_pickup():
    out = blank(0.8)
    for index, note in enumerate(("E6", "G#6", "B6", "E7")):
        place(out, index * 0.06, bell(hz(note), 0.4, 0.09, 2.0, 3.01), 0.85)
    shimmer = filtered(noise(0.5), low=7000) * decay(int(RATE * 0.5), 0.09) * 0.18
    place(out, 0.1, shimmer)
    return finish(room(out, 0.7, 0.25), 0.66)


def sfx_energy_pickup():
    count = int(RATE * 0.3)
    rise = sweep(380, 1250, 0.3, 0.7) * envelope(count, 0.01, 0.12)
    rise *= 0.75 + 0.25 * np.sin(2 * np.pi * 22 * seconds(0.3))
    out = np.concatenate([rise, np.zeros(int(RATE * 0.1))])
    place(out, 0.22, bell(hz("A6"), 0.18, 0.04, 1.0), 0.5)
    return finish(out, 0.5)


def sfx_door_unlock():
    out = blank(0.75)
    clunk = (filtered(noise(0.1), high=600) + sine(70, 0.1)) * decay(int(RATE * 0.1), 0.018)
    place(out, 0.0, clunk, 1.2)
    servo = sweep(210, 480, 0.28) * envelope(int(RATE * 0.28), 0.02, 0.08) * 0.35
    servo += 0.2 * sweep(420, 960, 0.28) * envelope(int(RATE * 0.28), 0.02, 0.08)
    place(out, 0.09, servo)
    place(out, 0.36, clunk, 0.9)
    place(out, 0.42, bell(hz("A5"), 0.3, 0.07, 1.0), 0.6)
    return finish(room(out, 0.5, 0.18), 0.66)


def sfx_door_denied():
    out = blank(0.34)
    buzz = square(142, 0.1) * envelope(int(RATE * 0.1), 0.004, 0.02)
    place(out, 0.0, buzz)
    place(out, 0.15, buzz)
    return finish(filtered(out, high=2200), 0.42)


def sfx_door_relock():
    out = blank(0.7)
    count = int(RATE * 0.4)
    clang = (filtered(noise(0.4), low=300, high=2600) * decay(count, 0.03)
             + sine(104, 0.4) * decay(count, 0.07)
             + 0.3 * sine(733, 0.4) * decay(count, 0.05)
             + 0.2 * sine(1187, 0.4) * decay(count, 0.04))
    place(out, 0.0, clang)
    place(out, 0.02, square(142, 0.08) * envelope(int(RATE * 0.08), 0.004, 0.03), 0.25)
    return finish(room(out, 0.6, 0.25), 0.66)


def sfx_restricted():
    out = blank(0.5)
    for index, pitch in enumerate((220, 196)):
        tone = rich(pitch, 0.2, 5) * envelope(int(RATE * 0.2), 0.02, 0.1)
        place(out, index * 0.2, filtered(tone, high=1500))
    return finish(out, 0.36)


def sfx_spotted_camera():
    out = blank(0.6)
    blip = sine(1480, 0.07) * envelope(int(RATE * 0.07), 0.003, 0.02)
    place(out, 0.0, blip)
    place(out, 0.11, blip)
    place(out, 0.22, sweep(1480, 2100, 0.16) * envelope(int(RATE * 0.16), 0.003, 0.08))
    return finish(room(out, 0.3, 0.12), 0.56)


def sfx_spotted_guard():
    out = blank(0.9)
    hit = blank(0.5)
    for note, gain in (("D2", 1.0), ("A2", 0.7), ("D3", 0.6), ("D#3", 0.35)):
        hit += rich(hz(note), 0.5, 10, 0.004) * gain
    hit = filtered(hit, high=1500) * envelope(len(hit), 0.008, 0.3)
    place(out, 0.0, hit)
    place(out, 0.0, kick(0.25), 0.8)
    place(out, 0.04, bell(hz("A6"), 0.3, 0.06, 2.5), 0.5)
    return finish(room(out, 0.6, 0.2), 0.7)


def sfx_alert_suspicious():
    out = blank(0.55)
    for index, note in enumerate(("A4", "Bb4")):
        tone = rich(hz(note), 0.22, 6, 0.003) * envelope(int(RATE * 0.22), 0.015, 0.12)
        place(out, index * 0.16, filtered(tone, high=2400))
    return finish(room(out, 0.5, 0.25), 0.5)


def sfx_alert_alarm():
    duration = 1.1
    t = seconds(duration)
    frequency = 770 + 130 * np.tanh(4 * np.sin(2 * np.pi * 3.2 * t))     # hi-lo-hi-lo
    tone = np.sin(2 * np.pi * np.cumsum(frequency) / RATE)
    tone = np.tanh(tone * 1.6) * envelope(len(t), 0.01, 0.25)
    return finish(room(filtered(tone, low=300, high=3600), 0.5, 0.18), 0.6)


def sfx_alert_calm():
    out = blank(0.6)
    place(out, 0.0, keys(hz("A4"), 0.3, 0.12))
    place(out, 0.14, keys(hz("D4"), 0.45, 0.16))
    return finish(room(out, 0.6, 0.3), 0.42)


def sfx_caught():
    out = blank(1.3)
    place(out, 0.0, kick(0.5, 150, 34, 0.5), 1.3)
    crash = filtered(noise(0.9), low=500, high=6000) * decay(int(RATE * 0.9), 0.14)
    place(out, 0.0, crash, 0.5)
    chord = blank(1.0)
    for note, gain in (("D2", 1.0), ("G#2", 0.8), ("D3", 0.6), ("F3", 0.5)):
        chord += rich(hz(note), 1.0, 9, 0.005) * gain
    place(out, 0.02, filtered(chord, high=1300) * envelope(len(chord), 0.01, 0.7), 0.7)
    return finish(room(out, 0.9, 0.25), 0.78)


def sfx_win():
    out = blank(2.2)
    for index, note in enumerate(("D5", "F#5", "A5", "D6")):
        place(out, index * 0.11, keys(hz(note), 0.5, 0.16), 0.8)
        place(out, index * 0.11, bell(hz(note) * 2, 0.4, 0.07, 1.2), 0.25)
    for note, gain in (("D4", 0.7), ("A4", 0.6), ("D5", 0.7), ("F#5", 0.7), ("A5", 0.5)):
        place(out, 0.46, keys(hz(note), 1.6, 0.5), gain)
    return finish(room(out, 1.2, 0.3), 0.72)


def sfx_fail():
    out = blank(1.9)
    for index, note in enumerate(("D4", "C4", "Bb3", "A3")):
        tone = rich(hz(note), 0.5, 6, 0.004) * envelope(int(RATE * 0.5), 0.02, 0.3)
        place(out, index * 0.26, filtered(tone, high=1400), 0.9 - index * 0.05)
    place(out, 0.78, filtered(rich(hz("D2"), 1.0, 6), high=500) * envelope(RATE, 0.05, 0.8), 0.8)
    return finish(room(out, 1.0, 0.3), 0.62)


def sfx_page_turn():
    count = int(RATE * 0.3)
    paper = noise(0.3)
    swish = filtered(paper, low=1800, high=7000) * np.sin(np.linspace(0, np.pi, count)) ** 0.7
    swish *= 0.6 + 0.4 * np.sin(np.linspace(0, 40, count))
    return finish(swish, 0.34, 0.04)


def sfx_type_tick():
    count = int(RATE * 0.016)
    return finish(filtered(noise(0.016), low=2200, high=7000) * decay(count, 0.002), 0.2, 0.004)


def sfx_race_finish():
    out = blank(0.7)
    for index, note in enumerate(("A5", "D6", "A6")):
        place(out, index * 0.07, bell(hz(note), 0.4, 0.09, 1.5), 0.8)
    return finish(room(out, 0.6, 0.22), 0.55)


def sfx_mission_start():
    out = blank(1.2)
    place(out, 0.0, kick(0.6, 90, 32, 0.2), 1.1)
    rise = sweep(110, 330, 0.7, 2.0) * envelope(int(RATE * 0.7), 0.2, 0.25)
    place(out, 0.0, filtered(rise + 0.4 * sweep(220, 660, 0.7, 2.0)
                             * envelope(int(RATE * 0.7), 0.2, 0.25), high=1800), 0.45)
    place(out, 0.66, bell(hz("D5"), 0.5, 0.12, 1.4), 0.6)
    return finish(room(out, 0.8, 0.25), 0.62)


def sfx_comic_hit():
    out = blank(0.6)
    place(out, 0.0, kick(0.35, 170, 40, 0.6), 1.2)
    place(out, 0.0, filtered(noise(0.25), low=800, high=5000) * decay(int(RATE * 0.25), 0.03), 0.5)
    return finish(room(out, 0.4, 0.15), 0.66)


SOUND_EFFECTS = {
    "ui_hover": sfx_ui_hover, "ui_click": sfx_ui_click, "ui_confirm": sfx_ui_confirm,
    "ui_back": sfx_ui_back, "ui_toggle": sfx_ui_toggle, "whoosh": sfx_whoosh,
    "notify": sfx_notify, "step_a": sfx_step_a, "step_b": sfx_step_b,
    "key_pickup": sfx_key_pickup, "loot_pickup": sfx_loot_pickup,
    "energy_pickup": sfx_energy_pickup, "door_unlock": sfx_door_unlock,
    "door_denied": sfx_door_denied, "door_relock": sfx_door_relock,
    "restricted": sfx_restricted, "spotted_camera": sfx_spotted_camera,
    "spotted_guard": sfx_spotted_guard, "alert_suspicious": sfx_alert_suspicious,
    "alert_alarm": sfx_alert_alarm, "alert_calm": sfx_alert_calm, "caught": sfx_caught,
    "win": sfx_win, "fail": sfx_fail, "page_turn": sfx_page_turn,
    "type_tick": sfx_type_tick, "race_finish": sfx_race_finish,
    "mission_start": sfx_mission_start, "comic_hit": sfx_comic_hit,
}


# ---------------------------------------------------------------------------
# Music.  A Loop is a stereo tape that wraps around, so it repeats seamlessly.
# ---------------------------------------------------------------------------
class Loop:
    def __init__(self, bpm, beats):
        self.bpm = bpm
        self.beats = beats
        self.count = int(round(beats * 60.0 / bpm * RATE))
        self.tape = np.zeros((self.count, 2))

    def beat_seconds(self, beats):
        return beats * 60.0 / self.bpm

    def add(self, beat, signal, gain=1.0, pan=0.0):
        """Put a mono sound at 'beat'.  pan: -1 left .. +1 right.  Wraps around."""
        start = int(round(beat / self.beats * self.count)) % self.count
        left = gain * np.sqrt((1 - pan) / 2) * 1.414
        right = gain * np.sqrt((1 + pan) / 2) * 1.414
        done = 0
        while done < len(signal):                      # wrap around the end of the tape
            room_left = min(self.count - start, len(signal) - done)
            piece = signal[done:done + room_left]
            self.tape[start:start + room_left, 0] += piece * left
            self.tape[start:start + room_left, 1] += piece * right
            done += room_left
            start = 0

    def reverb(self, length=1.6, mix=0.22):
        """Reverb that wraps around the loop, so the tail of the end is at the start."""
        size = self.count
        for channel in (0, 1):
            count = min(size, int(RATE * length))
            impulse = np.zeros(size)
            impulse[:count] = RNG.normal(0, 1, count) * decay(count, length / 7)
            impulse = filtered(impulse, low=300, high=4800)
            impulse /= np.sqrt(np.sum(impulse ** 2))
            wet = np.fft.irfft(np.fft.rfft(self.tape[:, channel]) * np.fft.rfft(impulse), size)
            self.tape[:, channel] += wet * mix

    def master(self, peak=0.7, high=9000):
        tape = filtered(self.tape, low=28, high=high)
        tape = np.tanh(tape / (np.max(np.abs(tape)) or 1.0) * 1.15)
        return tape / np.max(np.abs(tape)) * peak


def pad(frequencies, duration, cutoff=900, detune=0.004):
    """A soft held chord."""
    out = blank(duration)
    for frequency in frequencies:
        out += rich(frequency, duration, 8, detune)
    out = filtered(out, high=cutoff) / len(frequencies)
    return out * envelope(len(out), duration * 0.25, duration * 0.3)


def bass_note(frequency, duration, half_life=0.22):
    t = seconds(duration)
    tone = np.sin(2 * np.pi * frequency * t) + 0.35 * np.sin(4 * np.pi * frequency * t) \
        + 0.12 * np.sin(6 * np.pi * frequency * t)
    return tone * decay(len(t), half_life) * envelope(len(t), 0.004, 0.03)


def pluck(frequency, duration=0.3, half_life=0.06, cutoff=1800):
    tone = rich(frequency, duration, 7) * decay(int(RATE * duration), half_life)
    return filtered(tone, high=cutoff) * envelope(len(tone), 0.002, 0.03)


# i - VI - iv - V in D minor, two bars each
CHORDS = [
    ("D2", ("D3", "A3", "F4", "E4")),          # Dm9
    ("Bb1", ("Bb2", "F3", "D4", "A4")),        # Bbmaj7
    ("G1", ("G2", "D3", "Bb3", "F4")),         # Gm7
    ("A1", ("A2", "E3", "C#4", "G4")),         # A7
]


def music_menu():
    """Title screen: slow, smoky, a little dangerous."""
    loop = Loop(76, 32)
    two_bars = loop.beat_seconds(8)
    melody = [
        # (beat, note, length in beats)
        (0.0, "A4", 1.5), (2.5, "D5", 1.0), (3.5, "F5", 2.5),
        (9.0, "E5", 1.0), (10.0, "D5", 1.0), (11.0, "A4", 2.5),
        (16.0, "Bb4", 1.5), (18.5, "D5", 1.0), (19.5, "G5", 2.5),
        (25.0, "E5", 1.0), (26.0, "C#5", 1.0), (27.0, "E5", 1.0), (28.5, "A4", 3.0),
    ]
    for index, (root, chord) in enumerate(CHORDS):
        beat = index * 8
        loop.add(beat, pad([hz(n) for n in chord], two_bars * 1.1, 1000), 0.5, -0.15)
        loop.add(beat, pad([hz(chord[1]) * 2, hz(chord[2]) * 2], two_bars * 1.1, 1500),
                 0.16, 0.4)
        for offset, length in ((0.0, 2.0), (2.5, 1.0), (4.0, 2.0), (6.5, 0.75), (7.25, 0.75)):
            note = hz(root) * (1.5 if offset == 6.5 else 1.0)
            loop.add(beat + offset, bass_note(note, loop.beat_seconds(length), 0.3), 0.6)
    for beat, note, length in melody:
        loop.add(beat, keys(hz(note), loop.beat_seconds(length) + 0.6, 0.55), 0.34, 0.2)
        loop.add(beat + 0.75, keys(hz(note), 0.8, 0.3), 0.07, -0.5)        # a faint echo
    brush = hat(0.09, 0.02)
    for beat in range(32):
        loop.add(beat + 0.5, brush, 0.05, 0.3)
        if beat % 4 == 2:
            loop.add(beat, rim(), 0.05, -0.3)
    loop.reverb(2.2, 0.3)
    return loop.master(0.7, 8000)


def music_story():
    """The comic intro: a low drone, a slow heartbeat, lonely piano notes."""
    loop = Loop(60, 24)
    overlap = 3.0                 # the drone is longer than the loop and fades over itself
    length = loop.beat_seconds(24) + overlap
    t = seconds(length)
    drone = blank(length)
    for note, gain, rate in (("D1", 0.9, 0.11), ("D2", 0.7, 0.17), ("A2", 0.4, 0.07),
                             ("F3", 0.16, 0.13)):
        tone = rich(hz(note), length, 6, 0.003)
        drone += tone * gain * (0.7 + 0.3 * np.sin(2 * np.pi * rate * t))
    # The extra seconds wrap around to the start and cross-fade: no seam.
    loop.add(0, filtered(drone, high=520) * envelope(len(drone), overlap, overlap) * 0.5, 0.5)
    for beat, note in ((1, "D4"), (5, "F4"), (9, "A4"), (11, "E4"), (14, "D4"),
                       (17, "Bb3"), (20, "A3"), (22, "C#4")):
        loop.add(beat, keys(hz(note), 3.2, 0.8), 0.3, 0.3 if beat % 2 else -0.3)
        loop.add(beat, bell(hz(note) * 2, 1.5, 0.3, 0.8), 0.05, 0.0)
    for beat in range(0, 24, 2):
        loop.add(beat, kick(0.3, 70, 36, 0.05), 0.42)
        loop.add(beat + 0.33, kick(0.3, 64, 34, 0.03), 0.28)
    air = filtered(noise(length), low=400, high=2200) * 0.02
    loop.add(0, air * envelope(len(air), overlap, overlap), 1.0)
    loop.reverb(3.0, 0.4)
    return loop.master(0.66, 7000)


HEIST_BPM = 96
HEIST_BEATS = 32


def music_heist_base():
    """Sneaking: a quiet bass pulse, ticking hats, a muted spy riff."""
    loop = Loop(HEIST_BPM, HEIST_BEATS)
    two_bars = loop.beat_seconds(8)
    closed = hat(0.04, 0.006)
    for index, (root, chord) in enumerate(CHORDS):
        beat = index * 8
        loop.add(beat, pad([hz(n) for n in chord[:3]], two_bars * 1.05, 700), 0.32, -0.2)
        base = hz(root) * 2
        for offset in (0.0, 0.75, 1.5, 3.0, 4.0, 4.75, 5.5, 7.0, 7.5):
            pitch = base * (1.5 if offset in (3.0, 7.0) else 1.0)
            loop.add(beat + offset, bass_note(pitch, loop.beat_seconds(0.6), 0.12), 0.62)
        riff = (chord[1], chord[2], chord[3], chord[2])
        for step in range(16):
            if step % 8 in (0, 2, 3, 5, 6):
                note = hz(riff[step % 4]) * 2
                loop.add(beat + step * 0.5, pluck(note, 0.22, 0.045, 1500), 0.22,
                         0.35 if step % 2 else -0.35)
    for step in range(HEIST_BEATS * 4):
        loop.add(step * 0.25, closed, 0.10 if step % 4 == 2 else 0.045, 0.25)
    for beat in range(HEIST_BEATS):
        if beat % 2 == 1:
            loop.add(beat, rim(), 0.16, -0.2)
    loop.reverb(1.4, 0.22)
    return loop.master(0.62, 8500)


def music_heist_tension():
    """Added when security is suspicious: a kick, a nervous arpeggio, high strings."""
    loop = Loop(HEIST_BPM, HEIST_BEATS)
    two_bars = loop.beat_seconds(8)
    for index, (_root, chord) in enumerate(CHORDS):
        beat = index * 8
        strings = pad([hz(chord[2]) * 2, hz(chord[3]) * 2], two_bars * 1.05, 2200, 0.006)
        shake = 0.75 + 0.25 * np.sin(2 * np.pi * 7.5 * seconds(two_bars * 1.05))
        loop.add(beat, strings * shake, 0.3, 0.25)
        order = (chord[1], chord[3], chord[2], chord[3])
        for step in range(32):
            note = hz(order[step % 4]) * 4
            loop.add(beat + step * 0.25, pluck(note, 0.12, 0.022, 3200),
                     0.10 if step % 4 else 0.16, -0.4 if step % 2 else 0.4)
    for beat in range(0, HEIST_BEATS, 4):
        loop.add(beat, kick(), 0.7)
        loop.add(beat + 2.5, kick(), 0.5)
    loop.reverb(1.2, 0.2)
    return loop.master(0.5, 9000)


def music_heist_alarm():
    """Added during an alarm: driving drums, a racing bass and a two-note siren line."""
    loop = Loop(HEIST_BPM, HEIST_BEATS)
    open_hat = hat(0.12, 0.03)
    for index, (root, chord) in enumerate(CHORDS):
        beat = index * 8
        base = hz(root) * 2
        for step in range(32):
            pitch = base * (2 if step % 4 == 2 else 1)
            loop.add(beat + step * 0.25, bass_note(pitch, 0.14, 0.04), 0.36)
        high, low = hz(chord[1]) * 4, hz(chord[1]) * 4 * 2 ** (1 / 12)
        for half in range(4):
            tone = rich(low if half % 2 else high, loop.beat_seconds(2), 5, 0.004)
            tone = filtered(tone, high=2000) * envelope(len(tone), 0.04, 0.25)
            loop.add(beat + half * 2, tone, 0.2, 0.3 if half % 2 else -0.3)
    for beat in range(HEIST_BEATS):
        loop.add(beat, kick(0.24, 130, 44, 0.35), 0.85)
        loop.add(beat + 0.5, open_hat, 0.13, 0.3)
        if beat % 2 == 1:
            loop.add(beat, snare(), 0.5, -0.1)
        if beat % 8 == 7:
            loop.add(beat + 0.5, snare(0.14), 0.3)
            loop.add(beat + 0.75, snare(0.14), 0.38)
    loop.reverb(1.0, 0.16)
    return loop.master(0.55, 9500)


MUSIC_LOOPS = {
    "menu": music_menu, "story": music_story, "heist_base": music_heist_base,
    "heist_tension": music_heist_tension, "heist_alarm": music_heist_alarm,
}


# ---------------------------------------------------------------------------
# Saving
# ---------------------------------------------------------------------------
def save(signal, folder, name, quality=4):
    """Save as OGG (needs ffmpeg) or as WAV.  Returns the file path."""
    os.makedirs(folder, exist_ok=True)
    data = (np.clip(signal, -1, 1) * 32767).astype("<i2")
    wav_path = os.path.join(folder, name + ".wav")
    ogg_path = os.path.join(folder, name + ".ogg")
    with wave.open(wav_path, "wb") as file:
        file.setnchannels(1 if data.ndim == 1 else 2)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(data.tobytes())
    if shutil.which("ffmpeg"):
        done = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav_path,
                               "-c:a", "libvorbis", "-q:a", str(quality), ogg_path])
        if done.returncode == 0:
            os.remove(wav_path)
            return ogg_path
    if os.path.exists(ogg_path):
        os.remove(ogg_path)          # never leave an old OGG beside a new WAV
    return wav_path


def build(what=("sfx", "music")):
    if "sfx" in what:
        for name, make in SOUND_EFFECTS.items():
            print("sfx  ", os.path.basename(save(make(), SFX_DIR, name, 5)))
    if "music" in what:
        for name, make in MUSIC_LOOPS.items():
            print("music", os.path.basename(save(make(), MUSIC_DIR, name, 4)))


if __name__ == "__main__":
    build(tuple(sys.argv[1:]) or ("sfx", "music"))
