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
