"""
session.py - One mission being played, by a person or by a controller.

A MissionRun bundles everything a screen needs: the game, the recorder for the
results, the event log and (optionally) the AI controller.  No graphics here.
"""

from environment.game import Game, MAX_EPISODE_STEPS
from environment.mission import MissionRecorder, SECURITY_NONE
from environment.event_log import EventLog


class MissionRun:
    def __init__(self, setup, controller=None, security_controller=None):
        self.setup = setup
        self.controller = controller           # None = a human, or nobody yet
        self.security_controller = security_controller   # None = built-in guards only
        self.game = Game(with_security=getattr(setup, "security", None) != SECURITY_NONE, seed=setup.seed)
        self.recorder = MissionRecorder(self.game)
        self.log = EventLog(self.game)
        self.last_reward = 0.0

    @property
    def over(self):
        return self.game.is_over()

    def step(self, action):
        """Do one action and remember what happened.  Returns the events."""
        if self.over:
            return []
        security_action = None
        if self.security_controller is not None:
            security_action = self.security_controller.choose_action(self.game)
        _state, reward, _done, info = self.game.step(action, security_action)
        self.last_reward = reward
        self.recorder.record(info)
        self.log.update(info)
        return info["events"]

    def controller_step(self):
        """
        Let the connected controller play one step.  Computer players are cut
        off after MAX_EPISODE_STEPS and the mission ends as "timeout".
        """
        if self.controller is None or self.over:
            return []
        events = self.step(self.controller.choose_action(self.game.get_state()))
        if not self.over and self.game.tick >= MAX_EPISODE_STEPS:
            self.game.mark_timeout()
            self.log.update({"events": self.game.events})
            events = events + self.game.events
        return events

    def controller_notes(self):
        """Text lines the controller wants to show, or an empty list."""
        describe = getattr(self.controller, "describe", None)
        return list(describe()) if describe else []

    def result(self):
        return self.recorder.result()
