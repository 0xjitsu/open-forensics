"""Core simulation engine for Forest of Trust.

Reverses open-forensics v2 (decay, zombie citations, paper-mill logging)
using Costa Rica's documented forest-recovery policy architecture:
  1. Ban on cutting mature forest (Law 7575 Art. 19) -> Old-Growth Protection
  2. Nationwide protected areas (SINAC, ~26.6% land) -> Open Data Commons corridors
  3. Payment for Environmental Services (PSA, funded by 3.5% fuel tax, Law 8114)
     -> Damage Levy on paper mills / zombie citations funding replication credits
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
import math
import random
from typing import Any

from .soil import load_soil

STAGES = ("logged", "clearing", "sapling", "canopy", "old_growth")
STAGE_INDEX = {s: i for i, s in enumerate(STAGES)}
STAGE_WEIGHT = {
    "logged": 0.0,
    "clearing": 0.0,
    "sapling": 0.35,
    "canopy": 0.85,
    "old_growth": 1.0,
}

ACTION_COSTS = {
    "replicate": 3,
    "protect": 4,
    "open_commons": 5,
    "quarantine": 2,
    "set_levy": 0,
    "pass": 0,
    "step": 0,
}


@dataclass
class Tile:
    id: int
    x: int
    y: int
    doi: str
    title: str
    authors: str
    journal: str
    year: int
    source: str
    biome: str
    open_access: bool
    real_outcome: str
    zombie_citations_post: int
    stage: str
    integrity: float
    replications: int
    protected: bool
    commons: bool
    quarantined: bool = False

    def is_forest(self) -> bool:
        return self.stage in ("canopy", "old_growth")

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["integrity"] = round(self.integrity, 1)
        return d


class ForestGame:
    """Deterministic, turn-based Forest of Trust simulation."""

    def __init__(
        self,
        seed: int = 42,
        levy_rate: float = 3.5,
        start_year: int = 1987,
        target_cover_pct: float = 59.0,
        soil: dict[str, Any] | None = None,
    ) -> None:
        self.seed = int(seed)
        self.rng = random.Random(self.seed)
        self.soil = soil or load_soil()
        self.grid_size = int(self.soil["grid_size"])
        self.start_year = int(start_year)
        self.year = int(start_year)
        self.turn = 0
        self.target_cover_pct = float(target_cover_pct)
        self.levy_rate = max(0.0, min(10.0, float(levy_rate)))
        self.psa_pool = 8.0
        self.total_levy_collected = 0.0
        self.total_replications = 0
        self.total_quarantines = 0
        self.total_logging_events = 0
        self.total_natural_regrowth = 0
        self.year_log: list[str] = []

        self.tiles: list[Tile] = []
        for raw in self.soil["tiles"]:
            self.tiles.append(
                Tile(
                    id=int(raw["id"]),
                    x=int(raw["x"]),
                    y=int(raw["y"]),
                    doi=str(raw["doi"]),
                    title=str(raw["title"]),
                    authors=str(raw["authors"]),
                    journal=str(raw["journal"]),
                    year=int(raw["year"]),
                    source=str(raw["source"]),
                    biome=str(raw["biome"]),
                    open_access=bool(raw["open_access"]),
                    real_outcome=str(raw["real_outcome"]),
                    zombie_citations_post=int(raw.get("zombie_citations_post", 0)),
                    stage=str(raw["initial_stage"]),
                    integrity=float(raw["initial_integrity"]),
                    replications=int(raw["initial_replications"]),
                    protected=bool(raw["initial_protected"]),
                    commons=bool(raw["initial_commons"]),
                    quarantined=False,
                )
            )
        self.history: list[dict[str, Any]] = [self.snapshot()]

    def tile_at(self, x: int, y: int) -> Tile:
        if not (0 <= x < self.grid_size and 0 <= y < self.grid_size):
            raise ValueError(f"Coordinates ({x}, {y}) out of bounds for {self.grid_size}x{self.grid_size} grid")
        return self.tiles[y * self.grid_size + x]

    def neighbors(self, x: int, y: int, radius: int = 1, orthogonal: bool = True) -> list[Tile]:
        out: list[Tile] = []
        for dy in range(-radius, radius + 1):
            for dx in range(-radius, radius + 1):
                if dx == 0 and dy == 0:
                    continue
                if orthogonal and abs(dx) + abs(dy) > radius:
                    continue
                nx, ny = x + dx, y + dy
                if 0 <= nx < self.grid_size and 0 <= ny < self.grid_size:
                    out.append(self.tile_at(nx, ny))
        return out

    def cover_pct(self) -> float:
        forest_tiles = sum(1 for t in self.tiles if t.is_forest())
        return round(forest_tiles / len(self.tiles) * 100.0, 2)

    def weighted_trust_pct(self) -> float:
        total = sum(STAGE_WEIGHT[t.stage] for t in self.tiles)
        return round(total / len(self.tiles) * 100.0, 2)

    def protected_pct(self) -> float:
        n = sum(1 for t in self.tiles if t.protected or t.commons)
        return round(n / len(self.tiles) * 100.0, 2)

    def commons_pct(self) -> float:
        n = sum(1 for t in self.tiles if t.commons)
        return round(n / len(self.tiles) * 100.0, 2)

    def corridor_links(self) -> int:
        links = 0
        for t in self.tiles:
            if not t.commons:
                continue
            for nb in self.neighbors(t.x, t.y, radius=1, orthogonal=True):
                if nb.commons and nb.id > t.id:
                    links += 1
        return links

    def zombie_pressure(self) -> float:
        active = sum(
            (0.25 if t.quarantined else 1.0) * (1.0 + min(t.zombie_citations_post, 100) / 100.0)
            for t in self.tiles
            if t.stage == "logged"
        )
        return round(active, 2)

    def decay_counterfactual_pct(self) -> float:
        """v2 senescence baseline: exponential decay toward ~9.4% cover with 2.72 yr zombie half-life."""
        base = float(self.soil["initial_cover_pct"])
        floor = 9.4
        # Smooth senescence decay matching v2's 2.72 yr zombie persistence timescale (scaled per turn)
        decayed = floor + (base - floor) * math.exp(-self.turn * math.log(2) / 9.5)
        return round(decayed, 2)

    def snapshot(self) -> dict[str, Any]:
        counts = {s: sum(1 for t in self.tiles if t.stage == s) for s in STAGES}
        return {
            "turn": self.turn,
            "year": self.year,
            "cover_pct": self.cover_pct(),
            "weighted_trust_pct": self.weighted_trust_pct(),
            "protected_pct": self.protected_pct(),
            "commons_pct": self.commons_pct(),
            "corridor_links": self.corridor_links(),
            "psa_pool": round(self.psa_pool, 2),
            "levy_rate": round(self.levy_rate, 2),
            "zombie_pressure": self.zombie_pressure(),
            "counts": counts,
            "decay_counterfactual_pct": self.decay_counterfactual_pct(),
            "target_reached": self.cover_pct() >= self.target_cover_pct,
        }

    def apply_action(self, action: dict[str, Any]) -> dict[str, Any]:
        """Apply a single player/agent action and return a structured result."""
        kind = str(action.get("action") or "").strip().lower()
        if kind not in ACTION_COSTS:
            raise ValueError(f"Unknown action '{kind}'. Valid: {sorted(ACTION_COSTS.keys())}")

        if kind in ("pass", "step"):
            return self.step_year()

        if kind == "set_levy":
            rate = float(action.get("rate", self.levy_rate))
            self.levy_rate = max(0.0, min(10.0, round(rate, 2)))
            msg = f"Set PSA damage levy to {self.levy_rate:.1f}%."
            self.year_log.append(msg)
            return {"ok": True, "action": kind, "message": msg, "levy_rate": self.levy_rate}

        x = int(action["x"])
        y = int(action["y"])
        tile = self.tile_at(x, y)
        cost = ACTION_COSTS[kind]

        if self.psa_pool < cost:
            return {
                "ok": False,
                "action": kind,
                "message": f"Insufficient PSA credits ({self.psa_pool:.1f} < {cost}).",
            }

        if kind == "replicate":
            self.psa_pool -= cost
            self.total_replications += 1
            tile.replications += 1
            idx = STAGE_INDEX[tile.stage]
            if tile.stage == "logged":
                tile.stage = "clearing"
                tile.quarantined = False
                tile.integrity = max(tile.integrity, 25.0)
            elif idx < len(STAGES) - 1:
                tile.stage = STAGES[idx + 1]
                tile.integrity = min(100.0, tile.integrity + 24.0)
            else:
                tile.integrity = min(100.0, tile.integrity + 12.0)
            msg = f"Replicated ({x},{y}) -> {tile.stage} (integrity {tile.integrity:.0f})."
            self.year_log.append(msg)
            return {"ok": True, "action": kind, "tile": tile.to_dict(), "message": msg, "psa_pool": round(self.psa_pool, 2)}

        if kind == "protect":
            if not tile.is_forest():
                return {"ok": False, "action": kind, "message": "Only canopy or old-growth tiles can be legally protected (Law 7575)."}
            if tile.protected:
                return {"ok": False, "action": kind, "message": "Tile is already protected old growth."}
            self.psa_pool -= cost
            tile.protected = True
            tile.stage = "old_growth"
            tile.integrity = min(100.0, max(tile.integrity, 90.0))
            msg = f"Protected old growth at ({x},{y}) under Law 7575 ban."
            self.year_log.append(msg)
            return {"ok": True, "action": kind, "tile": tile.to_dict(), "message": msg, "psa_pool": round(self.psa_pool, 2)}

        if kind == "open_commons":
            if tile.stage == "logged":
                return {"ok": False, "action": kind, "message": "Quarantine or clear logging blight before opening a data commons."}
            if tile.commons:
                return {"ok": False, "action": kind, "message": "Tile is already an Open Data Commons."}
            self.psa_pool -= cost
            tile.commons = True
            tile.open_access = True
            if tile.stage == "clearing":
                tile.stage = "sapling"
            tile.integrity = min(100.0, tile.integrity + 18.0)
            msg = f"Opened SINAC Data Commons at ({x},{y}) (corridors: {self.corridor_links()})."
            self.year_log.append(msg)
            return {"ok": True, "action": kind, "tile": tile.to_dict(), "message": msg, "psa_pool": round(self.psa_pool, 2)}

        if kind == "quarantine":
            if tile.stage != "logged":
                return {"ok": False, "action": kind, "message": "Only logged/blighted tiles need quarantine."}
            self.psa_pool -= cost
            self.total_quarantines += 1
            bounty = round(0.8 + self.levy_rate * 0.22, 2)
            self.psa_pool += bounty
            self.total_levy_collected += bounty
            if tile.quarantined:
                tile.stage = "clearing"
                tile.quarantined = False
                tile.integrity = 24.0
                msg = f"Cleared quarantined blight at ({x},{y}) -> clearing (+{bounty:.1f} PSA levy)."
            else:
                tile.quarantined = True
                tile.integrity = max(tile.integrity, 15.0)
                msg = f"Quarantined zombie/paper-mill tile at ({x},{y}) (+{bounty:.1f} PSA levy)."
            self.year_log.append(msg)
            return {"ok": True, "action": kind, "tile": tile.to_dict(), "message": msg, "psa_pool": round(self.psa_pool, 2)}

        raise ValueError(f"Unhandled action {kind}")

    def step_year(self) -> dict[str, Any]:
        """Advance simulation by one year: logging/zombie pressure, natural regrowth, PSA levy."""
        self.turn += 1
        self.year += 1
        events: list[str] = []

        # 1. Logging & Zombie Citation Pressure (paper mills + post-retraction spread)
        active_logged = [t for t in self.tiles if t.stage == "logged"]
        # Decay existing unshielded saplings/canopy adjacent to active logged tiles
        for src in active_logged:
            spread_prob = 0.08 if src.quarantined else 0.28
            for nb in self.neighbors(src.x, src.y, radius=1, orthogonal=True):
                if nb.protected or nb.commons or nb.stage == "logged":
                    continue
                # Protected orthogonal neighbors shield this tile
                shielded = any(n2.protected for n2 in self.neighbors(nb.x, nb.y, radius=1, orthogonal=True))
                eff_prob = spread_prob * (0.45 if shielded else 1.0)
                if self.rng.random() < eff_prob:
                    idx = STAGE_INDEX[nb.stage]
                    if idx > 0:
                        nb.stage = STAGES[idx - 1]
                        nb.integrity = max(5.0, nb.integrity - 20.0)
                        self.total_logging_events += 1
                        events.append(f"Zombie/mill logging hit ({nb.x},{nb.y}) -> {nb.stage}")

        # Background paper-mill incursion on vulnerable unshielded clearing/sapling (scales down as commons grow)
        commons_shield = max(0.25, 1.0 - self.commons_pct() / 100.0 * 1.4)
        if self.rng.random() < 0.35 * commons_shield:
            vulnerable = [t for t in self.tiles if t.stage in ("clearing", "sapling") and not t.protected and not t.commons]
            if vulnerable:
                victim = self.rng.choice(vulnerable)
                victim.stage = "logged"
                victim.quarantined = False
                victim.integrity = 8.0
                self.total_logging_events += 1
                events.append(f"Paper-mill incursion at ({victim.x},{victim.y})")

        # 2. Natural Regrowth (Costa Rica secondary succession + SINAC corridor seeding)
        corridor_bonus = min(0.24, self.corridor_links() * 0.04)
        for t in self.tiles:
            if t.stage in ("logged", "old_growth"):
                continue
            nbs = self.neighbors(t.x, t.y, radius=1, orthogonal=False)
            healthy_nbs = sum(1 for nb in nbs if nb.is_forest())
            commons_nbs = sum(1 for nb in nbs if nb.commons)
            prot_nbs = sum(1 for nb in nbs if nb.protected)
            logged_nbs = sum(1 for nb in nbs if nb.stage == "logged" and not nb.quarantined)

            if logged_nbs > 0 and not t.commons:
                continue

            # Regrowth chance increases strongly near commons corridors & protected old growth
            regrow_prob = (
                0.015 * healthy_nbs
                + 0.075 * commons_nbs
                + 0.045 * prot_nbs
                + (0.10 if t.commons else 0.0)
                + (corridor_bonus if (commons_nbs > 0 or t.commons) else 0.0)
            )
            if t.open_access:
                regrow_prob += 0.03

            if self.rng.random() < min(0.75, regrow_prob):
                idx = STAGE_INDEX[t.stage]
                if idx < STAGE_INDEX["canopy"]:
                    t.stage = STAGES[idx + 1]
                    t.integrity = min(92.0, t.integrity + 18.0)
                    self.total_natural_regrowth += 1
                    events.append(f"Natural regrowth at ({t.x},{t.y}) -> {t.stage}")
                elif t.stage == "canopy" and (t.commons or commons_nbs >= 2) and self.rng.random() < 0.30:
                    t.stage = "old_growth"
                    t.integrity = min(98.0, t.integrity + 10.0)
                    self.total_natural_regrowth += 1

        # 3. PSA Stewardship Pool Refill (Damage Levy — Costa Rica Law 8114 fuel tax model)
        # Levy taxes opaque/logged/unverified activity; friction reduces efficiency above 7.5%
        taxable_base = 8.0 + sum(1.4 for t in self.tiles if t.stage == "logged") + sum(0.35 for t in self.tiles if not t.open_access)
        friction = 1.0 if self.levy_rate <= 7.5 else max(0.55, 1.0 - (self.levy_rate - 7.5) * 0.14)
        levy_income = taxable_base * (self.levy_rate / 100.0) * 5.5 * friction
        # Ecosystem dividend from healthy protected canopy (water/carbon/open-science co-benefits)
        ecosystem_dividend = 1.6 + 0.09 * sum(1 for t in self.tiles if t.is_forest()) + 0.22 * self.corridor_links()
        income = round(levy_income + ecosystem_dividend, 2)
        self.psa_pool = min(24.0, round(self.psa_pool + income, 2))
        self.total_levy_collected = round(self.total_levy_collected + levy_income, 2)

        snap = self.snapshot()
        snap["income"] = income
        snap["levy_income"] = round(levy_income, 2)
        snap["events"] = events[:6]
        self.history.append(snap)
        self.year_log = events
        return {"ok": True, "action": "step", "snapshot": snap}

    def state_summary(self, include_tiles: bool = True) -> dict[str, Any]:
        out: dict[str, Any] = {
            "game": "forest_of_trust",
            "seed": self.seed,
            "turn": self.turn,
            "year": self.year,
            "target_cover_pct": self.target_cover_pct,
            "current": self.snapshot(),
            "totals": {
                "replications": self.total_replications,
                "quarantines": self.total_quarantines,
                "logging_events": self.total_logging_events,
                "natural_regrowth": self.total_natural_regrowth,
                "levy_collected": round(self.total_levy_collected, 2),
            },
            "history": self.history,
            "provenance": self.soil["provenance"],
        }
        if include_tiles:
            out["tiles"] = [t.to_dict() for t in self.tiles]
        return out


# Built-in reproducible agent strategies
def _step_do_nothing(game: ForestGame) -> None:
    game.step_year()


def _step_naive(game: ForestGame) -> None:
    while game.psa_pool >= ACTION_COSTS["replicate"]:
        candidates = [t for t in game.tiles if t.stage in ("clearing", "sapling")]
        if not candidates:
            break
        pick = game.rng.choice(candidates)
        game.apply_action({"action": "replicate", "x": pick.x, "y": pick.y})
    game.step_year()


def _step_psa_balanced(game: ForestGame) -> None:
    """Costa Rica PSA model: 3.5-5% levy, quarantine zombies, open commons corridors, protect old growth, replicate."""
    if game.turn == 0:
        game.apply_action({"action": "set_levy", "rate": 4.5})
    # 1. Quarantine active unquarantined zombies first (stops bleed + earns levy bounty)
    for t in [x for x in game.tiles if x.stage == "logged" and not x.quarantined]:
        if game.psa_pool >= ACTION_COSTS["quarantine"]:
            game.apply_action({"action": "quarantine", "x": t.x, "y": t.y})
    # 2. Build Open Data Commons corridors until ~25% of map is protected commons (SINAC benchmark)
    if game.commons_pct() < 25.0 and game.psa_pool >= ACTION_COSTS["open_commons"]:
        commons_tiles = [x for x in game.tiles if x.commons]
        candidates = [
            x for x in game.tiles
            if not x.commons and x.stage != "logged"
            and any(nb in commons_tiles for nb in game.neighbors(x.x, x.y, radius=1, orthogonal=True))
        ]
        if not candidates:
            candidates = [x for x in game.tiles if not x.commons and x.stage in ("sapling", "canopy")]
        if candidates:
            pick = max(candidates, key=lambda c: (STAGE_INDEX[c.stage], c.open_access))
            game.apply_action({"action": "open_commons", "x": pick.x, "y": pick.y})
    # 3. Protect mature canopy under Law 7575 if adjacent to active threats
    if game.psa_pool >= ACTION_COSTS["protect"]:
        unprot_canopy = [
            x for x in game.tiles
            if x.is_forest() and not x.protected
            and any(nb.stage == "logged" for nb in game.neighbors(x.x, x.y, radius=1, orthogonal=False))
        ]
        if unprot_canopy:
            pick = unprot_canopy[0]
            game.apply_action({"action": "protect", "x": pick.x, "y": pick.y})
    # 4. Spend remaining PSA credits replicating saplings -> canopy, then clearings -> saplings
    while game.psa_pool >= ACTION_COSTS["replicate"]:
        saplings = [x for x in game.tiles if x.stage == "sapling"]
        clearings = [x for x in game.tiles if x.stage == "clearing"]
        logged_q = [x for x in game.tiles if x.stage == "logged"]
        pool = saplings or clearings or logged_q
        if not pool:
            break
        pick = max(pool, key=lambda c: (sum(1 for nb in game.neighbors(c.x, c.y, orthogonal=False) if nb.commons or nb.is_forest()), c.integrity))
        game.apply_action({"action": "replicate", "x": pick.x, "y": pick.y})
    game.step_year()


def _step_commons_first(game: ForestGame) -> None:
    if game.turn == 0:
        game.apply_action({"action": "set_levy", "rate": 5.5})
    for t in [x for x in game.tiles if x.stage == "logged" and not x.quarantined][:2]:
        if game.psa_pool >= ACTION_COSTS["quarantine"]:
            game.apply_action({"action": "quarantine", "x": t.x, "y": t.y})
    while game.commons_pct() < 35.0 and game.psa_pool >= ACTION_COSTS["open_commons"]:
        commons_tiles = [x for x in game.tiles if x.commons]
        candidates = [
            x for x in game.tiles
            if not x.commons and x.stage != "logged"
            and any(nb in commons_tiles for nb in game.neighbors(x.x, x.y, radius=1, orthogonal=True))
        ]
        if not candidates:
            candidates = [x for x in game.tiles if not x.commons and x.stage != "logged"]
        if not candidates:
            break
        pick = candidates[0]
        game.apply_action({"action": "open_commons", "x": pick.x, "y": pick.y})
    while game.psa_pool >= ACTION_COSTS["replicate"]:
        pool = [x for x in game.tiles if x.stage in ("sapling", "clearing")]
        if not pool:
            break
        game.apply_action({"action": "replicate", "x": pool[0].x, "y": pool[0].y})
    game.step_year()


STRATEGIES = {
    "do_nothing": _step_do_nothing,
    "naive": _step_naive,
    "psa_balanced": _step_psa_balanced,
    "commons_first": _step_commons_first,
}


def run_strategy(
    strategy: str = "psa_balanced",
    seed: int = 42,
    turns: int = 25,
    levy_rate: float = 3.5,
) -> ForestGame:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown strategy '{strategy}'. Valid: {sorted(STRATEGIES.keys())}")
    game = ForestGame(seed=seed, levy_rate=levy_rate)
    step_fn = STRATEGIES[strategy]
    for _ in range(int(turns)):
        step_fn(game)
    return game


def compare_strategies(seed: int = 42, turns: int = 25) -> dict[str, Any]:
    results: dict[str, Any] = {}
    for name in ("do_nothing", "naive", "psa_balanced", "commons_first"):
        g = run_strategy(strategy=name, seed=seed, turns=turns)
        first_target_turn = next((h["turn"] for h in g.history if h["cover_pct"] >= g.target_cover_pct), None)
        results[name] = {
            "final_cover_pct": g.cover_pct(),
            "final_weighted_trust_pct": g.weighted_trust_pct(),
            "final_protected_pct": g.protected_pct(),
            "final_commons_pct": g.commons_pct(),
            "target_reached_turn": first_target_turn,
            "totals": {
                "replications": g.total_replications,
                "quarantines": g.total_quarantines,
                "logging_events": g.total_logging_events,
                "natural_regrowth": g.total_natural_regrowth,
                "levy_collected": round(g.total_levy_collected, 2),
            },
            "curve": [
                {
                    "turn": h["turn"],
                    "year": h["year"],
                    "cover_pct": h["cover_pct"],
                    "weighted_trust_pct": h["weighted_trust_pct"],
                    "protected_pct": h["protected_pct"],
                    "decay_counterfactual_pct": h["decay_counterfactual_pct"],
                }
                for h in g.history
            ],
        }
    soil = load_soil()
    return {
        "game": "forest_of_trust",
        "seed": seed,
        "turns": turns,
        "initial_cover_pct": soil["initial_cover_pct"],
        "target_cover_pct": soil["target_cover_pct"],
        "provenance": soil["provenance"],
        "v2_decay_baselines": soil["v2_decay_baselines"],
        "strategies": results,
    }
