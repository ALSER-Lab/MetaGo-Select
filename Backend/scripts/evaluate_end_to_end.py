#!/usr/bin/env python3
"""End-to-end ("execution accuracy") test of each AI model: request -> plan -> reference library.

Plan-level scoring (evaluate_planner.py) checks the settings an AI writes. This script scores the
*outcome*: the reference library the settings produce. For each request in end_to_end_cases.json
and each model, it records the library size (share of the catalog) and how many answer-key species
from recall_species_cases.json the library keeps. Only answers that came from OpenRouter count;
fallbacks and safety-guard answers are reported separately.

Usage:
  cd Backend
  METADATA_DATABASE_PATH=$PWD/data/metago_demo.duckdb uv run python scripts/evaluate_end_to_end.py \
      --models google/gemini-2.5-flash openai/gpt-4.1-mini
"""

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")

import django

django.setup()

import duckdb
from django.conf import settings

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, LLMFilterPlanner, MetadataQueryService

SCRIPT_DIR = Path(__file__).resolve().parent
SPECIES_SQL = "SELECT DISTINCT split_part(scientific_name, ' ', 1) || ' ' || split_part(scientific_name, ' ', 2)"


def library(con, filters):
    sql, params = MetadataQueryService.build_query(filters, count=True)
    size = con.execute(sql, params).fetchone()[0]
    species = {row[0] for row in con.execute(sql.replace("SELECT count(*)", SPECIES_SQL, 1), params).fetchall()}
    return size, species


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", required=True)
    parser.add_argument("--cases", type=Path, default=SCRIPT_DIR / "end_to_end_cases.json")
    parser.add_argument("--answer-key", type=Path, default=SCRIPT_DIR / "recall_species_cases.json")
    parser.add_argument("--output", type=Path, default=SCRIPT_DIR / "end_to_end_results.json")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text())["cases"]
    key = {c["symptom"]: c["expected_species"] for c in json.loads(args.answer_key.read_text())["cases"]}

    con = duckdb.connect(str(MetadataQueryService.database_path()), read_only=True)
    catalog = con.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
    in_catalog = {s: con.execute("SELECT count(*) > 0 FROM assemblies WHERE scientific_name LIKE ?", [s + "%"]).fetchone()[0]
                  for species in key.values() for s in species}

    reference = {}
    for case in cases:  # the settings a careful human would choose, for comparison
        size, species = library(con, {**DEFAULT_FILTERS, "symptoms": [case["symptom"]], "levels": ["Complete Genome"]})
        expected = [s for s in key[case["symptom"]] if in_catalog[s]]
        reference[case["symptom"]] = {"share": size / catalog, "kept": sum(s in species for s in expected), "expected": len(expected)}

    report = {"catalog_genomes": catalog, "reference_settings": "balanced + complete genomes", "models": {}}
    for model in args.models:
        settings.OPENROUTER_MODEL = model
        rows = []
        for case in cases:
            expected = [s for s in key[case["symptom"]] if in_catalog[s]]
            for style in ("explicit", "casual"):
                filters, changes, question, source = LLMFilterPlanner.plan_with_fallback({}, case[style])
                row = {"symptom": case["symptom"], "style": style, "message": case[style], "source": source,
                       "question": question, "filters": {k: filters.get(k) for k in DEFAULT_FILTERS}}
                if not source.startswith("OpenRouter"):
                    row["status"] = "fallback" if source == "deterministic fallback" else "guard"
                elif question:
                    row["status"] = "asked_question"  # no library built
                else:
                    size, species = library(con, filters)
                    row.update(status="library", genomes=size, share=size / catalog,
                               kept=[s for s in expected if s in species], expected=len(expected))
                rows.append(row)
                kept = f"{len(row.get('kept', []))}/{row.get('expected', '-')}" if row["status"] == "library" else row["status"]
                share = f"{row['share']:.2%}" if row["status"] == "library" else ""
                print(f"{model:<30} {case['symptom']:<15} {style:<8} {kept:>14} {share:>8}", flush=True)
        built = [r for r in rows if r["status"] == "library"]
        shares = sorted(r["share"] for r in built)
        report["models"][model] = {
            "requests": len(rows),
            "libraries_built": len(built),
            "asked_question": sum(r["status"] == "asked_question" for r in rows),
            "fallbacks": sum(r["status"] == "fallback" for r in rows),
            "kept": sum(len(r["kept"]) for r in built),
            "expected": sum(r["expected"] for r in built),
            "median_share": shares[len(shares) // 2] if shares else None,
            "libraries_over_10pct": sum(s > 0.10 for s in shares),
            "rows": rows,
        }
    k = sum(v["kept"] for v in reference.values()); e = sum(v["expected"] for v in reference.values())
    report["reference"] = {"kept": k, "expected": e, "median_share": sorted(v["share"] for v in reference.values())[len(reference) // 2]}
    args.output.write_text(json.dumps(report, indent=2) + "\n")

    print(f"\nReference settings (balanced + complete genomes): keeps {k}/{e} ({k/e:.0%}), median library {report['reference']['median_share']:.2%}")
    print(f"{'model':<30} {'libraries':>9} {'kept':>12} {'median size':>12} {'>10% of catalog':>16} {'asked':>6} {'fallback':>9}")
    for model, m in report["models"].items():
        kept = f"{m['kept']}/{m['expected']} ({m['kept'] / m['expected']:.0%})" if m["expected"] else "-"
        median = f"{m['median_share']:.2%}" if m["median_share"] is not None else "-"
        print(f"{model:<30} {m['libraries_built']:>4}/{m['requests']:<4} {kept:>12} {median:>12} {m['libraries_over_10pct']:>16} {m['asked_question']:>6} {m['fallbacks']:>9}")
    print(f"\nFull results: {args.output}")


if __name__ == "__main__":
    main()
