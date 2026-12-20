"""
mission.py - Facts about one mission, worked out from the real game.

    MissionSetup      which vault and which opponent the player chose
    current_objective what the thief should do next
    MissionRecorder   keeps count while a mission is played, for the results

No graphics here, so training scripts can use it too.
"""

from environment.game import (
    STATUS_PLAYING, EVENT_SPOTTED_BY_CAMERA, EVENT_SPOTTED_BY_GUARD,
)

SECURITY_SCRIPTED = "scripted"       # the guards' built-in rules
SECURITY_LEARNING = "learning"       # the trained Security AI
SECURITY_NONE = "none"               # an empty facility: no guards or cameras (a pure race)


class MissionSetup:
    """The choices made on the setup screen."""

    def __init__(self, seed=None, security=SECURITY_SCRIPTED, risk_aware=False):
        self.seed = seed                  # None = the fixed demo vault
        self.security = security
        self.risk_aware = risk_aware      # Algorithm Race: A* also avoids tiles the learned model calls risky

    def vault_name(self):
        if self.seed is None:
            return "Demo vault"
        return "Vault seed " + str(self.seed)


def current_objective(game):
    """What the thief should do next."""
    thief = game.thief
    door_opened = any("o" in row for row in game.vault.grid)
    if thief.has_loot:
        return "Reach the EXIT"
    if not door_opened and not thief.has_key:
        return "Find the key"
    if not door_opened:
        return "Unlock the vault door"
    return "Steal the loot"


def objective_progress(game):
    """How many objectives are finished, from 0 to 4."""
    if game.status == "won":
        return 4
    if game.thief.has_loot:
        return 3
    if any("o" in row for row in game.vault.grid):
        return 2
    if game.thief.has_key:
        return 1
    return 0


class MissionRecorder:
    """Call record(info) after every game.step()."""

    def __init__(self, game):
        self.game = game
        self.times_spotted = 0
        self.peak_alert = game.alert_level

    def record(self, info):
        for event in info["events"]:
            if event in (EVENT_SPOTTED_BY_CAMERA, EVENT_SPOTTED_BY_GUARD):
                self.times_spotted += 1
        self.peak_alert = max(self.peak_alert, self.game.alert_level)

    def result(self):
        """A snapshot of how the mission went, as a plain dictionary."""
        game = self.game
        return {
            "seed": game.vault.seed,
            "outcome": game.status,
            "finished": game.status != STATUS_PLAYING,
            "steps": game.thief.steps_taken,
            "ticks": game.tick,
            "loot_count": game.thief.loot_count,
            "loot_value": game.thief.loot_value,
            "energy": game.thief.energy,
            "peak_alert": self.peak_alert,
            "times_spotted": self.times_spotted,
            "reward": game.total_reward,
        }


def objective_target(game):
    """The tile of the current objective, or None if there is none."""
    objective = current_objective(game)
    if objective == "Reach the EXIT":
        return game.vault.exit_pos
    if objective == "Find the key":
        wanted = ("key",)
    elif objective == "Unlock the vault door":
        doors = game.vault.locked_door_positions()
        return _nearest(game.thief.position, doors)
    else:
        wanted = ("gold", "gem")
    tiles = [pos for pos, item in game.vault.items.items() if item in wanted]
    return _nearest(game.thief.position, tiles)


def _nearest(origin, tiles):
    if not tiles:
        return None
    return min(tiles, key=lambda t: (abs(t[0] - origin[0]) + abs(t[1] - origin[1]), t))
