"""
play.py - One campaign job on screen.

    briefing -> playing -> (caught: lose a life, carry on) -> debrief
                   |-- keypad (E at a PIN lock)
                   |-- pause menu (P or Esc)
                   '-- AI coach ("Need a hand?")

The rules live in heist/game.py; this file reads the keyboard and mouse, steps
the game eight times a second and draws the HUD.  Where an algorithm from the
project is at work, it is the real one:

    click to walk     A* (algorithms/astar.py) plans the route to the clicked tile
    G  GlassBrain     algorithms/glassbrain.py runs the real A* generator to the
                      current objective and its path is drawn on the floor.
                      Only the path: the tiles A* looked at on the way are
                      counted in the tech notes (T), not drawn
    H  risk map       the Random Forest's tile risk (ml/).  While it is on, A*
                      plans with cost 1 + RISK_WEIGHT x risk, the same rule as
                      "A* Risk" in the Algorithm Race, for G and for clicks
    T  tech notes     Trap Detector verdict, the Security AI's last action,
                      the coach's Q-values
    debrief           par and the BFS / A* / Greedy table come from heist/rating.py
"""

import pygame

from ai.risk_aware import RISK_WEIGHT
from ai.security_controller import load_security_controller
from algorithms import astar
from algorithms.glassbrain import GlassBrain
from algorithms.grid_graph import GridGraph
from algorithms.trap_detector import GameTrapDetector
from environment import game as rules
from environment.game import ALERT_NAMES, SECURITY_ACTION_NAMES
from environment.mission import objective_target
from gui import hires
from gui.audio import audio
from gui.product import kit
from gui.product.board import Board, BOARD_X, BOARD_Y, BOARD_W, BOARD_H, TILE, tile_at
from gui.theme import WINDOW_WIDTH, WINDOW_HEIGHT
from heist import challenges, rating, writing
from heist.coach import Coach, coach_available
from heist.crew import CREW_BY_KEY, GADGETS_BY_KEY
from heist.game import (
    HeistGame, LIVES, EVENT_LIFE_LOST, EVENT_DOOR_RELOCKED, EVENT_POWER_OUT, EVENT_POWER_BACK,
    EVENT_LOCK_PUZZLE,
)
from gui.risk_overlay import RiskOverlay
from heist.levels import LEVELS, LEVELS_BY_NUMBER
from heist.progress import earned_achievements, ACHIEVEMENT_NAMES

# The card at the end of a job: figures on the left, words on the right (see _draw_debrief).
RESULT_CARD = pygame.Rect(130, 50, 1020, 620)
RESULT_STAGE = pygame.Rect(RESULT_CARD.x + 16, RESULT_CARD.y + 20, 378, RESULT_CARD.height - 60)
RESULT_WORDS = pygame.Rect(RESULT_STAGE.right + 20, RESULT_CARD.y, RESULT_CARD.right - 24 - RESULT_STAGE.right - 20,
                           RESULT_CARD.height)

TICK = 0.125                # seconds per game tick
CAPTURE_TIME = 1.7          # the "CAUGHT!" interruption
MOVE_KEYS = {
    pygame.K_w: rules.ACTION_UP, pygame.K_UP: rules.ACTION_UP,
    pygame.K_s: rules.ACTION_DOWN, pygame.K_DOWN: rules.ACTION_DOWN,
    pygame.K_a: rules.ACTION_LEFT, pygame.K_LEFT: rules.ACTION_LEFT,
    pygame.K_d: rules.ACTION_RIGHT, pygame.K_RIGHT: rules.ACTION_RIGHT,
}
STEP_ACTION = {(0, -1): rules.ACTION_UP, (0, 1): rules.ACTION_DOWN,
               (-1, 0): rules.ACTION_LEFT, (1, 0): rules.ACTION_RIGHT}
EVENT_SOUNDS = {
    rules.EVENT_KEY_COLLECTED: "key_pickup", rules.EVENT_LOOT_COLLECTED: "loot_pickup",
    rules.EVENT_ENERGY_COLLECTED: "energy_pickup", rules.EVENT_DOOR_UNLOCKED: "door_unlock",
    rules.EVENT_DOOR_LOCKED: "door_denied", rules.EVENT_ENTERED_RESTRICTED: "restricted",
    rules.EVENT_SPOTTED_BY_GUARD: "spotted_guard", rules.EVENT_SPOTTED_BY_CAMERA: "spotted_camera",
    rules.EVENT_NEED_LOOT: "door_denied", EVENT_DOOR_RELOCKED: "door_relock",
    EVENT_POWER_OUT: "power_down", EVENT_POWER_BACK: "power_up",
}
EVENT_WORDS = {
    rules.EVENT_KEY_COLLECTED: ("KEY!", kit.YELLOW), rules.EVENT_LOOT_COLLECTED: ("KA-CHING!", kit.YELLOW),
    rules.EVENT_ENERGY_COLLECTED: ("+25", kit.GREEN), rules.EVENT_DOOR_UNLOCKED: ("CLICK!", kit.GREEN),
    rules.EVENT_DOOR_LOCKED: ("LOCKED", kit.RED), rules.EVENT_NEED_LOOT: ("NO LOOT, NO EXIT", kit.RED),
    rules.EVENT_SPOTTED_BY_GUARD: ("OYE!", kit.RED), rules.EVENT_SPOTTED_BY_CAMERA: ("SPOTTED!", kit.PURPLE),
    EVENT_POWER_OUT: ("BIJLI GAYI!", kit.YELLOW), EVENT_POWER_BACK: ("BIJLI AA GAYI!", kit.MINT),
}
DARK_FADE = 3.0             # how fast the lights go out and come back (per second)
GADGET_SOUNDS = {"smoke": "smoke", "mouse": "squeak", "jammer": "jam", "drink": "gulp",
                 "id": "beep_ok", "emp": "zap", "uv": "beep_ok", "decoy": "jam"}
ALERT_WORDS = ["ALL QUIET", "SUSPICIOUS", "ALARM!"]
ALERT_COLOURS = [kit.MINT, kit.YELLOW, kit.RED]


