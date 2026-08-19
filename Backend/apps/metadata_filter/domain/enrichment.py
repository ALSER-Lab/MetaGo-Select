from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from django.conf import settings

from apps.metadata_filter.domain.generic import locked_duckdb, quote_identifier, quote_path
from apps.metadata_filter.domain.providers import NCBIAssemblyProvider, NCBI_FIELDS
from apps.metadata_filter.domain.snapshot_providers import GTDB_FIELDS, PATHOGEN_FIELDS, SnapshotProvider
from apps.metadata_filter.models import DatasetColumn, DatasetProfile, EnrichmentJob


@dataclass(frozen=True)
class Pack:
    key: str
    name: str
    description: str
    fields: tuple[tuple[str, str, str], ...]
    identifiers: tuple[str, ...] = ("assembly_accession", "tax_id")
    provider: str = "local_metago"
    cost: str = "local metadata lookup"


PACKS = {
    "organism_identity": Pack("organism_identity", "Organism identity", "Scientific name, organism group, and species TaxID.", (
        ("scientific_name", "VARCHAR", "Scientific organism name from the MetaGo/NCBI-derived catalog."),
        ("species_tax_id", "BIGINT", "NCBI species-level taxonomy identifier."),
        ("organism_group", "VARCHAR", "Broad organism group from the assembly catalog."),
    )),
    "taxonomy": Pack("taxonomy", "Taxonomic lineage", "Genus, family, and order identifiers and names.", (
        ("genus_tax_id", "BIGINT", "NCBI genus taxonomy identifier."), ("genus_name", "VARCHAR", "Genus scientific name."),
        ("family_tax_id", "BIGINT", "NCBI family taxonomy identifier."), ("family_name", "VARCHAR", "Family scientific name."),
        ("order_tax_id", "BIGINT", "NCBI order taxonomy identifier."), ("order_name", "VARCHAR", "Order scientific name."),
    )),
    "assembly_quality": Pack("assembly_quality", "Assembly and reference quality", "Assembly level and reference-suitability annotations.", (
        ("level", "VARCHAR", "NCBI assembly level."),
        ("reference_suitability_score", "DOUBLE", "MetaGo ranking heuristic; not a probability."),
        ("reference_suitability_tier", "VARCHAR", "Categorical reference-suitability tier."),
        ("official_reference", "BOOLEAN", "Whether the assembly carries an official reference annotation."),
        ("selection_reason", "VARCHAR", "Reason supporting the reference-suitability ranking."),
    )),
    "pathogen_clinical": Pack("pathogen_clinical", "Pathogen clinical evidence", "Human-host, disease, and symptom associations with explicit evidence scope.", (
        ("human_host_evidence", "BOOLEAN", "Evidence that the organism occurs in humans; not proof of causation."),
        ("diseases", "VARCHAR", "Documented disease associations from the curated source dataset."),
        ("symptoms", "VARCHAR", "Documented symptom associations from the curated source dataset."),
        ("confidence_tiers", "VARCHAR", "Confidence labels supplied by the evidence source."),
        ("evidence_scope", "VARCHAR", "Match scope: direct assembly, species inference, genus inference, or none."),
    )),
    "evidence_provenance": Pack("evidence_provenance", "Evidence provenance", "Source assemblies and taxonomy IDs underlying clinical enrichment.", (
        ("evidence_assemblies", "VARCHAR", "Assemblies supporting the associated evidence."),
        ("evidence_tax_ids", "VARCHAR", "Taxonomy identifiers supporting the associated evidence."),
    )),
    "ncbi_assembly_biosample": Pack(
        "ncbi_assembly_biosample", "NCBI Assembly and BioSample (live)",
        "Current assembly statistics, BioSample context, quality metrics, annotation, and project metadata retrieved from NCBI.",
        tuple((name, field_type, description) for name, field_type, _, description in NCBI_FIELDS),
        identifiers=("assembly_accession", "biosample_accession", "bioproject_accession", "sra_run_accession"), provider="ncbi_datasets_v2", cost="live network metadata lookup",
    ),
    "gtdb_taxonomy": Pack(
        "gtdb_taxonomy", "GTDB taxonomy (snapshot)",
        "Genome Taxonomy Database lineage and species assignments from a synchronized release.",
        GTDB_FIELDS, identifiers=("assembly_accession",), provider="gtdb_snapshot", cost="local synchronized snapshot",
    ),
    "pathogen_detection": Pack(
        "pathogen_detection", "NCBI Pathogen Detection (snapshot)",
        "Outbreak, antimicrobial resistance, susceptibility, stress, and virulence metadata from synchronized pathogen groups.",
        PATHOGEN_FIELDS, identifiers=("assembly_accession", "biosample_accession", "bioproject_accession", "sra_run_accession"),
        provider="pathogen_detection_snapshot", cost="local synchronized snapshot",
    ),
}


