from django.http import HttpRequest, JsonResponse, StreamingHttpResponse
from django.utils import timezone
from django.db import transaction
from django.conf import settings
import duckdb
import re
from pathlib import Path
from ninja import File, Form, Router, Schema, UploadedFile

from apps.conversations.domain.services import ConversationService
from apps.metadata_filter.domain.generic import DatasetImportService, GenericQueryService, locked_duckdb, quote_identifier
from apps.metadata_filter.domain.enrichment import EnrichmentService, catalog, serialize_job
from apps.metadata_filter.models import DatasetProfile, EnrichmentJob, FilterSession
from apps.metadata_filter.tasks import enqueue_enrichment

router = Router(tags=["Datasets"])


class DefinitionInput(Schema):
    description: str


class BindInput(Schema):
    conversation_id: int


class EnrichmentInput(Schema):
    source_column_id: int | None = None
    identifier_type: str | None = None
    identifier_mappings: list[dict] | None = None
    packs: list[str]
    relationship_policy: str = "preferred"


def resolve_mappings(dataset: DatasetProfile, payload: EnrichmentInput):
    raw = payload.identifier_mappings or ([{"column_id": payload.source_column_id, "identifier_type": payload.identifier_type}] if payload.source_column_id and payload.identifier_type else [])
    mappings = []
    for priority, item in enumerate(raw):
        column = dataset.columns.get(id=int(item["column_id"]))
        mappings.append({"column": column, "identifier_type": str(item["identifier_type"]), "priority": priority})
    if not mappings:
        raise ValueError("Confirm at least one identifier mapping")
    return mappings


def serialize(dataset: DatasetProfile, *, include_columns=True):
    data = {
        "id": str(dataset.id), "name": dataset.name,
        "original_filename": dataset.original_filename, "source_format": dataset.source_format,
        "row_count": dataset.row_count, "status": dataset.status,
        "sha256": dataset.sha256,
        "error_message": dataset.error_message, "created_at": dataset.created_at.isoformat(),
    }
    if include_columns:
        data["columns"] = [{
            "id": column.id, "name": column.name, "data_type": column.data_type,
            "description": column.description, "semantic_status": column.semantic_status,
            "question": column.question, "sample_values": column.sample_values,
        } for column in dataset.columns.all()]
        latest_job = dataset.enrichment_jobs.order_by("-created_at").first()
        data["latest_enrichment"] = serialize_job(latest_job) if latest_job else None
    return data


@router.get("/")
def list_datasets(request: HttpRequest):
    datasets = DatasetProfile.objects.filter(owner=request.user).prefetch_related("columns").order_by("-created_at")
    return {"success": True, "data": [serialize(dataset) for dataset in datasets]}


@router.get("/built-in")
def built_in_catalog(request: HttpRequest):
    database_path = Path(settings.METADATA_DATABASE_PATH)
    if not database_path.exists():
        return {"success": True, "data": {"available": False, "name": "Built-in Genome Catalog", "row_count": 0, "columns": [], "description": "The local catalog has not been built yet."}, "error": None}
    with duckdb.connect(str(database_path), read_only=True) as connection:
        row_count = connection.execute("SELECT count(*) FROM genome_metadata").fetchone()[0]
        columns = [row[0] for row in connection.execute("DESCRIBE genome_metadata").fetchall()]
    return {"success": True, "data": {
        "available": True, "name": "Built-in Genome Catalog", "row_count": row_count,
        "columns": columns,
        "description": "MetaGo's read-only catalog of genome assemblies, reference rankings, taxonomy, and pathogen evidence.",
    }, "error": None}


@router.get("/jobs/enrichment")
def recent_enrichment_jobs(request: HttpRequest):
    jobs = EnrichmentJob.objects.filter(dataset__owner=request.user).select_related("dataset").order_by("-updated_at")[:25]
    return {"success": True, "data": [serialize_job(job) for job in jobs], "error": None}


@router.post("/upload")
def upload_dataset(request: HttpRequest, name: Form[str], file: File[UploadedFile]):
    try:
        dataset = DatasetImportService.import_upload(user=request.user, upload=file, name=name)
    except ValueError as exc:
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_DATASET", "message": str(exc)}}, status=400)
    return {"success": True, "data": serialize(dataset), "error": None}


@router.get("/{dataset_id}/enrichment/catalog")
def enrichment_catalog(request: HttpRequest, dataset_id: str):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    return {"success": True, "data": catalog(dataset), "error": None}


@router.post("/{dataset_id}/enrichment/preview")
def preview_enrichment(request: HttpRequest, dataset_id: str, payload: EnrichmentInput):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    try:
        data = EnrichmentService.preview(dataset, resolve_mappings(dataset, payload), payload.packs, payload.relationship_policy)
    except (ValueError, KeyError, TypeError) as exc:
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_ENRICHMENT", "message": str(exc)}}, status=400)
    return {"success": True, "data": data, "error": None}


@router.delete("/{dataset_id}/enrichment")
def remove_enrichment(request: HttpRequest, dataset_id: str):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    return {"success": True, "data": EnrichmentService.remove_all(dataset), "error": None}


@router.post("/{dataset_id}/enrichment/jobs")
def start_enrichment(request: HttpRequest, dataset_id: str, payload: EnrichmentInput):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    try:
        job = EnrichmentService.start(dataset, resolve_mappings(dataset, payload), payload.packs, payload.relationship_policy)
        transaction.on_commit(lambda: enqueue_enrichment(str(job.id)))
    except (ValueError, KeyError, TypeError) as exc:
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_ENRICHMENT", "message": str(exc)}}, status=400)
    return {"success": True, "data": serialize_job(job), "error": None}


