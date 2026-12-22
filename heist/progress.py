"""
progress.py - The save file: which jobs are open, the stars, the kit, the trophies.

Stored as save_game.json next to main.py (not in git).  A missing or damaged
file simply starts a new career; saving never crashes the game.  The
environment variable GTA_SAVE_FILE can point somewhere else (the tests use it).
"""

import json
import os

from heist.challenges import JOB_CHALLENGES, TOTAL_MEDALS
from heist.crew import CREW, CREW_BY_KEY, GADGETS_BY_KEY, STARTING_GADGETS
from heist.levels import LEVELS, LEVELS_BY_NUMBER

FAILS_BEFORE_HELP = 2       # after this many failed tries the coach offers a hand

ACHIEVEMENTS = [
    ("hello_world", "Hello, World", "Finish your first job."),
    ("o1_escape", "O(1) Escape", "Finish a job without being seen once."),
    ("a_star", "A* Student", "Finish a job in no more steps than the shortest route."),
    ("greedy", "Greedy Algorithm", "Escape carrying every piece of loot."),
    ("no_dependencies", "No Dependencies", "Finish a job without a gadget or a signature move."),
    ("ctrl_z", "Ctrl+Z", "Escape on your last life."),
    ("stack_overflow", "Stack Overflow", "Lose all three lives on one job."),
    ("interview", "Passed the Technical Interview", "Crack a keypad on the first try."),
    ("pair_programming", "Pair Programming", "Let the AI coach finish a job for you."),
    ("human_in_loop", "Human in the Loop", "Finish The Last Cache yourself, with no help from the AI coach."),
    ("full_time", "Full-Time Offer", "Finish all eight jobs."),
    ("senior", "Senior Thief", "Three stars on every job."),
    ("perfectionist", "100% Test Coverage", "Earn every challenge medal."),
]
STAT_KEYS = ("runs", "escapes", "game_overs", "captures", "loot", "loot_value", "gadgets", "moves",
             "steps", "ticks", "spotted", "wrong_codes", "coach_runs")
ACHIEVEMENT_NAMES = {key: (name, text) for key, name, text in ACHIEVEMENTS}


def default_path():
    custom = os.environ.get("GTA_SAVE_FILE")
    if custom:
        return custom
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(root, "save_game.json")


