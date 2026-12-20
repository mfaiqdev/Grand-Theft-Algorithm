"""
event_log.py - Turns what REALLY happened in a game into short messages.

The Sentinel panel shows these messages.  Nothing is invented: every message
comes from an event returned by game.step(), from a change of the alert level,
or from a guard changing what it is doing.

    log = EventLog(game)
    state, reward, done, info = game.step(action)
    log.update(info)
    log.entries     -> list of (tick, kind, message), oldest first
"""

from environment import game as rules
from environment.security import MODE_CHASE, MODE_RETURN

# kinds (the GUI chooses a colour for each)
KIND_GOOD = "good"        # good for the thief
KIND_WARNING = "warning"
KIND_DANGER = "danger"
KIND_INFO = "info"

EVENT_MESSAGES = {
    rules.EVENT_KEY_COLLECTED: (KIND_GOOD, "Thief collected the key"),
    rules.EVENT_DOOR_UNLOCKED: (KIND_GOOD, "Locked door opened with the key"),
    rules.EVENT_DOOR_LOCKED: (KIND_INFO, "Door is locked: a key is needed"),
    rules.EVENT_LOOT_COLLECTED: (KIND_GOOD, "Thief collected loot"),
    rules.EVENT_ENERGY_COLLECTED: (KIND_GOOD, "Thief picked up an energy cell"),
    rules.EVENT_ENTERED_RESTRICTED: (KIND_WARNING, "Thief entered a restricted area"),
    rules.EVENT_SPOTTED_BY_CAMERA: (KIND_DANGER, "Camera spotted the thief"),
    rules.EVENT_SPOTTED_BY_GUARD: (KIND_DANGER, "A guard spotted the thief"),
    rules.EVENT_NEED_LOOT: (KIND_INFO, "Exit refused: no loot yet"),
    rules.EVENT_ESCAPED: (KIND_GOOD, "Thief escaped"),
    rules.EVENT_CAUGHT: (KIND_DANGER, "Thief caught"),
    rules.EVENT_EXHAUSTED: (KIND_DANGER, "Thief ran out of energy"),
    rules.EVENT_TIMEOUT: (KIND_WARNING, "Step limit reached: timeout"),
}


class EventLog:
    def __init__(self, game, limit=100):
        self.game = game
        self.limit = limit                # keep only the newest messages
        self.entries = []
        self._remember()

    def update(self, info):
        """Add messages for everything that changed in the latest step."""
        for event in info["events"]:
            if event in EVENT_MESSAGES:
                self._add(*EVENT_MESSAGES[event])

        if self.game.alert_level != self._alert:
            raised = self.game.alert_level > self._alert
            word = "raised" if raised else "lowered"
            self._add(KIND_WARNING if raised else KIND_INFO,
                      "Alert " + word + " to " + rules.ALERT_NAMES[self.game.alert_level])

        for number, guard in enumerate(self.game.security.guards):
            old_mode = self._guard_modes[number]
            if guard.mode == old_mode:
                continue
            name = "Guard " + str(number + 1)
            if guard.mode == MODE_CHASE:
                if self.game.thief.position in guard.visible_tiles:
                    self._add(KIND_DANGER, name + " started chasing the thief")
                else:
                    self._add(KIND_WARNING, name + " is investigating a sighting")
            elif guard.mode == MODE_RETURN:
                self._add(KIND_INFO, name + " gave up and is going back")
            else:
                self._add(KIND_INFO, name + " resumed patrol")
        self._remember()

    def _remember(self):
        self._alert = self.game.alert_level
        self._guard_modes = [guard.mode for guard in self.game.security.guards]

    def _add(self, kind, message):
        self.entries.append((self.game.tick, kind, message))
        del self.entries[:-self.limit]
