from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.metadata_filter.domain.generic import locked_duckdb
from apps.metadata_filter.models import DatasetProfile


class Command(BaseCommand):
    help = "Mark dataset profiles whose DuckDB table is missing instead of allowing broken queries."

    def handle(self, *args, **options):
        database_path = Path(settings.GENERIC_DATA_DATABASE_PATH)
        tables = set()
        if database_path.exists():
            with locked_duckdb(read_only=True) as connection:
                tables = {row[0] for row in connection.execute("SHOW TABLES").fetchall()}
        missing = DatasetProfile.objects.exclude(status="failed").exclude(storage_table__in=tables)
        count = missing.update(status="failed", error_message="The uploaded table is missing from persistent DuckDB storage. Restore the matching DuckDB backup or re-upload the source dataset.")
        self.stdout.write(f"Dataset storage check complete: {count} missing table(s) marked failed.")
