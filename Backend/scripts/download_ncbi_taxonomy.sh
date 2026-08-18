#!/usr/bin/env bash
set -euo pipefail

destination="${1:-data/taxonomy}"
mkdir -p "$destination"
curl -fL --retry 3 \
  https://ftp.ncbi.nlm.nih.gov/pub/taxonomy/taxdump.tar.gz \
  -o "$destination/taxdump.tar.gz"
tar -xzf "$destination/taxdump.tar.gz" -C "$destination" \
  nodes.dmp names.dmp merged.dmp
echo "NCBI taxonomy installed in $destination"
