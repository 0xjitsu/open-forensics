# open-forensics

**New here? [Play with it](PLAY.md)** — a simple guide to all three games. Agents can start with [AGENTS.md](AGENTS.md) or [llms.txt](llms.txt).

Open-source research forensics: from one-command paper screening (v1) to **Red Queen co-evolution**, **Sonoluminescence forensics**, and a **Scientific Senescence Aging Clock** (v2).

> **Flags to check, not accusations.** Every output is an automatic screening signal, never proof of misconduct.

## Three Pillars of v2

1. **Red Queen Arms Race (Virus vs Antivirus)** — 8 evolvable dataset-fabrication strategies (random uniform, Benford-breaking, copy-paste jitter, digit preference, Carlisle SD-too-small, GRIM-violating, brittle p-hacking, and LLM-style over-smoothed synthetic data) co-evolve via genetic algorithm against an adaptive 7-detector ensemble over 20 generations, calibrated on real public datasets (Data Colada #109, Carlisle's Saitoh trials, Palmer Penguins).
2. **Sonoluminescence Forensics** — Drives a dataset with controlled pressure waves (rising-intensity subsampling, jackknife, and micro-jitter sweeps) and measures its **cavitation collapse flash** and **FFT spectral flash**. Brittle or over-smoothed fabricated data snaps abruptly at a characteristic threshold; real data degrades gracefully. Tested honestly by ablation inside the arms race.
3. **Scientific Senescence & Aging Clock** — Models how findings age using real open data: FORRT FLORA (2,624 replication pairs), COS RPP (87 effect-size pairs), Crossref Retraction Watch (69,621 retractions), and OpenAlex year-by-year citations (zombie-citation half-life). Computes a per-paper **Biological Age vs Chronological Age**.

## Quickstart

```bash
# v1: screen one paper
./check 10.3389/fpsyg.2023.1106571

# v2: reproduce the full arms-race, sonoluminescence, and senescence benchmarks
pip install -r requirements-lock.txt
python3 scripts/download_v2_data.py && make reproduce
```

See [VALIDATION.md](VALIDATION.md) for how to verify every number and submit a forger or detector to `leaderboard/`.

## Credits & Open Data

- [statcheck](https://github.com/MicheleNuijten/statcheck) (Nuijten et al.)
- [scrutiny](https://github.com/lhdjung/scrutiny) (Lukas Jung) & GRIM/GRIMMER/SPRITE (Brown, Heathers, Anaya)
- [Carlisle (2017) *Anaesthesia*](https://cran.r-project.org/package=simdistr) & [Data Colada #109](https://github.com/steveharoz/data_colada_109)
- [Problematic Paper Screener](https://www.irit.fr/~Guillaume.Cabanac/problematic-paper-screener/) & [torturedcheck](https://github.com/giladfeldman/torturedcheck)
- [FORRT FLORA](https://github.com/forrtproject/FReD-data), [COS RPP](https://github.com/CenterForOpenScience/rpp), [Retraction Watch / Crossref](https://gitlab.com/crossref/retraction-watch-data), [OpenAlex](https://openalex.org), [PubPeer](https://pubpeer.com), and [Palmer Penguins](https://github.com/mwaskom/seaborn-data).

## License

Code: [MIT](LICENSE), copyright 2027 Berna Misa. Third-party datasets retain their original licenses.
