"""Fixed knowledge the sample search relies on: syndromes, PubMed links to bacteria, look-alikes, field config.

Everything here is read from files in the knowledge folder, so the same input gives the same result whichever chat
model calls the server. Only the embedding model (for matching words to syndromes) is a model, and it is fixed.
"""

from __future__ import annotations

import csv
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np

from .config import Config
from .store import UserError


class Embedder(Protocol):
    name: str

    def encode(self, texts: list[str]) -> np.ndarray:
        """Return one unit-length row per text."""


class SentenceEmbedder:
    """Loads the model on first use: about 400 MB downloaded once, then a few seconds to load."""

    def __init__(self, model: str):
        self.name = model
        self._model = None
        self._lock = threading.Lock()

    def encode(self, texts: list[str]) -> np.ndarray:
        with self._lock:
            if self._model is None:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer(self.name)
        return np.asarray(self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False))


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9' -]+", " ", text.casefold())).strip()


@dataclass(frozen=True)
class Syndrome:
    id: str
    mesh: str
    scope: str
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Link:
    """One PubMed co-occurrence row: papers tagged with both a syndrome and a taxon."""
    syndrome_id: str
    level: str          # species, genus or outside_catalog
    taxid: str          # NCBI tax ID, or 'outside:<name>' for watch-list organisms
    name: str
    papers_both: int
    papers_taxon: int
    papers_syndrome: int

    @property
    def share(self) -> float:
        return self.papers_both / self.papers_taxon if self.papers_taxon else 0.0


@dataclass
class Knowledge:
    config: Config
    embedder: Embedder | None = None
    syndromes: dict[str, Syndrome] = field(init=False)
    links: dict[str, list[Link]] = field(init=False)
    look_alikes: list[dict] = field(init=False)
    fields: dict = field(init=False)
    pubmed_meta: dict = field(init=False)
    nonspecific: set[str] = field(init=False)
    _vectors: np.ndarray | None = field(init=False, default=None)
    _vector_owner: list[str] = field(init=False, default_factory=list)
    _vector_text: list[str] = field(init=False, default_factory=list)

    def __post_init__(self):
        folder = self.config.knowledge_dir
        if not folder.exists():
            raise UserError(f"Knowledge folder not found: {folder}")
        raw = json.loads((folder / "syndromes.json").read_text())["syndromes"]
        self.syndromes = {s["id"]: Syndrome(s["id"], s["mesh"], s["scope"], tuple(s["synonyms"])) for s in raw}
        self.nonspecific = {normalize(p) for p in json.loads((folder / "syndromes.json").read_text()).get("nonspecific", [])}
        self.look_alikes = json.loads((folder / "look_alikes.json").read_text())["groups"]
        self.fields = json.loads((folder / "catalog_fields.json").read_text())
        self.links = {}
        table = folder / "pubmed_cooccurrence.csv"
        if table.exists():
            with table.open() as stream:
                for row in csv.DictReader(stream):
                    link = Link(row["syndrome_id"], row["level"], row["taxid"], row["name"], int(row["papers_both"]),
                                int(row["papers_taxon"]), int(row["papers_syndrome"]))
                    self.links.setdefault(link.syndrome_id, []).append(link)
        meta = table.with_suffix(".meta.json")
        self.pubmed_meta = json.loads(meta.read_text()) if meta.exists() else {}
        if self.embedder is None:
            self.embedder = SentenceEmbedder(self.config.embed_model)

    def _index(self) -> None:
        if self._vectors is not None:
            return
        for syndrome in self.syndromes.values():
            for text in (syndrome.mesh, *syndrome.synonyms):
                self._vector_owner.append(syndrome.id)
                self._vector_text.append(text)
        self._vectors = self.embedder.encode(self._vector_text)

    def match(self, phrases: list[str]) -> list[dict]:
        """For each phrase: the syndromes it means, best first. Exact synonym matches score 1.0."""
        exact = {}
        for syndrome in self.syndromes.values():
            for text in (syndrome.mesh, *syndrome.synonyms):
                exact.setdefault(normalize(text), syndrome.id)
        results = []
        pending = []
        for phrase in phrases:
            key = normalize(phrase)
            if not key:
                continue
            if key in self.nonspecific:
                results.append({"phrase": phrase, "matches": [], "too_general": True})
            elif key in exact:
                results.append({"phrase": phrase, "matches": [{"syndrome": exact[key], "score": 1.0, "via": "synonym"}]})
            else:
                pending.append(phrase)
        if pending:
            self._index()
            scores = self.embedder.encode(pending) @ self._vectors.T
            for phrase, row in zip(pending, scores):
                best: dict[str, tuple[float, str]] = {}
                for owner, text, score in zip(self._vector_owner, self._vector_text, row):
                    if score > best.get(owner, (-1.0, ""))[0]:
                        best[owner] = (float(score), text)
                ranked = sorted(best.items(), key=lambda item: -item[1][0])[:3]
                results.append({"phrase": phrase, "matches": [
                    {"syndrome": owner, "score": round(score, 3), "via": f"meaning, closest to '{text}'"}
                    for owner, (score, text) in ranked]})
        cutoff = self.config.match_cutoff
        for result in results:
            top = result["matches"][0]["score"] if result["matches"] else 0.0
            # Keep the best match and any close second; a phrase below the cutoff matches nothing.
            result["accepted"] = [m["syndrome"] for m in result["matches"]
                                  if m["score"] >= cutoff and m["score"] >= top - 0.05][:2]
        return results

    def group_of(self, taxid: int) -> list[int]:
        for group in self.look_alikes:
            if taxid in group["taxids"]:
                return group["taxids"]
        return []

    def group_name(self, taxid: int) -> str:
        for group in self.look_alikes:
            if taxid in group["taxids"]:
                return group["name"]
        return ""


def load(config: Config, embedder: Embedder | None = None) -> Knowledge:
    return Knowledge(config, embedder)


def knowledge_files(config: Config) -> list[Path]:
    return sorted(p for p in config.knowledge_dir.glob("*") if p.is_file())
