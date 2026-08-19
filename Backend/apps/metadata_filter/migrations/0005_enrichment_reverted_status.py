from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0004_enrichment_jobs")]
    operations = [
        migrations.AlterField(
            model_name="enrichmentjob", name="status",
            field=models.CharField(choices=[("queued", "Queued"), ("running", "Running"), ("complete", "Complete"), ("failed", "Failed"), ("reverted", "Reverted")], default="queued", max_length=20),
        ),
    ]
