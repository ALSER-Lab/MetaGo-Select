from pathlib import Path

from django.conf import settings

from apps.metadata_filter.domain.generic import locked_duckdb, quote_identifier, quote_path
from apps.metadata_filter.models import DatasetColumn


GTDB_FIELDS = (
    ("gtdb_release", "VARCHAR", "GTDB release identifier."),
    ("gtdb_domain", "VARCHAR", "GTDB domain."),
    ("gtdb_phylum", "VARCHAR", "GTDB phylum."),
    ("gtdb_class", "VARCHAR", "GTDB class."),
    ("gtdb_order", "VARCHAR", "GTDB order."),
    ("gtdb_family", "VARCHAR", "GTDB family."),
    ("gtdb_genus", "VARCHAR", "GTDB genus."),
    ("gtdb_species", "VARCHAR", "GTDB species assignment."),
    ("gtdb_source_url", "VARCHAR", "Versioned GTDB source snapshot URL."),
    ("gtdb_retrieved_at", "VARCHAR", "UTC synchronization time."),
)

PATHOGEN_FIELDS = (
    ("pd_snapshot", "VARCHAR", "NCBI Pathogen Detection snapshot accession/version."),
    ("pd_matched_assembly_accession", "VARCHAR", "Deterministically selected assembly for this identifier match."),
    ("pd_resolution_match_count", "BIGINT", "Number of snapshot assemblies linked to the matched identifier."),
    ("pd_scientific_name", "VARCHAR", "Scientific name in Pathogen Detection."),
    ("pd_biosample_accession", "VARCHAR", "Linked BioSample accession."),
    ("pd_bioproject_accession", "VARCHAR", "Linked BioProject accession."),
    ("pd_sra_runs", "VARCHAR", "Linked SRA run accession(s)."),
    ("pd_outbreak", "VARCHAR", "Outbreak metadata reported by Pathogen Detection."),
    ("pd_amr_genotypes", "VARCHAR", "AMRFinderPlus antimicrobial-resistance genotypes."),
    ("pd_ast_phenotypes", "VARCHAR", "Submitted antimicrobial-susceptibility phenotypes."),
    ("pd_stress_genotypes", "VARCHAR", "Stress-response genotypes."),
    ("pd_virulence_genotypes", "VARCHAR", "Virulence genotypes."),
    ("pd_amrfinder_version", "VARCHAR", "AMRFinderPlus software version."),
    ("pd_refgene_db_version", "VARCHAR", "AMRFinderPlus reference database version."),
    ("pd_source_url", "VARCHAR", "Versioned Pathogen Detection metadata URL."),
    ("pd_retrieved_at", "VARCHAR", "UTC synchronization time."),
)


