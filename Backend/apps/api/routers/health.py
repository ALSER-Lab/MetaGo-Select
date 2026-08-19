from ninja import Router, Schema
from typing import Optional
from django.conf import settings
from django.db import connection
from django.http import JsonResponse
from redis import Redis

router = Router(tags=["Health"], auth=None)


class HealthOutput(Schema):
    success: bool
    data: dict
    error: Optional[dict] = None


@router.get("/", response=HealthOutput)
def health_check(request):
    return {"success": True, "data": {"status": "ok"}, "error": None}


@router.get("/ready")
def readiness_check(request):
    services = {"database": "down", "queue": "down"}
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        services["database"] = "ok"
        Redis.from_url(settings.CELERY_BROKER_URL).ping()
        services["queue"] = "ok"
    except Exception as exc:
        return JsonResponse({"success": False, "data": {"status": "degraded", "services": services}, "error": {"code": "DEPENDENCY_UNAVAILABLE", "message": str(exc)[:200]}}, status=503)
    return {"success": True, "data": {"status": "ok", "services": services}, "error": None}
