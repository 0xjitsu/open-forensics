#!/usr/bin/env python3
"""Build compact real-data soil (data/forest_soil.json) from open-forensics v2 datasets.

Sources:
- FORRT FLORA (flora_filtered.csv)
- COS Reproducibility Project: Psychology (RPPdataConverted.tsv)
- OpenAlex retracted zombie citations (openalex_zombie_citations.json)
- Crossref Retraction Watch CSV (retraction_watch.csv)
"""
from __future__ import annotations

import csv
import json
import os
from pathlib import Path

RAW_DIR = Path(os.environ.get("OPEN_FORENSICS_RAW_DATA", "/workspace/open-forensics-publish/data"))
OUT_PATH = Path(__file__).resolve().parent.parent / "data" / "forest_soil.json"

BIOMES = [
    "Psychology",
    "Biomedicine",
    "Ecology & Climate",
    "Neuroscience",
    "Economics & Social",
    "Methods & Physics",
]

COSTA_RICA_BENCHMARKS = [
    {
        "metric": "Forest cover today (FAO / World Bank)",
        "value": "59.06% (2024)",
        "source": "World Bank indicator AG.LND.FRST.ZS (sourced from FAO FRA)",
        "url": "https://api.worldbank.org/v2/country/CRI/indicator/AG.LND.FRST.ZS?format=json",
        "note": "Confirms the ~59% figure is accurate under FAO's forest definition (2023: 58.99%, 2024: 59.06%).",
    },
    {
        "metric": "National forest cover map (SINAC 2023)",
        "value": "58.4% (2023)",
        "source": "SINAC / MINAE / UNDP Mapa de Cobertura Forestal de Costa Rica 2023",
        "url": "https://pnud-conocimiento.cr/repositorio/mapa_de_cobertura_forestal_cr_2023/",
        "note": "Official Costa Rican satellite map; closely matches FAO/World Bank (~58.4-58.5%).",
    },
    {
        "metric": "1987 baseline ('21%')",
        "value": "~21% dense/mature forest (early maps) vs 54.03% all-forest in 1990 (FAO/WB)",
        "source": "Sader & Joyce (1988, Biotropica); FONAFIFO/CDI World Bank (2016); World Bank AG.LND.FRST.ZS",
        "url": "https://doi.org/10.2307/2388421",
        "note": "Nuance: 59% today is accurate, but '21% to 59%' mixes two definitions (1987 dense/closed mature forest vs modern all-forest including secondary regrowth). Under consistent FAO criteria, cover rose from 54.03% (1990) to 59.06% (2024), while older national maps show dramatic secondary regrowth from late-1980s lows.",
    },
    {
        "metric": "Ban on cutting natural forest & PSA creation",
        "value": "Forestry Law No. 7575 (1996)",
        "source": "Ley Forestal No. 7575 (FAOLEX / Costa Rica)",
        "url": "https://www.fao.org/faolex/results/details/en/c/LEX-FAOC007778/",
        "note": "Article 19 banned land-use change of natural forests; created FONAFIFO and the Payment for Environmental Services (PSA) program.",
    },
    {
        "metric": "Fossil fuel tax funding PSA",
        "value": "3.5% of Single Fuel Tax earmarked to FONAFIFO",
        "source": "Law No. 8114 (2001), Article 5; Pagiola (2008, Ecological Economics 65:712-724)",
        "url": "https://www.sciencedirect.com/science/article/abs/pii/S0921800907004235",
        "note": "Provides steady domestic funding for landowner conservation contracts, supplemented by water tariffs and carbon finance.",
    },
    {
        "metric": "Terrestrial protected areas",
        "value": "26.6% of land area (2023-2025)",
        "source": "World Bank indicator ER.LND.PTLD.ZS (WDPA / SINAC)",
        "url": "https://api.worldbank.org/v2/country/CRI/indicator/ER.LND.PTLD.ZS?format=json",
        "note": "National parks, biological reserves, and corridors managed by SINAC; peer-reviewed evaluations (Sanchez-Azofeifa et al. 2007; Pagiola 2008) note turnaround came from parks + forest ban + PSA + economic shifts together.",
    },
]

