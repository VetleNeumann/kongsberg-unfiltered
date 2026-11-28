from datetime import datetime

from sqlalchemy.orm import Session

from kongsberg_unfiltered.browse import Browse
from kongsberg_unfiltered.curation import Curation
from kongsberg_unfiltered.domain import Verdict
from tests.fakes import FakeSource, listing, review, seed


def gems(session: Session, *names: str) -> None:
    """Mark the Interactions whose Reviewer is one of `names` as Gems."""
    curation = Curation(session)
    for interaction in curation.queue(Verdict.UNREVIEWED):
        if interaction.reviewer_name in names:
            curation.set_verdict(interaction.id, Verdict.GEM)


def mixed_source() -> FakeSource:
    return FakeSource(
        listings={
            "kongsberg": [
                listing("p1", "Pizzeria", "Pizzarestaurant"),
                listing("p2", "Kaffebrenneriet", "Kafé"),
            ]
        },
        reviews={
            "p1": [
                review("p1", "r1", rating=1, published_at=datetime(2025, 1, 1)),
                review("p1", "r2", rating=5, published_at=datetime(2025, 2, 1)),
                review("p1", "r3", rating=1, published_at=datetime(2025, 3, 1)),
            ],
            "p2": [review("p2", "r4", rating=2, published_at=datetime(2025, 4, 1))],
        },
    )


def test_feed_shows_only_gems_newest_first(session: Session) -> None:
    seed(session, mixed_source())
    gems(session, "Reviewer r1", "Reviewer r2", "Reviewer r4")

    feed = Browse(session).feed()

    assert [i.reviewer_name for i in feed] == ["Reviewer r4", "Reviewer r2", "Reviewer r1"]


def test_feed_filters_by_category_and_rating(session: Session) -> None:
    seed(session, mixed_source())
    gems(session, "Reviewer r1", "Reviewer r2", "Reviewer r3", "Reviewer r4")
    browse = Browse(session)

    assert [i.reviewer_name for i in browse.feed(category="kafé")] == ["Reviewer r4"]
    assert [i.reviewer_name for i in browse.feed(rating=1)] == ["Reviewer r3", "Reviewer r1"]
    assert browse.feed(category="kafé", rating=1) == []


def test_gone_gems_are_hidden(session: Session) -> None:
    source = mixed_source()
    seed(session, source)
    gems(session, "Reviewer r1", "Reviewer r4")

    source.reviews["p2"] = [review("p2", "r4", reply=None)]
    seed(session, source, now=datetime(2026, 12, 1))

    assert [i.reviewer_name for i in Browse(session).feed()] == ["Reviewer r1"]


def test_business_page_lists_its_gems(session: Session) -> None:
    seed(session, mixed_source())
    gems(session, "Reviewer r1", "Reviewer r4")
    browse = Browse(session)
    business_id = browse.feed(category="restaurant")[0].business_id

    page = browse.business(business_id)

    assert page is not None
    business, interactions = page
    assert business.name == "Pizzeria"
    assert business.category == "restaurant"
    assert business.listing_urls == {"google": "https://maps.example/p1"}
    assert [i.reviewer_name for i in interactions] == ["Reviewer r1"]


def test_unknown_business_has_no_page(session: Session) -> None:
    assert Browse(session).business(999) is None


def test_single_gem_is_visible_but_other_verdicts_are_not(session: Session) -> None:
    seed(session, mixed_source())
    gems(session, "Reviewer r1")
    browse = Browse(session)
    gem = browse.feed()[0]
    unreviewed = Curation(session).queue(Verdict.UNREVIEWED)[0]

    assert browse.gem(gem.id) == gem
    assert browse.gem(unreviewed.id) is None


def test_random_gem(session: Session) -> None:
    browse = Browse(session)
    assert browse.random_gem() is None

    seed(session, mixed_source())
    gems(session, "Reviewer r2")

    gem = browse.random_gem()
    assert gem is not None
    assert gem.reviewer_name == "Reviewer r2"


def test_categories_with_gems(session: Session) -> None:
    seed(session, mixed_source())
    gems(session, "Reviewer r1")

    assert Browse(session).categories() == ["restaurant"]
