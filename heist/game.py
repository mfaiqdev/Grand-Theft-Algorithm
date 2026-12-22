"""
game.py - HeistGame: the original Game with the campaign rules added on top.

Nothing in environment/game.py is changed.  HeistGame is a subclass, so the
movement, keys, doors, loot, energy, alert levels, guards with A* chases and
the reward numbers are all the original code.  It adds:

    three lives       being caught costs a life; the thief carries on from the
                      tile where it happened (the checkpoint) while the guards
                      are dazed
    signature moves   a stun on a cooldown, different for each thief
    gadgets           smoke, mouse, jammer, drink, keycard, EMP, UV torch, decoy
                      (one use each).  The UV torch shows, for the rest of the
                      job, the answer every red lock is waiting for
    lock puzzles      the red lock takes the key AND a quick code puzzle: the
                      key's tag carries a four-digit code and each job's lock
                      wants it typed a certain way (as written, backwards,
                      sorted, every digit plus one)
    keypad locks      some red locks also open without the key, by a PIN riddle
    lockdown          on some jobs security shuts the door the thief opened
                      while a guard is chasing during an alarm.  This is the
                      original SECURITY_LOCK_DOOR action: the door opens again
                      by itself after DOOR_LOCK_TICKS and cannot be shut again
                      for DOOR_COOLDOWN_TICKS
    power cuts        on some jobs the lights fail for a few seconds at fixed
                      times.  Only the picture changes: the rules, the guards
                      and the cameras carry on exactly as before
    traits            Laibah is noticed later, Sarah tires slower
    vents             pairs of grates joined under the floor: stand on one and
                      press V to come out of the other
    guard kinds       heavy guards are slower, slim ones faster, one naps, one
                      calls everybody, one sees further (numbers in crew.py)
    searching         a guard that walked to a sighting and found nobody has
                      checked it: nobody is sent to that spot again, and he
                      takes the shortest way (A*) back to his route

HeistSecurity is the original SecuritySystem with two extra questions asked
before a guard or camera is updated: "is this one switched off right now?" and
"can it notice the thief at all?".  The guards' own logic is untouched.

WHAT A CAPTURE KEEPS AND WHAT IT RESETS
    kept    position (the checkpoint), key, loot, opened doors, collected
            items, gadget charges, energy (topped up to 25 if lower), steps
    reset   alert level (back to CALM), the last sighting, every chase (the
            guards walk home), camera sightings; all guards are dazed for
            DAZE_TICKS and the thief cannot be caught for GRACE_TICKS
"""

import random

from algorithms import astar
from environment.game import (
    Game, STATUS_CAUGHT, STATUS_PLAYING, ALERT_CALM, ALERT_SUSPICIOUS, ALERT_ALARM,
    ALARM_HOLD_TICKS, SUSPICIOUS_HOLD_TICKS, REWARD_CAUGHT, EVENT_CAUGHT,
    EVENT_DOOR_UNLOCKED, SECURITY_LOCK_DOOR, WAIT_ENERGY_COST,
)
from environment.player import Thief
from environment.security import (
    SecuritySystem, MODE_CHASE, MODE_RETURN, MODE_PATROL, manhattan_distance, _corner_is_open,
    GUARD_VIEW_RANGE, compute_visible_tiles,
)
from heist.crew import GADGETS_BY_KEY, GUARD_KINDS_BY_KEY

LIVES = 3
DAZE_TICKS = 20             # guards stand dazed after a capture (2.5 seconds)
GRACE_TICKS = 10            # the thief cannot be caught again for this long
RESCUE_ENERGY = 25.0        # energy is topped up to this after a capture
NOWHERE = (-99, -99)        # a "position" no guard can ever see

