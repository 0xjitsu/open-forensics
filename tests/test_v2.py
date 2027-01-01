"""Tests for open-forensics v2 (detectors, sonoluminescence, arms race, senescence)."""
import os
import sys
import unittest
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from v2.detectors import (
    detect_carlisle_variance,
    detect_duplicate_rows,
    detect_grim_grimmer,
    detect_sonoluminescence,
    detect_sprite_feasibility,
    roc_auc_score,
)
from v2.arms_race import run_coevolution
from v2.senescence import compute_paper_aging_clock


class DetectorTests(unittest.TestCase):
    def test_grim_catches_impossible_mean(self):
        bad = {"is_integer_scale": True, "summary_stats": [{"mean": 3.44, "sd": 1.12, "n": 20, "decimals": 2}]}
        good = {"is_integer_scale": True, "summary_stats": [{"mean": 3.45, "sd": 1.10, "n": 20, "decimals": 2}]}
        s_bad, _ = detect_grim_grimmer(bad)
        s_good, _ = detect_grim_grimmer(good)
        self.assertGreater(s_bad, s_good)

    def test_sprite_catches_bhatia_davis_violation(self):
        bad = {"scale_min": 1.0, "scale_max": 5.0, "summary_stats": [{"mean": 4.5, "sd": 2.5, "n": 30}]}
        s, d = detect_sprite_feasibility(bad)
        self.assertEqual(d["infeasible"], 1)
        self.assertGreater(s, 0.5)

    def test_carlisle_catches_too_similar_groups(self):
        tables = [[{"mean": 50.0, "sd": 10.0, "n": 30}, {"mean": 50.05, "sd": 10.0, "n": 30}, {"mean": 49.98, "sd": 10.0, "n": 30}] for _ in range(6)]
        s, d = detect_carlisle_variance({"baseline_tables": tables})
        self.assertGreater(d["stouffer_z"], 2.0)
        self.assertGreater(s, 0.3)

    def test_duplicate_rows_catches_cloning(self):
        rng = np.random.default_rng(7)
        base = rng.normal(0, 1, size=(20, 4))
        cloned = np.vstack([base, base[:15] + rng.normal(0, 0.002, size=(15, 4))])
        clean = rng.normal(0, 1, size=(35, 4))
        s_dup, _ = detect_duplicate_rows({"values": cloned})
        s_clean, _ = detect_duplicate_rows({"values": clean})
        self.assertGreater(s_dup, s_clean)

    def test_sonoluminescence_returns_wave_and_spectrum(self):
        rng = np.random.default_rng(11)
        clean = rng.normal(50, 10, size=(60, 3))
        s, d = detect_sonoluminescence({"values": clean, "groups": [clean[:30, 0], clean[30:, 0]]}, seed=42)
        self.assertEqual(len(d["wave_curve"]), 16)
        self.assertGreater(len(d["fft_spectrum"]), 0)
        self.assertGreaterEqual(s, 0.0)
        self.assertLessEqual(s, 1.0)

    def test_roc_auc_exact(self):
        self.assertAlmostEqual(roc_auc_score(np.array([1, 1, 0, 0]), np.array([0.9, 0.8, 0.2, 0.1])), 1.0)
        self.assertAlmostEqual(roc_auc_score(np.array([1, 1, 0, 0]), np.array([0.1, 0.2, 0.8, 0.9])), 0.0)


class SenescenceTests(unittest.TestCase):
    def test_aging_clock_orders_retracted_older_than_replicated(self):
        ret = compute_paper_aging_clock(2018, replicated=False, effect_retention=0.1, retracted=True, post_retraction_cites=10, forensic_score=0.6)
        rep = compute_paper_aging_clock(2018, replicated=True, effect_retention=0.95, retracted=False, forensic_score=0.05)
        self.assertGreater(ret["biological_age"], rep["biological_age"])
        self.assertGreater(ret["age_acceleration"], 0)
        self.assertLess(rep["age_acceleration"], 0)


class ReproducibilityTests(unittest.TestCase):
    def test_coevolution_deterministic(self):
        r1 = run_coevolution(generations=3, pop_size=16, seed=99)
        r2 = run_coevolution(generations=3, pop_size=16, seed=99)
        self.assertEqual(r1["headline"]["final_ensemble_auc"], r2["headline"]["final_ensemble_auc"])


if __name__ == "__main__":
    unittest.main()