def suggested_identifier(column: DatasetColumn) -> list[str]:
    text = f"{column.name} {column.description}".casefold().replace("_", " ")
    suggestions = []
    if any(term in text for term in ("assembly", "accession", "gca", "gcf")):
        suggestions.append("assembly_accession")
    if any(term in text for term in ("tax id", "taxid", "taxonomy id")):
        suggestions.append("tax_id")
    if "biosample" in text or "bio sample" in text:
        suggestions.append("biosample_accession")
    if "bioproject" in text or "bio project" in text:
        suggestions.append("bioproject_accession")
    if any(term in text for term in ("sra run", "run accession")):
        suggestions.append("sra_run_accession")
    for value in column.sample_values[:5]:
        value = str(value).strip().upper()
        if value.startswith(("GCA_", "GCF_")) and "assembly_accession" not in suggestions:
            suggestions.append("assembly_accession")
        if value.isdigit() and "tax_id" not in suggestions:
            suggestions.append("tax_id")
        if value.startswith(("SAMN", "SAMEA", "SAMD")) and "biosample_accession" not in suggestions:
            suggestions.append("biosample_accession")
        if value.startswith(("PRJNA", "PRJEB", "PRJDB")) and "bioproject_accession" not in suggestions:
            suggestions.append("bioproject_accession")
        if value.startswith(("SRR", "ERR", "DRR")) and "sra_run_accession" not in suggestions:
            suggestions.append("sra_run_accession")
    return suggestions


def catalog(dataset: DatasetProfile) -> dict:
    columns = [{"id": c.id, "name": c.name, "suggested_identifiers": suggested_identifier(c)} for c in dataset.columns.all()]
    detected = sorted({kind for column in columns for kind in column["suggested_identifiers"]})
    entity_by_identifier = {"assembly_accession": "genome assemblies", "biosample_accession": "biological samples", "sra_run_accession": "sequencing runs", "bioproject_accession": "research projects", "tax_id": "organisms or taxa"}
    primary = next((kind for kind in ("assembly_accession", "biosample_accession", "sra_run_accession", "bioproject_accession", "tax_id") if kind in detected), None)
    return {
        "identifier_columns": columns,
        "detected_identifier_types": detected,
        "inferred_row_entity": entity_by_identifier.get(primary, "unknown records"),
        "recommended_mappings": [{"column_id": column["id"], "column_name": column["name"], "identifier_type": column["suggested_identifiers"][0]} for column in columns if column["suggested_identifiers"]],
        "packs": [{
            "key": pack.key, "name": pack.name, "description": pack.description,
            "compatible": bool(set(pack.identifiers) & set(detected)) and (pack.provider not in SnapshotProvider.TABLES or SnapshotProvider.available(pack.provider)),
            "available": pack.provider not in SnapshotProvider.TABLES or SnapshotProvider.available(pack.provider),
            "unavailable_reason": "Run the remote enrichment synchronization command first." if pack.provider in SnapshotProvider.TABLES and not SnapshotProvider.available(pack.provider) else "",
            "fields": [f"enrich_{field[0]}" if pack.provider == "local_metago" else field[0] for field in pack.fields],
            "source": {"local_metago": "MetaGo curated genome catalog", "ncbi_datasets_v2": "NCBI Datasets v2 API", "gtdb_snapshot": "GTDB synchronized release", "pathogen_detection_snapshot": "NCBI Pathogen Detection synchronized snapshot"}[pack.provider],
            "provider": pack.provider, "identifiers": list(pack.identifiers), "cost": pack.cost,
        } for pack in PACKS.values()],
    }


