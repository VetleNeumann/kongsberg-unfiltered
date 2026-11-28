"""Curation: judging Interactions in curate mode."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from kongsberg_unfiltered.domain import InteractionView, Verdict
from kongsberg_unfiltered.models import Interaction, Tag
from kongsberg_unfiltered.views import interactions_query, to_view


class Curation:
    def __init__(self, session: Session) -> None:
        self._session = session

    def queue(self, verdict: Verdict, limit: int = 100) -> list[InteractionView]:
        """Interactions with the given Verdict, newest Review first. Gone ones are excluded."""
        query = (
            interactions_query()
            .where(Interaction.verdict == verdict)
            .order_by(Interaction.reviewed_at.desc(), Interaction.id.desc())
            .limit(limit)
        )
        return [to_view(i) for i in self._session.scalars(query).unique()]

    def set_verdict(self, interaction_id: int, verdict: Verdict) -> InteractionView:
        interaction = self._interaction(interaction_id)
        interaction.verdict = verdict
        interaction.verdict_at = datetime.now(UTC)
        self._session.commit()
        return self.get(interaction_id)

    def add_tag(self, interaction_id: int, name: str) -> InteractionView:
        interaction = self._interaction(interaction_id)
        normalised = normalise_tag(name)
        if normalised and normalised not in {t.name for t in interaction.tags}:
            tag = self._session.scalar(select(Tag).where(Tag.name == normalised))
            interaction.tags.append(tag or Tag(name=normalised))
            self._session.commit()
        return self.get(interaction_id)

    def remove_tag(self, interaction_id: int, name: str) -> InteractionView:
        interaction = self._interaction(interaction_id)
        normalised = normalise_tag(name)
        interaction.tags = [t for t in interaction.tags if t.name != normalised]
        self._session.commit()
        return self.get(interaction_id)

    def known_tags(self) -> list[str]:
        return list(self._session.scalars(select(Tag.name).order_by(Tag.name)))

    def counts(self) -> dict[Verdict, int]:
        rows = self._session.execute(
            select(Interaction.verdict, func.count())
            .where(Interaction.gone_at.is_(None))
            .group_by(Interaction.verdict)
        )
        found: dict[Verdict, int] = {row[0]: row[1] for row in rows}
        return {verdict: found.get(verdict, 0) for verdict in Verdict}

    def get(self, interaction_id: int) -> InteractionView:
        return to_view(self._interaction(interaction_id))

    def _interaction(self, interaction_id: int) -> Interaction:
        interaction = self._session.get(Interaction, interaction_id)
        if interaction is None:
            raise InteractionNotFoundError(interaction_id)
        return interaction


class InteractionNotFoundError(LookupError):
    def __init__(self, interaction_id: int) -> None:
        super().__init__(f"No Interaction with id {interaction_id}")
        self.interaction_id = interaction_id


def normalise_tag(name: str) -> str:
    return " ".join(name.split()).lower()[:50]
