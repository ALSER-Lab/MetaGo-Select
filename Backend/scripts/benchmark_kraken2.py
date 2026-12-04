#!/usr/bin/env python3
"""Small CAMI-style benchmark: does a MetaGo-Select library still let Kraken 2 find the right bacteria?

For each symptom in recall_species_cases.json:
  1. Truth sample: simulated short reads from the answer-key species, each drawn from a *different*
     assembly than the one used as that species' reference (so the answer is not copied).
  2. Libraries (one reference genome per species):
       FULL    every species in the catalog that has a complete genome (stand-in for "search everything")
       METAGO  the species in the MetaGo-Select library for "<symptom>, complete genomes" (balanced)
       TIERED  METAGO first; reads it leaves unclassified are re-searched against FULL
  3. Kraken 2 classifies the sample against each library; we score, per true species, the share of
     its reads assigned to the right species, to a wrong species, and left unclassified, plus how
     many true species are detected and how many false species are reported.

Method follows simulated-community benchmarks with known ground truth (CAMI: Sczyrba et al. 2017;
CAMI II: Meyer et al. 2022; Ye et al. 2019). Requires kraken2 on PATH and the NCBI taxonomy dump.

Usage:
  cd Backend
  METADATA_DATABASE_PATH=$PWD/data/metago_demo.duckdb uv run python scripts/benchmark_kraken2.py --workdir /tmp/kraken_bench
"""

import argparse
import io
import json
import os
import random
import shutil
import subprocess
import sys
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.django.local")

import django

django.setup()

import duckdb
import requests
from django.conf import settings

from apps.metadata_filter.domain.services import DEFAULT_FILTERS, MetadataQueryService

SCRIPT_DIR = Path(__file__).resolve().parent
READS_PER_SPECIES = 3000
READ_LENGTH = 150
ERROR_RATE = 0.005
DETECTION_MIN_READS = 50  # a species counts as "reported" when at least this many reads land on it
SEED = 42


def load_taxonomy(directory: Path):
    parents, ranks = {}, {}
    with (directory / "nodes.dmp").open() as source:
        for line in source:
            fields = [f.strip() for f in line.split("|")]
            parents[int(fields[0])] = int(fields[1])
            ranks[int(fields[0])] = fields[2]
    return parents, ranks


def to_species(tax_id, parents, ranks):
    seen = set()
    while tax_id and tax_id not in seen and tax_id in parents:
        seen.add(tax_id)
        if ranks.get(tax_id) == "species":
            return tax_id
        if ranks.get(tax_id) in {"genus", "family", "order", "class", "phylum", "superkingdom", "domain", "no rank"} and tax_id in (1, 2, 131567):
            return None
        if ranks.get(tax_id) == "genus":
            return None
        tax_id = parents[tax_id]
    return None


def download(accessions, out_dir: Path, species_of: dict):
    """Fetch genome FASTA from NCBI Datasets v2 and write <acc>.fna with Kraken taxid headers."""
    headers = {"User-Agent": "MetaGo-Select/1.0 (validation benchmark)"}
    if settings.NCBI_API_KEY:
        headers["api-key"] = settings.NCBI_API_KEY
    todo = [a for a in accessions if not (out_dir / f"{a}.fna").exists()]
    for start in range(0, len(todo), 20):
        batch = todo[start:start + 20]
        url = f"{settings.NCBI_DATASETS_API_URL}/genome/accession/{','.join(batch)}/download"
        for attempt in range(4):
            response = requests.get(url, params={"include_annotation_type": "GENOME_FASTA"}, headers=headers, timeout=600)
            if response.status_code == 200:
                break
            time.sleep(2 ** attempt)
        response.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
            for name in archive.namelist():
                if not name.endswith(".fna"):
                    continue
                accession = name.split("/")[-2]
                tax_id = species_of[accession]
                with archive.open(name) as source, (out_dir / f"{accession}.fna").open("w") as target:
                    for raw in io.TextIOWrapper(source):
                        if raw.startswith(">"):
                            target.write(f">{raw[1:].split()[0]}|kraken:taxid|{tax_id}\n")
                        else:
                            target.write(raw)
        print(f"  downloaded {min(start + 20, len(todo))}/{len(todo)} genomes", flush=True)


def read_genome(path: Path) -> str:
    return "".join(line.strip() for line in path.open() if not line.startswith(">"))


