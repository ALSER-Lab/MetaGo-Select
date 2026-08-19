from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0005_enrichment_reverted_status")]
    operations = [
        migrations.CreateModel(
            name="EnrichmentProviderCache",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("provider", models.CharField(max_length=80)),
                ("identifier", models.CharField(max_length=255)),
                ("payload", models.JSONField(default=dict)),
                ("fetched_at", models.DateTimeField(auto_now=True)),
            ],
            options={"constraints": [models.UniqueConstraint(fields=("provider", "identifier"), name="unique_enrichment_provider_identifier")]},
        ),
    ]
