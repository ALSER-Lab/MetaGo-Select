# MetaGo-Select MCP server

Lets a user describe a sample to Claude and get the bacteria, and their reference genomes, to search first with\nKraken 2 + Bracken or Metalign.
Claude decides what matters. This server stores the metadata, runs Claude's read-only queries, and applies the ranking to
every row. It never reads DNA, never runs Kraken, and never removes a genome from a ranking.

It runs on your own computer for now. It has no sign-in and opens no network port.

## Connect it

From the repository root, Claude Code reads `.mcp.json` and asks you to approve the `metago-select` server the first time.
For another Claude app, use the same command with the full path:

    uv run --directory /full/path/to/MetaGo-Select/mcp_server metago-mcp

Then talk normally: "Add this dataset: /path/to/file.csv" or paste a public https or Google Drive file link.

## Sample search (main use)

Diagram: [docs/metago_pipeline.drawio](docs/metago_pipeline.drawio) (open in diagrams.net or the VS Code draw.io
extension). Page 1: each step with an example and how errors are handled. Page 2: the export files and how Kraken 2 +
Bracken and Metalign use them. A step-by-step example with real outputs: [docs/walkthrough.md](docs/walkthrough.md).

A user describes a sample in their own words. Claude fills the search fields, adds medical terms for plain words, and
calls `rank_sample`. The server then:

1. Matches the words to one of 46 clinical syndromes (`knowledge/syndromes.json`): exact synonyms first, then meaning,
   using the fixed embedding model `NeuML/pubmedbert-base-embeddings` with a 0.6 cutoff. Words too general on their own
   ("fever", "tired") are not matched; the user is asked for more. Viral, fungal and parasitic syndromes are recognised
   and reported as out of scope.
2. Looks up which bacteria PubMed papers tag together with that syndrome (`knowledge/pubmed_cooccurrence.csv`, MeSH
   co-occurrence counts, built by `scripts/build_pubmed_table.py`).
3. Places species in tiers. Evidence, strongest first: named by the user; PubMed papers for the species; papers for its
   genus when the species has no MeSH heading (tier 3 at most); the catalog's own sample records when no syndrome
   matched; the chat model's own suggestion (marked unverified, tier 2 at most). Easily confused species
   (`knowledge/look_alikes.json`) share a tier. With host "human", species never recorded in humans stay in the last tier.
4. Picks the best genomes per species from the catalog (3 / 2 / 1 for tiers 1 / 2 / 3): complete and official first.
5. Returns follow-ups: missing mandatory fields, unmatched words, likely causes with no genomes in the catalog, viruses.

Nothing is removed. Anything not in tiers 1-3 is the last tier: the downstream tool's full database.

Mandatory fields are set by a person in `knowledge/catalog_fields.json` (now: host, symptoms). If they are missing the
search still runs with defaults and says what is missing. `describe_catalog` shows every column's meaning and example rows.

PubMed tiers, where top = most papers any catalog species has with the syndrome and share = papers with the syndrome / all
papers on the species: tier 1 if n >= top/4, or share >= 10% with n >= 20; tier 2 if n >= 3% of top, or share >= 2% with n >= 5;
tier 3 if n >= 5. Genus papers count only when they name no catalog species.

### Files for Kraken 2 + Bracken and Metalign

`export_candidates` writes a folder with:

| File | Contents |
| --- | --- |
| `candidates.tsv` | tier, ncbi_taxid, species, genus_taxid, genus, evidence, reason, pubmed_papers, ... A last row `rest` means everything else |
| `genomes.tsv` | tier, ncbi_taxid, species, accession (GCA), assembly_level, official_reference, reference_score |
| `context.json` | The request, defaults applied, matched syndromes, follow-ups, and versions of the catalog and PubMed table |

Match on `ncbi_taxid`. The catalog lists GenBank (GCA) accessions; standard Kraken and Bracken libraries are built from
RefSeq (GCF), so an accession may differ while the species is the same. Ways to use it:

