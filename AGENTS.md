# MetaGo-Select AI handoff

## Current branch and objective

Work in this checkout is on:

```text
experiment/evo2-fastq-fuzzy-classifier
```

Do not merge or copy these experimental changes to `main` unless the user
explicitly requests it. The experiment is a conversational genomic-search
planner: users describe a sample in natural language, optionally upload a
FASTQ, and compare methods that rank likely reference-assembly records to
investigate first.

This is research software. It must not present rankings as diagnoses or claim
that detected/associated organisms caused disease.

## Important user-owned state

- `HowToStartUp.MD` was already untracked before this experiment. Preserve it.
- The external dataset is under `~/Downloads/Bio-Test` and is not part of this
  repository.
- Do not copy `Bio-Test/.venv`, its 1.1 GB source-data folder, local `.env`
  files, databases, API keys, or genomic uploads into git.

## Current implementation

The authenticated research UI is at `/research`.

Frontend:

- `frontend/app/research/page.tsx`
- `frontend/components/genomics/GenomicResearchChat.tsx`
- `frontend/lib/api/genomicSearch.ts`
- `frontend/proxy.ts` protects `/research` and redirects missing sessions to
  `/login`.

Backend:

- `Backend/apps/api/routers/genomic_search.py`
- Router is registered under `/api/v1/genomic-search`.
- Configuration is in `Backend/config/django/base.py`.

The current rankers are:

- `token_overlap`: fast unweighted baseline.
- `weighted_fields`: emphasizes symptoms and disease fields.
- `fuzzy_text`: approximate text matching; slower than the other baselines.

Users can compare 100, 1,000, or all rows and choose direct-only,
comprehensive/inferred, or assembly-summary evidence.

## Natural-language interpretation

The optional interpreter uses local Ollama with `llama3.2:3b`. It requests a
strict JSON schema and extracts only explicitly stated:

- host
- specimen type
- symptoms
- collection context
- suspected categories
- key terms
- uncertainties

It must not diagnose, invent missing facts, or directly determine the final
ranking. Deterministic rankers consume the extracted terms. If Ollama is down,
the backend falls back to raw user text and reports the fallback.

Relevant variables:

```text
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=llama3.2:3b
```

No LLM fine-tuning is currently used or needed.

## External Bio-Test data

Configure:

```bash
export BIO_TEST_DATASET_DIR="$HOME/Downloads/Bio-Test/outputs"
```

Only about 6.4 MB of output CSVs is needed. The main tables contain 245
reference assemblies and up to 7,291 normalized disease/symptom association
rows. The comprehensive table includes explicitly labeled low-confidence
organism-group inference; direct evidence should remain the default.

Read `docs/GENOMIC_SEARCH_EXPERIMENT.md` for provenance, method descriptions,
baseline timings, and interpretation limitations.
Read `docs/BIO_TEST_FINDINGS.md` for dataset structure, evidence distinctions,
retrieval lessons, and evaluation requirements learned from the external
project.

## FASTQ boundary

Uploaded FASTQ files are currently read in memory, checked for basic structure,
counted, summarized for mean read length, and discarded. They are not used for
candidate ranking yet. The default upload limit is 50 MB via
`BIO_TEST_MAX_UPLOAD_MB`.

Synthetic fixtures:

- `docs/fixtures/synthetic_respiratory_test.fastq`
- `frontend/public/synthetic_respiratory_test.fastq`

These contain arbitrary synthetic bases and do not represent an organism.

Sequence-aware adapters such as sourmash, Kraken 2, minimap2, and Evo 2 are not
implemented. Do not present them as active. The intended future order is fast
sketch/taxonomy methods first, conventional verification second, and optional
Evo 2 investigation only for unresolved sequences. Evo 2 is a DNA model, not a
natural-language metadata parser or ready-made taxonomy classifier.

## Verification

Run before handing off changes:

```bash
cd Backend
DJANGO_SETTINGS_MODULE=config.django.test uv run python manage.py test

cd ../frontend
npm run lint
npm test
npm run build

cd ..
git diff --check
```

At the last full verification, backend tests, frontend tests, lint, TypeScript,
and the production build passed.

## Active Vast.ai demo

A temporary public demo is running for user testing:

```text
Instance ID: 48040819
Public URL: http://185.201.68.112:42375/login
Backend URL: http://185.201.68.112:42331
Approximate rate: $0.0534/hour (~$1.28/day)
Started: 2026-08-18
Demo login: demo@metago.local / MetaGoDemo-2026!
```

Keep this instance running until the user asks for shutdown. At shutdown, run
`vastai destroy instance 48040819 -y` and verify that it no longer appears in
`vastai show instances --raw`. The demo contains no OpenAI key or private
dataset; Ollama and `llama3.2:3b` run inside the instance.

A prior temporary demo was used for the final benchmark:

```text
Former instance ID: 48034657
Approximate rate: $0.0467/hour (~$1.12/day)
```

The instance was destroyed on 2026-08-18 at the user's request. A subsequent
`vastai show instances --raw` returned zero instances. The former public URL is
no longer expected to work and must not be presented as active. The demo
contained no OpenAI key or private dataset; Ollama and `llama3.2:3b` ran inside
the instance.

The active demo uses plain HTTP, not TLS. Never encourage uploading real human,
patient, confidential, or otherwise sensitive genomic data. Only synthetic or
non-sensitive test inputs are appropriate.

## Cost and infrastructure rules

- The user's Vast.ai budget is approximately $10.
- Prefer local CPU benchmarks for the current small metadata tables.
- Provision remote compute only when it materially helps sequence-scale work.
- Before provisioning, record the offer, hourly rate, disk allocation, and
  intended stopping condition.
- Never leave an unneeded instance running. Destroy test instances after work.
- Never print or commit Vast, OpenAI, SSH private, or other API credentials.

## Product interpretation

The product's central research question is:

> Can sample metadata plus sequence evidence produce a useful search order that
> finds the relevant repository record, assembly, or genomic target faster than
> an unrestricted search?

The LLM is an interface and structured-extraction component. Scientific tools
and auditable ranking methods must produce the evidence. Accuracy evaluation
requires labeled expected targets; plausible-looking results and latency alone
are not evidence of correctness.