class PlayScreen:
    music = "heist"
    mute_key = False            # M is not needed here; keys are busy

    def __init__(self, app, level, coached=False):
        self.app = app
        self.level = level
        self.thief = CREW_BY_KEY[app.progress.thief]
        self.kit = app.progress.packed_kit(self.thief)
        self.game = HeistGame(level, self.thief, self.kit)
        self.board = Board(level, self.game.vault)
        self.security_ai = load_security_controller() if level.learning_security else None
        self.coach = Coach(self.game) if coached and coach_available() else None
        self.assisted = self.coach is not None
        self.trap = GameTrapDetector()
        self.trap_ok = True
        self.phase = "brief"
        self.time = 0.0
        self.clock = 0.0            # seconds since the last tick
        self.phase_time = 0.0
        self.held = []              # movement keys held down, newest last
        self.path = []              # tiles still to walk after a click
        self.show_route = False
        self.tech = self.coach is not None
        self.route = None
        self.speech = ""
        self.speech_time = 0.0
        # Tips are for a first visit: a job that was already cleared plays without them.
        self.tips = [] if app.progress.is_cleared(level.number) else list(level.tutorial)
        self.dark_amount = 0.0      # 0 = lights on, 1 = a power cut in full darkness
        self.moved = False
        self.pin_text = ""
        self.pin_shake = 0.0
        self.pin_mode = "code"      # "code" (key in hand) or "riddle" (keypad lock, no key)
        self.pin_door = None
        self.pin_length = 4
        self.risk = None            # the learned-risk heat map (H), made when first asked for
        self.show_risk = False
        self.brain = None           # the last GlassBrain view (BrainView) of A* to the objective
        self.safe_moves = ""
        self.menu = []              # buttons of the pause menu or the debrief
        self.selected = 0
        self.summary = None
        self.medals_now = []        # challenge keys met on this run
        self.new_medals = []
        self.new_trophies = []
        self.unlocked = None
        self.last_alert = 0
        self.rejection = writing.REJECTIONS[(level.number * 3 + app.progress.fails.get(level.number, 0))
                                            % len(writing.REJECTIONS)]
        self.cursor = None

    # ---------------------------------------------------------------- helpers --
    def say(self, words, seconds=4.0):
        self.speech = words
        self.speech_time = seconds

    def tip(self, trigger):
        """Show the next tutorial line that waits for this trigger (each is shown once)."""
        for index, (wanted, words) in enumerate(self.tips):
            if wanted == trigger:
                del self.tips[index]
                self.say(words, 7.0)
                return True
        return False

    def objective(self):
        game, thief = self.game, self.game.thief
        if thief.has_loot:
            return "GET TO THE GREEN EXIT"
        locked = bool(game.vault.locked_doors) and not self._loot_reachable()
        if locked and thief.has_key:
            return "OPEN THE RED LOCK"
        if locked:
            return "FIND THE GOLD KEY" + ("  /  OR CRACK THE KEYPAD" if self.level.pin else "")
        return "GRAB THE LOOT"

    def _loot_reachable(self):
        return objective_target(self.game) in [tile for tile, kind in self.game.vault.items.items()
                                               if kind in ("gold", "gem")]

    def _risk_cost(self):
        """With the risk map on: the extra cost A* pays per tile (None when it is off)."""
        if not self.show_risk or self.risk is None or not self.risk.risks:
            return None
        risks = self.risk.risks
        return lambda tile: RISK_WEIGHT * risks.get(tile, 0.0)

    def _path_to(self, tile):
        return astar.find_path(self.game.vault, self.game.thief.position, tile,
                               through_locked_doors=True, extra_cost=self._risk_cost())

    def _plan_route(self):
        """Run GlassBrain (the real A*, one expansion at a time) to the objective."""
        target = objective_target(self.game)
        if target is None:
            self.brain = None
            return None
        graph = GridGraph(self.game.vault, through_locked_doors=True, extra_cost=self._risk_cost())
        self.brain = GlassBrain(astar, graph, self.game.thief.position, target).run_to_end()
        return self.brain.path

    # ------------------------------------------------------------------ input --
    def handle_event(self, event):
        if event.type == pygame.KEYUP and event.key in self.held:
            self.held.remove(event.key)
        if self.phase == "brief":
            if (event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER)) \
                    or (event.type == pygame.MOUSEBUTTONDOWN and event.button == 1):
                self._start()
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.app.show_jobs()
        elif self.phase in ("paused", "over"):
            self._menu_event(event)
        elif self.phase == "pin":
            self._pin_event(event)
        elif self.phase == "play":
            self._play_event(event)

    def _start(self):
        self.phase = "play"
        audio.play("mission_start")
        if self.coach:
            self.say(writing.pick(writing.COACH_LINES), 5.0)
        elif not self.tip("start") and self.level.intro:
            self.say(self.level.intro[-1], 4.0)

    def _play_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            self.cursor = tile_at(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._click(event.pos)
            return
        if event.type != pygame.KEYDOWN:
            return
        key = event.key
        if key in (pygame.K_p, pygame.K_ESCAPE):
            self._pause()
        elif key == pygame.K_t:
            self.tech = not self.tech
            audio.play("ui_toggle")
        elif key == pygame.K_g:
            self.show_route = not self.show_route
            if self.show_route:
                self.route = self._plan_route()
            audio.play("ui_toggle")
        elif key == pygame.K_h:
            self.show_risk = not self.show_risk
            if self.show_risk and self.risk is None:
                self.risk = RiskOverlay(self.game)
            audio.play("ui_toggle")
        elif self.coach:
            if key == pygame.K_SPACE:
                self.coach = None
                self.game.auto_locks = False        # from here on the locks ask their code again
                self.say("Your turn. No pressure.", 4.0)
                audio.play("ui_confirm")
        elif key in MOVE_KEYS:
            self.held.append(key)
            self.path = []
        elif key == pygame.K_q:
            self._signature()
        elif key == pygame.K_v:
            self._vent()
        elif key == pygame.K_e:
            self._open_keypad()
        elif pygame.K_1 <= key <= pygame.K_4:
            self._gadget(key - pygame.K_1)

    def _click(self, position):
        for index, rect in enumerate(self._slot_rects()):
            if rect.collidepoint(position):
                if index == 0:
                    self._signature()
                else:
                    self._gadget(index - 1)
                return
        if self._pause_rect().collidepoint(position):
            self._pause()
            return
        tile = tile_at(position)
        if tile is None or self.coach:
            return
        if tile in (self.game.pin_door_in_reach(), self.game.lock_in_reach() if self.game.thief.has_key else None):
            self._open_keypad()
            return
        path = self._path_to(tile)
        if path and len(path) > 1:
            self.path = list(path[1:])
            self.held = []
            audio.play("ui_click")
        else:
            audio.play("door_denied")

    def _signature(self):
        if self.coach:
            return
        if not self.game.move_ready():
            self.say("Signature move is still cooling down.", 2.0)
            audio.play("door_denied")
        elif not self.game.use_move():
            self.say("No guard in reach. Get closer, carefully.", 2.5)
            audio.play("door_denied")
        else:
            audio.play("stun")
            self._show_effects()

    def _vent(self):
        game = self.game
        if game.use_vent():
            self.path = []
            self.held = []
            audio.play("whoosh")
            self._show_effects()
            self.say("Underground. Economy class.", 3.0)
        elif game.vent_here() is not None:
            self.say(f"The vent needs {game.vent_cooldown / 8.0:.0f} more seconds.", 2.0)
            audio.play("door_denied")
        else:
            self.say("Stand on a vent grate first.", 2.0)

    def _gadget(self, slot):
        if self.coach or slot >= len(self.kit):
            return
        key = self.kit[slot]
        if key == "uv" and self.game.can_use(key) and not self.game.code_locks():
            self.say("No lock left to read. The torch stays in your pocket.", 3.0)
            audio.play("door_denied")
        elif self.game.use_gadget(key):
            audio.play(GADGET_SOUNDS.get(key, "ui_confirm"))
            self.say(GADGETS_BY_KEY[key].joke, 4.0)
            self._show_effects()
        else:
            audio.play("door_denied")

    def _show_effects(self):
        for effect in self.game.pop_effects():
            self.board.show(effect, self.thief.key)

    # -- the lock dialog ----------------------------------------------------------
    # Two kinds: "code" (you hold the key: type the tag's code the way this lock wants
    # it) and "riddle" (no key, a keypad lock: answer the three DSA clues).
    def _open_keypad(self):
        game = self.game
        door = game.lock_in_reach()
        if door is not None and game.thief.has_key:
            self.pin_mode, self.pin_door, self.pin_length = "code", door, len(game.code)
        elif game.pin_door_in_reach() is not None:
            self.pin_mode, self.pin_door, self.pin_length = "riddle", game.pin_door_in_reach(), len(self.level.pin_code)
        else:
            if door is not None:
                self.say("Taala. You need the gold key for this lock.", 3.0)
            elif self.level.pin:
                self.say("Stand next to the red lock to use the keypad.", 3.0)
            return
        self.phase = "pin"
        self.pin_text = ""
        self.held = []
        audio.play("ui_toggle")

    def _keypad_buttons(self):
        """[(label, rect)] of the clickable keys: 1-9, delete, 0, OK."""
        labels = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "DEL", "0", "OK"]
        left, top = 760, 250
        return [(label, pygame.Rect(left + (index % 3) * 78, top + (index // 3) * 66, 68, 56))
                for index, label in enumerate(labels)]

    def _pin_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for label, rect in self._keypad_buttons():
                if rect.collidepoint(event.pos):
                    self._pin_press(label)
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE:
            self.phase = "play"
            self.path = []
        elif event.key == pygame.K_BACKSPACE:
            self._pin_press("DEL")
        elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self._pin_press("OK")
        elif event.unicode.isdigit():
            self._pin_press(event.unicode)

    def _pin_press(self, label):
        if label == "DEL":
            self.pin_text = self.pin_text[:-1]
            audio.play("keytap")
        elif label == "OK":
            if len(self.pin_text) == self.pin_length:
                self._pin_submit()
        elif len(self.pin_text) < self.pin_length:
            self.pin_text += label
            audio.play("keytap")

    def _pin_submit(self):
        game = self.game
        if self.pin_mode == "code":
            opened = game.solve_lock(self.pin_text, self.pin_door)
        else:
            opened = game.try_pin(self.pin_text)
        audio.play("unlock" if opened else "beep_bad")
        self._show_effects()
        if opened:
            self.phase = "play"
            audio.play("door_unlock")
            self.say("Khul ja sim sim." if self.pin_mode == "code" else "Finally, an interview that went well.", 4.0)
            self.tip(rules.EVENT_DOOR_UNLOCKED)
        else:
            self.pin_text = ""
            self.pin_shake = 0.4

    # -- menus -------------------------------------------------------------------
    def _pause(self):
        self.phase = "paused"
        self.held = []
        self.selected = 0
        audio.set_ducked(True)
        audio.play("ui_toggle")
        entries = [("RESUME", "resume"), ("RESTART JOB", "retry")]
        if coach_available():
            entries.append(("NEED A HAND? WATCH THE AI", "coach"))
        entries += [("HOW TO PLAY", "how"), ("SETTINGS", "settings"), ("PICK A JOB", "jobs"), ("MAIN MENU", "home")]
        self.menu = self._column(entries, 226, step=54)

    @staticmethod
    def _column(entries, top, width=420, centre=WINDOW_WIDTH // 2, step=58):
        return [kit.Button(label, action, (centre - width // 2, top + index * step, width, 46), size=24)
                for index, (label, action) in enumerate(entries)]

    def _menu_event(self, event):
        if event.type == pygame.MOUSEMOTION:
            for index, button in enumerate(self.menu):
                if button.rect.collidepoint(event.pos) and index != self.selected:
                    self.selected = index
                    audio.play("ui_hover")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            for button in self.menu:
                if button.rect.collidepoint(event.pos):
                    self._menu_action(button.action)
                    return
        elif event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_ESCAPE, pygame.K_p) and self.phase == "paused":
                self._menu_action("resume")
            elif event.key in (pygame.K_UP, pygame.K_w, pygame.K_LEFT, pygame.K_a):
                self.selected = (self.selected - 1) % len(self.menu)
                audio.play("ui_hover")
            elif event.key in (pygame.K_DOWN, pygame.K_s, pygame.K_RIGHT, pygame.K_d, pygame.K_TAB):
                self.selected = (self.selected + 1) % len(self.menu)
                audio.play("ui_hover")
            elif event.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_KP_ENTER):
                self._menu_action(self.menu[self.selected].action)

    def _menu_action(self, action):
        audio.play("ui_confirm")
        audio.set_ducked(False)
        if action == "resume":
            self.phase = "play"
        elif action in ("retry", "coach") and getattr(self.level, "daily", False):
            self.app.show_daily(coached=action == "coach")
        elif action == "retry":
            self.app.play_job(self.level.number)
        elif action == "coach":
            self.app.play_job(self.level.number, coached=True)
        elif action == "next":
            self.app.play_job(min(self.level.number + 1, LEVELS[-1].number))
        elif action == "jobs":
            self.app.show_jobs()
        elif action == "how":
            self.app.show_how(self)
        elif action == "settings":
            self.app.show_settings(self)
        elif action == "home":
            self.app.show_home()
        elif action == "credits":
            self.app.show_credits()

    # ----------------------------------------------------------------- update --
    def update(self, dt):
        self.time += dt
        self.phase_time += dt
        self.board.update(dt)
        self.pin_shake = max(0.0, self.pin_shake - dt)
        if self.speech_time > 0:
            self.speech_time -= dt
        if self.phase == "capture":
            if self.phase_time >= CAPTURE_TIME:
                self.phase = "play"
                self.clock = 0.0
                self.say("Guards behosh hain. Bhaago!", 3.0)
            return
        self._update_lights(dt)
        if self.phase != "play":
            return
        self.clock += dt
        while self.clock >= TICK and self.phase == "play":
            self.clock -= TICK
            self._tick()

    def _update_lights(self, dt):
        """Fade into and out of a power cut; the lights flicker just before one."""
        game = self.game
        if game.lights_out() and not game.is_over():
            target = 1.0
        elif game.lights_warning() and self.phase == "play" and not kit.reduced:
            target = 0.55 if int(self.time * 16) % 3 == 0 else 0.0
            self.dark_amount = target
        else:
            target = 0.0
        step = DARK_FADE * dt
        self.dark_amount += max(-step, min(step, target - self.dark_amount))

    def _next_action(self):
        if self.held:
            return MOVE_KEYS[self.held[-1]]
        if self.path:
            x, y = self.game.thief.position
            nx, ny = self.path[0]
            action = STEP_ACTION.get((nx - x, ny - y))
            if action is None:                  # pushed off the route: stop
                self.path = []
                return rules.ACTION_WAIT
            return action
        return rules.ACTION_WAIT

    def _tick(self):
        game = self.game
        self.board.snap(game)
        before = game.thief.position
        security_action = self.security_ai.choose_action(game) if self.security_ai else None
        if self.coach:
            _state, _reward, _done, info = self.coach.act(security_action)
        else:
            _state, _reward, _done, info = game.step(self._next_action(), security_action)
        if self.path and game.thief.position == self.path[0]:
            self.path.pop(0)
        elif self.path and game.thief.position == before \
                and rules.EVENT_DOOR_UNLOCKED not in info["events"] \
                and EVENT_LOCK_PUZZLE not in info["events"]:
            self.path = []                      # a wall, a lock or a guard got in the way
        if game.thief.position != before:
            audio.step(0.5)
            if not self.moved:
                self.moved = True
                self.tip("moved")
        self._show_effects()
        self._react(info["events"])
        if game.vent_here() is not None and self.speech_time <= 0 and not self.coach and game.vent_cooldown == 0:
            self.say("A vent! Press V to crawl to the other end.", 3.0)
        if game.alert_level != self.last_alert:
            audio.play(("alert_calm", "alert_suspicious", "alert_alarm")[game.alert_level])
            self.last_alert = game.alert_level
        audio.set_tension(game.alert_level)
        if game.tick % 4 == 0:
            state = game.get_state()            # the detector counts full-price steps, so
            state["thief"]["energy"] = min(100.0, game.thief.energy / self.thief.energy_scale)
            self.trap_ok = self.trap.can_finish(state)      # Sarah's cheaper steps are scaled in
            if self.tech:
                self.safe_moves = ", ".join(rules.ACTION_NAMES[action] for action in self.trap.safe_actions(state))
        self.route = self._plan_route() if (self.show_route or self.tech) else None
        if game.is_over():
            self._finish()

    def _react(self, events):
        position = self.game.thief.position
        for event in events:
            if event in EVENT_SOUNDS:
                audio.play(EVENT_SOUNDS[event])
            if event in EVENT_WORDS:
                words, colour = EVENT_WORDS[event]
                self.board.say(words, position, colour)
            if event in (rules.EVENT_KEY_COLLECTED, rules.EVENT_LOOT_COLLECTED, rules.EVENT_ENERGY_COLLECTED):
                self.board.burst(position, kit.YELLOW)
            self.tip(event)
            if event == EVENT_POWER_OUT and self.speech_time < 6.0:
                self.say(writing.pick(writing.POWER_OUT_LINES), 5.0)
            elif event == EVENT_POWER_BACK and self.speech_time < 6.0:
                self.say(writing.pick(writing.POWER_BACK_LINES), 3.0)
            if event == rules.EVENT_DOOR_LOCKED and self.game.pin_door_in_reach() and not self.coach:
                self.say("Taala. No key? Press E and crack the keypad.", 4.0)
            if event == EVENT_LOCK_PUZZLE and not self.coach:
                self._open_keypad()
            if event == EVENT_DOOR_RELOCKED:
                self.board.say("LOCKDOWN!", position, kit.ORANGE)
                if self.security_ai:
                    self.say("Security AI: LOCK DOOR. It learned that one in training.", 4.0)
                elif self.speech_time < 6.0:
                    self.say("Lockdown! Darwaza band. It opens again in a few seconds.", 4.0)
            if event == EVENT_LIFE_LOST:
                self.phase = "capture"
                self.phase_time = 0.0
                self.held = []
                self.path = []
                audio.play("life_lost")
                audio.play("caught", 0.7)
                self.board.flash(kit.RED, 0.5)
                self.say(writing.pick(writing.CAUGHT_LINES), 4.0)

    # ---------------------------------------------------------------- the end --
    def _finish(self):
        game, progress = self.game, self.app.progress
        won = game.status == rules.STATUS_WON
        par = rating.par_steps(self.level)
        steps = game.thief.steps_taken
        loot_left = sum(1 for kind in game.vault.items.values() if kind in ("gold", "gem"))
        self.summary = {
            "won": won, "level": self.level.number, "captures": game.captures, "lives": game.lives,
            "steps": steps, "par": par, "assisted": self.assisted, "times_seen": game.times_seen,
            "gadgets_used": game.gadgets_used, "moves_used": game.moves_used, "loot_left": loot_left,
            "pin_opened": game.pin_opened, "pin_fails": game.pin_fails, "status": game.status,
            "stars": rating.stars(won, game.captures, steps, par, self.assisted),
            "grade": rating.grade(steps, par), "ticks": game.tick,
            "loot_count": game.thief.loot_count if won else 0,
            "loot_value": game.thief.loot_value if won else 0,
        }
        progress.record_run(self.summary, self.thief.key)
        self.medals_now = challenges.earned(self.level.number, self.summary)
        self.new_medals = progress.record_medals(self.level.number, self.medals_now)
        daily = getattr(self.level, "daily", False)
        if won:
            self.unlocked = None if daily else progress.record_clear(self.level.number, self.summary["stars"], steps)
            audio.play("win")
            audio.play("star", 0.8)
        else:
            progress.record_fail(self.level.number)
            audio.play("fail")
        self.new_trophies = progress.award(earned_achievements(progress, self.summary))
        self.phase = "over"
        self.phase_time = 0.0
        self.held = []
        self.selected = 0
        audio.set_tension(0)
        last = self.level.number == LEVELS[-1].number
        if won:
            entries = [] if daily else ([("ROLL CREDITS", "credits")] if last else [("NEXT JOB", "next")])
            entries += [("REPLAY", "retry"), ("PICK A JOB", "jobs")]
        else:
            entries = [("TRY AGAIN", "retry")]
            if coach_available():
                entries.append(("NEED A HAND? LET THE AI SHOW YOU", "coach"))
                if progress.help_offered(self.level.number):
                    self.selected = 1
            entries.append(("PICK A JOB", "jobs"))
        self.menu = self._column(entries, 492, width=440, centre=RESULT_WORDS.centerx)

    # ------------------------------------------------------------------- draw --
    def draw(self, surface):
        surface.fill(kit.PLUM_DARK)
        game = self.game
        alpha = self.clock / TICK if self.phase == "play" else 1.0
        cursor = self.cursor if self.phase == "play" and not self.coach else None
        route = self.route if self.show_route else None
        self.board.draw(surface, game, alpha, self.time, route, cursor, self.dark_amount,
                        self._draw_risk if self.show_risk else None)
        self._draw_chips(surface)
        self._draw_top(surface)
        self._draw_left(surface)
        self._draw_right(surface)
        self._draw_bottom(surface)
        if self.tech and self.phase == "play":        # not under the CAUGHT! card: its words would sit on these
            self._draw_tech(surface)
        if self.coach and self.phase == "play":
            kit.panel(surface, (WINDOW_WIDTH // 2 - 290, 48, 580, 34), kit.BLUE, radius=12, drop=3, width=3)
            kit.text(surface, "THE TRAINED THIEF AI IS PLAYING   /   SPACE: TAKE OVER", 16, kit.INK,
                     (WINDOW_WIDTH // 2, 65))
        if self.phase == "brief":
            self._draw_brief(surface)
        elif self.phase == "capture":
            self._draw_capture(surface)
        elif self.phase == "pin":
            self._draw_keypad(surface)
        elif self.phase == "paused":
            kit.shade(surface)
            kit.title(surface, "PAUSED", 76, (WINDOW_WIDTH // 2, 150))
            for index, button in enumerate(self.menu):
                button.draw(surface, index == self.selected)
        elif self.phase == "over":
            self._draw_debrief(surface)

    def _draw_risk(self, surface):
        """The Random Forest's tile risk, drawn under the people (H)."""
        self.risk.update((WINDOW_WIDTH, WINDOW_HEIGHT),
                         lambda x, y: pygame.Rect(BOARD_X + x * TILE, BOARD_Y + y * TILE, TILE, TILE))
        self.risk.draw(surface)

    def _draw_chips(self, surface):
        """Small timers for whatever is switched on right now."""
        game, chips = self.game, []
        if game.security.jam > 0:
            chips.append((f"CAMERAS OFF {game.security.jam / 8.0:.0f}s", kit.BLUE))
        if game.security.smoke is not None:
            chips.append((f"SMOKE {game.security.smoke[2] / 8.0:.0f}s", kit.CREAM))
        if game.decoy is not None:
            chips.append((f"DECOY {game.decoy[1] / 8.0:.0f}s", kit.BLUE))
        answers = game.uv_answers()
        if answers:                             # the same answer is written over the lock on the board
            chips.append(("UV: TYPE " + " / ".join(sorted(set(answers.values()))), kit.PURPLE))
        if self.show_risk:
            status = self.risk.status if self.risk else "loading"
            chips.append(("RISK MAP" if status == "ready" else "RISK MAP: " + status.upper(), kit.ORANGE))
        if not chips:
            return
        # On the top wall of the vault; one row lower while the "AI is playing" banner is there.
        y = BOARD_Y + (58 if self.coach and self.phase == "play" else 20)
        gap, face = 26, kit.font(17, "comic")
        total = sum(face.size(words)[0] + 6 for words, _colour in chips) + gap * (len(chips) - 1)
        size = 17 if total <= BOARD_W - 24 else 13
        face = kit.font(size, "comic")
        x = BOARD_X + BOARD_W // 2 - (sum(face.size(words)[0] + 6 for words, _colour in chips) + gap * (len(chips) - 1)) // 2
        for words, colour in chips:
            box = kit.text(surface, words, size, colour, (x, y), "midleft", family="comic", outline=kit.INK)
            x = box.right + gap

    def _draw_top(self, surface):
        game = self.game
        number = "DAILY" if getattr(self.level, "daily", False) else f"{self.level.number:02d}"
        kit.text(surface, f"{number}  /  {self.level.name.upper()}", 24, kit.YELLOW,
                 (BOARD_X + 4, 20), "midleft", family="comic")
        if game.lights_out() and self.phase in ("play", "capture"):
            seconds = game.power_ticks_left() / 8.0
            kit.text(surface, f"BIJLI GAYI!   POWER BACK IN {seconds:.0f}s", 22, kit.YELLOW,
                     (WINDOW_WIDTH // 2, 20), family="comic")
        else:
            kit.text(surface, self.objective(), 22, kit.CREAM, (WINDOW_WIDTH // 2, 20), family="comic")
        colour = ALERT_COLOURS[game.alert_level]
        if game.alert_level == 2 and int(self.time * 6) % 2:
            colour = kit.CREAM
        kit.text(surface, ALERT_WORDS[game.alert_level], 24, colour, (BOARD_X + BOARD_W - 4, 20),
                 "midright", family="comic")

    def _draw_left(self, surface):
        game, x = self.game, 40
        portrait = kit.picture(f"crew/{self.thief.key}_walk1", 62)
        surface.blit(portrait, portrait.get_rect(center=(x, 84)))
        kit.fitted(surface, self.thief.name.upper(), 17, kit.YELLOW, (x, 128), width=76, family="comic")
        for life in range(LIVES):
            kit.heart(surface, (x - 22 + life * 22, 152), 8, life < game.lives)
        kit.text(surface, "ENERGY", 13, kit.CREAM, (x, 190), family="comic")
        energy = game.thief.energy / 100.0
        kit.bar(surface, (12, 204, 56, 10), energy, kit.MINT if energy > 0.3 else kit.RED)
        kit.text(surface, str(int(game.thief.energy)), 15, kit.MINT if energy > 0.3 else kit.RED, (x, 230))
        key = kit.picture("props/key", 36) if game.thief.has_key else kit.dimmed("props/key", 36)
        surface.blit(key, key.get_rect(center=(x, 300)))
        kit.fitted(surface, "CODE " + game.code if game.thief.has_key else "KEY", 13,
                   kit.YELLOW if game.thief.has_key else kit.CREAM, (x, 332), width=76, family="comic")
        gold = kit.picture("props/gold", 34) if game.thief.has_loot else kit.dimmed("props/gold", 34)
        surface.blit(gold, gold.get_rect(center=(x, 388)))
        kit.fitted(surface, f"LOOT x{game.thief.loot_count}", 13, kit.CREAM, (x, 418), width=76, family="comic")
        if self.show_route and self.brain is not None:
            risky = self._risk_cost() is not None
            kit.text(surface, "GLASSBRAIN", 11, kit.MINT, (x, 536), family="comic")
            kit.text(surface, "A* + RISK" if risky else "A* ROUTE", 13, kit.ORANGE if risky else kit.MINT, (x, 554), family="comic")
            if self.route:
                kit.text(surface, f"{len(self.route) - 1} MOVES", 13, kit.CREAM, (x, 572), family="comic")

    def _slot_rects(self):
        x = BOARD_X + BOARD_W + 12
        return [pygame.Rect(x, 52 + index * 92, 56, 56) for index in range(1 + len(self.kit))]

    def _pause_rect(self):
        return pygame.Rect(BOARD_X + BOARD_W + 12, 600, 56, 56)

    def _draw_right(self, surface):
        game = self.game
        art = {"laibah": "props/heel", "sarah": "props/pin", "faiq": "props/gum"}[self.thief.key]
        slots = [("Q", art, game.move_ready(), "MOVE")]
        for index, key in enumerate(self.kit):
            slots.append((str(index + 1), f"props/{key}", game.can_use(key), GADGETS_BY_KEY[key].name.upper()))
        for rect, (hot, picture, ready, label) in zip(self._slot_rects(), slots):
            kit.panel(surface, rect, (88, 60, 96) if ready else (56, 40, 62), radius=12, drop=4, width=3)
            tall = kit.fit_picture(picture, 46, 40).get_height()         # the keycard is wide: it must fit the slot too
            image = kit.picture(picture, tall) if ready else kit.dimmed(picture, tall)
            surface.blit(image, image.get_rect(center=rect.center))
            pygame.draw.circle(surface, kit.YELLOW if ready else kit.GREY, rect.topleft, 11)
            pygame.draw.circle(surface, kit.INK, rect.topleft, 11, 2)
            kit.text(surface, hot, 13, kit.INK, rect.topleft)
            kit.fitted(surface, label, 12, kit.CREAM if ready else kit.GREY, (rect.centerx, rect.bottom + 14),
                       width=76, family="comic")
        if not game.move_ready() and not game.is_over():
            rect = self._slot_rects()[0]
            kit.text(surface, f"{game.move_cooldown / 8.0:.1f}s", 15, kit.CREAM, rect.center, outline=kit.INK)
        rect = self._pause_rect()
        kit.panel(surface, rect, (88, 60, 96), radius=12, drop=4, width=3)
        pygame.draw.rect(surface, kit.CREAM, (rect.centerx - 10, rect.y + 16, 7, 24), border_radius=2)
        pygame.draw.rect(surface, kit.CREAM, (rect.centerx + 3, rect.y + 16, 7, 24), border_radius=2)
        kit.text(surface, "P", 12, kit.CREAM, (rect.centerx, rect.bottom + 14), family="comic")

    def _draw_bottom(self, surface):
        y = BOARD_Y + BOARD_H + 20
        words = self.speech if self.speech_time > 0 else writing.IDLE_LINES[int(self.time / 9) % len(writing.IDLE_LINES)]
        hint = ("V vent   " if self.level.vents else "") + "G GlassBrain   H risk map   T tech notes   P pause"
        if not self.trap_ok:
            right = kit.text(surface, "TRAP DETECTOR: not enough energy left to finish!", 15, kit.RED,
                             (BOARD_X + BOARD_W, y), "midright")
        else:
            right = kit.text(surface, hint, 14, (170, 150, 176), (BOARD_X + BOARD_W, y), "midright")
        room = right.left - 20 - BOARD_X            # the bubble may grow as far as the words on the right
        size = kit.fit_size(words, 17, room - 40, "bubble", smallest=11)
        width = min(room, kit.font(size, "bubble").size(words)[0] + 40)
        rect = pygame.Rect(BOARD_X, y - 15, max(300, width), 30)
        kit.panel(surface, rect, kit.CREAM if self.speech_time > 0 else kit.PAPER, radius=10, drop=3, width=3)
        kit.text(surface, words, size, kit.INK, rect.center, family="bubble")

    def _draw_tech(self, surface):
        lines = [("TECH NOTES  (T hides)", kit.YELLOW)]
        if self.route and self.brain is not None:
            name = "A* + learned risk" if self._risk_cost() is not None else "A*"
            lines.append((f"GlassBrain, {name}: {len(self.route) - 1} moves, cost {self.brain.path_cost:.1f}, "
                          f"{self.brain.nodes_expanded} expanded, frontier {self.brain.frontier_size}", kit.MINT))
            for entry in [e for e in self.brain.frontier if not e.stale][:2]:
                lines.append((f"   next in the MinHeap: {entry.tile}  g={entry.g:.1f}  h={entry.h:.0f}  f={entry.f:.1f}",
                              kit.CREAM))
        lines.append(("Trap Detector (DFS): " + ("can still finish" if self.trap_ok else "TRAPPED"),
                      kit.MINT if self.trap_ok else kit.RED))
        if self.safe_moves:
            lines.append(("   safe moves: " + self.safe_moves, kit.CREAM))
        lines.append((f"Alert: {ALERT_NAMES[self.game.alert_level]}   tick {self.game.tick}", kit.CREAM))
        if self.security_ai:
            lines.append(("Security AI (Q-learning): " + SECURITY_ACTION_NAMES[self.security_ai.last_action], kit.PINK))
        if self.coach:
            notes = self.coach.explain()
            lines.append(("Thief AI goal: " + notes["goal"] + "   step: " + notes["action"], kit.BLUE))
            lines.append(("state  " + "  ".join(f"{name}={int(value)}" for name, value in notes["state"]), kit.CREAM))
            for name, value in notes["q_values"][:4]:
                lines.append((f"   Q[{name}] = {value:.2f}", kit.CREAM))
            lines.append((f"reward of last step: {notes['reward']:+.1f}   A* plans: {notes['plans']}", kit.CREAM))
        height = 14 + len(lines) * 19
        face = kit.font(14)
        width = min(BOARD_W - 16, max(470, max(face.size(words)[0] for words, _colour in lines) + 28))
        rect = pygame.Rect(BOARD_X + 8, BOARD_Y + BOARD_H - height - 8, width, height)
        box = hires.Layer(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(box, (24, 14, 32, 215), box.get_rect(), border_radius=10)
        surface.blit(box, rect)
        pygame.draw.rect(surface, kit.INK, rect, 2, border_radius=10)
        for index, (words, colour) in enumerate(lines):
            kit.fitted(surface, words, 14, colour, (rect.x + 12, rect.y + 16 + index * 19), "midleft", rect.width - 24)

    def _draw_brief(self, surface):
        kit.shade(surface, 190)
        card = pygame.Rect(150, 70, 980, 580)
        kit.panel(surface, card, kit.CREAM, radius=22)
        kit.text(surface, "TODAY ONLY" if getattr(self.level, "daily", False) else f"JOB {self.level.number:02d}", 22, kit.RED, (card.x + 40, card.y + 40), "midleft", family="comic")
        kit.title(surface, self.level.name.upper(), 68, (card.x + 40, card.y + 92), kit.YELLOW, "midleft")
        kit.text(surface, self.level.tagline, 19, kit.INK, (card.x + 42, card.y + 146), "midleft", family="bubble")
        y = kit.paragraph(surface, self.level.brief, 19, kit.INK, (card.x + 42, card.y + 182, 560, 200), line_gap=8)
        kit.text(surface, "NEW:  " + self.level.teaches, 18, kit.TEAL, (card.x + 42, y + 16), "midleft")
        par = rating.par_steps(self.level)
        kit.text(surface, f"Shortest possible route: {par} steps", 16, kit.PLUM, (card.x + 42, y + 41), "midleft")
        have = self.app.progress.medals.get(self.level.number, [])
        for index, (key, name, words) in enumerate(challenges.for_job(self.level.number)):
            done = key in have                  # the three rows end above the note, even under a four-line brief
            kit.star(surface, (card.x + 52, y + 66 + index * 21), 8, kit.YELLOW if done else (200, 184, 160))
            kit.text(surface, f"{name}:  {words}", 14, kit.TEAL if done else kit.INK, (card.x + 70, y + 66 + index * 21),
                     "midleft")
        note = pygame.Rect(card.x + 40, card.bottom - 158, 570, 100)
        kit.panel(surface, note, kit.PAPER, radius=12, drop=3, width=3)
        kit.text(surface, self.rejection[0], 15, kit.RED, (note.x + 16, note.y + 20), "midleft")
        kit.paragraph(surface, self.rejection[1], 14, kit.INK, (note.x + 16, note.y + 36, note.width - 32, 80),
                      line_gap=4, bold=False)
        pose = kit.picture(f"crew/{self.thief.key}_pose", 330)
        surface.blit(pose, pose.get_rect(midbottom=(card.right - 180, card.bottom - 70)))
        duty = ", ".join(self.game.security.kind(index).name for index in range(len(self.game.security.guards)))
        kit.text(surface, "ON DUTY" + ("   /   VENTS: YES" if self.level.vents else ""), 14, kit.RED,
                 (card.right - 180, card.y + 36), family="comic")
        for row, line in enumerate(kit.wrap(duty or "nobody", 14, 320)):
            kit.text(surface, line, 14, kit.INK, (card.right - 180, card.y + 58 + row * 18))
        kit.text(surface, f"{self.thief.name}: {self.thief.move_name} (Q)", 16, kit.INK,
                 (card.right - 180, card.bottom - 52), family="comic")
        packed = ", ".join(GADGETS_BY_KEY[key].name for key in self.kit) or "no gadgets yet"
        kit.text(surface, "Kit: " + packed, 14, kit.PLUM, (card.right - 180, card.bottom - 30))
        words = "PRESS ENTER TO WATCH THE AI" if self.coach else "PRESS ENTER TO START"
        kit.text(surface, words, 24, kit.INK, (card.x + 325, card.bottom - 36), family="comic")

    def _draw_capture(self, surface):
        t = self.phase_time
        kit.shade(surface, int(min(150, t * 600)))
        grow = min(1.0, t * 5)
        kit.title(surface, "CAUGHT!", int(60 + 50 * grow), (WINDOW_WIDTH // 2, 210), kit.RED)
        caught = kit.picture(f"crew/{self.thief.key}_caught", 230)
        surface.blit(caught, caught.get_rect(center=(WINDOW_WIDTH // 2 - 130, 400)))
        guard = kit.picture("guard/laugh", 230)
        surface.blit(guard, guard.get_rect(center=(WINDOW_WIDTH // 2 + 140, 400)))
        for life in range(LIVES):
            lost = life == self.game.lives
            size = 20 if not lost else int(20 * max(0.0, 1 - t * 1.2)) + (6 if int(t * 12) % 2 else 0)
            if size > 2:
                kit.heart(surface, (WINDOW_WIDTH // 2 - 60 + life * 60, 570), size, life < self.game.lives or lost)
        left = self.game.lives
        kit.text(surface, f"{left} {'life' if left == 1 else 'lives'} left. You carry on right here.", 22,
                 kit.CREAM, (WINDOW_WIDTH // 2, 630), family="comic")

    def _draw_keypad(self, surface):
        game = self.game
        kit.shade(surface, 170)
        shake = int(self.pin_shake * 40 * (1 if int(self.time * 40) % 2 else -1))
        card = pygame.Rect(230 + shake, 110, 820, 500)
        kit.panel(surface, card, kit.CREAM, radius=22)
        code = self.pin_mode == "code"
        kit.title(surface, "UNLOCK THE VAULT" if code else "CRACK THE KEYPAD", 52, (card.centerx, card.y + 52), kit.YELLOW)
        left = card.x + 40
        if code:
            tag = pygame.Rect(left, card.y + 120, 400, 130)
            kit.panel(surface, tag, kit.PAPER, radius=12, drop=4, width=3)
            icon = kit.picture("props/key", 54)
            surface.blit(icon, icon.get_rect(center=(tag.x + 60, tag.centery)))
            kit.text(surface, "KEY TAG", 16, kit.RED, (tag.x + 120, tag.y + 30), "midleft", family="comic")
            kit.text(surface, "  ".join(game.code), 52, kit.INK, (tag.x + 120, tag.y + 80), "midleft", family="comic")
            kit.paragraph(surface, game.lock_question(), 20, kit.INK, (left, card.y + 276, 400, 90), line_gap=8)
            kit.text(surface, "Definitely confidential.", 14, kit.PLUM, (left, card.y + 370), "midleft", family="bubble")
            answer = game.lock_answer()
        else:
            kit.text(surface, "No key? Then it is the technical interview.", 16, kit.PLUM, (left, card.y + 110), "midleft",
                     family="bubble")
            for index, (clue, _digit) in enumerate(self.level.pin["clues"]):
                kit.text(surface, f"Digit {index + 1}", 16, kit.RED, (left, card.y + 150 + index * 62), "midleft", family="comic")
                kit.paragraph(surface, clue, 16, kit.INK, (left, card.y + 162 + index * 62, 420, 40), line_gap=4)
            answer = self.level.pin_code
        if game.code_revealed:                  # the torch was used on this job: it stays on
            kit.text(surface, "UV TORCH:  the answer is  " + answer, 18, kit.PURPLE, (left, card.y + 402), "midleft", family="comic")
        slots = self.pin_length
        for index in range(slots):
            box = pygame.Rect(card.x + 500 + index * (252 // slots) + (4 - slots) * 4, card.y + 76, 252 // slots - 8, 56)
            kit.panel(surface, box, kit.PLUM_DARK, radius=10, drop=3, width=3)
            digit = self.pin_text[index] if index < len(self.pin_text) else ("_" if int(self.time * 2) % 2 else "")
            kit.text(surface, digit, 36, kit.MINT, box.center, family="comic")
        pointer = hires.pointer()
        for label, rect in self._keypad_buttons():
            rect = rect.move(shake, 0)
            fill = kit.GREEN if label == "OK" else (kit.RED if label == "DEL" else kit.CREAM)
            if rect.collidepoint(pointer):
                fill = kit.YELLOW
            kit.panel(surface, rect, fill, radius=10, drop=4, width=3)
            kit.text(surface, label, 26 if len(label) == 1 else 18, kit.INK, rect.center, family="comic")
        kit.text(surface, "Type or click the digits   /   Enter confirms   /   Esc steps back", 15, kit.PLUM,
                 (card.centerx, card.bottom - 46))
        kit.text(surface, "A wrong code raises the alert.", 14, kit.RED, (card.centerx, card.bottom - 22))

    def _draw_debrief(self, surface):
        """
        The card at the end of a job.  It has two parts that never meet: the figures stand
        in RESULT_STAGE on the left, and every word is in RESULT_WORDS on the right, fitted
        to that column's width (kit.fitted), so a long name or a big number cannot run off
        the card or onto a picture.
        """
        summary = self.summary
        kit.shade(surface, int(min(175, self.phase_time * 500)))
        card, stage, words = RESULT_CARD, RESULT_STAGE, RESULT_WORDS
        kit.panel(surface, card, kit.CREAM, radius=24)
        x, wide = words.centerx, words.width
        if summary["won"]:
            kit.title(surface, "ESCAPED!", 80, (x, card.y + 62), kit.YELLOW)
            shown = min(summary["stars"], int(self.phase_time / 0.35))
            kit.stars(surface, shown, (x, card.y + 134), 24, 10)
            kit.paragraph(surface, writing.WIN_LINES[self.thief.key][self.level.number % 3], 17, kit.PLUM,
                          (stage.x, card.y + 112, stage.width, 60), family="bubble", anchor="midtop")
            pose = kit.fit_picture(f"crew/{self.thief.key}_pose", stage.width, 400)
            surface.blit(pose, pose.get_rect(midbottom=(stage.centerx, stage.bottom)))
            guard = kit.picture(f"guard/dazed{int(self.time * 6) % 3}", 130)
            surface.blit(guard, guard.get_rect(midbottom=(stage.right + 22, stage.bottom)))
            name, comment = summary["grade"]
            kit.fitted(surface, f"You took {summary['steps']} steps   /   shortest route is {summary['par']}", 22,
                       kit.INK, (x, card.y + 180), width=wide, family="comic")
            kit.fitted(surface, f"ROUTE GRADE:  {name}", 24, kit.TEAL, (x, card.y + 212), width=wide, family="comic")
            kit.fitted(surface, comment, 16, kit.PLUM, (x, card.y + 238), width=wide, family="bubble")
            facts = [f"Lives left {summary['lives']} / {LIVES}", f"Spotted {summary['times_seen']}x"]
            if summary["assisted"]:
                facts.append("AI assisted: 1 star at most")
            kit.fitted(surface, "   /   ".join(facts), 15, kit.INK, (x, card.y + 266), width=wide)
            table = rating.planner_table(self.level)
            cells = "     ".join(f"{label}: {steps} steps, {explored} explored" for label, steps, explored in table)
            kit.fitted(surface, "Same job, no guards:  " + cells, 12, kit.PLUM, (x, card.y + 290), width=wide, bold=False)
            jobs = challenges.for_job(self.level.number)
            for index, (key, name, _words) in enumerate(jobs):        # one equal share of the column each
                done = key in self.medals_now
                label = name + ("  NEW!" if key in self.new_medals else "")
                room = wide // len(jobs)
                size = kit.fit_size(label, 14, room - 34)
                left = words.x + index * room + (room - 22 - kit.font(size).size(label)[0]) // 2
                kit.star(surface, (left + 8, card.y + 316), 8, kit.YELLOW if done else (200, 184, 160))
                kit.text(surface, label, size, kit.TEAL if done else (150, 132, 130), (left + 22, card.y + 316), "midleft")
            # What this run won, one row each: a picture, a heading and a line under it.  The rows
            # start at the left edge of the buttons below and end at the edge of the column.
            prizes = []
            if self.unlocked:
                gadget = GADGETS_BY_KEY[self.unlocked]
                prizes.append((f"props/{gadget.key}", f"UNLOCKED: {gadget.name.upper()}", gadget.text, kit.TEAL))
            for key in self.new_trophies[:2]:
                title, text = ACHIEVEMENT_NAMES[key]
                prizes.append(("props/trophy", "TROPHY: " + title.upper(), text, kit.INK))
            edge = self.menu[0].rect.x if self.menu else x - 220
            room = words.right - (edge + 56)
            for index, (art, head, body, colour) in enumerate(prizes):
                y = card.y + 346 + index * 34
                icon = kit.fit_picture(art, 44, 30)
                surface.blit(icon, icon.get_rect(center=(edge + 22, y)))
                kit.fitted(surface, head, 14, colour, (edge + 56, y - 8), "midleft", room)
                kit.fitted(surface, body, 13, kit.PLUM, (edge + 56, y + 9), "midleft", room, bold=False)
        else:
            title = "OUT OF ENERGY" if summary["status"] == rules.STATUS_EXHAUSTED else "BUSTED!"
            kit.fitted(surface, title, 84, kit.RED, (x, card.y + 76), width=wide, family="comic",
                       outline=kit.INK, shadow=kit.INK)
            caught = kit.picture(f"crew/{self.thief.key}_caught", 280)
            surface.blit(caught, caught.get_rect(midbottom=(stage.x + 122, stage.bottom)))
            guard = kit.picture("guard/laugh", 235)
            surface.blit(guard, guard.get_rect(midbottom=(stage.right - 92, stage.bottom)))
            kit.fitted(surface, writing.GAME_OVER_LINES[self.level.number % 3], 20, kit.INK, (x, card.y + 150),
                       width=wide, family="bubble")
            note = pygame.Rect(x - 250, card.y + 190, 500, 150)
            kit.panel(surface, note, kit.PAPER, radius=12, drop=3, width=3)
            kit.fitted(surface, self.rejection[0], 15, kit.RED, (note.x + 16, note.y + 22), "midleft", note.width - 32)
            kit.paragraph(surface, self.rejection[1], 14, kit.INK, (note.x + 16, note.y + 40, note.width - 32, 100),
                          line_gap=4, bold=False)
            if self.app.progress.help_offered(self.level.number) and coach_available():
                kit.fitted(surface, "Stuck? Our AI can show you the way. It was trained for this.", 16, kit.TEAL,
                           (x, card.y + 372), width=wide)
            for key in self.new_trophies[:1]:
                title, text = ACHIEVEMENT_NAMES[key]
                kit.fitted(surface, "TROPHY: " + title.upper(), 14, kit.INK, (x, card.y + 398), width=wide)
                kit.fitted(surface, text, 13, kit.PLUM, (x, card.y + 416), width=wide, bold=False)
        for index, button in enumerate(self.menu):
            button.draw(surface, index == self.selected)
