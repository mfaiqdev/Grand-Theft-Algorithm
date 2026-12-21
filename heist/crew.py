"""
crew.py - The three thieves and the gadgets they can pack.

A thief is more than a costume: each has a passive trait that is always on and
a signature move on a cooldown.  The numbers live here so they are easy to
tune; heist/game.py reads them and applies the effects.

One game tick is one step of the game.  The campaign runs 8 ticks a second,
so 24 ticks is 3 seconds.
"""

TICKS_PER_SECOND = 8


class Thief:
    def __init__(self, key, name, title, quote, bio, passive_name, passive_text,
                 move_name, move_text, move, colour, stats, **traits):
        self.key = key
        self.name = name
        self.title = title
        self.quote = quote
        self.bio = bio
        self.passive_name = passive_name
        self.passive_text = passive_text
        self.move_name = move_name
        self.move_text = move_text
        self.move = move                    # {"range", "stun", "cooldown", "area"}
        self.colour = colour
        self.stats = stats                  # bars on the crew screen, 1 to 5
        self.gadget_slots = traits.get("gadget_slots", 3)
        self.energy_scale = traits.get("energy_scale", 1.0)
        self.notice_range = traits.get("notice_range")     # None = the normal guard range


CREW = [
    Thief("laibah", "Laibah", "The Silent Compiler",
          "Zero warnings. Zero witnesses.",
          "Wrote a compiler in second year. Nobody noticed. She has been practising "
          "going unnoticed ever since.",
          "Runs Silent", "Guards only notice her within 4 tiles, not 5.",
          "Heel Toss", "Throws a shoe at the nearest guard within 4 tiles. Out cold for 4 seconds.",
          {"range": 4, "stun": 32, "cooldown": 72, "area": False},
          (158, 38, 72), {"Stealth": 5, "Stamina": 3, "Gadgets": 3, "Reach": 2},
          notice_range=4),
    Thief("sarah", "Sarah", "The Bug Bounty Bandit",
          "I report vulnerabilities. Eventually.",
          "Found a flaw in the bank's website and asked for a bounty. They sent a "
          "thank-you e-mail. She is here to collect.",
          "Cardio", "Uses 25% less energy for every step.",
          "Rolling Thunder", "Flattens every guard within 3 tiles for 3 seconds. Roti can wait.",
          {"range": 3, "stun": 24, "cooldown": 104, "area": True},
          (28, 128, 126), {"Stealth": 3, "Stamina": 5, "Gadgets": 3, "Reach": 3},
          energy_scale=0.75),
    Thief("faiq", "Faiq", "The Unemployed Engineer",
          "127 applications. One of them had to work.",
          "Dream job: astronaut. Actual job: none. Carries more tools than he needs, "
          "because he has been told to 'come prepared' in every rejection e-mail.",
          "Over-Prepared", "Packs 4 gadgets instead of 3.",
          "Bubble Trouble", "Spits gum at the nearest guard he can see, up to 7 tiles away. Stuck for 3 seconds.",
          {"range": 7, "stun": 24, "cooldown": 80, "area": False},
          (92, 96, 112), {"Stealth": 3, "Stamina": 3, "Gadgets": 5, "Reach": 5},
          gadget_slots=4),
]
CREW_BY_KEY = {thief.key: thief for thief in CREW}


class Gadget:
    def __init__(self, key, name, text, joke, ticks=0, amount=0):
        self.key = key
        self.name = name
        self.text = text                    # what it does, for the kit screen
        self.joke = joke                    # the line shown when it is used
        self.ticks = ticks                  # how long the effect lasts
        self.amount = amount


GADGETS = [
    Gadget("smoke", "Smoke", "Hides you inside a cloud for 3 seconds",
           "Guard sahib? Aap kahan hain?", ticks=24, amount=2),
    Gadget("mouse", "Mouse", "A wind-up mouse lures nearby guards away",
           "Ek chooha. Do guard. Zero dimagh.", ticks=0, amount=10),
    Gadget("jammer", "Jammer", "Switches every camera off for 9 seconds",
           "CCTV has left the chat.", ticks=72),
    Gadget("drink", "Drink", "Restores 45 energy",
           "Chai would have been cheaper.", amount=45),
    Gadget("id", "Keycard", "Cancels the alarm and calls the guards off",
           "Employee of the month. Somehow.", ticks=0),
    Gadget("emp", "EMP", "Freezes guards and cameras for 5 seconds",
           "Bijli gayi. Is baar meri marzi se.", ticks=40),
    Gadget("uv", "UV Torch", "Shows the answer to every lock on this job",
           "For once, the answer is on the wall."),
    Gadget("decoy", "Decoy", "A hologram of you. Guards nearby go and arrest it",
           "Finally, someone to do my shift.", ticks=48, amount=14),
]
GADGETS_BY_KEY = {gadget.key: gadget for gadget in GADGETS}
STARTING_GADGETS = []                       # job 1 is played with the signature move only


