from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0006_enrichment_provider_cache")]
    operations = [
        migrations.AddField(model_name="enrichmentjob", name="identifier_mappings", field=models.JSONField(default=list)),
    ]
