"""Small JSON registry of datasets and column meanings, safe for several server processes at once."""

from __future__ import annotations

import fcntl
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .config import Config


class UserError(ValueError):
    """A problem Claude can explain or fix; the message is shown as is."""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "_", text.casefold()).strip("_")[:40].strip("_") or "dataset"
    return value if value[0].isalpha() else f"d_{value}"


def write_json(path: Path, data) -> None:
    handle, temp = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w") as stream:
            json.dump(data, stream, indent=1, default=str)
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


class Store:
    def __init__(self, config: Config):
        self.config = config
        config.prepare()
        self.path = config.home / "registry.json"

    def read(self) -> dict:
        return json.loads(self.path.read_text()) if self.path.exists() else {"datasets": {}}

    @contextmanager
    def edit(self):
        with (self.config.home / "registry.lock").open("a+") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            data = self.read()
            yield data
            write_json(self.path, data)

    def dataset(self, name: str) -> dict:
        datasets = self.read()["datasets"]
        if name not in datasets:
            known = ", ".join(sorted(datasets)) or "none yet"
            raise UserError(f"No dataset named '{name}'. Datasets: {known}.")
        return datasets[name]

    def database(self, dataset: dict) -> Path:
        return self.config.datasets_dir / dataset["file"]
