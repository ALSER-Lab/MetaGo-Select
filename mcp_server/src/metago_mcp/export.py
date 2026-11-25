"""Write the files a Kraken pipeline needs. This server never downloads genomes or runs Kraken."""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

from .ranking import limits, load, reader, selected_sql
from .store import Store, UserError

ACCESSION = re.compile(r"^GC[AF]_\d{9}\.\d+$")


def safe_cell(value):
    """Stop spreadsheets from running a dataset value as a formula."""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" else value


def export_tiers(store: Store, ranking_id: str) -> dict:
    folder, recipe, saved = load(store, ranking_id)
    target = store.config.exports_dir / ranking_id
    target.mkdir(mode=0o700, exist_ok=True)
    chosen = selected_sql(recipe)
    tier_count = len(limits(recipe))
    connection = reader(folder)
    tiers, skipped = [], 0
    try:
        for tier in range(1, tier_count + 1):
            rows = connection.execute(
                f"SELECT id, taxid FROM ranking WHERE tier = ? AND {chosen} ORDER BY position", [tier]).fetchall()
            good = [(i, t) for i, t in rows if ACCESSION.match(i)]
            skipped += len(rows) - len(good)
            (target / f"tier{tier}_accessions.txt").write_text("".join(f"{i}\n" for i, _ in good))
            taxids = [(i, t) for i, t in good if t and re.fullmatch(r"\d+(\.0)?", t)]
            (target / f"tier{tier}_taxids.tsv").write_text("".join(f"{i}\t{t.split('.')[0]}\n" for i, t in taxids))
            tiers.append({"tier": tier, "genomes": len(good), "with_taxid": len(taxids)})
        cursor = connection.execute(
            f"SELECT position, tier, id, group_name, dataset, taxid, in_group AS rank_in_group, reason FROM ranking WHERE {chosen} ORDER BY position")
        with (target / "ranking.csv").open("w", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([c[0] for c in cursor.description])
            for row in cursor.fetchall():
                writer.writerow([safe_cell(v) for v in row])
    finally:
        connection.close()
    shutil.copy(folder / "ranking.parquet", target / "full_ranking.parquet")
    (target / "recipe.json").write_text(json.dumps(saved, indent=1))
    usable = sum(t["with_taxid"] for t in tiers)
    warnings = []
    if skipped:
        warnings.append(f"{skipped} selected genomes were left out of the tier files: their IDs are not NCBI assembly accessions.")
    if usable:
        script = target / "run_kraken_rounds.sh"
        script.write_text(SCRIPT.replace("@ROUNDS@", " ".join(str(t["tier"]) for t in tiers if t["with_taxid"])))
        script.chmod(0o755)
        without = sum(t["genomes"] - t["with_taxid"] for t in tiers)
        if without:
            warnings.append(f"{without} genomes have no TaxID, so the Kraken script skips them.")
    else:
        (target / "run_kraken_rounds.sh").unlink(missing_ok=True)
        warnings.append("No Kraken script was written: set taxid_column in the recipe so Kraken knows each genome's species.")
    return {"folder": str(target), "tiers": tiers, "files": sorted(p.name for p in target.iterdir()), "warnings": warnings,
            "note": "full_ranking.parquet holds every genome in order. The scientist runs the script on their own computer; "
                    "it downloads genomes from NCBI and needs Kraken 2 and NCBI's datasets tool."}


SCRIPT = r"""#!/usr/bin/env bash
# Search reads against each tier in turn. Reads a tier cannot identify move on to the next tier.
#
# Usage:  ./run_kraken_rounds.sh reads.fastq              (single-end)
#         ./run_kraken_rounds.sh reads_1.fastq reads_2.fastq   (paired-end)
# Needs:  kraken2, kraken2-build, NCBI datasets, unzip
# Set THREADS or WORKDIR to change the defaults. Finished databases are reused.
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
threads="${THREADS:-4}"
work="${WORKDIR:-$here/kraken_work}"
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then sed -n '2,7p' "$0"; exit 1; fi
for tool in kraken2 kraken2-build datasets unzip; do
  command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 1; }
done
for file in "$@"; do [ -f "$file" ] || { echo "No such file: $file" >&2; exit 1; }; done
mkdir -p "$work/results"

# Kraken needs NCBI's species tree once; every tier shares it.
if [ ! -f "$work/taxonomy.done" ]; then
  rm -rf "$work/shared"
  kraken2-build --download-taxonomy --skip-maps --db "$work/shared"
  touch "$work/taxonomy.done"
fi

reads=("$@")
for tier in @ROUNDS@; do
  db="$work/tier$tier"
  if [ ! -f "$db.done" ]; then
    rm -rf "$db" "$work/genomes$tier"
    mkdir -p "$db" "$work/genomes$tier"
    cp -R "$work/shared/taxonomy" "$db/taxonomy"
    cut -f1 "$here/tier${tier}_taxids.tsv" > "$work/genomes$tier/wanted.txt"
    datasets download genome accession --inputfile "$work/genomes$tier/wanted.txt" --include genome \
      --filename "$work/genomes$tier/genomes.zip"
    unzip -q -o "$work/genomes$tier/genomes.zip" -d "$work/genomes$tier"
    missing=0
    while IFS=$'\t' read -r accession taxid; do
      found=0
      for fasta in "$work/genomes$tier/ncbi_dataset/data/$accession"/*.fna; do
        [ -f "$fasta" ] || continue
        found=1
        # Label every sequence with its species so Kraken needs no lookup tables.
        awk -v t="$taxid" '/^>/ {sub(/^>/, ""); split($0, a, " "); print ">" a[1] "|kraken:taxid|" t; next} {print}' \
          "$fasta" > "$work/genomes$tier/$accession.labelled.fna"
        kraken2-build --add-to-library "$work/genomes$tier/$accession.labelled.fna" --db "$db"
      done
      if [ "$found" -eq 0 ]; then missing=$((missing + 1)); echo "Not downloaded: $accession" >&2; fi
    done < "$here/tier${tier}_taxids.tsv"
    [ "$missing" -eq 0 ] || echo "Tier $tier: $missing genomes were not available" >&2
    kraken2-build --build --db "$db" --threads "$threads"
    touch "$db.done"
  fi

  out="$work/results/tier$tier"
  if [ "${#reads[@]}" -eq 2 ]; then
    kraken2 --db "$db" --threads "$threads" --paired --report "$out.report.txt" --output "$out.kraken.txt" \
      --unclassified-out "$out.unidentified#.fastq" "${reads[@]}"
    reads=("$out.unidentified_1.fastq" "$out.unidentified_2.fastq")
  else
    kraken2 --db "$db" --threads "$threads" --report "$out.report.txt" --output "$out.kraken.txt" \
      --unclassified-out "$out.unidentified.fastq" "${reads[@]}"
    reads=("$out.unidentified.fastq")
  fi
  if [ ! -s "${reads[0]}" ]; then echo "Every read was identified by tier $tier."; break; fi
done
echo "Results: $work/results"
"""
