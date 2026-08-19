from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("metadata_filter", "0002_dataset_profiles")]
    operations = [
        migrations.AddField(
            model_name="datasetprofile",
            name="sha256",
            field=models.CharField(blank=True, max_length=64),
        )
    ]
