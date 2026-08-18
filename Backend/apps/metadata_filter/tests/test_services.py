from django.test import SimpleTestCase

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, FilterPlanner, MetadataQueryService


class FilterPlannerTests(SimpleTestCase):
    def test_combines_supported_filters(self):
        filters, changes, follow_up = FilterPlanner.update(
            DEFAULT_FILTERS,
            "Strict human-associated complete genomes with fever, score above 80, top 25",
        )
        self.assertIsNone(follow_up)
        self.assertEqual(filters["confidence_mode"], "strict")
        self.assertTrue(filters["human_host_only"])
        self.assertEqual(filters["levels"], ["Complete Genome"])
        self.assertEqual(filters["symptoms"], ["fever"])
        self.assertEqual(filters["min_reference_score"], 80)
        self.assertEqual(filters["max_results"], 25)
        self.assertGreater(len(changes), 4)

    def test_ambiguous_message_requests_clarification(self):
        _, changes, follow_up = FilterPlanner.update({}, "Help me search")
        self.assertEqual(changes, [])
        self.assertIn("strict", follow_up)

    def test_query_uses_parameters_for_user_values(self):
        term = "x%' OR 1=1 --"
        sql, params = MetadataQueryService.build_query(
            {**DEFAULT_FILTERS, "organism_terms": [term]}
        )
        self.assertNotIn(term, sql)
        self.assertIn(f"%{term.casefold()}%", params)

    def test_balanced_cough_expands_related_symptoms(self):
        symptom_terms, disease_terms = MetadataQueryService.expanded_terms("cough", "balanced")
        self.assertIn("cough", symptom_terms)
        self.assertIn("productive cough", symptom_terms)
        self.assertEqual(disease_terms, [])

    def test_broad_cough_adds_related_disease_terms(self):
        symptom_terms, disease_terms = MetadataQueryService.expanded_terms("cough", "broad")
        self.assertIn("breathing difficulties", symptom_terms)
        self.assertIn("pneumonia", disease_terms)

    def test_strict_requires_direct_assembly_evidence(self):
        sql, _ = MetadataQueryService.build_query(
            {**DEFAULT_FILTERS, "confidence_mode": "strict", "symptoms": ["cough"]}
        )
        self.assertIn("evidence_scope = 'direct_assembly'", sql)

    def test_balanced_excludes_genus_inference(self):
        sql, _ = MetadataQueryService.build_query(
            {**DEFAULT_FILTERS, "confidence_mode": "balanced", "symptoms": ["cough"]}
        )
        self.assertIn("evidence_scope IN ('direct_assembly', 'species_inference', 'none')", sql)

    def test_broad_keeps_genus_candidates_for_ranking(self):
        sql, _ = MetadataQueryService.build_query(
            {**DEFAULT_FILTERS, "confidence_mode": "broad", "symptoms": ["cough"]}
        )
        self.assertIn("WHEN 'genus_inference' THEN -10", sql)
