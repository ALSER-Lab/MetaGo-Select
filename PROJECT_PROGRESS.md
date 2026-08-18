# MetaGo-Select Improvement Plan and Handoff

Last updated: 2026-07-27

## Goal

Turn MetaGo-Select from an early prototype into a reliable, documented,
testable local chat application with a clean Docker-based first-run experience.

## Scope

- Make setup and restart instructions accurate and repeatable.
- Centralize frontend/backend URL and secret configuration.
- Ensure all Django migrations are complete and tracked.
- Improve OpenAI integration, configuration validation, and user-facing errors.
- Add streaming chat responses if the existing architecture can support it safely.
- Harden Docker configuration and separate development from production concerns.
- Improve frontend loading, empty, and failure states.
- Add meaningful backend and frontend tests.
- Verify builds, migrations, tests, and the complete application startup path.

## Current findings

- The repository has a Next.js frontend and Django backend.
- Docker Compose defines frontend and backend development containers.
- Chat currently calls OpenAI `gpt-4o-mini`.
- Some frontend URLs are hardcoded to `http://localhost:8000`.
- The OpenAI client is initialized when the service module is imported.
- The frontend dependencies are not installed locally (`next` was not found).
- `Backend/apps/users/migrations/` and `HowToStartUp.MD` were already untracked
  before this improvement pass; preserve and incorporate them carefully.
- Automated tests exist in the tree, but their coverage and current status still
  need to be audited.

## Progress

- [x] Located and identified the correct repository.
- [x] Performed an initial architecture and configuration review.
- [x] Created this persistent handoff file.
- [x] Complete detailed backend/frontend audit.
- [x] Fix configuration and first-run setup.
- [x] Finalize migrations.
- [x] Improve chat backend and error handling.
- [x] Add streaming support.
- [x] Improve frontend behavior and polish.
- [x] Expand tests.
- [x] Run full verification.

## Final verification

- Django system check: passed.
- Django migration check: passed; no model changes are missing migrations.
- Backend tests: 5 passed.
- Frontend ESLint: passed.
- Frontend TypeScript: passed.
- Frontend tests: 3 passed.
- Next.js 16.2.12 production build: passed.
- Development and production Compose files: valid.
- Docker images: built successfully.
- Live Docker startup: backend healthy on port 8000; frontend returned HTTP 200
  on port 3000.

## Remaining operator action

`Backend/.env` still contains the placeholder `OPENAI_API_KEY`. The application
and login UI run, and missing provider configuration now produces a clear error,
but a real AI reply cannot be tested or generated until the operator supplies a
valid key and recreates the backend container.

The current npm registry audit still reports high-severity advisories inherited
through the latest stable Next.js 16.2.12 (`postcss`/`sharp`). There is no patched
stable Next.js release offered by npm as of this check; do not use the suggested
forced downgrade to Next.js 9. Monitor and update Next.js when a patched stable
release is published. Remaining development-only audit findings require ESLint
10 and should be handled in a deliberate toolchain upgrade.

## Continuation instructions

Read this file first, then inspect `git status` before editing. Existing user
changes must not be discarded. Update the checklist and the notes below after
each meaningful batch of work so another model can continue without repeating
the audit.

## Work log

- 2026-07-27: Initial review started. Confirmed this is the Dockerized custom
  chat application the user intended and recorded the improvement scope.
- 2026-07-27: Centralized API configuration; removed the stale hardcoded chat
  client; added consistent API errors, UI loading/error states, and streamed
  newline-delimited chat responses.
- 2026-07-27: Made OpenAI setup lazy and validated, made the model configurable,
  and added clear provider/configuration errors.
- 2026-07-27: Added migration-on-start, health checks, a development image target,
  a Gunicorn production Compose configuration, environment-driven hosts/CORS,
  secure production settings, and offline-safe frontend fonts.
- 2026-07-27: Added backend/frontend tests, fixed the health route's pre-existing
  422 response, protected all application routes, added NextAuth types, and
  replaced generated setup documentation.
- 2026-07-27: Updated Next.js to 16.2.12, NextAuth to its patched 4.24.15 release,
  and UUID to 14.0.1. Completed local and live-Docker verification. Containers
  were left running for the user.
