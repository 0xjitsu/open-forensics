# open-forensics v2 — Reproducible Benchmark Summary

> **Flags to check, not accusations.** All statistical and forensic scores are screening signals, not proof of misconduct.

- Generated: 2027-01-01T09:09:23Z
- Seed: 42 | Generations: 20 | Population: 48

## 1. Red Queen Arms Race (Virus vs Antivirus)

- Gen 1 Ensemble ROC-AUC: **0.8483** (forger evasion: 0.177)
- Final Gen (20) Ensemble ROC-AUC: **0.3730** (forger evasion: 0.508)
- Mean Ensemble ROC-AUC across all generations: **0.4965**
- Sonoluminescence Forensics standalone mean ROC-AUC: **0.6239**
- Sonoluminescence marginal contribution (mean delta AUC over 6-detector ensemble): **+0.1830** (final gen delta AUC: **+0.1578**)
- Dominant surviving forger species: p_hacked_brittle
- Real Public Ground-Truth Calibration ROC-AUC (15 cases): **0.6574**

## 2. Scientific Senescence & Aging Clock

- **FORRT FLORA** (2,624 real replication pairs): **37.0%** successful, **40.2%** failed, **22.7%** mixed.
- **COS RPP** (87 effect-size pairs): mean effect shrinkage **47.8%**; **80.5%** weaker in replication.
- **Zombie Citations** (90 real retracted papers in OpenAlex): **47.5%** of all citations occurred after retraction; **95.6%** were still cited post-retraction; fitted half-life **2.72 years** (R^2 = 0.988).
- **Retraction Survival** (69,621 Retraction Watch retractions): median time to retraction = 1.0 yr overall; Data/Image issues = 2.0 yr.

Full machine-readable output: results/v2_results.json.
