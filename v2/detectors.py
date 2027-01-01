"""Detector ensemble for open-forensics v2.

Eight pure-NumPy/SciPy detectors returning calibrated anomaly scores in [0, 1]
plus diagnostic evidence. Includes Sonoluminescence Forensics (perturbation-wave
collapse & spectral flash) and an adaptive L2-regularized logistic meta-detector.

Flags to check, not accusations.
"""
from __future__ import annotations

import math
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from scipy import optimize, stats

DETECTOR_NAMES = [
    "grim_grimmer",
    "sprite",
    "benford_terminal",
    "carlisle_variance",
    "statcheck",
    "duplicate_rows",
    "sonoluminescence",
]


def _clip01(x: float) -> float:
    if not math.isfinite(x):
        return 0.0
    return float(max(0.0, min(1.0, x)))


# ---------------------------------------------------------------------------
# 1. GRIM / GRIMMER
# ---------------------------------------------------------------------------
def _grim_possible(mean_val: float, n: int, decimals: int = 2, items: int = 1) -> bool:
    if n < 2 or items < 1:
        return True
    units = n * items
    half = 0.5 * (10 ** (-decimals)) + 1e-9
    lo = math.ceil((mean_val - half) * units - 1e-9)
    hi = math.floor((mean_val + half) * units + 1e-9)
    q = Decimal(1).scaleb(-decimals)
    target = round(mean_val, decimals)
    for k in range(lo, hi + 1):
        r = float((Decimal(k) / Decimal(units)).quantize(q, rounding=ROUND_HALF_UP))
        if abs(r - target) < 10 ** (-(decimals + 2)):
            return True
    return False


def _grimmer_possible(mean_val: float, sd_val: float, n: int, decimals: int = 2) -> bool:
    """Parity & integer sum-of-squares check (Anaya 2016 GRIMMER principle)."""
    if n < 2 or sd_val < 0:
        return True
    if not _grim_possible(mean_val, n, decimals, 1):
        return False
    # Sum of integers S = round(mean * n)
    s_int = round(mean_val * n)
    # Sample variance s^2 = (sum(x^2) - S^2/n) / (n - 1)
    # => sum(x^2) = (n - 1)*sd^2 + S^2/n
    half = 0.5 * (10 ** (-decimals))
    sd_lo = max(0.0, sd_val - half)
    sd_hi = sd_val + half
    ss_lo = math.ceil((n - 1) * (sd_lo ** 2) + (s_int ** 2) / n - 1e-9)
    ss_hi = math.floor((n - 1) * (sd_hi ** 2) + (s_int ** 2) / n + 1e-9)
    # Parity condition: sum(x_i^2) === sum(x_i) (mod 2) because x^2 === x (mod 2) for integers
    for ss in range(max(0, ss_lo), ss_hi + 1):
        if (ss % 2) == (abs(s_int) % 2):
            return True
    return False


