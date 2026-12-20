"""
simulation_thief.py - A scripted thief used ONLY to create training data.

It is not an AI agent of the project.  Its job is to visit many different
places in many different situations:

    * it usually follows the mission (key -> door -> loot -> exit) with A*
    * sometimes it wanders to a random place instead
    * some games it is careful (avoids guards and views, runs away from a
      guard that is close), some games reckless
    * it makes random moves and waits now and then

All random choices come from the random.Random object it is given.
"""

from algorithms import astar
from environment.game import ACTION_VECTORS, ACTION_WAIT
from environment.mission import objective_target
from environment.security import manhattan_distance
from environment.vault_validator import reachable_tiles


FLEE_DISTANCE = 3        # a careful thief runs when a guard is this close


class SimulationThief:
    def __init__(self, rng):
        self.rng = rng
        self.mission_share = rng.choice([0.3, 0.6, 0.9])   # how often it is "on task"
        self.caution = rng.choice([0.0, 3.0, 12.0])        # extra A* cost for seen tiles
        self.random_move_chance = rng.uniform(0.05, 0.25)
        self.wait_chance = rng.uniform(0.0, 0.15)
        self.goal = None
        self.goal_is_mission = False
        self.goal_age = 0

    def choose_action(self, game):
        roll = self.rng.random()
        if roll < self.wait_chance:
            return ACTION_WAIT
        if roll < self.wait_chance + self.random_move_chance:
            return self.rng.randrange(1, 5)

        position = game.thief.position
        guards = [guard.position for guard in game.security.guards]
        if self.caution and any(manhattan_distance(position, g) <= FLEE_DISTANCE
                                for g in guards):
            return self._flee(game, guards)

        self.goal_age += 1
        if self.goal is None or self.goal == position or self.goal_age > 40:
            self._choose_goal(game)
        if self.goal_is_mission:
            self.goal = objective_target(game)
        if self.goal is None:
            return self.rng.randrange(0, 5)

        cost_function = None
        if self.caution:
            cost_function = self._careful_cost(game, guards)

        path = astar.find_path(
            game.vault, position, self.goal, extra_cost=cost_function,
            through_locked_doors=game.vault.is_locked_door(*self.goal))
        if path is None or len(path) < 2:
            self.goal = None
            return self.rng.randrange(1, 5)
        step = (path[1][0] - position[0], path[1][1] - position[1])
        for action, vector in ACTION_VECTORS.items():
            if vector == step:
                return action
        return ACTION_WAIT

    def _careful_cost(self, game, guards):
        """Extra A* cost for tiles that are being watched or are near a guard."""
        seen = set()
        for watcher in game.security.guards + game.security.cameras:
            seen |= watcher.visible_tiles

        def cost(tile):
            near = any(manhattan_distance(tile, g) <= FLEE_DISTANCE + 1 for g in guards)
            return self.caution if near or tile in seen else 0.0

        return cost

    def _flee(self, game, guards):
        """The move that gets farthest from the closest guard."""
        x, y = game.thief.position
        options = []
        for action, (dx, dy) in ACTION_VECTORS.items():
            tile = (x + dx, y + dy)
            if game.vault.is_walkable(*tile):
                distance = min(manhattan_distance(tile, g) for g in guards)
                options.append((distance, self.rng.random(), action))
        return max(options)[2]

    def _choose_goal(self, game):
        self.goal_age = 0
        self.goal_is_mission = self.rng.random() < self.mission_share
        if self.goal_is_mission:
            self.goal = objective_target(game)
        else:
            self.goal = self.rng.choice(sorted(reachable_tiles(game.vault)))
