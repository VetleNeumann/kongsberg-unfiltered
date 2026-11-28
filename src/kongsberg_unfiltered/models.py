"""Persistence model. Only Interactions (Reviews with an Owner Reply) are stored."""

from __future__ import annotations

import enum
from datetime import UTC, datetime
from typing import Any, override

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Dialect,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from kongsberg_unfiltered.domain import Verdict


class UTCDateTime(TypeDecorator[datetime]):
    """Store naive UTC (SQLite has no time zones); always hand back aware UTC datetimes."""

    impl = DateTime
    cache_ok = True

    @override
    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            value = value.replace(tzinfo=UTC)
        return value.astimezone(UTC).replace(tzinfo=None)

    @override
    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return None if value is None else value.replace(tzinfo=UTC)


def _enum_values(enum_cls: type[enum.Enum]) -> list[str]:
    """Persist an enum by its values rather than its member names."""
    return [str(member.value) for member in enum_cls]


class Base(DeclarativeBase):
    pass


interaction_tags = Table(
    "interaction_tags",
    Base.metadata,
    Column(
        "interaction_id",
        Integer,
        ForeignKey("interactions.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("tag_id", Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Business(Base):
    __tablename__ = "businesses"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    category: Mapped[str] = mapped_column(String(50), index=True)
    area_slug: Mapped[str] = mapped_column(String(50), index=True)
    area_name: Mapped[str] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(500))

    listings: Mapped[list[Listing]] = relationship(back_populates="business")


class Listing(Base):
    __tablename__ = "listings"
    __table_args__ = (UniqueConstraint("platform", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    business_id: Mapped[int] = mapped_column(ForeignKey("businesses.id"), index=True)
    platform: Mapped[str] = mapped_column(String(30))
    external_id: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(300))
    platform_category: Mapped[str | None] = mapped_column(String(200))
    address: Mapped[str | None] = mapped_column(String(500))
    latitude: Mapped[float | None]
    longitude: Mapped[float | None]
    url: Mapped[str | None] = mapped_column(String(1000))
    review_count: Mapped[int | None] = mapped_column(Integer)
    image_url: Mapped[str | None] = mapped_column(String(2000))
    reviews_fetched_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    business: Mapped[Business] = relationship(back_populates="listings")
    interactions: Mapped[list[Interaction]] = relationship(back_populates="listing")


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)


class Interaction(Base):
    """A Review together with its Owner Reply."""

    __tablename__ = "interactions"
    __table_args__ = (UniqueConstraint("listing_id", "external_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    listing_id: Mapped[int] = mapped_column(ForeignKey("listings.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(300))
    reviewer_name: Mapped[str | None] = mapped_column(String(300))
    reviewer_url: Mapped[str | None] = mapped_column(String(1000))
    reviewer_photo_url: Mapped[str | None] = mapped_column(String(2000))
    rating: Mapped[int | None] = mapped_column(Integer, index=True)
    detailed_rating: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    review_context: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    review_text: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    reply_text: Mapped[str] = mapped_column(Text)
    # The Owner Reply as fetched in English. Google translates replies into the fetch language,
    # so for a reply written in English this is the original and `reply_text` the translation.
    reply_text_en: Mapped[str | None] = mapped_column(Text)
    review_language: Mapped[str | None] = mapped_column(String(10))
    replied_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    url: Mapped[str | None] = mapped_column(String(1000))
    raw: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    first_seen_at: Mapped[datetime] = mapped_column(UTCDateTime)
    gone_at: Mapped[datetime | None] = mapped_column(UTCDateTime, index=True)
    verdict: Mapped[Verdict] = mapped_column(
        Enum(
            Verdict,
            native_enum=False,
            length=20,
            values_callable=_enum_values,
            validate_strings=True,
        ),
        default=Verdict.UNREVIEWED,
        index=True,
    )
    verdict_at: Mapped[datetime | None] = mapped_column(UTCDateTime)

    listing: Mapped[Listing] = relationship(back_populates="interactions")
    tags: Mapped[list[Tag]] = relationship(secondary=interaction_tags, order_by=Tag.name)
