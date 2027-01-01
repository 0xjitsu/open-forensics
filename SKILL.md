---
name: open-forensics
description: Check scientific papers for screening flags, run open-forensics benchmarks, and score or submit leaderboard detectors and forgers.
---

# Open Forensics

Run from the root of the open-forensics repository. Install dependencies with `python3 -m pip install -r requirements-lock.txt`. See [AGENTS.md](AGENTS.md) for all options and output fields.

## Check a paper

1. Run `./check <PDF path | DOI | arXiv id | PMC id> --json --out <temporary-directory>`.
2. Inspect `retraction.status`, `statcheck`, `grim`, `tortured`, and `info.notes`.
3. Report specific flags with their evidence. Say they are flags to check, not accusations. Do not treat missing flags as proof that a paper is correct.
4. For a numeric CSV, run `python3 -m v2.detectors --csv <file> --json`.

## Run benchmarks

`python3 scripts/download_v2_data.py --json` then `python3 -m v2.reproduce --out-dir <temporary-directory> --json`. Use `python3 -m v2.play <race|bubble|aging> --json` for a quick game without downloading data.

## Score and submit a leaderboard entry

1. Copy `leaderboard/starter.py` to `leaderboard/<unique_name>.py`. A detector defines `detect(sample) -> float` in [0, 1]; a forger defines `forge(rng) -> dict`.
2. Score locally: `python3 -m v2.score_submission --mode detector --module leaderboard.<unique_name> --json`, or use `--mode forger`. Run only trusted code.
3. Run `make test`.
4. If the user has explicitly asked to submit, fork or branch the repository, commit the entry on a new branch, push that branch, and open a pull request to `0xjitsu/open-forensics` `main` with the mode, seed, and score. Otherwise leave the entry local.