EVENT_LIFE_LOST = "life_lost"
EVENT_DOOR_RELOCKED = "door_relocked"
EVENT_PIN_OPENED = "pin_opened"
EVENT_PIN_WRONG = "pin_wrong"
EVENT_POWER_OUT = "power_out"
EVENT_POWER_BACK = "power_back"
POWER_WARNING_TICKS = 12    # the lights flicker this long before a power cut
EVENT_LOCK_PUZZLE = "lock_puzzle"   # the thief reached the red lock with the key: ask the code
CODE_DIGITS = 4
VENT_COOLDOWN = 40          # ticks before the thief can crawl through a vent again (5 seconds)
VENT_ENERGY = 2.0           # crawling is hard work
NAP_OFFSET = 60             # the sleepy guard's first nap starts this many ticks into the job

LOCK_PUZZLES = {            # name -> (what the lock asks for, how the answer is made from the code)
    "copy": ("Type the code from the key's tag.", lambda code: code),
    "reverse": ("This lock reads right to left. Type the code backwards.", lambda code: code[::-1]),
    "sort": ("This lock wants it sorted. Type the digits in ascending order.",
             lambda code: "".join(sorted(code))),
    "plus1": ("Off-by-one lock. Add 1 to every digit (9 becomes 0).",
              lambda code: "".join(str((int(digit) + 1) % 10) for digit in code)),
}


class HeistThief(Thief):
    """The original thief; steps can cost a little less energy (Sarah)."""

    def __init__(self, x, y, energy_scale=1.0):
        super().__init__(x, y)
        self.energy_scale = energy_scale

    def spend_energy(self, amount):
        super().spend_energy(amount * self.energy_scale)


