"""
heist - the campaign ("product") layer of Grand Theft Algorithm.

Everything in this package sits ON TOP of the original project.  The game
rules (environment/), the searches (algorithms/), the learning agents (ai/)
and the risk model (ml/) are used exactly as they are and are not edited.

    levels.py       the eight campaign jobs (maps, guards, cameras, story text)
    crew.py         the three playable thieves and the gadgets
    game.py         HeistGame: the original Game plus lives, gadgets and stuns
    progress.py     the save file: unlocked jobs, stars, achievements
    rating.py       par scores worked out by the project's own A* and BFS
    coach.py        the AI walkthrough, played by the trained Thief AI
    writing.py      story captions, rejection e-mails and one-liners

Importing the package registers the campaign maps (see levels.install).
"""

from heist.levels import install

install()
