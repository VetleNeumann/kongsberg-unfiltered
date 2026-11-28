# Contributing

## Workflow

- **Trunk-based.** `main` is always releasable. Work on short-lived branches (hours to a couple of
  days), open a pull request, and squash-merge once CI is green. `main` is branch-protected and
  requires the CI check.
- **Small batches.** One concern per pull request.
- **Conventional Commits.** `feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `chore:`, `ci:`.
  Enforced by a `commit-msg` hook.
- **Tests first** at the agreed seams (see below). Every change ships with its tests.

## Setup

```sh
uv sync
uv run pre-commit install --install-hooks -t pre-commit -t commit-msg
```

## Checks (same as CI)

```sh
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest
```

## Test seams

Tests exercise public interfaces only:

1. **Source parsing**: raw provider payloads (saved fixtures) → normalised Listing/Review records.
2. **Ingest**: a fake `ReviewSource` drives ingest; results are observed through the browse and
   curation interfaces, never by querying tables directly.
3. **Curation**: queue, Verdicts and Tags through the curation service.
4. **Browse**: what visitors can see, through the browse service.
5. **HTTP**: pages and curate actions through FastAPI's `TestClient`.

No test calls a real provider.

## Schema changes

Change the models in `models.py`, then:

```sh
uv run alembic revision --autogenerate -m "describe change"
uv run kongsberg db upgrade
```

## Domain language

Use the terms in `GLOSSARY.md` in code, tests and UI copy. Update the glossary when a term changes.
Record hard-to-reverse, surprising, trade-off decisions as ADRs in `docs/adr/`.
