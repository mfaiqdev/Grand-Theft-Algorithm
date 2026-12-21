"""
risk_aware.py - A* that avoids the tiles the learned risk model is worried about.

The learned model (ml/, a Random Forest) gives every walkable tile a risk from
0 to 1: how likely the thief is to be seen or caught soon after stepping there.
Here that number becomes an extra cost for A*:

    cost of a step = 1 + RISK_WEIGHT * risk(tile)

Manhattan distance stays the heuristic, so A* is still correct (the extra cost
only makes steps dearer, it never makes them cheaper than 1).

Guards and cameras move, so the risks are worked out again every
REFRESH_TICKS game ticks and the route is planned again from the new numbers.
Only A* can use costs.  BFS ignores them (it counts steps) and Greedy only
looks at the distance left, so they stay as they were.

Nothing here is trained: it only USES the saved model.  The thief's and the
Security AI's saved tables are not touched.
"""

from algorithms.route_follower import RouteFollower

RISK_WEIGHT = 20.0          # how much one unit of risk is worth, in steps (chosen on validation vaults)
REFRESH_TICKS = 2           # refresh the risks (and the route) this often
RISK_CHANGED = "risk changed"


class RiskAwareRouteFollower(RouteFollower):
    """A RouteFollower whose search adds the model's risk to every step."""

    def __init__(self, algorithm, model, weight=RISK_WEIGHT, refresh_ticks=REFRESH_TICKS):
        super().__init__(algorithm, replan=True)
        if weight < 0:
            raise ValueError("weight must not be negative")
        self.model = model
        self.weight = weight
        self.refresh_ticks = refresh_ticks
        self.game = None                   # the real game, needed to read guards and cameras
        self.risks = {}
        self._risk_tick = None
        self._risk_due = False

    def bind_game(self, game):
        """Give the follower the game it plays in (the screen does this)."""
        self.game = game
        self.risks = {}
        self._risk_tick = None

    def choose_action(self, state):
        self._refresh_risks()
        return super().choose_action(state)

    def walk_to_goal(self, state, goal):
        self._refresh_risks()
        return super().walk_to_goal(state, goal)

    def _refresh_risks(self):
        game = self.game
        self._risk_due = False
        if game is None:
            return
        tick = game.tick
        if self._risk_tick is not None and 0 <= tick - self._risk_tick < self.refresh_ticks:
            return
        first = self._risk_tick is None
        self._risk_tick = tick
        self.risks = self.model.risk_map(game)
        weight, risks = self.weight, self.risks
        self.extra_cost = lambda tile: weight * risks.get(tile, 0.0)
        self._risk_due = not first         # the first plan already uses the new numbers

    def _reason_to_plan(self, game, position, target):
        reason = super()._reason_to_plan(game, position, target)
        if reason is None and self._risk_due and len(self.path) >= 2:
            return RISK_CHANGED
        return reason

    def _plan(self, game, position, target, reason):
        super()._plan(game, position, target, reason)
        if reason == RISK_CHANGED:
            self.replans += 1              # a plan caused by a change, like the other replans

    def describe(self):
        lines = super().describe()
        lines.insert(1, f"Risk model: {self.model.name} (weight {self.weight:g})")
        return lines