class EnrichmentService:
    SUPPORTED_IDENTIFIERS = {"assembly_accession", "tax_id", "biosample_accession", "bioproject_accession", "sra_run_accession"}

    @classmethod
    def _validate(cls, dataset, mappings, packs):
        selected = list(dict.fromkeys(packs))
        if not mappings:
            raise ValueError("Confirm at least one identifier mapping")
        if not selected or any(key not in PACKS for key in selected):
            raise ValueError("Select one or more valid enrichment packs")
        normalized = []
        for priority, mapping in enumerate(mappings):
            column = mapping["column"]
            kind = mapping["identifier_type"]
            if column.dataset_id != dataset.id or kind not in cls.SUPPORTED_IDENTIFIERS:
                raise ValueError("Invalid identifier mapping")
            normalized.append({"column": column, "identifier_type": kind, "priority": priority})
        for key in selected:
            if PACKS[key].provider in SnapshotProvider.TABLES and not SnapshotProvider.available(PACKS[key].provider):
                raise ValueError(f"{PACKS[key].name} is unavailable until its remote snapshot is synchronized")
            if not any(mapping["identifier_type"] in PACKS[key].identifiers for mapping in normalized):
                raise ValueError(f"{PACKS[key].name} is not compatible with the confirmed identifiers")
        return normalized, selected

    @staticmethod
    def job_mappings(job):
        raw = job.identifier_mappings or [{"column_id": job.source_column_id, "identifier_type": job.identifier_type, "priority": 0}]
        columns = {column.id: column for column in job.dataset.columns.filter(id__in=[item["column_id"] for item in raw])}
        return [{"column": columns[item["column_id"]], "identifier_type": item["identifier_type"], "priority": item.get("priority", index)} for index, item in enumerate(raw) if item["column_id"] in columns]

    @staticmethod
    def preview(dataset: DatasetProfile, mappings: list[dict], packs: list[str], relationship_policy: str = "preferred") -> dict:
        if relationship_policy not in {"preferred", "unique_only"}:
            raise ValueError("Invalid one-to-many relationship policy")
        mappings, selected = EnrichmentService._validate(dataset, mappings, packs)
        local_selected = any(PACKS[key].provider == "local_metago" for key in selected)
        source_db = Path(settings.METADATA_DATABASE_PATH)
        if local_selected and not source_db.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        target = quote_identifier(dataset.storage_table)
        matched, unmatched, provider_coverage, conflicts = 0, [], {}, 0
        fields = ["enrich_match_method", "enrich_source_dataset", "enrich_source_sha256"] if local_selected else []
        ncbi_resolved = {}
        snapshot_keys = {}
        if any(PACKS[key].provider == "ncbi_datasets_v2" for key in selected):
            with locked_duckdb(read_only=True) as connection:
                identifiers = {kind: [str(row[0]) for mapping in mappings if mapping["identifier_type"] == kind for row in connection.execute(f"SELECT DISTINCT {quote_identifier(mapping['column'].name)} FROM {target} WHERE {quote_identifier(mapping['column'].name)} IS NOT NULL").fetchall()] for kind in ("assembly_accession", "biosample_accession", "bioproject_accession", "sra_run_accession")}
            ncbi_resolved = NCBIAssemblyProvider.resolve(identifiers)
            if relationship_policy == "unique_only":
                ncbi_resolved = {key: reports for key, reports in ncbi_resolved.items() if len(reports) == 1}
        for provider in {PACKS[key].provider for key in selected} & set(SnapshotProvider.TABLES):
            snapshot_keys[provider] = SnapshotProvider.preview_keys(provider, mappings, relationship_policy)
        with locked_duckdb() as connection:
            clauses, labels = [], []
            if local_selected:
                connection.execute(f"ATTACH '{quote_path(source_db)}' AS metago (READ_ONLY)")
            if ncbi_resolved:
                connection.execute("CREATE TEMP TABLE ncbi_preview_keys (identifier_type VARCHAR, identifier VARCHAR)")
                connection.executemany("INSERT INTO ncbi_preview_keys VALUES (?, ?)", [(kind, value) for (kind, value) in ncbi_resolved])
            connection.execute("CREATE TEMP TABLE snapshot_preview_keys (provider VARCHAR, identifier_type VARCHAR, identifier VARCHAR)")
            rows = [(provider, kind, value) for provider, keys in snapshot_keys.items() for kind, value in keys]
            if rows:
                connection.executemany("INSERT INTO snapshot_preview_keys VALUES (?, ?, ?)", rows)
            for index, mapping in enumerate(mappings):
                identifier = quote_identifier(mapping["column"].name)
                kind = mapping["identifier_type"]
                mapping_clauses = []
                if local_selected and kind in {"assembly_accession", "tax_id"}:
                    source_field = "assembly" if kind == "assembly_accession" else "species_tax_id"
                    target_expr = f"upper(trim(cast(target.{identifier} AS VARCHAR)))" if kind == "assembly_accession" else f"try_cast(target.{identifier} AS BIGINT)"
                    source_expr = "upper(source.assembly)" if kind == "assembly_accession" else "source.species_tax_id"
                    mapping_clauses.append(f"EXISTS (SELECT 1 FROM metago.genome_metadata source WHERE {target_expr} = {source_expr})")
                if ncbi_resolved and kind in {"assembly_accession", "biosample_accession", "bioproject_accession", "sra_run_accession"}:
                    mapping_clauses.append(f"EXISTS (SELECT 1 FROM ncbi_preview_keys source WHERE source.identifier_type = '{kind}' AND upper(trim(cast(target.{identifier} AS VARCHAR))) = source.identifier)")
                for provider, keys in snapshot_keys.items():
                    if any(key_kind == kind for key_kind, _ in keys):
                        mapping_clauses.append(f"EXISTS (SELECT 1 FROM snapshot_preview_keys source WHERE source.provider = '{provider}' AND source.identifier_type = '{kind}' AND upper(trim(cast(target.{identifier} AS VARCHAR))) = source.identifier)")
                if mapping_clauses:
                    clause = "(" + " OR ".join(mapping_clauses) + ")"
                    clauses.append(clause)
                    labels.append(f"{mapping['column'].name} ({kind})")
                    provider_coverage[labels[-1]] = connection.execute(f"SELECT count(*) FROM {target} target WHERE {clause}").fetchone()[0]
            combined = " OR ".join(clauses) or "false"
            matched = connection.execute(f"SELECT count(*) FROM {target} target WHERE {combined}").fetchone()[0]
            first_identifier = quote_identifier(mappings[0]["column"].name)
            unmatched = [str(row[0]) for row in connection.execute(f"SELECT target.{first_identifier} FROM {target} target WHERE NOT ({combined}) LIMIT 5").fetchall()]
            assembly_mapping = next((item for item in mappings if item["identifier_type"] == "assembly_accession"), None)
            tax_mapping = next((item for item in mappings if item["identifier_type"] == "tax_id"), None)
            if local_selected and assembly_mapping and tax_mapping:
                assembly_col, tax_col = quote_identifier(assembly_mapping["column"].name), quote_identifier(tax_mapping["column"].name)
                conflicts = connection.execute(f"SELECT count(*) FROM {target} target JOIN metago.genome_metadata source ON upper(trim(cast(target.{assembly_col} AS VARCHAR))) = upper(source.assembly) WHERE try_cast(target.{tax_col} AS BIGINT) IS NOT NULL AND try_cast(target.{tax_col} AS BIGINT) <> source.species_tax_id").fetchone()[0]
        for pack_key in selected:
            pack = PACKS[pack_key]
            fields.extend((f"enrich_{field[0]}" if pack.provider == "local_metago" else field[0]) for field in pack.fields)
        fields = list(dict.fromkeys(fields))
        return {"total_rows": dataset.row_count, "matched_rows": matched, "unmatched_rows": max(0, dataset.row_count - matched), "unmatched_examples": unmatched, "fields": fields, "packs": selected, "provider_coverage": provider_coverage, "conflicting_rows": conflicts}

    @staticmethod
    def remove_all(dataset: DatasetProfile) -> dict:
        columns = list(dataset.columns.filter(name__startswith="enrich_").values_list("name", flat=True))
        columns += list(dataset.columns.filter(name__startswith="ncbi_").values_list("name", flat=True))
        columns += list(dataset.columns.filter(name__startswith="gtdb_").values_list("name", flat=True))
        columns += list(dataset.columns.filter(name__startswith="pd_").values_list("name", flat=True))
        columns = list(dict.fromkeys(columns))
        target = quote_identifier(dataset.storage_table)
        with locked_duckdb() as connection:
            existing = {row[0] for row in connection.execute(f"DESCRIBE {target}").fetchall()}
            for name in columns:
                if name in existing:
                    connection.execute(f"ALTER TABLE {target} DROP COLUMN {quote_identifier(name)}")
        dataset.columns.filter(name__in=columns).delete()
        dataset.enrichment_jobs.filter(status__in=["queued", "running", "complete", "failed"]).update(status="reverted", current_stage="Enrichment removed")
        return {"removed_columns": columns}

    @classmethod
    def start(cls, dataset: DatasetProfile, mappings: list[dict], packs: list[str], relationship_policy: str = "preferred") -> EnrichmentJob:
        if relationship_policy not in {"preferred", "unique_only"}:
            raise ValueError("Invalid one-to-many relationship policy")
        mappings, selected = cls._validate(dataset, mappings, packs)
        local_selected = any(PACKS[key].provider == "local_metago" for key in selected)
        source_path = Path(settings.METADATA_DATABASE_PATH)
        if local_selected and not source_path.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        digest = hashlib.sha256()
        if local_selected:
            with source_path.open("rb") as source_file:
                for block in iter(lambda: source_file.read(1024 * 1024), b""):
                    digest.update(block)
        if any(PACKS[key].provider in SnapshotProvider.TABLES for key in selected):
            snapshot_path = Path(settings.REMOTE_ENRICHMENT_DATABASE_PATH)
            with snapshot_path.open("rb") as source_file:
                for block in iter(lambda: source_file.read(1024 * 1024), b""):
                    digest.update(block)
        providers = {PACKS[key].provider for key in selected}
        return EnrichmentJob.objects.create(
            dataset=dataset, source_column=mappings[0]["column"], identifier_type=mappings[0]["identifier_type"],
            identifier_mappings=[{"column_id": item["column"].id, "column_name": item["column"].name, "identifier_type": item["identifier_type"], "priority": item["priority"]} for item in mappings],
            packs=selected, current_stage="Ready to enrich",
            source_name=" + ".join(sorted(providers)), source_sha256=digest.hexdigest() if (local_selected or any(provider in SnapshotProvider.TABLES for provider in providers)) else "",
            relationship_policy=relationship_policy,
        )

    @classmethod
    def advance(cls, job: EnrichmentJob) -> EnrichmentJob:
        if job.status in {"complete", "failed", "reverted", "canceled"}:
            return job
        job.status = "running"
        remaining = [key for key in job.packs if key not in job.completed_packs]
        if not remaining:
            job.status, job.progress, job.current_stage = "complete", 100, "Enrichment complete"
            job.save()
            return job
        key = remaining[0]
        job.current_stage = f"Applying {PACKS[key].name}"
        job.save()
        try:
            matched, added = cls._apply_pack(job, PACKS[key])
            job.refresh_from_db(fields=["status"])
            if job.status == "canceled":
                return job
            job.completed_packs = [*job.completed_packs, key]
            job.added_columns = list(dict.fromkeys([*job.added_columns, *added]))
            job.matched_rows = max(job.matched_rows, matched)
            job.progress = int(100 * len(job.completed_packs) / len(job.packs))
            if len(job.completed_packs) == len(job.packs):
                job.status, job.current_stage = "complete", "Enrichment complete"
            else:
                job.current_stage = f"Completed {PACKS[key].name}"
            job.save()
        except Exception as exc:
            job.status, job.error_message, job.current_stage = "failed", str(exc)[:2000], "Enrichment failed"
            job.save()
        return job

    @staticmethod
    def _apply_pack(job: EnrichmentJob, pack: Pack) -> tuple[int, list[str]]:
        if pack.provider == "ncbi_datasets_v2":
            return NCBIAssemblyProvider.apply(job)
        if pack.provider in SnapshotProvider.TABLES:
            return SnapshotProvider.apply(job, pack.provider, EnrichmentService.job_mappings(job))
        source_db = Path(settings.METADATA_DATABASE_PATH)
        if not source_db.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        target = quote_identifier(job.dataset.storage_table)
        mappings = [mapping for mapping in EnrichmentService.job_mappings(job) if mapping["identifier_type"] in pack.identifiers]
        added = []
        with locked_duckdb() as connection:
            connection.execute(f"ATTACH '{quote_path(source_db)}' AS metago (READ_ONLY)")
            existing = {row[0] for row in connection.execute(f"DESCRIBE {target}").fetchall()}
            common = (
                ("enrich_match_method", "VARCHAR", "Deterministic identifier match used for enrichment."),
                ("enrich_source_dataset", "VARCHAR", "Dataset that supplied the enrichment value."),
                ("enrich_source_sha256", "VARCHAR", "SHA-256 of the source dataset snapshot."),
            )
            for destination, field_type, description in common:
                if destination not in existing:
                    connection.execute(f"ALTER TABLE {target} ADD COLUMN {quote_identifier(destination)} {field_type}")
                DatasetColumn.objects.update_or_create(dataset=job.dataset, name=destination, defaults={
                    "data_type": field_type, "description": description,
                    "semantic_status": "known", "question": "", "sample_values": [],
                })
            connection.execute(f"UPDATE {target} SET enrich_match_method = NULL, enrich_source_dataset = NULL, enrich_source_sha256 = NULL")
            added.extend([item[0] for item in common])
            for field, field_type, description in pack.fields:
                destination = f"enrich_{field}"
                if destination not in existing:
                    connection.execute(f"ALTER TABLE {target} ADD COLUMN {quote_identifier(destination)} {field_type}")
                connection.execute(f"UPDATE {target} SET {quote_identifier(destination)} = NULL")
                DatasetColumn.objects.update_or_create(dataset=job.dataset, name=destination, defaults={
                    "data_type": field_type, "description": description,
                    "semantic_status": "known", "question": "", "sample_values": [],
                })
                added.append(destination)
            match_clauses = []
            for mapping in mappings:
                identifier = quote_identifier(mapping["column"].name)
                kind = mapping["identifier_type"]
                key = "assembly" if kind == "assembly_accession" else "species_tax_id"
                source_expr = "upper(cast(source.assembly AS VARCHAR))" if key == "assembly" else "cast(source.species_tax_id AS VARCHAR)"
                target_expr = f"upper(trim(cast(target.{identifier} AS VARCHAR)))" if key == "assembly" else f"trim(cast(try_cast(target.{identifier} AS BIGINT) AS VARCHAR))"
                source_keys = f"SELECT DISTINCT {source_expr} AS join_key FROM metago.genome_metadata source WHERE source.{quote_identifier(key)} IS NOT NULL"
                match_method = "exact_assembly_accession" if kind == "assembly_accession" else "exact_species_taxid_fallback"
                connection.execute(f"UPDATE {target} AS target SET enrich_match_method = ?, enrich_source_dataset = ?, enrich_source_sha256 = ? FROM ({source_keys}) matched WHERE target.enrich_match_method IS NULL AND {target_expr} = matched.join_key", [match_method, job.source_name, job.source_sha256])
                for field, _, _ in pack.fields:
                    destination = f"enrich_{field}"
                    aggregate = f"arg_max(source.{quote_identifier(field)}, source.reference_suitability_score)"
                    source_rows = f"SELECT {source_expr} AS join_key, {aggregate} AS value FROM metago.genome_metadata source WHERE source.{quote_identifier(key)} IS NOT NULL GROUP BY join_key"
                    connection.execute(f"UPDATE {target} AS target SET {quote_identifier(destination)} = matched.value FROM ({source_rows}) matched WHERE target.{quote_identifier(destination)} IS NULL AND {target_expr} = matched.join_key")
                match_clauses.append(f"EXISTS (SELECT 1 FROM metago.genome_metadata source WHERE {target_expr} = {source_expr})")
            matched = connection.execute(f"SELECT count(*) FROM {target} target WHERE {' OR '.join(match_clauses) if match_clauses else 'false'}").fetchone()[0]
        return matched, added


def serialize_job(job: EnrichmentJob) -> dict:
    return {
        "id": str(job.id), "dataset_id": str(job.dataset_id), "status": job.status,
        "progress": job.progress, "current_stage": job.current_stage,
        "packs": job.packs, "completed_packs": job.completed_packs,
        "added_columns": job.added_columns, "matched_rows": job.matched_rows,
        "error_message": job.error_message, "created_at": job.created_at.isoformat(),
        "updated_at": job.updated_at.isoformat(), "dataset_name": job.dataset.name,
        "source_name": job.source_name, "source_sha256": job.source_sha256,
        "identifier_mappings": job.identifier_mappings,
        "relationship_policy": job.relationship_policy,
    }
