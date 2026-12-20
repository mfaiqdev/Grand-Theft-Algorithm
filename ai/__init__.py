"""
ai package - the learning agents.

    q_learning.py      tabular Q-learning table
    thief_agent.py     Thief AI (state key + choose / learn)
    train_thief.py     training and evaluation of the thief
    controllers.py     where agents are plugged into the game screens
    security_agent.py  Security AI   (placeholder)
    training.py        shared training loop   (placeholder)

Agents talk to the game only through environment.game.Game:
    state = game.reset()
    state, reward, done, info = game.step(action)
"""
