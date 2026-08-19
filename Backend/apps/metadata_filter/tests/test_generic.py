import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import duckdb

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.metadata_filter.domain.generic import (
    DatasetImportService,
    DatasetSemanticProfiler,
    GenericQueryService,
)
from apps.metadata_filter.domain.enrichment import EnrichmentService, catalog
from apps.metadata_filter.domain.providers import NCBIAssemblyProvider
from apps.metadata_filter.models import DatasetColumn, DatasetProfile, EnrichmentJob
from apps.users.models import User
from rest_framework_simplejwt.tokens import AccessToken


class GenericDatasetTests(TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.settings_override = override_settings(
            GENERIC_DATA_DATABASE_PATH=str(Path(self.temporary.name) / "datasets.duckdb"),
            METADATA_DATABASE_PATH=str(Path(self.temporary.name) / "source.duckdb"),
            REMOTE_ENRICHMENT_DATABASE_PATH=str(Path(self.temporary.name) / "remote.duckdb"),
            OPENROUTER_API_KEY="",
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.user = User.objects.create_user(username="tester", email="tester@example.com", password="password")
        with duckdb.connect(str(Path(self.temporary.name) / "source.duckdb")) as connection:
            connection.execute("""CREATE TABLE genome_metadata AS SELECT
                'GCF_TEST.1'::VARCHAR assembly, 'Test organism'::VARCHAR scientific_name,
                42::BIGINT species_tax_id, 'bacteria'::VARCHAR organism_group, 'Complete Genome'::VARCHAR "level",
                98.5::DOUBLE reference_suitability_score, 'excellent'::VARCHAR reference_suitability_tier,
                true::BOOLEAN official_reference, 'curated reference'::VARCHAR selection_reason,
                4::BIGINT genus_tax_id, 'Testus'::VARCHAR genus_name, 3::BIGINT family_tax_id,
                'Testaceae'::VARCHAR family_name, 2::BIGINT order_tax_id, 'Testales'::VARCHAR order_name,
                true::BOOLEAN human_host_evidence, 'test disease'::VARCHAR diseases, 'cough'::VARCHAR symptoms,
                'curated'::VARCHAR confidence_tiers, 'direct_assembly'::VARCHAR evidence_scope,
                'GCF_TEST.1'::VARCHAR evidence_assemblies, '42'::VARCHAR evidence_tax_ids""")

    def upload(self):
        uploaded = SimpleUploadedFile(
            "animals.csv",
            b"animal_name,body_mass,habitat\nfox,14,forest\nwhale,30000,ocean\nfox,12,grassland\n",
            content_type="text/csv",
        )
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            return DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Animals")

    def auth(self):
        return {"HTTP_AUTHORIZATION": f"Bearer {AccessToken.for_user(self.user)}"}

    def test_import_profiles_rows_columns_and_samples(self):
        dataset = self.upload()
        self.assertEqual(dataset.row_count, 3)
        self.assertEqual(dataset.columns.count(), 3)
        self.assertIn("fox", dataset.columns.get(name="animal_name").sample_values)
        self.assertEqual(len(dataset.sha256), 64)

    def test_storage_reconciliation_marks_missing_uploaded_table_failed(self):
        dataset = self.upload()
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb")) as connection:
            connection.execute(f'DROP TABLE "{dataset.storage_table}"')
        call_command("reconcile_dataset_storage")
        dataset.refresh_from_db()
        self.assertEqual(dataset.status, "failed")
        self.assertIn("missing", dataset.error_message)

    def test_authenticated_upload_api_accepts_multipart_csv(self):
        uploaded = SimpleUploadedFile("tiny.csv", b"city,value\nBoston,2\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            response = self.client.post(
                "/api/v1/datasets/upload",
                {"name": "Tiny", "file": uploaded},
                **self.auth(),
            )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["data"]["row_count"], 1)

    def test_expired_or_invalid_token_returns_401_instead_of_server_error(self):
        response = self.client.get("/api/v1/datasets/", HTTP_AUTHORIZATION="Bearer expired-token")
        self.assertEqual(response.status_code, 401)

    def test_built_in_catalog_endpoint_reports_actual_source(self):
        response = self.client.get("/api/v1/datasets/built-in", **self.auth())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.json()["data"]["available"])
        self.assertEqual(response.json()["data"]["row_count"], 1)
        self.assertIn("symptoms", response.json()["data"]["columns"])

    def test_generic_query_uses_validated_columns_and_parameters(self):
        dataset = self.upload()
        plan = {
            "conditions": [{"column": "animal_name", "operator": "contains", "value": "fox%' OR 1=1 --"}],
            "sort": [{"column": "body_mass", "direction": "desc"}],
            "limit": 100,
        }
        sql, params = GenericQueryService.build_query(dataset, plan)
        self.assertNotIn("OR 1=1", sql)
        self.assertIn("or 1=1", params[0])

    def test_contains_any_builds_parameterized_or_filter(self):
        dataset = self.upload()
        plan = {"conditions": [{"column": "habitat", "operator": "contains_any", "value": "forest, ocean"}], "sort": [], "limit": 100}
        sql, params = GenericQueryService.build_query(dataset, plan)
        self.assertIn(" OR ", sql)
        self.assertEqual(params[:2], ["%forest%", "%ocean%"])
        rows, count, _ = GenericQueryService.execute(dataset, plan)
        self.assertEqual(count, 2)
        self.assertEqual(len(rows), 2)

    def test_all_match_export_is_not_limited_by_preview(self):
        dataset = self.upload()
        plan = {"conditions": [], "sort": [], "limit": 1}
        preview = "".join(GenericQueryService.stream_csv(dataset, plan, all_matches=False))
        complete = "".join(GenericQueryService.stream_csv(dataset, plan, all_matches=True))
        self.assertEqual(len(preview.splitlines()), 2)
        self.assertEqual(len(complete.splitlines()), 4)

    def test_user_definition_is_persistable(self):
        dataset = self.upload()
        column = DatasetColumn.objects.get(dataset=dataset, name="habitat")
        column.description = "The environment where the observed animal lives."
        column.semantic_status = "user_defined"
        column.save()
        column.refresh_from_db()
        self.assertEqual(column.semantic_status, "user_defined")

    def test_definition_api_uses_stable_column_id(self):
        dataset = self.upload()
        column = dataset.columns.get(name="habitat")
        response = self.client.put(
            f"/api/v1/datasets/{dataset.id}/columns/{column.id}/definition",
            data='{"description":"The environment where the observed animal lives."}',
            content_type="application/json",
            **self.auth(),
        )
        self.assertEqual(response.status_code, 200, response.content)
        column.refresh_from_db()
        self.assertEqual(column.semantic_status, "user_defined")

    @override_settings(OPENROUTER_API_KEY="")
    def test_natural_language_column_definition_is_extracted_without_guessing(self):
        definitions = DatasetSemanticProfiler.extract_user_definitions(
            ["xq"], "The column xq means the laboratory's internal specimen quality code."
        )
        self.assertEqual(definitions[0]["column"], "xq")
        self.assertIn("specimen quality", definitions[0]["description"])
        self.assertEqual(
            DatasetSemanticProfiler.extract_user_definitions(["xq"], "Show rows where xq is high"),
            [],
        )

    def test_enrichment_catalog_detects_accession_and_applies_selected_pack(self):
        uploaded = SimpleUploadedFile("genomes.csv", b"assembly,tax_id,value\nGCF_TEST.1,999,7\nUNKNOWN,42,8\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Genomes")
        source_column = dataset.columns.get(name="assembly")
        tax_column = dataset.columns.get(name="tax_id")
        mappings = [{"column": source_column, "identifier_type": "assembly_accession"}, {"column": tax_column, "identifier_type": "tax_id"}]
        self.assertIn("assembly_accession", catalog(dataset)["detected_identifier_types"])
        job = EnrichmentService.start(dataset, mappings, ["organism_identity", "pathogen_clinical"])
        preview = EnrichmentService.preview(dataset, mappings, ["organism_identity", "pathogen_clinical"])
        self.assertEqual(preview["matched_rows"], 2)
        self.assertEqual(preview["unmatched_rows"], 0)
        self.assertEqual(preview["conflicting_rows"], 1)
        self.assertIn("enrich_symptoms", preview["fields"])
        EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.progress, 50)
        EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "complete")
        self.assertEqual(job.matched_rows, 2)
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb"), read_only=True) as connection:
            rows = connection.execute(f'SELECT enrich_scientific_name, enrich_symptoms, enrich_match_method FROM "{dataset.storage_table}" ORDER BY value').fetchall()
        self.assertEqual(rows[0], ("Test organism", "cough", "exact_assembly_accession"))
        self.assertEqual(rows[1], ("Test organism", "cough", "exact_species_taxid_fallback"))
        removed = EnrichmentService.remove_all(dataset)
        self.assertIn("enrich_symptoms", removed["removed_columns"])
        job.refresh_from_db()
        self.assertEqual(job.status, "reverted")
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb"), read_only=True) as connection:
            columns = {row[0] for row in connection.execute(f'DESCRIBE "{dataset.storage_table}"').fetchall()}
        self.assertNotIn("enrich_symptoms", columns)

    def test_deleting_uploaded_dataset_removes_protected_enrichment_history(self):
        uploaded = SimpleUploadedFile("delete.csv", b"assembly_accession\nGCF_TEST.1\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Delete me")
        column = dataset.columns.get(name="assembly_accession")
        job = EnrichmentService.start(dataset, [{"column": column, "identifier_type": "assembly_accession"}], ["organism_identity"])
        response = self.client.delete(f"/api/v1/datasets/{dataset.id}", **self.auth())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertFalse(DatasetProfile.objects.filter(id=dataset.id).exists())
        self.assertFalse(EnrichmentJob.objects.filter(id=job.id).exists())

    def test_versioned_snapshot_packs_enrich_exact_ids_and_handle_ambiguity(self):
        remote = Path(self.temporary.name) / "remote.duckdb"
        with duckdb.connect(str(remote)) as connection:
            connection.execute("""CREATE TABLE gtdb_taxonomy AS SELECT 'GCF_TEST.1' assembly_accession,
                '232.0' gtdb_release, 'd__Bacteria' gtdb_domain, 'p__Test' gtdb_phylum,
                'c__Test' gtdb_class, 'o__Testales' gtdb_order, 'f__Testaceae' gtdb_family,
                'g__Testus' gtdb_genus, 's__Testus organism' gtdb_species,
                'https://gtdb.example/release' gtdb_source_url, '2026-08-19T00:00:00Z' gtdb_retrieved_at""")
            connection.execute("""CREATE TABLE pathogen_detection AS SELECT * FROM (VALUES
                ('GCA_A.1','PD1','First','SAMN1','PRJNA1','SRR1','','blaA','','','','1','2','https://ncbi.example/1','2026-08-19T00:00:00Z','Test'),
                ('GCF_B.1','PD1','Second','SAMN2','PRJNA1','SRR2','','blaB','','','','1','2','https://ncbi.example/1','2026-08-19T00:00:00Z','Test'))
                t(assembly_accession,pd_snapshot,pd_scientific_name,pd_biosample_accession,pd_bioproject_accession,pd_sra_runs,pd_outbreak,pd_amr_genotypes,pd_ast_phenotypes,pd_stress_genotypes,pd_virulence_genotypes,pd_amrfinder_version,pd_refgene_db_version,pd_source_url,pd_retrieved_at,pd_organism_group)""")
        uploaded = SimpleUploadedFile("snapshots.csv", b"assembly_accession,bioproject_accession\nGCF_TEST.1,PRJNA1\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Snapshots")
        mappings = [
            {"column": dataset.columns.get(name="assembly_accession"), "identifier_type": "assembly_accession"},
            {"column": dataset.columns.get(name="bioproject_accession"), "identifier_type": "bioproject_accession"},
        ]
        available = {pack["key"]: pack for pack in catalog(dataset)["packs"]}
        self.assertTrue(available["gtdb_taxonomy"]["available"])
        self.assertEqual(EnrichmentService.preview(dataset, mappings, ["pathogen_detection"], "unique_only")["matched_rows"], 0)
        job = EnrichmentService.start(dataset, mappings, ["gtdb_taxonomy", "pathogen_detection"])
        EnrichmentService.advance(job)
        EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "complete")
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb"), read_only=True) as connection:
            row = connection.execute(f'SELECT gtdb_release, gtdb_species, pd_scientific_name, pd_amr_genotypes FROM "{dataset.storage_table}"').fetchone()
        self.assertEqual(row, ("232.0", "s__Testus organism", "First", "blaA"))
        removed = EnrichmentService.remove_all(dataset)
        self.assertIn("gtdb_species", removed["removed_columns"])
        self.assertIn("pd_amr_genotypes", removed["removed_columns"])

    @patch("apps.metadata_filter.domain.providers.requests.get")
    def test_live_ncbi_provider_adds_independent_biosample_metadata(self, get):
        response = get.return_value
        response.raise_for_status.return_value = None
        response.json.return_value = {"reports": [{
            "accession": "GCF_TEST.1", "current_accession": "GCF_TEST.1",
            "organism": {"tax_id": 42, "organism_name": "Test organism", "infraspecific_names": {"strain": "T1"}},
            "assembly_info": {"assembly_level": "Complete Genome", "biosample": {"accession": "SAMN1", "host": "human", "geo_loc_name": "USA"}},
            "assembly_stats": {"total_sequence_length": "1234", "number_of_contigs": 1, "contig_n50": 1234, "gc_percent": 50.0},
        }]}
        uploaded = SimpleUploadedFile("genomes.csv", b"assembly_accession\nGCF_TEST.1\nUNKNOWN\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="NCBI")
        source_column = dataset.columns.get(name="assembly_accession")
        job = EnrichmentService.start(dataset, [{"column": source_column, "identifier_type": "assembly_accession"}], ["ncbi_assembly_biosample"])
        EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "complete")
        self.assertEqual(job.matched_rows, 1)
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb"), read_only=True) as connection:
            row = connection.execute(f'SELECT ncbi_biosample_accession, ncbi_host, ncbi_total_sequence_length FROM "{dataset.storage_table}" WHERE assembly_accession = ?', ["GCF_TEST.1"]).fetchone()
        self.assertEqual(row, ("SAMN1", "human", 1234))
        get.assert_called_once()

    @patch("apps.metadata_filter.domain.providers.requests.get")
    def test_biosample_identifier_resolves_multiple_assemblies_without_duplicating_rows(self, get):
        get.return_value.raise_for_status.return_value = None
        get.return_value.json.return_value = {"reports": [
            {"accession": "GCA_TEST.1", "current_accession": "GCA_TEST.1", "organism": {"organism_name": "Draft"}, "assembly_info": {"assembly_level": "Contig", "assembly_status": "current", "biosample": {"accession": "SAMN1"}}},
            {"accession": "GCF_TEST.2", "current_accession": "GCF_TEST.2", "organism": {"organism_name": "Preferred"}, "assembly_info": {"assembly_level": "Complete Genome", "assembly_status": "current", "refseq_category": "reference genome", "biosample": {"accession": "SAMN1"}}},
        ]}
        uploaded = SimpleUploadedFile("samples.csv", b"biosample_accession,value\nSAMN1,7\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="BioSamples")
        column = dataset.columns.get(name="biosample_accession")
        mappings = [{"column": column, "identifier_type": "biosample_accession"}]
        preview = EnrichmentService.preview(dataset, mappings, ["ncbi_assembly_biosample"])
        self.assertEqual(preview["matched_rows"], 1)
        strict_preview = EnrichmentService.preview(dataset, mappings, ["ncbi_assembly_biosample"], "unique_only")
        self.assertEqual(strict_preview["matched_rows"], 0)
        job = EnrichmentService.start(dataset, mappings, ["ncbi_assembly_biosample"])
        EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "complete")
        with duckdb.connect(str(Path(self.temporary.name) / "datasets.duckdb"), read_only=True) as connection:
            row = connection.execute(f'SELECT count(*), max(ncbi_current_accession), max(ncbi_resolution_match_count), max(ncbi_resolved_accessions) FROM "{dataset.storage_table}"').fetchone()
        self.assertEqual(row, (1, "GCF_TEST.2", 2, "GCF_TEST.2;GCA_TEST.1"))

    @patch("apps.metadata_filter.domain.providers.time.sleep")
    @patch("apps.metadata_filter.domain.providers.requests.get")
    def test_ncbi_retries_rate_limit_then_succeeds(self, get, sleep):
        limited, success = MagicMock(status_code=429), MagicMock(status_code=200)
        limited.headers = {"Retry-After": "0.1"}
        success.headers = {}
        success.raise_for_status.return_value = None
        get.side_effect = [limited, success]
        result = NCBIAssemblyProvider._get("https://example.test", params={}, headers={})
        self.assertIs(result, success)
        self.assertEqual(get.call_count, 2)
        sleep.assert_called_once_with(0.1)

    @patch("apps.metadata_filter.domain.providers.requests.get")
    def test_ncbi_related_lookup_follows_pagination_and_caches_result(self, get):
        first, second = MagicMock(status_code=200), MagicMock(status_code=200)
        first.headers = second.headers = {}
        first.raise_for_status.return_value = second.raise_for_status.return_value = None
        first.json.return_value = {"reports": [{"accession": "GCA_PAGE.1"}], "next_page_token": "next"}
        second.json.return_value = {"reports": [{"accession": "GCF_PAGE.2"}]}
        get.side_effect = [first, second]
        resolved = NCBIAssemblyProvider._fetch_related("bioproject_accession", ["PRJNA1"])
        self.assertEqual(len(resolved["PRJNA1"]), 2)
        self.assertEqual(get.call_count, 2)
        again = NCBIAssemblyProvider._fetch_related("bioproject_accession", ["PRJNA1"])
        self.assertEqual(len(again["PRJNA1"]), 2)
        self.assertEqual(get.call_count, 2)

    def test_cancellation_is_not_overwritten_when_current_pack_finishes(self):
        uploaded = SimpleUploadedFile("cancel.csv", b"assembly_accession\nGCF_TEST.1\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Cancel")
        column = dataset.columns.get(name="assembly_accession")
        job = EnrichmentService.start(dataset, [{"column": column, "identifier_type": "assembly_accession"}], ["organism_identity"])

        def cancel_during_pack(active_job, pack):
            EnrichmentJob.objects.filter(id=active_job.id).update(status="canceled", current_stage="Canceled by user")
            return 1, []

        with patch.object(EnrichmentService, "_apply_pack", side_effect=cancel_during_pack):
            EnrichmentService.advance(job)
        job.refresh_from_db()
        self.assertEqual(job.status, "canceled")

    @patch("apps.api.routers.datasets.enqueue_enrichment")
    def test_failed_job_can_be_retried_and_is_visible_in_queue(self, enqueue):
        uploaded = SimpleUploadedFile("retry.csv", b"assembly_accession\nGCF_TEST.1\n", content_type="text/csv")
        with patch.object(DatasetSemanticProfiler, "profile", wraps=DatasetSemanticProfiler.fallback):
            dataset = DatasetImportService.import_upload(user=self.user, upload=uploaded, name="Retry")
        column = dataset.columns.get(name="assembly_accession")
        job = EnrichmentService.start(dataset, [{"column": column, "identifier_type": "assembly_accession"}], ["organism_identity"])
        EnrichmentJob.objects.filter(id=job.id).update(status="failed", error_message="temporary")
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(f"/api/v1/datasets/{dataset.id}/enrichment/jobs/{job.id}/retry", **self.auth())
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["data"]["status"], "queued")
        enqueue.assert_called_once_with(str(job.id))
        queue = self.client.get("/api/v1/datasets/jobs/enrichment", **self.auth())
        self.assertEqual(queue.status_code, 200, queue.content)
        self.assertEqual(queue.json()["data"][0]["dataset_name"], "Retry")
