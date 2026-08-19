from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote
import re
import time

import duckdb
import requests
from django.conf import settings
from django.utils import timezone

from apps.metadata_filter.domain.generic import quote_identifier
from apps.metadata_filter.models import DatasetColumn, EnrichmentProviderCache


def nested(payload: dict, path: str):
    value = payload
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


NCBI_FIELDS = (
    ("ncbi_resolution_match_count", "BIGINT", "_resolution_match_count", "Number of NCBI assemblies related to the supplied identifier."),
    ("ncbi_resolved_accessions", "VARCHAR", "_resolved_accessions", "All related assembly accessions, ranked and separated by semicolons."),
    ("ncbi_resolution_policy", "VARCHAR", "_resolution_policy", "Policy used when one identifier relates to multiple assemblies."),
    ("ncbi_current_accession", "VARCHAR", "current_accession", "Current NCBI assembly accession."),
    ("ncbi_paired_accession", "VARCHAR", "paired_accession", "Paired GenBank or RefSeq assembly accession."),
    ("ncbi_source_database", "VARCHAR", "source_database", "NCBI source database."),
    ("ncbi_tax_id", "BIGINT", "organism.tax_id", "NCBI taxonomy identifier."),
    ("ncbi_organism_name", "VARCHAR", "organism.organism_name", "Current organism name reported by NCBI."),
    ("ncbi_common_name", "VARCHAR", "organism.common_name", "Organism common name reported by NCBI."),
    ("ncbi_strain", "VARCHAR", "organism.infraspecific_names.strain", "Organism strain reported by NCBI."),
    ("ncbi_assembly_level", "VARCHAR", "assembly_info.assembly_level", "NCBI assembly level."),
    ("ncbi_assembly_status", "VARCHAR", "assembly_info.assembly_status", "Current, previous, suppressed, or retired assembly status."),
    ("ncbi_assembly_name", "VARCHAR", "assembly_info.assembly_name", "NCBI assembly name."),
    ("ncbi_assembly_type", "VARCHAR", "assembly_info.assembly_type", "NCBI assembly type."),
    ("ncbi_bioproject_accession", "VARCHAR", "assembly_info.bioproject_accession", "Linked NCBI BioProject accession."),
    ("ncbi_biosample_accession", "VARCHAR", "assembly_info.biosample.accession", "Linked NCBI BioSample accession."),
    ("ncbi_release_date", "VARCHAR", "assembly_info.release_date", "NCBI assembly release date."),
    ("ncbi_submitter", "VARCHAR", "assembly_info.submitter", "Assembly submitting organization."),
    ("ncbi_refseq_category", "VARCHAR", "assembly_info.refseq_category", "NCBI RefSeq category."),
    ("ncbi_sequencing_tech", "VARCHAR", "assembly_info.sequencing_tech", "Sequencing technology reported to NCBI."),
    ("ncbi_assembly_method", "VARCHAR", "assembly_info.assembly_method", "Assembly method reported to NCBI."),
    ("ncbi_host", "VARCHAR", "assembly_info.biosample.host", "BioSample host."),
    ("ncbi_host_disease", "VARCHAR", "assembly_info.biosample.host_disease", "BioSample host disease."),
    ("ncbi_isolation_source", "VARCHAR", "assembly_info.biosample.isolation_source", "BioSample isolation source."),
    ("ncbi_collection_date", "VARCHAR", "assembly_info.biosample.collection_date", "BioSample collection date."),
    ("ncbi_geo_location", "VARCHAR", "assembly_info.biosample.geo_loc_name", "BioSample geographic location."),
    ("ncbi_lat_lon", "VARCHAR", "assembly_info.biosample.lat_lon", "BioSample latitude and longitude."),
    ("ncbi_total_sequence_length", "BIGINT", "assembly_stats.total_sequence_length", "Total assembly sequence length."),
    ("ncbi_number_of_contigs", "BIGINT", "assembly_stats.number_of_contigs", "Number of assembly contigs."),
    ("ncbi_contig_n50", "BIGINT", "assembly_stats.contig_n50", "Assembly contig N50."),
    ("ncbi_gc_percent", "DOUBLE", "assembly_stats.gc_percent", "Assembly GC percentage."),
    ("ncbi_genome_coverage", "VARCHAR", "assembly_stats.genome_coverage", "Reported genome coverage."),
    ("ncbi_checkm_completeness", "DOUBLE", "checkm_info.completeness", "NCBI-reported CheckM completeness."),
    ("ncbi_checkm_contamination", "DOUBLE", "checkm_info.contamination", "NCBI-reported CheckM contamination."),
    ("ncbi_annotation_name", "VARCHAR", "annotation_info.name", "NCBI annotation name."),
    ("ncbi_annotation_release_date", "VARCHAR", "annotation_info.release_date", "NCBI annotation release date."),
    ("ncbi_gene_count", "BIGINT", "annotation_info.stats.gene_counts.total", "Total annotated gene count."),
    ("ncbi_busco_complete", "DOUBLE", "annotation_info.busco.complete", "BUSCO complete percentage reported by NCBI."),
    ("ncbi_busco_missing", "DOUBLE", "annotation_info.busco.missing", "BUSCO missing percentage reported by NCBI."),
    ("ncbi_retrieved_at", "VARCHAR", "_retrieved_at", "UTC time when MetaGo retrieved this NCBI record."),
    ("ncbi_source_url", "VARCHAR", "_source_url", "NCBI Datasets API endpoint used for this record."),
)


