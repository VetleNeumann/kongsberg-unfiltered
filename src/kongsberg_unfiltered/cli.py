"""Command-line entry point: `uv run kongsberg --help`."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, NoReturn

import typer
from sqlalchemy.orm import Session

from kongsberg_unfiltered import db
from kongsberg_unfiltered.areas import Area, load_area_config
from kongsberg_unfiltered.config import Settings
from kongsberg_unfiltered.ingest import Ingest
from kongsberg_unfiltered.sources.base import ReviewSource, SourceError

app = typer.Typer(no_args_is_help=True, help="Kongsberg Unfiltered: gather, curate, browse.")
db_app = typer.Typer(no_args_is_help=True, help="Database management.")
app.add_typer(db_app, name="db")

AreaOption = Annotated[
    list[str] | None, typer.Option("--area", "-a", help="Area slug (repeatable). See `areas`.")
]
YesOption = Annotated[bool, typer.Option("--yes", "-y", help="Skip the cost confirmation.")]


def _settings() -> Settings:
    return Settings()


def _areas(slugs: list[str] | None) -> list[Area]:
    config = load_area_config()
    if not slugs:
        return config.areas
    try:
        return [config.get(slug) for slug in slugs]
    except KeyError as error:
        raise typer.BadParameter(str(error.args[0])) from error


def _source(settings: Settings) -> ReviewSource:
    if settings.apify_token is None:
        typer.secho("KU_APIFY_TOKEN is not set (see .env.example).", fg=typer.colors.RED, err=True)
        raise typer.Exit(1)
    from apify_client import ApifyClient

    from kongsberg_unfiltered.sources.apify import ApifySource

    client = ApifyClient(settings.apify_token.get_secret_value())
    return ApifySource(client, max_charge_usd=settings.max_charge_usd)


def _fail(message: str) -> NoReturn:
    typer.secho(message, fg=typer.colors.RED, err=True)
    raise typer.Exit(1)


def _confirm_cost(
    what: str, units: int, usd_per_1k: Decimal, settings: Settings, yes: bool
) -> None:
    estimate = (Decimal(units) / 1000 * usd_per_1k).quantize(Decimal("0.01"))
    typer.echo(
        f"{what}: up to ~{units:,} items, estimated at most ${estimate} "
        f"(Apify hard cap per run: ${settings.max_charge_usd})."
    )
    if not yes:
        typer.confirm("Proceed?", abort=True)


@db_app.command("upgrade")
def db_upgrade(
    database_url: Annotated[str | None, typer.Option(help="Defaults to KU_DATABASE_URL.")] = None,
) -> None:
    """Create or migrate the database to the latest schema."""
    url = database_url or _settings().database_url
    db.upgrade(url)
    typer.echo(f"Database at {url} is up to date.")


@app.command()
def areas() -> None:
    """List the configured Areas and default search terms."""
    config = load_area_config()
    for area in config.areas:
        typer.echo(f"{area.slug:15} {area.name:15} {area.location_query}")
    typer.echo(f"\nDefault terms: {', '.join(config.default_terms)}")


@app.command()
def discover(
    area: AreaOption = None,
    term: Annotated[
        list[str] | None, typer.Option("--term", "-t", help="Search term (repeatable).")
    ] = None,
    max_per_term: Annotated[int, typer.Option(help="Max Businesses per term per Area.")] = 100,
    yes: YesOption = False,
) -> None:
    """Find Businesses (Listings) in the given Areas."""
    settings = _settings()
    chosen = _areas(area)
    terms = term or load_area_config().default_terms
    _confirm_cost(
        f"Discover {len(terms)} term(s) in {len(chosen)} Area(s)",
        len(chosen) * len(terms) * max_per_term,
        settings.usd_per_1k_places,
        settings,
        yes,
    )
    source = _source(settings)
    engine = db.create_db_engine(settings.database_url)
    with Session(engine) as session:
        ingest = Ingest(session, source)
        for each in chosen:
            try:
                result = ingest.discover(each, terms, max_per_term)
            except SourceError as error:
                _fail(f"{each.name}: {error}")
            typer.echo(f"{each.name}: {result.new_listings} new, {result.known_listings} known")


@app.command()
def reviews(
    area: AreaOption = None,
    full: Annotated[
        bool, typer.Option(help="Re-fetch every Review; also detects Gone Interactions.")
    ] = False,
    yes: YesOption = False,
) -> None:
    """Fetch Reviews for known Listings. Incremental unless --full."""
    settings = _settings()
    chosen = _areas(area)
    source = _source(settings)
    engine = db.create_db_engine(settings.database_url)
    with Session(engine) as session:
        ingest = Ingest(session, source)
        listings = ingest.listings_in(chosen)
        if not listings:
            typer.echo("No Listings in those Areas yet. Run `discover` first.")
            raise typer.Exit(0)
        _confirm_cost(
            f"Fetch Reviews for {len(listings)} Listing(s){' (full)' if full else ''}",
            sum(lst.review_count or 0 for lst in listings),
            settings.usd_per_1k_reviews,
            settings,
            yes,
        )
        try:
            result = ingest.fetch_reviews(chosen, full=full, now=datetime.now(UTC))
        except SourceError as error:
            _fail(str(error))
        typer.echo(
            f"{result.new_interactions} new, {result.updated_interactions} updated, "
            f"{result.gone_interactions} gone Interactions."
        )
        if result.incomplete_listings:
            typer.secho(
                f"Apify stopped at its charge limit (yours, or the account's remaining credit). "
                f"{result.incomplete_listings} Listing(s) are incomplete and will be fetched in "
                "full on the next run.",
                fg=typer.colors.YELLOW,
                err=True,
            )


@app.command("english-replies")
def english_replies(area: AreaOption = None, yes: YesOption = False) -> None:
    """Fetch Owner Replies in English too, to show the original of replies written in English."""
    settings = _settings()
    chosen = _areas(area)
    source = _source(settings)
    engine = db.create_db_engine(settings.database_url)
    with Session(engine) as session:
        ingest = Ingest(session, source)
        listings = ingest.listings_in(chosen)
        if not listings:
            typer.echo("No Listings in those Areas yet. Run `discover` first.")
            raise typer.Exit(0)
        _confirm_cost(
            f"Fetch English Reviews for {len(listings)} Listing(s)",
            sum(lst.review_count or 0 for lst in listings),
            settings.usd_per_1k_reviews,
            settings,
            yes,
        )
        try:
            result = ingest.fetch_english_replies(chosen)
        except SourceError as error:
            _fail(str(error))
        typer.echo(f"Stored English versions of {result.updated} Owner Replies.")
        if result.truncated:
            typer.secho(
                "Apify stopped at its charge limit; run the command again to fill in the rest.",
                fg=typer.colors.YELLOW,
                err=True,
            )


@app.command()
def serve(
    curate: Annotated[bool, typer.Option(help="Enable curate mode at /kurater.")] = False,
    host: Annotated[str | None, typer.Option(help="Defaults to 127.0.0.1.")] = None,
    port: Annotated[int | None, typer.Option(help="Defaults to 8000.")] = None,
) -> None:
    """Run the website."""
    import uvicorn

    from kongsberg_unfiltered.web.app import create_app

    settings = _settings()
    if curate:
        settings = settings.model_copy(update={"curate_enabled": True})
    engine = db.create_db_engine(settings.database_url)
    uvicorn.run(
        create_app(settings, engine),
        host=host or settings.host,
        port=port or settings.port,
    )