class SnapshotProvider:
    TABLES = {"gtdb_snapshot": "gtdb_taxonomy", "pathogen_detection_snapshot": "pathogen_detection"}
    FIELDS = {"gtdb_snapshot": GTDB_FIELDS, "pathogen_detection_snapshot": PATHOGEN_FIELDS}
    KEYS = {
        "gtdb_snapshot": {"assembly_accession": "assembly_accession"},
        "pathogen_detection_snapshot": {
            "assembly_accession": "assembly_accession", "biosample_accession": "pd_biosample_accession",
            "bioproject_accession": "pd_bioproject_accession", "sra_run_accession": "pd_sra_runs",
        },
    }

    @classmethod
    def available(cls, provider: str) -> bool:
        path = Path(settings.REMOTE_ENRICHMENT_DATABASE_PATH)
        if not path.exists():
            return False
        with locked_duckdb(path, read_only=True) as connection:
            return cls.TABLES[provider] in {row[0] for row in connection.execute("SHOW TABLES").fetchall()}

    @classmethod
    def preview_keys(cls, provider: str, mappings: list[dict], relationship_policy: str = "preferred") -> set[tuple[str, str]]:
        if not cls.available(provider):
            return set()
        path, table = Path(settings.REMOTE_ENRICHMENT_DATABASE_PATH), cls.TABLES[provider]
        requested = {kind: set() for kind in cls.KEYS[provider]}
        target = quote_identifier(mappings[0]["column"].dataset.storage_table)
        with locked_duckdb(read_only=True) as connection:
            for mapping in mappings:
                kind = mapping["identifier_type"]
                if kind in requested:
                    column = quote_identifier(mapping["column"].name)
                    requested[kind].update(str(row[0]).strip().upper() for row in connection.execute(f"SELECT DISTINCT {column} FROM {target} WHERE {column} IS NOT NULL").fetchall())
        found = set()
        with locked_duckdb(path, read_only=True) as connection:
            for kind, values in requested.items():
                if not values:
                    continue
                key = quote_identifier(cls.KEYS[provider][kind])
                connection.execute("CREATE OR REPLACE TEMP TABLE requested(value VARCHAR)")
                connection.executemany("INSERT INTO requested VALUES (?)", [(value,) for value in values])
                having = "HAVING count(*) = 1" if relationship_policy == "unique_only" else ""
                rows = connection.execute(f"SELECT upper(trim(cast(source.{key} AS VARCHAR))) FROM {quote_identifier(table)} source JOIN requested ON upper(trim(cast(source.{key} AS VARCHAR))) = requested.value GROUP BY 1 {having}").fetchall()
                found.update((kind, str(row[0])) for row in rows)
        return found

    @classmethod
    def apply(cls, job, provider: str, mappings: list[dict]) -> tuple[int, list[str]]:
        if not cls.available(provider):
            raise ValueError(f"{provider} has not been synchronized")
        table, fields = cls.TABLES[provider], cls.FIELDS[provider]
        target = quote_identifier(job.dataset.storage_table)
        mappings = [mapping for mapping in mappings if mapping["identifier_type"] in cls.KEYS[provider]]
        with locked_duckdb() as connection:
            connection.execute(f"ATTACH '{quote_path(Path(settings.REMOTE_ENRICHMENT_DATABASE_PATH))}' AS snapshots (READ_ONLY)")
            existing = {row[0] for row in connection.execute(f"DESCRIBE {target}").fetchall()}
            for name, field_type, description in fields:
                if name not in existing:
                    connection.execute(f"ALTER TABLE {target} ADD COLUMN {quote_identifier(name)} {field_type}")
                connection.execute(f"UPDATE {target} SET {quote_identifier(name)} = NULL")
                DatasetColumn.objects.update_or_create(dataset=job.dataset, name=name, defaults={"data_type": field_type, "description": description, "semantic_status": "known", "question": "", "sample_values": []})
            clauses = []
            assignments = ", ".join(f"{quote_identifier(name)} = source.{quote_identifier(name)}" for name, _, _ in fields)
            sentinel = quote_identifier(fields[0][0])
            for mapping in mappings:
                source_key = quote_identifier(cls.KEYS[provider][mapping["identifier_type"]])
                target_key = quote_identifier(mapping["column"].name)
                target_value = f"upper(trim(cast(target.{target_key} AS VARCHAR)))"
                source_value = f"upper(trim(cast(source.{source_key} AS VARCHAR)))"
                uniqueness = "QUALIFY count(*) OVER (PARTITION BY join_key) = 1" if job.relationship_policy == "unique_only" else "QUALIFY row_number() OVER (PARTITION BY join_key ORDER BY assembly_accession) = 1"
                resolved = f"SELECT source.*, {source_value} AS join_key, source.assembly_accession AS pd_matched_assembly_accession, count(*) OVER (PARTITION BY join_key) AS pd_resolution_match_count FROM snapshots.{quote_identifier(table)} source WHERE source.{source_key} IS NOT NULL {uniqueness}"
                connection.execute(f"UPDATE {target} target SET {assignments} FROM ({resolved}) source WHERE target.{sentinel} IS NULL AND {target_value} = source.join_key")
                clauses.append(f"EXISTS (SELECT 1 FROM ({resolved}) source WHERE {target_value} = source.join_key)")
            matched = connection.execute(f"SELECT count(*) FROM {target} target WHERE {' OR '.join(clauses) if clauses else 'false'}").fetchone()[0]
        return matched, [name for name, _, _ in fields]
