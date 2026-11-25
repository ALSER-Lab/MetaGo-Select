"""Compare three ways of choosing what to search first, on the same questions and the same catalog.

  current  the app's real query (balanced + complete genomes)
  formula  keep everything, best genome per species first, species with symptom evidence first
  claude   rankings made by isolated Claude sessions through the MCP server (no repo or answer-key access)

A species counts as found at N if one of the first N genomes belongs to it. Run from Backend's environment:
  cd Backend && METADATA_DATABASE_PATH=$PWD/data/metago_demo.duckdb uv run python ../mcp_server/eval/compare.py RUNS_DIR METAGO_HOME OUT.json
"""
import json
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACKEND = HERE.parents[1] / "Backend"
sys.path.insert(0, str(BACKEND))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")
import django

django.setup()
import duckdb

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService

CUTOFFS = (10, 20, 50, 100)
FORMULA = """
WITH g AS (SELECT split_part(scientific_name,' ',1)||' '||split_part(scientific_name,' ',2) sp, assembly, official_reference o,
  reference_suitability_score r, CASE level WHEN 'Complete Genome' THEN 0 WHEN 'Chromosome' THEN 1 WHEN 'Scaffold' THEN 2 ELSE 3 END lv,
  CASE WHEN lower(coalesce(symptoms,'')) LIKE $t OR lower(coalesce(diseases,'')) LIKE $t
       THEN CASE evidence_scope WHEN 'direct_assembly' THEN 2 WHEN 'species_inference' THEN 1 ELSE 0 END ELSE 0 END ev FROM genome_metadata),
s AS (SELECT *, row_number() OVER (PARTITION BY sp ORDER BY lv, o DESC, r DESC, assembly) k, max(ev) OVER (PARTITION BY sp) sev,
  max(r) OVER (PARTITION BY sp) sr, sum(CASE WHEN ev=2 THEN 1 ELSE 0 END) OVER (PARTITION BY sp) nd FROM g)
SELECT sp FROM s ORDER BY k, (sev>0) DESC, nd DESC, sr DESC, sp LIMIT 1000"""


def species(name):
    return " ".join((name or "").replace("[", "").replace("]", "").split()[:2])


def main(runs, home, out):
    con = duckdb.connect(str(MetadataQueryService.database_path()), read_only=True)
    old = json.loads((BACKEND / "scripts/recall_species_cases.json").read_text())["cases"]
    new = json.loads((HERE / "new_cases.json").read_text())["cases"]
    cases = [{**c, "id": c["symptom"].replace(" ", "-"), "set": "original 8"} for c in old] + [{**c, "set": "new 4"} for c in new]
    rows, totals, cost = [], {}, 0
    for case in cases:
        here = {s: con.execute("SELECT count(*) FROM genome_metadata WHERE scientific_name LIKE ?", [s + "%"]).fetchone()[0] for s in case["expected_species"]}
        expected = [s for s in here if here[s]]
        sql, params = MetadataQueryService.build_query({**DEFAULT_FILTERS, "symptoms": [case["symptom"]], "levels": ["Complete Genome"], "max_results": 1000})
        lists = {"current": [species(r[1]) for r in con.execute(sql, params).fetchall()],
                 "formula": [r[0] for r in con.execute(FORMULA, {"t": f"%{case['symptom']}%"}).fetchall()]}
        run = json.loads((Path(runs) / f"{case['id']}.json").read_text())
        run = run if isinstance(run, dict) else run[-1]
        cost += run.get("total_cost_usd") or 0
        found = re.findall(r"RANKING_ID:\W*([0-9a-f]{12})", run.get("result") or "")
        item = {"id": case["id"], "set": case["set"], "expected": expected, "not_in_catalog": [s for s in here if not here[s]], "turns": run.get("num_turns")}
        if found:
            folder = Path(home) / "rankings" / found[-1]
            saved = json.loads((folder / "recipe.json").read_text())
            limits = [t["per_group"] for t in saved["recipe"]["tiers"]] + [saved["recipe"]["rest_per_group"]]
            pick = " ".join(f"WHEN {i + 1} THEN {n}" for i, n in enumerate(limits))
            ranked = con.execute(f"SELECT group_name, tier FROM '{folder / 'ranking.parquet'}' WHERE in_group <= CASE tier {pick} END ORDER BY position").fetchall()
            lists["claude"] = [species(r[0]) for r in ranked]
            tier1 = [species(r[0]) for r in ranked if r[1] == 1]
            item["claude_tier1"] = {"species": len(set(tier1)), "genomes": len(tier1), "found": [e for e in expected if e in tier1],
                                    "missed": [e for e in expected if e not in tier1]}
            # Same genomes but one per species first, to separate species judgement from how many copies were chosen.
            lists["claude_species_order"] = list(dict.fromkeys(lists["claude"]))
        else:
            lists["claude"] = lists["claude_species_order"] = []
            item["claude_failed"] = run.get("subtype")
        lists["formula_species_order"] = list(dict.fromkeys(lists["formula"]))
        lists["current_species_order"] = list(dict.fromkeys(lists["current"]))
        for method, ranking in lists.items():
            for n in CUTOFFS:
                hit = [e for e in expected if e in ranking[:n]]
                item.setdefault("found", {}).setdefault(method, {})[n] = len(hit)
                for label in (case["set"], "all 12"):
                    slot = totals.setdefault(label, {}).setdefault(method, {}).setdefault(n, [0, 0])
                    slot[0] += len(hit)
                    slot[1] += len(expected)
        rows.append(item)
    Path(out).write_text(json.dumps({"totals": totals, "cases": rows}, indent=1) + "\n")
    for label, methods in totals.items():
        print(f"\n{label}")
        for method, values in methods.items():
            print(f"  {method:<23}" + "  ".join(f"@{n}: {a}/{b}" for n, (a, b) in values.items()))
    print()
    for r in rows:
        print(r["id"], "expected", len(r["expected"]), r.get("claude_tier1") or r.get("claude_failed"), "absent:", r["not_in_catalog"], "turns", r["turns"])
    print(f"list-price cost ${cost:.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:4])
