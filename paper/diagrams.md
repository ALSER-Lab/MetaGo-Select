# MetaGo-Select diagrams (draft)

The detailed version of the sample search, with an example and error handling for each step, is in
[`mcp_server/docs/metago_pipeline.drawio`](../mcp_server/docs/metago_pipeline.drawio).
Download it and open it at https://app.diagrams.net.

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
