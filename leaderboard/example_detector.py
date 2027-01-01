"""Example leaderboard detector submission: flags platykurtic / uniform RNG tails."""
import numpy as np
from scipy import stats

def detect(sample: dict) -> float:
    vals = sample.get("values")
    if vals is None:
        return 0.0
    arr = np.asarray(vals, dtype=float).ravel()
    arr = arr[np.isfinite(arr)]
    if arr.size < 15:
        return 0.0
    k = float(stats.kurtosis(arr))
    return float(max(0.0, min(1.0, (-k - 0.4) / 0.9))) if k < -0.4 else 0.0
