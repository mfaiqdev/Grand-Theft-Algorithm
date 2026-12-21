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
