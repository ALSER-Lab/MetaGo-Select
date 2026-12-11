# MetaGo-Select: abstract and methodology (draft)

Repository: `ALSER-Lab/MetaGo-Select` (private)
Draft written with Claude from the repository's code and result files.

## Abstract (sample)

Metagenomic classifiers compare sequencing reads against reference genome libraries that now hold millions of assemblies. Searching all of them is expensive, and closely related genomes can cause reads to be assigned to the wrong species. We present MetaGo-Select, a system that turns a plain-language description of a sample into a smaller, ranked set of reference genomes to search first. A large language model (LLM) converts the request into structured search fields, while deterministic, validated database queries and fixed ranking rules select the genomes, so the same structured request on the same data always gives the same result. The catalog covers 2,072,992 assemblies from 1,275 species and uses metadata only. A second mode matches symptoms to clinical syndromes and ranks species in tiers using PubMed co-occurrence counts. We tested the metadata-filtered libraries with Kraken 2 on simulated reads for eight symptoms (45 symptom–species pairs). Searching the selected library first, then searching only the unclassified reads against a 258-species library, detected all 45 expected pairs, as did searching the 258-species library alone. It reduced false species reports from 62 to 26 and raised the mean share of correctly assigned reads from 71.1% to 82.6%. Using the selected library alone missed 6 of the 45 pairs, which supports using it as a first pass and not as a replacement. These results are preliminary: testing on real samples and an expert-reviewed answer key are still needed.

**Keywords:** metagenomics, reference genome selection, large language models, taxonomic classification, Kraken 2

## Methodology

### 1. Genome catalog
- We built the catalog from public NCBI assembly metadata: 2,072,992 assemblies from 1,275 species, stored in DuckDB. No genome sequences are stored.
- Each assembly has a 0–100 suitability score: assembly level (complete 50, chromosome 40, scaffold 20, contig 10), plus 30 if NCBI marks it as a reference genome, plus up to 20 for contiguity (N50). The score is a ranking heuristic, not a probability.
- Symptom labels come from the host-disease and isolation-source text of human-host records. Species- and genus-level links from Wikidata and the Human Disease Ontology fill gaps and are tagged by source.
- NCBI Taxonomy supplies species, genus, family and order.

### 2. Plain-language request to filter plan (web application)
- An LLM (default: Gemini 2.5 Flash) converts the request into a constrained plan containing only known fields and allowed operators. It never writes or runs SQL in this application.
- A scope check asks a clarifying question when a request is about animals, crops or the environment, or mixes these with human symptoms.
- The validated plan runs as a parameterized DuckDB query. Three evidence modes control how wide the search is:
  - **Strict:** direct evidence on the assembly only.
  - **Balanced:** adds close symptom terms and species-level evidence.
  - **Broad:** adds related diseases and genus-level candidates.
- Users can edit the filters and export the result with the evidence behind each row.

### 3. Sample description to ranked species (sample search)
1. A chat model fills in the search fields (host, symptoms, and optional organisms and genome quality).
2. Symptom phrases are matched to 46 clinical syndromes, first by exact synonym, then by PubMedBERT embedding similarity with a cutoff of 0.6. Viral, fungal and parasitic syndromes are reported as out of scope.
3. For each syndrome, we count the PubMed papers tagged with both the syndrome and the bacterium (MeSH terms).
4. Species are placed in tiers. Here *n* is the number of shared papers, *top* is the highest *n* of any catalog species for that syndrome, and *share* is *n* divided by all papers on the species.

| Tier | Rule |
| --- | --- |
| 1 | n ≥ 25% of top, or share ≥ 10% with n ≥ 20 |
| 2 | n ≥ 3% of top, or share ≥ 2% with n ≥ 5 |
| 3 | n ≥ 5, or genus-level evidence only |
| Rest | all other species, searched last |

5. Species that are easily confused share a tier. For human samples, species never recorded in humans move to the last tier. No species is removed.
6. The best 3, 2 and 1 genomes per species are chosen for tiers 1, 2 and 3, ordered by assembly level, then official reference status, then suitability score.
7. The output lists NCBI taxonomy IDs and accessions, for use with Kraken 2 + Bracken or Metalign.

### 4. Evaluation
**Kraken 2 benchmark (web application libraries, balanced mode, complete genomes).** For eight symptoms we simulated 3,000 reads of 150 bp per expected species, with 0.5% errors. Reads came from a different assembly than the one in the library. There were 45 symptom–species pairs covering 24 distinct species; expected species without a complete genome were skipped. A species counted as detected at 50 or more reads.

| Library | Expected pairs found | False species reported | Reads on correct species | Reads on wrong species |
| --- | --- | --- | --- | --- |
| Full (258 species) | 45/45 | 62 | 71.1% | 10.2% |
| Selected library only | 39/45 | 20 | 69.1% | 2.9% |
| Tiered (selected, then full) | 45/45 | 26 | 82.6% | 5.3% |

Read percentages are means over the eight symptoms. The selected databases were 4–29% of the full database's size (median 7.4%).

**Library size.** Balanced mode limited to complete genomes kept 39 of 45 expected pairs (87%) with a median library of 1.1% of the catalog.

**Request understanding.** On 18 held-out requests, the application with Gemini 2.5 Flash produced the expected plan for 17 (94%), compared with 7 (39%) using the safety check and rule-based parser without an LLM.

### 5. Limitations
- Reads were simulated, with equal abundance and no host DNA, in a single run.
- The "full" library had 258 species with complete genomes, not all 2 million assemblies.
- The expected-species lists and test requests were written during development with AI help, and have not been reviewed by a clinical microbiologist.
- Tiered search can do worse for a species cut from the first library when a close relative stays in it: *Salmonella enterica* had 73% of reads correct, compared with 85% using the full library.
- **The PubMed-based sample search (Section 3) has not been benchmarked yet.** The Kraken 2 results above apply to the web application's libraries only.
- PubMed counts favor well-studied bacteria, and only 76 of the 1,275 species have their own MeSH heading.

## Still needed for the paper
- Author list and order
- Expert review of the expected-species lists
- A benchmark of the PubMed-based tiers, and a test on real samples
- Related work and full citations (Kraken 2, Bracken, Metalign, CAMI, PubMedBERT)