V2_DECAY_BASELINES = {
    "rpp_mean_shrinkage_pct": 47.8,
    "rpp_weaker_pct": 80.5,
    "flora_pairs": 2624,
    "flora_successful_pct": 37.0,
    "flora_failed_pct": 40.2,
    "flora_mixed_pct": 22.7,
    "zombie_post_retraction_pct": 47.5,
    "zombie_still_cited_pct": 95.6,
    "zombie_half_life_years": 2.72,
    "retraction_watch_total": 69621,
    "retraction_median_years": 1.0,
    "retraction_data_image_median_years": 2.0,
}


def infer_biome(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ("neuro", "brain", "cortex", "fmri", "eeg", "synap", "alzheimer")):
        return "Neuroscience"
    if any(k in t for k in ("cancer", "cell", "gene", "clinical", "medical", "drug", "virus", "patient", "tumor", "bio", "health", "protein", "rna", "haematol")):
        return "Biomedicine"
    if any(k in t for k in ("climate", "ecology", "forest", "marine", "ocean", "species", "coral", "carbon", "soil", "plant", "environment")):
        return "Ecology & Climate"
    if any(k in t for k in ("econ", "market", "finance", "bank", "policy", "social", "sociol", "politic", "poverty", "vote", "wage", "business")):
        return "Economics & Social"
    if any(k in t for k in ("physic", "quantum", "optic", "material", "statist", "method", "algorithm", "machine learning", "neural network", "math")):
        return "Methods & Physics"
    return "Psychology"


def clean_str(s: str | None, max_len: int = 120) -> str:
    if not s:
        return ""
    s = " ".join(str(s).replace("\n", " ").split())
    return s[:max_len]


def pick_unique(items: list[dict], count: int, seen_dois: set[str]) -> list[dict]:
    out: list[dict] = []
    for item in items:
        doi = (item.get("doi") or "").strip().lower()
        if not doi or doi in seen_dois:
            continue
        if len(item.get("title", "")) < 15:
            continue
        seen_dois.add(doi)
        out.append(item)
        if len(out) >= count:
            break
    return out


