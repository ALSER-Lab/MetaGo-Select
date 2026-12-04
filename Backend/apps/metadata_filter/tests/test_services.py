from unittest.mock import patch

from django.test import SimpleTestCase

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, FilterPlanner, LLMFilterPlanner, MetadataQueryService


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

    def test_mixed_human_and_agricultural_clues_are_not_mapped_to_symptoms(self):
        current = {**DEFAULT_FILTERS, "symptoms": ["cough"]}
        filters, changes, follow_up, source = LLMFilterPlanner.plan_with_fallback(
            current, "My hair is falling out and my crops are failing"
        )
        self.assertEqual(filters["symptoms"], ["cough"])
        self.assertEqual(changes, [])
        self.assertIn("crop failure as a human symptom", follow_up)
        self.assertIn("shared environmental/toxin exposure", follow_up)
        self.assertEqual(source, "schema-aware validation")

    def test_agricultural_only_request_asks_for_supported_interpretation(self):
        filters, changes, follow_up, _ = LLMFilterPlanner.plan_with_fallback(
            DEFAULT_FILTERS, "Find whatever is causing crop blight and poor harvests"
        )
        self.assertEqual(filters["symptoms"], [])
        self.assertEqual(changes, [])
        self.assertIn("plant-health outcome", follow_up)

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


class ValidationFindingFixTests(SimpleTestCase):
    """Regression tests for problems found by scripts/evaluate_planner.py (see VALIDATION_RESULTS.md)."""

    def test_synonyms_map_to_catalog_symptom_words(self):
        from apps.metadata_filter.domain.services import normalize_symptoms

        self.assertEqual(
            normalize_symptoms(["Febrile illness", "diarrhoea", "skin rash", "throwing up", "Diarrhea"]),
            ["fever", "diarrhea", "rash", "vomiting"],
        )
        self.assertEqual(normalize_symptoms(["hair loss"]), ["hair loss"])

    def test_start_over_resets_every_field_without_calling_the_model(self):
        current = {**DEFAULT_FILTERS, "symptoms": ["rash"], "min_reference_score": 80,
                   "max_results": 50, "confidence_mode": "strict", "official_only": True}
        with patch.object(LLMFilterPlanner, "plan") as model:
            filters, changes, follow_up, _ = LLMFilterPlanner.plan_with_fallback(current, "Start over please.")
        model.assert_not_called()
        self.assertEqual(filters, DEFAULT_FILTERS)
        self.assertEqual(changes, ["reset all filters"])
        self.assertIsNone(follow_up)

    def test_start_over_with_new_request_plans_from_defaults(self):
        current = {**DEFAULT_FILTERS, "symptoms": ["rash"], "min_reference_score": 80}
        with patch.object(LLMFilterPlanner, "configured", return_value=False):
            filters, _, _, source = LLMFilterPlanner.plan_with_fallback(current, "start over with complete genomes")
        self.assertEqual(source, "deterministic fallback")
        self.assertEqual(filters["levels"], ["Complete Genome"])
        self.assertEqual(filters["symptoms"], [])
        self.assertEqual(filters["min_reference_score"], 0)

    def test_pet_illness_asks_instead_of_searching(self):
        current = {**DEFAULT_FILTERS, "symptoms": ["cough"]}
        filters, changes, follow_up, source = LLMFilterPlanner.plan_with_fallback(
            current, "My dog has diarrhea, which bacteria should I look at?"
        )
        self.assertEqual(filters["symptoms"], ["cough"])
        self.assertEqual(changes, [])
        self.assertIn("animal-health", follow_up)
        self.assertEqual(source, "schema-aware validation")

    def test_animal_and_human_clues_ask_about_shared_organism(self):
        _, _, follow_up, _ = LLMFilterPlanner.plan_with_fallback(
            DEFAULT_FILTERS, "The chickens on our farm are dying and the farmers have a cough"
        )
        self.assertIn("spreads between animals and people", follow_up)

    def test_human_only_request_is_not_caught_by_animal_guard(self):
        from apps.metadata_filter.domain.services import RequestScopeGuard

        self.assertIsNone(RequestScopeGuard.clarify("Bacteria that make people cough, top 50"))
        self.assertIsNone(RequestScopeGuard.clarify("Legionella that infect humans"))

    def test_balanced_accepts_curated_species_knowledge(self):
        sql, _ = MetadataQueryService.build_query(
            {**DEFAULT_FILTERS, "confidence_mode": "balanced", "symptoms": ["vomiting"]}
        )
        self.assertIn("confidence_tiers LIKE '%curated%'", sql)

    def test_generic_words_are_not_organism_filters(self):
        from apps.metadata_filter.domain.services import clean_organism_terms

        self.assertEqual(clean_organism_terms(["Bacteria", "pathogens", "Legionella", "legionella"]), ["legionella"])

    def test_reply_does_not_mention_dropped_generic_organism_terms(self):
        import json as _json
        from types import SimpleNamespace

        plan = {
            "filters": {**DEFAULT_FILTERS, "levels": ["Complete Genome"], "symptoms": ["pneumonia"], "organism_terms": ["bacteria"]},
            "should_query": True,
            "assistant_question": None,
            "change_summary": ["Added 'Complete Genome' to levels.", "Added 'pneumonia' to symptoms.", "Added 'bacteria' to organism_terms."],
        }
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=_json.dumps(plan)))])
        with patch("apps.metadata_filter.domain.services.OpenAI") as client:
            client.return_value.chat.completions.create.return_value = response
            filters, changes, question = LLMFilterPlanner.plan({}, "Complete genomes of bacteria linked to pneumonia")
        self.assertEqual(filters["organism_terms"], [])
        self.assertEqual(changes, ["Added 'Complete Genome' to levels.", "Added 'pneumonia' to symptoms."])
        self.assertIsNone(question)
