"""Apify adapter for Google Maps (see docs/adr/0001-scrape-reviews-via-apify.md)."""

from __future__ import annotations

import html
import re
from collections.abc import Mapping, Sequence
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING, Any

from kongsberg_unfiltered.sources.base import (
    AreaQuery,
    ListingRecord,
    ReviewBatch,
    ReviewRecord,
    SourceError,
)

if TYPE_CHECKING:
    from apify_client import ApifyClient

PLATFORM = "google"


def _str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    stripped = value.strip()
    return stripped or None


_LINE_BREAK = re.compile(r"<br\s*/?>", re.IGNORECASE)


def _text(value: Any) -> str | None:
    """Review/reply text: Google sends line breaks as literal `<br>` and may escape entities."""
    text = _str(value)
    if text is None:
        return None
    return _str(html.unescape(_LINE_BREAK.sub("\n", text)))


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return round(value)
    return None


def _datetime(value: Any) -> datetime | None:
    text = _str(value)
    if text is None:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def _sub_ratings(value: Any) -> dict[str, int]:
    if not isinstance(value, Mapping):
        return {}
    ratings: dict[str, int] = {}
    for key, raw in value.items():  # pyright: ignore[reportUnknownVariableType]
        score = _int(raw)
        if isinstance(key, str) and score is not None:
            ratings[key] = score
    return ratings


def _context(value: Any) -> dict[str, str]:
    if not isinstance(value, Mapping):
        return {}
    context: dict[str, str] = {}
    for key, raw in value.items():  # pyright: ignore[reportUnknownVariableType]
        text = _text(raw)
        if isinstance(key, str) and text is not None:
            context[key] = text
    return context


def parse_review(item: Mapping[str, Any]) -> ReviewRecord | None:
    """Normalise one item from `compass/google-maps-reviews-scraper`.

    Returns None for items that cannot be identified. Always keeps the original `text`,
    never `textTranslated`.
    """
    listing_id = _str(item.get("placeId"))
    review_id = _str(item.get("reviewId"))
    if listing_id is None or review_id is None:
        return None
    return ReviewRecord(
        platform=PLATFORM,
        listing_external_id=listing_id,
        external_id=review_id,
        reviewer_name=_str(item.get("name")),
        reviewer_url=_str(item.get("reviewerUrl")),
        reviewer_photo_url=_str(item.get("reviewerPhotoUrl")),
        rating=_int(item.get("stars")),
        detailed_rating=_sub_ratings(item.get("reviewDetailedRating")),
        review_context=_context(item.get("reviewContext")),
        text=_text(item.get("text")),
        review_language=_str(item.get("originalLanguage")),
        published_at=_datetime(item.get("publishedAtDate")),
        owner_reply_text=_text(item.get("responseFromOwnerText")),
        owner_reply_at=_datetime(item.get("responseFromOwnerDate")),
        url=_str(item.get("reviewUrl")),
        raw=dict(item),
    )


def _float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int | float):
        return float(value)
    return None


def parse_place(item: Mapping[str, Any]) -> ListingRecord | None:
    """Normalise one item from `compass/crawler-google-places`. Returns None if unidentifiable."""
    listing_id = _str(item.get("placeId"))
    name = _str(item.get("title"))
    if listing_id is None or name is None:
        return None
    location: Mapping[str, Any] = item.get("location") or {}
    return ListingRecord(
        platform=PLATFORM,
        external_id=listing_id,
        name=name,
        platform_category=_str(item.get("categoryName")),
        address=_str(item.get("address")),
        latitude=_float(location.get("lat")),
        longitude=_float(location.get("lng")),
        url=_str(item.get("url")),
        review_count=_int(item.get("reviewsCount")),
        image_url=_str(item.get("imageUrl")),
        raw=dict(item),
    )


PLACES_ACTOR = "compass/crawler-google-places"
REVIEWS_ACTOR = "compass/google-maps-reviews-scraper"
# Overlap so reviews published around the previous run's cut-off are not missed; upserts are
# idempotent so re-fetching them is harmless.
SINCE_OVERLAP = timedelta(days=1)


class ApifySource:
    """`ReviewSource` backed by Apify's Google Maps actors.

    Input names follow the actors' public input schemas; verify against a real run when the
    actors change.
    """

    platform = PLATFORM

    def __init__(self, client: ApifyClient, max_charge_usd: Decimal | None = None) -> None:
        self._client = client
        self._max_charge_usd = max_charge_usd

    def _run(self, actor_id: str, run_input: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
        """Run an actor; return its items and whether it stopped at its charge limit."""
        run = self._client.actor(actor_id).call(
            run_input=run_input, max_total_charge_usd=self._max_charge_usd
        )
        if run is None:
            msg = f"Apify actor {actor_id} did not return a run"
            raise SourceError(msg)
        if run.status != "SUCCEEDED":
            detail = f": {run.status_message}" if run.status_message else ""
            msg = f"Apify actor {actor_id} finished with status {run.status}{detail}"
            raise SourceError(msg)
        # A run that hits its charge limit (ours, or the account's remaining credit, which Apify
        # applies silently) still ends SUCCEEDED, so compare spend against the limit.
        limit = run.options.max_total_charge_usd if run.options else None
        spent = run.usage_total_usd or 0
        truncated = limit is not None and spent >= float(limit) * 0.99
        dataset = self._client.dataset(run.default_dataset_id)
        # apify-client types items as bare `dict`.
        items: list[dict[str, Any]] = list(dataset.iterate_items())  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
        return items, truncated

    def discover(
        self, area: AreaQuery, terms: Sequence[str], max_per_term: int
    ) -> list[ListingRecord]:
        run_input: dict[str, Any] = {
            "searchStringsArray": list(terms),
            "maxCrawledPlacesPerSearch": max_per_term,
            "language": "no",
            "maxReviews": 0,
            "maxImages": 0,
            "skipClosedPlaces": False,
        }
        if area.point is not None:
            latitude, longitude = area.point
            run_input["customGeolocation"] = {
                "type": "Point",
                "coordinates": [longitude, latitude],  # GeoJSON order
                "radiusKm": area.radius_km or 2,
            }
        else:
            run_input["locationQuery"] = area.location_query
        items, truncated = self._run(PLACES_ACTOR, run_input)
        if truncated:
            msg = f"Discovery in {area.slug} stopped at the Apify charge limit; results incomplete"
            raise SourceError(msg)
        return [r for r in (parse_place(i) for i in items) if r is not None]

    def fetch_reviews(
        self, listing_external_ids: Sequence[str], since: datetime | None, language: str = "no"
    ) -> ReviewBatch:
        if not listing_external_ids:
            return ReviewBatch([])
        run_input: dict[str, Any] = {
            "placeIds": list(listing_external_ids),
            "maxReviews": 1_000_000,
            "reviewsSort": "newest",
            "language": language,
            "personalData": True,
        }
        if since is not None:
            run_input["reviewsStartDate"] = (since - SINCE_OVERLAP).date().isoformat()
        items, truncated = self._run(REVIEWS_ACTOR, run_input)
        records = [r for r in (parse_review(i) for i in items) if r is not None]
        return ReviewBatch(records, truncated=truncated)
