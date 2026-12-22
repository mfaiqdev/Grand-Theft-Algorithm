"""
levels.py - The eight jobs of the campaign.

Each job is a hand-built 28 x 16 vault.  The wall letters only choose the
paint ("t" teal, "p" pink, "#" the outer frame); for the game rules every one
of them is an ordinary wall.  Doors, locks and the exit are part of the map.
Everything else (start, key, loot, energy, guards, cameras) is listed next to
the map so a job can be re-balanced without redrawing it.

HOW THE REST OF THE PROJECT SEES A JOB
The Thief AI, the Trap Detector and the route follower all rebuild the map
from the *seed* in the game state (Vault(seed=...)).  So every job has its own
seed (900001 ... 900008) and install() teaches the vault generator that these
seeds mean "this hand-built job".  Any other seed still builds the generated
vault it always did.  Nothing in environment/ is edited: install() wraps one
function, generate_vault_data, and passes every other seed straight through.
A nice side effect: type seed 900004 on a Lab setup screen and the Algorithm
Race runs on "The Night Shift".
"""

from environment.vault import (
    Vault, WALL, START_SYMBOL, KEY_SYMBOL, GOLD_SYMBOL, GEM_SYMBOL, ENERGY_SYMBOL,
)

SEED_BASE = 900000
PAINT = {"t": "teal", "p": "pink", "#": "frame"}


