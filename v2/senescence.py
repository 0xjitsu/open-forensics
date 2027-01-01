"""Scientific Senescence & Aging Clock (open-forensics v2).

Models how scientific claims age using 100% real public datasets:
  1. Decline effect & replication survival: FORRT FLORA (2,853 replication/reproduction
     attempts) and Center for Open Science RPP (100 psychology replications).
  2. Zombie citations half-life: Crossref Retraction Watch database (75,141 notices)
     matched against OpenAlex year-by-year citation counts (142 retracted works, 2015-2020).
  3. Time-to-retraction survival curves across ~69,000 Retraction Watch retractions,
     stratified by retraction reason (Data/Image, Plagiarism, Paper Mill / Peer Review).
  4. Per-paper Aging Clock (Biological Age vs Chronological Age, plus Age Acceleration).

Flags to check, not accusations.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy import optimize, stats

CURRENT_YEAR = 2027


def _parse_effect_num(s: Any) -> Optional[float]:
    if s is None or (isinstance(s, float) and math.isnan(s)):
        return None
    txt = str(s).strip()
    if not txt:
        return None
    # RPP stores strings like "__p^2 = 0.354", "r = .42", "d = 0.65"
    m = re.search(r"=\s*([-+]?\d*\.?\d+)", txt)
    if m:
        try:
            return abs(float(m.group(1)))
        except ValueError:
            return None
    try:
        return abs(float(txt))
    except ValueError:
        return None


# ---------------------------------------------------------------------------
# 1. Decline Effect & Replication Survival (FORRT FLORA + COS RPP)
# ---------------------------------------------------------------------------
def analyze_replication_senescence(data_dir: str = "data/v2") -> Dict[str, Any]:
    # --- FORRT FLORA (2,853 replication/reproduction pairs) ---
    fl = pd.read_csv(f"{data_dir}/flora_filtered.csv", low_memory=False)
    fl["year_o"] = pd.to_numeric(fl["year_o"], errors="coerce")
    fl["year_r"] = pd.to_numeric(fl["year_r"], errors="coerce")
    fl["age_at_rep"] = fl["year_r"] - fl["year_o"]
    fl_valid = fl[(fl["age_at_rep"] >= 0) & (fl["age_at_rep"] <= 60) & fl["outcome"].isin(["successful", "failed", "mixed"])].copy()

    bins = [(0, 2, "0-2 yr"), (3, 5, "3-5 yr"), (6, 10, "6-10 yr"), (11, 15, "11-15 yr"), (16, 25, "16-25 yr"), (26, 60, "26+ yr")]
    survival_by_age = []
    for lo, hi, label in bins:
        sub = fl_valid[(fl_valid["age_at_rep"] >= lo) & (fl_valid["age_at_rep"] <= hi)]
        n = len(sub)
        if n == 0:
            continue
        succ = int((sub["outcome"] == "successful").sum())
        fail = int((sub["outcome"] == "failed").sum())
        mix = int((sub["outcome"] == "mixed").sum())
        survival_by_age.append({
            "age_band": label,
            "n": n,
            "successful_pct": round(100.0 * succ / n, 1),
            "mixed_pct": round(100.0 * mix / n, 1),
            "failed_pct": round(100.0 * fail / n, 1),
        })

    # Replication survival by original publication decade
    era_bins = [(1950, 1989, "Pre-1990"), (1990, 1999, "1990s"), (2000, 2009, "2000s"), (2010, 2014, "2010-14"), (2015, 2025, "2015+")]
    by_era = []
    for lo, hi, label in era_bins:
        sub = fl_valid[(fl_valid["year_o"] >= lo) & (fl_valid["year_o"] <= hi)]
        n = len(sub)
        if n < 10:
            continue
        by_era.append({
            "era": label,
            "n": n,
            "successful_pct": round(100.0 * float((sub["outcome"] == "successful").mean()), 1),
            "failed_pct": round(100.0 * float((sub["outcome"] == "failed").mean()), 1),
        })

    # --- COS RPP (100 psychology replications with original vs replication effect sizes) ---
    rpp = pd.read_csv(f"{data_dir}/RPPdataConverted.tsv", sep="\t", encoding="latin1", on_bad_lines="skip")
    pairs = []
    for _, row in rpp.iterrows():
        eo = _parse_effect_num(row.get("Effect.size.O"))
        er = _parse_effect_num(row.get("Effect.Size.R"))
        rep_flag = str(row.get("Replicate.R") or "").strip().lower()
        if eo is not None and er is not None and eo > 0 and eo <= 1.5 and er <= 1.5:
            pairs.append({
                "title": str(row.get("Study.Title.O") or "")[:90],
                "journal": str(row.get("Journal.O") or ""),
                "orig_es": round(eo, 4),
                "rep_es": round(er, 4),
                "ratio": round(er / eo, 4),
                "replicated": rep_flag == "yes",
            })

    orig_arr = np.array([p["orig_es"] for p in pairs])
    rep_arr = np.array([p["rep_es"] for p in pairs])
    shrinkage_pct = round(100.0 * (1.0 - float(np.mean(rep_arr) / np.mean(orig_arr))), 1) if len(pairs) else 0.0
    weaker_pct = round(100.0 * float(np.mean(rep_arr < orig_arr)), 1) if len(pairs) else 0.0
    rpp_rep_rate = round(100.0 * float(np.mean([p["replicated"] for p in pairs])), 1) if len(pairs) else 0.0

    return {
        "flora": {
            "source": "FORRT FLORA (forrtproject/FReD-data, output/flora_filtered.csv)",
            "total_records": int(len(fl)),
            "valid_outcome_pairs": int(len(fl_valid)),
            "overall_successful_pct": round(100.0 * float((fl_valid["outcome"] == "successful").mean()), 1),
            "overall_failed_pct": round(100.0 * float((fl_valid["outcome"] == "failed").mean()), 1),
            "overall_mixed_pct": round(100.0 * float((fl_valid["outcome"] == "mixed").mean()), 1),
            "survival_by_age": survival_by_age,
            "survival_by_era": by_era,
        },
        "rpp": {
            "source": "Open Science Collaboration (2015) Science; CenterForOpenScience/rpp",
            "n_effect_pairs": len(pairs),
            "mean_original_effect": round(float(np.mean(orig_arr)), 4) if len(pairs) else 0.0,
            "mean_replication_effect": round(float(np.mean(rep_arr)), 4) if len(pairs) else 0.0,
            "mean_shrinkage_pct": shrinkage_pct,
            "weaker_in_replication_pct": weaker_pct,
            "replicated_yes_pct": rpp_rep_rate,
            "sample_pairs": pairs[:12],
        },
    }


# ---------------------------------------------------------------------------
# 2. Zombie Citations Half-Life & Retraction Survival Curves
# ---------------------------------------------------------------------------
def analyze_zombie_citations(
    data_dir: str = "data/v2",
    rw_csv: str = "/workspace/open-forensics/data/retraction_watch.csv",
) -> Dict[str, Any]:
    # --- Part A: Empirical Zombie Citations from OpenAlex ---
    oa = json.load(open(f"{data_dir}/openalex_zombie_citations.json"))
    records = oa.get("records", [])

    # Align yearly citations to t = year - ret_year for t in [-4, +6]
    offsets = list(range(-4, 7))
    by_offset = {t: [] for t in offsets}
    total_pre = 0
    total_post = 0
    papers_still_cited_post = 0
    eligible_papers = 0

    for rec in records:
        ret_y = rec.get("ret_year")
        if not ret_y:
            continue
        cby = {int(c["year"]): int(c["cited_by_count"]) for c in rec.get("counts_by_year", []) if "year" in c}
        tot = sum(cby.values())
        if tot < 3:
            continue
        eligible_papers += 1
        pre_c = sum(v for y, v in cby.items() if y <= ret_y)
        post_c = sum(v for y, v in cby.items() if y > ret_y)
        total_pre += pre_c
        total_post += post_c
        if post_c > 0:
            papers_still_cited_post += 1
        for t in offsets:
            yr = ret_y + t
            if yr <= 2026:  # complete citation year
                by_offset[t].append(cby.get(yr, 0))

    curve = []
    for t in offsets:
        vals = by_offset[t]
        curve.append({
            "years_from_retraction": t,
            "mean_citations": round(float(np.mean(vals)), 3) if vals else 0.0,
            "median_citations": round(float(np.median(vals)), 3) if vals else 0.0,
            "n_papers": len(vals),
        })

    # Fit exponential decay C(t) = c0 * 2^(-t / half_life) on t in [0, 6]
    t_post = np.array([c["years_from_retraction"] for c in curve if c["years_from_retraction"] >= 0], dtype=float)
    y_post = np.array([c["mean_citations"] for c in curve if c["years_from_retraction"] >= 0], dtype=float)
    half_life_years = None
    fit_r2 = 0.0
    if len(t_post) >= 4 and y_post[0] > 0:
        try:
            popt, _ = optimize.curve_fit(lambda t, c0, hl: c0 * (2.0 ** (-t / hl)), t_post, y_post, p0=[y_post[0], 3.0], bounds=([0.0, 0.2], [1000.0, 50.0]))
            c0_fit, hl_fit = float(popt[0]), float(popt[1])
            pred = c0_fit * (2.0 ** (-t_post / hl_fit))
            ss_res = float(np.sum((y_post - pred) ** 2))
            ss_tot = float(np.sum((y_post - np.mean(y_post)) ** 2)) + 1e-12
            half_life_years = round(hl_fit, 2)
            fit_r2 = round(max(0.0, 1.0 - ss_res / ss_tot), 3)
            for c in curve:
                if c["years_from_retraction"] >= 0:
                    c["fitted_decay"] = round(c0_fit * (2.0 ** (-c["years_from_retraction"] / hl_fit)), 3)
        except Exception:
            pass

    post_share_pct = round(100.0 * total_post / max(1, total_pre + total_post), 1)
    still_cited_pct = round(100.0 * papers_still_cited_post / max(1, eligible_papers), 1)

    # --- Part B: Time-to-Retraction Survival Curves from Retraction Watch CSV ---
    # Falls back to local data/retraction_watch.csv if present
    if not os.path.exists(rw_csv):
        alt = os.path.join(os.path.dirname(data_dir), "retraction_watch.csv")
        if os.path.exists(alt):
            rw_csv = alt

    survival_curves: Dict[str, Any] = {}
    rw_total_analyzed = 0
    if os.path.exists(rw_csv):
        lags_by_group: Dict[str, List[float]] = {"All retractions": [], "Data / Image issues": [], "Plagiarism / Duplication": [], "Paper Mill / Fake Peer Review": []}
        with open(rw_csv, encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                if row.get("RetractionNature") != "Retraction":
                    continue
                mo = re.search(r"(\d{4})", row.get("OriginalPaperDate") or "")
                mr = re.search(r"(\d{4})", row.get("RetractionDate") or "")
                if not mo or not mr:
                    continue
                lag = int(mr.group(1)) - int(mo.group(1))
                if lag < 0 or lag > 40:
                    continue
                lags_by_group["All retractions"].append(float(lag))
                reason = (row.get("Reason") or "").lower()
                if any(k in reason for k in ["data", "image", "falsification", "fabrication", "manipulation"]):
                    lags_by_group["Data / Image issues"].append(float(lag))
                if "plagiarism" in reason or "duplication of article" in reason:
                    lags_by_group["Plagiarism / Duplication"].append(float(lag))
                if "paper mill" in reason or "fake peer review" in reason or "compromised peer review" in reason:
                    lags_by_group["Paper Mill / Fake Peer Review"].append(float(lag))

        rw_total_analyzed = len(lags_by_group["All retractions"])
        horizons = [0, 1, 2, 3, 5, 8, 10, 15, 20]
        for gname, lags in lags_by_group.items():
            if not lags:
                continue
            arr = np.asarray(lags, dtype=float)
            survival_curves[gname] = {
                "n": int(len(arr)),
                "median_years_to_retraction": round(float(np.median(arr)), 1),
                "mean_years_to_retraction": round(float(np.mean(arr)), 2),
                # Probability a flawed paper is STILL unretracted at year t
                "still_unretracted_pct": {str(t): round(100.0 * float(np.mean(arr > t)), 1) for t in horizons},
            }

    return {
        "source": "OpenAlex API (counts_by_year) + Crossref Retraction Watch CSV",
        "eligible_retracted_papers": eligible_papers,
        "total_pre_retraction_citations": total_pre,
        "total_post_retraction_citations": total_post,
        "post_retraction_citation_share_pct": post_share_pct,
        "papers_still_cited_after_retraction_pct": still_cited_pct,
        "zombie_half_life_years": half_life_years,
        "decay_fit_r2": fit_r2,
        "trajectory": curve,
        "retraction_survival": {
            "total_retractions_analyzed": rw_total_analyzed,
            "curves": survival_curves,
        },
    }


# ---------------------------------------------------------------------------
# 3. Per-Paper Aging Clock: Biological Age vs Chronological Age
# ---------------------------------------------------------------------------
def compute_paper_aging_clock(
    pub_year: int,
    replicated: Optional[bool],
    effect_retention: Optional[float],
    retracted: bool,
    post_retraction_cites: int = 0,
    forensic_score: float = 0.0,
) -> Dict[str, Any]:
    """Compute Biological Age vs Chronological Age (in years) for a scientific paper.

    - Chronological age: CURRENT_YEAR - pub_year.
    - Biological age starts at chronological age, then adds/subtracts senescence stress:
        * Replication failure: +12 yr; clean replication with strong effect retention (>=0.75): -4 yr.
        * Effect-size shrinkage: up to +10 yr proportional to (1 - effect_retention).
        * Forensic anomaly score (from v2 detector ensemble): up to +14 yr.
        * Official retraction: +25 yr (+ log-scaled zombie citation drag).
    - Age Acceleration = Biological Age - Chronological Age (+ = prematurely senescent, - = youthful).
    """
    chron = max(0.5, float(CURRENT_YEAR - pub_year))
    bio = chron
    if retracted:
        bio += 25.0 + 3.0 * math.log1p(max(0, post_retraction_cites))
    if replicated is False:
        bio += 12.0
    elif replicated is True:
        bio -= 4.0
    if effect_retention is not None:
        shrink = max(0.0, 1.0 - min(1.5, effect_retention))
        bio += 10.0 * shrink
    bio += 14.0 * max(0.0, min(1.0, forensic_score))
    bio = max(0.5, bio)
    accel = bio - chron
    stage = (
        "Senescent / Zombie" if retracted
        else ("Accelerated Aging (Fragile)" if accel >= 8.0 else ("Normal Aging" if accel > -1.0 else "Youthful / Replicated"))
    )
    return {
        "chronological_age": round(chron, 1),
        "biological_age": round(bio, 1),
        "age_acceleration": round(accel, 1),
        "stage": stage,
    }


def build_landmark_aging_clock(data_dir: str = "data/v2") -> List[Dict[str, Any]]:
    """Evaluate the Aging Clock on 10 real public papers from our datasets (retracted, failed-rep, replicated)."""
    oa = json.load(open(f"{data_dir}/openalex_zombie_citations.json"))
    retracted_recs = sorted(oa.get("records", []), key=lambda r: r.get("cited_by_count", 0), reverse=True)

    fl = pd.read_csv(f"{data_dir}/flora_filtered.csv", low_memory=False)
    fl["year_o"] = pd.to_numeric(fl["year_o"], errors="coerce")

    clock_rows: List[Dict[str, Any]] = []

    # 1. Top 3 most-cited retracted papers in our OpenAlex sample (real zombie-citation cases)
    for rec in retracted_recs[:3]:
        ret_y = rec["ret_year"]
        post_c = sum(int(c["cited_by_count"]) for c in rec.get("counts_by_year", []) if int(c["year"]) > ret_y)
        clk = compute_paper_aging_clock(
            pub_year=int(rec["pub_year"]),
            replicated=None,
            effect_retention=None,
            retracted=True,
            post_retraction_cites=post_c,
            forensic_score=0.55,
        )
        clock_rows.append({
            "label": (rec["title"] or rec["doi"])[:65],
            "doi": rec["doi"],
            "pub_year": int(rec["pub_year"]),
            "category": f"Retracted ({ret_y}; {post_c} post-retraction cites)",
            **clk,
        })

    # 2. 1 known retracted paper from v1 (CRAVE Frontiers in Psychology, 2023, retracted 2026)
    clk_crave = compute_paper_aging_clock(pub_year=2023, replicated=False, effect_retention=0.0, retracted=True, post_retraction_cites=2, forensic_score=0.25)
    clock_rows.append({
        "label": "CRAVE & ARGE Brazilian translation (Frontiers Psych)",
        "doi": "10.3389/fpsyg.2023.1106571",
        "pub_year": 2023,
        "category": "Retracted (2026; duplicated data rows)",
        **clk_crave,
    })

    # 3. 3 real failed replications from FORRT FLORA
    failed_fl = fl[(fl["outcome"] == "failed") & fl["doi_o"].notna() & (fl["year_o"] >= 2005) & (fl["year_o"] <= 2018)].drop_duplicates("doi_o").head(3)
    for _, row in failed_fl.iterrows():
        clk = compute_paper_aging_clock(pub_year=int(row["year_o"]), replicated=False, effect_retention=0.25, retracted=False, forensic_score=0.30)
        clock_rows.append({
            "label": str(row["title_o"])[:65],
            "doi": str(row["doi_o"]),
            "pub_year": int(row["year_o"]),
            "category": "Failed replication (FORRT FLORA)",
            **clk,
        })

    # 4. 3 real successful replications from FORRT FLORA
    succ_fl = fl[(fl["outcome"] == "successful") & fl["doi_o"].notna() & (fl["year_o"] >= 2000) & (fl["year_o"] <= 2018)].drop_duplicates("doi_o").head(3)
    for _, row in succ_fl.iterrows():
        clk = compute_paper_aging_clock(pub_year=int(row["year_o"]), replicated=True, effect_retention=0.90, retracted=False, forensic_score=0.05)
        clock_rows.append({
            "label": str(row["title_o"])[:65],
            "doi": str(row["doi_o"]),
            "pub_year": int(row["year_o"]),
            "category": "Replicated (FORRT FLORA)",
            **clk,
        })

    return clock_rows


def run_senescence_analysis(data_dir: str = "data/v2") -> Dict[str, Any]:
    rep = analyze_replication_senescence(data_dir=data_dir)
    zomb = analyze_zombie_citations(data_dir=data_dir)
    clock = build_landmark_aging_clock(data_dir=data_dir)
    return {
        "replication_senescence": rep,
        "zombie_citations": zomb,
        "aging_clock_examples": clock,
    }


def main() -> None:
    import argparse
    import json_output

    ap = argparse.ArgumentParser(description="Analyze how scientific papers age.")
    ap.add_argument("--data-dir", default="data/v2")
    ap.add_argument("--json", action="store_true", help="Print the full result as JSON.")
    args = ap.parse_args()

    def render(res):
        print("=== FLORA ===", res["replication_senescence"]["flora"]["overall_successful_pct"], "% success,", res["replication_senescence"]["flora"]["overall_failed_pct"], "% failed")
        print("=== RPP ===", res["replication_senescence"]["rpp"]["mean_shrinkage_pct"], "% effect shrinkage,", res["replication_senescence"]["rpp"]["weaker_in_replication_pct"], "% weaker")
        z = res["zombie_citations"]
        print("=== ZOMBIE ===", z["eligible_retracted_papers"], "papers, post-retraction share:", z["post_retraction_citation_share_pct"], "%, half-life:", z["zombie_half_life_years"], "yr, R2:", z["decay_fit_r2"])
        print("=== RW SURVIVAL ===", {k: (v["n"], v["median_years_to_retraction"]) for k, v in z["retraction_survival"]["curves"].items()})
        print("=== CLOCK ===")
        for r in res["aging_clock_examples"][:6]:
            print(f"  {r['label'][:42]:42s} chron={r['chronological_age']:4.1f} bio={r['biological_age']:4.1f} accel={r['age_acceleration']:+5.1f} [{r['stage']}]")

    json_output.run(args.json, lambda: run_senescence_analysis(data_dir=args.data_dir), render)


if __name__ == "__main__":
    main()
