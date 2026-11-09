# MetaGo-Select

MetaGo-Select is a conversational genome-metadata filtering application. An
LLM turns follow-up requests into a constrained filter plan; a deterministic,
parameterized DuckDB query applies it to 2,072,992 assembly records. The UI
preserves filter state, shows ranked previews, and exports results as CSV.

The filtering workspace is dataset-agnostic. The pathogen catalog remains the
built-in example, while authenticated users can upload arbitrary CSV or Parquet
metadata from the **Datasets** page. Each upload is stored as its own isolated
DuckDB table.

## Using another dataset

1. Open **Datasets** and upload a CSV or Parquet file.
2. MetaGo inspects column types and representative values, then asks about any
   column whose meaning is not sufficiently clear.
3. Answer in natural language, either by clicking the column or in chat—for
   example, `The column xq means the laboratory's internal specimen quality code.`
4. The definition is saved in that dataset's reusable schema profile.
5. Choose **Chat with dataset** and describe filters or priority ordering in
   ordinary language.

The LLM produces a constrained plan containing only known column names and
supported operators. DuckDB applies the validated plan; the LLM never executes
arbitrary SQL. Uploaded cell values are treated as untrusted data rather than
instructions.

Generic dataset conversations provide separate downloads for the preview and
all matching rows. Full exports are streamed in chunks rather than accumulated
in application memory. A provenance JSON download records the source SHA-256,
saved column semantics, exact filter plan, match count, and generation time.

## Optional genomic enrichment

Uploaded datasets can map more than one identifier column. MetaGo recognizes
NCBI assembly accessions, species TaxIDs, BioSample accessions, BioProject
accessions, and SRA run accessions. Installed packs are enabled only when they
support at least one confirmed identifier. Open a dataset, choose **Enrich
dataset**, confirm the suggested primary and fallback identifiers, and select
any combination of these packs:

- organism identity;
- taxonomic lineage;
- assembly and reference quality;
- pathogen clinical evidence; and
- evidence provenance.

Before any columns are added, **Preview matches** reports exact matched and
unmatched row counts, coverage for each identifier, identifier disagreements,
example unmatched identifiers, and the number of fields that will be created.
Identifiers are tried in the displayed priority order, so an exact assembly
accession can be primary and species TaxID can fill otherwise-unmatched rows.
The raw column/type selectors stay under **Change mappings**. A
completed enrichment can be refreshed from a new preview or removed entirely,
without touching the originally uploaded fields.

The progress bar advances as each selected pack is actually committed. Source
columns are never overwritten: additions use the `enrich_` prefix and are
registered in the saved column profile. Exact assembly-accession and TaxID
joins are deterministic; symptom and disease fields retain their evidence
scope and must not be treated as diagnoses. Completed jobs, matched-row counts,
added fields, row-level match method, source SHA-256, source identifiers, and selected packs are included in the
dataset provenance manifest.

Enrichment runs in a server-side Celery worker backed by Redis, so it continues
if the browser closes. The interface polls durable job state and can cancel a
queued job or stop a running job after its current pack. Transient NCBI
responses (`429` and common `5xx` statuses) use bounded exponential backoff.
Assembly, BioSample-to-assembly, BioProject-to-assembly, and
SRA-to-assembly resolutions are cached for the configured retention period.

Uploaded-dataset chats show active conditions and priority sorting as removable
chips. Removing a chip immediately reruns the deterministic query, making the
LLM-generated plan visible and editable without another prompt.

The built-in pack provider is deliberately local so the Docker demo remains
usable without third-party API availability. MetaGo is a metadata selection
application: it may consume documented annotations from external providers,
but downloading or analyzing genome/protein sequences belongs to the separate
downstream pipeline.

### Independent enrichment providers

The enrichment catalog now distinguishes providers instead of presenting every
pack as though it were an independent source:

- **MetaGo local catalog** supplies the five reproducible local packs above.
- **NCBI Datasets v2 (live)** retrieves current Assembly and BioSample records
  directly from NCBI in documented batches of at most 100 accessions. It adds
  `ncbi_*` fields for organism identity, assembly status and statistics,
  BioProject/BioSample accessions, host and collection context, sequencing and
  assembly methods, CheckM/BUSCO values, and annotation/gene counts.

