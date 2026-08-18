from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    initial = True
    dependencies = [("conversations", "0002_conversation_last_message_at")]
    operations = [
        migrations.CreateModel(
            name="FilterSession",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("filters", models.JSONField(default=dict)),
                ("last_result_count", models.PositiveIntegerField(default=0)),
                ("last_query_ms", models.FloatField(default=0)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("conversation", models.OneToOneField(on_delete=django.db.models.deletion.CASCADE, related_name="filter_session", to="conversations.conversation")),
            ],
        )
    ]


