from sqlalchemy.orm import Session

from kongsberg_unfiltered.curation import Curation
from kongsberg_unfiltered.domain import Verdict
from tests.fakes import FakeSource, listing, review, seed


def two_interactions(session: Session) -> FakeSource:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1"), review("p1", "r2")]},
    )
    seed(session, source)
    return source


def test_judged_interaction_moves_to_its_verdict_queue(session: Session) -> None:
    two_interactions(session)
    curation = Curation(session)
    first = curation.queue(Verdict.UNREVIEWED)[0]

    curation.set_verdict(first.id, Verdict.GEM)

    assert [i.id for i in curation.queue(Verdict.GEM)] == [first.id]
    assert first.id not in [i.id for i in curation.queue(Verdict.UNREVIEWED)]


def test_rescraping_keeps_the_verdict(session: Session) -> None:
    source = two_interactions(session)
    curation = Curation(session)
    first = curation.queue(Verdict.UNREVIEWED)[0]
    curation.set_verdict(first.id, Verdict.REJECTED)

    seed(session, source)

    assert [i.id for i in curation.queue(Verdict.REJECTED)] == [first.id]


def test_tags_are_normalised_and_unique(session: Session) -> None:
    two_interactions(session)
    curation = Curation(session)
    first = curation.queue(Verdict.UNREVIEWED)[0]

    curation.add_tag(first.id, "  Savage ")
    curation.add_tag(first.id, "savage")
    view = curation.add_tag(first.id, "Passive-aggressive")

    assert view.tags == ["passive-aggressive", "savage"]


def test_removing_a_tag(session: Session) -> None:
    two_interactions(session)
    curation = Curation(session)
    first = curation.queue(Verdict.UNREVIEWED)[0]
    curation.add_tag(first.id, "savage")
    curation.add_tag(first.id, "wholesome")

    view = curation.remove_tag(first.id, "savage")

    assert view.tags == ["wholesome"]


def test_known_tags_are_offered_for_reuse(session: Session) -> None:
    two_interactions(session)
    curation = Curation(session)
    first, second = curation.queue(Verdict.UNREVIEWED)
    curation.add_tag(first.id, "wholesome")
    curation.add_tag(second.id, "savage")

    assert curation.known_tags() == ["savage", "wholesome"]


def test_counts_per_verdict(session: Session) -> None:
    two_interactions(session)
    curation = Curation(session)
    first = curation.queue(Verdict.UNREVIEWED)[0]
    curation.set_verdict(first.id, Verdict.MAYBE)

    assert curation.counts() == {
        Verdict.UNREVIEWED: 1,
        Verdict.GEM: 0,
        Verdict.MAYBE: 1,
        Verdict.REJECTED: 0,
    }
