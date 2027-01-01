# Agent guide

Run commands from the repository root. Outputs are flags to check, not accusations or proof of misconduct. Keep fabricated benchmark data clearly labeled as synthetic.

See [PLAY.md](PLAY.md) for a beginner guide, [SKILL.md](SKILL.md) for a loadable skill, and [VALIDATION.md](VALIDATION.md) for validation.

## Setup

```bash
python3 -m pip install -r requirements-lock.txt
python3 scripts/download_v2_data.py --json
```

The download fetches about 84 MB of public data and reuses existing files. PDF input also requires the `pdftotext` program from Poppler.

## Commands

Every command listed below supports `--json`. Run any command with `--help` for its options.

| Command | Input and options | Output |
| --- | --- | --- |
| `./check <paper> [--out reports] [--offline] --json` | PDF path, DOI, arXiv ID, or PMC ID. Put a PDF path first. `--offline` skips the Crossref retraction lookup; fetching a paper by identifier still uses the network. | Paper screening report; also saves Markdown and JSON reports. |
| `python3 -m v2.play race --json` | `--seed` (42), `--generations` (5), `--data-dir` (`data/v2`) | Short race with 16 forgers per generation. |
| `python3 -m v2.play bubble --json` | Optional `--csv <file>`; `--seed` | Three practice datasets, or one CSV analyzed by sonoluminescence. |
| `python3 -m v2.play aging --json` | Optional `--saved`; `--data-dir` | Replication and zombie-citation results. Uses saved reference results if `--saved` is set or the downloaded data is missing. |
| `python3 -m v2.arms_race --json` | `--seed` (42), `--generations` (20), `--pop-size` (48), `--data-dir` | Full co-evolution result. |
| `python3 -m v2.detectors --json` | Same as `v2.play bubble` | Sonoluminescence scores and curves. |
| `python3 -m v2.senescence --json` | `--data-dir` (needs downloaded data) | Full senescence analysis. |
| `python3 -m v2.reproduce --json` | `--seed`, `--generations`, `--pop-size`, `--data-dir`, `--out-dir` (`results`) | Full benchmark. Writes `v2_results.json` and `SUMMARY.md` to the output directory. |
| `python3 -m v2.score_submission --mode detector --module leaderboard.starter --json` | `--mode detector` or `forger`, `--module <dotted.module>`, `--seed` (42) | Local leaderboard score. Does not publish anything. |
| `python3 scripts/download_v2_data.py --json` | No required input | Downloaded or reused files. |
| `python3 scripts/get_retraction_watch.py --json` | No required input | Downloads Retraction Watch data. |

Make targets: `make reproduce` runs the full benchmark and tests; `make reproduce-json` prints full benchmark JSON without running tests; `make test` runs tests; `make leaderboard-demo` scores the example entries.

Relative `--out` paths passed to `./check` are relative to the repository root. Use an absolute output path when calling it from another directory.

## JSON outputs

With `--json`, stdout contains exactly one JSON document. Progress and warnings go to stderr. Percentages are on a 0–100 scale; detection scores and ROC-AUC are normally 0–1. Non-finite numbers become `null`. Runtime errors return a nonzero exit code and `{"error": "...", "type": "..."}` (the `type` field may be absent). Invalid command-line arguments are reported by argparse on stderr.

- **Paper check:** `input`, `kind`, `info` (metadata, no full text), `retraction` (includes `status`, `rw_records`, `crossref_updates`), `statcheck`, `grim`, `tortured`, `markdown_path`, `json_path`.
- **Play race:** `game`, `seed`, `generations[]`, `note`. Each generation has `generation`, `ensemble_auc`, `forger_evasion`, `dominant_species`.
- **Bubble / detectors:** `game`, `seed`, `samples`, `note`. Each named sample has `score`, `spectral_flash`, `collapse_flash`, and, for normal inputs, `collapse_omega`, `fft_peak_ratio`, `wave_curve`, `flip_curve`, and `fft_spectrum`. CSV input needs a header and at least 12 complete numeric rows; nonnumeric columns are ignored.
- **Play aging:** `game`, `source`, `replication`, `zombie_citations`, `aging_clock_examples`, `note`. `source.kind` is `computed` or `saved`.
- **Full reproduction:** `version`, `seed`, `generated_at`, `arms_race`, `senescence`. Use `--out-dir` with a temporary directory to avoid changing tracked results.
- **Arms race:** `seed`, `generations`, `pop_size`, `headline`, `generation_logs`, `ground_truth`, `sonoluminescence_showcase`. `headline.mean_sono_delta_auc` is the average AUC difference from adding sonoluminescence.
- **Senescence:** `replication_senescence` (`flora`, `rpp`), `zombie_citations` (includes `retraction_survival`), `aging_clock_examples`.
- **Detector score:** `mode`, `module`, `seed`, `n_samples`, `roc_auc`. Higher AUC is better; 0.5 is chance.
- **Forger score:** `mode`, `module`, `seed`, `n_samples`, `mean_evasion`, `ensemble_roc_auc`. Higher evasion means the forger hid better.
- **Downloads:** `{"files": [{"path": "...", "bytes": 123}]}`.

## Leaderboard entries

Copy [leaderboard/starter.py](leaderboard/starter.py) to a new file in `leaderboard/`.

- A detector defines `detect(sample: dict) -> float`, returning 0 to 1. `sample["values"]` is a numeric 2D array. Do not use `label` or `source` metadata as features.
- A forger defines `forge(rng: numpy.random.Generator) -> dict` and returns `values`, `groups`, and `decimals`. Use a 2D array such as 60 rows by 4 columns; `groups` is a list of 1D arrays.
- Scoring imports and executes the selected module. Only score code you trust.
- Submit an entry by opening a pull request, only when the user wants it submitted.

## Verify changes

```bash
make test
python3 scripts/download_v2_data.py && make reproduce
```

## Forest of Trust (Headless Regrowth Game)

Play or benchmark the regrowth reversal of v2 with deterministic seeds and strict JSON output:

```bash
python3 -m forest status --json
python3 -m forest simulate --seed 42 --turns 25 --json
python3 -m forest play --seed 42 --turns 25 --strategy psa_balanced --json
python3 -m forest play --interactive --json --seed 42
```

- **Interactive JSON-lines protocol** (`--interactive --json`): emits `{"event": "ready", "state": {...}}` on startup, then reads one JSON object per line from stdin and prints one JSON response line.
- **Valid actions**:
  - `{"action": "replicate", "x": 0..7, "y": 0..7}` (cost 3 PSA)
  - `{"action": "protect", "x": 0..7, "y": 0..7}` (cost 4 PSA; canopy/old_growth only)
  - `{"action": "open_commons", "x": 0..7, "y": 0..7}` (cost 5 PSA; non-logged tiles)
  - `{"action": "quarantine", "x": 0..7, "y": 0..7}` (cost 2 PSA; logged tiles; earns levy bounty)
  - `{"action": "set_levy", "rate": 0.0..10.0}` (cost 0; default 3.5%)
  - `{"action": "step"}` (advance one year)
  - `{"action": "state"}` (return full board state)
  - `{"action": "quit"}` (exit cleanly)
