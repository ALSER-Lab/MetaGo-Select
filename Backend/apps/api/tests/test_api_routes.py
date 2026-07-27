from django.test import TestCase


class HealthRouteTests(TestCase):
    def test_health_check_does_not_require_authentication(self):
        response = self.client.get("/api/v1/health/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["data"]["status"], "ok")
