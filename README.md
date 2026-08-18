# MetaGo-Select

MetaGo-Select is a self-hosted AI chat workspace with a Next.js frontend,
Django API, JWT authentication, conversation history, and streamed OpenAI
responses.

## Quick start with Docker

Requirements: Docker Desktop and an OpenAI API key.

```bash
git clone https://github.com/ALSER-Lab/MetaGo-Select.git
cd MetaGo-Select
cp Backend/.env.example Backend/.env
cp frontend/.env.example frontend/.env.local
```

Replace `replace_this` in `Backend/.env` with strong values for `SECRET_KEY`
and `OPENAI_API_KEY`. Then run:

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

Backend variables are documented in `Backend/.env.example`. The model defaults
to `gpt-4o-mini` and can be changed with `OPENAI_MODEL`.

Frontend variables are documented in `frontend/.env.example`.
`NEXT_PUBLIC_BACKEND_URL` is the URL used by the browser; `BACKEND_URL` is the
container-internal URL used by NextAuth.

Google OAuth is optional. Credentials login works without Google values.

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

## Genomic search experiment

The `experiment/evo2-fastq-fuzzy-classifier` branch includes a research-only
interface at `/research` for comparing metadata-guided candidate ranking
methods. It references the external Bio-Test outputs without copying them into
the repository. See [`docs/GENOMIC_SEARCH_EXPERIMENT.md`](docs/GENOMIC_SEARCH_EXPERIMENT.md).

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
