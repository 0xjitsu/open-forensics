"""Example leaderboard forger submission: subtle Gaussian + 15% row cloning."""
import numpy as np

def forge(rng: np.random.Generator) -> dict:
    g0 = rng.normal(50.0, 10.0, size=(30, 4))
    g1 = np.vstack([g0[:5] + rng.normal(0.0, 0.3, size=(5, 4)), rng.normal(54.0, 10.0, size=(25, 4))])
    return {"values": np.round(np.vstack([g0, g1]), 2), "groups": [g0[:, 0], g1[:, 0]], "decimals": 2, "label": 1}