- Kraken 2 + Bracken: build a small database from tier 1-2 genomes (or that species' genomes in your library), classify
  first, then send unclassified reads to the full database. Or run once on the full database and read tier species first.
- Metalign: restrict its database to the tier tax IDs for the first pass, then run the full database.

### Rebuilding the PubMed table

    uv run python scripts/build_pubmed_table.py --catalog ../Backend/data/metago_demo.duckdb \
        --taxonomy ../Backend/data/taxonomy/names.dmp

Counts only; no paper text is read. Without `NCBI_API_KEY` it takes a few hours; results are cached in
`knowledge/build_cache/`, so a stopped run resumes. Pairs under 5 papers are skipped, since they never reach a tier.

## Tools for a scientist's own tables

| Tool | What it does |
| --- | --- |
| `describe_catalog` | The catalog's columns, search fields and example rows |
| `match_symptoms` | Preview which syndromes some phrases match |
| `rank_sample` | Tiers of species and their best genomes for one sample, with follow-ups |
| `export_candidates` | Writes candidates.tsv, genomes.tsv and context.json |
| `add_dataset` | Copies in a CSV, TSV or Parquet file from a path or https link |
| `overview` | Datasets, columns, unclear columns, and every species with its counts, in one call |
| `profile_dataset` | More detail on one dataset's columns and possible joins |
| `define_column` | Saves what a column means |
| `run_query` | One read-only SELECT, limited in time and size |
| `rank` | Orders every genome: tiers of species, then the best genomes in each |
| `adjust_rank` | Changes part of a saved ranking without rewriting it |
| `explain_rank` | Shows why a genome is where it is |
| `export_tiers` | Writes the tier files, the ranking, the recipe and a Kraken script |

## Rules the server enforces

- Original data cannot be changed. SQL runs in a locked, read-only DuckDB connection with no file or network access.
- A column flagged unclear cannot affect a ranking until the user's explanation is saved. (Claude is told never to save its
  own guess as the user's answer; the server cannot verify that.)
- Links must be https and public. Private network addresses are refused, including after redirects.
- Local files must be CSV, TSV or Parquet in an allowed, non-hidden folder.
- The same recipe on the same data gives the same list and the same ranking ID.

## Settings

| Variable | Default | Meaning |
| --- | --- | --- |
| `METAGO_HOME` | `~/.metago-mcp` | Where datasets, rankings and exports are kept. Delete it to remove everything |
| `METAGO_ALLOWED_DIRS` | your home folder | Folders files may be added from, separated by `:` |
| `METAGO_MAX_BYTES` | 2 GB | Largest dataset file |
| `METAGO_MEMORY_LIMIT` | 2GB | DuckDB memory limit |
| `METAGO_CATALOG` | `../Backend/data/metago_demo.duckdb` | The genome catalog for `rank_sample` |
| `METAGO_KNOWLEDGE` | `knowledge/` | Syndromes, PubMed table, look-alikes, field config |
| `METAGO_EMBED_MODEL` | `NeuML/pubmedbert-base-embeddings` | Matches words to syndromes; downloaded once (~400 MB) |
| `METAGO_MATCH_CUTOFF` | 0.6 | Lowest similarity accepted as a syndrome match |

## Tests

    uv run pytest

The Kraken script is tested with stand-ins for `kraken2`, `kraken2-build` and `datasets`. It has not been run with the real tools.

## Does Claude rank better?

`eval/compare.py` scores the app's current query, a simple formula, and Claude using this server. Results are in
`eval/compare_results.json`; Claude's full answers are in `eval/claude_answers/`. Run 2026-11-25, Claude Opus 5.5, one run per
question, catalog split by assembly level into four datasets.

Expected species found in the first N genomes:

| Method | 8 original symptoms, N=10 | N=100 | 4 new questions, N=10 | N=100 |
| --- | --- | --- | --- | --- |
| Current app (balanced, complete genomes) | 21/45 | 34/45 | 3/23 | 6/23 |
| Simple formula | 31/45 | 40/45 | 10/23 | 15/23 |
| Claude with this server | 43/45 | 45/45 | 21/23 | 23/23 |

Read these with care:

- Both answer keys were written by Claude from textbook knowledge, so Claude is partly being graded against itself. An
  independent key from a clinical microbiologist is needed before claiming accuracy.
- The new questions describe samples in ways the current app has no field for; it was given only a symptom or disease word.
- Textbook causes are the easy case. Nothing here tests unusual pathogens, and no DNA was searched.
- 13 expected species entries are missing from the catalog entirely and were not scored. No ranking can find those.
- One run per question, so run-to-run variation is unknown.

### After adding `overview`, compact results and `adjust_rank`

Same 12 questions and model, one new run each (`eval/compare_results_after_overview.json`):

| | Before | After |
| --- | --- | --- |
| Median time | 95 s | 103 s |
| Median turns | 17 | 14.5 |
| Median cost (list price) | $0.87 | $0.63 |
| Total cost, 12 questions | $10.68 | $7.63 |
| Median output tokens | 9,899 | 11,691 |
| Expected species in top 10 / top 100 | 64/68 / 68/68 | 62/68 / 68/68 |

It got cheaper but not faster: time follows how much Claude writes and thinks, which did not fall. The top-10 difference
is two species and may be chance. These runs never used follow-ups, so they say little about `adjust_rank`.
