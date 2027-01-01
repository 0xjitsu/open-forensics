#!/usr/bin/env python3
"""One-command reproducible runner for open-forensics v2.

Usage:
  python3 -m v2.reproduce --seed 42 --generations 20
"""
from __future__ import annotations

import argparse
import datetime
import json
import os

from v2.arms_race import run_coevolution
from v2.senescence import run_senescence_analysis


def write_summary_md(res: dict, out_path: str) -> None:
    ar = res["arms_race"]
    hl = ar["headline"]
    sen = res["senescence"]
    fl = sen["replication_senescence"]["flora"]
    rpp = sen["replication_senescence"]["rpp"]
    z = sen["zombie_citations"]

    lines = [
        "# open-forensics v2 — Reproducible Benchmark Summary",
        "",
        "> **Flags to check, not accusations.** All statistical and forensic scores are screening signals, not proof of misconduct.",
        "",
        f"- Generated: {res['generated_at']}",
        f"- Seed: {res['seed']} | Generations: {ar['generations']} | Population: {ar['pop_size']}",
        "",
        "## 1. Red Queen Arms Race (Virus vs Antivirus)",
        "",
        f"- Gen 1 Ensemble ROC-AUC: **{hl['gen1_ensemble_auc']:.4f}** (forger evasion: {hl['gen1_evasion']:.3f})",
        f"- Final Gen ({ar['generations']}) Ensemble ROC-AUC: **{hl['final_ensemble_auc']:.4f}** (forger evasion: {hl['final_evasion']:.3f})",
        f"- Mean Ensemble ROC-AUC across all generations: **{hl['mean_ensemble_auc']:.4f}**",
        f"- Sonoluminescence Forensics standalone mean ROC-AUC: **{hl['mean_sono_standalone_auc']:.4f}**",
        f"- Sonoluminescence marginal contribution (mean delta AUC over 6-detector ensemble): **{hl['mean_sono_delta_auc']:+.4f}** (final gen delta AUC: **{hl['final_sono_delta_auc']:+.4f}**)",
        f"- Dominant surviving forger species: {hl['final_dominant_species']}",
        f"- Real Public Ground-Truth Calibration ROC-AUC ({ar['ground_truth']['n_cases']} cases): **{hl['ground_truth_auc']:.4f}**",
        "",
        "## 2. Scientific Senescence & Aging Clock",
        "",
        f"- **FORRT FLORA** ({fl['valid_outcome_pairs']:,} real replication pairs): **{fl['overall_successful_pct']}%** successful, **{fl['overall_failed_pct']}%** failed, **{fl['overall_mixed_pct']}%** mixed.",
        f"- **COS RPP** ({rpp['n_effect_pairs']} effect-size pairs): mean effect shrinkage **{rpp['mean_shrinkage_pct']}%**; **{rpp['weaker_in_replication_pct']}%** weaker in replication.",
        f"- **Zombie Citations** ({z['eligible_retracted_papers']} real retracted papers in OpenAlex): **{z['post_retraction_citation_share_pct']}%** of all citations occurred after retraction; **{z['papers_still_cited_after_retraction_pct']}%** were still cited post-retraction; fitted half-life **{z['zombie_half_life_years']} years** (R^2 = {z['decay_fit_r2']}).",
        f"- **Retraction Survival** ({z['retraction_survival']['total_retractions_analyzed']:,} Retraction Watch retractions): median time to retraction = {z['retraction_survival']['curves'].get('All retractions', {}).get('median_years_to_retraction', 'n/a')} yr overall; Data/Image issues = {z['retraction_survival']['curves'].get('Data / Image issues', {}).get('median_years_to_retraction', 'n/a')} yr.",
        "",
        "Full machine-readable output: results/v2_results.json.",
    ]
    with open(out_path, "w") as f:
        f.write("\n".join(lines) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser(description="Reproduce all open-forensics v2 benchmarks deterministically.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--generations", type=int, default=20)
    ap.add_argument("--pop-size", type=int, default=48)
    ap.add_argument("--data-dir", default="data/v2")
    ap.add_argument("--out-dir", default="results")
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = ap.parse_args()
    import json_output
    json_output.run(args.json, lambda: reproduce(args), lambda _: None)


def reproduce(args: argparse.Namespace) -> dict:

    os.makedirs(args.out_dir, exist_ok=True)
    arms_race = run_coevolution(generations=args.generations, pop_size=args.pop_size, seed=args.seed, data_dir=args.data_dir)
    senescence = run_senescence_analysis(data_dir=args.data_dir)

    out = {
        "version": "2.0.0",
        "seed": args.seed,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "arms_race": arms_race,
        "senescence": senescence,
    }
    json_path = os.path.join(args.out_dir, "v2_results.json")
    with open(json_path, "w") as f:
        json.dump(out, f, indent=2)
    md_path = os.path.join(args.out_dir, "SUMMARY.md")
    write_summary_md(out, md_path)
    print(f"Wrote {json_path} and {md_path}")
    return out


if __name__ == "__main__":
    main()