class Progress:
    def __init__(self, path=None):
        self.path = path or default_path()
        self.reset(save=False)
        self.load()

    def reset(self, save=True):
        """Back to the first day: no clears, no stars, no trophies, no gadgets, no records.
        Settings (volumes, mute, screen shake) live in another file and are not touched."""
        self.thief = "laibah"
        self.medals = {}            # number -> challenge keys earned on that job
        self.stats = {key: 0 for key in STAT_KEYS}      # career totals, counted from real runs
        self.thief_runs = {thief.key: [0, 0] for thief in CREW}     # key -> [jobs played, escapes]
        self.jobs = {}              # number -> {"stars", "best_steps", "clears"}
        self.fails = {}             # number -> failed tries since the last clear
        self.gadgets = list(STARTING_GADGETS)
        self.kit = []
        self.achievements = []
        self.tips_seen = []
        if save:
            self.save()

    # -- file ---------------------------------------------------------------
    def load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict):
            return
        try:
            self._read(data)
        except (ValueError, TypeError, AttributeError):
            self.reset(save=False)              # valid JSON with nonsense inside: start again

    def _read(self, data):
        if data.get("thief") in CREW_BY_KEY:
            self.thief = data["thief"]
        for number, entry in dict(data.get("jobs") or {}).items():
            if str(number).isdigit() and int(number) in LEVELS_BY_NUMBER and isinstance(entry, dict):
                self.jobs[int(number)] = {
                    "stars": max(0, min(3, int(entry.get("stars", 0)))),
                    "best_steps": int(entry.get("best_steps", 0)),
                    "clears": int(entry.get("clears", 0))}
        self.fails = {int(n): int(v) for n, v in dict(data.get("fails") or {}).items()
                      if str(n).isdigit()}
        self.gadgets = [g for g in data.get("gadgets") or [] if g in GADGETS_BY_KEY]
        if "kit" in data:
            self.kit = [g for g in data.get("kit") or [] if g in self.gadgets]
        else:
            self.kit = self.gadgets[:CREW_BY_KEY[self.thief].gadget_slots]
        known = {key for key, _name, _text in ACHIEVEMENTS}
        self.achievements = [a for a in data.get("achievements") or [] if a in known]
        self.tips_seen = [str(t) for t in data.get("tips_seen") or []]
        for number, keys in dict(data.get("medals") or {}).items():
            if str(number).isdigit() and int(number) in JOB_CHALLENGES:
                self.medals[int(number)] = [k for k in keys if k in JOB_CHALLENGES[int(number)]]
        for key in STAT_KEYS:
            self.stats[key] = max(0, int(dict(data.get("stats") or {}).get(key, 0)))
        for key, pair in dict(data.get("thief_runs") or {}).items():
            if key in self.thief_runs:
                self.thief_runs[key] = [max(0, int(pair[0])), max(0, int(pair[1]))]

    def save(self):
        data = {"thief": self.thief, "jobs": {str(n): e for n, e in self.jobs.items()},
                "fails": {str(n): v for n, v in self.fails.items()}, "gadgets": self.gadgets,
                "kit": self.kit, "achievements": self.achievements, "tips_seen": self.tips_seen,
                "medals": {str(n): keys for n, keys in self.medals.items()}, "stats": self.stats,
                "thief_runs": self.thief_runs}
        try:
            with open(self.path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, indent=2)
        except OSError:
            pass

    # -- questions ----------------------------------------------------------
    def is_unlocked(self, number):
        return number == 1 or self.is_cleared(number - 1)

    def is_cleared(self, number):
        return self.jobs.get(number, {}).get("clears", 0) > 0

    def stars(self, number):
        return self.jobs.get(number, {}).get("stars", 0)

    def best_steps(self, number):
        return self.jobs.get(number, {}).get("best_steps", 0)

    def cleared_count(self):
        return sum(1 for level in LEVELS if self.is_cleared(level.number))

    def total_stars(self):
        return sum(self.stars(level.number) for level in LEVELS)

    def medal_count(self, number=None):
        if number is not None:
            return len(self.medals.get(number, []))
        return sum(len(keys) for keys in self.medals.values())

    def completion(self):
        """Share of everything there is to earn: clears, stars, medals and trophies (0 to 1)."""
        have = self.cleared_count() + self.total_stars() + self.medal_count() + len(self.achievements)
        return have / float(len(LEVELS) * 4 + TOTAL_MEDALS + len(ACHIEVEMENTS))

    def favourite_thief(self):
        """The thief with the most jobs played, or None before the first job."""
        key = max(self.thief_runs, key=lambda k: self.thief_runs[k][0])
        return key if self.thief_runs[key][0] else None

    def next_job(self):
        for level in LEVELS:
            if not self.is_cleared(level.number):
                return level.number
        return LEVELS[-1].number

    def help_offered(self, number):
        return self.fails.get(number, 0) >= FAILS_BEFORE_HELP

    def packed_kit(self, thief):
        """The gadgets that go on the job: exactly the ones packed on the Toolkit
        screen, cut to this thief's pockets.  (A new gadget packs itself when
        there is a free pocket, see record_clear.)"""
        return [g for g in self.kit if g in self.gadgets][:thief.gadget_slots]

    # -- changes --------------------------------------------------------------
    def choose_thief(self, key):
        if key in CREW_BY_KEY:
            self.thief = key
            self.save()

    def toggle_gadget(self, key, slots):
        if key not in self.gadgets:
            return
        if key in self.kit:
            self.kit.remove(key)
        else:
            self.kit = self.kit[:slots]             # after a change to a thief with fewer pockets
            if len(self.kit) < slots:
                self.kit.append(key)
        self.save()

    def record_fail(self, number):
        self.fails[number] = self.fails.get(number, 0) + 1
        self.save()

    def record_clear(self, number, stars, steps):
        """Store a finished job.  Returns the gadget it unlocked, or None."""
        entry = self.jobs.setdefault(number, {"stars": 0, "best_steps": 0, "clears": 0})
        entry["clears"] += 1
        entry["stars"] = max(entry["stars"], stars)
        if entry["best_steps"] == 0 or steps < entry["best_steps"]:
            entry["best_steps"] = steps
        self.fails[number] = 0
        unlocked = LEVELS_BY_NUMBER[number].unlocks
        if unlocked and unlocked not in self.gadgets:
            self.gadgets.append(unlocked)
            if len(self.kit) < CREW_BY_KEY[self.thief].gadget_slots:
                self.kit.append(unlocked)           # a free pocket: pack it straight away
        else:
            unlocked = None
        self.save()
        return unlocked

    def record_run(self, summary, thief_key):
        """Add one finished job (won or lost) to the career totals."""
        stats = self.stats
        stats["runs"] += 1
        stats["escapes"] += int(summary["won"])
        stats["game_overs"] += int(not summary["won"])
        stats["captures"] += summary["captures"]
        stats["loot"] += summary["loot_count"]
        stats["loot_value"] += summary["loot_value"]
        stats["gadgets"] += summary["gadgets_used"]
        stats["moves"] += summary["moves_used"]
        stats["steps"] += summary["steps"]
        stats["ticks"] += summary["ticks"]
        stats["spotted"] += summary["times_seen"]
        stats["wrong_codes"] += summary["pin_fails"]
        stats["coach_runs"] += int(summary["assisted"])
        if thief_key in self.thief_runs:
            self.thief_runs[thief_key][0] += 1
            self.thief_runs[thief_key][1] += int(summary["won"])
        self.save()

    def record_medals(self, number, keys):
        """Store challenge medals.  Returns the ones that are new."""
        have = self.medals.setdefault(number, [])
        new = [key for key in keys if key in JOB_CHALLENGES.get(number, ()) and key not in have]
        if new:
            have.extend(new)
            self.save()
        elif not have:
            del self.medals[number]
        return new

    def award(self, keys):
        """Add achievements.  Returns the ones that are new."""
        new = [key for key in keys if key in ACHIEVEMENT_NAMES and key not in self.achievements]
        if new:
            self.achievements.extend(new)
            self.save()
        return new


