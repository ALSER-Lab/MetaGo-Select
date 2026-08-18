from django.http import HttpRequest, HttpResponse
from ninja import Router

from apps.conversations.domain.services import ConversationService
from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService
from apps.metadata_filter.models import FilterSession

router = Router(tags=["Metadata filtering"])


@router.get("/state/{conversation_id}")
def state(request: HttpRequest, conversation_id: int):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session, _ = FilterSession.objects.get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
    return {"success": True, "data": {"filters": session.filters, "result_count": session.last_result_count, "query_ms": session.last_query_ms}}


@router.get("/export/{conversation_id}")
def export(request: HttpRequest, conversation_id: int):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session, _ = FilterSession.objects.get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
    response = HttpResponse(MetadataQueryService.export_csv(session.filters), content_type="text/csv")
    response["Content-Disposition"] = f'attachment; filename="metago-selection-{conversation_id}.csv"'
    return response

