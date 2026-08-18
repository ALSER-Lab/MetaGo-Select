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
              "Species TaxID"::BIGINT AS species_tax_id,
              eid2_human_host_evidence::BOOLEAN AS human_host_evidence,
              diseases::VARCHAR AS diseases,
              symptoms::VARCHAR AS symptoms,
              confidence_tiers::VARCHAR AS confidence_tiers
            FROM read_csv('{quoted(args.enrichment)}', header=true, all_varchar=true, quote='"', escape='"')
        """)
        con.execute("""
            CREATE TABLE species_evidence AS SELECT
              species_tax_id,
              bool_or(human_host_evidence) AS human_host_evidence,
              string_agg(DISTINCT diseases, '; ') FILTER (WHERE diseases IS NOT NULL) AS diseases,
              string_agg(DISTINCT symptoms, '; ') FILTER (WHERE symptoms IS NOT NULL) AS symptoms,
              string_agg(DISTINCT confidence_tiers, '; ') FILTER (WHERE confidence_tiers IS NOT NULL) AS confidence_tiers,
              string_agg(DISTINCT assembly, '; ') AS evidence_assemblies
            FROM enrichment
            WHERE species_tax_id IS NOT NULL
            GROUP BY species_tax_id
        """)
        con.execute("""
            CREATE VIEW genome_metadata AS
            SELECT a.*,
                   coalesce(d.human_host_evidence, s.human_host_evidence, false) AS human_host_evidence,
                   coalesce(d.diseases, s.diseases) AS diseases,
                   coalesce(d.symptoms, s.symptoms) AS symptoms,
                   coalesce(d.confidence_tiers, s.confidence_tiers) AS confidence_tiers,
                   CASE WHEN d.assembly IS NOT NULL THEN 'direct_assembly'
                        WHEN s.species_tax_id IS NOT NULL THEN 'species_inference'
                        ELSE 'none' END AS evidence_scope,
                   CASE WHEN d.assembly IS NOT NULL THEN d.assembly
                        ELSE s.evidence_assemblies END AS evidence_assemblies
            FROM assemblies a
            LEFT JOIN enrichment d USING (assembly)
            LEFT JOIN species_evidence s ON a.species_tax_id = s.species_tax_id
        """)
        con.execute("CREATE INDEX assembly_idx ON assemblies(assembly)")
        con.execute("CREATE INDEX species_idx ON assemblies(species_tax_id)")
        count = con.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
    print(f"Built {args.output} with {count:,} assemblies")


if __name__ == "__main__":
    main()
