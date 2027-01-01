"""Check that every command's JSON mode prints a single clean JSON document."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import forensics


class JsonCliTests(unittest.TestCase):
    def run_json(self, *args, success=True):
        r = subprocess.run([sys.executable, *args, "--json"], cwd=ROOT, capture_output=True, text=True)
        if success:
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            self.assertNotEqual(r.returncode, 0)
        data = json.loads(r.stdout)
        self.assertEqual("error" in data, not success)
        return data

    def test_play_and_detectors(self):
        self.assertEqual(self.run_json("-m", "v2.play", "race", "--generations", "2")["game"], "race")
        self.assertIn("samples", self.run_json("-m", "v2.play", "bubble"))
        self.assertEqual(self.run_json("-m", "v2.play", "aging", "--saved")["source"]["kind"], "saved")
        self.assertIn("your_csv", self.run_json("-m", "v2.detectors", "--csv", "data/v2/palmer_penguins.csv")["samples"])

    def test_benchmarks(self):
        self.assertIn("headline", self.run_json("-m", "v2.arms_race", "--generations", "2", "--pop-size", "16"))
        if (ROOT / "data/v2/flora_filtered.csv").exists():
            self.assertIn("zombie_citations", self.run_json("-m", "v2.senescence"))
            with tempfile.TemporaryDirectory() as tmp:
                d = self.run_json("-m", "v2.reproduce", "--generations", "2", "--pop-size", "16", "--out-dir", tmp)
                self.assertIn("senescence", d)
        else:
            self.skipTest("Public data not downloaded")

    def test_leaderboard(self):
        for mode in ("detector", "forger"):
            d = self.run_json("-m", "v2.score_submission", "--mode", mode, "--module", "leaderboard.starter")
            self.assertEqual(d["mode"], mode)

    def test_check_and_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Exercise the wrapper's JSON printing without depending on network or a large PDF.
            with mock.patch.object(forensics, "resolve", return_value={"doi": None, "text": "The result was t(28) = 2.20, p = .036."}):
                stdout = io.StringIO()
                with mock.patch.object(sys, "argv", ["forensics.py", "10.1234/test", "--offline", "--json", "--out", tmp]), contextlib.redirect_stdout(stdout):
                    forensics.cli()
            d = json.loads(stdout.getvalue())
            self.assertIn("status", d["retraction"])
            r = subprocess.run([str(ROOT / "check"), "not-a-paper", "--offline", "--json", "--out", tmp], cwd=tmp, capture_output=True, text=True)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("error", json.loads(r.stdout))
        self.run_json("forensics.py", "not-a-paper", "--offline", success=False)
        self.run_json("-m", "v2.play", "bubble", "--csv", "missing.csv", success=False)

    def test_downloads_when_present(self):
        if (ROOT / "data/v2/flora_filtered.csv").exists() and (ROOT / "data/retraction_watch.csv").exists():
            self.assertEqual(len(self.run_json("scripts/download_v2_data.py")["files"]), 2)
        else:
            self.skipTest("Public data not downloaded")
