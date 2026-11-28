"""FastAPI app: browse mode always, curate mode only when enabled."""

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kongsberg_unfiltered.browse import Browse
from kongsberg_unfiltered.config import Settings
from kongsberg_unfiltered.curation import Curation, InteractionNotFoundError
from kongsberg_unfiltered.domain import InteractionView, Verdict

HERE = Path(__file__).parent
PAGE_SIZE = 30

_MONTHS = [
    "jan.", "feb.", "mar.", "apr.", "mai", "jun.",
    "jul.", "aug.", "sep.", "okt.", "nov.", "des.",
]  # fmt: skip


def _date(value: datetime | None) -> str:
    if value is None:
        return ""
    return f"{value.day}. {_MONTHS[value.month - 1]} {value.year}"


def _stars(rating: int | None) -> str:
    if rating is None:
        return ""
    return "★" * rating + "☆" * (5 - rating)


def _optional_int(value: str | None, low: int, high: int) -> int | None:
    if value is None or not value.strip().isdecimal():
        return None
    number = int(value)
    return number if low <= number <= high else None


# -- request plumbing ---------------------------------------------------------------------------


def get_session(request: Request) -> Iterator[Session]:
    engine: Engine = request.app.state.engine
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


def render(request: Request, name: str, **context: Any) -> HTMLResponse:
    templates: Jinja2Templates = request.app.state.templates
    return templates.TemplateResponse(request, name, context)


def create_app(settings: Settings, engine: Engine) -> FastAPI:
    app = FastAPI(title="Kongsberg Unfiltered", docs_url=None, redoc_url=None, openapi_url=None)
    app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")

    templates = Jinja2Templates(directory=HERE / "templates")
    template_globals: dict[str, Any] = templates.env.globals
    template_globals["show_reviewer_names"] = settings.show_reviewer_names
    template_globals["curate_enabled"] = settings.curate_enabled
    templates.env.filters["date"] = _date
    templates.env.filters["stars"] = _stars

    app.state.engine = engine
    app.state.templates = templates

    app.include_router(browse_router)
    if settings.curate_enabled:
        app.include_router(curate_router)
    return app


# -- browse mode --------------------------------------------------------------------------------

browse_router = APIRouter()


@browse_router.get("/", response_class=HTMLResponse)
def feed(
    request: Request,
    session: SessionDep,
    category: str | None = None,
    rating: str | None = None,
    page: int = 1,
) -> HTMLResponse:
    browse = Browse(session)
    page = max(page, 1)
    chosen_category = category or None
    chosen_rating = _optional_int(rating, 1, 5)
    interactions = browse.feed(
        category=chosen_category,
        rating=chosen_rating,
        limit=PAGE_SIZE,
        offset=(page - 1) * PAGE_SIZE,
    )
    return render(
        request,
        "feed.html",
        interactions=interactions,
        categories=browse.categories(),
        category=chosen_category,
        rating=chosen_rating,
        page=page,
        has_next=len(interactions) == PAGE_SIZE,
    )


@browse_router.get("/tilfeldig")
def random_gem(session: SessionDep) -> RedirectResponse:
    gem = Browse(session).random_gem()
    return RedirectResponse("/" if gem is None else f"/perle/{gem.id}", status_code=303)


@browse_router.get("/perle/{interaction_id}", response_class=HTMLResponse)
def gem(request: Request, session: SessionDep, interaction_id: int) -> HTMLResponse:
    view = Browse(session).gem(interaction_id)
    if view is None:
        raise HTTPException(404)
    return render(request, "gem.html", interaction=view)


@browse_router.get("/bedrift/{business_id}", response_class=HTMLResponse)
def business(request: Request, session: SessionDep, business_id: int) -> HTMLResponse:
    page = Browse(session).business(business_id)
    if page is None:
        raise HTTPException(404)
    view, interactions = page
    return render(request, "business.html", business=view, interactions=interactions)


# -- curate mode --------------------------------------------------------------------------------

curate_router = APIRouter(prefix="/kurater")


def _card(request: Request, curation: Curation, view: InteractionView) -> HTMLResponse:
    return render(request, "_curate_card.html", interaction=view, known_tags=curation.known_tags())


@curate_router.get("", response_class=HTMLResponse)
def queue(
    request: Request, session: SessionDep, verdict: Verdict = Verdict.UNREVIEWED
) -> HTMLResponse:
    curation = Curation(session)
    return render(
        request,
        "curate.html",
        interactions=curation.queue(verdict),
        verdict=verdict,
        counts=curation.counts(),
        known_tags=curation.known_tags(),
    )


@curate_router.post("/{interaction_id}/verdict", response_class=HTMLResponse)
def set_verdict(
    request: Request,
    session: SessionDep,
    interaction_id: int,
    verdict: Annotated[Verdict, Form()],
) -> HTMLResponse:
    curation = Curation(session)
    try:
        view = curation.set_verdict(interaction_id, verdict)
    except InteractionNotFoundError as error:
        raise HTTPException(404) from error
    return _card(request, curation, view)


@curate_router.post("/{interaction_id}/tags", response_class=HTMLResponse)
def add_tag(
    request: Request, session: SessionDep, interaction_id: int, tag: Annotated[str, Form()]
) -> HTMLResponse:
    curation = Curation(session)
    try:
        view = curation.add_tag(interaction_id, tag)
    except InteractionNotFoundError as error:
        raise HTTPException(404) from error
    return _card(request, curation, view)


@curate_router.post("/{interaction_id}/tags/fjern", response_class=HTMLResponse)
def remove_tag(
    request: Request, session: SessionDep, interaction_id: int, tag: Annotated[str, Form()]
) -> HTMLResponse:
    curation = Curation(session)
    try:
        view = curation.remove_tag(interaction_id, tag)
    except InteractionNotFoundError as error:
        raise HTTPException(404) from error
    return _card(request, curation, view)