class HeistSecurity(SecuritySystem):
    """The original security system, plus stuns, jammed cameras and smoke."""

    def __init__(self, vault, enabled=True):
        super().__init__(vault, enabled)
        self._vault = vault
        self.stun = [0] * len(self.guards)      # ticks each guard is still out
        self.jam = 0                            # ticks the cameras are still off
        self.smoke = None                       # [centre, radius, ticks left]
        self.notice_range = None                # Laibah: guards notice her later
        self.kinds = ["regular"] * len(self.guards)     # the sort of guard on each route
        self.clock = 0                          # ticks this security system has run
        self.calls = []                         # where a nervous guard just radioed for backup
        self.searched = []                      # spots a guard went to, looked at and gave up on this tick
        self._alert = 0

    def kind(self, index):
        return GUARD_KINDS_BY_KEY[self.kinds[index] if index < len(self.kinds) else "regular"]

    def is_napping(self, index):
        """The sleepy guard dozes on patrol.  A chase or an alarm keeps him awake."""
        nap = self.kind(index).nap
        if not nap or self.stun[index] > 0:
            return False
        guard = self.guards[index]
        return (guard.mode == MODE_PATROL and self._alert < 2
                and (self.clock + NAP_OFFSET + index * 17) % nap[1] >= nap[1] - nap[0])

    def ticks_to_nap(self, index):
        """Ticks until the sleepy guard next dozes off: 0 = asleep now, None = not going to."""
        nap = self.kind(index).nap
        if not nap or self.stun[index] > 0:
            return None
        if self.guards[index].mode != MODE_PATROL or self._alert >= 2:
            return None
        asleep_from = nap[1] - nap[0]
        return max(0, asleep_from - (self.clock + NAP_OFFSET + index * 17) % nap[1])

    # -- questions --------------------------------------------------------
    def is_stunned(self, index):
        return self.stun[index] > 0

    def in_smoke(self, tile):
        if self.smoke is None:
            return False
        centre, radius, _ticks = self.smoke
        return max(abs(tile[0] - centre[0]), abs(tile[1] - centre[1])) <= radius

    def _noticed_by(self, guard, thief_pos, kind=None):
        limit = self.notice_range
        if kind is not None and kind.sight is not None and kind.sight < GUARD_VIEW_RANGE:
            limit = kind.sight if limit is None else min(limit, kind.sight)     # the short-sighted runner
        if limit is None:
            return True
        return manhattan_distance(guard.position, thief_pos) <= limit

    # -- one tick ---------------------------------------------------------
    def update(self, vault, thief_pos, alert_level, last_known_pos):
        hidden = self.in_smoke(thief_pos)
        seen_by_camera = False
        for camera in self.cameras:
            if self.jam > 0:
                camera.visible_tiles = set()
                continue
            camera.update(vault)
            if not hidden and thief_pos in camera.visible_tiles:
                seen_by_camera = True
        seen_by_guard = False
        self.clock += 1
        self._alert = alert_level
        heading_for = [guard.target if guard.mode == MODE_CHASE else None for guard in self.guards]
        for index, guard in enumerate(self.guards):
            if self.stun[index] > 0 or self.is_napping(index):
                guard.visible_tiles = set()
                continue
            kind = self.kind(index)
            visible = not hidden and self._noticed_by(guard, thief_pos, kind)
            where = thief_pos if visible else NOWHERE
            turns = 1
            if kind.rest_every and self.clock % kind.rest_every == 0:
                turns = 0                       # the heavy guard catches his breath
            elif kind.extra_every and self.clock % kind.extra_every == 0:
                turns = 2                       # the runner gets a second turn
            saw = False
            if turns == 0 and where in guard.visible_tiles:
                saw = True                      # standing still, he still looks
                guard.send_to(thief_pos)
            for _turn in range(turns):          # the ORIGINAL Guard.update, more or less often
                saw = guard.update(vault, where, alert_level, last_known_pos) or saw
            if kind.sight is not None:          # his beam is drawn at its real length
                guard.visible_tiles = compute_visible_tiles(vault, guard.position, guard.facing, kind.sight)
                if kind.sight > GUARD_VIEW_RANGE and visible and not saw and thief_pos in guard.visible_tiles:
                    saw = True
                    guard.send_to(thief_pos)
            if saw and kind.calls_backup:
                called = False
                for other_index, other in enumerate(self.guards):
                    if other is not guard and self.stun[other_index] == 0 and other.mode != MODE_CHASE:
                        other.send_to(thief_pos)
                        called = True
                if called:
                    self.calls.append(guard.position)
            seen_by_guard = seen_by_guard or saw
        # A guard that walked to a sighting, looked around and gave up has checked that
        # spot.  Nobody is sent to look at the same empty spot again (HeistGame.step
        # then forgets the sighting), so the guards go back to their rounds until
        # somebody really sees the thief.
        self.searched = []
        for spot, guard in zip(heading_for, self.guards):
            if spot is not None and guard.mode == MODE_RETURN:      # he has just given up
                self.searched.append(spot)
                self._straight_home(guard)
        if last_known_pos in self.searched and not (seen_by_guard or seen_by_camera):
            last_known_pos = None
        self._make_sure_someone_responds(alert_level, last_known_pos)
        self._count_down(vault)
        return seen_by_camera, seen_by_guard

    def _count_down(self, vault):
        self.stun = [max(0, ticks - 1) for ticks in self.stun]
        if self.jam > 0:
            self.jam -= 1
            if self.jam == 0:
                for camera in self.cameras:
                    camera.refresh_view(vault)
        if self.smoke is not None:
            self.smoke[2] -= 1
            if self.smoke[2] <= 0:
                self.smoke = None

    def guard_is_touching(self, thief_pos, vault=None):
        """Like the original, but a stunned guard cannot grab anyone."""
        for index, guard in enumerate(self.guards):
            if self.stun[index] > 0 or self.is_napping(index):
                continue
            dx = abs(guard.x - thief_pos[0])
            dy = abs(guard.y - thief_pos[1])
            if dx + dy <= 1:
                return True
            if dx == 1 and dy == 1 and (vault is None or _corner_is_open(vault, guard.position, thief_pos)):
                return True
        return False

    # -- things the thief does to security ---------------------------------
    def stun_guard(self, index, ticks):
        self.stun[index] = max(self.stun[index], ticks)
        self.guards[index].visible_tiles = set()

    def _straight_home(self, guard):
        """
        A guard that gives up goes straight back to his route.

        The original guard walks back along every tile he stepped on while he
        chased (guard.trail, a stack).  After a long chase that is 90 tiles of
        loops and dead ends, walked backwards for half a minute: it looks as if
        he is still searching.  The trail is replaced here by the shortest way
        to the tile where he left his route, found with the project's A*.  The
        original Guard then walks it exactly as before, one pop at a time.
        If a door has been locked in between and there is no way round, the old
        trail is kept, only without its loops.
        """
        trail = guard.trail
        if len(trail) < 2:
            return
        path = astar.find_path(self._vault, guard.position, trail[0])
        if path is not None and len(path) - 1 <= len(trail):
            guard.trail = list(reversed(path[1:]))
            return
        direct = []                             # the same trail with every loop cut out
        for tile in trail:
            if tile in direct:
                del direct[direct.index(tile) + 1:]
            else:
                direct.append(tile)
        if guard.position in direct:
            del direct[direct.index(guard.position):]
        guard.trail = direct

    def call_off(self):
        """Every chasing guard gives up and walks back to its route."""
        for guard in self.guards:
            if guard.mode == MODE_CHASE:
                guard.mode = MODE_RETURN
                guard.target = None
                self._straight_home(guard)

    def lure(self, tile, reach):
        """Awake guards within 'reach' tiles walk to 'tile' (with their usual A*)."""
        lured = 0
        for index, guard in enumerate(self.guards):
            if self.stun[index] == 0 and manhattan_distance(guard.position, tile) <= reach:
                guard.send_to(tile)
                lured += 1
        return lured


