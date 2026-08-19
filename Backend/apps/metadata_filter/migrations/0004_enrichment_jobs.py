import django.db.models.deletion
import uuid
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0003_dataset_checksum")]

    operations = [
        migrations.CreateModel(
            name="EnrichmentJob",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("identifier_type", models.CharField(max_length=30)),
                ("packs", models.JSONField(default=list)),
                ("completed_packs", models.JSONField(default=list)),
                ("added_columns", models.JSONField(default=list)),
                ("status", models.CharField(choices=[("queued", "Queued"), ("running", "Running"), ("complete", "Complete"), ("failed", "Failed")], default="queued", max_length=20)),
                ("progress", models.PositiveSmallIntegerField(default=0)),
                ("current_stage", models.CharField(blank=True, max_length=200)),
                ("matched_rows", models.PositiveBigIntegerField(default=0)),
                ("source_name", models.CharField(default="MetaGo curated genome catalog", max_length=200)),
                ("source_sha256", models.CharField(blank=True, max_length=64)),
                ("error_message", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("dataset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="enrichment_jobs", to="metadata_filter.datasetprofile")),
                ("source_column", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="enrichment_jobs", to="metadata_filter.datasetcolumn")),
            ],
        ),
    ]
