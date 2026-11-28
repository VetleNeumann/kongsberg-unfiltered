"""Shared query building blocks for read services."""

from __future__ import annotations

from sqlalchemy import Select, select
from sqlalchemy.orm import joinedload, selectinload

from kongsberg_unfiltered.domain import InteractionView
from kongsberg_unfiltered.models import Interaction, Listing


def interactions_query() -> Select[Interaction]:
    """Visible (not Gone) Interactions with everything a view needs eagerly loaded."""
    return (
        select(Interaction)
        .join(Interaction.listing)
        .join(Listing.business)
        .where(Interaction.gone_at.is_(None))
        .options(
            joinedload(Interaction.listing).joinedload(Listing.business),
            selectinload(Interaction.tags),
        )
    )


def _replies(interaction: Interaction) -> tuple[str, str | None, str | None]:
    """(shown reply, alternate reply, alternate's language)."""
    norwegian, english = interaction.reply_text, interaction.reply_text_en
    if not english or english.strip() == norwegian.strip():
        return norwegian, None, None
    if (interaction.review_language or "").startswith("en"):
        return english, norwegian, "no"
    return norwegian, english, "en"


def to_view(interaction: Interaction) -> InteractionView:
    reply, alternate, alternate_language = _replies(interaction)
    listing = interaction.listing
    business = listing.business
    return InteractionView(
        id=interaction.id,
        business_id=business.id,
        business_name=business.name,
        business_image_url=listing.image_url,
        category=business.category,
        area_name=business.area_name,
        platform=listing.platform,
        rating=interaction.rating,
        reviewer_name=interaction.reviewer_name,
        reviewer_url=interaction.reviewer_url,
        reviewer_photo_url=interaction.reviewer_photo_url,
        detailed_rating=dict(interaction.detailed_rating or {}),
        review_context=dict(interaction.review_context or {}),
        review_text=interaction.review_text,
        reviewed_at=interaction.reviewed_at,
        reply_text=reply,
        reply_alternate=alternate,
        reply_alternate_language=alternate_language,
        replied_at=interaction.replied_at,
        url=interaction.url,
        verdict=interaction.verdict,
        tags=[tag.name for tag in interaction.tags],
    )
