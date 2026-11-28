"""Domain vocabulary shared by services and the web layer. See GLOSSARY.md."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class Verdict(StrEnum):
    """The outcome of Curation for one Interaction."""

    UNREVIEWED = "unreviewed"
    GEM = "gem"
    MAYBE = "maybe"
    REJECTED = "rejected"


@dataclass(frozen=True)
class InteractionView:
    """A read-only view of one Interaction with its Business context."""

    id: int
    business_id: int
    business_name: str
    business_image_url: str | None
    category: str
    area_name: str
    platform: str
    rating: int | None
    reviewer_name: str | None
    reviewer_url: str | None
    reviewer_photo_url: str | None
    detailed_rating: dict[str, int]
    review_context: dict[str, str]
    review_text: str | None
    reviewed_at: datetime | None
    # The reply most likely in the owner's own words: the English version for an English
    # Review, otherwise the Norwegian one.
    reply_text: str
    # The other language version, if fetched and different; its language ("en"/"no") alongside.
    reply_alternate: str | None
    reply_alternate_language: str | None
    replied_at: datetime | None
    url: str | None
    verdict: Verdict
    tags: list[str]


@dataclass(frozen=True)
class BusinessView:
    id: int
    name: str
    category: str
    area_name: str
    address: str | None
    image_url: str | None
    listing_urls: dict[str, str]
