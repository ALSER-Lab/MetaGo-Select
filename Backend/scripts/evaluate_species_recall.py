#!/usr/bin/env python3
"""Species-level Recall@N: when you search for a symptom, do the well-known causes show up near the top?

For each symptom in recall_species_cases.json and each evidence mode (strict / balanced / broad),
run the app's real query (MetadataQueryService) and check which expected species appear among the
top N ranked genomes. Species absent from the whole catalog are reported and excluded from scoring.

Usage:
  cd Backend
  METADATA_DATABASE_PATH=$PWD/data/metago_demo.duckdb uv run python scripts/evaluate_species_recall.py
"""

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")

import django

django.setup()

import duckdb

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService

SCRIPT_DIR = Path(__file__).resolve().parent


def species_of(name: str) -> str:
    return " ".join(name.split()[:2])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=SCRIPT_DIR / "recall_species_cases.json")
    parser.add_argument("--output", type=Path, default=SCRIPT_DIR / "recall_species_results.json")
    parser.add_argument("--cutoffs", default="10,100,1000")
    args = parser.parse_args()
    cutoffs = sorted(int(c) for c in args.cutoffs.split(","))
    cases = json.loads(args.cases.read_text())["cases"]

    with duckdb.connect(str(MetadataQueryService.database_path()), read_only=True) as con:
        def in_catalog(species):
            return con.execute("SELECT count(*) FROM assemblies WHERE scientific_name LIKE ?", [species + "%"]).fetchone()[0] > 0
        catalog = {s: in_catalog(s) for case in cases for s in case["expected_species"]}

    results, totals = [], {mode: {c: [0, 0] for c in cutoffs} for mode in ("strict", "balanced", "broad")}
    full_totals = {mode: [0, 0, []] for mode in ("strict", "balanced", "broad")}
    for case in cases:
        expected = [s for s in case["expected_species"] if catalog[s]]
        missing = [s for s in case["expected_species"] if not catalog[s]]
        for mode in ("strict", "balanced", "broad"):
            filters = {**DEFAULT_FILTERS, "symptoms": [case["symptom"]], "confidence_mode": mode, "max_results": max(cutoffs)}
            rows, total, ms = MetadataQueryService.execute(filters)
            ranked_species = [species_of(r["scientific_name"]) for r in rows]
            # Full exported library: every matching genome, not just the top N. This is what a
            # downstream genome matcher would search, so "kept" here is the recall that matters.
            count_sql, count_params = MetadataQueryService.build_query(filters, count=True)
            species_sql = count_sql.replace(
                "SELECT count(*)",
                "SELECT DISTINCT split_part(scientific_name, ' ', 1) || ' ' || split_part(scientific_name, ' ', 2)", 1,
            )
            with duckdb.connect(str(MetadataQueryService.database_path()), read_only=True) as con:
                library_species = {row[0] for row in con.execute(species_sql, count_params).fetchall()}
                catalog_size = con.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
            kept = [s for s in expected if s in library_species]
            full_totals[mode][0] += len(kept)
            full_totals[mode][1] += len(expected)
            full_totals[mode][2].append(total / catalog_size)
            recall = {}
            for cutoff in cutoffs:
                top = set(ranked_species[:cutoff])
                found = [s for s in expected if s in top]
                recall[str(cutoff)] = {"found": found, "recall": round(len(found) / len(expected), 3) if expected else None}
                totals[mode][cutoff][0] += len(found)
                totals[mode][cutoff][1] += len(expected)
            results.append({
                "symptom": case["symptom"], "mode": mode, "matches": total, "query_ms": round(ms),
                "expected_in_catalog": expected, "expected_not_in_catalog": missing,
                "recall_at": recall,
                "full_library": {"genomes": total, "share_of_catalog": round(total / catalog_size, 4),
                                 "kept": kept, "kept_recall": round(len(kept) / len(expected), 3) if expected else None},
                "top10_species": Counter(ranked_species[:100]).most_common(10),
            })
            line = " · ".join(f"@{c}: {len(recall[str(c)]['found'])}/{len(expected)}" for c in cutoffs)
            print(f"{case['symptom']:<15} {mode:<9} {total:>9,} matches ({total / catalog_size:6.1%} of catalog) "
                  f"kept {len(kept)}/{len(expected)}  {line}", flush=True)

    summary = {
        mode: {str(c): {"found": f, "expected": e, "recall": round(f / e, 3) if e else None} for c, (f, e) in per.items()}
        for mode, per in totals.items()
    }
    full_summary = {
        mode: {"kept": k, "expected": e, "kept_recall": round(k / e, 3) if e else None,
               "median_share_of_catalog": round(sorted(shares)[len(shares) // 2], 4) if shares else None}
        for mode, (k, e, shares) in full_totals.items()
    }
    args.output.write_text(json.dumps(
        {"summary_micro_recall": summary, "summary_full_library": full_summary, "results": results}, indent=2) + "\n")
    print("\nFull exported library (all matches) per mode:")
    for mode, v in full_summary.items():
        print(f"  {mode:<9} keeps {v['kept']}/{v['expected']} ({v['kept_recall']:.0%}) of the right species · "
              f"median library size {v['median_share_of_catalog']:.1%} of the catalog")
    print("\nOverall (all symptoms pooled):")
    for mode, per in summary.items():
        print(f"  {mode:<9} " + " · ".join(f"Recall@{c} {v['found']}/{v['expected']} ({v['recall']:.0%})" for c, v in per.items()))
    print(f"\nFull results: {args.output}")


if __name__ == "__main__":
    main()
