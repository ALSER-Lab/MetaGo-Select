#!/usr/bin/env python3
"""Build the DuckDB metadata catalog from Bio-Test outputs."""

import argparse
from pathlib import Path

import duckdb


def quoted(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--enrichment", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/metago_demo.duckdb"))
    parser.add_argument("--sample", type=int, default=0, help="Keep N best assemblies; 0 keeps all")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.unlink(missing_ok=True)
    limit = f"LIMIT {args.sample}" if args.sample else ""
    with duckdb.connect(str(args.output)) as con:
        con.execute(f"""
            CREATE TABLE assemblies AS SELECT
              Assembly::VARCHAR AS assembly,
              "Scientific name"::VARCHAR AS scientific_name,
              "Species TaxID"::BIGINT AS species_tax_id,
              "Organism group"::VARCHAR AS organism_group,
              Level::VARCHAR AS level,
              reference_suitability_score::DOUBLE AS reference_suitability_score,
              reference_suitability_tier::VARCHAR AS reference_suitability_tier,
              official_reference::BOOLEAN AS official_reference,
              selection_reason::VARCHAR AS selection_reason
            FROM read_csv('{quoted(args.scores)}', header=true, all_varchar=true, quote='"', escape='"')
            ORDER BY official_reference DESC, reference_suitability_score DESC {limit}
        """)
        con.execute(f"""
            CREATE TABLE enrichment AS SELECT
              Assembly::VARCHAR AS assembly,
              eid2_human_host_evidence::BOOLEAN AS human_host_evidence,
              diseases::VARCHAR AS diseases,
              symptoms::VARCHAR AS symptoms,
              confidence_tiers::VARCHAR AS confidence_tiers
            FROM read_csv('{quoted(args.enrichment)}', header=true, all_varchar=true, quote='"', escape='"')
        """)
        con.execute("""
            CREATE TABLE genome_metadata AS
            SELECT a.*, coalesce(e.human_host_evidence, false) AS human_host_evidence,
                   e.diseases, e.symptoms, e.confidence_tiers
            FROM assemblies a LEFT JOIN enrichment e USING (assembly)
        """)
        con.execute("CREATE INDEX assembly_idx ON genome_metadata(assembly)")
        con.execute("CREATE INDEX species_idx ON genome_metadata(species_tax_id)")
        count = con.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
    print(f"Built {args.output} with {count:,} assemblies")


if __name__ == "__main__":
    main()
