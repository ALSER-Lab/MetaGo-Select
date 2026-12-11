# MetaGo-Select diagrams (draft)

The detailed version of the sample search, with an example and error handling for each step, is in
[`mcp_server/docs/metago_pipeline.drawio`](../mcp_server/docs/metago_pipeline.drawio).
Download it and open it at https://app.diagrams.net.

## Background

**The problem.** Metagenomic sequencing reads the DNA of all the organisms in a sample at once. To find out which species are present, a classifier such as Kraken 2 compares each read (a short piece of DNA) against a library of reference genomes. Public databases now hold millions of bacterial genomes. Searching all of them is expensive, and closely related genomes can cause reads to be assigned to the wrong species.

**The idea.** People often know something about a sample before it is sequenced, such as the host and the symptoms. MetaGo-Select uses that description to choose which genomes to search first. It does not classify reads itself: it prepares a smaller or ranked library for tools that do. It works with metadata (information about each genome), not with DNA sequences.

**Terms used below**

| Term | Meaning |
| --- | --- |
| Assembly | One genome record in NCBI, put together from sequencing reads. A species can have thousands. |
| Catalog | Our DuckDB database of metadata for 2,072,992 assemblies from 1,275 species. |
| LLM | Large language model. Here it turns plain language into search fields. |
| MeSH | The subject headings the US National Library of Medicine uses to tag PubMed papers. |
| Syndrome | A clinical condition that groups symptoms, such as pharyngitis for a sore throat. |
| Tier | A search-order group. Tier 1 is searched first, and "rest" is searched last. |

## 1. Methodology

```mermaid
flowchart TB
    A["Public NCBI assembly metadata<br/>2,072,992 assemblies, 1,275 species"] --> B["Score genomes and label symptoms<br/>(fixed rules)"]
    B --> C[("DuckDB genome catalog")]
    C --> D["Web application<br/>plain-language filters"]
    C --> E["Sample search<br/>symptoms to ranked species"]
    P["PubMed co-occurrence counts<br/>syndrome and bacterium"] --> E
    D --> F["Filtered genome library"]
    E --> G["Species tiers 1, 2, 3 and rest<br/>with best genomes"]
    F --> H["First pass: search the selected library<br/>(Kraken 2)"]
    G -.->|"not benchmarked yet"| H
    H -->|"unclassified reads"| I["Second pass: search the full library"]
    H --> J["Species report"]
    I --> J
```

**Background.** A smaller library can be faster to search and can give fewer false species, but it can also miss a species that was left out. The method therefore uses the selected library as a first pass, not as a replacement for the full one.

**Explanation.** The catalog is built from public NCBI assembly metadata, and no genome sequences are stored. Each assembly gets a suitability score and symptom labels from fixed rules. There are two ways to search it. The web application turns a plain-language request into filters and returns a filtered genome library. The sample search matches symptoms to clinical syndromes and uses PubMed paper counts to place species in tiers. The selected library is searched first with Kraken 2, and only the reads it could not classify are searched against the full library. The dotted line marks a step we have not benchmarked yet: the Kraken 2 results so far use libraries from the web application only.

## 2. Data flow

```mermaid
flowchart LR
    subgraph Sources
        S1["4 Pathogen CSVs"]
        S2["NCBI RefSeq<br/>assembly summary"]
        S3["NCBI Taxonomy"]
        S4["Wikidata and<br/>Disease Ontology"]
        S5["PubMed (MeSH)"]
    end
    S1 --> P1["prepare_database_inputs.py"]
    S2 --> P1
    P1 --> P2["build_demo_database.py"]
    S3 --> P2
    S4 --> P3["fetch_symptom_knowledge.py"]
    P3 --> P2
    P2 --> DB[("metago_demo.duckdb")]
    S5 --> P4["build_pubmed_table.py"]
    P4 --> T[("pubmed_cooccurrence.csv")]
    DB --> W["Web application"]
    DB --> M["Sample search server"]
    T --> M
    W --> O1["CSV export"]
    M --> O2["candidates.tsv<br/>genomes.tsv<br/>context.json"]
```

**Background.** No single public source has everything the search needs. NCBI describes the genomes, but many records do not name a symptom or disease. Wikidata, the Human Disease Ontology and PubMed supply links between bacteria and illness.

**Explanation.** This shows which script reads which source and what it produces. `prepare_database_inputs.py` combines the four Pathogen CSVs with the RefSeq assembly summary, which marks NCBI reference genomes. `build_demo_database.py` adds the NCBI taxonomy and the symptom links from Wikidata and the Human Disease Ontology, then writes the DuckDB catalog. Separately, `build_pubmed_table.py` counts the PubMed papers tagged with both a syndrome and a bacterium (MeSH terms). The web application reads only the catalog, while the sample search reads both the catalog and the PubMed table. Their outputs are a CSV export, and three files for tools such as Kraken 2, Bracken and Metalign.

## 3. Sequence: web application

```mermaid
sequenceDiagram
    actor U as User
    participant A as Web app and API
    participant L as LLM planner
    participant D as DuckDB catalog
    U->>A: Plain-language request
    A->>A: Scope check (animal, crop, environment)
    alt Out of scope or mixed
        A-->>U: Clarifying question
    else In scope
        A->>L: Request and current filters
        L-->>A: Structured filter plan
        A->>A: Validate fields and operators
        A->>D: Parameterized query
        D-->>A: Ranked genomes
        A-->>U: Preview, active filters, CSV export
    end
```

**Background.** Genome metadata is normally searched with exact field names and values, which is hard for people who do not know the database. An LLM can translate plain language, but it can also make mistakes, so its output has to be checked before it reaches the database.

**Explanation.** Read this from top to bottom. The application first checks that the request is in scope. If it is about animals, crops or the environment, or mixes these with human symptoms, the user gets a clarifying question. Otherwise the LLM turns the request into a structured filter plan. The LLM never writes or runs SQL: the application checks the plan against known fields and allowed operators, then runs a parameterized query. The user sees the ranked genomes, can edit the filters, and can export the result as CSV.

## 4. Sequence: sample search

```mermaid
sequenceDiagram
    actor U as User
    participant C as Chat model
    participant S as MetaGo-Select server
    participant P as PubMed table
    participant D as DuckDB catalog
    U->>C: Describes the sample
    C->>S: rank_sample (host, symptoms, ...)
    S->>S: Match symptoms to syndromes
    S->>P: Papers per bacterium for each syndrome
    P-->>S: Co-occurrence counts
    S->>S: Place species in tiers
    S->>D: Best genomes for each species
    D-->>S: Accessions and quality
    S-->>C: Tiers, reasons, follow-up questions
    C-->>U: Explains the result
    U->>C: Asks to export
    C->>S: export_candidates
    S-->>C: Paths to candidates.tsv, genomes.tsv, context.json
    C-->>U: Where the files are
```

**Background.** A patient description usually gives symptoms, not bacteria, and genome records rarely name symptoms. This search uses published papers as the link: if many papers are tagged with both a syndrome and a bacterium, that bacterium is searched earlier. Paper counts show how often the two are studied together, not that the bacterium is the cause.

**Explanation.** The chat model only fills in the search form and explains the result. The server does the ranking with fixed rules, so the same form on the same data gives the same result. It matches symptoms to syndromes, looks up how many PubMed papers link each bacterium to them, and places species in tiers. It then picks the best genomes per species for the top tiers. No species is removed: those with little or no evidence are searched last. The exported files list NCBI taxonomy IDs and accessions for later tools. This search has not been benchmarked yet.
