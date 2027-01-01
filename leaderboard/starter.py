# Starter: change either function, then score leaderboard.starter.
import numpy as np
from scipy.stats import skew

def detect(sample):
    return float(np.clip(1 - abs(skew(np.asarray(sample["values"], dtype=float).ravel())), 0, 1))

def forge(rng):
    values = np.round(rng.normal(50, 10, size=(60, 4)), 2)
    return {"values": values, "groups": [values[:30, 0], values[30:, 0]], "decimals": 2}
