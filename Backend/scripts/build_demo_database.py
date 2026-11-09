#!/usr/bin/env python3
"""Build the DuckDB metadata catalog from Bio-Test outputs."""

import argparse
from pathlib import Path

import duckdb


def load_lineages(nodes_path: Path, names_path: Path, tax_ids: set[int]):
    """Resolve standard-rank ancestors from the official NCBI taxonomy dump."""
    parents = {}
    ranks = {}
    with nodes_path.open(encoding="utf-8") as source:
        for line in source:
            fields = [field.strip() for field in line.split("|")]
            tax_id, parent_id = int(fields[0]), int(fields[1])
            parents[tax_id] = parent_id
            ranks[tax_id] = fields[2]

    rows = []
    ancestor_ids = set()
    for tax_id in tax_ids:
        lineage = {"species": None, "genus": None, "family": None, "order": None}
        current = tax_id
        seen = set()
        while current not in seen and current in parents:
            seen.add(current)
            rank = ranks.get(current)
            if rank in lineage and lineage[rank] is None:
                lineage[rank] = current
                ancestor_ids.add(current)
            parent = parents[current]
            if parent == current:
                break
            current = parent
        rows.append((tax_id, lineage["species"], lineage["genus"], lineage["family"], lineage["order"]))

    names = {}
    with names_path.open(encoding="utf-8") as source:
        for line in source:
            fields = [field.strip() for field in line.split("|")]
            tax_id = int(fields[0])
            if tax_id in ancestor_ids and fields[3] == "scientific name":
                names[tax_id] = fields[1]
    return [row + tuple(names.get(value) if value else None for value in row[1:]) for row in rows]