def earned_achievements(progress, summary):
    """
    Which achievements does this finished job earn?  'summary' is the dictionary
    built by the play screen (won, level, captures, lives, steps, par, ...).
    """
    earned = []
    if not summary["won"]:
        if summary["lives"] <= 0:
            earned.append("stack_overflow")
        return earned
    earned.append("hello_world")
    if summary["assisted"]:
        earned.append("pair_programming")
        return earned
    if summary["times_seen"] == 0:
        earned.append("o1_escape")
    if summary["steps"] <= summary["par"]:
        earned.append("a_star")
    if summary["loot_left"] == 0:
        earned.append("greedy")
    if summary["gadgets_used"] == 0 and summary["moves_used"] == 0:
        earned.append("no_dependencies")
    if summary["lives"] == 1:
        earned.append("ctrl_z")
    if summary["pin_opened"] and summary["pin_fails"] == 0:
        earned.append("interview")
    if summary["level"] == LEVELS[-1].number:
        earned.append("human_in_loop")              # the coach's runs returned above: this one was played by hand
    if progress.cleared_count() == len(LEVELS):
        earned.append("full_time")
    if all(progress.stars(level.number) == 3 for level in LEVELS):
        earned.append("senior")
    if progress.medal_count() == TOTAL_MEDALS:
        earned.append("perfectionist")
    return earned
