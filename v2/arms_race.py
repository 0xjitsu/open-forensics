"""Red Queen Co-Evolution Benchmark: Adversarial Forgers vs Forensic Detector Ensemble.

Evolves 8 parameterized fabrication strategies with a genetic algorithm against an
adaptive 7-detector ensemble (including Sonoluminescence Forensics). Calibrates on
real public ground-truth datasets (Data Colada #109, Carlisle Saitoh trials, Palmer Penguins).

Deterministic given --seed. Flags to check, not accusations.
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy import stats

from v2.detectors import (
    DETECTOR_NAMES,
    MetaDetector,
    detect_sonoluminescence,
    extract_feature_vector,
    roc_auc_score,
)

FORGER_SPECIES = [
    "random_uniform",
    "benford_breaking",
    "copy_paste_jitter",
    "digit_preference",
    "sd_too_small",
    "grim_violating",
    "p_hacked_brittle",
    "llm_style_smooth",
]


# ---------------------------------------------------------------------------
# Clean empirical generator (realistic multi-regime non-fabricated datasets)
# ---------------------------------------------------------------------------
def generate_clean_sample(rng: np.random.Generator, idx: int) -> Dict[str, Any]:
    regime = idx % 4
    n_g = int(rng.integers(18, 45))
    if regime == 0:
        # Clean continuous multi-group RCT / biological study (true moderate effect)
        eff = float(rng.uniform(0.0, 0.7))
        g0 = rng.normal(50.0, 10.0, size=(n_g, 4))
        g1 = rng.normal(50.0 + eff * 10.0, 10.0, size=(n_g, 4))
        # Add realistic mild skewness / heavy tails
        g0 += rng.exponential(1.2, size=g0.shape) - 1.2
        g1 += rng.exponential(1.2, size=g1.shape) - 1.2
        vals = np.vstack([g0, g1])
        t_val, p_val = stats.ttest_ind(g0[:, 0], g1[:, 0], equal_var=False)
        tables = [
            [
                {"mean": round(float(np.mean(g0[:, c])), 2), "sd": round(float(np.std(g0[:, c], ddof=1)), 2), "n": n_g},
                {"mean": round(float(np.mean(g1[:, c])), 2), "sd": round(float(np.std(g1[:, c], ddof=1)), 2), "n": n_g},
            ]
            for c in range(4)
        ]
        return {
            "values": np.round(vals, 2),
            "groups": [g0[:, 0], g1[:, 0]],
            "baseline_tables": tables,
            "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_g - 2), "reported_p": round(float(p_val), 4)}],
            "decimals": 2,
            "is_integer_scale": False,
            "label": 0,
            "source": "clean_continuous_rct",
        }
    elif regime == 1:
        # Clean Likert 1-7 integer survey (GRIM/GRIMMER & SPRITE valid)
        g0 = np.clip(np.round(rng.normal(3.8, 1.3, size=n_g)), 1, 7)
        g1 = np.clip(np.round(rng.normal(4.3, 1.3, size=n_g)), 1, 7)
        vals = np.column_stack([g0, g1, np.clip(np.round(rng.normal(4.0, 1.4, size=n_g)), 1, 7)])
        t_val, p_val = stats.ttest_ind(g0, g1, equal_var=False)
        return {
            "values": vals,
            "groups": [g0, g1],
            "summary_stats": [
                {"mean": round(float(np.mean(g0)), 2), "sd": round(float(np.std(g0, ddof=1)), 2), "n": n_g, "decimals": 2},
                {"mean": round(float(np.mean(g1)), 2), "sd": round(float(np.std(g1, ddof=1)), 2), "n": n_g, "decimals": 2},
            ],
            "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_g - 2), "reported_p": round(float(p_val), 4)}],
            "is_integer_scale": True,
            "scale_min": 1.0,
            "scale_max": 7.0,
            "decimals": 0,
            "label": 0,
            "source": "clean_likert_survey",
        }
    elif regime == 2:
        # Clean log-normal multi-scale economic/biological data (naturally Benford-conforming)
        vals = np.exp(rng.normal(3.5, 1.6, size=(n_g * 2, 3)))
        g0, g1 = vals[:n_g, 0], vals[n_g:, 0]
        return {
            "values": np.round(vals, 2),
            "groups": [g0, g1],
            "decimals": 2,
            "is_integer_scale": False,
            "label": 0,
            "source": "clean_lognormal_multiscale",
        }
    else:
        # Clean multi-arm clinical baseline table (3 arms, 6 variables)
        tables = []
        all_g = [[] for _ in range(3)]
        for _ in range(6):
            mu = float(rng.uniform(20, 180))
            sd = float(rng.uniform(4, 25))
            row = []
            for a in range(3):
                samp = rng.normal(mu, sd, size=n_g)
                all_g[a].append(samp)
                row.append({"mean": round(float(np.mean(samp)), 2), "sd": round(float(np.std(samp, ddof=1)), 2), "n": n_g})
            tables.append(row)
        vals = np.vstack([np.column_stack(all_g[a]) for a in range(3)])
        return {
            "values": np.round(vals, 2),
            "groups": [all_g[0][0], all_g[1][0]],
            "baseline_tables": tables,
            "decimals": 2,
            "is_integer_scale": False,
            "label": 0,
            "source": "clean_baseline_table",
        }


# ---------------------------------------------------------------------------
# Adversarial Forger Strategies (parameterized by genome in [0, 1]^5)
# ---------------------------------------------------------------------------
def _attach_schema_fields(samp: Dict[str, Any]) -> Dict[str, Any]:
    """Ensure every sample exposes comparable summary fields (baseline table + t-test) when raw values exist,
    so the meta-detector cannot cheat via missing-field artifacts."""
    vals = samp.get("values")
    if vals is not None and "baseline_tables" not in samp:
        mat = np.asarray(vals, dtype=float)
        if mat.ndim == 2 and mat.shape[0] >= 12 and mat.shape[1] >= 2:
            half = mat.shape[0] // 2
            g0, g1 = mat[:half], mat[half : 2 * half]
            samp["baseline_tables"] = [
                [
                    {"mean": round(float(np.mean(g0[:, c])), 2), "sd": round(float(np.std(g0[:, c], ddof=1)), 2), "n": half},
                    {"mean": round(float(np.mean(g1[:, c])), 2), "sd": round(float(np.std(g1[:, c], ddof=1)), 2), "n": half},
                ]
                for c in range(min(4, mat.shape[1]))
            ]
    return samp


def generate_forged_sample(species: str, genome: np.ndarray, rng: np.random.Generator) -> Dict[str, Any]:
    """Generate a fabricated dataset given strategy species and evolvable genome g in [0,1]^5."""
    g0_p, g1_p, g2_p, g3_p, g4_p = [float(np.clip(x, 0.0, 1.0)) for x in genome]
    n_g = int(18 + round(g4_p * 26))  # 18..44

    if species == "random_uniform":
        # Naive uniform RNG numbers instead of natural distributions
        vals = rng.uniform(10.0, 90.0, size=(n_g * 2, 4))
        # Subtlety gene g0_p blends in Gaussian noise to try to evade
        vals = (1.0 - 0.55 * g0_p) * vals + (0.55 * g0_p) * rng.normal(50.0, 14.0, size=vals.shape)
        # Occasional statcheck sloppiness (decreases as g1_p evolves)
        t_val, p_val = stats.ttest_ind(vals[:n_g, 0], vals[n_g:, 0], equal_var=False)
        rep_p = round(float(p_val), 4) if g1_p > 0.65 else round(max(0.001, float(p_val) * 0.4), 4)
        return {
            "values": np.round(vals, 2),
            "groups": [vals[:n_g, 0], vals[n_g:, 0]],
            "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_g - 2), "reported_p": rep_p}],
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    if species == "benford_breaking":
        # Human-invented multi-scale numbers biased toward mid-digits (4,5,6,7)
        base = np.exp(rng.normal(3.5, 1.6, size=(n_g * 2, 3)))
        # Replace leading digit on fraction (1 - 0.6*g0_p) of entries
        mask = rng.random(base.shape) < (0.85 - 0.55 * g0_p)
        fake_digits = rng.choice([3, 4, 5, 6, 7, 8], size=base.shape)
        mag = 10.0 ** np.floor(np.log10(np.maximum(base, 1e-3)))
        rem = (base / mag) - np.floor(base / mag)
        vals = np.where(mask, (fake_digits + rem) * mag, base)
        return {
            "values": np.round(vals, 2),
            "groups": [vals[:n_g, 0], vals[n_g:, 0]],
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    if species == "copy_paste_jitter":
        # Clone rows and add tiny jitter (Data Colada / CRAVE-style duplication)
        base = rng.normal(50.0, 10.0, size=(n_g, 4))
        clone_frac = 0.75 - 0.40 * g0_p  # 35%-75% cloned rows
        jitter = 0.005 + 0.08 * (g1_p ** 2)  # subtle copy-paste jitter
        n_clone = max(4, int(round(n_g * clone_frac)))
        idx = rng.integers(0, n_g, size=n_clone)
        clones = base[idx] + rng.normal(0.0, jitter * 10.0, size=(n_clone, 4))
        rest = rng.normal(53.0, 10.0, size=(n_g - n_clone, 4))
        g1 = np.vstack([clones, rest])
        vals = np.vstack([base, g1])
        return {
            "values": np.round(vals, 2),
            "groups": [base[:, 0], g1[:, 0]],
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    if species == "digit_preference":
        # Human terminal-digit preference (over-using 2,3,7,8; avoiding 0,5)
        vals = rng.normal(50.0, 10.0, size=(n_g * 2, 3))
        vals = np.round(vals, 1)
        pref_strength = 0.85 - 0.55 * g0_p
        mask = rng.random(vals.shape) < pref_strength
        bias_d = rng.choice([2, 3, 7, 8], size=vals.shape) * 0.01
        unif_d = rng.integers(0, 10, size=vals.shape) * 0.01
        vals = vals + np.where(mask, bias_d, unif_d)
        return {
            "values": np.round(vals, 2),
            "groups": [vals[:n_g, 0], vals[n_g:, 0]],
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    if species == "sd_too_small":
        # Carlisle-style fabricated baseline tables (groups suspiciously close, SDs too uniform)
        tables = []
        all_g = [[] for _ in range(3)]
        closeness = 0.12 + 0.55 * g0_p  # smaller => more suspiciously identical
        for _ in range(6):
            mu = float(rng.uniform(25, 160))
            sd = float(rng.uniform(6, 20))
            row = []
            for a in range(3):
                m_a = mu + float(rng.normal(0.0, closeness * sd / math.sqrt(n_g)))
                sd_a = sd * float(1.0 + rng.normal(0.0, 0.015 + 0.06 * g1_p))
                samp = rng.normal(m_a, max(0.5, sd_a), size=n_g)
                all_g[a].append(samp)
                row.append({"mean": round(m_a, 2), "sd": round(max(0.5, sd_a), 2), "n": n_g})
            tables.append(row)
        vals = np.vstack([np.column_stack(all_g[a]) for a in range(3)])
        return {
            "values": np.round(vals, 2),
            "groups": [all_g[0][0], all_g[1][0]],
            "baseline_tables": tables,
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    if species == "grim_violating":
        # Fabricated Likert means/SDs without checking integer granularity
        n_small = int(12 + round(g4_p * 24))  # 12..36
        g0 = np.clip(np.round(rng.normal(3.8, 1.2, size=n_small)), 1, 7)
        g1 = np.clip(np.round(rng.normal(4.4, 1.2, size=n_small)), 1, 7)
        # Perturb reported mean slightly off valid k/n grid unless g0_p evolves GRIM awareness
        offset = 0.0 if g0_p > 0.78 else float(rng.choice([-0.03, 0.03, 0.04]))
        m0 = round(float(np.mean(g0)) + offset, 2)
        m1 = round(float(np.mean(g1)) - offset, 2)
        sd0 = round(float(np.std(g0, ddof=1)) * (0.45 if g1_p < 0.4 else 1.0), 2)
        sd1 = round(float(np.std(g1, ddof=1)), 2)
        t_val, p_val = stats.ttest_ind(g0, g1, equal_var=False)
        rep_p = round(max(0.002, float(p_val) * (0.45 if g2_p < 0.45 else 1.0)), 4)
        return {
            "values": np.column_stack([g0, g1]),
            "groups": [g0, g1],
            "summary_stats": [
                {"mean": m0, "sd": sd0, "n": n_small, "decimals": 2},
                {"mean": m1, "sd": sd1, "n": n_small, "decimals": 2},
            ],
            "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_small - 2), "reported_p": rep_p}],
            "is_integer_scale": True,
            "scale_min": 1.0,
            "scale_max": 7.0,
            "decimals": 0,
            "label": 1,
            "source": species,
        }

    if species == "p_hacked_brittle":
        # Selectively tweaked / borderline p-hacked data hovering right at p in [0.025, 0.049]
        # Extremely brittle under Sonoluminescence pressure waves!
        target_p = 0.046 - 0.028 * g0_p  # evolves slightly deeper below 0.05 to resist collapse
        g0 = rng.normal(50.0, 10.0, size=n_g)
        g1 = rng.normal(50.0, 10.0, size=n_g)
        # Nudge g1 just enough to cross target_p
        t_req = float(stats.t.isf(target_p / 2.0, df=2 * n_g - 2))
        se = math.sqrt(np.var(g0, ddof=1) / n_g + np.var(g1, ddof=1) / n_g)
        shift = t_req * se - (float(np.mean(g1)) - float(np.mean(g0)))
        # Concentrate shift in a few "leveraged" rows if g1_p is low (very brittle!)
        n_lev = max(2, int(round(n_g * (0.12 + 0.65 * g1_p))))
        g1[:n_lev] += shift * (n_g / n_lev)
        vals = np.column_stack([g0, g1, rng.normal(50.0, 10.0, size=n_g)])
        t_val, p_val = stats.ttest_ind(g0, g1, equal_var=False)
        return {
            "values": np.round(vals, 2),
            "groups": [g0, g1],
            "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_g - 2), "reported_p": round(float(p_val), 4)}],
            "decimals": 2,
            "label": 1,
            "source": species,
        }

    # llm_style_smooth: overly clean synthetic Gaussian / quantile-spaced data (no real-world noise/outliers)
    q = np.linspace(0.03, 0.97, n_g)
    noise_lvl = 0.04 + 0.35 * g0_p
    g0 = 50.0 + 10.0 * stats.norm.ppf(q) + rng.normal(0.0, noise_lvl * 10.0, size=n_g)
    g1 = 55.0 + 10.0 * stats.norm.ppf(q) + rng.normal(0.0, noise_lvl * 10.0, size=n_g)
    rng.shuffle(g0)
    rng.shuffle(g1)
    c2 = 0.7 * g0 + 0.3 * g1 + rng.normal(0.0, noise_lvl * 5.0, size=n_g)
    vals = np.column_stack([g0, g1, c2])
    t_val, p_val = stats.ttest_ind(g0, g1, equal_var=False)
    return {
        "values": np.round(vals, 2),
        "groups": [g0, g1],
        "reported_tests": [{"type": "t", "val": round(float(t_val), 3), "df1": float(2 * n_g - 2), "reported_p": round(float(p_val), 4)}],
        "decimals": 2,
        "label": 1,
        "source": species,
    }


# ---------------------------------------------------------------------------
# Real Public Ground-Truth Calibration
# ---------------------------------------------------------------------------
def run_ground_truth_calibration(meta: MetaDetector, data_dir: str = "data/v2") -> Dict[str, Any]:
    cases: List[Dict[str, Any]] = []

    # 1. Data Colada #109 (Shu et al. 2012 PNAS, officially retracted 2021 for fraudulent data)
    dc = pd.read_csv(f"{data_dir}/dc109_s1.csv")
    num_cols = ["Age", "@#B", "@$B", "@#ActuallyCorrect", "Income", "TaxOnIncome", "Deduction1", "Deduction2", "FinalPayment"]
    dc_mat = dc[num_cols].dropna().to_numpy(float)
    cases.append({
        "name": "Data Colada #109 (Shu et al. 2012, retracted)",
        "citation": "Shu et al. (2012) PNAS, retracted 2021; data via steveharoz/data_colada_109",
        "label": 1,
        "sample": {
            "values": dc_mat,
            "groups": [dc[dc["Cond"] == 0]["Deductions"].dropna().to_numpy(float), dc[dc["Cond"] == 1]["Deductions"].dropna().to_numpy(float)],
            "decimals": 1,
        },
    })

    # 2. Carlisle (2017) Anaesthesia — Saitoh et al. retracted RCT baseline tables (via CRAN simdistr)
    car = pd.read_csv(f"{data_dir}/carlisle_example_trials.csv")
    all_saitoh_tables = []
    for trial_id, grp_t in car.groupby("trial"):
        tname = str(grp_t["name"].iloc[0])
        tables = []
        for _, grp_v in grp_t.groupby("variable"):
            row_list = [{"mean": float(r["mean"]), "sd": float(r["sd"]), "n": int(r["participants"])} for _, r in grp_v.iterrows()]
            tables.append(row_list)
            all_saitoh_tables.append(row_list)
        cases.append({
            "name": f"Carlisle trial: {tname} (retracted)",
            "citation": "Carlisle (2017) Anaesthesia; CRAN simdistr::example_trials",
            "label": 1,
            "sample": {"baseline_tables": tables},
        })
    cases.append({
        "name": "Carlisle pooled: Saitoh 1993-2013 (7 retracted trials)",
        "citation": "Carlisle (2017) Anaesthesia; CRAN simdistr::example_trials",
        "label": 1,
        "sample": {"baseline_tables": all_saitoh_tables},
    })

    # 3. Clean real biological datasets: Palmer Penguins split by species (Adelie, Chinstrap, Gentoo)
    pg = pd.read_csv(f"{data_dir}/palmer_penguins.csv").dropna()
    pg_cols = ["bill_length_mm", "bill_depth_mm", "flipper_length_mm", "body_mass_g"]
    for sp in ["Adelie", "Chinstrap", "Gentoo"]:
        sub = pg[pg["species"] == sp]
        males = sub[sub["sex"] == "male"]["bill_length_mm"].to_numpy(float)
        females = sub[sub["sex"] == "female"]["bill_length_mm"].to_numpy(float)
        cases.append({
            "name": f"Palmer Penguins: {sp} (clean)",
            "citation": "Gorman, Williams & Fraser (2014) PLOS ONE; via seaborn-data",
            "label": 0,
            "sample": {"values": sub[pg_cols].to_numpy(float), "groups": [males, females], "decimals": 1},
        })

    # 4. Clean randomized 3-arm baseline tables from Palmer Penguins (real non-fabricated RCT controls)
    rng_gt = np.random.default_rng(42)
    for rep in range(3):
        perm = rng_gt.permutation(len(pg))
        arms = np.array_split(perm[:180], 3)
        rct_tables = []
        for col in pg_cols:
            arr_all = pg[col].to_numpy(float)
            rct_tables.append([
                {"mean": float(np.mean(arr_all[arm])), "sd": float(np.std(arr_all[arm], ddof=1)), "n": len(arm)}
                for arm in arms
            ])
        cases.append({
            "name": f"Palmer Penguins: Randomized 3-arm trial #{rep + 1} (clean)",
            "citation": "Gorman, Williams & Fraser (2014) PLOS ONE (random 3-arm split)",
            "label": 0,
            "sample": {"baseline_tables": rct_tables},
        })

    # Evaluate
    X_gt, y_gt, rows_out = [], [], []
    for c in cases:
        vec, diags = extract_feature_vector(c["sample"], seed=42)
        X_gt.append(vec)
        y_gt.append(c["label"])
        p_fraud = float(meta.predict_proba(vec.reshape(1, -1))[0])
        top_det = DETECTOR_NAMES[int(np.argmax(vec))]
        rows_out.append({
            "name": c["name"],
            "citation": c["citation"],
            "ground_truth": "retracted/fabricated" if c["label"] == 1 else "clean",
            "meta_score": round(p_fraud, 4),
            "max_detector": top_det,
            "max_detector_score": round(float(np.max(vec)), 4),
            "detector_scores": {DETECTOR_NAMES[i]: round(float(vec[i]), 3) for i in range(len(DETECTOR_NAMES))},
        })

    X_gt_arr = np.asarray(X_gt)
    y_gt_arr = np.asarray(y_gt)
    gt_auc = roc_auc_score(y_gt_arr, meta.predict_proba(X_gt_arr))
    return {"n_cases": len(cases), "ground_truth_auc": round(gt_auc, 4), "cases": rows_out}


# ---------------------------------------------------------------------------
# Main Red Queen Co-Evolution Loop
# ---------------------------------------------------------------------------
def run_coevolution(
    generations: int = 20,
    pop_size: int = 48,
    seed: int = 42,
    data_dir: str = "data/v2",
) -> Dict[str, Any]:
    rng = np.random.default_rng(seed)

    # Initialize population evenly across all 8 forger species
    population = [
        {"species": FORGER_SPECIES[i % len(FORGER_SPECIES)], "genome": rng.uniform(0.05, 0.35, size=5)}
        for i in range(pop_size)
    ]

    meta_full = MetaDetector(n_features=len(DETECTOR_NAMES), l2=0.8)
    meta_no_sono = MetaDetector(n_features=len(DETECTOR_NAMES) - 1, l2=0.8)
    sono_idx = DETECTOR_NAMES.index("sonoluminescence")

    # History buffers for adaptive retraining (sliding window of recent generations)
    hist_X: List[np.ndarray] = []
    hist_y: List[np.ndarray] = []
    gen_logs: List[Dict[str, Any]] = []

    for gen in range(1, generations + 1):
        # Generate forged samples from current population + equal number of clean samples
        X_forged = []
        for idx, ind in enumerate(population):
            samp = _attach_schema_fields(generate_forged_sample(ind["species"], ind["genome"], rng))
            vec, _ = extract_feature_vector(samp, seed=seed + gen * 1000 + idx)
            X_forged.append(vec)
        X_clean = []
        for idx in range(pop_size):
            samp = _attach_schema_fields(generate_clean_sample(rng, idx + gen * pop_size))
            vec, _ = extract_feature_vector(samp, seed=seed + gen * 1000 + pop_size + idx)
            X_clean.append(vec)

        X_f = np.asarray(X_forged)
        X_c = np.asarray(X_clean)
        X_all = np.vstack([X_f, X_c])
        y_all = np.concatenate([np.ones(pop_size, dtype=int), np.zeros(pop_size, dtype=int)])

        # Evaluate BEFORE retraining (true out-of-sample test against newly evolved forgers!)
        p_full = meta_full.predict_proba(X_all)
        X_no_sono = np.delete(X_all, sono_idx, axis=1)
        p_no_sono = meta_no_sono.predict_proba(X_no_sono)

        auc_full = roc_auc_score(y_all, p_full)
        auc_no_sono = roc_auc_score(y_all, p_no_sono)
        auc_sono_only = roc_auc_score(y_all, X_all[:, sono_idx])
        per_det_auc = {DETECTOR_NAMES[j]: round(roc_auc_score(y_all, X_all[:, j]), 4) for j in range(len(DETECTOR_NAMES))}
        best_single_name = max(per_det_auc, key=per_det_auc.get)
        best_single_auc = per_det_auc[best_single_name]

        # Forger fitness = evasion score (1 - detector probability)
        forger_probs = p_full[:pop_size]
        evasion_scores = 1.0 - forger_probs
        mean_evasion = float(np.mean(evasion_scores))

        # Species distribution
        sp_counts = {sp: sum(1 for ind in population if ind["species"] == sp) for sp in FORGER_SPECIES}
        dominant_species = max(sp_counts, key=sp_counts.get)

        gen_logs.append({
            "generation": gen,
            "ensemble_auc": round(auc_full, 4),
            "no_sono_auc": round(auc_no_sono, 4),
            "sono_delta_auc": round(auc_full - auc_no_sono, 4),
            "sono_standalone_auc": round(auc_sono_only, 4),
            "best_single_detector": best_single_name,
            "best_single_auc": best_single_auc,
            "forger_evasion": round(mean_evasion, 4),
            "dominant_species": dominant_species,
            "species_counts": sp_counts,
            "detector_weights": meta_full.normalized_weights(),
            "per_detector_auc": per_det_auc,
        })

        # --- Antivirus evolution: retrain MetaDetector on sliding window (last 4 generations) ---
        hist_X.append(X_all)
        hist_y.append(y_all)
        # Immune-memory replay: keep full signature history + extra weight on latest generation
        X_train = np.vstack(hist_X + [X_all, X_all])
        y_train = np.concatenate(hist_y + [y_all, y_all])
        meta_full.fit(X_train, y_train)
        meta_no_sono.fit(np.delete(X_train, sono_idx, axis=1), y_train)

        # --- Virus evolution: genetic algorithm (elitism + tournament + crossover + mutation) ---
        order = np.argsort(-evasion_scores)
        n_elite = max(6, pop_size // 5)
        next_pop = [
            {"species": population[i]["species"], "genome": population[i]["genome"].copy()}
            for i in order[:n_elite]
        ]
        # Keep diversity: 1 random immigrant per generation
        while len(next_pop) < pop_size:
            if len(next_pop) >= pop_size - 4:
                sp = FORGER_SPECIES[(gen + len(next_pop)) % len(FORGER_SPECIES)]
                next_pop.append({"species": sp, "genome": rng.uniform(0.1, 0.7, size=5)})
                continue
            # Tournament of size 3
            cand_a = rng.choice(pop_size, size=3, replace=False)
            p1 = population[int(cand_a[np.argmax(evasion_scores[cand_a])])]
            cand_b = rng.choice(pop_size, size=3, replace=False)
            p2 = population[int(cand_b[np.argmax(evasion_scores[cand_b])])]
            mask = rng.random(5) < 0.5
            child_g = np.where(mask, p1["genome"], p2["genome"])
            # Gaussian mutation
            child_g = np.clip(child_g + rng.normal(0.0, 0.12, size=5), 0.0, 1.0)
            child_sp = p1["species"] if rng.random() < 0.85 else p2["species"]
            next_pop.append({"species": child_sp, "genome": child_g})
        population = next_pop

    # Ground-truth calibration
    gt = run_ground_truth_calibration(meta_full, data_dir=data_dir)

    # Detailed Sonoluminescence showcase pair (Real clean vs Brittle p-hacked vs LLM-smooth)
    clean_ex = generate_clean_sample(np.random.default_rng(seed + 7), 0)
    brittle_ex = generate_forged_sample("p_hacked_brittle", np.array([0.1, 0.15, 0.5, 0.5, 0.5]), np.random.default_rng(seed + 8))
    llm_ex = generate_forged_sample("llm_style_smooth", np.array([0.1, 0.2, 0.5, 0.5, 0.5]), np.random.default_rng(seed + 9))
    _, sono_clean = detect_sonoluminescence(clean_ex, seed=seed)
    _, sono_brittle = detect_sonoluminescence(brittle_ex, seed=seed)
    _, sono_llm = detect_sonoluminescence(llm_ex, seed=seed)

    mean_delta = float(np.mean([g["sono_delta_auc"] for g in gen_logs]))
    return {
        "seed": seed,
        "generations": generations,
        "pop_size": pop_size,
        "headline": {
            "gen1_ensemble_auc": gen_logs[0]["ensemble_auc"],
            "final_ensemble_auc": gen_logs[-1]["ensemble_auc"],
            "mean_ensemble_auc": round(float(np.mean([g["ensemble_auc"] for g in gen_logs])), 4),
            "mean_sono_standalone_auc": round(float(np.mean([g["sono_standalone_auc"] for g in gen_logs])), 4),
            "mean_sono_delta_auc": round(mean_delta, 4),
            "final_sono_delta_auc": gen_logs[-1]["sono_delta_auc"],
            "gen1_evasion": gen_logs[0]["forger_evasion"],
            "final_evasion": gen_logs[-1]["forger_evasion"],
            "final_dominant_species": gen_logs[-1]["dominant_species"],
            "ground_truth_auc": gt["ground_truth_auc"],
        },
        "generation_logs": gen_logs,
        "ground_truth": gt,
        "sonoluminescence_showcase": {
            "omegas": [round(float(w), 3) for w in np.linspace(0.02, 0.50, 16)],
            "clean_empirical": sono_clean,
            "brittle_phacked": sono_brittle,
            "llm_smooth": sono_llm,
        },
    }


def main() -> None:
    import argparse
    import json_output

    ap = argparse.ArgumentParser(description="Run the co-evolutionary arms race.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--generations", type=int, default=20)
    ap.add_argument("--pop-size", type=int, default=48)
    ap.add_argument("--data-dir", default="data/v2")
    ap.add_argument("--json", action="store_true", help="Print the full result as JSON.")
    args = ap.parse_args()

    def render(res):
        import json
        print(json.dumps(res["headline"], indent=2))
        print("GT cases:")
        for c in res["ground_truth"]["cases"]:
            print(f"  {c['name']:46s} truth={c['ground_truth']:20s} meta={c['meta_score']:.3f} top={c['max_detector']}({c['max_detector_score']:.2f})")

    json_output.run(
        args.json,
        lambda: run_coevolution(generations=args.generations, pop_size=args.pop_size, seed=args.seed, data_dir=args.data_dir),
        render,
    )


if __name__ == "__main__":
    main()
