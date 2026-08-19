import django.db.models.deletion
import uuid
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("metadata_filter", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="DatasetProfile",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=200)),
                ("original_filename", models.CharField(max_length=255)),
                ("source_format", models.CharField(max_length=20)),
                ("storage_table", models.CharField(max_length=80, unique=True)),
                ("row_count", models.PositiveBigIntegerField(default=0)),
                ("status", models.CharField(choices=[("profiling", "Profiling"), ("needs_semantics", "Needs column definitions"), ("ready", "Ready"), ("failed", "Failed")], default="profiling", max_length=30)),
                ("error_message", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("owner", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="datasets", to=settings.AUTH_USER_MODEL)),
            ],
        ),
        migrations.CreateModel(
            name="DatasetColumn",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=255)),
                ("data_type", models.CharField(max_length=100)),
                ("description", models.TextField(blank=True)),
                ("semantic_status", models.CharField(choices=[("known", "Known"), ("ambiguous", "Ambiguous"), ("user_defined", "User defined")], default="ambiguous", max_length=20)),
                ("question", models.TextField(blank=True)),
                ("sample_values", models.JSONField(default=list)),
                ("filterable", models.BooleanField(default=True)),
                ("rankable", models.BooleanField(default=True)),
                ("dataset", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="columns", to="metadata_filter.datasetprofile")),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("dataset", "name"), name="unique_dataset_column")]},
        ),
        migrations.AddField(
            model_name="filtersession",
            name="dataset",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="filter_sessions", to="metadata_filter.datasetprofile"),
        ),
    ]
