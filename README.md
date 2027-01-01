# open-forensics

A small, free tool that screens one paper and writes a plain-language report. Give it a PDF, a DOI, an arXiv id or a PMC id, and it checks a few things that are easy to check automatically.

> **Flags to check, not accusations.** A flag can be a typo, rounding, a one-tailed test, a corrected p-value, or a text-extraction glitch. Only a person reading the paper, and ideally its data, can decide what a flag means.

## Quickstart

```bash
git clone https://github.com/0xjitsu/open-forensics.git
cd open-forensics
pip install -r requirements.txt          # scipy
python3 scripts/get_retraction_watch.py  # optional: local copy of the Retraction Watch database
./check 10.3389/fpsyg.2023.1106571
```

You also need `pdftotext` from poppler-utils for PDF input (`apt install poppler-utils`, or `brew install poppler`).

The report is saved to `reports/<id>.md`, with the evidence in `reports/<id>.json`.

Other inputs work the same way:

```bash
./check paper.pdf
./check PMC10495583
./check 1706.03762
```

## What each check catches

| Check | What it looks for |
|---|---|
| Retraction and notice lookup | Retractions, expressions of concern and corrections, from the Retraction Watch database and Crossref |
| Statistics consistency (statcheck-style) | Reported p-values that do not match the reported t, F, r, chi-square or z, written in APA style |
| GRIM | Means of whole-number data (such as 1-5 ratings) that are impossible for the given sample size |
| Tortured phrases | Odd paraphrases such as "profound neural organization" for "deep neural network", a known sign of disguised copied text |
| PubPeer | A link to the public PubPeer search for the DOI (comments are not counted automatically, because PubPeer's lookup API needs a registered key) |

The statistics check separates results that match, small rounding differences, p-values that look adjusted for multiple comparisons (only when the paper says it adjusted them, for example with Bonferroni), and results that do not match.

## Sample reports

- [A paper retracted for data problems](reports/samples/retracted_CRAVE_10.3389_fpsyg.2023.1106571.md). The lookup finds the retraction. The statistics in the text still check out, which shows that a clean statistics screen does not prove the data are sound.
- [A paper with no retraction](reports/samples/not_retracted_effort_10.3389_fpsyg.2022.974172.md). Most of its 164 results match, many are adjusted follow-up tests, and 2 report p < 0.001 where the recomputed p is about 0.02 and 0.03. Those 2 are flags to check by hand.

## Limits

- Only statistics written in APA style in the text are read. Tables and figures are not.
- GRIM guesses the sample size from the nearest "N =" in the text, so the pairing can be wrong.
- There is no image-duplication check yet.
- It cannot see duplicated rows or missing values inside data files.
- No notice found does not mean a paper is sound.

## Tests

```bash
python3 -m unittest discover -s tests -v
```

## Data and credits

This tool stands on open work by others. Thank you for sharing it.

- [statcheck](https://github.com/MicheleNuijten/statcheck) by Michèle Nuijten and colleagues, the "spellchecker for statistics" that inspired the p-value check. This repo uses its own small reimplementation, not the statcheck package.
- [scrutiny](https://github.com/lhdjung/scrutiny) by Lukas Jung, which implements the [GRIM test](https://peerj.com/preprints/2064/) of Brown and Heathers.
- [Problematic Paper Screener](https://www.irit.fr/~Guillaume.Cabanac/problematic-paper-screener/) by Guillaume Cabanac, Cyril Labbé and Alexander Magazinov, source of the tortured-phrase list (CC BY 4.0), used here via the snapshot bundled in [torturedcheck](https://github.com/giladfeldman/torturedcheck).
- [Retraction Watch database](https://gitlab.com/crossref/retraction-watch-data), made openly available by Crossref, and the [Crossref REST API](https://api.crossref.org).
- [PubPeer](https://pubpeer.com), for post-publication comments.
- Full texts come from [Europe PMC](https://europepmc.org) and open-access copies found through [OpenAlex](https://openalex.org).

The Retraction Watch CSV is downloaded by the script above and is not stored in this repo. The bundled tortured-phrase list keeps its CC BY 4.0 attribution in `data/tortured-phrases.json`.

More background: [fact-check notes](FACTCHECK.md) and [a map of open forensics tools](TOOLS.md).

## License

Code: [MIT](LICENSE), copyright 2027 Berna Misa. The tortured-phrase list stays under CC BY 4.0.
