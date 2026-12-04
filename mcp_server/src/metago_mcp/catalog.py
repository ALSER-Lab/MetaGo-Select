"""Read-only access to the genome catalog: one DuckDB table (genome_metadata) with every genome, never changed."""

from __future__ import annotations

import hashlib
import threading
from contextlib import contextmanager
from dataclasses import dataclass

import duckdb

from .config import Config
from .store import UserError

LEVEL_ORDER = "CASE level WHEN 'Complete Genome' THEN 1 WHEN 'Chromosome' THEN 2 WHEN 'Scaffold' THEN 3 WHEN 'Contig' THEN 4 ELSE 5 END"


@dataclass(frozen=True)
class Species:
    taxid: int
    name: str
    genus_taxid: int | None
    genus: str
    genomes: int
    human: bool


class Catalog:
    def __init__(self, config: Config):
        if config.catalog is None:
            raise UserError("No genome catalog is configured. Set METAGO_CATALOG to the DuckDB file.")
        self.config = config
        self.path = config.catalog
        self.table = "genome_metadata"
        self._lock = threading.Lock()
        self._species: dict[int, Species] | None = None
        self._by_name: dict[str, int] | None = None
        self._version: dict | None = None

    @contextmanager
    def connect(self):
        connection = duckdb.connect(str(self.path), read_only=True,
                                    config={"memory_limit": self.config.memory_limit, "threads": self.config.threads})
        try:
            yield connection
        finally:
            connection.close()

    def version(self) -> dict:
        """Identifies the exact catalog file, so a result can be traced and reproduced."""
        with self._lock:
            if self._version is None:
                digest = hashlib.sha256()
                with self.path.open("rb") as stream:
                    for block in iter(lambda: stream.read(1 << 20), b""):
                        digest.update(block)
                with self.connect() as con:
                    rows = con.execute(f"SELECT count(*) FROM {self.table}").fetchone()[0]
                self._version = {"file": self.path.name, "sha256": digest.hexdigest(), "genomes": rows,
                                 "bytes": self.path.stat().st_size}
            return self._version

    def species(self) -> dict[int, Species]:
        """One entry per species tax ID, named by its most common genus + species words."""
        with self._lock:
            if self._species is None:
                with self.connect() as con:
                    rows = con.execute(f"""
                        SELECT species_tax_id,
                               mode(split_part(scientific_name, ' ', 1) || ' ' || split_part(scientific_name, ' ', 2)),
                               any_value(genus_tax_id), any_value(genus_name), count(*), bool_or(human_host_evidence)
                        FROM {self.table} WHERE species_tax_id IS NOT NULL GROUP BY 1""").fetchall()
                self._species = {int(t): Species(int(t), n.replace("[", "").replace("]", "").strip(),
                                                 int(g) if g is not None else None, gn or "", int(c), bool(h))
                                 for t, n, g, gn, c, h in rows}
                self._by_name = {}
                for sp in self._species.values():
                    self._by_name.setdefault(sp.name.casefold(), sp.taxid)
            return self._species

    def resolve(self, name: str) -> int | None:
        """A species name or tax ID as text to a catalog species tax ID."""
        species = self.species()
        text = name.strip()
        if text.isdigit():
            return int(text) if int(text) in species else None
        words = text.replace("[", "").replace("]", "").split()
        return self._by_name.get(" ".join(words[:2]).casefold()) if len(words) >= 2 else None

    def describe(self, fields: dict) -> dict:
        species = self.species()
        with self.connect() as con:
            levels = con.execute(f"SELECT level, count(*) FROM {self.table} GROUP BY 1 ORDER BY 2 DESC").fetchall()
            columns = [r[0] for r in con.execute(f"DESCRIBE {self.table}").fetchall()]
            shown = [c for c in fields["example_columns"] if c in columns]
            # Three real rows of different kinds: an official reference, a complete genome, a draft with direct evidence.
            examples = []
            for where in ("official_reference", "level = 'Complete Genome' AND NOT official_reference",
                          "level = 'Contig' AND evidence_scope = 'direct_assembly'"):
                row = con.execute(f"SELECT {', '.join(shown)} FROM {self.table} WHERE {where} "
                                  f"ORDER BY assembly LIMIT 1").fetchone()
                if row:
                    examples.append({c: (v[:160] + "…" if isinstance(v, str) and len(v) > 160 else v)
                                     for c, v in zip(shown, row)})
        described = fields["columns"]
        return {
            "table": self.table, "genomes": sum(n for _, n in levels), "species": len(species),
            "assembly_levels": dict(levels),
            "columns": {c: described.get(c, "UNKNOWN: no description saved") for c in columns},
            "unclear_columns": [c for c in columns if c not in described],
            "search_fields": fields["fields"], "example_rows": examples,
        }

    def best_genomes(self, picks: dict[int, int], quality: str, official: str) -> list[dict]:
        """For each species tax ID, its best N genomes."""
        if not picks:
            return []
        order = []
        if quality == "complete_first":
            order.append(f"{LEVEL_ORDER}")
        if official == "prefer":
            order.append("official_reference DESC")
        order += ["reference_suitability_score DESC NULLS LAST", "assembly"]
        with self.connect() as con:
            con.execute("CREATE TEMP TABLE wanted (taxid BIGINT, n INTEGER)")
            con.executemany("INSERT INTO wanted VALUES (?, ?)", list(picks.items()))
            rows = con.execute(f"""
                SELECT species_tax_id, assembly, level, official_reference, reference_suitability_score
                FROM (SELECT g.*, w.n, row_number() OVER (PARTITION BY g.species_tax_id ORDER BY {', '.join(order)}) AS r
                      FROM {self.table} g JOIN wanted w ON g.species_tax_id = w.taxid)
                WHERE r <= n ORDER BY species_tax_id, r""").fetchall()
        return [{"taxid": int(t), "accession": a, "level": lv, "official_reference": bool(o), "score": s}
                for t, a, lv, o, s in rows]

    def genomes_in(self, taxids: list[int]) -> int:
        species = self.species()
        return sum(species[t].genomes for t in taxids if t in species)

    def direct_evidence(self, words: list[str], limit: int = 10, minimum: int = 3) -> list[tuple[int, int, str]]:
        """Species whose own sample records (not copied knowledge) mention these symptom words."""
        if not words:
            return []
        clauses = " OR ".join("lower(symptoms) LIKE ?" for _ in words)
        with self.connect() as con:
            rows = con.execute(f"""
                SELECT species_tax_id, count(*) AS n, string_agg(DISTINCT lower(symptoms), ' | ')
                FROM {self.table}
                WHERE evidence_scope = 'direct_assembly' AND ({clauses})
                GROUP BY 1 HAVING count(*) >= ? ORDER BY n DESC LIMIT ?""",
                [f"%{w.casefold()}%" for w in words] + [minimum, limit]).fetchall()
        return [(int(t), int(n), s or "") for t, n, s in rows]

    def vocabulary(self) -> set[str]:
        with self.connect() as con:
            rows = con.execute(f"""SELECT DISTINCT trim(unnest(string_split(lower(s), ';')))
                                   FROM (SELECT DISTINCT symptoms AS s FROM {self.table})""").fetchall()
        return {r[0] for r in rows if r[0] and r[0] != "not recorded"}