Live NCBI results are cached for seven days by default and include retrieval
time and source URL. Configure `NCBI_API_KEY` optionally and adjust
`NCBI_CACHE_DAYS` or `NCBI_ENRICHMENT_MAX_IDENTIFIERS` in `Backend/.env`.
The default job limit is 10,000 unique accessions to prevent an accidental
unbounded external request. NCBI availability and its submitted BioSample
metadata quality remain external constraints.

The current local packs accept assembly accessions and species TaxIDs. The live
NCBI pack accepts assembly, BioSample, BioProject, and SRA run accessions. For
one-to-many relationships it preserves the uploaded row, records the complete
ranked accession list and match count, and selects one scalar metadata record
deterministically: reference category, then RefSeq, current status, and assembly
completeness. This policy is written into `ncbi_resolution_policy` rather than
silently discarding alternate assemblies.

For a quick demonstration, upload
[`examples/demo_genome_metadata.csv`](examples/demo_genome_metadata.csv). The
app should detect `assembly_accession` automatically. Select all five packs and
start enrichment; five rows should match the local catalog and the deliberately
invalid `GCA_999999999.9` row should remain unmatched, demonstrating that the
application does not fabricate annotations for unknown identifiers.

## Measuring candidate recall

Claims such as “Broad has high recall” must be measured with known-positive
cases. Copy `Backend/scripts/recall_cases.example.json`, replace the placeholder
with independently confirmed cases, and run:

```bash
cd Backend
uv run python scripts/evaluate_recall.py /path/to/validated_cases.json \
  --cutoffs 100,1000,10000
```

The report calculates Recall@N and preserves per-case match counts and query
times. MetaGo does not display an accuracy percentage until supporting cases
have actually been evaluated.

## Quick start with Docker

Requirements: Docker Desktop, an OpenRouter API key, and the demo DuckDB file.

```bash
git clone https://github.com/ALSER-Lab/MetaGo-Select.git
cd MetaGo-Select
cp Backend/.env.example Backend/.env
cp frontend/.env.example frontend/.env.local
```

Replace `replace_this` in `Backend/.env` with strong values for `SECRET_KEY`
and `OPENROUTER_API_KEY`. Build the database from the source CSVs (skip this
step if `Backend/data/metago_demo.duckdb` was provided):

```bash
cd Backend
uv sync --frozen
./scripts/download_ncbi_taxonomy.sh
uv run python scripts/build_demo_database.py \
  --scores /path/to/all_assemblies_reference_suitability_scores.csv \
  --enrichment /path/to/comprehensive_reference_genomes_with_human_host_evidence.csv \
  --taxonomy-dir data/taxonomy
docker compose up --build
```

Open <http://localhost:3000>. Database migrations run automatically whenever
the backend container starts. Docker uses PostgreSQL for concurrent application
state, Redis/Celery for durable background jobs, a shared locked DuckDB volume
for uploaded tables, Gunicorn for Django, and the standalone production Next.js
server. Both application images run as non-root users. Log in with `demo@metago.local` and
`MetaGoDemo-2026`, or register a separate local account.

On later restarts:

```bash
cd Backend
docker compose up
```

Stop foreground containers with `Ctrl+C`, or use `docker compose up -d` and
`docker compose down` for background operation.

Named volumes preserve PostgreSQL, Redis, and uploaded DuckDB data across
ordinary `docker compose down`/`up` cycles. `docker compose down -v` deletes
those volumes and therefore deletes application data. The former local
`Backend/db.sqlite3` file is not deleted automatically and remains available as
a rollback artifact when upgrading an older checkout.

Back up both stores while the worker and backend are stopped:

```bash
cd Backend
docker compose stop backend worker
docker compose exec -T postgres pg_dump -U metago metago > metago-postgres.sql
docker compose cp backend:/app/runtime/user_datasets.duckdb ./metago-user-datasets.duckdb
docker compose start backend worker
```

The included compose file intentionally serves plain HTTP on localhost. For a
public deployment, terminate TLS at a reverse proxy, configure the real allowed
host, CORS origin, `NEXTAUTH_URL`, and backend URL, and leave HTTPS redirection
and HSTS enabled as documented in `Backend/.env.example`.

## Local development

From the repository root, prepare and start the backend:

```bash
cd Backend
uv sync --frozen
uv run python manage.py migrate
DEMO_USER_EMAIL=demo@metago.local \
DEMO_USER_PASSWORD=MetaGoDemo-2026 \
uv run python manage.py create_demo_user
uv run python manage.py runserver
```

