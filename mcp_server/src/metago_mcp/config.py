"""Settings. Everything the server writes lives under one folder (METAGO_HOME)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[2]  # mcp_server/


def _optional_path(variable: str, default: Path) -> Path | None:
    raw = os.environ.get(variable)
    path = Path(raw).expanduser() if raw else default
    return path if path.exists() else None


def _roots() -> tuple[Path, ...]:
    raw = os.environ.get("METAGO_ALLOWED_DIRS")
    paths = [Path(p).expanduser() for p in raw.split(os.pathsep) if p] if raw else [Path.home()]
    return tuple(p.resolve() for p in paths)


@dataclass(frozen=True)
class Config:
    home: Path = field(default_factory=lambda: Path(os.environ.get("METAGO_HOME", "~/.metago-mcp")).expanduser())
    allowed_dirs: tuple[Path, ...] = field(default_factory=_roots)
    max_bytes: int = field(default_factory=lambda: int(os.environ.get("METAGO_MAX_BYTES", 2 * 1024**3)))
    max_columns: int = 500
    memory_limit: str = field(default_factory=lambda: os.environ.get("METAGO_MEMORY_LIMIT", "2GB"))
    threads: int = 4
    query_seconds: float = 20.0
    max_rows: int = 200
    max_result_chars: int = 40_000
    max_cell_chars: int = 300
    # The genome catalog searched by rank_sample: one read-only DuckDB table, genome_metadata.
    catalog: Path | None = field(default_factory=lambda: _optional_path(
        "METAGO_CATALOG", PACKAGE_ROOT.parent / "Backend" / "data" / "metago_demo.duckdb"))
    knowledge_dir: Path = field(default_factory=lambda: Path(
        os.environ.get("METAGO_KNOWLEDGE", PACKAGE_ROOT / "knowledge")).expanduser())
    embed_model: str = field(default_factory=lambda: os.environ.get(
        "METAGO_EMBED_MODEL", "NeuML/pubmedbert-base-embeddings"))
    match_cutoff: float = field(default_factory=lambda: float(os.environ.get("METAGO_MATCH_CUTOFF", "0.6")))

    @property
    def datasets_dir(self) -> Path:
        return self.home / "datasets"

    @property
    def rankings_dir(self) -> Path:
        return self.home / "rankings"

    @property
    def exports_dir(self) -> Path:
        return self.home / "exports"

    def prepare(self) -> None:
        for path in (self.home, self.datasets_dir, self.rankings_dir, self.exports_dir):
            path.mkdir(parents=True, exist_ok=True, mode=0o700)
