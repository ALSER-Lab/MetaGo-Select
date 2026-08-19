from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0007_enrichment_identifier_mappings")]
    operations = [
        migrations.AddField(
            model_name="enrichmentjob",
            name="relationship_policy",
            field=models.CharField(default="preferred", max_length=30),
        ),
        migrations.AlterField(
            model_name="enrichmentjob",
            name="status",
            field=models.CharField(choices=[("queued", "Queued"), ("running", "Running"), ("complete", "Complete"), ("failed", "Failed"), ("reverted", "Reverted"), ("canceled", "Canceled")], default="queued", max_length=20),
        ),
    ]
