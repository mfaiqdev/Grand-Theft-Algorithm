"""
coach.py - "Need a hand?"  The trained Thief AI plays the job for the player.

The moves come from the project's real learning thief
(ai/controllers.LearnedThiefController): its Q-table picks a goal from the
seven-value state and its weighted A* walks there, re-planning every tick.
Nothing is scripted and no route is stored.

The agent was trained before lives and signature moves existed, so the coach
adds exactly one rule of its own, and says so on screen: when a guard is close
enough to be hit, it presses the signature-move button.  Guards that are out
cold are shown to the agent as standing far away, because for those few
seconds they really are harmless (they keep their place in the list, so the
agent still matches every other guard to its patrol route).

explain() returns what the agent just decided, for the optional "AI notes"
panel: the state key, the Q-value of each goal it could choose, the goal it
picked and the reward the last step earned.
"""

from ai.controllers import LearnedThiefController, MODEL_PATH
from ai.thief_goal_agent import GOAL_NAMES, make_goal_state_key
from environment.game import ACTION_NAMES
from environment.security import MODE_CHASE, manhattan_distance

STATE_LABELS = ("has key", "key used", "has loot", "energy band", "alert", "guard distance")
STUN_MARGIN = 3             # a guard this close to waking up counts as awake again
PANIC_DISTANCE = 3          # use the move when an awake guard is this close...
FAR_AWAY = -99              # where a guard that is out cold is "moved" for the agent


def coach_available():
    return MODEL_PATH.is_file()


class Coach:
    def __init__(self, game):
        self.game = game
        game.auto_locks = True              # an agent cannot type a code: the key alone opens the lock
        self.controller = LearnedThiefController()
        self.last_state_key = None
        self.last_action = 0
        self.last_reward = 0.0
        self.moves_pressed = 0
        self.steps = 0

    def _state_for_agent(self):
        state = self.game.get_state()
        stun = self.game.security.stun
        state["guards"] = [guard if stun[index] <= STUN_MARGIN else dict(guard, x=FAR_AWAY, y=FAR_AWAY)
                           for index, guard in enumerate(state["guards"])]
        return state

    def _should_use_move(self):
        game = self.game
        if not game.move_ready():
            return False
        for index in game.move_targets():
            guard = game.security.guards[index]
            if game.security.is_stunned(index):
                continue
            close = manhattan_distance(guard.position, game.thief.position) <= PANIC_DISTANCE
            if guard.mode == MODE_CHASE or close:      # ...or it is already chasing
                return True
        return False

    def act(self, security_action=None):
        """Play one tick.  Returns the (state, reward, done, info) of game.step()."""
        if self._should_use_move() and self.game.use_move():
            self.moves_pressed += 1
        state = self._state_for_agent()
        self.last_state_key = make_goal_state_key(state)
        self.last_action = self.controller.choose_action(state)
        result = self.game.step(self.last_action, security_action)
        self.last_reward = result[1]
        self.steps += 1
        return result

    def explain(self):
        agent = self.controller.agent
        key = self.last_state_key
        row = agent.table.q.get(key, {}) if key is not None else {}
        choices = sorted(((row.get(goal, 0.0), GOAL_NAMES[goal]) for goal in row), reverse=True)
        return {
            "state": list(zip(STATE_LABELS, key)) if key is not None else [],
            "goal": agent.goal_name() if agent.goal is not None else "-",
            "q_values": [(name, value) for value, name in choices],
            "action": ACTION_NAMES[self.last_action],
            "reward": self.last_reward,
            "plans": agent.stats.get("plans", 0),
            "moves_pressed": self.moves_pressed,
        }