In a second terminal, start the frontend. For a non-Docker launch, change
`BACKEND_URL` in `frontend/.env.local` to `http://127.0.0.1:8000` first:

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:3000> and use the demo login above. A good smoke test is:

1. `Use balanced evidence. Find human-associated cough candidates, top 100.`
2. Move the coverage slider to **Broad**.
3. Click **Download CSV** and confirm the latest filters appear in the export.

## Configuration

Backend variables are documented in `Backend/.env.example`. The metadata
planner defaults to `google/gemini-2.5-flash` through OpenRouter and can be changed
with `OPENROUTER_MODEL`. A limited parser is retained as a labeled fallback if
the provider is unavailable.

The **Recent enrichment jobs** panel shows queued, running, completed, failed,
and canceled work. Failed or canceled jobs can be retried without repeating
packs already committed. `/api/v1/health/` checks process liveness;
`/api/v1/health/ready` verifies PostgreSQL and Redis readiness.

Frontend variables are documented in `frontend/.env.example`.
`NEXT_PUBLIC_BACKEND_URL` is the URL used by the browser; `BACKEND_URL` is the
container-internal URL used by NextAuth.

Google OAuth is optional. Credentials login works without Google values.

### Optional remote metadata snapshots

Two additional metadata-only enrichment packs can be synchronized into the
same Docker runtime volume. GTDB supplies a versioned bacterial/archaeal
taxonomy release; NCBI Pathogen Detection supplies outbreak, AMR, AST, stress,
and virulence fields for explicitly selected pathogen groups. Nothing here
downloads or analyzes genome sequence data.

```bash
cd Backend
docker compose run --rm backend uv run python manage.py sync_remote_enrichment \
  --pathogen-group Legionella_pneumophila
```

Repeat `--pathogen-group GROUP_NAME` for each NCBI Pathogen Detection group you
intend to support, or use `--skip-gtdb` when only updating pathogen groups.
The dataset page labels these as versioned snapshots, disables packs that have
not been synchronized, and preserves release/source URL, retrieval time, and a
snapshot checksum in the enrichment audit trail. Assembly, BioSample,
BioProject, and SRA columns are auto-detected and may be combined in priority
order. Ambiguous relationships use a deterministic assembly and report the
number of matches; **unique only** rejects them instead.

## Example conversations

- `Show strict official complete reference genomes, top 50.`
- `Include reference-like candidates with score at least 80.`
- `Only organisms with human-host evidence and fever.`
- `Now narrow that to Escherichia and export the CSV.`
- `Use broad evidence and raise the limit to 500.`

The score is for priority ranking, not a probability. Human-host and symptom
evidence must not be interpreted as a clinical diagnosis or proof of causation.
The planner validates clues against the available metadata domains before
querying. Agricultural outcomes, environmental observations, and suspected
exposures are never silently stored as human symptoms; mixed-domain requests
pause for clarification instead.

Evidence modes are recall controls rather than statistical confidence
intervals. Strict keeps direct assembly annotations. Balanced adds close
symptom concepts and labeled species-level candidates. Broad also adds related
disease concepts and lower-priority genus candidates derived from the NCBI
taxonomy hierarchy. Family and order are exported for auditing but are not used
for automatic expansion because they are too broad for the default workflow.
The header slider changes the mode conversationally and reruns the query.
Every exported row includes `query_relevance_score`,
`query_match_basis`, `evidence_scope`, and the source evidence assemblies so a
downstream workflow can audit why the candidate was retained.

## Verification

```bash
cd Backend
uv run python manage.py check
DJANGO_SETTINGS_MODULE=config.django.test uv run python manage.py test

cd ../frontend
npm run lint
npm test
npm run build
```

Performance results are documented in [`BENCHMARKS.md`](BENCHMARKS.md).

## Production

`Backend/docker-compose.production.yml` uses Gunicorn, production Django
settings, built Next.js assets, health checks, and restart policies. Configure
real hostnames, HTTPS at a reverse proxy, a strong Django secret, and production
OAuth callback URLs before exposing the service publicly.

SQLite is appropriate for local/single-user use. A managed PostgreSQL database
and persistent volume strategy are recommended for a multi-user deployment.

## Project handoff

Ongoing goals, completed work, and continuation notes live in
[`PROJECT_PROGRESS.md`](PROJECT_PROGRESS.md).
