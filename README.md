# MetaGo-Select

MetaGo-Select is a conversational genome-metadata filtering application. An
LLM turns follow-up requests into a constrained filter plan; a deterministic,
parameterized DuckDB query applies it to 2,072,992 assembly records. The UI
preserves filter state, shows ranked previews, and exports results as CSV.

## Quick start with Docker

Requirements: Docker Desktop, an OpenRouter API key, and the demo DuckDB file.

```bash
git clone https://github.com/ALSER-Lab/MetaGo-Select.git
cd MetaGo-Select
cp Backend/.env.example Backend/.env
cp frontend/.env.example frontend/.env.local
```

Replace `replace_this` in `Backend/.env` with strong values for `SECRET_KEY`
and `OPENROUTER_API_KEY`. Build the database from the source CSVs, then run:

```bash
cd Backend
uv sync --frozen
./scripts/download_ncbi_taxonomy.sh
uv run python scripts/build_demo_database.py \
  --scores /path/to/all_assemblies_reference_suitability_scores.csv \
  --enrichment /path/to/comprehensive_reference_genomes_with_human_host_evidence.csv \
  --taxonomy-dir data/taxonomy
```

```bash
cd Backend
docker compose up --build
```

Open <http://localhost:3000>. Database migrations run automatically whenever
the backend container starts.

On later restarts:

```bash
cd Backend
docker compose up
```

Stop foreground containers with `Ctrl+C`, or use `docker compose up -d` and
`docker compose down` for background operation.

## Local development

Backend:

```bash
cd Backend
uv sync --frozen
uv run python manage.py migrate
uv run python manage.py runserver
```

Frontend, in a second terminal:

```bash
cd frontend
npm ci
npm run dev
```

## Configuration

Backend variables are documented in `Backend/.env.example`. The metadata
planner defaults to `openai/gpt-4.1-mini` through OpenRouter and can be changed
with `OPENROUTER_MODEL`. A limited parser is retained as a labeled fallback if
the provider is unavailable.

Frontend variables are documented in `frontend/.env.example`.
`NEXT_PUBLIC_BACKEND_URL` is the URL used by the browser; `BACKEND_URL` is the
container-internal URL used by NextAuth.

Google OAuth is optional. Credentials login works without Google values.

## Example conversations

- `Show strict official complete reference genomes, top 50.`
- `Include reference-like candidates with score at least 80.`
- `Only organisms with human-host evidence and fever.`
- `Now narrow that to Escherichia and export the CSV.`
- `Use broad evidence and raise the limit to 500.`

The score is for priority ranking, not a probability. Human-host and symptom
evidence must not be interpreted as a clinical diagnosis or proof of causation.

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
