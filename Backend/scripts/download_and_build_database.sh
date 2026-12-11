#!/usr/bin/env bash
# Download the source metadata and build the DuckDB genome catalog in one step.
#
# Usage (from the Backend folder; needs uv: https://docs.astral.sh/uv/):
#   ./scripts/download_and_build_database.sh [OUTPUT.duckdb]
#
# Downloads about 700 MB of metadata (no genome sequences) into data/raw and data/taxonomy:
#   * four Pathogen_*_Reference_Final.csv files (Complete, Chromosome, Scaffold, Contig) from the team's Google Drive
#   * assembly_summary_refseq.txt and the taxonomy dump from NCBI
# Files already downloaded are reused. An existing OUTPUT file is replaced.
set -euo pipefail
cd "$(dirname "$0")/.."

output="${1:-data/metago_demo.duckdb}"
raw=data/raw
prepared=data/prepared
mkdir -p "$raw" "$prepared"

# Google Drive file IDs, from reference_vs_not_reference_vs_NA_analysis.ipynb
drive_ids=(
  1eX1InWOeLVo5SaK5LSElriPoNMLnWrzM
  1b-a4-P-_6kxv3V0NkD0gFy7ccvV_8Atl
  19lJJWvpMjz3j9_oBIHROHeAa9Bf5Gw6E
  1cZyRpmBYcYSuls05xiFNBS2SwWFsOFuj
)
count_csvs() { find "$raw" -name 'Pathogen_*_Reference_Final.csv' | wc -l | tr -d ' '; }

if [ "$(count_csvs)" -ne 4 ]; then
  for id in "${drive_ids[@]}"; do
    (cd "$raw" && uvx gdown "$id")
  done
fi
if [ "$(count_csvs)" -ne 4 ]; then
  echo "Expected 4 Pathogen_*_Reference_Final.csv files in $raw, found $(count_csvs)." >&2
  exit 1
fi

if [ ! -s "$raw/assembly_summary_refseq.txt" ]; then
  curl -fL --retry 3 -o "$raw/assembly_summary_refseq.txt.part" \
    https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/assembly_summary_refseq.txt
  mv "$raw/assembly_summary_refseq.txt.part" "$raw/assembly_summary_refseq.txt"
fi
if [ ! -s data/taxonomy/nodes.dmp ] || [ ! -s data/taxonomy/names.dmp ]; then
  ./scripts/download_ncbi_taxonomy.sh data/taxonomy
fi

uv run python scripts/prepare_database_inputs.py "$raw" "$prepared"
uv run python scripts/build_demo_database.py \
  --scores "$prepared/all_assemblies_reference_suitability_scores.csv" \
  --enrichment "$prepared/comprehensive_reference_genomes_with_human_host_evidence.csv" \
  --taxonomy-dir data/taxonomy \
  --species-knowledge scripts/species_symptom_knowledge.csv \
  --output "$output"
echo "Database ready: Backend/$output"
