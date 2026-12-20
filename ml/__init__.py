"""
ml package - the LEARNED HEURISTIC: how risky is it to enter a tile?

    features.py          numbers that describe a tile right now
    simulation_thief.py  a scripted thief that creates varied simulations
    generate_dataset.py  plays real games and writes the dataset
    train_models.py      trains Linear Regression and Random Forest
    evaluate_models.py   tests them on unseen vaults and writes the report
    predictor.py         load a model and ask for risks  <- use this one

This is separate from Q-learning and does not change the search algorithms.
See docs/LEARNED_HEURISTIC.md.
"""
