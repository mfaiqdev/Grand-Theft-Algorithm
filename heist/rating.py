"""
rating.py - How good was that heist?  The project's own algorithms decide.

"Par" for a job is not a number somebody typed in.  It is the number of steps
the project's A* needs to walk the whole heist (key, lock, loot, exit) on that
map with security switched off, measured with the same RouteFollower the
Algorithm Race uses.  The debrief screen compares the player with it.

    1 star   escaped
    2 stars  ... without losing a life
    3 stars  ... and within STAR_FACTOR x par steps
A job finished by the AI coach earns one star at most.
"""

from algorithms import astar, bfs, greedy
from algorithms.route_follower import RouteFollower
from environment.game import Game, STATUS_WON

STAR_FACTOR = 1.6
_cache = {}

GRADES = [      # (steps / par up to, grade, comment)
    (1.05, "A* GRADE", "Optimal. Dijkstra would shake your hand."),
    (1.35, "ADMISSIBLE", "Never overestimated the distance. Much."),
    (STAR_FACTOR, "GREEDY", "Fast, confident and only slightly wrong."),
    (2.4, "BREADTH-FIRST", "You visited everything, level by level. Thorough."),
    (99.0, "DFS TOURIST", "You explored every dead end to its very end."),
]


def run_planner(level, algorithm, limit=3000):
    """Walk the whole job with one search and no security.  Returns (steps, explored, won)."""
    game = Game(with_security=False, seed=level.seed)
    walker = RouteFollower(algorithm)
    state = game.get_state()
    steps = 0
    while not game.is_over() and steps < limit:
        state, _reward, _done, _info = game.step(walker.choose_action(state))
        steps += 1
    return steps, int(walker.stats.get("states", 0)), game.status == STATUS_WON


def par_steps(level):
    if level.seed not in _cache:
        _cache[level.seed] = run_planner(level, astar)[0]
    return _cache[level.seed]


def planner_table(level):
    """Steps and explored tiles of BFS, A* and Greedy on this job, for the debrief."""
    key = ("table", level.seed)
    if key not in _cache:
        _cache[key] = [(name, *run_planner(level, module)[:2])
                       for name, module in (("BFS", bfs), ("A*", astar), ("Greedy", greedy))]
    return _cache[key]


def grade(steps, par):
    ratio = steps / max(1, par)
    for limit, name, comment in GRADES:
        if ratio <= limit:
            return name, comment
    return GRADES[-1][1], GRADES[-1][2]


def stars(won, captures, steps, par, assisted=False):
    if not won:
        return 0
    if assisted:
        return 1
    return 1 + int(captures == 0) + int(captures == 0 and steps <= par * STAR_FACTOR)
