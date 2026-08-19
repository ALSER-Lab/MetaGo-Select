from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

import duckdb
from django.conf import settings

from apps.metadata_filter.domain.generic import quote_identifier, quote_path
from apps.metadata_filter.domain.providers import NCBIAssemblyProvider, NCBI_FIELDS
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
        identifiers=("assembly_accession",), provider="ncbi_datasets_v2", cost="live network metadata lookup",
    ),
}


def suggested_identifier(column: DatasetColumn) -> list[str]:
    text = f"{column.name} {column.description}".casefold().replace("_", " ")
    suggestions = []
    if any(term in text for term in ("assembly", "accession", "gca", "gcf")):
        suggestions.append("assembly_accession")
    if any(term in text for term in ("tax id", "taxid", "taxonomy id")):
        suggestions.append("tax_id")
    for value in column.sample_values[:5]:
        value = str(value).strip().upper()
        if value.startswith(("GCA_", "GCF_")) and "assembly_accession" not in suggestions:
            suggestions.append("assembly_accession")
        if value.isdigit() and "tax_id" not in suggestions:
            suggestions.append("tax_id")
    return suggestions


def catalog(dataset: DatasetProfile) -> dict:
    columns = [{"id": c.id, "name": c.name, "suggested_identifiers": suggested_identifier(c)} for c in dataset.columns.all()]
    detected = sorted({kind for column in columns for kind in column["suggested_identifiers"]})
    return {
        "identifier_columns": columns,
        "detected_identifier_types": detected,
        "packs": [{
            "key": pack.key, "name": pack.name, "description": pack.description,
            "compatible": bool(set(pack.identifiers) & set(detected)),
            "fields": [f"enrich_{field[0]}" if pack.provider == "local_metago" else field[0] for field in pack.fields],
            "source": "MetaGo curated genome catalog" if pack.provider == "local_metago" else "NCBI Datasets v2 API",
            "provider": pack.provider, "identifiers": list(pack.identifiers), "cost": pack.cost,
        } for pack in PACKS.values()],
    }


