# Kongsberg Unfiltered

Browse and curate the most entertaining exchanges between reviewers and business owners in the
Kongsberg area: someone leaves a review, the owner replies, and sometimes the reply is gold.

The app has two modes:

- **Browse**: the public face. Shows only Interactions curated as Gems.
- **Curate**: a keyboard-driven triage queue for judging every scraped Interaction.

Domain language lives in [`GLOSSARY.md`](GLOSSARY.md); architectural decisions in
[`docs/adr/`](docs/adr/).

## Quick start

Requires [uv](https://docs.astral.sh/uv/) (it installs Python 3.14 for you).

```sh
uv sync
uv run kongsberg db upgrade          # create/upgrade data/kongsberg.db
uv run kongsberg serve --curate      # http://127.0.0.1:8000, curate mode at /kurater
```

## Gathering data

Scraping uses [Apify](https://apify.com) (see [ADR 0001](docs/adr/0001-scrape-reviews-via-apify.md)).
Put your token in `.env`:

```sh
cp .env.example .env   # then set KU_APIFY_TOKEN
```

```sh
uv run kongsberg areas                                  # list configured Areas
uv run kongsberg discover --area kongsberg --term restaurant --term kafé
uv run kongsberg reviews --area kongsberg               # incremental: only new reviews
uv run kongsberg reviews --area kongsberg --full        # full re-fetch, also detects Gone
```

Every scrape command prints a cost estimate and asks for confirmation before it spends money.
Areas and the search terms used to discover Businesses are configured in
[`src/kongsberg_unfiltered/areas.toml`](src/kongsberg_unfiltered/areas.toml).

## Curate mode keys

| Key | Action |
|-----|--------|
| `j` / `k` | next / previous Interaction |
| `g` | Gem |
| `m` | Maybe |
| `r` | Rejected |
| `u` | back to Unreviewed |
| `t` | focus the Tag field |

## Development

```sh
uv run pre-commit install --install-hooks -t pre-commit -t commit-msg
uv run pytest
uv run pyright
uv run ruff check . && uv run ruff format --check .
```

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the workflow.

## Data and privacy

The SQLite database (`data/kongsberg.db`) is committed to this repository. It contains review
text and Reviewer names as published on the source Platforms. See
[ADR 0002](docs/adr/0002-commit-sqlite-database-to-public-repo.md). To request removal of an
Interaction, open an issue.

## License

Code: [MIT](LICENSE).
