"""The ReviewSource port: what ingest needs from any scrape provider."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Protocol


@dataclass(frozen=True)
class AreaQuery:
    """Where to look for Businesses: an Area as a provider understands it."""

    slug: str
    location_query: str
    # (latitude, longitude) and radius, for places with no boundary polygon. Overrides the query.
    point: tuple[float, float] | None = None
    radius_km: float | None = None


class SourceError(RuntimeError):
    """The provider could not complete a request (bad input, failed run, ...)."""


@dataclass(frozen=True)
class ListingRecord:
    """A Listing as reported by a Platform, before it is stored."""

    platform: str
    external_id: str
    name: str
    platform_category: str | None = None
    address: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    url: str | None = None
    review_count: int | None = None
    image_url: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict[str, Any])


@dataclass(frozen=True)
class ReviewRecord:
    """A Review (and its Owner Reply, if any) as reported by a Platform."""

    platform: str
    listing_external_id: str
    external_id: str
    reviewer_name: str | None = None
    reviewer_url: str | None = None
    reviewer_photo_url: str | None = None
    rating: int | None = None
    # Sub-ratings some Platforms collect, e.g. {"Mat": 3, "Service": 4}.
    detailed_rating: Mapping[str, int] = field(default_factory=dict[str, int])
    # Visit details some Platforms collect, e.g. {"Måltidstype": "Lunsj"}.
    review_context: Mapping[str, str] = field(default_factory=dict[str, str])
    text: str | None = None
    # Language the Reviewer wrote in (e.g. "en"), when the Platform reports it.
    review_language: str | None = None
    published_at: datetime | None = None
    owner_reply_text: str | None = None
    owner_reply_at: datetime | None = None
    url: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict[str, Any])


@dataclass(frozen=True)
class ReviewBatch:
    """Reviews from one provider request. `truncated` means the provider stopped early (e.g. a
    spending cap), so the batch may be missing Reviews for some Listings."""

    records: list[ReviewRecord]
    truncated: bool = False


class ReviewSource(Protocol):
    """A provider that can find Listings in an Area and fetch their Reviews."""

    @property
    def platform(self) -> str: ...

    def discover(
        self, area: AreaQuery, terms: Sequence[str], max_per_term: int
    ) -> list[ListingRecord]: ...

    def fetch_reviews(
        self, listing_external_ids: Sequence[str], since: datetime | None, language: str = "no"
    ) -> ReviewBatch:
        """Fetch Reviews in `language`. Platforms translate text written in other languages."""
        ...
