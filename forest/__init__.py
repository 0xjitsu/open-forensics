"""Forest of Trust — a playable regrowth simulation that reverses open-forensics."""

from .engine import ForestGame, STRATEGIES, compare_strategies
from .soil import load_soil

__version__ = "0.1.0"
__all__ = ["ForestGame", "STRATEGIES", "compare_strategies", "load_soil", "__version__"]
