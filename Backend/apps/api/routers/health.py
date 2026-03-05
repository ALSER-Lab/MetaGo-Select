from ninja import Router, Schema
from typing import Optional

router = Router(tags=["Health"])


class HealthCheckApi:

    class OutputSerializer(Schema):
        success: bool
        data: dict
        error: Optional[dict] = None

    @router.get("/", response=OutputSerializer)
    def get(self, request):
        return {
            "success": True,
            "data": {
                "status": "ok"
            },
            "error": None
        }