class GuardKind:
    """One sort of guard.  heist/game.py (HeistSecurity) reads the numbers; the
    original Guard class is not changed, it is only asked to move more or less often."""

    def __init__(self, key, name, title, text, counter, badge, colour, wide=1.0, tall=1.0,
                 rest_every=0, extra_every=0, sight=None, nap=None, calls_backup=False, uniform=None,
                 shape=None):
        self.key = key
        self.name = name
        self.title = title
        self.text = text                    # what he does, for the Guards screen
        self.counter = counter              # how to get past him
        self.badge = badge                  # one letter shown above his head
        self.colour = colour
        self.wide = wide                    # how the picture is stretched
        self.tall = tall
        self.rest_every = rest_every        # stands still on every Nth tick (0 = never): slower
        self.extra_every = extra_every      # gets a second turn on every Nth tick (0 = never): faster
        self.sight = sight                  # tiles he sees (None = the normal 5)
        self.nap = nap                      # (ticks asleep, ticks from one nap to the next) or None
        self.calls_backup = calls_backup
        self.uniform = uniform              # hue of his uniform in degrees (None = the original lavender)
        # His physique: [(how far down the body, 0 = cap .. 1 = shoes; how wide there), ...].
        # The drawing is widened or narrowed row by row between these points, so a belly
        # can be big while the head stays a head.  None = stretch evenly by 'wide'.
        self.shape = shape


GUARD_KINDS = [
    GuardKind("regular", "Guard Sahib", "By the book",
              "Walks his route, chases what he sees, goes home when he loses you. Lavender uniform.",
              "Stay out of the yellow beam.", "G", (176, 160, 240)),
    GuardKind("heavy", "Bhari Bhai", "Built like a vault door",
              "Never says no to biryani. A third slower than the others, on patrol and in a chase. The big belly, in rust orange.",
              "Outrun him. Do not let him corner you: he fills a corridor.", "B", (242, 116, 60),
              wide=1.34, tall=0.97, rest_every=3, uniform=18,
              shape=[(0.0, 1.12), (0.28, 1.2), (0.46, 1.75), (0.70, 1.95), (0.84, 1.5), (1.0, 1.3)]),
    GuardKind("slim", "Tez Raftaar", "Runs marathons for fun",
              "A third faster, but short-sighted: he sees 4 tiles, not 5. Tall and thin as a pole, in green.",
              "Do not race him. Break his line of sight or stun him.", "T", (84, 214, 116),
              wide=0.76, tall=1.2, extra_every=3, sight=4, uniform=135,
              shape=[(0.0, 0.86), (0.28, 0.8), (0.44, 0.52), (0.74, 0.5), (0.88, 0.58), (1.0, 0.7)]),
    GuardKind("sleepy", "Neend Nawab", "Employee of the nap",
              "Dozes off for 4 seconds, every 15. Asleep he sees nothing and catches nobody. An alarm wakes him. In sky blue.",
              "Wait for the Zzz, then walk right past.", "Z", (84, 214, 236),
              nap=(32, 120), uniform=190, tall=0.96,
              shape=[(0.0, 1.0), (0.46, 1.0), (0.66, 1.3), (0.8, 1.15), (1.0, 1.0)]),
    GuardKind("nervous", "Ghabra Gaya", "First week on the job",
              "The moment he sees you he radios every guard in the building. Small, sweating, in pink.",
              "Never let HIM be the one who spots you.", "!", (240, 104, 190),
              wide=0.8, tall=0.8, calls_backup=True, uniform=322,
              shape=[(0.0, 0.9), (0.3, 0.8), (0.5, 0.72), (0.8, 0.72), (1.0, 0.8)]),
    GuardKind("veteran", "Ustad Jee", "30 years of night shifts",
              "Sees 7 tiles instead of 5. His beam is the long one. Tall, broad shoulders, in khaki.",
              "Keep walls between you. Smoke still works.", "U", (222, 214, 84),
              wide=1.06, tall=1.14, sight=7, uniform=62,
              shape=[(0.0, 1.05), (0.26, 1.1), (0.36, 1.45), (0.52, 1.35), (0.72, 1.05), (1.0, 1.1)]),
]
GUARD_KINDS_BY_KEY = {kind.key: kind for kind in GUARD_KINDS}
