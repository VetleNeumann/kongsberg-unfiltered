"""Test doubles at the provider boundary."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from kongsberg_unfiltered.sources.base import AreaQuery, ListingRecord, ReviewBatch, ReviewRecord

if TYPE_CHECKING:
    from sqlalchemy.orm import Session


@dataclass
class FakeSource:
    """In-memory ReviewSource. Listings per area slug; reviews per listing id."""

    listings: dict[str, list[ListingRecord]] = field(default_factory=dict[str, list[ListingRecord]])
    reviews: dict[str, list[ReviewRecord]] = field(default_factory=dict[str, list[ReviewRecord]])
    # The same Reviews as fetched in English (replies translated where written in another language).
    english: dict[str, list[ReviewRecord]] = field(default_factory=dict[str, list[ReviewRecord]])
    review_calls: list[tuple[tuple[str, ...], datetime | None]] = field(
        default_factory=list[tuple[tuple[str, ...], datetime | None]]
    )
    languages: list[str] = field(default_factory=list[str])
    platform: str = "google"
    # Simulates a provider run cut short (e.g. by a spending cap): only the first `truncate_after`
    # records are returned and the batch is flagged as truncated.
    truncate_after: int | None = None

    def discover(
        self, area: AreaQuery, terms: Sequence[str], max_per_term: int
    ) -> list[ListingRecord]:
        return list(self.listings.get(area.slug, []))

    def fetch_reviews(
        self, listing_external_ids: Sequence[str], since: datetime | None, language: str = "no"
    ) -> ReviewBatch:
        self.languages.append(language)
        if language == "en":
            return ReviewBatch(
                [r for lid in listing_external_ids for r in self.english.get(lid, [])]
            )
        self.review_calls.append((tuple(listing_external_ids), since))
        records = [r for lid in listing_external_ids for r in self.reviews.get(lid, [])]
        if self.truncate_after is None:
            return ReviewBatch(records)
        return ReviewBatch(records[: self.truncate_after], truncated=True)


def listing(
    external_id: str, name: str, category: str | None = "Restaurant", review_count: int = 10
) -> ListingRecord:
    return ListingRecord(
        platform="google",
        external_id=external_id,
        name=name,
        platform_category=category,
        url=f"https://maps.example/{external_id}",
        image_url=f"https://images.example/{external_id}.jpg",
        review_count=review_count,
    )


def review(
    listing_id: str,
    review_id: str,
    *,
    reply: str | None = "Takk for besøket!",
    rating: int = 1,
    text: str = "Elendig.",
    published_at: datetime | None = None,
    detailed_rating: dict[str, int] | None = None,
    review_context: dict[str, str] | None = None,
    language: str | None = "no",
) -> ReviewRecord:
    return ReviewRecord(
        platform="google",
        listing_external_id=listing_id,
        external_id=review_id,
        reviewer_name=f"Reviewer {review_id}",
        reviewer_url=f"https://maps.example/contrib/{review_id}",
        reviewer_photo_url=f"https://images.example/reviewer/{review_id}.jpg",
        detailed_rating=detailed_rating or {},
        review_context=review_context or {},
        review_language=language,
        rating=rating,
        text=text,
        published_at=published_at or datetime(2025, 1, 1, 12, 0),
        owner_reply_text=reply,
        owner_reply_at=None if reply is None else datetime(2025, 1, 2, 12, 0),
        url=f"https://maps.example/review/{review_id}",
    )


def seed(session: Session, source: FakeSource, now: datetime | None = None) -> None:
    """Ingest everything in `source` (areas named by their slug) through the public interface."""
    from kongsberg_unfiltered.areas import Area
    from kongsberg_unfiltered.ingest import Ingest

    ingest = Ingest(session, source)
    areas = [Area(slug=s, name=s.title(), location_query=s) for s in source.listings]
    for area in areas:
        ingest.discover(area, terms=["x"], max_per_term=50)
    ingest.fetch_reviews(areas, full=False, now=now or datetime(2026, 11, 28, 10, 0))
