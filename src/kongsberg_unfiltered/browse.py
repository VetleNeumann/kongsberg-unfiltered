"""Browse: what visitors see. Only Gems that are not Gone."""

from __future__ import annotations

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from kongsberg_unfiltered.domain import BusinessView, InteractionView, Verdict
from kongsberg_unfiltered.models import Business, Interaction, Listing
from kongsberg_unfiltered.views import interactions_query, to_view


def _gems() -> Select[Interaction]:
    return interactions_query().where(Interaction.verdict == Verdict.GEM)


def _newest_first(query: Select[Interaction]) -> Select[Interaction]:
    return query.order_by(Interaction.reviewed_at.desc(), Interaction.id.desc())


class Browse:
    def __init__(self, session: Session) -> None:
        self._session = session

    def _views(self, query: Select[Interaction]) -> list[InteractionView]:
        return [to_view(i) for i in self._session.scalars(query).unique()]

    def feed(
        self,
        *,
        category: str | None = None,
        rating: int | None = None,
        limit: int = 30,
        offset: int = 0,
    ) -> list[InteractionView]:
        query = _gems()
        if category is not None:
            query = query.where(Business.category == category)
        if rating is not None:
            query = query.where(Interaction.rating == rating)
        return self._views(_newest_first(query).limit(limit).offset(offset))

    def gem(self, interaction_id: int) -> InteractionView | None:
        views = self._views(_gems().where(Interaction.id == interaction_id))
        return views[0] if views else None

    def random_gem(self) -> InteractionView | None:
        views = self._views(_gems().order_by(func.random()).limit(1))
        return views[0] if views else None

    def business(self, business_id: int) -> tuple[BusinessView, list[InteractionView]] | None:
        business = self._session.scalar(
            select(Business)
            .where(Business.id == business_id)
            .options(selectinload(Business.listings))
        )
        if business is None:
            return None
        view = BusinessView(
            id=business.id,
            name=business.name,
            category=business.category,
            area_name=business.area_name,
            address=business.address,
            image_url=next((lst.image_url for lst in business.listings if lst.image_url), None),
            listing_urls={lst.platform: lst.url for lst in business.listings if lst.url},
        )
        gems = self._views(_newest_first(_gems().where(Listing.business_id == business_id)))
        return view, gems

    def categories(self) -> list[str]:
        query = (
            select(Business.category)
            .distinct()
            .join(Business.listings)
            .join(Listing.interactions)
            .where(Interaction.verdict == Verdict.GEM, Interaction.gone_at.is_(None))
            .order_by(Business.category)
        )
        return list(self._session.scalars(query))