class EnrichmentService:
    @staticmethod
    def preview(dataset: DatasetProfile, source_column: DatasetColumn, identifier_type: str, packs: list[str]) -> dict:
        if source_column.dataset_id != dataset.id:
            raise ValueError("Identifier column does not belong to this dataset")
        if identifier_type not in {"assembly_accession", "tax_id"}:
            raise ValueError("Unsupported identifier type")
        selected = list(dict.fromkeys(packs))
        if not selected or any(key not in PACKS for key in selected):
            raise ValueError("Select one or more valid enrichment packs")
        if any(identifier_type not in PACKS[key].identifiers for key in selected):
            raise ValueError("One or more selected packs do not support this identifier type")
        local_selected = any(PACKS[key].provider == "local_metago" for key in selected)
        source_db = Path(settings.METADATA_DATABASE_PATH)
        if local_selected and not source_db.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        target = quote_identifier(dataset.storage_table)
        identifier = quote_identifier(source_column.name)
        key = "assembly" if identifier_type == "assembly_accession" else "species_tax_id"
        source_expr = "upper(cast(source.assembly AS VARCHAR))" if key == "assembly" else "cast(source.species_tax_id AS VARCHAR)"
        target_expr = f"upper(trim(cast(target.{identifier} AS VARCHAR)))" if key == "assembly" else f"trim(cast(try_cast(target.{identifier} AS BIGINT) AS VARCHAR))"
        matched, unmatched, provider_coverage = 0, [], {}
        if local_selected:
            with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH, read_only=True) as connection:
                connection.execute(f"ATTACH '{quote_path(source_db)}' AS metago (READ_ONLY)")
                matched = connection.execute(f"SELECT count(*) FROM {target} target WHERE EXISTS (SELECT 1 FROM metago.genome_metadata source WHERE {target_expr} = {source_expr})").fetchone()[0]
                unmatched = [str(row[0]) for row in connection.execute(f"SELECT target.{identifier} FROM {target} target WHERE NOT EXISTS (SELECT 1 FROM metago.genome_metadata source WHERE {target_expr} = {source_expr}) LIMIT 5").fetchall()]
            provider_coverage["local_metago"] = matched
        fields = ["enrich_match_method", "enrich_source_dataset", "enrich_source_sha256"] if local_selected else []
        if any(PACKS[key].provider == "ncbi_datasets_v2" for key in selected):
            with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH, read_only=True) as connection:
                values = [str(row[0]) for row in connection.execute(f"SELECT DISTINCT {identifier} FROM {target} WHERE {identifier} IS NOT NULL").fetchall()]
            reports = NCBIAssemblyProvider.fetch(values)
            with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH) as connection:
                connection.execute("CREATE TEMP TABLE ncbi_preview_keys (accession VARCHAR)")
                if reports:
                    connection.executemany("INSERT INTO ncbi_preview_keys VALUES (?)", [(key,) for key in reports])
                ncbi_matched = connection.execute(f"SELECT count(*) FROM {target} target JOIN ncbi_preview_keys source ON upper(trim(cast(target.{identifier} AS VARCHAR))) = source.accession").fetchone()[0]
                if not unmatched:
                    unmatched = [str(row[0]) for row in connection.execute(f"SELECT target.{identifier} FROM {target} target LEFT JOIN ncbi_preview_keys source ON upper(trim(cast(target.{identifier} AS VARCHAR))) = source.accession WHERE source.accession IS NULL LIMIT 5").fetchall()]
            provider_coverage["ncbi_datasets_v2"] = ncbi_matched
            matched = max(matched, ncbi_matched)
        for pack_key in selected:
            pack = PACKS[pack_key]
            fields.extend((f"enrich_{field[0]}" if pack.provider == "local_metago" else field[0]) for field in pack.fields)
        fields = list(dict.fromkeys(fields))
        return {"total_rows": dataset.row_count, "matched_rows": matched, "unmatched_rows": max(0, dataset.row_count - matched), "unmatched_examples": unmatched, "fields": fields, "packs": selected, "provider_coverage": provider_coverage}

    @staticmethod
    def remove_all(dataset: DatasetProfile) -> dict:
        columns = list(dataset.columns.filter(name__startswith="enrich_").values_list("name", flat=True))
        columns += list(dataset.columns.filter(name__startswith="ncbi_").values_list("name", flat=True))
        columns = list(dict.fromkeys(columns))
        target = quote_identifier(dataset.storage_table)
        with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH) as connection:
            existing = {row[0] for row in connection.execute(f"DESCRIBE {target}").fetchall()}
            for name in columns:
                if name in existing:
                    connection.execute(f"ALTER TABLE {target} DROP COLUMN {quote_identifier(name)}")
        dataset.columns.filter(name__in=columns).delete()
        dataset.enrichment_jobs.filter(status__in=["queued", "running", "complete", "failed"]).update(status="reverted", current_stage="Enrichment removed")
        return {"removed_columns": columns}

    @classmethod
    def start(cls, dataset: DatasetProfile, source_column: DatasetColumn, identifier_type: str, packs: list[str]) -> EnrichmentJob:
        if source_column.dataset_id != dataset.id:
            raise ValueError("Identifier column does not belong to this dataset")
        if identifier_type not in {"assembly_accession", "tax_id"}:
            raise ValueError("Unsupported identifier type")
        selected = list(dict.fromkeys(packs))
        if not selected or any(key not in PACKS for key in selected):
            raise ValueError("Select one or more valid enrichment packs")
        if any(identifier_type not in PACKS[key].identifiers for key in selected):
            raise ValueError("One or more selected packs do not support this identifier type")
        local_selected = any(PACKS[key].provider == "local_metago" for key in selected)
        source_path = Path(settings.METADATA_DATABASE_PATH)
        if local_selected and not source_path.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        digest = hashlib.sha256()
        if local_selected:
            with source_path.open("rb") as source_file:
                for block in iter(lambda: source_file.read(1024 * 1024), b""):
                    digest.update(block)
        providers = {PACKS[key].provider for key in selected}
        return EnrichmentJob.objects.create(
            dataset=dataset, source_column=source_column, identifier_type=identifier_type,
            packs=selected, current_stage="Ready to enrich", source_sha256=digest.hexdigest() if local_selected else "",
            source_name=" + ".join(sorted(providers)),
        )

    @classmethod
    def advance(cls, job: EnrichmentJob) -> EnrichmentJob:
        if job.status in {"complete", "failed"}:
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
        source_db = Path(settings.METADATA_DATABASE_PATH)
        if not source_db.exists():
            raise ValueError("The MetaGo source catalog is unavailable")
        target = quote_identifier(job.dataset.storage_table)
        identifier = quote_identifier(job.source_column.name)
        key = "assembly" if job.identifier_type == "assembly_accession" else "species_tax_id"
        source_expr = "upper(cast(source.assembly AS VARCHAR))" if key == "assembly" else "cast(source.species_tax_id AS VARCHAR)"
        target_expr = f"upper(trim(cast(target.{identifier} AS VARCHAR)))" if key == "assembly" else f"trim(cast(try_cast(target.{identifier} AS BIGINT) AS VARCHAR))"
        added = []
        with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH) as connection:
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
            match_method = "exact_assembly_accession" if job.identifier_type == "assembly_accession" else "exact_species_taxid"
            source_keys = f"SELECT DISTINCT {source_expr} AS join_key FROM metago.genome_metadata source WHERE source.{quote_identifier(key)} IS NOT NULL"
            connection.execute(
                f"UPDATE {target} AS target SET enrich_match_method = ?, enrich_source_dataset = ?, enrich_source_sha256 = ? "
                f"FROM ({source_keys}) matched WHERE {target_expr} = matched.join_key",
                [match_method, job.source_name, job.source_sha256],
            )
            added.extend([item[0] for item in common])
            for field, field_type, description in pack.fields:
                destination = f"enrich_{field}"
                if destination not in existing:
                    connection.execute(f"ALTER TABLE {target} ADD COLUMN {quote_identifier(destination)} {field_type}")
                aggregate = f"arg_max(source.{quote_identifier(field)}, source.reference_suitability_score)"
                source_rows = f"SELECT {source_expr} AS join_key, {aggregate} AS value FROM metago.genome_metadata source WHERE source.{quote_identifier(key)} IS NOT NULL GROUP BY join_key"
                connection.execute(
                    f"UPDATE {target} AS target SET {quote_identifier(destination)} = matched.value "
                    f"FROM ({source_rows}) matched WHERE {target_expr} = matched.join_key"
                )
                DatasetColumn.objects.update_or_create(dataset=job.dataset, name=destination, defaults={
                    "data_type": field_type, "description": description,
                    "semantic_status": "known", "question": "", "sample_values": [],
                })
                added.append(destination)
            matched = connection.execute(
                f"SELECT count(*) FROM {target} target WHERE EXISTS (SELECT 1 FROM metago.genome_metadata source WHERE {target_expr} = {source_expr})"
            ).fetchone()[0]
        return matched, added


def serialize_job(job: EnrichmentJob) -> dict:
    return {
        "id": str(job.id), "dataset_id": str(job.dataset_id), "status": job.status,
        "progress": job.progress, "current_stage": job.current_stage,
        "packs": job.packs, "completed_packs": job.completed_packs,
        "added_columns": job.added_columns, "matched_rows": job.matched_rows,
        "error_message": job.error_message, "created_at": job.created_at.isoformat(),
        "source_name": job.source_name, "source_sha256": job.source_sha256,
    }
