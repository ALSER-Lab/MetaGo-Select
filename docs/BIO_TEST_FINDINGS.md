# Bio-Test findings and handoff

## What the external project contains

The user-owned source project is located at `~/Downloads/Bio-Test`. It builds a
reference-genome metadata collection enriched with disease, symptom, and
human-host evidence. The full folder is about 1.4 GB because it includes a
Python environment and approximately 1.1 GB of source/cache data. The generated
CSV outputs used by MetaGo total only about 6.4 MB.

The experiment observed:

- 245 reference assemblies.
- 7,291 rows in the comprehensive normalized disease/symptom association table.
- 2,108 rows in the strict direct-only association table.
- 82 assemblies still unmatched in the comprehensive enrichment.

Do not commit the full external folder, `.venv`, caches, or upstream datasets.
Point MetaGo at its generated outputs using `BIO_TEST_DATASET_DIR`.

## Evidence sources represented

- NCBI reference-assembly metadata supplies assemblies, taxonomy, host, source,
  and collection fields.
- PathoPhenoDB v3 supplies pathogen–disease and disease–phenotype associations.
- Wikidata adds direct `has cause` and `symptoms and signs` assertions.
- EID2 adds evidence that an organism has sequence/publication records
  associated with humans.

These sources have different scopes and evidence quality. The output preserves
source, match level, confidence tier, and evidence details so the UI can expose
the basis of a result.

## Direct versus inferred evidence

The comprehensive workflow creates `inferred_low` associations when an exact
assembly lacks evidence but another assembly in its organism group has direct
PathoPhenoDB evidence. Those rows improve exploratory coverage but do not prove
that the exact organism causes the disease or symptom.

Consequently:

- `comprehensive_direct_only_associations.csv` is the default evaluation set.
- `comprehensive_reference_disease_symptom_associations.csv` is an exploratory
  expansion and must retain inference labels.
- EID2 human-host evidence supports host relevance only; it does not establish
  pathogenicity or symptom causation.
- OMIM cross-references must not be interpreted as evidence that a pathogen
  causes a human genetic disorder.

## Retrieval lessons

1. Common symptoms create many ties. Queries such as `fever`, `cough`, and
   `diarrhea` match many unrelated organisms, so plausible-looking top results
   are not evidence of accuracy.
2. Metadata can prioritize records, but cannot identify an organism without
   sequence or other confirmatory evidence.
3. Host, specimen, collection method, and exposure context should be scored
   separately from symptoms so users can inspect how each signal affected the
   result.
4. Approximate string similarity is much slower than token overlap at this
   scale and did not automatically produce more scientifically useful results.
5. Evaluation needs labeled expected assemblies and retrieval metrics such as
   recall@k, mean reciprocal rank, and time-to-first-correct-result.
6. Detection or association does not distinguish infection, colonization,
   contamination, or incidental presence.

## Current product boundary

The current branch tests metadata-guided candidate ordering. FASTQ files are
validated and summarized but their bases are not yet used for ranking. A future
sequence-aware evaluation should add sourmash or another sketch/index baseline,
read-level classification, and alignment verification before considering Evo 2
for unresolved sequences.

The local Llama model is limited to converting natural language into structured
metadata. It must not invent missing clinical facts or generate diagnoses.