class HeistGame(Game):
    """One campaign job for one thief with one packed kit."""

    def __init__(self, level, thief, kit=(), with_security=True, auto_locks=False, code_seed=None):
        self.level = level
        self.character = thief
        self.kit = list(kit)
        # auto_locks=True opens the red lock as soon as the key touches it, like the
        # original game.  The AI players use it: they cannot type on a keypad.
        self.auto_locks = auto_locks
        self._code_rng = random.Random(code_seed)
        super().__init__(with_security=with_security, seed=level.seed)

    # -- starting over ------------------------------------------------------
    def reset(self, seed=None):
        super().reset(seed)
        self.thief = HeistThief(*self.vault.start, energy_scale=self.character.energy_scale)
        self.security = HeistSecurity(self.vault, enabled=self.with_security)
        self.security.notice_range = self.character.notice_range
        self.security.kinds = list(self.level.guard_kinds)
        self.vents = {}                     # tile -> the tile at the other end
        for one, other in self.level.vents:
            self.vents[one], self.vents[other] = other, one
        self.vent_cooldown = 0
        self.vents_used = 0
        self.lives = LIVES
        self.grace = 0
        self.checkpoint = None              # where the last capture happened
        self.captures = 0
        self.charges = {key: 1 for key in self.kit}
        self.gadgets_used = 0
        self.move_cooldown = 0              # ticks until the signature move is ready
        self.moves_used = 0
        self.pin_fails = 0
        self.pin_opened = False
        self.times_seen = 0
        self.sightings_cleared = 0          # sightings the guards checked and found empty
        self.code = "".join(str(self._code_rng.randint(0, 9)) for _digit in range(CODE_DIGITS))
        self.puzzle_door = None             # the red lock that is waiting for its code
        self.code_revealed = False          # the UV torch is on: uv_answers() says what it shows
        self.decoy = None                   # [tile, ticks left] while a hologram stands
        self.effects = []                   # things the screen should show (see pop_effects)
        return self.get_state()

    def pop_effects(self):
        effects, self.effects = self.effects, []
        return effects

    def get_state(self):
        state = super().get_state()
        state["lives"] = getattr(self, "lives", LIVES)
        return state

    # -- power cuts -----------------------------------------------------------
    def _power_phase(self):
        """(ticks since the current cut began, or None when the power is on; ticks until the next cut)."""
        cut = self.level.power_cut
        if not cut:
            return None, None
        first, length, every = cut
        since = self.tick - first
        if since < 0:
            return None, -since
        phase = since % every
        if phase < length:
            return phase, 0
        return None, every - phase

    def lights_out(self):
        return self._power_phase()[0] is not None

    def lights_warning(self):
        """True shortly before a cut: the lights flicker."""
        phase, until = self._power_phase()
        return phase is None and until is not None and until <= POWER_WARNING_TICKS

    def power_ticks_left(self):
        """Ticks until the power returns (0 when it is on)."""
        phase, _until = self._power_phase()
        return 0 if phase is None else self.level.power_cut[1] - phase

    # -- one tick -----------------------------------------------------------
    def step(self, action, security_action=None):
        if self.grace > 0:
            self.grace -= 1
        if self.move_cooldown > 0:
            self.move_cooldown -= 1
        if self.vent_cooldown > 0:
            self.vent_cooldown -= 1
        locked_before = len(self.vault.locked_doors)
        seen_before = self.seen_now
        dark_before = self.lights_out()
        if self.decoy is not None:
            self.decoy[1] -= 1
            if self.decoy[1] <= 0:
                self.decoy = None
        if security_action is None and self._lockdown_now():
            security_action = SECURITY_LOCK_DOOR
        result = super().step(action, security_action)
        if self.last_known_pos is not None and not self.seen_now and self.last_known_pos in self.security.searched:
            self.last_known_pos = None          # checked and empty: that sighting is used up
            self.sightings_cleared += 1
        if self.lights_out() != dark_before:
            event = EVENT_POWER_BACK if dark_before else EVENT_POWER_OUT
            self.events.append(event)
            result[3]["events"].append(event)
        if len(self.vault.locked_doors) > locked_before and EVENT_DOOR_RELOCKED not in self.events:
            self.events.append(EVENT_DOOR_RELOCKED)
            result[3]["events"].append(EVENT_DOOR_RELOCKED)
        if self.seen_now and not seen_before:
            self.times_seen += 1
        for spot in self.security.calls:
            self.effects.append({"kind": "backup", "at": spot})
        self.security.calls = []
        return result

    # -- vents ------------------------------------------------------------------
    def vent_here(self):
        """The tile at the other end of the vent the thief stands on, or None."""
        return self.vents.get(self.thief.position)

    def use_vent(self):
        """Crawl through.  Returns True if the thief came out at the other end."""
        target = self.vent_here()
        if target is None or self.vent_cooldown > 0 or self.is_over():
            return False
        start = self.thief.position
        self.thief.x, self.thief.y = target
        self.thief.spend_energy(VENT_ENERGY)
        self.vent_cooldown = VENT_COOLDOWN
        self.vents_used += 1
        self.effects.append({"kind": "vent", "from": start, "to": target})
        return True

    def _lockdown_now(self):
        """Scripted jobs: shut the opened door while a guard chases during an alarm."""
        return (self.level.lockdown and self.alert_level == ALERT_ALARM and self.can_lock_a_door()
                and any(guard.mode == MODE_CHASE for guard in self.security.guards))

    # -- the red lock: key plus a code ----------------------------------------
    def _try_unlock(self, door_x, door_y):
        """With the key in hand the lock asks for its code first (unless auto_locks)."""
        door = (door_x, door_y)
        if self.auto_locks or not self.thief.has_key or door in self.relocked_doors:
            return super()._try_unlock(door_x, door_y)
        self.thief.spend_energy(WAIT_ENERGY_COST)
        self.puzzle_door = door
        self.events.append(EVENT_LOCK_PUZZLE)
        return 0.0

    def lock_in_reach(self):
        """A red lock next to the thief that the key can open (not one shut by a lockdown)."""
        if self.is_over():
            return None
        for door in sorted(self.vault.locked_doors):
            if door not in self.relocked_doors and manhattan_distance(door, self.thief.position) == 1:
                return door
        return None

    def lock_question(self):
        return LOCK_PUZZLES[self.level.lock_puzzle][0]

    def lock_answer(self):
        return LOCK_PUZZLES[self.level.lock_puzzle][1](self.code)

    def solve_lock(self, answer, door=None):
        """Type the code at a red lock while holding the key.  Wrong codes raise the alert."""
        door = door or self.puzzle_door or self.lock_in_reach()
        if door is None or not self.thief.has_key or door not in self.vault.locked_doors:
            return False
        if str(answer) != self.lock_answer():
            self._wrong_code(door)
            return False
        self.events = []
        super()._try_unlock(*door)              # the original unlock: door opens, key is used up
        self.security.refresh_views(self.vault)
        self.puzzle_door = None
        self.effects.append({"kind": "pin_open", "at": door})
        return True

    def _wrong_code(self, door):
        self.pin_fails += 1
        self.alert_level = min(ALERT_ALARM, self.alert_level + 1)
        if self.alert_level == ALERT_ALARM:
            self.alert_timer = ALARM_HOLD_TICKS
            self.last_known_pos = self.thief.position
        else:
            self.alert_timer = SUSPICIOUS_HOLD_TICKS
        self.effects.append({"kind": "pin_wrong", "at": door})

    def relock_ticks(self, door):
        """Ticks until a door shut by security opens again (0 = not shut by security)."""
        return self.relocked_doors.get(tuple(door), 0)

    def _check_caught(self):
        """A capture costs a life.  Only the last life ends the job."""
        if self.grace > 0 or not self.security.guard_is_touching(self.thief.position, self.vault):
            return 0.0
        self.lives -= 1
        self.captures += 1
        self.checkpoint = self.thief.position
        if self.lives <= 0:
            self.status = STATUS_CAUGHT
            self.events.append(EVENT_CAUGHT)
            return REWARD_CAUGHT
        self.events.append(EVENT_LIFE_LOST)
        self._recover_from_capture()
        return REWARD_CAUGHT / 2

    def _recover_from_capture(self):
        """See the table at the top of this file."""
        for index in range(len(self.security.guards)):
            self.security.stun_guard(index, DAZE_TICKS)
        self.security.call_off()
        self.grace = GRACE_TICKS
        self.alert_level = ALERT_CALM
        self.alert_timer = 0
        self.last_known_pos = None
        self._seen_by_camera_before = False
        self._seen_by_guard_before = False
        self.seen_now = False
        if self.thief.energy < RESCUE_ENERGY:
            self.thief.energy = RESCUE_ENERGY

    # -- the signature move ---------------------------------------------------
    def move_ready(self):
        return self.move_cooldown == 0 and not self.is_over()

    def move_targets(self):
        """Indexes of the guards the signature move would hit right now."""
        move = self.character.move
        x, y = self.thief.position
        reachable = []
        for index, guard in enumerate(self.security.guards):
            distance = manhattan_distance(guard.position, (x, y))
            if distance <= move["range"] and self.vault.has_line_of_sight(x, y, guard.x, guard.y):
                reachable.append((distance, index))
        reachable.sort()
        if move["area"]:
            return [index for _distance, index in reachable]
        return [reachable[0][1]] if reachable else []

    def use_move(self):
        """Stun the target(s).  Returns the guards hit (an empty list = nobody in reach)."""
        if not self.move_ready():
            return []
        targets = self.move_targets()
        if not targets:
            return []
        for index in targets:
            self.security.stun_guard(index, self.character.move["stun"])
        self.move_cooldown = self.character.move["cooldown"]
        self.moves_used += 1
        self.effects.append({"kind": "move", "from": self.thief.position,
                             "targets": [self.security.guards[i].position for i in targets]})
        return targets

    # -- gadgets ----------------------------------------------------------------
    def can_use(self, key):
        return self.charges.get(key, 0) > 0 and not self.is_over()

    # -- the UV torch -----------------------------------------------------------
    def code_locks(self):
        """The red locks that still wait for a code (not doors shut by a lockdown: those open by themselves)."""
        return sorted(door for door in self.vault.locked_doors if door not in self.relocked_doors)

    def answer_for(self, door):
        """
        What has to be typed at this red lock right now.  With the key in hand it
        is the code from the key's tag, changed the way this job's lock wants it.
        Without the key a keypad lock asks its riddle instead, so the answer is
        the riddle's.  This is exactly what solve_lock() and try_pin() check.
        """
        pin = self.level.pin
        if pin and tuple(pin["door"]) == tuple(door) and not self.thief.has_key:
            return self.level.pin_code
        return self.lock_answer()

    def uv_answers(self):
        """{door: answer} for every lock the UV torch is lighting up (empty while it is off)."""
        if not self.code_revealed:
            return {}
        return {door: self.answer_for(door) for door in self.code_locks()}

    def use_gadget(self, key):
        """Use one charge.  Returns True if the gadget was used."""
        if not self.can_use(key):
            return False
        if key == "uv" and not self.code_locks():
            return False                        # nothing left to read: the torch stays in the pocket
        gadget = GADGETS_BY_KEY[key]
        position = self.thief.position
        if key == "smoke":
            self.security.smoke = [position, gadget.amount, gadget.ticks]
        elif key == "mouse":
            target = self._mouse_target()
            self.security.lure(target, gadget.amount)
            self.effects.append({"kind": "mouse_run", "from": position, "to": target})
        elif key == "jammer":
            self.security.jam = gadget.ticks
            for camera in self.security.cameras:
                camera.visible_tiles = set()
        elif key == "drink":
            self.thief.restore_energy(gadget.amount)
        elif key == "id":
            self.security.call_off()
            self.alert_level = ALERT_CALM
            self.alert_timer = 0
            self.last_known_pos = None
        elif key == "emp":
            for index in range(len(self.security.guards)):
                self.security.stun_guard(index, gadget.ticks)
            self.security.jam = gadget.ticks
            for camera in self.security.cameras:
                camera.visible_tiles = set()
        elif key == "uv":
            self.code_revealed = True
        elif key == "decoy":
            self.security.lure(position, gadget.amount)
            self.decoy = [position, gadget.ticks]
        self.charges[key] -= 1
        self.gadgets_used += 1
        self.effects.append({"kind": key, "at": position, "ticks": gadget.ticks})
        return True

    def _mouse_target(self):
        """The mouse runs straight ahead until something stops it (at most 7 tiles)."""
        dx, dy = self.thief.facing
        x, y = self.thief.position
        for _step in range(7):
            if not self.vault.is_walkable(x + dx, y + dy):
                break
            x, y = x + dx, y + dy
        return (x, y)

    # -- keypad locks -------------------------------------------------------------
    def pin_door_in_reach(self):
        """The keypad door, if this job has one, it is still locked and the thief is beside it."""
        pin = self.level.pin
        if not pin or self.is_over():
            return None
        door = tuple(pin["door"])
        if door in self.vault.locked_doors and manhattan_distance(door, self.thief.position) == 1:
            return door
        return None

    def try_pin(self, code):
        """Type a code into the keypad.  A wrong code wakes the building up."""
        door = self.pin_door_in_reach()
        if door is None:
            return False
        if str(code) == self.level.pin_code:
            self.vault.unlock_door(*door)
            self.relocked_doors.pop(door, None)
            self.security.refresh_views(self.vault)
            self.pin_opened = True
            self.events = [EVENT_DOOR_UNLOCKED, EVENT_PIN_OPENED]
            self.effects.append({"kind": "pin_open", "at": door})
            return True
        self._wrong_code(door)
        return False
