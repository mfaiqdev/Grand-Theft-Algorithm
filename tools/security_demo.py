"""
security_demo.py - Shows the Security AI work in the terminal.

Run it from the project folder:
    python -m tools.security_demo
"""

from ai.security_reward import security_reward
from ai.security_state import get_security_state, describe_state
from environment.game import (
    Game, ACTION_WAIT, ALERT_NAMES, SECURITY_ACTION_NAMES, ALERT_ALARM,
    SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_LOWER_ALERT,
    SECURITY_LOCK_DOOR, SECURITY_SEND_GUARD, DOOR_LOCK_TICKS,
)
from environment.security import MODE_CHASE


def show_alert_actions():
    """Security takes some actions while the thief stands still."""
    game = Game()
    actions = [SECURITY_WAIT, SECURITY_RAISE_ALERT, SECURITY_RAISE_ALERT,
               SECURITY_LOWER_ALERT, SECURITY_LOWER_ALERT]

    print("Security alert actions")
    print("Start: alert is", ALERT_NAMES[game.alert_level])
    for action in actions:
        game.step(ACTION_WAIT, action)
        print(f"Step {game.tick}: {SECURITY_ACTION_NAMES[action]:12}"
              f" -> alert is {ALERT_NAMES[game.alert_level]}")


def show_security_state():
    """What security knows, before and after the thief is seen."""
    game = Game()

    print("Security state")
    state = get_security_state(game)
    print("At the start:", state)
    print("  ", describe_state(state))

    # For the demo only: pretend a camera has just seen the thief here
    game.last_known_pos = (20, 4)
    game.alert_level = ALERT_ALARM
    state = get_security_state(game)
    print("Thief seen at (20, 4):", state)
    print("  ", describe_state(state))


def show_rewards():
    """Plays one real game with a scripted thief and totals security's points."""
    import random
    from ml.simulation_thief import SimulationThief

    game = Game(seed=5)
    thief = SimulationThief(random.Random(5))
    total = 0.0
    print("Security reward (seed 5, scripted thief, security only waits)")
    while not game.is_over() and game.tick < 300:
        _, _, _, info = game.step(thief.choose_action(game), SECURITY_WAIT)
        points = security_reward(game, info, SECURITY_WAIT)
        total += points
        if points != 0 and (game.is_over() or info["events"]):
            print(f"  Step {game.tick}: {points:+.1f}  events: {info['events']}")
    print(f"Game ended: {game.status} after {game.tick} steps, total = {total:+.1f}")


def show_lock_and_send():
    """Shows the LOCK DOOR and SEND GUARD actions on one real vault."""
    game = Game(seed=5)
    door = game.vault.locked_door_positions()[0]
    game.vault.unlock_door(*door)           # pretend the thief opened it
    game.last_known_pos = game.thief.position   # security saw the thief here

    print("Lock door and send guard (seed 5)")
    print("  Door", door, "is open. Locked doors:",
          len(game.vault.locked_door_positions()))
    game.step(ACTION_WAIT, SECURITY_LOCK_DOOR)
    print("  After", SECURITY_ACTION_NAMES[SECURITY_LOCK_DOOR] + ": locked doors:",
          len(game.vault.locked_door_positions()))

    for _ in range(DOOR_LOCK_TICKS):
        game.step(ACTION_WAIT)
    print("  After", DOOR_LOCK_TICKS, "ticks: locked doors:",
          len(game.vault.locked_door_positions()), "(the lock ran out)")

    guards = game.security.guards
    print("  Guards chasing before:", sum(g.mode == MODE_CHASE for g in guards))
    game.step(ACTION_WAIT, SECURITY_SEND_GUARD)
    print("  After", SECURITY_ACTION_NAMES[SECURITY_SEND_GUARD] + ": guards chasing:",
          sum(g.mode == MODE_CHASE for g in guards))


if __name__ == "__main__":
    show_alert_actions()
    print()
    show_security_state()
    print()
    show_rewards()
    print()
    show_lock_and_send()
