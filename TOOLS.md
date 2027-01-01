# Open tools for paper and data forensics (checked 1 Jan 2027)

| Tool | What it catches | License | How easy | Last update | URL |
|---|---|---|---|---|---|
| statcheck | p-values that don't match the reported t, F, r, chi-square, z | GPL-3 | R package, one function; reads PDFs | v1.6.1, 26 Oct 2026 | https://github.com/MicheleNuijten/statcheck |
| scrutiny (GRIM, GRIMMER) | impossible means (GRIM) and SDs (GRIMMER) for whole-number data | other (see repo) | R package | pushed 31 Dec 2026 | https://github.com/lhdjung/scrutiny |
| rsprite2 (SPRITE, GRIM, GRIMMER) | impossible mean/SD/range combinations; reconstructs possible data | CRAN package | R package | v0.2.1 | https://cran.r-project.org/package=rsprite2 |
| zcurve | expected discovery and replicability rates across a set of studies | GPL-3 | R package | v2.6.0, 1 Dec 2026 | https://github.com/FBartos/zcurve |
| p-checker (p-curve, R-index, TIVA) | evidential value across a set of significant results | GPL-2.0 | Shiny app source | 23 Sep 2024 | https://github.com/nicebread/p-checker |
| Problematic Paper Screener | tortured phrases, feet of clay (cites retracted work), suspect gene names, tortured acronyms | web service; phrase list CC BY 4.0 | website, screens indexed literature, no upload | list updated 6 Mar 2026 | https://www.irit.fr/~Guillaume.Cabanac/problematic-paper-screener/ |
| torturedcheck | same tortured-phrase list, runnable locally | AGPL-3.0 (list CC BY 4.0) | npm/TypeScript library | pushed 23 Dec 2026 | https://github.com/giladfeldman/torturedcheck |
| Retraction Watch database (via Crossref) | retractions, expressions of concern, corrections, reasons | public dataset | CSV download or Crossref API | updated 31 Dec 2026 | https://gitlab.com/crossref/retraction-watch-data |
| PubPeer | post-publication comments and image concerns from readers | website; API by registered key | browser extension or search | live | https://pubpeer.com |
| DeepChecker | duplicate / similar images | MIT | Python, research code | 29 May 2025 | https://github.com/mugpeng/DeepChecker |
| Rosette | image manipulation, statistical anomalies, figure duplication | MIT | Python | 21 Feb 2026 | https://github.com/i-norden/rosette |
| scientific-paper-audit | local-first screening: deterministic statistical checks, CLI, GUI, LLM audit skill | MIT | Python CLI | created 30 Dec 2026 | https://github.com/theinvestmentbankr/scientific-paper-audit |
| ImageTwin | duplicated or manipulated figures, cross-paper reuse | proprietary, paid | web app | live | https://imagetwin.ai |
| ResearchHub biomedical audit call | funds AI audits plus expert verification | funding programme | apply with a proposal | open, $17,198 of $100k on 1 Jan 2027 | https://researchhub.com/audit |

Image duplication: no mature, widely used open replacement for ImageTwin was found. DeepChecker and Rosette are small research projects.
