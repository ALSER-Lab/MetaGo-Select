#!/usr/bin/env python3
"""Rebuild the two input CSVs that build_demo_database.py needs, from public NCBI metadata only.

Inputs (all public, metadata only, no genome sequences):
  * Pathogen_{Complete,Chromosome,Scaffold,Contig}_Reference_Final.csv
      NCBI Pathogen Detection isolate metadata (2,072,992 assemblies), as exported for the project.
  * assembly_summary_refseq.txt
      https://ftp.ncbi.nlm.nih.gov/genomes/ASSEMBLY_REPORTS/assembly_summary_refseq.txt
      Used only for NCBI's own "reference genome" flag (refseq_category).

Outputs:
  * all_assemblies_reference_suitability_scores.csv
  * comprehensive_reference_genomes_with_human_host_evidence.csv

Every value is derived from the assembly's own NCBI record with fixed, documented rules (below),
so the labels are reproducible and do NOT come from MicroPhenoDB, Disbiome or any textbook list.
That keeps them independent of the databases used later to check them.

Reference suitability score (0-100, a ranking heuristic, not a probability):
  assembly level   Complete Genome 50 · Chromosome 40 · Scaffold 20 · Contig 10
  NCBI reference   +30 when NCBI marks the assembly (or its RefSeq pair) as "reference genome"
  contiguity (N50) +20 if >= 1 Mb · +12 if >= 100 kb · +6 if >= 20 kb
  tier             high >= 80 · medium >= 50 · low < 50

Human host evidence: Host is Homo sapiens/human, or Source type is "human".
  (The original column name says EID2; this rebuild uses the assembly's own NCBI host field instead.)

Diseases: the submitter's "Host disease" text, lower-cased, with placeholders such as
  "not collected", "missing", "healthy" or "carriage" removed. Kept only for human-host records.

Symptoms: one of the app's supported symptom words is recorded only when the record has a human
  host and its Host disease or Isolation source text literally names it (or an exact spelling
  variant, e.g. diarrhoea).
  "Streptococcus pneumonia(e)" / "Klebsiella pneumonia(e)" are organism names, not pneumonia, and are excluded.

Evidence genomes: up to EVIDENCE_PER_SPECIES per species are written to the evidence CSV (direct
  evidence); all other genomes of that species receive species-level evidence in the app.

Usage:
  uv run python scripts/prepare_database_inputs.py RAW_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb

PLACEHOLDERS = (
    "not available", "not collected", "not provided", "not applicable", "missing", "unknown", "none",
    "na", "n/a", "-", "--", ".", "healthy", "carriage", "asymptomatic", "asymptomatic carriage",
    "asymptomatic colonization", "colonization", "colonisation", "not known", "no", "null",
    "restricted access", "not determined", "unspecified", "other", "diseased", "disease",
)

# symptom -> regular expression applied to cleaned host-disease + isolation-source text
SYMPTOM_PATTERNS = {
    "fever": r"\bfever|\bfebrile\b|\bpyrexia",
    "cough": r"\bcough|\bpertussis\b|whooping",
    "diarrhea": r"diarrh",
    "pneumonia": r"\bpneumonia\b",
    "meningitis": r"meningitis",
    "vomiting": r"vomit|\bemesis\b",
    "nausea": r"\bnausea",
    "headache": r"headache",
    "fatigue": r"fatigue",
    "rash": r"\brash\b",
    "abdominal pain": r"abdominal pain",
}


# Evidence genomes kept per species. build_demo_database.py concatenates every evidence genome of a
# species into each search row; with all 1.4M human-host genomes that string reaches ~7 MB per
# Salmonella row and ranked searches run out of memory. Keeping the best-documented genomes per
# species (symptom named > human host > disease named > reference score) matches the original
# "reference genomes with evidence" design; every other genome inherits species-level evidence.
EVIDENCE_PER_SPECIES = 100


def sql_quote(value: str) -> str:
    return value.replace("'", "''")


def main() -> None:
    raw, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute(f"""
        CREATE TABLE g AS SELECT * FROM read_csv('{sql_quote(str(raw))}/Pathogen_*_Reference_Final.csv',
            header=true, all_varchar=true, union_by_name=true)
    """)
    con.execute(f"""
        CREATE TABLE refseq AS SELECT "#assembly_accession" AS gcf, gbrs_paired_asm AS gca, refseq_category
        FROM read_csv('{sql_quote(str(raw))}/assembly_summary_refseq.txt', delim='\t', skip=1, header=true,
            all_varchar=true, quote='', ignore_errors=true)
        WHERE refseq_category = 'reference genome'
    """)
    placeholders = ", ".join(f"'{sql_quote(p)}'" for p in PLACEHOLDERS)
    con.execute(f"""
        CREATE TABLE base AS SELECT
          Assembly, "Scientific name" AS scientific_name, "Species TaxID" AS species_tax_id,
          "Organism group" AS organism_group, Level,
          TRY_CAST(N50 AS BIGINT) AS n50,
          (lower(coalesce("Reference Genome", '')) = 'reference genome'
             OR Assembly IN (SELECT gca FROM refseq) OR Assembly IN (SELECT gcf FROM refseq)) AS official_reference,
          (lower(coalesce(Host, '')) LIKE 'homo sapiens%' OR lower(trim(coalesce(Host, ''))) = 'human'
             OR lower(trim(coalesce("Source type", ''))) = 'human') AS human_host,
          CASE WHEN lower(trim(coalesce("Host disease", ''))) IN ({placeholders}) THEN NULL
               ELSE nullif(lower(trim("Host disease")), '') END AS disease,
          regexp_replace(
              lower(coalesce("Host disease", '') || ' | ' || coalesce("Isolation source", '')),
              '(streptococcus|klebsiella|s\\.|k\\.)\\s*pneumoniae?', ' ', 'g') AS clue_text
        FROM g
    """)
    con.execute("""
        CREATE TABLE scored AS SELECT *,
          least(100,
            CASE Level WHEN 'Complete Genome' THEN 50 WHEN 'Chromosome' THEN 40 WHEN 'Scaffold' THEN 20 ELSE 10 END
            + CASE WHEN official_reference THEN 30 ELSE 0 END
            + CASE WHEN n50 >= 1000000 THEN 20 WHEN n50 >= 100000 THEN 12 WHEN n50 >= 20000 THEN 6 ELSE 0 END
          ) AS score
        FROM base
    """)
    con.execute(f"""
        COPY (SELECT Assembly, scientific_name AS "Scientific name", species_tax_id AS "Species TaxID",
                     organism_group AS "Organism group", Level,
                     score AS reference_suitability_score,
                     CASE WHEN score >= 80 THEN 'high' WHEN score >= 50 THEN 'medium' ELSE 'low' END AS reference_suitability_tier,
                     official_reference,
                     'level ' || Level || CASE WHEN official_reference THEN '; NCBI reference genome' ELSE '' END
                       || CASE WHEN n50 IS NOT NULL THEN '; N50 ' || n50 ELSE '' END AS selection_reason
              FROM scored)
        TO '{sql_quote(str(out / "all_assemblies_reference_suitability_scores.csv"))}' (HEADER, DELIMITER ',')
    """)
    symptom_exprs = " , ".join(
        f"CASE WHEN regexp_matches(clue_text, '{sql_quote(pattern)}') THEN '{name}' END"
        for name, pattern in SYMPTOM_PATTERNS.items()
    )
    con.execute(f"""
        CREATE TABLE enrich AS SELECT Assembly, species_tax_id, human_host,
          -- The app treats symptoms as human symptoms, so disease/symptom text is kept only from human hosts
          -- (validation found 11 of 40 sampled labels came from dogs, cattle and other animals).
          CASE WHEN human_host THEN disease END AS disease,
          CASE WHEN human_host THEN
            nullif(array_to_string(list_filter([{symptom_exprs}], x -> x IS NOT NULL), '; '), '') END AS symptoms
        FROM base
    """)
    con.execute(f"""
        COPY (SELECT Assembly, species_tax_id AS "Species TaxID", human_host AS eid2_human_host_evidence,
                     -- 'not recorded' (not NULL/empty, which CSV readers turn into NULL) means "this assembly has
                     -- its own record and it names no disease/symptom". build_demo_database.py coalesces NULLs to
                     -- species-level evidence, which would otherwise give every assembly of a species every
                     -- symptom ever recorded for that species.
                     coalesce(disease, 'not recorded') AS diseases, coalesce(symptoms, 'not recorded') AS symptoms,
                     'direct_ncbi_metadata' AS confidence_tiers
              FROM (
                SELECT e.*, row_number() OVER (
                    PARTITION BY e.species_tax_id
                    ORDER BY (e.symptoms IS NOT NULL) DESC, e.human_host DESC, (e.disease IS NOT NULL) DESC,
                             s.score DESC, e.Assembly
                ) AS rank_in_species
                FROM enrich e JOIN scored s USING (Assembly)
                WHERE e.human_host OR e.disease IS NOT NULL OR e.symptoms IS NOT NULL
              ) WHERE rank_in_species <= {EVIDENCE_PER_SPECIES})
        TO '{sql_quote(str(out / "comprehensive_reference_genomes_with_human_host_evidence.csv"))}' (HEADER, DELIMITER ',')
    """)
    stats = con.execute("""
        SELECT count(*), count(*) FILTER (WHERE official_reference), count(*) FILTER (WHERE human_host),
               count(*) FILTER (WHERE disease IS NOT NULL)
        FROM base
    """).fetchone()
    symptom_counts = con.execute("""
        SELECT s, count(*) FROM (SELECT unnest(string_split(symptoms, '; ')) AS s FROM enrich WHERE symptoms IS NOT NULL)
        GROUP BY 1 ORDER BY 2 DESC
    """).fetchall()
    print(f"assemblies {stats[0]:,} · NCBI reference genomes {stats[1]:,} · human host {stats[2]:,} · with host disease {stats[3]:,}")
    print("assemblies with each symptom:", ", ".join(f"{s} {n:,}" for s, n in symptom_counts))


if __name__ == "__main__":
    main()
