from django.db import models
import uuid


class DatasetProfile(models.Model):
    STATUS_CHOICES = [
        ("profiling", "Profiling"),
        ("needs_semantics", "Needs column definitions"),
        ("ready", "Ready"),
        ("failed", "Failed"),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey("users.User", on_delete=models.CASCADE, related_name="datasets")
    name = models.CharField(max_length=200)
    original_filename = models.CharField(max_length=255)
    source_format = models.CharField(max_length=20)
    storage_table = models.CharField(max_length=80, unique=True)
    sha256 = models.CharField(max_length=64, blank=True)
    row_count = models.PositiveBigIntegerField(default=0)
    status = models.CharField(max_length=30, choices=STATUS_CHOICES, default="profiling")
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class DatasetColumn(models.Model):
    STATUS_CHOICES = [("known", "Known"), ("ambiguous", "Ambiguous"), ("user_defined", "User defined")]
    dataset = models.ForeignKey(DatasetProfile, on_delete=models.CASCADE, related_name="columns")
    name = models.CharField(max_length=255)
    data_type = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    semantic_status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="ambiguous")
    question = models.TextField(blank=True)
    sample_values = models.JSONField(default=list)
    filterable = models.BooleanField(default=True)
    rankable = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["dataset", "name"], name="unique_dataset_column")]


class EnrichmentJob(models.Model):
    STATUS_CHOICES = [("queued", "Queued"), ("running", "Running"), ("complete", "Complete"), ("failed", "Failed"), ("reverted", "Reverted"), ("canceled", "Canceled")]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dataset = models.ForeignKey(DatasetProfile, on_delete=models.CASCADE, related_name="enrichment_jobs")
    source_column = models.ForeignKey(DatasetColumn, on_delete=models.PROTECT, related_name="enrichment_jobs")
    identifier_type = models.CharField(max_length=30)
    identifier_mappings = models.JSONField(default=list)
    relationship_policy = models.CharField(max_length=30, default="preferred")
    packs = models.JSONField(default=list)
    completed_packs = models.JSONField(default=list)
    added_columns = models.JSONField(default=list)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default="queued")
    progress = models.PositiveSmallIntegerField(default=0)
    current_stage = models.CharField(max_length=200, blank=True)
    matched_rows = models.PositiveBigIntegerField(default=0)
    source_name = models.CharField(max_length=200, default="MetaGo curated genome catalog")
    source_sha256 = models.CharField(max_length=64, blank=True)
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)


class EnrichmentProviderCache(models.Model):
    provider = models.CharField(max_length=80)
    identifier = models.CharField(max_length=255)
    payload = models.JSONField(default=dict)
    fetched_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["provider", "identifier"], name="unique_enrichment_provider_identifier")]


class FilterSession(models.Model):
    conversation = models.OneToOneField(
        "conversations.Conversation",
        on_delete=models.CASCADE,
        related_name="filter_session",
    )
    filters = models.JSONField(default=dict)
    dataset = models.ForeignKey(
        DatasetProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="filter_sessions"
    )
    last_result_count = models.PositiveIntegerField(default=0)
    last_query_ms = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)
