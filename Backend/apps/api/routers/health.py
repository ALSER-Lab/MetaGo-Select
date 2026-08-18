from ninja import Router, Schema
from typing import Optional

router = Router(tags=["Health"], auth=None)


class HealthOutput(Schema):
    success: bool
    data: dict
    error: Optional[dict] = None


@router.get("/", response=HealthOutput)
def health_check(request):
    return {
        "success": True,
        "data": {"status": "ok"},
        "error": None,
    }