def simulate(truth: dict, genome_dir: Path, out: Path, rng: random.Random):
    """truth: species_tax_id -> accession. Writes FASTA reads named r<n>|<true species>."""
    complement = str.maketrans("ACGT", "TGCA")
    n = 0
    with out.open("w") as handle:
        for tax_id, accession in truth.items():
            genome = read_genome(genome_dir / f"{accession}.fna").upper()
            for _ in range(READS_PER_SPECIES):
                start = rng.randrange(0, len(genome) - READ_LENGTH)
                read = list(genome[start:start + READ_LENGTH])
                for i in range(READ_LENGTH):
                    if rng.random() < ERROR_RATE:
                        read[i] = rng.choice("ACGT")
                read = "".join(read)
                if rng.random() < 0.5:
                    read = read.translate(complement)[::-1]
                handle.write(f">r{n}|{tax_id}\n{read}\n")
                n += 1
    return n


def build_db(db: Path, accessions, genome_dir: Path, taxonomy: Path, threads: int):
    """Returns (build seconds, database size in bytes). Kraken 2 loads the whole database into RAM,
    so its size is also roughly the memory a classification run needs."""
    if (db / "hash.k2d").exists():
        return None, sum(f.stat().st_size for f in db.glob("*.k2d"))
    shutil.rmtree(db, ignore_errors=True)
    start = time.perf_counter()
    (db / "taxonomy").mkdir(parents=True, exist_ok=True)
    for name in ("nodes.dmp", "names.dmp"):
        shutil.copy(taxonomy / name, db / "taxonomy" / name)
    for accession in accessions:
        subprocess.run(["kraken2-build", "--no-masking", "--add-to-library", str(genome_dir / f"{accession}.fna"), "--db", str(db)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["kraken2-build", "--build", "--db", str(db), "--threads", str(threads)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    shutil.rmtree(db / "library", ignore_errors=True)
    return time.perf_counter() - start, sum(f.stat().st_size for f in db.glob("*.k2d"))


def classify(db: Path, reads: Path, out: Path, threads: int, unclassified: Path | None = None):
    command = ["kraken2", "--db", str(db), "--threads", str(threads), "--output", str(out), str(reads)]
    if unclassified:
        command[1:1] = ["--unclassified-out", str(unclassified)]
    start = time.perf_counter()
    subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    seconds = time.perf_counter() - start
    calls = {}
    for line in out.open():
        status, read_id, tax_id, *_ = line.split("\t")
        calls[read_id] = int(tax_id) if status == "C" else 0
    return calls, seconds


def score(calls: dict, truth_species, parents, ranks):
    per_species = defaultdict(Counter)
    reported = Counter()
    for read_id, tax_id in calls.items():
        true = int(read_id.split("|")[1])
        if tax_id == 0:
            outcome = "unclassified"
        else:
            species = to_species(tax_id, parents, ranks)
            if species is None:
                outcome = "above_species"
            else:
                reported[species] += 1
                outcome = "correct" if species == true else "wrong_species"
        per_species[true][outcome] += 1
    detected = {s for s, c in reported.items() if c >= DETECTION_MIN_READS}
    totals = Counter()
    for counts in per_species.values():
        totals.update(counts)
    n = sum(totals.values())
    return {
        "true_species_detected": len(detected & set(truth_species)),
        "true_species": len(truth_species),
        "false_species_reported": len(detected - set(truth_species)),
        "reads_correct": totals["correct"] / n,
        "reads_wrong_species": totals["wrong_species"] / n,
        "reads_above_species": totals["above_species"] / n,
        "reads_unclassified": totals["unclassified"] / n,
        "per_species": {str(k): dict(v) for k, v in per_species.items()},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--workdir", type=Path, required=True)
    parser.add_argument("--taxonomy-dir", type=Path, default=Path("data/taxonomy"))
    # Homebrew's macOS Kraken 2 is built without multi-threaded OpenMP; more than 1 thread aborts the build.
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--output", type=Path, default=SCRIPT_DIR / "kraken2_benchmark_results.json")
    args = parser.parse_args()
    work = args.workdir.resolve()
    genomes = work / "genomes"
    genomes.mkdir(parents=True, exist_ok=True)
    parents, ranks = load_taxonomy(args.taxonomy_dir)
    rng = random.Random(SEED)
    key = {c["symptom"]: c["expected_species"] for c in json.loads((SCRIPT_DIR / "recall_species_cases.json").read_text())["cases"]}

    con = duckdb.connect(str(MetadataQueryService.database_path()), read_only=True)
    reps = dict(con.execute("""
        SELECT species_tax_id, arg_max(assembly, official_reference::INT * 1000 + reference_suitability_score)
        FROM assemblies WHERE level = 'Complete Genome' AND species_tax_id IS NOT NULL GROUP BY species_tax_id
    """).fetchall())
    names = dict(con.execute("SELECT species_tax_id, any_value(scientific_name) FROM assemblies GROUP BY 1").fetchall())

    plan, species_of = {}, {acc: tax for tax, acc in reps.items()}
    for symptom, expected in key.items():
        truth, skipped = {}, []
        for name in expected:
            row = con.execute("SELECT species_tax_id FROM assemblies WHERE scientific_name LIKE ? GROUP BY 1 ORDER BY count(*) DESC LIMIT 1", [name + "%"]).fetchone()
            if not row or row[0] not in reps:
                skipped.append(name)
                continue
            other = con.execute("""
                SELECT assembly FROM assemblies WHERE species_tax_id = ? AND assembly <> ?
                ORDER BY CASE level WHEN 'Complete Genome' THEN 0 WHEN 'Chromosome' THEN 1 ELSE 2 END, assembly LIMIT 1
            """, [row[0], reps[row[0]]]).fetchone()
            if not other:
                skipped.append(name)
                continue
            truth[row[0]] = other[0]
            species_of[other[0]] = row[0]
        sql, params = MetadataQueryService.build_query({**DEFAULT_FILTERS, "symptoms": [symptom], "levels": ["Complete Genome"]}, count=True)
        library = sorted({r[0] for r in con.execute(sql.replace("SELECT count(*)", "SELECT DISTINCT species_tax_id", 1), params).fetchall()} & set(reps))
        plan[symptom] = {"truth": truth, "skipped": skipped, "library": library}

    needed = sorted(set(reps.values()) | {acc for p in plan.values() for acc in p["truth"].values()})
    print(f"Downloading {len(needed)} genomes (FULL library {len(reps)} species + truth genomes)...", flush=True)
    download(needed, genomes, species_of)

    print("Building FULL Kraken 2 database...", flush=True)
    full_db = work / "db_full"
    full_build_s, full_size = build_db(full_db, sorted(reps.values()), genomes, args.taxonomy_dir, args.threads)

    results = {"settings": {"reads_per_species": READS_PER_SPECIES, "read_length": READ_LENGTH, "error_rate": ERROR_RATE,
                            "detection_min_reads": DETECTION_MIN_READS, "full_library_species": len(reps),
                            "full_db_bytes": full_size, "full_db_build_seconds": full_build_s}, "symptoms": {}}
    for symptom, p in plan.items():
        if not p["truth"]:
            continue
        reads = work / f"reads_{symptom.replace(' ', '_')}.fa"
        simulate(p["truth"], genomes, reads, rng)
        db = work / f"db_{symptom.replace(' ', '_')}"
        meta_build_s, meta_size = build_db(db, [reps[s] for s in p["library"]], genomes, args.taxonomy_dir, args.threads)
        truth_species = list(p["truth"])
        full_calls, full_s = classify(full_db, reads, work / "out_full.txt", args.threads)
        unclassified = work / "unclassified.fa"
        meta_calls, meta_s = classify(db, reads, work / "out_meta.txt", args.threads, unclassified)
        retry_calls, retry_s = classify(full_db, unclassified, work / "out_retry.txt", args.threads) if unclassified.stat().st_size else ({}, 0.0)
        tiered = {**meta_calls, **{k: v for k, v in retry_calls.items()}}
        entry = {
            "truth_species": {str(s): names.get(s) for s in truth_species},
            "skipped_no_complete_genome": p["skipped"],
            "library_species": len(p["library"]),
            "truth_in_library": sum(s in p["library"] for s in truth_species),
            "metago_db_bytes": meta_size, "metago_db_build_seconds": meta_build_s,
            "FULL": {**score(full_calls, truth_species, parents, ranks), "seconds": round(full_s, 2)},
            "METAGO": {**score(meta_calls, truth_species, parents, ranks), "seconds": round(meta_s, 2)},
            "TIERED": {**score(tiered, truth_species, parents, ranks), "seconds": round(meta_s + retry_s, 2),
                       "reads_sent_to_full": len(retry_calls)},
        }
        results["symptoms"][symptom] = entry
        print(f"\n{symptom}: {len(truth_species)} true species, MetaGo library {len(p['library'])} of {len(reps)} species "
              f"({entry['truth_in_library']}/{len(truth_species)} true species kept) · database {meta_size / full_size:.0%} of FULL size")
        for name in ("FULL", "METAGO", "TIERED"):
            r = entry[name]
            print(f"  {name:<7} detected {r['true_species_detected']}/{r['true_species']} · false species {r['false_species_reported']:>2} · "
                  f"reads correct {r['reads_correct']:.1%} · wrong species {r['reads_wrong_species']:.1%} · "
                  f"unclassified {r['reads_unclassified']:.1%} · {r['seconds']}s", flush=True)

    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print(f"\nFull results: {args.output}")


if __name__ == "__main__":
    main()
