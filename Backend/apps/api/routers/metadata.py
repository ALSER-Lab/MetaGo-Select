from django.http import HttpRequest, JsonResponse, StreamingHttpResponse
from ninja import Router, Schema

from apps.conversations.domain.services import ConversationService
from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService
from apps.metadata_filter.domain.generic import GenericQueryService
from apps.metadata_filter.models import FilterSession

router = Router(tags=["Metadata filtering"])


class RemoveFilterInput(Schema):
    kind: str
    index: int


@router.get("/state/{conversation_id}")
def state(request: HttpRequest, conversation_id: int):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session, _ = FilterSession.objects.select_related("dataset").get_or_create(conversation=conversation, defaults={"filters": DEFAULT_FILTERS.copy()})
    dataset = None
    if session.dataset:
        dataset = {"id": str(session.dataset.id), "name": session.dataset.name, "row_count": session.dataset.row_count}
    return {"success": True, "data": {"filters": session.filters, "dataset": dataset, "result_count": session.last_result_count, "query_ms": session.last_query_ms}}


@router.post("/filters/{conversation_id}/remove")
def remove_filter(request: HttpRequest, conversation_id: int, payload: RemoveFilterInput):
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session = FilterSession.objects.select_related("dataset").get(conversation=conversation)
    if not session.dataset or payload.kind not in {"conditions", "sort"}:
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_FILTER", "message": "Only uploaded-dataset filters can be removed here."}}, status=400)
    plan = dict(session.filters)
    items = list(plan.get(payload.kind, []))
    if payload.index < 0 or payload.index >= len(items):
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_FILTER", "message": "Filter no longer exists."}}, status=400)
    items.pop(payload.index)
    plan[payload.kind] = items
    session.filters = plan
    _, count, elapsed = GenericQueryService.execute(session.dataset, plan)
    session.last_result_count, session.last_query_ms = count, elapsed
    session.save()
    return {"success": True, "data": {"filters": plan, "result_count": count, "query_ms": elapsed}, "error": None}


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
