from celery import shared_task

from apps.metadata_filter.domain.enrichment import EnrichmentService
from apps.metadata_filter.models import EnrichmentJob


@shared_task(bind=True, autoretry_for=(OSError,), retry_backoff=True, retry_jitter=True, max_retries=5)
def run_enrichment_job(self, job_id: str):
    while True:
        job = EnrichmentJob.objects.select_related("dataset", "source_column").get(id=job_id)
        if job.status in {"complete", "failed", "reverted", "canceled"}:
            return job.status
        EnrichmentService.advance(job)


def enqueue_enrichment(job_id: str):
    try:
        run_enrichment_job.delay(job_id)
    except Exception as exc:
        EnrichmentJob.objects.filter(id=job_id, status="queued").update(
            status="failed",
            current_stage="Could not queue enrichment",
            error_message=f"Background worker is unavailable: {str(exc)[:500]}",
        )
