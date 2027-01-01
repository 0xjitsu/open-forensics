"""CLI entry point for Forest of Trust: python3 -m forest play --json"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from .engine import ForestGame, STRATEGIES, compare_strategies, run_strategy
from .soil import load_soil

STAGE_GLYPH = {
    "logged": "X",
    "clearing": ".",
    "sapling": "s",
    "canopy": "T",
    "old_growth": "O",
}


def render_ascii(game: ForestGame) -> str:
    lines = [
        f"Forest of Trust — Year {game.year} (Turn {game.turn}) | Cover: {game.cover_pct():.1f}% (target {game.target_cover_pct:.0f}%)",
        f"PSA Pool: {game.psa_pool:.1f} | Levy: {game.levy_rate:.1f}% | Protected/Commons: {game.protected_pct():.1f}% | Decay baseline: {game.decay_counterfactual_pct():.1f}%",
        "Legend: O=Old Growth  T=Canopy  s=Sapling  .=Clearing  X=Logged/Zombie  *=Protected/Commons",
        "",
    ]
    for y in range(game.grid_size):
        row = []
        for x in range(game.grid_size):
            t = game.tile_at(x, y)
            g = STAGE_GLYPH[t.stage]
            mark = "*" if (t.protected or t.commons) else " "
            row.append(f"{g}{mark}")
        lines.append(f"  {y} | " + " ".join(row))
    lines.append("      " + " ".join(f"{x} " for x in range(game.grid_size)))
    return "\n".join(lines)


def emit_json(payload: Any) -> None:
    sys.stdout.write(json.dumps(payload, allow_nan=False, indent=2) + "\n")
    sys.stdout.flush()


def run_interactive(game: ForestGame, json_mode: bool) -> int:
    """Turn-by-turn JSON-lines loop for headless agents or scripts."""
    if json_mode:
        sys.stdout.write(json.dumps({"event": "ready", "state": game.state_summary(include_tiles=True)}) + "\n")
        sys.stdout.flush()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            cmd = json.loads(line)
            if cmd.get("action") == "quit":
                break
            if cmd.get("action") == "state":
                res = {"ok": True, "state": game.state_summary(include_tiles=True)}
            else:
                res = game.apply_action(cmd)
                res["current"] = game.snapshot()
            sys.stdout.write(json.dumps(res, allow_nan=False) + "\n")
            sys.stdout.flush()
        except Exception as exc:
            sys.stdout.write(json.dumps({"ok": False, "error": str(exc), "type": type(exc).__name__}) + "\n")
            sys.stdout.flush()
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python3 -m forest",
        description="Forest of Trust — playable regrowth simulation reversing open-forensics.",
    )
    sub = p.add_subparsers(dest="command", required=True)

    p_play = sub.add_parser("play", help="Play a seeded Forest of Trust run (or interactive JSON-lines for agents).")
    p_play.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed (default: 42)")
    p_play.add_argument("--turns", type=int, default=25, help="Number of years to simulate (default: 25)")
    p_play.add_argument("--strategy", choices=sorted(STRATEGIES.keys()), default="psa_balanced", help="Strategy to run")
    p_play.add_argument("--levy", type=float, default=3.5, help="Initial PSA damage levy %% (default: 3.5)")
    p_play.add_argument("--interactive", action="store_true", help="Read JSON actions line-by-line from stdin")
    p_play.add_argument("--json", action="store_true", help="Output a single machine-readable JSON document")

    p_sim = sub.add_parser("simulate", help="Compare all 4 strategies (decay counterfactual vs PSA regrowth).")
    p_sim.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    p_sim.add_argument("--turns", type=int, default=25, help="Number of years to simulate")
    p_sim.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    p_status = sub.add_parser("status", help="Show real-data soil provenance and Costa Rica primary benchmarks.")
    p_status.add_argument("--json", action="store_true", help="Output machine-readable JSON")

    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "status":
            soil = load_soil()
            payload = {
                "game": "forest_of_trust",
                "grid_size": soil["grid_size"],
                "tile_count": soil["tile_count"],
                "initial_cover_pct": soil["initial_cover_pct"],
                "target_cover_pct": soil["target_cover_pct"],
                "provenance": soil["provenance"],
                "v2_decay_baselines": soil["v2_decay_baselines"],
                "costa_rica_benchmarks": soil["costa_rica_benchmarks"],
            }
            if args.json:
                emit_json(payload)
            else:
                print(f"Forest of Trust Soil: {soil['tile_count']} real findings ({soil['provenance']})")
                print(f"Initial Cover: {soil['initial_cover_pct']}% -> Target: {soil['target_cover_pct']}%")
            return 0

        if args.command == "simulate":
            comp = compare_strategies(seed=args.seed, turns=args.turns)
            if args.json:
                emit_json(comp)
            else:
                print(f"Forest of Trust Strategy Benchmark (seed={args.seed}, turns={args.turns})")
                for name, s in comp["strategies"].items():
                    print(f"  {name:15s} | cover: {s['final_cover_pct']:5.1f}% | protected: {s['final_protected_pct']:5.1f}% | target turn: {s['target_reached_turn']}")
            return 0

        if args.command == "play":
            if args.interactive:
                game = ForestGame(seed=args.seed, levy_rate=args.levy)
                return run_interactive(game, json_mode=args.json)
            game = run_strategy(strategy=args.strategy, seed=args.seed, turns=args.turns, levy_rate=args.levy)
            if args.json:
                emit_json(game.state_summary(include_tiles=True))
            else:
                print(render_ascii(game))
            return 0

        return 1
    except Exception as exc:
        if getattr(args, "json", False):
            emit_json({"error": str(exc), "type": type(exc).__name__})
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
