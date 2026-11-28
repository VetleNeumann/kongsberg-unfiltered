"""Ingest: turn what a ReviewSource reports into stored Businesses, Listings and Interactions."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from kongsberg_unfiltered.areas import Area
from kongsberg_unfiltered.categories import categorise
from kongsberg_unfiltered.models import Business, Interaction, Listing
from kongsberg_unfiltered.sources.base import ListingRecord, ReviewRecord, ReviewSource


@dataclass(frozen=True)
class DiscoverResult:
    new_listings: int
    known_listings: int


@dataclass(frozen=True)
class EnglishRepliesResult:
    updated: int
    # The provider stopped early; re-running fills in the rest (it is idempotent).
    truncated: bool


@dataclass(frozen=True)
class ReviewsResult:
    listings: int
    new_interactions: int
    updated_interactions: int
    gone_interactions: int
    # Listings left unfetched because the provider stopped early; the next run retries them.
    incomplete_listings: int = 0


class Ingest:
    def __init__(self, session: Session, source: ReviewSource) -> None:
        self._session = session
        self._source = source

    # -- discovery ---------------------------------------------------------------------------

    def discover(self, area: Area, terms: Sequence[str], max_per_term: int) -> DiscoverResult:
        """Find Listings in `area`. A Listing already known keeps its original Area."""
        records = self._source.discover(area.query(), terms, max_per_term)
        new = known = 0
        seen: set[str] = set()
        for record in records:
            if record.external_id in seen:
                continue
            seen.add(record.external_id)
            existing = self._listing(record.platform, record.external_id)
            if existing is None:
                self._create_listing(record, area)
                new += 1
            else:
                self._refresh_listing(existing, record)
                known += 1
        self._session.commit()
        return DiscoverResult(new_listings=new, known_listings=known)

    def _listing(self, platform: str, external_id: str) -> Listing | None:
        return self._session.scalar(
            select(Listing).where(Listing.platform == platform, Listing.external_id == external_id)
        )

    def _create_listing(self, record: ListingRecord, area: Area) -> None:
        business = Business(
            name=record.name,
            category=categorise(record.platform_category),
            area_slug=area.slug,
            area_name=area.name,
            address=record.address,
        )
        listing = Listing(
            business=business, platform=record.platform, external_id=record.external_id
        )
        self._refresh_listing(listing, record)
        self._session.add(listing)

    @staticmethod
    def _refresh_listing(listing: Listing, record: ListingRecord) -> None:
        listing.name = record.name
        listing.platform_category = record.platform_category
        listing.address = record.address
        listing.latitude = record.latitude
        listing.longitude = record.longitude
        listing.url = record.url
        listing.review_count = record.review_count
        listing.image_url = record.image_url
        listing.raw = dict(record.raw)

    # -- reviews -----------------------------------------------------------------------------

    def listings_in(self, areas: Sequence[Area]) -> list[Listing]:
        slugs = [a.slug for a in areas]
        return list(
            self._session.scalars(
                select(Listing)
                .join(Listing.business)
                .where(Business.area_slug.in_(slugs), Listing.platform == self._source.platform)
                .order_by(Listing.id)
            )
        )

    def fetch_reviews(self, areas: Sequence[Area], *, full: bool, now: datetime) -> ReviewsResult:
        """Fetch Reviews for every Listing in `areas`.

        Incremental by default: Listings fetched before only ask for Reviews since the oldest
        previous fetch. `full` re-fetches everything and marks vanished Interactions as Gone.
        """
        listings = self.listings_in(areas)
        batches: list[tuple[list[Listing], datetime | None]]
        if full:
            batches = [(listings, None)]
        else:
            fresh = [lst for lst in listings if lst.reviews_fetched_at is None]
            fetched = [lst for lst in listings if lst.reviews_fetched_at is not None]
            since = min(
                (lst.reviews_fetched_at for lst in fetched if lst.reviews_fetched_at), default=None
            )
            batches = [(fresh, None), (fetched, since)]

        totals = _Totals()
        for batch, since in batches:
            if not batch:
                continue
            by_id = {lst.external_id: lst for lst in batch}
            result = self._source.fetch_reviews(list(by_id), since)
            seen: dict[int, set[str]] = {lst.id: set() for lst in batch}
            for record in result.records:
                listing = by_id.get(record.listing_external_id)
                if listing is None:
                    continue
                seen[listing.id].add(record.external_id)
                self._upsert_interaction(listing, record, now, totals)
            if full and not result.truncated:
                for listing in batch:
                    # Nothing returned at all is far likelier a truncated or failed run than
                    # every Review vanishing, so only a non-empty result can retire Interactions.
                    if seen[listing.id]:
                        totals.gone += self._mark_gone(listing, seen[listing.id], now)
            for listing in batch:
                if _complete(listing, seen[listing.id], truncated=result.truncated, since=since):
                    listing.reviews_fetched_at = now
                else:
                    totals.incomplete += 1
        self._session.commit()
        return ReviewsResult(
            listings=len(listings),
            new_interactions=totals.new,
            updated_interactions=totals.updated,
            gone_interactions=totals.gone,
            incomplete_listings=totals.incomplete,
        )

    def fetch_english_replies(self, areas: Sequence[Area]) -> EnglishRepliesResult:
        """Store the English version of known Owner Replies.

        Never creates, retires or re-marks anything: it only fills in `reply_text_en`.
        """
        listings = self.listings_in(areas)
        if not listings:
            return EnglishRepliesResult(updated=0, truncated=False)
        by_id = {lst.external_id: lst for lst in listings}
        batch = self._source.fetch_reviews(list(by_id), None, language="en")
        updated = 0
        for record in batch.records:
            listing = by_id.get(record.listing_external_id)
            if listing is None or record.owner_reply_text is None:
                continue
            interaction = self._session.scalar(
                select(Interaction).where(
                    Interaction.listing_id == listing.id,
                    Interaction.external_id == record.external_id,
                )
            )
            if interaction is not None:
                interaction.reply_text_en = record.owner_reply_text
                updated += 1
        self._session.commit()
        return EnglishRepliesResult(updated=updated, truncated=batch.truncated)

    def _upsert_interaction(
        self, listing: Listing, record: ReviewRecord, now: datetime, totals: _Totals
    ) -> None:
        existing = self._session.scalar(
            select(Interaction).where(
                Interaction.listing_id == listing.id,
                Interaction.external_id == record.external_id,
            )
        )
        if record.owner_reply_text is None:
            # Not (or no longer) an Interaction: the Owner Reply was removed.
            if existing is not None and existing.gone_at is None:
                existing.gone_at = now
                totals.gone += 1
            return
        if existing is None:
            existing = Interaction(
                listing=listing, external_id=record.external_id, first_seen_at=now
            )
            self._session.add(existing)
            totals.new += 1
        else:
            totals.updated += 1
        existing.reviewer_name = record.reviewer_name
        existing.reviewer_url = record.reviewer_url
        existing.reviewer_photo_url = record.reviewer_photo_url
        existing.rating = record.rating
        existing.detailed_rating = dict(record.detailed_rating)
        existing.review_context = dict(record.review_context)
        existing.review_text = record.text
        existing.review_language = record.review_language
        existing.reviewed_at = record.published_at
        existing.reply_text = record.owner_reply_text
        existing.replied_at = record.owner_reply_at
        existing.url = record.url
        existing.raw = dict(record.raw)
        existing.gone_at = None

    def _mark_gone(self, listing: Listing, seen: set[str], now: datetime) -> int:
        gone = 0
        for interaction in listing.interactions:
            if interaction.external_id not in seen and interaction.gone_at is None:
                interaction.gone_at = now
                gone += 1
        return gone


def _complete(listing: Listing, seen: set[str], *, truncated: bool, since: datetime | None) -> bool:
    """Whether this batch fetched every Review of `listing` it asked for.

    After a truncated run, only a from-scratch fetch can be proven complete, by having returned
    at least as many Reviews as the Platform reports. An incremental batch cannot be checked, so
    it is retried.
    """
    if not truncated:
        return True
    if since is not None:
        return False
    return len(seen) >= (listing.review_count or 0)


@dataclass
class _Totals:
    new: int = 0
    updated: int = 0
    gone: int = 0
    incomplete: int = 0
