# MetaGo-Select MCP server

Lets a scientist talk to Claude about a sample and get a ranked list of reference genomes to search first with Kraken 2.
Claude decides what matters. This server stores the metadata, runs Claude's read-only queries, and applies the ranking to
every row. It never reads DNA, never runs Kraken, and never removes a genome from a ranking.

It runs on your own computer for now. It has no sign-in and opens no network port.

## Connect it

From the repository root, Claude Code reads `.mcp.json` and asks you to approve the `metago-select` server the first time.
For another Claude app, use the same command with the full path:

    uv run --directory /full/path/to/MetaGo-Select/mcp_server metago-mcp

Then talk normally: "Add this dataset: /path/to/file.csv" or paste a public https or Google Drive file link.

## Tools

| Tool | What it does |
| --- | --- |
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
