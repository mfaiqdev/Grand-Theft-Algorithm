"""Controllers for gameplay and Algorithm Race. Each mission gets fresh state."""

from pathlib import Path
from ai.thief_goal_agent import ThiefGoalAgent
from algorithms import astar, bfs, greedy
from algorithms.route_follower import RouteFollower
from ai.security_controller import load_security_controller

try:
    from ai.security_controller import load_security_controller
except ModuleNotFoundError as exc:
    if exc.name != "ai.security_controller":
        raise

    # Older thief-only branch uses scripted security.
    def load_security_controller():
        return None


MODEL_PATH = Path(__file__).resolve().parent / "models" / "thief_goal_q_table.pkl"


class LearnedThiefController:
    """Use a trusted local Q-table without exploration or learning."""

    def __init__(self, model=MODEL_PATH):
        self.agent = ThiefGoalAgent()
        self.agent.load(model)

    @property
    def stats(self):
        return self.agent.stats

    def choose_action(self, state):
        return self.agent.choose_action(state, explore=False)

    def describe(self):
        return [
            f"Goal: {self.agent.goal_name()}",
            "Q-learning + A*",
            f"Plans: {self.stats.get('plans', 0)}",
        ]


# The four planners compared on the Algorithm Race screen
RACE_BFS = "bfs"
RACE_ASTAR = "astar"
RACE_GREEDY = "greedy"
RACE_LEARNING = "learning_thief"


def create_thief_controller(setup):
    """The AI thief in "Human vs AI".  'setup' is a mission.MissionSetup."""
    return LearnedThiefController(MODEL_PATH) if MODEL_PATH.is_file() else None


def create_ai_vs_ai_thief(setup):
    """The learning thief in "AI vs AI"."""
    return create_thief_controller(setup)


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
        return RouteFollower(planners[name])  # classical search walking the heist
    if name == RACE_LEARNING:
        return create_thief_controller(setup)
    return None
