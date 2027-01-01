"""Unit and CLI tests for Forest of Trust."""
from __future__ import annotations

import json
import subprocess
import sys
import unittest

from forest.engine import ForestGame, compare_strategies, run_strategy
from forest.soil import load_soil


class TestForestOfTrust(unittest.TestCase):
    def test_soil_real_provenance(self) -> None:
        soil = load_soil()
        self.assertEqual(soil["grid_size"], 8)
        self.assertEqual(len(soil["tiles"]), 64)
        self.assertGreaterEqual(soil["provenance"]["FORRT-FLORA"], 40)
        self.assertGreaterEqual(soil["provenance"]["COS-RPP"], 5)
        self.assertGreaterEqual(soil["provenance"]["OpenAlex-Retracted"], 5)
        self.assertGreaterEqual(soil["provenance"]["RetractionWatch-PaperMill"], 5)
        # Every tile has a real DOI and title
        for t in soil["tiles"]:
            self.assertTrue(t["doi"])
            self.assertTrue(t["title"])

    def test_determinism_with_seed(self) -> None:
        g1 = run_strategy("psa_balanced", seed=42, turns=20)
        g2 = run_strategy("psa_balanced", seed=42, turns=20)
        self.assertEqual(g1.state_summary(include_tiles=True), g2.state_summary(include_tiles=True))

    def test_psa_beats_decay_and_reaches_costa_rica_target(self) -> None:
        comp = compare_strategies(seed=42, turns=25)
        decay_final = comp["strategies"]["do_nothing"]["final_cover_pct"]
        psa_final = comp["strategies"]["psa_balanced"]["final_cover_pct"]
        self.assertLess(decay_final, comp["initial_cover_pct"])
        self.assertGreaterEqual(psa_final, 59.0)
        self.assertGreater(psa_final - decay_final, 35.0)

    def test_old_growth_protection_and_commons(self) -> None:
        game = ForestGame(seed=7)
        canopy = next(t for t in game.tiles if t.stage == "canopy" and not t.protected)
        res = game.apply_action({"action": "protect", "x": canopy.x, "y": canopy.y})
        self.assertTrue(res["ok"])
        self.assertTrue(canopy.protected)
        self.assertEqual(canopy.stage, "old_growth")

        game.step_year()
        clearing = next(t for t in game.tiles if t.stage == "clearing")
        res2 = game.apply_action({"action": "open_commons", "x": clearing.x, "y": clearing.y})
        self.assertTrue(res2["ok"])
        self.assertTrue(clearing.commons)
        self.assertTrue(clearing.open_access)

    def test_quarantine_collects_levy_bounty(self) -> None:
        game = ForestGame(seed=11, levy_rate=5.0)
        logged = next(t for t in game.tiles if t.stage == "logged")
        before = game.psa_pool
        res = game.apply_action({"action": "quarantine", "x": logged.x, "y": logged.y})
        self.assertTrue(res["ok"])
        self.assertTrue(logged.quarantined)
        self.assertGreater(game.total_levy_collected, 0.0)
        self.assertGreater(game.psa_pool, before - 2.0)  # levy bounty offsets quarantine cost

    def test_cli_play_json_single_document(self) -> None:
        proc = subprocess.run(
            [sys.executable, "-m", "forest", "play", "--json", "--seed", "42", "--turns", "15"],
            capture_output=True,
            text=True,
            check=True,
        )
        data = json.loads(proc.stdout)
        self.assertEqual(data["game"], "forest_of_trust")
        self.assertEqual(data["seed"], 42)
        self.assertEqual(data["turn"], 15)
        self.assertEqual(len(data["tiles"]), 64)

    def test_cli_interactive_agent_loop(self) -> None:
        cmds = "\n".join([
            json.dumps({"action": "set_levy", "rate": 4.5}),
            json.dumps({"action": "step"}),
            json.dumps({"action": "quit"}),
        ]) + "\n"
        proc = subprocess.run(
            [sys.executable, "-m", "forest", "play", "--interactive", "--json", "--seed", "42"],
            input=cmds,
            capture_output=True,
            text=True,
            check=True,
        )
        lines = [json.loads(line) for line in proc.stdout.strip().splitlines()]
        self.assertEqual(lines[0]["event"], "ready")
        self.assertTrue(lines[1]["ok"])
        self.assertEqual(lines[2]["current"]["turn"], 1)


if __name__ == "__main__":
    unittest.main()
