from django.db import models


class FilterSession(models.Model):
    conversation = models.OneToOneField(
        "conversations.Conversation",
        on_delete=models.CASCADE,
        related_name="filter_session",
    )
    filters = models.JSONField(default=dict)
    last_result_count = models.PositiveIntegerField(default=0)
    last_query_ms = models.FloatField(default=0)
    updated_at = models.DateTimeField(auto_now=True)