def detect_grim_grimmer(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    summaries = sample.get("summary_stats") or []
    if not summaries or not sample.get("is_integer_scale", False):
        return 0.0, {"checked": 0, "grim_fails": 0, "grimmer_fails": 0}
    checked = 0
    grim_fails = 0
    grimmer_fails = 0
    for st in summaries:
        n = int(st.get("n", 0))
        if n < 2 or n > 100:  # GRIM only has granularity power for small/moderate N
            continue
        m = st.get("mean")
        sd = st.get("sd")
        dec = int(st.get("decimals", 2))
        if m is None:
            continue
        checked += 1
        if not _grim_possible(float(m), n, dec, int(st.get("items", 1))):
            grim_fails += 1
        if sd is not None and not _grimmer_possible(float(m), float(sd), n, dec):
            grimmer_fails += 1
    if checked == 0:
        return 0.0, {"checked": 0, "grim_fails": 0, "grimmer_fails": 0}
    fail_rate = (grim_fails + 0.7 * grimmer_fails) / (1.7 * checked)
    score = _clip01(1.0 - math.exp(-3.5 * fail_rate))
    return score, {"checked": checked, "grim_fails": grim_fails, "grimmer_fails": grimmer_fails}


# ---------------------------------------------------------------------------
# 2. SPRITE feasibility
# ---------------------------------------------------------------------------
def detect_sprite_feasibility(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    summaries = sample.get("summary_stats") or []
    lo_b = sample.get("scale_min")
    hi_b = sample.get("scale_max")
    if not summaries or lo_b is None or hi_b is None:
        return 0.0, {"checked": 0, "infeasible": 0}
    checked = 0
    infeasible = 0
    tightness = []
    for st in summaries:
        m, sd, n = st.get("mean"), st.get("sd"), int(st.get("n", 0))
        if m is None or sd is None or n < 3:
            continue
        checked += 1
        # Bhatia-Davis inequality: var <= (hi - mean)*(mean - lo) * n/(n-1)
        if m < lo_b - 1e-6 or m > hi_b + 1e-6:
            infeasible += 1
            continue
        max_var = max(1e-9, (hi_b - m) * (m - lo_b) * (n / (n - 1)))
        ratio = (sd ** 2) / max_var
        if ratio > 1.02:
            infeasible += 1
        elif ratio < 0.02 and sd > 0:
            # Suspiciously tiny variance for bounded scale
            tightness.append(1.0 - ratio / 0.02)
        else:
            tightness.append(0.0)
    if checked == 0:
        return 0.0, {"checked": 0, "infeasible": 0}
    inf_rate = infeasible / checked
    tight_score = float(np.mean(tightness)) if tightness else 0.0
    score = _clip01(max(1.0 - math.exp(-4.0 * inf_rate), 0.45 * tight_score))
    return score, {"checked": checked, "infeasible": infeasible, "tightness": round(tight_score, 4)}


# ---------------------------------------------------------------------------
# 3. Benford + Terminal-digit uniformity
# ---------------------------------------------------------------------------
BENFORD_PROBS = np.array([math.log10(1.0 + 1.0 / d) for d in range(1, 10)])


def detect_benford_terminal(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    vals = sample.get("values")
    if vals is None:
        return 0.0, {"n_vals": 0}
    mat = np.asarray(vals, dtype=float)
    if mat.ndim == 1:
        mat = mat.reshape(-1, 1)
    decimals = int(sample.get("decimals", 2))
    scale = 10 ** decimals

    # Evaluate terminal digits per column so mixed-precision tables (e.g. mm + 25g mass) don't false-fire
    term_scores = []
    min_p_term = 1.0
    max_chi2 = 0.0
    benf_scores = []
    max_mad = 0.0
    total_vals = 0
    for c in range(mat.shape[1]):
        col = mat[:, c]
        col = col[np.isfinite(col)]
        total_vals += int(col.size)
        if col.size < 20:
            continue
        has_frac = float(np.mean(np.abs(col - np.round(col)) > 1e-6)) > 0.65
        if has_frac:
            ints = np.abs(np.round(col * scale)).astype(np.int64)
            # Only test terminal digit if column actually uses the target decimal precision
            if float(np.mean((ints % 10) == 0)) < 0.75:
                td = ints % 10
                tc = np.bincount(td, minlength=10).astype(float)
                chi2_t, p_t = stats.chisquare(tc, np.full(10, tc.sum() / 10.0))
                min_p_term = min(min_p_term, float(p_t))
                max_chi2 = max(max_chi2, float(chi2_t))
                if p_t < 0.05:
                    term_scores.append(_clip01(-math.log10(max(float(p_t), 1e-6)) / 4.5))
                else:
                    term_scores.append(0.0)
        # Benford per column (only if column spans >= 15x dynamic range)
        pos = np.abs(col[np.abs(col) > 1e-9])
        if pos.size >= 25 and (np.percentile(pos, 95) / max(np.percentile(pos, 5), 1e-9)) >= 15.0:
            fd = np.floor(pos / (10.0 ** np.floor(np.log10(pos)))).astype(int)
            fd = fd[(fd >= 1) & (fd <= 9)]
            if fd.size >= 25:
                obs = np.bincount(fd, minlength=10)[1:].astype(float)
                mad = float(np.mean(np.abs(obs / obs.sum() - BENFORD_PROBS)))
                max_mad = max(max_mad, mad)
                benf_scores.append(_clip01((mad - 0.015) / 0.045))

    term_score = float(np.mean(term_scores)) if term_scores else 0.0
    benford_score = float(max(benf_scores)) if benf_scores else 0.0
    score = _clip01(max(term_score, benford_score))
    return score, {
        "n_vals": total_vals,
        "term_chi2": round(max_chi2, 3),
        "term_p": round(min_p_term, 6),
        "benford_mad": round(max_mad, 4),
    }


# ---------------------------------------------------------------------------
# 4. Carlisle-Stouffer baseline homogeneity & variance uniformity
# ---------------------------------------------------------------------------
def _anova_p_from_summary(means: np.ndarray, sds: np.ndarray, ns: np.ndarray) -> Optional[float]:
    k = len(means)
    if k < 2 or np.any(ns < 2) or np.any(sds <= 0):
        return None
    N = float(np.sum(ns))
    grand = float(np.sum(ns * means) / N)
    ss_between = float(np.sum(ns * ((means - grand) ** 2)))
    ss_within = float(np.sum((ns - 1.0) * (sds ** 2)))
    df1 = k - 1.0
    df2 = N - k
    if df2 <= 0 or ss_within <= 0:
        return None
    f_stat = (ss_between / df1) / (ss_within / df2)
    return float(stats.f.sf(f_stat, df1, df2))


def detect_carlisle_variance(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    # Can operate on summary baseline tables (groups per variable) OR raw groups
    tables = sample.get("baseline_tables")
    pvals: List[float] = []
    sd_cvs: List[float] = []

    if tables:
        for var_rows in tables:
            means = np.array([r["mean"] for r in var_rows], dtype=float)
            sds = np.array([r["sd"] for r in var_rows], dtype=float)
            ns = np.array([r["n"] for r in var_rows], dtype=float)
            p = _anova_p_from_summary(means, sds, ns)
            if p is not None and math.isfinite(p):
                pvals.append(p)
            if len(sds) >= 2 and np.mean(sds) > 0:
                sd_cvs.append(float(np.std(sds) / np.mean(sds)))
    elif sample.get("groups") and len(sample["groups"]) >= 2:
        grps = [np.asarray(g, dtype=float) for g in sample["groups"]]
        # If 2D groups (n_i, n_vars), run Carlisle across each column
        if grps[0].ndim == 2:
            for col in range(grps[0].shape[1]):
                cols = [g[:, col] for g in grps if g.shape[0] >= 2]
                if len(cols) >= 2:
                    _, p = stats.f_oneway(*cols)
                    if math.isfinite(p):
                        pvals.append(float(p))
                    sds = [float(np.std(c, ddof=1)) for c in cols]
                    if np.mean(sds) > 0:
                        sd_cvs.append(float(np.std(sds) / np.mean(sds)))
        elif all(g.size >= 3 for g in grps):
            _, p = stats.f_oneway(*grps)
        else:
            p = float("nan")
            if math.isfinite(p):
                pvals.append(float(p))
            sds = [float(np.std(g, ddof=1)) for g in grps]
            if np.mean(sds) > 0:
                sd_cvs.append(float(np.std(sds) / np.mean(sds)))

    if not pvals:
        return 0.0, {"n_vars": 0}

    # Carlisle-Stouffer combined Z: extreme closeness to 1 (too similar) OR 0 (too different)
    clipped = np.clip(np.asarray(pvals, dtype=float), 1e-12, 1.0 - 1e-12)
    zs = stats.norm.ppf(clipped)
    stouffer_z = float(np.sum(zs) / math.sqrt(len(zs)))
    two_sided_p = float(2.0 * stats.norm.sf(abs(stouffer_z)))
    # Also detect excess concentration of p-values near 1 (fabricated baseline tables)
    mean_p = float(np.mean(clipped))
    # Upper tail (stouffer_z > 0): baseline groups suspiciously too similar (Carlisle fabrication signature)
    z_score = _clip01((stouffer_z - 1.25) / 2.5) if stouffer_z > 0 else 0.0
    # SDs too uniform across groups (CV < 0.04 when real sample SDs have CV ~ 1/sqrt(2n))
    cv_anom = 0.0
    if sd_cvs:
        mean_cv = float(np.mean(sd_cvs))
        if mean_cv < 0.05:
            cv_anom = _clip01((0.05 - mean_cv) / 0.05)

    score = _clip01(max(z_score, 0.75 * cv_anom))
    return score, {
        "n_vars": len(pvals),
        "stouffer_z": round(stouffer_z, 3),
        "carlisle_p": round(two_sided_p, 6),
        "mean_p": round(mean_p, 4),
        "mean_sd_cv": round(float(np.mean(sd_cvs)), 4) if sd_cvs else None,
    }


# ---------------------------------------------------------------------------
# 5. statcheck-style consistency
# ---------------------------------------------------------------------------
def detect_statcheck(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    tests = sample.get("reported_tests") or []
    if not tests:
        return 0.0, {"checked": 0, "errors": 0, "decision_errors": 0}
    checked = 0
    errors = 0
    decision_errors = 0
    for t in tests:
        stype = t.get("type", "t")
        val = float(t.get("val", 0.0))
        df1 = float(t.get("df1", 10.0))
        df2 = t.get("df2")
        rep_p = float(t.get("reported_p", 0.5))
        if stype == "t":
            comp_p = float(2.0 * stats.t.sf(abs(val), df1))
        elif stype == "F" and df2 is not None:
            comp_p = float(stats.f.sf(val, df1, float(df2)))
        elif stype == "chi2":
            comp_p = float(stats.chi2.sf(val, df1))
        else:
            continue
        checked += 1
        if abs(comp_p - rep_p) > 0.006:
            errors += 1
            if (comp_p < 0.05) != (rep_p < 0.05):
                decision_errors += 1
    if checked == 0:
        return 0.0, {"checked": 0, "errors": 0, "decision_errors": 0}
    err_rate = (errors + 1.5 * decision_errors) / (2.5 * checked)
    score = _clip01(1.0 - math.exp(-4.0 * err_rate))
    return score, {"checked": checked, "errors": errors, "decision_errors": decision_errors}


# ---------------------------------------------------------------------------
# 6. Duplicate & Near-duplicate row detection
# ---------------------------------------------------------------------------
def detect_duplicate_rows(sample: Dict[str, Any]) -> Tuple[float, Dict[str, Any]]:
    vals = sample.get("values")
    if vals is None:
        return 0.0, {"n_rows": 0}
    mat = np.asarray(vals, dtype=float)
    if mat.ndim == 1:
        mat = mat.reshape(-1, 1)
    # Drop non-finite rows
    mask = np.all(np.isfinite(mat), axis=1)
    mat = mat[mask]
    n, d = mat.shape
    if n < 10:
        return 0.0, {"n_rows": int(n)}

    # Exact duplicates (only meaningful when d >= 2 or continuous values)
    rounded = np.round(mat, 4)
    _, counts = np.unique(rounded, axis=0, return_counts=True)
    exact_dup_frac = float(np.sum(counts[counts > 1] - 1) / n) if d >= 2 else 0.0

    # Near-duplicate concentration via standardized L1 nearest-neighbor distance
    stds = np.std(mat, axis=0)
    valid_cols = stds > 1e-9
    near_dup_score = 0.0
    nn_ratio = 1.0
    if np.sum(valid_cols) >= 2:
        Z = (mat[:, valid_cols] - np.mean(mat[:, valid_cols], axis=0)) / stds[valid_cols]
        # Subsample to max 200 rows for O(n^2) speed
        if Z.shape[0] > 200:
            Z = Z[:200]
        # Pairwise L1 distance per dimension
        diff = np.abs(Z[:, None, :] - Z[None, :, :]).mean(axis=2)
        np.fill_diagonal(diff, np.inf)
        nn = diff.min(axis=1)
        med_dist = float(np.median(diff[np.isfinite(diff)]))
        # Fraction of rows whose nearest neighbor is anomalously close (< 8% of median distance)
        nn_ratio = float(np.mean(nn < 0.08 * med_dist)) if med_dist > 0 else 0.0
        # For continuous multivariate data, >15% ultra-close pairs is strong copy-paste/jitter signal
        if d >= 3:
            near_dup_score = _clip01((nn_ratio - 0.12) / 0.45)
        else:
            near_dup_score = _clip01((nn_ratio - 0.35) / 0.45)

    exact_score = _clip01(exact_dup_frac / 0.18) if d >= 3 else _clip01((exact_dup_frac - 0.15) / 0.4)
    score = _clip01(max(exact_score, near_dup_score))
    return score, {
        "n_rows": int(n),
        "n_cols": int(d),
        "exact_dup_frac": round(exact_dup_frac, 4),
        "near_dup_frac": round(nn_ratio, 4),
    }


# ---------------------------------------------------------------------------
# 7. Sonoluminescence Forensics (Pillar 3)
# ---------------------------------------------------------------------------
def detect_sonoluminescence(
    sample: Dict[str, Any], seed: int = 42
) -> Tuple[float, Dict[str, Any]]:
    """Drive a dataset with controlled pressure waves (rising perturbation frequency/intensity)
    and measure where it collapses and flashes.

    Two physical observables:
      1. Spectral Flash (FFT concentration of sorted-residual & first-difference structure):
         fabricated/cloned/formulaic/LLM-smoothed data has unnatural spectral spikes or
         over-regularity compared to broadband empirical noise.
      2. Cavitation Collapse Flash (fragility curve under rising subsampling/rounding/jitter
         pressure omega in [0.02, 0.50]): brittle p-hacked or cloned data holds then snaps
         at a characteristic threshold omega*, producing a sharp curvature spike; real data
         degrades smoothly.
    """
    rng = np.random.default_rng(seed)
    vals = sample.get("values")
    if vals is None:
        return 0.0, {"spectral_flash": 0.0, "collapse_flash": 0.0, "wave_curve": [], "fft_spectrum": []}

    mat = np.asarray(vals, dtype=float)
    if mat.ndim == 1:
        mat = mat.reshape(-1, 1)
    mat = mat[np.all(np.isfinite(mat), axis=1)]
    n, d = mat.shape
    if n < 12:
        return 0.0, {"spectral_flash": 0.0, "collapse_flash": 0.0, "wave_curve": [], "fft_spectrum": []}

    # Primary 1D signal: first non-constant column (or difference between groups)
    col_stds = np.std(mat, axis=0)
    best_col = int(np.argmax(col_stds))
    x = mat[:, best_col].copy()
    sd_x = float(np.std(x))
    if sd_x < 1e-12:
        return 0.9, {"spectral_flash": 1.0, "collapse_flash": 1.0, "collapse_omega": 0.02, "wave_curve": [1.0] * 16, "fft_spectrum": [1.0] + [0.0] * 15}
    z = (x - np.mean(x)) / sd_x

    # --- Observable A: Spectral Flash (FFT of sorted-order spacing & residual structure) ---
    # Sorted order spacings of a real distribution are smooth exponential-like;
    # duplicated, quantized, or linearly interpolated data creates sharp periodic spikes.
    zs = np.sort(z)
    diffs = np.diff(zs)
    diffs_centered = diffs - np.mean(diffs)
    fft_mag = np.abs(np.fft.rfft(diffs_centered))
    if fft_mag.size > 2:
        power = fft_mag[1:] ** 2
        med_p = float(np.median(power)) + 1e-12
        peak_ratio = float(np.max(power) / med_p)
        # Entropy of normalized power spectrum (low entropy = sharp spectral flash!)
        p_norm = power / (np.sum(power) + 1e-12)
        spec_entropy = float(-np.sum(p_norm * np.log(p_norm + 1e-12)) / math.log(len(p_norm)))
        # Downsample spectrum to 16 bins for visualization & sonification
        bins = np.array_split(power / (np.max(power) + 1e-12), min(16, len(power)))
        fft_bins = [round(float(np.mean(b)), 4) for b in bins]
    else:
        peak_ratio = 1.0
        spec_entropy = 1.0
        fft_bins = [0.0] * 16

    # Also check residual smoothness / over-regularity (LLM-style synthetic data has suspiciously
    # uniform quantile spacings and near-zero excess kurtosis / tiny Shapiro-Wilk W deviation)
    _, sw_p = stats.shapiro(z[:min(len(z), 500)])
    # Real data rarely has Shapiro-Wilk p > 0.97 AND ultra-low lag-1 diff variance
    kurt_z = float(stats.kurtosis(z))
    over_smooth = 0.0
    if sw_p > 0.92 and abs(kurt_z) < 0.25 and abs(float(stats.skew(z))) < 0.12:
        over_smooth = _clip01((sw_p - 0.92) / 0.075)
    # Platykurtic cutoff (flat-topped uniform RNG fabrication creates hard tail boundaries)
    if kurt_z < -0.65:
        over_smooth = max(over_smooth, _clip01((-kurt_z - 0.65) / 0.60))

    # Continuous-resolution check: only penalize exact ties if values are high-precision floats (>2 decimals)
    is_continuous = float(np.mean(np.abs(x * 10 - np.round(x * 10)) > 1e-5)) > 0.5
    zero_gap_frac = float(np.mean(diffs < 1e-6)) if (is_continuous and not sample.get("is_integer_scale", False)) else 0.0
    # Compute FFT on non-zero spacings when data are rounded/quantized to avoid grid-step harmonics
    nz_diffs = diffs[diffs > 1e-6]
    if nz_diffs.size >= 10:
        ndc = nz_diffs - np.mean(nz_diffs)
        fmag = np.abs(np.fft.rfft(ndc))
        if fmag.size > 2:
            pw = fmag[1:] ** 2
            peak_ratio = float(np.max(pw) / (float(np.median(pw)) + 1e-12))
            pn = pw / (np.sum(pw) + 1e-12)
            spec_entropy = float(-np.sum(pn * np.log(pn + 1e-12)) / math.log(len(pn)))
            bins = np.array_split(pw / (np.max(pw) + 1e-12), min(16, len(pw)))
            fft_bins = [round(float(np.mean(b)), 4) for b in bins]
    spectral_flash = _clip01(
        max(
            (math.log10(max(peak_ratio, 1.0)) - 1.30) / 1.35,
            max(0.0, (0.78 - spec_entropy) / 0.42),
            0.85 * over_smooth,
            min(1.0, zero_gap_frac * 3.0),
        )
    )

    # --- Observable B: Cavitation Pressure-Wave Sweep (16 rising frequencies/intensities) ---
    omegas = np.linspace(0.02, 0.50, 16)
    # Baseline statistic: two-group Welch t if groups exist, else 1-sample t vs median/0
    groups = sample.get("groups")
    has_two = bool(groups and len(groups) >= 2 and len(np.asarray(groups[0]).ravel()) >= 5 and len(np.asarray(groups[1]).ravel()) >= 5)
    if has_two:
        g0 = np.asarray(groups[0], dtype=float).ravel()
        g1 = np.asarray(groups[1], dtype=float).ravel()
        g0 = g0[np.isfinite(g0)]
        g1 = g1[np.isfinite(g1)]
        base_t, base_p = stats.ttest_ind(g0, g1, equal_var=False)
    else:
        base_t, base_p = stats.ttest_1samp(x, float(np.median(x)))
    base_p = max(float(base_p) if math.isfinite(base_p) else 0.5, 1e-12)
    base_sig = base_p < 0.05

    wave_curve: List[float] = []
    flip_curve: List[float] = []
    trials = 16
    med_x = float(np.median(x))
    for w in omegas:
        if has_two:
            k0 = max(4, int(round(len(g0) * (1.0 - 0.5 * w))))
            k1 = max(4, int(round(len(g1) * (1.0 - 0.5 * w))))
            idx0 = rng.integers(0, len(g0), size=(trials, k0))
            idx1 = rng.integers(0, len(g1), size=(trials, k1))
            s0 = g0[idx0] + rng.normal(0.0, 0.25 * w * sd_x, size=(trials, k0))
            s1 = g1[idx1] + rng.normal(0.0, 0.25 * w * sd_x, size=(trials, k1))
            m0, m1 = s0.mean(axis=1), s1.mean(axis=1)
            v0, v1 = s0.var(axis=1, ddof=1) / k0, s1.var(axis=1, ddof=1) / k1
            se = np.sqrt(np.maximum(v0 + v1, 1e-18))
            t_arr = np.abs(m0 - m1) / se
            df_arr = np.maximum(2.0, ((v0 + v1) ** 2) / np.maximum((v0 ** 2) / (k0 - 1) + (v1 ** 2) / (k1 - 1), 1e-18))
            p_arr = np.clip(2.0 * stats.t.sf(t_arr, df_arr), 1e-12, 1.0)
        else:
            k = max(6, int(round(len(x) * (1.0 - 0.5 * w))))
            idx = rng.integers(0, len(x), size=(trials, k))
            sx = x[idx] + rng.normal(0.0, 0.25 * w * sd_x, size=(trials, k))
            se = np.sqrt(np.maximum(sx.var(axis=1, ddof=1) / k, 1e-18))
            t_arr = np.abs(sx.mean(axis=1) - med_x) / se
            p_arr = np.clip(2.0 * stats.t.sf(t_arr, k - 1), 1e-12, 1.0)
        deltas = np.abs(np.log10(p_arr) - math.log10(base_p))
        flips = np.mean((p_arr < 0.05) != base_sig)
        wave_curve.append(round(float(np.mean(deltas)), 4))
        flip_curve.append(round(float(flips), 4))

    wc = np.asarray(wave_curve, dtype=float)
    fc = np.asarray(flip_curve, dtype=float)
    # Brittle p-hacked flash: flips significance already at tiny perturbation (w <= 0.12)
    early_flip = float(np.mean(fc[:4]))
    # Collapse sharpness: peak jump in flip rate or second derivative of wave curve
    d1 = np.diff(fc)
    peak_idx = int(np.argmax(np.abs(d1))) if d1.size else 0
    collapse_omega = float(omegas[peak_idx + 1]) if d1.size else 0.5
    sharpness = float(np.max(np.abs(d1))) if d1.size else 0.0

    # Combined cavitation collapse score: high when either early brittle flip OR sharp phase snap
    collapse_flash = _clip01(max(early_flip * 1.4, (sharpness - 0.20) * 1.8)) if (0.005 < base_p < 0.055) else _clip01(0.45 * early_flip)

    score = _clip01(max(spectral_flash, collapse_flash, 0.65 * spectral_flash + 0.55 * collapse_flash))
    return score, {
        "spectral_flash": round(spectral_flash, 4),
        "collapse_flash": round(collapse_flash, 4),
        "collapse_omega": round(collapse_omega, 3),
        "fft_peak_ratio": round(peak_ratio, 2),
        "spec_entropy": round(spec_entropy, 4),
        "early_flip_rate": round(early_flip, 4),
        "base_p": round(base_p, 6),
        "wave_curve": wave_curve,
        "flip_curve": flip_curve,
        "fft_spectrum": fft_bins,
    }


# ---------------------------------------------------------------------------
# Ensemble & Adaptive Meta-Detector (pure SciPy L2 Logistic Regression)
# ---------------------------------------------------------------------------
def extract_feature_vector(sample: Dict[str, Any], seed: int = 42) -> Tuple[np.ndarray, Dict[str, Any]]:
    funcs = [
        ("grim_grimmer", detect_grim_grimmer),
        ("sprite", detect_sprite_feasibility),
        ("benford_terminal", detect_benford_terminal),
        ("carlisle_variance", detect_carlisle_variance),
        ("statcheck", detect_statcheck),
        ("duplicate_rows", detect_duplicate_rows),
        ("sonoluminescence", lambda s: detect_sonoluminescence(s, seed=seed)),
    ]
    vec = []
    diags: Dict[str, Any] = {}
    for name, fn in funcs:
        sc, dg = fn(sample)
        vec.append(sc)
        diags[name] = {"score": round(sc, 4), **dg}
    return np.asarray(vec, dtype=float), diags


def roc_auc_score(y_true: np.ndarray, y_score: np.ndarray) -> float:
    """Exact ROC-AUC via Mann-Whitney U / rank sum (no sklearn needed)."""
    y_true = np.asarray(y_true, dtype=int)
    y_score = np.asarray(y_score, dtype=float)
    n_pos = int(np.sum(y_true == 1))
    n_neg = int(np.sum(y_true == 0))
    if n_pos == 0 or n_neg == 0:
        return 0.5
    ranks = stats.rankdata(y_score)
    pos_rank_sum = float(np.sum(ranks[y_true == 1]))
    auc = (pos_rank_sum - n_pos * (n_pos + 1) / 2.0) / (n_pos * n_neg)
    return float(max(0.0, min(1.0, auc)))


class MetaDetector:
    """Adaptive Noisy-OR / Max-augmented L2 logistic meta-detector over base forensic scores.

    Combines additive evidence across detectors with the strongest active detector signal
    (max_j x_j), so a strong flag on an applicable test (e.g. Carlisle on a baseline table)
    is not diluted by non-applicable tests returning 0.
    """

    def __init__(self, n_features: int = len(DETECTOR_NAMES), l2: float = 0.25):
        self.n_features = n_features
        self.l2 = l2
        self.w = np.ones(n_features, dtype=float) * 1.2
        self.w_max = 1.5
        self.b = -0.8

    def _augment(self, X: np.ndarray) -> np.ndarray:
        mx = np.max(X, axis=1, keepdims=True)
        return np.hstack([X, mx])

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        Xa = self._augment(X)
        wt = np.concatenate([self.w, [self.w_max]])
        z = np.clip(Xa @ wt + self.b, -30.0, 30.0)
        return 1.0 / (1.0 + np.exp(-z))

    def fit(self, X: np.ndarray, y: np.ndarray) -> "MetaDetector":
        y = np.asarray(y, dtype=float)
        Xa = self._augment(X)
        n, d = Xa.shape

        def loss_and_grad(params: np.ndarray) -> Tuple[float, np.ndarray]:
            wt, b = params[:d], params[d]
            z = np.clip(Xa @ wt + b, -30.0, 30.0)
            p = 1.0 / (1.0 + np.exp(-z))
            loss = -np.mean(y * np.log(p + 1e-12) + (1.0 - y) * np.log(1.0 - p + 1e-12))
            loss += 0.5 * self.l2 * float(np.sum(wt * wt)) / n
            diff = (p - y) / n
            gw = Xa.T @ diff + (self.l2 / n) * wt
            gb = float(np.sum(diff))
            return float(loss), np.concatenate([gw, [gb]])

        # Enforce positive floor so immune memory never zeros out a rare-but-valid forensic check
        bounds = [(0.15, 8.0)] * (d - 1) + [(0.25, 8.0), (-8.0, 8.0)]
        init = np.concatenate([self.w, [self.w_max, self.b]])
        res = optimize.minimize(loss_and_grad, init, jac=True, method="L-BFGS-B", bounds=bounds)
        self.w = res.x[: d - 1]
        self.w_max = float(res.x[d - 1])
        self.b = float(res.x[d])
        return self

    def normalized_weights(self) -> Dict[str, float]:
        s = float(np.sum(self.w)) + 1e-12
        return {name: round(float(self.w[i] / s), 4) for i, name in enumerate(DETECTOR_NAMES[: len(self.w)])}


def main() -> None:
    import argparse
    import json_output
    from v2.play import bubble, render

    ap = argparse.ArgumentParser(description="Run the sonoluminescence detector.")
    ap.add_argument("--csv", help="CSV file with a header and numeric columns.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = ap.parse_args()
    json_output.run(args.json, lambda: bubble(args), render)


if __name__ == "__main__":
    main()
