import tempfile
from pathlib import Path
from types import SimpleNamespace

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, override_settings

from apps.api.routers.genomic_search import (
    _inspect_fastq,
    _interpretation_query,
    _load_rows,
    _rank,
)


CSV_CONTENT = """Assembly,Scientific name,Organism group,disease_name,symptom_name,confidence_tier,evidence_source,Host,Host disease,Isolation source,Source type
GCA_1,Example bacterium,Bacteria,respiratory infection,Fever,primary_direct,curated,Dog,,nasal swab,
GCA_2,Other fungus,Fungi,skin disease,Rash,primary_direct,curated,Human,,skin,
"""


class GenomicSearchTests(SimpleTestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        outputs = Path(self.tempdir.name)
        for filename in (
            "comprehensive_direct_only_associations.csv",
            "comprehensive_reference_disease_symptom_associations.csv",
            "comprehensive_reference_genomes_with_human_host_evidence.csv",
        ):
            (outputs / filename).write_text(CSV_CONTENT, encoding="utf-8")
        self.settings_override = override_settings(BIO_TEST_DATASET_DIR=outputs)
        self.settings_override.enable()

    def tearDown(self):
        self.settings_override.disable()
        self.tempdir.cleanup()

    def test_weighted_ranking_prioritizes_matching_symptom_and_context(self):
        rows = _load_rows("direct", 0)
        ranked = _rank(rows, "dog nasal fever", "weighted_fields", 10)
        self.assertEqual(ranked[0]["assembly"], "GCA_1")
        self.assertIn("fever", ranked[0]["matched_terms"])

    def test_row_limit_supports_dataset_size_benchmarks(self):
        self.assertEqual(len(_load_rows("direct", 1)), 1)
        self.assertEqual(len(_load_rows("direct", 0)), 2)

    @override_settings(BIO_TEST_MAX_UPLOAD_MB=1)
    def test_fastq_is_inspected_without_being_retained(self):
        upload = SimpleUploadedFile(
            "sample.fastq",
            b"@read-1\nACGT\n+\nIIII\n",
            content_type="text/plain",
        )
        result = _inspect_fastq(upload)
        self.assertEqual(result["format"], "FASTQ")
        self.assertEqual(result["reads_inspected"], 1)
        self.assertFalse(result["retained"])
        self.assertFalse(result["sequence_used_for_ranking"])

    def test_interpretation_is_flattened_into_ranking_terms(self):
        query = _interpretation_query({
            "host": "dog",
            "specimen_type": "nasal swab",
            "symptoms": ["cough", "fever"],
            "collection_context": ["kennel"],
            "suspected_categories": [],
            "key_terms": [],
        })
        self.assertEqual(query, "dog nasal swab cough fever kennel")