class NCBIAssemblyProvider:
    key = "ncbi_datasets_v2"
    name = "NCBI Datasets: Assembly and BioSample"
    batch_size = 100

    @staticmethod
    def _get(url, *, params, headers):
        response = None
        for attempt in range(4):
            response = requests.get(url, params=params, headers=headers, timeout=45)
            if response.status_code not in {429, 500, 502, 503, 504}:
                break
            if attempt < 3:
                retry_after = response.headers.get("Retry-After", "")
                delay = min(float(retry_after), 30.0) if retry_after.replace(".", "", 1).isdigit() else min(2 ** attempt, 8)
                time.sleep(delay)
        response.raise_for_status()
        return response

    @classmethod
    def fetch(cls, accessions: list[str]) -> dict[str, dict]:
        cleaned = list(dict.fromkeys(value.strip().upper() for value in accessions if value.strip().upper().startswith(("GCA_", "GCF_"))))
        if len(cleaned) > settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:
            raise ValueError(f"NCBI enrichment supports at most {settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:,} unique accessions per job")
        cutoff = timezone.now() - timedelta(days=settings.NCBI_CACHE_DAYS)
        cached = {item.identifier: item.payload for item in EnrichmentProviderCache.objects.filter(provider=cls.key, identifier__in=cleaned, fetched_at__gte=cutoff)}
        missing = [value for value in cleaned if value not in cached]
        headers = {"Accept": "application/json", "User-Agent": "MetaGo-Select/1.0 (genomic metadata enrichment)"}
        if settings.NCBI_API_KEY:
            headers["api-key"] = settings.NCBI_API_KEY
        for offset in range(0, len(missing), cls.batch_size):
            batch = missing[offset:offset + cls.batch_size]
            encoded = quote(",".join(batch), safe=",")
            url = f"{settings.NCBI_DATASETS_API_URL}/genome/accession/{encoded}/dataset_report"
            response = cls._get(url, params={"page_size": 1000}, headers=headers)
            retrieved = timezone.now().isoformat()
            for report in response.json().get("reports", []):
                accession = report.get("accession", "").upper()
                if not accession:
                    continue
                report["_retrieved_at"] = retrieved
                report["_source_url"] = url
                EnrichmentProviderCache.objects.update_or_create(provider=cls.key, identifier=accession, defaults={"payload": report})
                cached[accession] = report
        return cached

    @staticmethod
    def _preferred(reports: list[dict]) -> list[dict]:
        level = {"Complete Genome": 4, "Chromosome": 3, "Scaffold": 2, "Contig": 1}
        return sorted(reports, key=lambda report: (
            bool(nested(report, "assembly_info.refseq_category")),
            report.get("accession", "").startswith("GCF_"),
            nested(report, "assembly_info.assembly_status") == "current",
            level.get(nested(report, "assembly_info.assembly_level"), 0),
        ), reverse=True)

    @classmethod
    def _fetch_related(cls, identifier_type: str, identifiers: list[str]) -> dict[str, list[dict]]:
        route = {"biosample_accession": "biosample", "bioproject_accession": "bioproject"}[identifier_type]
        cleaned = list(dict.fromkeys(str(value).strip().upper() for value in identifiers if str(value).strip()))
        if len(cleaned) > settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:
            raise ValueError(f"NCBI enrichment supports at most {settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:,} unique identifiers per job")
        headers = {"Accept": "application/json", "User-Agent": "MetaGo-Select/1.0 (genomic metadata enrichment)"}
        if settings.NCBI_API_KEY:
            headers["api-key"] = settings.NCBI_API_KEY
        cutoff = timezone.now() - timedelta(days=settings.NCBI_CACHE_DAYS)
        provider_key = f"{cls.key}_{route}_assemblies"
        cached = {item.identifier: item.payload.get("reports", []) for item in EnrichmentProviderCache.objects.filter(provider=provider_key, identifier__in=cleaned, fetched_at__gte=cutoff)}
        resolved = {identifier: reports for identifier, reports in cached.items() if reports}
        for identifier in (value for value in cleaned if value not in cached):
            url = f"{settings.NCBI_DATASETS_API_URL}/genome/{route}/{quote(identifier, safe='')}/dataset_report"
            reports, token = [], None
            while True:
                params = {"page_size": 1000}
                if token:
                    params["page_token"] = token
                response = cls._get(url, params=params, headers=headers)
                payload = response.json()
                reports.extend(payload.get("reports", []))
                token = payload.get("next_page_token")
                if not token or len(reports) >= settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:
                    break
            if reports:
                retrieved = timezone.now().isoformat()
                ranked = cls._preferred(reports[:settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS])
                accessions = [report.get("accession", "") for report in ranked if report.get("accession")]
                for report in ranked:
                    report["_retrieved_at"], report["_source_url"] = retrieved, url
                    report["_resolution_match_count"] = len(reports)
                    report["_resolved_accessions"] = ";".join(accessions)
                    report["_resolution_policy"] = "preferred assembly: RefSeq/reference/current/completeness; all accessions retained"
                resolved[identifier] = ranked
                EnrichmentProviderCache.objects.update_or_create(provider=provider_key, identifier=identifier, defaults={"payload": {"reports": ranked}})
        return resolved

    @classmethod
    def resolve(cls, identifiers: dict[str, list[str]]) -> dict[tuple[str, str], list[dict]]:
        resolved = {}
        assembly = cls.fetch(identifiers.get("assembly_accession", []))
        for identifier, report in assembly.items():
            report["_resolution_match_count"] = 1
            report["_resolved_accessions"] = report.get("accession", identifier)
            report["_resolution_policy"] = "exact assembly accession"
            resolved[("assembly_accession", identifier)] = [report]
        for kind in ("biosample_accession", "bioproject_accession"):
            for identifier, reports in cls._fetch_related(kind, identifiers.get(kind, [])).items():
                resolved[(kind, identifier)] = reports
        sra_values = list(dict.fromkeys(str(value).strip().upper() for value in identifiers.get("sra_run_accession", []) if str(value).strip()))
        if len(sra_values) > settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:
            raise ValueError(f"NCBI enrichment supports at most {settings.NCBI_ENRICHMENT_MAX_IDENTIFIERS:,} unique identifiers per job")
        headers = {"Accept": "application/json", "User-Agent": "MetaGo-Select/1.0 (genomic metadata enrichment)"}
        cutoff = timezone.now() - timedelta(days=settings.NCBI_CACHE_DAYS)
        sra_cached = {item.identifier: item.payload.get("reports", []) for item in EnrichmentProviderCache.objects.filter(provider=f"{cls.key}_sra_assemblies", identifier__in=sra_values, fetched_at__gte=cutoff)}
        for sra, reports in sra_cached.items():
            if reports:
                resolved[("sra_run_accession", sra)] = reports
        for sra in (value for value in sra_values if value not in sra_cached):
            search = cls._get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi", params={"db": "sra", "term": f"{sra}[Accession]", "retmode": "json"}, headers=headers)
            ids = search.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                continue
            summary = cls._get("https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi", params={"db": "sra", "id": ids[0], "retmode": "json"}, headers=headers)
            record = summary.json().get("result", {}).get(ids[0], {})
            xml = record.get("expxml", "")
            biosample = re.search(r"<Biosample>([^<]+)</Biosample>", xml, re.I)
            bioproject = re.search(r"<Bioproject>([^<]+)</Bioproject>", xml, re.I)
            linked = None
            if biosample:
                linked = cls._fetch_related("biosample_accession", [biosample.group(1)]).get(biosample.group(1).upper())
            if not linked and bioproject:
                linked = cls._fetch_related("bioproject_accession", [bioproject.group(1)]).get(bioproject.group(1).upper())
            if linked:
                for report in linked:
                    report["_resolution_policy"] = f"SRA run resolved through {'BioSample' if biosample else 'BioProject'}; " + report["_resolution_policy"]
                resolved[("sra_run_accession", sra)] = linked
                EnrichmentProviderCache.objects.update_or_create(provider=f"{cls.key}_sra_assemblies", identifier=sra, defaults={"payload": {"reports": linked}})
        return resolved

    @classmethod
    def apply(cls, job) -> tuple[int, list[str]]:
        target = quote_identifier(job.dataset.storage_table)
        raw_mappings = job.identifier_mappings or [{"column_id": job.source_column_id, "identifier_type": job.identifier_type, "priority": 0}]
        columns = {column.id: column for column in job.dataset.columns.filter(id__in=[item["column_id"] for item in raw_mappings])}
        supported = {"assembly_accession", "biosample_accession", "bioproject_accession", "sra_run_accession"}
        mappings = [item for item in raw_mappings if item["identifier_type"] in supported and item["column_id"] in columns]
        with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH) as connection:
            identifiers = {kind: [str(row[0]) for mapping in mappings if mapping["identifier_type"] == kind for row in connection.execute(f"SELECT DISTINCT {quote_identifier(columns[mapping['column_id']].name)} FROM {target} WHERE {quote_identifier(columns[mapping['column_id']].name)} IS NOT NULL").fetchall()] for kind in supported}
        reports = cls.resolve(identifiers)
        if job.relationship_policy == "unique_only":
            reports = {key: matches for key, matches in reports.items() if len(matches) == 1}
        rows = []
        for (kind, identifier), matches in reports.items():
            report = matches[0]
            rows.append([kind, identifier, *[nested(report, path) for _, _, path, _ in NCBI_FIELDS]])
        with duckdb.connect(settings.GENERIC_DATA_DATABASE_PATH) as connection:
            existing = {row[0] for row in connection.execute(f"DESCRIBE {target}").fetchall()}
            for name, field_type, _, description in NCBI_FIELDS:
                if name not in existing:
                    connection.execute(f"ALTER TABLE {target} ADD COLUMN {quote_identifier(name)} {field_type}")
                DatasetColumn.objects.update_or_create(dataset=job.dataset, name=name, defaults={"data_type": field_type, "description": description, "semantic_status": "known", "question": "", "sample_values": []})
                connection.execute(f"UPDATE {target} SET {quote_identifier(name)} = NULL")
            if rows:
                definitions = ", ".join(["identifier_type VARCHAR", "identifier VARCHAR", *[f"{quote_identifier(name)} {field_type}" for name, field_type, _, _ in NCBI_FIELDS]])
                connection.execute(f"CREATE TEMP TABLE ncbi_results ({definitions})")
                placeholders = ",".join("?" for _ in range(len(NCBI_FIELDS) + 2))
                connection.executemany(f"INSERT INTO ncbi_results VALUES ({placeholders})", rows)
                assignments = ", ".join(f"{quote_identifier(name)} = source.{quote_identifier(name)}" for name, _, _, _ in NCBI_FIELDS)
                clauses = []
                for mapping in mappings:
                    source_column = quote_identifier(columns[mapping["column_id"]].name)
                    kind = mapping["identifier_type"]
                    connection.execute(f"UPDATE {target} target SET {assignments} FROM ncbi_results source WHERE target.ncbi_current_accession IS NULL AND source.identifier_type = ? AND upper(trim(cast(target.{source_column} AS VARCHAR))) = source.identifier", [kind])
                    clauses.append(f"EXISTS (SELECT 1 FROM ncbi_results source WHERE source.identifier_type = '{kind}' AND upper(trim(cast(target.{source_column} AS VARCHAR))) = source.identifier)")
                matched = connection.execute(f"SELECT count(*) FROM {target} target WHERE {' OR '.join(clauses)}").fetchone()[0]
            else:
                matched = 0
        return matched, [field[0] for field in NCBI_FIELDS]