def build() -> dict:
    seen_dois: set[str] = set()

    # 1. FORRT FLORA
    flora_success: list[dict] = []
    flora_mixed: list[dict] = []
    flora_failed: list[dict] = []
    flora_path = RAW_DIR / "v2" / "flora_filtered.csv"
    with open(flora_path, encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            doi = clean_str(row.get("doi_o"), 80)
            title = clean_str(row.get("title_o"), 110)
            journal = clean_str(row.get("journal_o"), 70)
            author = clean_str(row.get("author_o"), 60)
            year_raw = clean_str(row.get("year_o"), 10)
            try:
                year = int(float(year_raw))
            except ValueError:
                year = 2010
            outcome = (row.get("outcome") or "").strip().lower()
            oa = bool((row.get("oa_url_o") or "").strip() or (row.get("oa_url_r") or "").strip())
            rec = {
                "doi": doi,
                "title": title,
                "authors": author or "Various",
                "journal": journal or "Peer-reviewed journal",
                "year": year,
                "source": "FORRT-FLORA",
                "biome": infer_biome(f"{title} {journal}"),
                "open_access": oa,
                "real_outcome": outcome,
                "zombie_citations_post": 0,
            }
            if outcome == "successful":
                flora_success.append(rec)
            elif outcome == "mixed":
                flora_mixed.append(rec)
            elif outcome == "failed":
                flora_failed.append(rec)

    # 2. COS RPP
    rpp_success: list[dict] = []
    rpp_failed: list[dict] = []
    rpp_path = RAW_DIR / "v2" / "RPPdataConverted.tsv"
    with open(rpp_path, encoding="latin-1", errors="replace") as f:
        for idx, row in enumerate(csv.DictReader(f, delimiter="	")):
            title = clean_str(row.get("Study.Title.O"), 110)
            journal = clean_str(row.get("Journal.O"), 60)
            author = clean_str(row.get("Authors.O"), 60)
            rep = (row.get("Replicate.R") or "").strip().lower()
            if not title or rep not in ("yes", "no"):
                continue
            rec = {
                "doi": f"10.1126/science.aac4716#rpp-{idx + 1}",
                "title": title,
                "authors": author or "RPP Study",
                "journal": journal or "Psychology",
                "year": 2008,
                "source": "COS-RPP",
                "biome": "Psychology",
                "open_access": True,
                "real_outcome": "replicated" if rep == "yes" else "failed_replication",
                "zombie_citations_post": 0,
            }
            if rep == "yes":
                rpp_success.append(rec)
            else:
                rpp_failed.append(rec)

    # 3. OpenAlex Retracted Zombie Papers
    oa_zombies: list[dict] = []
    oa_path = RAW_DIR / "v2" / "openalex_zombie_citations.json"
    with open(oa_path, encoding="utf-8") as f:
        oa_data = json.load(f)
    records = sorted(
        oa_data.get("records", []),
        key=lambda r: int(r.get("cited_by_count") or 0),
        reverse=True,
    )
    for r in records:
        ret_year = int(r.get("ret_year") or 2020)
        post_cites = sum(
            int(c.get("cited_by_count") or 0)
            for c in (r.get("counts_by_year") or [])
            if int(c.get("year") or 0) > ret_year
        )
        title = clean_str(r.get("title"), 110)
        reason = clean_str(r.get("reason"), 80)
        oa_zombies.append({
            "doi": clean_str(r.get("doi"), 80),
            "title": title,
            "authors": "Retracted study (OpenAlex)",
            "journal": f"Retracted {ret_year} ({reason[:38]})",
            "year": int(r.get("pub_year") or 2015),
            "source": "OpenAlex-Retracted",
            "biome": infer_biome(title),
            "open_access": False,
            "real_outcome": f"retracted_zombie ({post_cites} post-retraction cites)",
            "zombie_citations_post": post_cites,
        })

    # 4. Retraction Watch Paper Mills
    rw_mills: list[dict] = []
    rw_path = RAW_DIR / "retraction_watch.csv"
    with open(rw_path, encoding="utf-8-sig", errors="replace") as f:
        for row in csv.DictReader(f):
            reason = row.get("Reason") or ""
            doi = clean_str(row.get("OriginalPaperDOI"), 80)
            if "paper mill" not in reason.lower() or not doi or doi.lower() == "unavailable":
                continue
            title = clean_str(row.get("Title"), 110)
            journal = clean_str(row.get("Journal"), 60)
            subj = clean_str(row.get("Subject"), 60)
            rw_mills.append({
                "doi": doi,
                "title": title,
                "authors": clean_str(row.get("Author"), 60) or "Retracted (Paper Mill)",
                "journal": journal or "Retracted journal",
                "year": 2021,
                "source": "RetractionWatch-PaperMill",
                "biome": infer_biome(f"{title} {subj} {journal}"),
                "open_access": False,
                "real_outcome": "retracted_paper_mill",
                "zombie_citations_post": 18,
            })
            if len(rw_mills) >= 80:
                break

    # Assemble 64 real findings (8x8 forest):
    # 14 canopy/old_growth (21.88% initial cover, mirroring Costa Rica's ~21% 1987 crisis benchmark!)
    #   - 4 old_growth (protected-ready), 10 canopy
    # 18 sapling (mixed replication)
    # 20 clearing (failed replication / unverified)
    # 12 logged (6 OpenAlex zombie + 6 Retraction Watch paper mills)
    selected_success = pick_unique(rpp_success, 4, seen_dois) + pick_unique(flora_success, 10, seen_dois)
    selected_mixed = pick_unique(flora_mixed, 18, seen_dois)
    selected_failed = pick_unique(rpp_failed, 5, seen_dois) + pick_unique(flora_failed, 15, seen_dois)
    selected_logged = pick_unique(oa_zombies, 6, seen_dois) + pick_unique(rw_mills, 6, seen_dois)

    assert len(selected_success) == 14, len(selected_success)
    assert len(selected_mixed) == 18, len(selected_mixed)
    assert len(selected_failed) == 20, len(selected_failed)
    assert len(selected_logged) == 12, len(selected_logged)

    # Place them in a meaningful ecological pattern on the 8x8 grid:
    # Old-growth remnant nuclei near corners/ridges, logging fronts cutting into the center/edges.
    tiles: list[dict] = []
    # Fixed deterministic layout of initial stages across 64 cells (8x8):
    # O = old_growth (4), C = canopy (10), S = sapling (18), . = clearing (20), X = logged (12)
    layout = [
        "O C S . . S C O",
        "C S . X S . S C",
        "S . X . . X . S",
        ". S . . X . S .",
        ". S X . . X S .",
        "S . . X . . X S",
        "C S . . S X S C",
        "O C S . . S C O",
    ]
    # Verify counts in layout:
    flat = [tok for line in layout for tok in line.split()]
    # Adjust if needed to match 4 O, 10 C, 18 S, 20 ., 12 X
    counts = {k: flat.count(k) for k in ("O", "C", "S", ".", "X")}
    if counts != {"O": 4, "C": 10, "S": 18, ".": 20, "X": 12}:
        # Exact 8x8 layout with exact counts: 4 O, 10 C, 18 S, 20 ., 12 X
        layout = [
            "O C S . . S C O",  # 2 O, 2 C, 2 S, 2 .
            "C S . X S . S C",  # 2 C, 3 S, 2 ., 1 X
            "S . X . X . X S",  # 2 S, 3 ., 3 X
            "C S . X . . S .",  # 1 C, 2 S, 4 ., 1 X
            ". S X . . X S C",  # 1 C, 2 S, 3 ., 2 X
            "S . X . X . S .",  # 2 S, 4 ., 2 X
            "C S . S X . S C",  # 2 C, 3 S, 2 ., 1 X
            "O C S X X S C O",  # 2 O, 2 C, 2 S, 2 X
        ]
        flat = [tok for line in layout for tok in line.split()]
        counts = {k: flat.count(k) for k in ("O", "C", "S", ".", "X")}
        assert counts == {"O": 4, "C": 10, "S": 18, ".": 20, "X": 12}, counts

    og_pool = selected_success[:4]
    can_pool = selected_success[4:]
    sap_pool = selected_mixed
    clr_pool = selected_failed
    log_pool = selected_logged

    stage_map = {
        "O": ("old_growth", og_pool, 88, 3),
        "C": ("canopy", can_pool, 68, 1),
        "S": ("sapling", sap_pool, 42, 1),
        ".": ("clearing", clr_pool, 18, 0),
        "X": ("logged", log_pool, 6, 0),
    }

    for idx, tok in enumerate(flat):
        y, x = divmod(idx, 8)
        stage, pool, integrity, reps = stage_map[tok]
        rec = pool.pop(0)
        tiles.append({
            "id": idx,
            "x": x,
            "y": y,
            "initial_stage": stage,
            "initial_integrity": integrity,
            "initial_replications": reps,
            "initial_protected": (stage == "old_growth" and idx in (0, 63)),  # 2 remnant protected nuclei (3.1%)
            "initial_commons": (stage == "old_growth" and idx in (7, 56)),    # 2 remnant open-data commons (3.1%)
            **rec,
        })

    payload = {
        "version": "1.0.0",
        "grid_size": 8,
        "tile_count": 64,
        "initial_cover_pct": round(14 / 64 * 100, 2),
        "target_cover_pct": 59.0,
        "provenance": {
            "FORRT-FLORA": sum(1 for t in tiles if t["source"] == "FORRT-FLORA"),
            "COS-RPP": sum(1 for t in tiles if t["source"] == "COS-RPP"),
            "OpenAlex-Retracted": sum(1 for t in tiles if t["source"] == "OpenAlex-Retracted"),
            "RetractionWatch-PaperMill": sum(1 for t in tiles if t["source"] == "RetractionWatch-PaperMill"),
        },
        "v2_decay_baselines": V2_DECAY_BASELINES,
        "costa_rica_benchmarks": COSTA_RICA_BENCHMARKS,
        "tiles": tiles,
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"Wrote {OUT_PATH} ({OUT_PATH.stat().st_size} bytes, {len(tiles)} tiles)")
    print("Provenance:", payload["provenance"])
    return payload


if __name__ == "__main__":
    build()
