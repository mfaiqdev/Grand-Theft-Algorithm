"""
security_controller.py - Plugs the trained Security AI into the game screens.

The screens (and environment/session.py) use this like a thief controller, with
one difference: security needs the whole Game (guards, doors), not just the
state dictionary, so choose_action() takes the Game.

    controller = load_security_controller()      # None if no model is saved
    action = controller.choose_action(game)      # one of the SECURITY_ actions
    controller.describe()                        # short lines for the screen

The controller only USES what was learned (no random exploring), and it waits
in any situation the AI never met during training.
"""

import os

from ai.security_agent import SecurityAgent
from ai.security_state import get_security_state, describe_state
from environment.game import SECURITY_WAIT, SECURITY_ACTION_NAMES, ALERT_NAMES

MODEL_PATH = os.path.join(os.path.dirname(__file__), "models", "security_q.pkl")


class SecurityController:
    def __init__(self, agent):
        self.agent = agent
        self.last_action = SECURITY_WAIT
        self.last_state = None

    def choose_action(self, game):
        """The security action for this tick."""
        state = get_security_state(game)
        if state in self.agent.table.q:
            action = self.agent.choose_action(state, explore=False)
        else:
            action = SECURITY_WAIT            # never seen in training: do nothing
        self.last_state = state
        self.last_action = action
        return action

    def describe(self):
        """Up to three short lines for the 'Learning Security' panel."""
        if self.last_state is None:
            return ["Waiting for the first step"]
        _zone, alert, _doors, _loot, open_door, free_guard = self.last_state
        guard = ["none", "near", "medium", "far"][free_guard]
        return [SECURITY_ACTION_NAMES[self.last_action],
                f"alert {ALERT_NAMES[alert]}  |  free guard: {guard}",
                "open door: " + ("yes" if open_door else "no")]

    def describe_state(self):
        return describe_state(self.last_state) if self.last_state else ""


_loaded = {}      # (path, file time) -> agent, so the file is read only once


def load_security_controller(path=MODEL_PATH):
    """
    The controller with the saved notebook, or None if there is no file.

    The screens ask for a controller often (the setup screen on every redraw),
    so the notebook is read once and reused.  The controller never changes it.
    """
    if not os.path.exists(path):
        return None
    key = (path, os.path.getmtime(path))
    if key not in _loaded:
        agent = SecurityAgent()
        agent.load(path)
        _loaded.clear()
        _loaded[key] = agent
    return SecurityController(_loaded[key])
