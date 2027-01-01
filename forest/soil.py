"""Load verified real-data soil for Forest of Trust."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SOIL_PATH = Path(__file__).resolve().parent.parent / "data" / "forest_soil.json"


def load_soil(path: Path | None = None) -> dict[str, Any]:
    target = path or SOIL_PATH
    with open(target, encoding="utf-8") as f:
        return json.load(f)
