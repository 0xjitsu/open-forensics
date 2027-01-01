"""Three short games: python3 -m v2.play race|bubble|aging [--json]."""
from __future__ import annotations

import argparse
import json
import os

import numpy as np
import pandas as pd

import json_output
from v2.arms_race import generate_clean_sample, generate_forged_sample, run_coevolution
from v2.detectors import detect_sonoluminescence
from v2.senescence import run_senescence_analysis

NOTE = "Flags to check, not accusations."
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def bar(value: float) -> str:
    return "#" * int(round(max(0.0, min(1.0, float(value))) * 20))


def race(args):
    res = run_coevolution(generations=args.generations, pop_size=16, seed=args.seed, data_dir=args.data_dir)
    return {
        "game": "race",
        "seed": args.seed,
        "generations": [
            {k: g[k] for k in ("generation", "ensemble_auc", "forger_evasion", "dominant_species")}
            for g in res["generation_logs"]
        ],
        "note": NOTE,
    }


def bubble(args):
    seed = args.seed
    if args.csv:
        df = pd.read_csv(args.csv)
        mat = df.apply(pd.to_numeric, errors="coerce").dropna(axis=1, how="all").to_numpy(dtype=float)
        mat = mat[np.all(np.isfinite(mat), axis=1)] if mat.size else mat
        if mat.ndim != 2 or mat.shape[0] < 12 or mat.shape[1] < 1:
            raise ValueError("The CSV needs a header and at least 12 complete rows of numeric data.")
        samples = {"your_csv": {"values": mat}}
    else:
        samples = {
            "clean_example": generate_clean_sample(np.random.default_rng(seed + 7), 0),
            "fragile_fake": generate_forged_sample("p_hacked_brittle", np.array([0.1, 0.15, 0.5, 0.5, 0.5]), np.random.default_rng(seed + 8)),
            "smooth_fake": generate_forged_sample("llm_style_smooth", np.array([0.1, 0.2, 0.5, 0.5, 0.5]), np.random.default_rng(seed + 9)),
        }
    out = {}
    for name, sample in samples.items():
        score, details = detect_sonoluminescence(sample, seed=seed)
        out[name] = {"score": round(float(score), 4), **details}
    return {"game": "bubble", "seed": seed, "samples": out, "note": NOTE}


def aging(args):
    data_dir = args.data_dir
    has_data = os.path.exists(os.path.join(data_dir, "flora_filtered.csv"))
    if args.saved or not has_data:
        path = os.path.join(HERE, "results", "v2_results.json")
        with open(path) as f:
            saved = json.load(f)
        res = saved["senescence"]
        source = {"kind": "saved", "path": "results/v2_results.json", "generated_at": saved["generated_at"]}
    else:
        res = run_senescence_analysis(data_dir=data_dir)
        source = {"kind": "computed", "data_dir": data_dir}
    fl = res["replication_senescence"]["flora"]
    z = res["zombie_citations"]
    return {
        "game": "aging",
        "source": source,
        "replication": {k: fl[k] for k in ("valid_outcome_pairs", "overall_successful_pct", "overall_failed_pct", "overall_mixed_pct", "survival_by_age")},
        "zombie_citations": {k: z[k] for k in ("eligible_retracted_papers", "post_retraction_citation_share_pct", "zombie_half_life_years", "trajectory")},
        "aging_clock_examples": res["aging_clock_examples"],
        "note": NOTE,
    }


def render(res):
    if res["game"] == "race":
        print("Catch the faker! Round | Detective score (0 to 1) | Most common faker")
        for g in res["generations"]:
            print(f"  {g['generation']:2d} | {g['ensemble_auc']:.2f} {bar(g['ensemble_auc']):20s} | {g['dominant_species']}")
        print("1.00 means detectives perfectly separate fake and ordinary practice data; 0.50 is guessing.")
    elif res["game"] == "bubble":
        print("Shake the bubble! A bigger number means the data flashed more.")
        for name, d in res["samples"].items():
            print(f"  {name:15s} {d['score']:.2f} {bar(d['score'])}")
    else:
        s = res["source"]
        print("Using the saved reference results." if s["kind"] == "saved" else "Using downloaded public data.")
        r = res["replication"]
        print(f"Repeated experiments: {r['overall_successful_pct']}% worked again ({r['valid_outcome_pairs']} comparisons).")
        z = res["zombie_citations"]
        print(f"Zombie citations: average citations per paper for {z['eligible_retracted_papers']} retracted papers")
        peak = max([p["mean_citations"] for p in z["trajectory"]] or [1]) or 1
        for p in z["trajectory"]:
            t = p["years_from_retraction"]
            unit = 'year' if abs(t) == 1 else 'years'
            label = 'retraction year' if t == 0 else (f'{-t} {unit} before' if t < 0 else f'{t} {unit} after')
            print(f"  {label:17s} {p['mean_citations']:.2f} {bar(p['mean_citations'] / peak)}")
        print(f"{z['post_retraction_citation_share_pct']}% of these citations came after the retraction year.")
    print(NOTE)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("game", choices=["race", "bubble", "aging"])
    ap.add_argument("--seed", type=int, default=42, help="Change this to try a different race.")
    ap.add_argument("--generations", type=int, default=5, help="Number of race rounds (default: 5).")
    ap.add_argument("--csv", help="Bubble game: analyze numeric columns in a CSV file with a header.")
    ap.add_argument("--saved", action="store_true", help="Aging game: use the saved reference results.")
    ap.add_argument("--data-dir", default="data/v2")
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = ap.parse_args()
    if args.generations < 1:
        ap.error("--generations must be at least 1")
    if args.csv and args.game != "bubble":
        ap.error("--csv is only used by the bubble game")
    json_output.run(args.json, lambda: {"race": race, "bubble": bubble, "aging": aging}[args.game](args), render)


if __name__ == "__main__":
    main()
