#!/usr/bin/env python3
"""Build knowledge/pubmed_cooccurrence.csv: how many PubMed papers share a MeSH tag for a syndrome and a bacterium.

For every bacterial syndrome in knowledge/syndromes.json and every species in the genome catalog, count papers tagged
with both. A species with no MeSH heading of its own gets genus-level counts instead. Counts only; no paper text is read.

Usage (from mcp_server/):
    uv run python scripts/build_pubmed_table.py --catalog ../Backend/data/metago_demo.duckdb \
        --taxonomy ../Backend/data/taxonomy/names.dmp
Set NCBI_API_KEY to go about three times faster. Results are cached, so an interrupted run resumes.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import duckdb

HERE = Path(__file__).resolve().parent.parent / "knowledge"
MIN_PAIR = 5  # papers; below this a link never reaches a tier
ESEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"


class PubMed:
    def __init__(self, cache: Path):
        self.key = os.environ.get("NCBI_API_KEY", "")
        self.pause = 0.11 if self.key else 0.35
        self.cache_path = cache
        self.cache: dict[str, int] = {}
        if cache.exists():
            for line in cache.read_text().splitlines():
                term, n = json.loads(line)
                self.cache[term] = n
        self.stream = cache.open("a")

    def count(self, term: str) -> int:
        if term in self.cache:
            return self.cache[term]
        params = {"db": "pubmed", "term": term, "rettype": "count", "retmode": "json", "tool": "metago-cooccurrence"}
        if self.key:
            params["api_key"] = self.key
        url = ESEARCH + "?" + urllib.parse.urlencode(params)
        for attempt in range(6):
            try:
                with urllib.request.urlopen(url, timeout=30) as response:
                    n = int(json.load(response)["esearchresult"]["count"])
                break
            except (urllib.error.URLError, KeyError, ValueError, TimeoutError):
                time.sleep(2 * (attempt + 1))
        else:
            raise RuntimeError(f"PubMed did not answer for: {term}")
        time.sleep(self.pause)
        self.cache[term] = n
        self.stream.write(json.dumps([term, n]) + "\n")
        self.stream.flush()
        return n


def mesh(name: str) -> str:
    return f'"{name}"[MeSH Terms]'


def taxon_names(names_dmp: Path, wanted: set[int]) -> dict[int, str]:
    found = {}
    with names_dmp.open(encoding="utf-8") as stream:
        for line in stream:
            parts = line.split("\t|\t")
            if parts[3].startswith("scientific name"):
                taxid = int(parts[0])
                if taxid in wanted:
                    found[taxid] = parts[1]
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--catalog", required=True, type=Path)
    parser.add_argument("--taxonomy", required=True, type=Path, help="NCBI names.dmp")
    parser.add_argument("--output", type=Path, default=HERE / "pubmed_cooccurrence.csv")
    parser.add_argument("--cache", type=Path, default=HERE / "build_cache" / "pubmed_counts.jsonl")
    args = parser.parse_args()
    args.cache.parent.mkdir(parents=True, exist_ok=True)

    syndromes = json.loads((HERE / "syndromes.json").read_text())["syndromes"]
    with duckdb.connect(str(args.catalog), read_only=True) as con:
        pairs = con.execute(
            "SELECT DISTINCT species_tax_id, genus_tax_id FROM genome_metadata WHERE species_tax_id IS NOT NULL"
        ).fetchall()
    species_genus = {int(s): (int(g) if g is not None else None) for s, g in pairs}
    names = taxon_names(args.taxonomy, set(species_genus) | {g for g in species_genus.values() if g})
    pubmed = PubMed(args.cache)

    print(f"{len(syndromes)} syndromes, {len(species_genus)} species, "
          f"{len({g for g in species_genus.values() if g})} genera", flush=True)
    syndrome_total = {s["id"]: pubmed.count(mesh(s["mesh"])) for s in syndromes}
    for s in syndromes:
        if syndrome_total[s["id"]] == 0:
            print(f"WARNING: MeSH term not found: {s['mesh']}", flush=True)

    species_total = {}
    for i, taxid in enumerate(sorted(species_genus), 1):
        if taxid in names:
            species_total[taxid] = pubmed.count(mesh(names[taxid]))
        if i % 200 == 0:
            print(f"  species totals {i}/{len(species_genus)}", flush=True)
    with_mesh = [t for t, n in species_total.items() if n > 0]
    # Genus counts are only needed for genera that hold a species without its own MeSH heading.
    genera = sorted({g for s, g in species_genus.items() if g and g in names and species_total.get(s, 0) == 0})
    genus_total = {g: pubmed.count(mesh(names[g])) for g in genera}
    genera = [g for g in genera if genus_total[g] > 0]
    print(f"species with MeSH papers: {len(with_mesh)}; fallback genera with papers: {len(genera)}", flush=True)

    # Watch list: common pathogens checked even when the catalog has no genomes for them.
    catalog_names = {names[t].casefold() for t in species_genus if t in names}
    watch = [n for n in json.loads((HERE / "outside_catalog_watch.json").read_text())["names"]
             if n.casefold() not in catalog_names]
    watch_total = {n: pubmed.count(mesh(n)) for n in watch}
    watch_ids = {n: f"outside:{n}" for n in watch if watch_total[n] > 0}
    names.update({key: n for n, key in watch_ids.items()})
    outside_total = {key: watch_total[n] for n, key in watch_ids.items()}

    bacterial = [s for s in syndromes if s["scope"] == "bacteria" and syndrome_total[s["id"]] > 0]
    # Pruning: one query per taxon for papers with ANY bacterial syndrome. A taxon under MIN_PAIR there cannot reach
    # MIN_PAIR with any single syndrome, and the ranking ignores pairs under MIN_PAIR, so its pairs are skipped.
    any_syndrome = "(" + " OR ".join(mesh(s["mesh"]) for s in bacterial) + ")"
    def worth(taxa):
        kept = []
        for i, taxid in enumerate(taxa, 1):
            if pubmed.count(f"{any_syndrome} AND {mesh(names[taxid])}") >= MIN_PAIR:
                kept.append(taxid)
            if i % 200 == 0:
                print(f"  pruning {i}/{len(taxa)}", flush=True)
        return kept
    with_mesh = worth([t for t in with_mesh if species_total[t] >= MIN_PAIR])
    genera = worth([g for g in genera if genus_total[g] >= MIN_PAIR])
    watch_ids = {n: key for n, key in watch_ids.items()
                 if pubmed.count(f"{any_syndrome} AND {mesh(n)}") >= MIN_PAIR}
    print(f"after pruning: {len(with_mesh)} species, {len(genera)} genera, {len(watch_ids)} outside", flush=True)
    todo = len(bacterial) * (len(with_mesh) + len(genera) + len(watch_ids))
    done = 0
    rows = []
    for s in bacterial:
        for level, taxa, totals in (("species", with_mesh, species_total), ("genus", genera, genus_total),
                                    ("outside_catalog", list(watch_ids.values()), outside_total)):
            for taxid in taxa:
                n = pubmed.count(f"{mesh(s['mesh'])} AND {mesh(names[taxid])}")
                done += 1
                if n:
                    rows.append({"syndrome_id": s["id"], "mesh": s["mesh"], "level": level, "taxid": taxid,
                                 "name": names[taxid], "papers_both": n, "papers_taxon": totals[taxid],
                                 "papers_syndrome": syndrome_total[s["id"]]})
            print(f"  {s['id']} {level}: {done}/{todo}", flush=True)

    rows.sort(key=lambda r: (r["syndrome_id"], r["level"] != "species", -r["papers_both"]))
    with args.output.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    # Total papers per catalog species: 0 means no MeSH heading, so the genus stands in for it.
    with (args.output.parent / "pubmed_taxa.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["taxid", "name", "papers_total"])
        for taxid in sorted(species_genus):
            writer.writerow([taxid, names.get(taxid, ""), species_total.get(taxid, 0)])
    (args.output.with_suffix(".meta.json")).write_text(json.dumps({
        "built": time.strftime("%Y-%m-%d"), "catalog_species": len(species_genus),
        "species_with_mesh": len(with_mesh), "fallback_genera": len(genera), "rows": len(rows),
        "syndrome_papers": syndrome_total, "min_pair": MIN_PAIR, "query": "PubMed esearch count, \"syndrome\"[MeSH Terms] AND \"taxon\"[MeSH Terms]",
    }, indent=1))
    print(f"wrote {len(rows)} rows to {args.output}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