def quoted(path: Path) -> str:
    return str(path.resolve()).replace("'", "''")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--enrichment", type=Path, required=True)
    parser.add_argument("--output", type=Path, default=Path("data/metago_demo.duckdb"))
    parser.add_argument("--taxonomy-dir", type=Path, help="Directory containing NCBI nodes.dmp and names.dmp")
    parser.add_argument("--sample", type=int, default=0, help="Keep N best assemblies; 0 keeps all")
    parser.add_argument(
        "--species-knowledge", type=Path,
        help="Optional CSV (tax_id,symptoms,diseases,source) of curated species- or genus-level symptom "
             "knowledge, e.g. from scripts/fetch_symptom_knowledge.py; tagged curated_*_knowledge",
    )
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
        if args.taxonomy_dir:
            tax_ids = {
                row[0] for row in con.execute(
                    "SELECT DISTINCT species_tax_id FROM assemblies WHERE species_tax_id IS NOT NULL"
                ).fetchall()
            }
            lineage_rows = load_lineages(
                args.taxonomy_dir / "nodes.dmp", args.taxonomy_dir / "names.dmp", tax_ids
            )
            con.execute("""CREATE TABLE taxonomy_lineage(
                tax_id BIGINT, species_tax_id BIGINT, genus_tax_id BIGINT,
                family_tax_id BIGINT, order_tax_id BIGINT, species_name VARCHAR,
                genus_name VARCHAR, family_name VARCHAR, order_name VARCHAR
            )""")
            con.executemany(
                "INSERT INTO taxonomy_lineage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                lineage_rows,
            )
        else:
            con.execute("""CREATE TABLE taxonomy_lineage AS SELECT
                species_tax_id AS tax_id, species_tax_id, NULL::BIGINT AS genus_tax_id,
                NULL::BIGINT AS family_tax_id, NULL::BIGINT AS order_tax_id,
                scientific_name AS species_name, NULL::VARCHAR AS genus_name,
                NULL::VARCHAR AS family_name, NULL::VARCHAR AS order_name
                FROM assemblies WHERE false""")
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
        if args.species_knowledge:
            con.execute(f"""
                CREATE TABLE knowledge AS SELECT
                  tax_id::BIGINT AS tax_id, symptoms::VARCHAR AS symptoms,
                  diseases::VARCHAR AS diseases, source::VARCHAR AS source
                FROM read_csv('{quoted(args.species_knowledge)}', header=true, all_varchar=true, quote='"', escape='"')
            """)
        else:
            con.execute("CREATE TABLE knowledge(tax_id BIGINT, symptoms VARCHAR, diseases VARCHAR, source VARCHAR)")
        con.execute("""
            CREATE TABLE species_evidence AS
            WITH evidence AS (
              SELECT species_tax_id, human_host_evidence, diseases, symptoms, confidence_tiers, assembly
              FROM enrichment WHERE species_tax_id IS NOT NULL
              UNION ALL
              SELECT tax_id, NULL, diseases, symptoms, 'curated_species_knowledge', NULL
              FROM knowledge WHERE tax_id IN (SELECT species_tax_id FROM assemblies)
            )
            SELECT
              species_tax_id,
              bool_or(human_host_evidence) AS human_host_evidence,
              string_agg(DISTINCT diseases, '; ') FILTER (WHERE diseases IS NOT NULL) AS diseases,
              string_agg(DISTINCT symptoms, '; ') FILTER (WHERE symptoms IS NOT NULL) AS symptoms,
              string_agg(DISTINCT confidence_tiers, '; ') FILTER (WHERE confidence_tiers IS NOT NULL) AS confidence_tiers,
              string_agg(DISTINCT assembly, '; ') AS evidence_assemblies
            FROM evidence
            GROUP BY species_tax_id
        """)
        con.execute("""
            CREATE TABLE genus_evidence AS
            WITH evidence AS (
              SELECT t.genus_tax_id, e.human_host_evidence, e.diseases, e.symptoms, e.confidence_tiers,
                     e.assembly, e.species_tax_id
              FROM enrichment e JOIN taxonomy_lineage t ON e.species_tax_id = t.tax_id
              WHERE t.genus_tax_id IS NOT NULL
              UNION ALL
              SELECT t.genus_tax_id, NULL, k.diseases, k.symptoms, 'curated_species_knowledge', NULL, k.tax_id
              FROM knowledge k JOIN taxonomy_lineage t ON k.tax_id = t.tax_id
              WHERE t.genus_tax_id IS NOT NULL
              UNION ALL
              SELECT tax_id, NULL, diseases, symptoms, 'curated_genus_knowledge', NULL, NULL
              FROM knowledge WHERE tax_id IN (SELECT genus_tax_id FROM taxonomy_lineage)
            )
            SELECT
              genus_tax_id,
              bool_or(human_host_evidence) AS human_host_evidence,
              string_agg(DISTINCT diseases, '; ') FILTER (WHERE diseases IS NOT NULL) AS diseases,
              string_agg(DISTINCT symptoms, '; ') FILTER (WHERE symptoms IS NOT NULL) AS symptoms,
              string_agg(DISTINCT confidence_tiers, '; ') FILTER (WHERE confidence_tiers IS NOT NULL) AS confidence_tiers,
              string_agg(DISTINCT assembly, '; ') AS evidence_assemblies,
              string_agg(DISTINCT species_tax_id::VARCHAR, '; ') AS evidence_tax_ids
            FROM evidence
            GROUP BY genus_tax_id
        """)
        con.execute("""
            CREATE VIEW genome_metadata AS
            SELECT a.*,
                   t.genus_tax_id, t.genus_name, t.family_tax_id, t.family_name, t.order_tax_id, t.order_name,
                   coalesce(d.human_host_evidence, s.human_host_evidence, g.human_host_evidence, false) AS human_host_evidence,
                   coalesce(d.diseases, s.diseases, g.diseases) AS diseases,
                   coalesce(d.symptoms, s.symptoms, g.symptoms) AS symptoms,
                   coalesce(d.confidence_tiers, s.confidence_tiers, g.confidence_tiers) AS confidence_tiers,
                   CASE WHEN d.assembly IS NOT NULL THEN 'direct_assembly'
                        WHEN s.species_tax_id IS NOT NULL THEN 'species_inference'
                        WHEN g.genus_tax_id IS NOT NULL THEN 'genus_inference'
                        ELSE 'none' END AS evidence_scope,
                   CASE WHEN d.assembly IS NOT NULL THEN d.assembly
                        WHEN s.species_tax_id IS NOT NULL THEN s.evidence_assemblies
                        ELSE g.evidence_assemblies END AS evidence_assemblies,
                   CASE WHEN d.assembly IS NOT NULL OR s.species_tax_id IS NOT NULL THEN a.species_tax_id::VARCHAR
                        ELSE g.evidence_tax_ids END AS evidence_tax_ids
            FROM assemblies a
            LEFT JOIN enrichment d USING (assembly)
            LEFT JOIN species_evidence s ON a.species_tax_id = s.species_tax_id
            LEFT JOIN taxonomy_lineage t ON a.species_tax_id = t.tax_id
            LEFT JOIN genus_evidence g ON t.genus_tax_id = g.genus_tax_id
        """)
        con.execute("CREATE INDEX assembly_idx ON assemblies(assembly)")
        con.execute("CREATE INDEX species_idx ON assemblies(species_tax_id)")
        count = con.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
    print(f"Built {args.output} with {count:,} assemblies")


if __name__ == "__main__":
    main()
