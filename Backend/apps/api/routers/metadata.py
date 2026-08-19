from django.http import HttpRequest, StreamingHttpResponse
from ninja import Router

from apps.conversations.domain.services import ConversationService
from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService
from apps.metadata_filter.models import FilterSession

router = Router(tags=["Metadata filtering"])


@router.get("/state/{conversation_id}")
def state(request: HttpRequest, conversation_id: int):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session, _ = FilterSession.objects.select_related("dataset").get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
    dataset = None
    if session.dataset:
        dataset = {"id": str(session.dataset.id), "name": session.dataset.name, "row_count": session.dataset.row_count}
    return {"success": True, "data": {"filters": session.filters, "dataset": dataset, "result_count": session.last_result_count, "query_ms": session.last_query_ms}}


@router.get("/export/{conversation_id}")
def export(request: HttpRequest, conversation_id: int, all_matches: bool = False, accession_only: bool = False):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session, _ = FilterSession.objects.get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
    response = StreamingHttpResponse(
        MetadataQueryService.stream_csv(session.filters, all_matches=all_matches, accession_only=accession_only),
        content_type="text/csv",
    )
    suffix = "accessions" if accession_only else ("all" if all_matches else "preview")
    response["Content-Disposition"] = f'attachment; filename="metago-selection-{conversation_id}-{suffix}.csv"'
    return response
