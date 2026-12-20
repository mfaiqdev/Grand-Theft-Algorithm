"""
seeds.py - Which vault seeds are used for training, validation and testing.

A learning system must be tested on vaults it has NEVER seen.  So every seed
belongs to exactly one group, decided by the seed number itself:

    seed % 20  =  0 ... 13   ->  "train"        70 %
    seed % 20  = 14 ... 16   ->  "validation"   15 %
    seed % 20  = 17 ... 19   ->  "test"         15 %

("%" gives the remainder after dividing.)  Because the rule never changes, a
test seed can never end up in the training data by accident.
"""

import random

SPLIT_TRAIN = "train"
SPLIT_VALIDATION = "validation"
SPLIT_TEST = "test"
SPLITS = (SPLIT_TRAIN, SPLIT_VALIDATION, SPLIT_TEST)


def split_of_seed(seed):
    """Which group does this seed belong to?"""
    remainder = seed % 20
    if remainder < 14:
        return SPLIT_TRAIN
    if remainder < 17:
        return SPLIT_VALIDATION
    return SPLIT_TEST


def seeds_for_split(split, count, first_seed=0):
    """The first 'count' seeds (starting at first_seed) that belong to 'split'."""
    if split not in SPLITS:
        raise ValueError("Unknown split: " + str(split))
    seeds = []
    seed = first_seed
    while len(seeds) < count:
        if split_of_seed(seed) == split:
            seeds.append(seed)
        seed += 1
    return seeds


def random_seed():
    """
    Pick a fresh seed for a "random vault".  It uses its own random source, so
    Python's global random numbers are not touched.
    """
    return random.SystemRandom().randrange(1_000_000)
