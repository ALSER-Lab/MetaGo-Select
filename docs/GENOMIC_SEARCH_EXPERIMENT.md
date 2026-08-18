# Genomic search experiment

This branch tests whether structured sample context and symptom metadata can
rank likely reference-assembly records before a broader genomic search. It does
not fine-tune an LLM and does not provide diagnoses.

## Data

The current fixture is the external `Bio-Test` project. Do not copy its `.venv`
or generated outputs into this repository. Configure the output directory:

```bash
export BIO_TEST_DATASET_DIR="$HOME/Downloads/Bio-Test/outputs"
```

The interface uses these existing files:

- `comprehensive_direct_only_associations.csv`
- `comprehensive_reference_disease_symptom_associations.csv`
- `comprehensive_reference_genomes_with_human_host_evidence.csv`

The source project enriches NCBI reference-assembly metadata with disease and
phenotype associations from PathoPhenoDB, Wikidata, and human-host evidence
from EID2. The comprehensive dataset includes explicitly labeled low-confidence
organism-group inference. Direct evidence should be the default comparison.

## Methods

- `token_overlap`: unweighted query-token overlap baseline.
- `weighted_fields`: gives symptoms and disease labels more weight than host
  and collection context.
- `fuzzy_text`: combines token overlap with approximate field-text similarity.

An optional local Ollama adapter uses `llama3.2:3b` with a strict JSON schema to
extract explicitly stated host, specimen, symptom, and collection metadata from
natural language. It does not fine-tune a model, infer diagnoses, or replace the
deterministic rankers. If Ollama is unavailable, the request falls back to raw
text and reports that fallback in the response.

All methods return ranked assembly accessions, matched terms, evidence labels,
rows scanned, and wall-clock ranking time. Dataset-size controls allow runs over
100, 1,000, or every available row.

## Upload behavior

An optional FASTQ file is inspected in memory for basic format, read count, and
mean read length. It is not written to disk and is not yet used for ranking.
The default experiment limit is 50 MB and can be changed with
`BIO_TEST_MAX_UPLOAD_MB`.

A harmless four-read fixture for interface testing is available at
`docs/fixtures/synthetic_respiratory_test.fastq`. Its arbitrary sequence does
not represent an organism or patient and must not be used to evaluate ranking
accuracy.

## Current boundary

This is a metadata retrieval experiment. Sequence-aware methods such as
sourmash, Kraken 2, minimap2, and Evo 2 remain future adapters and must not be
presented as active until reference sequences and indexes are configured.

The current dataset is only a few thousand association rows, so remote GPU
compute would add cost without useful acceleration. Vast.ai should only be used
for later sequence-scale benchmarks with an explicit cost ceiling and automatic
instance destruction.

## Baseline finding

On the 7,291-row comprehensive association table, a local exploratory query
(`dog respiratory nasal cough fever kennel`) produced these wall-clock times on
the development Mac:

| Method | Time | Rows |
| --- | ---: | ---: |
| Token overlap | 33 ms | 7,291 |
| Weighted fields | 38 ms | 7,291 |
| Fuzzy text | 697 ms | 7,291 |

These are development measurements, not a controlled benchmark. They establish
that remote compute is unjustified at the current scale and expose a relevance
problem for later evaluation: common symptoms create many tied candidates.
Accuracy must be measured with labeled expected assemblies, not inferred from
latency or from plausible-looking top results.

## Vast.ai demo benchmark

The final public-API benchmark ran on Vast.ai instance `48034657` using a GTX
1650 offer at approximately $0.0467/hour. Requests went through authentication
and the public HTTP API. Server-side ranker time and total client round-trip time
were recorded separately.

| Rows | Method | Server time | Round trip |
| ---: | --- | ---: | ---: |
| 100 | Token overlap | 2.689 ms | 0.204 s |
| 100 | Weighted fields | 3.096 ms | 0.253 s |
| 100 | Fuzzy text | 50.181 ms | 0.231 s |
| 1,000 | Token overlap | 24.053 ms | 0.251 s |
| 1,000 | Weighted fields | 27.625 ms | 0.232 s |
| 1,000 | Fuzzy text | 309.153 ms | 0.526 s |
| 7,291 | Token overlap | 97.865 ms | 0.413 s |
| 7,291 | Weighted fields | 114.755 ms | 0.432 s |
| 7,291 | Fuzzy text | 1,494.343 ms | 1.825 s |

With `llama3.2:3b`, the synthetic four-read FASTQ, and full-table weighted
ranking, two consecutive end-to-end requests measured:

| Run | Total time | Ranker time | Extraction result |
| ---: | ---: | ---: | --- |
| 1 | 7.858 s | 115.077 ms | dog; nasal swab; cough, fever, diarrhea |
| 2 | 3.118 s | 115.932 ms | dog; nasal swab; cough, fever, diarrhea |

Both LLM runs returned schema-valid metadata without fallback and the FASTQ
parser counted all four records. These are exploratory single-run measurements,
not statistically controlled performance claims. They show that LLM inference,
not metadata ranking, dominates end-to-end latency.
