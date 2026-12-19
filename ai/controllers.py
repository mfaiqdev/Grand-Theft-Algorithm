"""
controllers.py - THE PLACE WHERE AI AGENTS PLUG INTO THE GAME SCREENS.

The three classical racers (BFS, A*, Greedy) are connected: each one is an
algorithms.route_follower.RouteFollower that plans with its search and walks
the heist.  The other functions still return None, so those screens show
"Awaiting AI Integration".

A "controller" is any object with this method:

    choose_action(state) -> action number (0 WAIT, 1 UP, 2 DOWN, 3 LEFT, 4 RIGHT)
                            'state' is the dictionary from game.get_state()

and, optionally, this one, to show its thinking in the decision panel:

    describe() -> list of short text lines, e.g. ["Goal: get key", "Q: 4.2"]

To connect an agent, create it in the matching function and return it.  The
screens create a new controller every time a mission starts or restarts.

Example (once a trained Q-table exists):

    class QThiefController:
        def __init__(self, agent):
            self.agent = agent
        def choose_action(self, state):
            return self.agent.choose_action(state, explore=False)
"""

from algorithms import astar, bfs, greedy
from algorithms.route_follower import RouteFollower
from ai.security_controller import load_security_controller

# The four planners compared on the Algorithm Race screen
RACE_BFS = "bfs"
RACE_ASTAR = "astar"
RACE_GREEDY = "greedy"
RACE_LEARNING = "learning_thief"


def create_thief_controller(setup):
    """The AI thief in "Human vs AI".  'setup' is a mission.MissionSetup."""
    return None


def create_ai_vs_ai_thief(setup):
    """The learning thief in "AI vs AI"."""
    return None


def create_security_controller(setup):
    """
    The learning security in "AI vs AI".

    Loads the trained notebook (ai/models/security_q.pkl, made by
    tools/train_security.py).  Returns None if there is no saved model, and the
    screen then says "Security: built-in rules for now".  Unlike the other
    controllers, its choose_action() takes the Game (see ai/security_controller.py).
    """
    return load_security_controller()


def create_race_controller(name, setup):
    """One of the four Algorithm Race competitors (see the RACE_ names above)."""
    planners = {RACE_BFS: bfs, RACE_ASTAR: astar, RACE_GREEDY: greedy}
    if name in planners:
        return RouteFollower(planners[name])    # classical search walking the heist
    return None                                 # the learning thief is not connected yet
