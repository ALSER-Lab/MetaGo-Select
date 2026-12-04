#!/usr/bin/env python3
"""Build a curated species/genus -> symptom table from two free, public knowledge bases.

Sources (both CC0):
  * Wikidata: diseases with "symptoms and signs" (P780) whose cause (P828), pathogen (P1060) or
    "is cause of" (P1542) link is a taxon with an NCBI Taxonomy ID (P685).
  * Human Disease Ontology (doid.obo): definitions of the form
    "... has_material_basis_in <organism> ... has_symptom <symptom> ...".

Every taxon is resolved to its species (or genus) with the NCBI taxonomy dump, so strain-level
entries count for their species. Symptom text is mapped to the app's supported symptom words.

Output CSV columns: tax_id, rank, name, symptoms, diseases, source.
Pass it to build_demo_database.py --species-knowledge; rows are tagged curated_*_knowledge, i.e.
species-level knowledge, never direct evidence about one genome.

Usage:
  uv run python scripts/fetch_symptom_knowledge.py --taxonomy-dir data/taxonomy --output OUT.csv
"""

import argparse
import csv
import io
import re
from collections import defaultdict
from pathlib import Path

import requests

WIKIDATA_QUERY = """
SELECT DISTINCT ?taxid ?diseaseLabel ?symptomLabel WHERE {
  ?disease wdt:P780 ?symptom .
  { ?disease wdt:P828 ?taxon } UNION { ?disease wdt:P1060 ?taxon } UNION { ?taxon wdt:P1542 ?disease } .
  ?taxon wdt:P685 ?taxid .
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""
DOID_URL = "https://raw.githubusercontent.com/DiseaseOntology/HumanDiseaseOntology/main/src/ontology/doid.obo"
HEADERS = {"User-Agent": "MetaGo-Select/1.0 (symptom knowledge build)"}

SYMPTOM_PATTERNS = {
    "fever": r"fever|febrile|pyrexia",
    "cough": r"cough",
    "diarrhea": r"diarrh",
    "pneumonia": r"pneumonia",
    "meningitis": r"meningitis",
    "vomiting": r"vomit",
    "nausea": r"nausea",
    "headache": r"headache",
    "fatigue": r"fatigue|malaise",
    "rash": r"rash|exanthem",
    "abdominal pain": r"abdominal pain|abdominal cramp|stomach pain",
}


def canonical_symptoms(text: str) -> set[str]:
    text = text.casefold()
    return {name for name, pattern in SYMPTOM_PATTERNS.items() if re.search(pattern, text)}


def load_taxonomy(directory: Path):
    parents, ranks = {}, {}
    with (directory / "nodes.dmp").open(encoding="utf-8") as source:
        for line in source:
            fields = [field.strip() for field in line.split("|")]
            parents[int(fields[0])] = int(fields[1])
            ranks[int(fields[0])] = fields[2]
    names, by_name = {}, {}
    with (directory / "names.dmp").open(encoding="utf-8") as source:
        for line in source:
            fields = [field.strip() for field in line.split("|")]
            if fields[3] == "scientific name":
                names[int(fields[0])] = fields[1]
                by_name.setdefault(fields[1].casefold(), int(fields[0]))
    return parents, ranks, names, by_name


def resolve(tax_id: int, parents, ranks):
    """Walk up to the nearest species (or genus) node; None above genus."""
    seen = set()
    while tax_id in parents and tax_id not in seen:
        seen.add(tax_id)
        if ranks.get(tax_id) in {"species", "genus"}:
            return tax_id, ranks[tax_id]
        if ranks.get(tax_id) in {"family", "order", "class", "phylum", "kingdom", "superkingdom", "domain"}:
            return None
        tax_id = parents[tax_id]
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--taxonomy-dir", type=Path, default=Path("data/taxonomy"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    parents, ranks, names, by_name = load_taxonomy(args.taxonomy_dir)
    table = defaultdict(lambda: {"symptoms": set(), "diseases": set(), "source": set()})

    response = requests.get("https://query.wikidata.org/sparql", params={"query": WIKIDATA_QUERY},
                            headers={**HEADERS, "Accept": "text/csv"}, timeout=120)
    response.raise_for_status()
    wikidata_rows = 0
    for row in csv.DictReader(io.StringIO(response.text)):
        try:
            resolved = resolve(int(row["taxid"]), parents, ranks)
        except (TypeError, ValueError):
            continue
        symptoms = canonical_symptoms(row.get("symptomLabel") or "")
        if not resolved or not symptoms:
            continue
        entry = table[resolved]
        entry["symptoms"] |= symptoms
        entry["diseases"].add((row.get("diseaseLabel") or "").casefold())
        entry["source"].add("wikidata")
        wikidata_rows += 1

    response = requests.get(DOID_URL, headers=HEADERS, timeout=120)
    response.raise_for_status()
    doid_rows = 0
    for block in response.text.split("\n[Term]\n")[1:]:
        name = re.search(r"^name: (.+)$", block, re.M)
        definition = re.search(r'^def: "(.*?)" \[', block, re.M)
        if not name or not definition or "is_obsolete: true" in block:
            continue
        organisms = re.findall(r"has_material_basis_in ([A-Z][a-z]+(?: [a-z]+)?)", definition.group(1))
        symptom_text = " ".join(re.findall(r"has_symptom ([^,.]+)", definition.group(1)))
        symptoms = canonical_symptoms(symptom_text)
        if not symptoms:
            continue
        for organism in organisms:
            tax_id = by_name.get(organism.casefold())
            resolved = resolve(tax_id, parents, ranks) if tax_id else None
            if not resolved:
                continue
            entry = table[resolved]
            entry["symptoms"] |= symptoms
            entry["diseases"].add(name.group(1).casefold())
            entry["source"].add("disease_ontology")
            doid_rows += 1

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("w", newline="", encoding="utf-8") as out:
        writer = csv.writer(out)
        writer.writerow(["tax_id", "rank", "name", "symptoms", "diseases", "source"])
        for (tax_id, rank), entry in sorted(table.items(), key=lambda item: names.get(item[0][0], "")):
            writer.writerow([
                tax_id, rank, names.get(tax_id, ""), "; ".join(sorted(entry["symptoms"])),
                "; ".join(sorted(d for d in entry["diseases"] if d)), "; ".join(sorted(entry["source"])),
            ])
    print(f"Wikidata links used: {wikidata_rows} · Disease Ontology links used: {doid_rows} · taxa written: {len(table)}")


if __name__ == "__main__":
    main()
