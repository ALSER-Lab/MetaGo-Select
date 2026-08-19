import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from apps.metadata_filter.domain.generic import (
    DatasetImportService,
    DatasetSemanticProfiler,
    GenericQueryService,
)
from apps.metadata_filter.models import DatasetColumn
from apps.users.models import User
from rest_framework_simplejwt.tokens import AccessToken


class GenericDatasetTests(TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.settings_override = override_settings(
            GENERIC_DATA_DATABASE_PATH=str(Path(self.temporary.name) / "datasets.duckdb"),
            OPENROUTER_API_KEY="",
        )
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.user = User.objects.create_user(username="tester", email="tester@example.com", password="password")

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
