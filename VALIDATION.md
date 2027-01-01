# Validation & Replication Guide (open-forensics v2)

> **Flags to check, not accusations.** Every metric here is a screening signal, never proof of misconduct.

## 1. One-Command Replication

```bash
git clone https://github.com/0xjitsu/open-forensics.git
cd open-forensics
pip install -r requirements-lock.txt
# downloads FORRT FLORA + Retraction Watch CSV, then runs the benchmarks and tests
python3 scripts/download_v2_data.py && make reproduce
```

What `make reproduce` runs (deterministic with `--seed 42`):
1. `python3 -m v2.reproduce --seed 42 --generations 20 --pop-size 48` — runs the 20-generation Red Queen co-evolution benchmark, the Sonoluminescence ablation, the real ground-truth calibration, and the Scientific Senescence & Aging Clock. Writes `results/v2_results.json` and `results/SUMMARY.md`.
2. `python3 -m unittest discover -s tests -v` — runs all 19 unit, JSON-output, and determinism tests (v1 + v2).

## 2. How to Verify Every Number

| Claim / Metric | Source Data | Verification Command |
|---|---|---|
| Red Queen 20-gen ROC-AUC & Sonoluminescence ΔAUC | Deterministic GA (`seed=42`) in `v2/arms_race.py` | `python3 -m v2.arms_race` |
| Real Ground-Truth Calibration (15 cases) | `data/v2/dc109_s1.csv` (Shu et al. 2012, retracted 2021, via `steveharoz/data_colada_109`), `data/v2/carlisle_example_trials.csv` (Carlisle 2017 *Anaesthesia*, CRAN `simdistr`), `data/v2/palmer_penguins.csv` (Gorman et al. 2014 *PLOS ONE*) | `results/v2_results.json -> arms_race.ground_truth` |
| Replication Survival by Claim Age (n=2,624) | FORRT FLORA (`forrtproject/FReD-data`, `output/flora_filtered.csv`) | `python3 -m v2.senescence` |
| Effect-Size Shrinkage (n=87 pairs) | Open Science Collaboration (2015) *Science* (`CenterForOpenScience/rpp`, `RPPdataConverted.tsv`) | `results/v2_results.json -> senescence.replication_senescence.rpp` |
| Zombie Citations Half-Life (n=90 retracted works) | Crossref Retraction Watch CSV + OpenAlex API `counts_by_year` (`data/v2/openalex_zombie_citations.json`) | `results/v2_results.json -> senescence.zombie_citations` |
| Time-to-Retraction Survival (n=69,621) | Crossref Retraction Watch CSV (`gitlab.com/crossref/retraction-watch-data`) | `results/v2_results.json -> senescence.zombie_citations.retraction_survival` |

## 3. Open Leaderboard: Beat the Detector or Beat the Forger

Anyone can submit a new **detector** or **forger** via Pull Request to `leaderboard/`:

- **Submit a detector**: add `leaderboard/my_detector.py` exposing `detect(sample: dict) -> float` returning a score in `[0, 1]`. Score it with:
  ```bash
  python3 -m v2.score_submission --mode detector --module leaderboard.my_detector
  ```
- **Submit a forger**: add `leaderboard/my_forger.py` exposing `forge(rng: np.random.Generator) -> dict` returning a dataset dict (`values`, `groups`, `decimals`). Score it with:
  ```bash
  python3 -m v2.score_submission --mode forger --module leaderboard.my_forger
  ```

## 4. Prior Art & Honest Scope of Novelty

- **Red Queen co-evolution for statistical forensics**: Adversarial genetic-algorithm co-evolution exists in cybersecurity (O'Reilly & Toutouh) and AI-generated image detection (ForenEvolve, arXiv 2612.47029), while paper-forensics tools (statcheck, scrutiny, rsprite2, Carlisle) are typically evaluated on static benchmarks. Combining 8 evolving statistical/dataset forgers against a 7-detector forensic ensemble in an open, replicable Red Queen arena is novel to our knowledge.
- **Sonoluminescence forensics**: Perturbation/fragility tests (multiverse analysis, leave-one-out sensitivity) and FFT spectral analysis exist independently; combining controlled rising-frequency perturbation sweeps with spectral flash concentration as a single forensic detector tested by ablation in a co-evolutionary arena is novel.
- **Scientific senescence / Aging Clock**: The decline effect (Schooler 2011; Protzko & Schooler 2017), zombie citations (Schneider et al. 2020; Bar-Ilan & Halevi 2017), and biological epigenetic clocks exist separately. Unifying replication survival, effect-size shrinkage, zombie-citation half-life, and forensic scores into a per-paper Biological Age vs Chronological Age clock is a novel synthesis.
