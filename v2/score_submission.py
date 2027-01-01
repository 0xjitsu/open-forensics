#!/usr/bin/env python3
"""Open leaderboard scorer: test a contributed forger or detector against the v2 benchmark."""
from __future__ import annotations

import argparse
import importlib
import numpy as np

from v2.arms_race import FORGER_SPECIES, _attach_schema_fields, generate_clean_sample, generate_forged_sample
from v2.detectors import DETECTOR_NAMES, MetaDetector, extract_feature_vector, roc_auc_score


def score_detector(mod_name: str, seed: int = 42, as_json: bool = False):
    mod = importlib.import_module(mod_name)
    fn = getattr(mod, "detect")
    rng = np.random.default_rng(seed)
    y_true, y_score = [], []
    for i in range(64):
        sp = FORGER_SPECIES[i % len(FORGER_SPECIES)]
        f_samp = _attach_schema_fields(generate_forged_sample(sp, rng.uniform(0.1, 0.7, size=5), rng))
        c_samp = _attach_schema_fields(generate_clean_sample(rng, i))
        y_true.extend([1, 0])
        scores = [float(fn(f_samp)), float(fn(c_samp))]
        if any(not np.isfinite(v) or v < 0 or v > 1 for v in scores):
            raise ValueError("detect(sample) must return a finite number between 0 and 1.")
        y_score.extend(scores)
    auc = roc_auc_score(np.array(y_true), np.array(y_score))
    if as_json:
        return {"mode": "detector", "module": mod_name, "seed": seed, "n_samples": 128,
                "roc_auc": float(auc)}
    print(f"Detector {mod_name} ROC-AUC (seed={seed}, n=128): {auc:.4f}")


def score_forger(mod_name: str, seed: int = 42, as_json: bool = False):
    mod = importlib.import_module(mod_name)
    fn = getattr(mod, "forge")
    rng = np.random.default_rng(seed)
    meta = MetaDetector(n_features=len(DETECTOR_NAMES))
    X_f, X_c = [], []
    for i in range(48):
        f_samp = _attach_schema_fields(fn(rng))
        c_samp = _attach_schema_fields(generate_clean_sample(rng, i))
        vf, _ = extract_feature_vector(f_samp, seed=seed + i)
        vc, _ = extract_feature_vector(c_samp, seed=seed + 1000 + i)
        X_f.append(vf)
        X_c.append(vc)
    X_f_arr, X_c_arr = np.asarray(X_f), np.asarray(X_c)
    probs_f = meta.predict_proba(X_f_arr)
    evasion = float(np.mean(1.0 - probs_f))
    auc = roc_auc_score(np.concatenate([np.ones(48), np.zeros(48)]), meta.predict_proba(np.vstack([X_f_arr, X_c_arr])))
    if as_json:
        return {"mode": "forger", "module": mod_name, "seed": seed, "n_samples": 96,
                "mean_evasion": evasion, "ensemble_roc_auc": float(auc)}
    print(f"Forger {mod_name} mean evasion: {evasion:.4f} | ensemble ROC-AUC against it: {auc:.4f}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["detector", "forger"], required=True)
    ap.add_argument("--module", required=True)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    a = ap.parse_args()
    fn = score_detector if a.mode == "detector" else score_forger
    import json_output
    json_output.run(a.json, lambda: fn(a.module, seed=a.seed, as_json=a.json), lambda _: None)


if __name__ == "__main__":
    main()