def generated_paint(x, y, seed, width=28, height=16):
    """
    The paint of a wall in a vault nobody painted by hand (a generated vault in
    the Lab, the Daily Heist): the outer ring is the frame, and inside the
    walls change between teal and pink in patches six tiles wide and four high.
    The hand-built jobs below follow the same pattern.
    """
    if x in (0, width - 1) or y in (0, height - 1):
        return "frame"
    return "pink" if (x // 6 + y // 4 + seed) % 3 == 1 else "teal"

_L1 = [
    "############################",
    "#.....t...........t........#",
    "#.ttt.d.tt........t.tttt...#",
    "#.ttt.t.ttt.......t.tttt...#",
    "#.....p...........t........#",
    "#tttdtpppppdttttttttttdtppp#",
    "#..........................#",
    "#..........................#",
    "#pppppttdttDttttttpdppppttt#",
    "#........t........p........#",
    "#.pppp...t........p...ppt..#",
    "#.p..p...t........p....pt..#",
    "#....t...t.....pp.t........#",
    "#....E...t.....pp.t........#",
    "#........t........t........#",
    "############################",
]

_L2 = [
    "############################",
    "#........t........t........#",
    "#.tttt...t.tp.....t.ttttt..#",
    "#.tttt...t.tp.....t.ttt....#",
    "#........p........t........#",
    "#tttttppdpppttdtttttdtttppp#",
    "#..........................#",
    "#..........................#",
    "#pdpppttdtttttDttDppppppdtt#",
    "#.....t.....Et......p......#",
    "#.pp..d......t.ttt..p......#",
    "#.....t.ttt..t.ttt..p......#",
    "#..tt.t.ttt..p.p....t.t....#",
    "#.....t.ttt..p......t.t....#",
    "#.....t......p......t......#",
    "############################",
]

_L3 = [
    "############################",
    "#......t........t.....p....#",
    "#.p....t..tttt..d.ppp.p.tt.#",
    "#..ppp.t..tttt..t.....p.tt.#",
    "#......t........p.....d....#",
    "#Dttttttttttdppppptttdttttd#",
    "#..........................#",
    "#..........................#",
    "#ttdttpppppdtttttttttdttppp#",
    "#......p..........t........#",
    "#......d..pp......t........#",
    "#...tt.p..pp......t........#",
    "#...pp.t.ttt......p........#",
    "#.....Et..........p...ppt..#",
    "#......t..........p........#",
    "############################",
]

_L4 = [
    "############################",
    "#.......t.....t.......p....#",
    "#...pp..d..tt.t.t...p.p.tt.#",
    "#...pp..t.....t.t...p.p.tt.#",
    "#.......t.....p.......t....#",
    "#tttdtttttdtpppppptttdttttD#",
    "#..........................#",
    "#..........................#",
    "#ttttdpppppdttttdtttttttppd#",
    "#.....p......t....t........#",
    "#.....p.p....t....t.....ppE#",
    "#.....p.ppp..t.t..d.....pp.#",
    "#.....t.ttt..t.t..p........#",
    "#..p..t......d....p...pp...#",
    "#.....t......t....p........#",
    "############################",
]

_L5 = [
    "############################",
    "#......t.........t....d....#",
    "#.p....t..ttttt..t.pp.p.tt.#",
    "#.p....t..ttt....t.pp.p.t..#",
    "#......t.........p....t....#",
    "#tDtttttttttpdpppptttdtttdt#",
    "#..........................#",
    "#..........................#",
    "#tttdtppppppdttttttttdttppp#",
    "#.........p......t.........#",
    "#....tp...p..ttt.t.........#",
    "#....tp...p.tttt.t.....tp..#",
    "#...pp....t......t.....pt..#",
    "#...pp....t......t.....p...#",
    "#E........t......t.........#",
    "############################",
]

_L6 = [
    "############################",
    "#......p......t......t.....#",
    "#....t.p......t.t....t.....#",
    "#....t.p......t.t....d.....#",
    "#E...p.t.ttt..t......p.ptt.#",
    "#......t......t......p.....#",
    "#ppdpptttDttttttttppdppdttt#",
    "#..........................#",
    "#..........................#",
    "#ttttttdttttdpppppttttttttd#",
    "#..........d.......d.......#",
    "#....tttt..t.......t.......#",
    "#..........p.ttttt.t...tpp.#",
    "#..........p.ttt...t.ttt...#",
    "#..........p.......t.......#",
    "############################",
]

_L7 = [
    "############################",
    "#......d......p......t.....#",
    "#......t..ttp.p.pp...t.ttt.#",
    "#....t.t..ttp.p......t..tt.#",
    "#......p......t......t.....#",
    "#ttdttppppppdtttttdtttttppD#",
    "#..........................#",
    "#..........................#",
    "#pppdptttttdttttttpppppptdt#",
    "#........t........p........#",
    "#........t........d.p...E..#",
    "#........t........p.p......#",
    "#.ttt....t.tp.....t........#",
    "#........t.tpp....t........#",
    "#........t........t........#",
    "############################",
]

_L8 = [
    "############################",
    "#....t...E.t......t........#",
    "#....d.ttt.t.pp...t...t....#",
    "#.tt.t.ttt.t......t..ttt...#",
    "#....t.....p......t........#",
    "#dttttpdppppttttdttdttttppp#",
    "#..........................#",
    "#..........................#",
    "#Dppppttttttttdtttppppppttd#",
    "#...........t.....p........#",
    "#.pp.....tt.t.....p........#",
    "#........tt.t..t..d....ptt.#",
    "#...........p..p..t.....tt.#",
    "#...........p.....t........#",
    "#...........p.....t........#",
    "############################",
]


class Level:
    """One job: the map, what stands on it, and the words around it."""

    def __init__(self, number, name, paint, start, key, gold, gems, energy,
                 guards, cameras, zones, tagline, brief, teaches, intro=None,
                 unlocks=None, pin=None, learning_security=False, dark=False,
                 tutorial=(), power_cut=None, lock_puzzle="copy", lockdown=False,
                 vents=(), guard_kinds=()):
        self.number = number
        self.seed = SEED_BASE + number
        self.name = name
        self.paint = paint                  # rows with t / p / # wall letters
        self.start = start
        self.key = key
        self.gold = list(gold)
        self.gems = list(gems)
        self.energy = list(energy)
        self.guard_routes = [list(route) for route in guards]
        self.camera_setups = [dict(x=x, y=y, directions=list(d)) for x, y, d in cameras]
        self.zones = list(zones)
        self.tagline = tagline              # one line under the name
        self.brief = brief                  # the mission text on the briefing card
        self.teaches = teaches              # what is new in this job
        self.intro = intro or []            # speech lines shown when the job starts
        self.unlocks = unlocks              # gadget unlocked by finishing the job
        self.pin = pin                      # None or {"door": (x, y), "clues": [(text, digit), ...]}
        self.learning_security = learning_security
        self.dark = dark
        self.tutorial = list(tutorial)      # [(trigger, text), ...] shown once in order
        # Load-shedding: (first tick, ticks it lasts, ticks from one cut to the next), or None.
        # During a cut the screen is dark except for guards, cameras and their beams.
        # The first cut comes within 8 seconds, sooner than even a perfect run can
        # finish, and the next one follows 10 to 15 seconds after the lights return.
        self.power_cut = power_cut
        # The red lock takes the key AND a quick code puzzle (see LOCK_PUZZLES in game.py).
        self.lock_puzzle = lock_puzzle
        # Lockdown: while a guard is chasing during an alarm, security shuts the door the
        # thief opened.  It opens again by itself, and cannot be shut again for a while.
        self.lockdown = lockdown
        # Vents: pairs of tiles joined by a crawl-way under the floor.  Both ends are
        # always on the thief's side of the red lock, so a vent never skips the key.
        self.vents = [tuple(map(tuple, pair)) for pair in vents]
        # Which sort of guard walks each route (see GUARD_KINDS in crew.py).
        kinds = list(guard_kinds)
        self.guard_kinds = [kinds[index] if index < len(kinds) else "regular"
                            for index in range(len(self.guard_routes))]

    def layout(self):
        """The rows in the letters environment/vault.py understands."""
        rows = [list(row.replace("t", WALL).replace("p", WALL)) for row in self.paint]

        def put(tile, symbol):
            rows[tile[1]][tile[0]] = symbol

        put(self.start, START_SYMBOL)
        put(self.key, KEY_SYMBOL)
        for tile in self.gold:
            put(tile, GOLD_SYMBOL)
        for tile in self.gems:
            put(tile, GEM_SYMBOL)
        for tile in self.energy:
            put(tile, ENERGY_SYMBOL)
        return ["".join(row) for row in rows]

    def vault_data(self):
        """The same dictionary vault_generator.generate_vault_data() returns."""
        return {"layout": self.layout(), "restricted_zones": list(self.zones),
                "guard_routes": [list(route) for route in self.guard_routes],
                "camera_setups": [dict(setup) for setup in self.camera_setups]}

    def build_vault(self):
        return Vault(seed=self.seed)

    def wall_paint(self, x, y):
        return PAINT.get(self.paint[y][x], "frame")

    @property
    def pin_code(self):
        return "".join(str(digit) for _clue, digit in self.pin["clues"]) if self.pin else ""


LEVELS = [
    Level(1, "Payday", _L1, start=(1, 1), key=(25, 3), gold=[(13, 11)], gems=[(16, 10)],
          energy=[(13, 3), (22, 12)],
          guards=[[(25, 7), (2, 7), (2, 6), (25, 6)]], cameras=[], zones=[(10, 9, 17, 14)],
          tagline="One bank. One guard. One very motivated graduate.",
          brief="Find the gold key, open the red lock, take anything shiny and walk out "
                "of the green door like you work here.",
          teaches="Moving, keys, loot and the exit",
          intro=["Pehla din. Pehli naukri.", "Pehla din. Pehli naukri. Technically."],
          unlocks="smoke", guard_kinds=["heavy"],
          tutorial=[("start", "Move with WASD or the arrow keys. Or click a tile and let A* walk you there."),
                    ("moved", "The gold KEY opens the red lock. Press G to see the route."),
                    ("key_collected", "Got it. The tag on the key has a code. Walk into the red lock and type it."),
                    ("door_unlocked", "Grab the loot. One piece is enough. Two is a career."),
                    ("loot_collected", "Now leave. The green EXIT is bottom left."),
                    ("spotted_by_guard", "He saw you! Break his line of sight or press Q for your signature move.")]),
    Level(2, "Paper Trail", _L2, start=(25, 13), key=(2, 1), gold=[(18, 13)], gems=[(19, 11)],
          energy=[(15, 3), (3, 13)],
          guards=[[(3, 7), (24, 7), (24, 6), (3, 6)]],
          cameras=[(1, 6, ["right", "down"]), (19, 14, ["left", "up"]), (8, 1, ["left", "down"])],
          zones=[(14, 9, 19, 14), (19, 1, 26, 4)],
          tagline="The archive branch. Somebody has to audit it.",
          brief="Cameras sweep in a pattern. Watch the purple beam, count the beat, "
                "and cross when it looks away.",
          teaches="Security cameras, your first gadget and load-shedding",
          intro=["Cameras. Great.", "Smile. Actually, don't."],
          unlocks="mouse", power_cut=(64, 40, 160), vents=[((1, 14), (21, 13))], guard_kinds=["sleepy"],
          tutorial=[("start", "Purple beams are cameras. They turn every couple of seconds."),
                    ("moved", "Press 1 to pop SMOKE. Nobody can see you inside the cloud."),
                    ("power_out", "Load-shedding! Only guards, cameras and their beams show until the power is back."),
                    ("power_back", "Bijli aa gayi. It will go again, so remember where the walls are."),
                    ("spotted_by_camera", "Caught on camera: the alarm is up and guards know where you were.")]),
    Level(3, "Red Tape", _L3, start=(24, 10), key=(19, 3), gold=[(5, 1)], gems=[(3, 2)],
          energy=[(13, 1), (13, 9)],
          guards=[[(2, 6), (25, 6), (25, 7), (2, 7)], [(9, 13), (16, 13), (16, 14), (9, 14)]],
          cameras=[(21, 1, ["left", "down"]), (6, 4, ["left", "up"]), (26, 7, ["left", "up"])],
          zones=[(1, 1, 6, 4), (17, 1, 21, 4)],
          tagline="Head office. Every door needs a form. You have none.",
          brief="Red floors are restricted. Step on one and the building gets "
                "suspicious, and suspicious guards walk faster.",
          teaches="Restricted zones and the alert meter",
          intro=["Authorised personnel only.", "I authorise myself."],
          unlocks="jammer", lock_puzzle="reverse", lockdown=True, vents=[((1, 14), (26, 14))],
          guard_kinds=["regular", "nervous"],
          tutorial=[("start", "Red floor = restricted. Standing on it raises the alert meter."),
                    ("door_relocked", "Lockdown! The guards shut the door you opened. It opens again by itself in a few seconds."),
                    ("entered_restricted", "SUSPICIOUS: guards patrol faster until things calm down."),
                    ("moved", "Press 2 to wind up the MOUSE. Guards cannot resist a squeak.")]),
    Level(4, "The Night Shift", _L4, start=(11, 1), key=(25, 14), gold=[(23, 2)], gems=[(26, 1)],
          energy=[(5, 12), (10, 3), (15, 9)],
          guards=[[(2, 6), (24, 6), (24, 7), (2, 7)], [(19, 4), (17, 4), (17, 1), (19, 1)],
                  [(19, 9), (22, 9), (22, 12), (19, 12)]],
          cameras=[(23, 4, ["up", "right"]), (26, 6, ["left", "down"]), (13, 4, ["left", "up"])],
          zones=[(15, 1, 21, 4), (23, 1, 26, 4)],
          tagline="Three guards, one flask of chai, zero patience.",
          brief="Three guards work nights. When one sees you they all come, and they "
                "plan their chase with the same A* you use.",
          teaches="Chases, and guards that plan routes",
          intro=["Ammi thinks this is a night shift.", "Ammi ko bola hai night shift hai. Jhoot bhi nahi bola."],
          unlocks="drink", power_cut=(40, 48, 144), lock_puzzle="reverse", lockdown=True,
          vents=[((1, 14), (26, 14))], guard_kinds=["heavy", "slim", "nervous"]),
    Level(5, "Cold Cash", _L5, start=(24, 9), key=(26, 3), gold=[(4, 3)], gems=[(5, 1)],
          energy=[(14, 3), (7, 12)],
          guards=[[(2, 7), (25, 7), (25, 6), (2, 6)], [(8, 1), (16, 1), (16, 4), (8, 4)],
                  [(18, 12), (22, 12), (22, 14), (18, 14)]],
          cameras=[(1, 1, ["right", "down"]), (26, 6, ["left", "down"]), (23, 4, ["up", "right"])],
          zones=[(1, 1, 6, 4), (23, 1, 26, 4)],
          tagline="Frozen assets. Literally.",
          brief="The key is a long walk past a camera. Or stand at the red lock, "
                "press E and crack the keypad. It only asks things a CS graduate knows.",
          teaches="Keypad locks: skip the key if you know your DSA",
          intro=["A keypad.", "Finally, a technical interview I can pass."],
          unlocks="id", power_cut=(56, 48, 152), lock_puzzle="sort", lockdown=True,
          vents=[((9, 14), (26, 14))], guard_kinds=["veteran", "sleepy", "slim"],
          pin={"door": (2, 5), "clues": [
              ("Children a binary tree node may have, at most", 2),
              ("log2(8). No calculator, this is a robbery", 3),
              ("The index of the first element, if you are civilised", 0)]},
          tutorial=[("start", "This vault has a keypad. Walk to the red lock and press E, or fetch the key.")]),
    Level(6, "The Exchange", _L6, start=(24, 14), key=(18, 2), gold=[(12, 2)], gems=[(8, 1)],
          energy=[(24, 2), (15, 11)],
          guards=[[(2, 7), (25, 7), (25, 8), (2, 8)], [(1, 12), (9, 12), (9, 14), (1, 14)],
                  [(17, 1), (19, 1), (19, 5), (17, 5)]],
          cameras=[(13, 1, ["left", "down"]), (6, 1, ["left", "down"]), (1, 8, ["right", "up"])],
          zones=[(8, 1, 13, 5), (15, 1, 20, 5)],
          tagline="Buy low. Run fast.",
          brief="This branch replaced its security chief with a learning AI. It was "
                "trained with Q-learning against thieves like you: it re-locks doors "
                "behind you and sends guards where you were last seen.",
          teaches="A building that learned to fight back",
          intro=["The security here is an AI.", "Of course it is. It took that job too."],
          unlocks="emp", learning_security=True, power_cut=(44, 48, 136), lock_puzzle="sort",
          vents=[((6, 2), (26, 1))], guard_kinds=["nervous", "heavy", "veteran"],
          tutorial=[("start", "The Security AI is real: a trained Q-table picks its move every tick."),
                    ("door_relocked", "It locked the door behind you. Locks time out. Stay calm, or use the keycard.")]),
    Level(7, "Blackout", _L7, start=(2, 14), key=(8, 4), gold=[(22, 1)], gems=[(23, 3)],
          energy=[(2, 2), (21, 13)],
          guards=[[(25, 6), (2, 6), (2, 7), (25, 7)], [(16, 9), (16, 11), (10, 11), (10, 9)],
                  [(17, 3), (20, 3), (20, 4), (17, 4)]],
          cameras=[(13, 1, ["left", "down"]), (22, 4, ["up", "right"]), (1, 7, ["right", "up"])],
          zones=[(8, 1, 13, 4), (22, 1, 26, 4)],
          tagline="Bijli gayi. Guards did not.",
          brief="Load-shedding. You see only what is near you, plus every torch and "
                "camera beam. Press G: A* never needed the lights on.",
          teaches="Darkness: navigate by torchlight and by algorithm",
          intro=["Power cut.", "Bijli gayi. For once, load-shedding is on my side."],
          unlocks="uv", dark=True, lock_puzzle="plus1", lockdown=True,
          vents=[((8, 14), (26, 14))], guard_kinds=["slim", "sleepy", "heavy"],
          tutorial=[("start", "Lights out. Guards' torches still show. Press G to see the A* route in the dark.")]),
    Level(8, "The Last Cache", _L8, start=(14, 4), key=(25, 2), gold=[(10, 13)], gems=[(5, 12)],
          energy=[(2, 1), (22, 13), (15, 13)],
          guards=[[(2, 6), (25, 6), (25, 7), (2, 7)], [(4, 9), (8, 9), (8, 13), (4, 13)],
                  [(26, 1), (26, 4), (20, 4), (20, 1)], [(19, 13), (25, 13), (25, 14), (19, 14)]],
          cameras=[(11, 9, ["left", "down"]), (26, 7, ["left", "up"]), (6, 1, ["right", "down"]),
                   (19, 4, ["up", "right"])],
          zones=[(1, 9, 11, 14), (19, 1, 26, 4)],
          tagline="The bank that hired an AI instead of you.",
          brief="Head office, run by the AI that got your job. Four guards, four cameras, "
                "a keypad lock, restricted floors and the lights on a timer. Everything "
                "you have learned, in one building.",
          teaches="Everything at once",
          intro=["JOB APPLICATION 127 sends its regards.", "Regards returned. With interest."],
          unlocks="decoy", learning_security=True, power_cut=(40, 56, 136), lock_puzzle="plus1",
          vents=[((1, 1), (26, 14))], guard_kinds=["veteran", "slim", "nervous", "heavy"],
          pin={"door": (1, 8), "clues": [
              ("Stack push, push, pop. Items left", 1),
              ("Edges in a tree with 5 nodes", 4),
              ("Worst-case comparisons, binary search over 8 sorted items", 4)]},
          tutorial=[("start", "The last one. The Security AI picks its move every tick. The red lock takes the key or the riddle.")]),
]

LEVELS_BY_SEED = {level.seed: level for level in LEVELS}
LEVELS_BY_NUMBER = {level.number: level for level in LEVELS}


def level_for_seed(seed):
    return LEVELS_BY_SEED.get(seed)


def install():
    """
    Teach the vault generator the campaign seeds (see the top of this file).
    Safe to call more than once.
    """
    from environment import vault_generator
    current = vault_generator.generate_vault_data
    if getattr(current, "knows_campaign", False):
        return
    def generate_vault_data(seed, *args, **kwargs):
        level = LEVELS_BY_SEED.get(seed)
        if level is not None:
            return level.vault_data()
        return current(seed, *args, **kwargs)
    generate_vault_data.knows_campaign = True
    generate_vault_data.__doc__ = current.__doc__
    vault_generator.generate_vault_data = generate_vault_data


def daily_level(day=None):
    """
    Today's "Daily Heist": a vault from the project's seeded generator.  The seed
    is the date (20261221), so everybody gets the same vault on the same day
    and a new one tomorrow, with no server involved.
    """
    import datetime
    from environment.vault import DOOR, LOCKED_DOOR, EXIT
    day = day or datetime.date.today()
    seed = day.year * 10000 + day.month * 100 + day.day
    vault = None
    for _try in range(20):                      # a seed the generator cannot solve is skipped
        try:
            vault = Vault(seed=seed)
            break
        except Exception:
            seed += 1000000
    if vault is None:
        vault = Vault(seed=101)
        seed = 101
    paint = []
    for y, row in enumerate(vault.grid):
        letters = ""
        for x, tile in enumerate(row):
            if tile == WALL:
                letters += {"frame": "#", "pink": "p", "teal": "t"}[generated_paint(x, y, seed, vault.width, vault.height)]
            else:
                letters += tile if tile in (DOOR, LOCKED_DOOR, EXIT) else "."
        paint.append(letters)
    level = Level(0, "Daily Heist", paint, start=vault.start, key=vault.start, gold=[], gems=[],
                  energy=[], guards=vault.guard_routes,
                  cameras=[(c["x"], c["y"], c["directions"]) for c in vault.camera_setups],
                  zones=vault.restricted_zones,
                  tagline=day.strftime("%d %B %Y") + ". A new vault every day, the same for everyone.",
                  brief="Today's vault was built by the seeded generator. Nobody designed "
                        "it, nobody has seen it, and the validator promises it can be done.",
                  teaches="A fresh vault from seed " + str(seed), power_cut=(48, 48, 144),
                  lock_puzzle="reverse", lockdown=True,
                  guard_kinds=[("heavy", "slim", "sleepy", "nervous", "veteran")[(seed + index) % 5]
                               for index in range(len(vault.guard_routes))])
    level.seed = seed
    level.daily = True
    return level