@router.get("/{dataset_id}/enrichment/jobs/{job_id}")
def enrichment_status(request: HttpRequest, dataset_id: str, job_id: str):
    job = EnrichmentJob.objects.get(id=job_id, dataset_id=dataset_id, dataset__owner=request.user)
    return {"success": True, "data": serialize_job(job), "error": None}


@router.post("/{dataset_id}/enrichment/jobs/{job_id}/advance")
def advance_enrichment(request: HttpRequest, dataset_id: str, job_id: str):
    job = EnrichmentJob.objects.select_related("dataset", "source_column").get(
        id=job_id, dataset_id=dataset_id, dataset__owner=request.user
    )
    return {"success": True, "data": serialize_job(EnrichmentService.advance(job)), "error": None}


@router.post("/{dataset_id}/enrichment/jobs/{job_id}/cancel")
def cancel_enrichment(request: HttpRequest, dataset_id: str, job_id: str):
    job = EnrichmentJob.objects.get(id=job_id, dataset_id=dataset_id, dataset__owner=request.user)
    if job.status in {"queued", "running"}:
        job.status = "canceled"
        job.current_stage = "Canceled by user"
        job.save(update_fields=["status", "current_stage", "updated_at"])
    return {"success": True, "data": serialize_job(job), "error": None}


@router.post("/{dataset_id}/enrichment/jobs/{job_id}/retry")
def retry_enrichment(request: HttpRequest, dataset_id: str, job_id: str):
    job = EnrichmentJob.objects.get(id=job_id, dataset_id=dataset_id, dataset__owner=request.user)
    if job.status not in {"failed", "canceled"}:
        return JsonResponse({"success": False, "data": None, "error": {"code": "JOB_NOT_RETRYABLE", "message": "Only failed or canceled jobs can be retried."}}, status=409)
    job.status = "queued"
    job.current_stage = "Queued for retry"
    job.error_message = ""
    job.save(update_fields=["status", "current_stage", "error_message", "updated_at"])
    transaction.on_commit(lambda: enqueue_enrichment(str(job.id)))
    return {"success": True, "data": serialize_job(job), "error": None}


@router.delete("/{dataset_id}")
def delete_dataset(request: HttpRequest, dataset_id: str):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    with locked_duckdb() as connection:
        connection.execute(f"DROP TABLE IF EXISTS {quote_identifier(dataset.storage_table)}")
    # EnrichmentJob.source_column intentionally protects provenance columns from
    # accidental deletion. Explicit dataset deletion also explicitly removes
    # that dataset's job history before Django cascades through its columns.
    dataset.enrichment_jobs.all().delete()
    dataset.delete()
    return {"success": True, "data": None, "error": None}


@router.put("/{dataset_id}/columns/{column_id}/definition")
def define_column(request: HttpRequest, dataset_id: str, column_id: int, payload: DefinitionInput):
    description = payload.description.strip()
    if len(description) < 5:
        return JsonResponse({"success": False, "data": None, "error": {"code": "INVALID_DEFINITION", "message": "Please provide a meaningful natural-language definition."}}, status=400)
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    column = dataset.columns.get(id=column_id)
    column.description = description
    column.semantic_status = "user_defined"
    column.question = ""
    column.save()
    if not dataset.columns.filter(semantic_status="ambiguous").exists():
        dataset.status = "ready"
        dataset.save()
    return {"success": True, "data": serialize(dataset), "error": None}


@router.post("/{dataset_id}/bind")
def bind_dataset(request: HttpRequest, dataset_id: str, payload: BindInput):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=payload.conversation_id)
    session, _ = FilterSession.objects.get_or_create(conversation=conversation)
    session.dataset = dataset
    session.filters = {"conditions": [], "sort": [], "limit": 100}
    session.save()
    return {"success": True, "data": {"conversation_id": conversation.id, "dataset": serialize(dataset, include_columns=False)}, "error": None}


@router.get("/{dataset_id}/export")
def export_dataset(request: HttpRequest, dataset_id: str, conversation_id: int, all_matches: bool = False):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session = FilterSession.objects.get(conversation=conversation, dataset=dataset)
    response = StreamingHttpResponse(
        GenericQueryService.stream_csv(dataset, session.filters, all_matches=all_matches),
        content_type="text/csv",
    )
    suffix = "all" if all_matches else "preview"
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "-", dataset.name).strip("-.") or "dataset"
    response["Content-Disposition"] = f'attachment; filename="{safe_name}-{suffix}.csv"'
    return response


@router.get("/{dataset_id}/manifest")
def manifest(request: HttpRequest, dataset_id: str, conversation_id: int):
    dataset = DatasetProfile.objects.get(id=dataset_id, owner=request.user)
    conversation = ConversationService.get_conversation(user=request.user, conversation_id=conversation_id)
    session = FilterSession.objects.get(conversation=conversation, dataset=dataset)
    return {
        "dataset": {
            "id": str(dataset.id), "name": dataset.name, "source_file": dataset.original_filename,
            "source_sha256": dataset.sha256, "source_format": dataset.source_format,
            "total_rows": dataset.row_count,
        },
        "column_semantics": [
            {"name": column.name, "type": column.data_type, "description": column.description, "semantic_status": column.semantic_status}
            for column in dataset.columns.all()
        ],
        "enrichment_jobs": [serialize_job(job) for job in dataset.enrichment_jobs.filter(status="complete").order_by("created_at")],
        "filter_plan": session.filters,
        "matching_rows": session.last_result_count,
        "generated_at": timezone.now().isoformat(),
        "engine": "MetaGo Select validated DuckDB filter planner",
    }
