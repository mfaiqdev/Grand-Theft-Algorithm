"""
challenges.py - Three optional challenges per job, and the medals they earn.

A challenge is judged from the same summary the debrief shows (lives lost,
times seen, loot left, gadgets used, steps, wrong codes).  A job finished by
the AI coach earns no medal.
"""

CHALLENGES = {      # key -> (name, what to do, test on the job summary)
    "clean": ("Untouchable", "Escape without losing a life", lambda s: s["captures"] == 0),
    "ghost": ("Ghost", "Never get spotted", lambda s: s["times_seen"] == 0),
    "greedy": ("Clean Sweep", "Take every piece of loot", lambda s: s["loot_left"] == 0),
    "bare": ("Bare Hands", "Use no gadgets", lambda s: s["gadgets_used"] == 0),
    "swift": ("Short Circuit", "At most 1.3 times the shortest route", lambda s: s["steps"] <= s["par"] * 1.3),
    "quiet": ("First Try", "Open the lock without a wrong code", lambda s: s["pin_fails"] == 0),
}
JOB_CHALLENGES = {
    1: ("clean", "greedy", "swift"), 2: ("ghost", "clean", "bare"), 3: ("quiet", "greedy", "swift"),
    4: ("clean", "bare", "greedy"), 5: ("quiet", "ghost", "swift"), 6: ("clean", "greedy", "bare"),
    7: ("swift", "quiet", "clean"), 8: ("clean", "greedy", "quiet"),
}
TOTAL_MEDALS = sum(len(keys) for keys in JOB_CHALLENGES.values())


def for_job(number):
    """[(key, name, text)] for a job (empty for the Daily Heist)."""
    return [(key,) + CHALLENGES[key][:2] for key in JOB_CHALLENGES.get(number, ())]


def earned(number, summary):
    """Keys of this job's challenges that the finished run met."""
    if not summary["won"] or summary["assisted"]:
        return []
    return [key for key in JOB_CHALLENGES.get(number, ()) if CHALLENGES[key][2](summary)]
