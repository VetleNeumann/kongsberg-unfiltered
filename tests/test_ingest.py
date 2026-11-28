from datetime import UTC, datetime

from sqlalchemy.orm import Session

from kongsberg_unfiltered.areas import Area
from kongsberg_unfiltered.curation import Curation
from kongsberg_unfiltered.domain import Verdict
from kongsberg_unfiltered.ingest import Ingest
from tests.fakes import FakeSource, listing, review

KONGSBERG = Area(slug="kongsberg", name="Kongsberg", location_query="Kongsberg, Norway")
NOW = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)


def test_reviews_with_owner_reply_become_unreviewed_interactions(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria Sølvverket", "Pizzarestaurant")]},
        reviews={
            "p1": [
                review("p1", "r1", reply="Pizzaen var varm da den forlot ovnen.", rating=1),
                review("p1", "r2", reply=None, rating=5),
            ]
        },
    )
    ingest = Ingest(session, source)

    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    queue = Curation(session).queue(Verdict.UNREVIEWED)
    assert len(queue) == 1
    interaction = queue[0]
    assert interaction.business_name == "Pizzeria Sølvverket"
    assert interaction.category == "restaurant"
    assert interaction.area_name == "Kongsberg"
    assert interaction.platform == "google"
    assert interaction.rating == 1
    assert interaction.reviewer_name == "Reviewer r1"
    assert interaction.review_text == "Elendig."
    assert interaction.reply_text == "Pizzaen var varm da den forlot ovnen."
    assert interaction.url == "https://maps.example/review/r1"
    assert interaction.verdict is Verdict.UNREVIEWED
    assert interaction.tags == []


VESTFOSSEN = Area(slug="vestfossen", name="Vestfossen", location_query="Vestfossen, Norway")
OVRE_EIKER = Area(slug="ovre-eiker", name="Øvre Eiker", location_query="Øvre Eiker, Norway")
LATER = datetime(2026, 12, 5, 10, 0, tzinfo=UTC)


def test_business_keeps_the_first_area_that_found_it(session: Session) -> None:
    shared = listing("p1", "Vestfossen Kro")
    source = FakeSource(
        listings={"vestfossen": [shared], "ovre-eiker": [shared]},
        reviews={"p1": [review("p1", "r1")]},
    )
    ingest = Ingest(session, source)

    first = ingest.discover(VESTFOSSEN, terms=["restaurant"], max_per_term=50)
    second = ingest.discover(OVRE_EIKER, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([VESTFOSSEN, OVRE_EIKER], full=False, now=NOW)

    assert (first.new_listings, second.new_listings, second.known_listings) == (1, 0, 1)
    [interaction] = Curation(session).queue(Verdict.UNREVIEWED)
    assert interaction.area_name == "Vestfossen"


def test_incremental_fetch_only_asks_for_reviews_since_last_fetch(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Gammel")]},
        reviews={"p1": [review("p1", "r1")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.listings["kongsberg"].append(listing("p2", "Ny"))
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)

    assert source.review_calls == [
        (("p1",), None),
        (("p2",), None),
        (("p1",), NOW),
    ]


def test_refetching_does_not_duplicate_interactions(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1", reply="Første svar")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.reviews["p1"] = [review("p1", "r1", reply="Redigert svar")]
    result = ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)

    assert (result.new_interactions, result.updated_interactions) == (0, 1)
    [interaction] = Curation(session).queue(Verdict.UNREVIEWED)
    assert interaction.reply_text == "Redigert svar"


def test_full_refetch_marks_vanished_interactions_gone(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1"), review("p1", "r2")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.reviews["p1"] = [review("p1", "r2")]
    result = ingest.fetch_reviews([KONGSBERG], full=True, now=LATER)

    assert result.gone_interactions == 1
    assert [i.reviewer_name for i in Curation(session).queue(Verdict.UNREVIEWED)] == ["Reviewer r2"]


def test_incremental_fetch_never_marks_unseen_interactions_gone(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.reviews["p1"] = []
    result = ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)

    assert result.gone_interactions == 0
    assert len(Curation(session).queue(Verdict.UNREVIEWED)) == 1


def test_removed_owner_reply_makes_interaction_gone(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.reviews["p1"] = [review("p1", "r1", reply=None)]
    result = ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)

    assert result.gone_interactions == 1
    assert Curation(session).queue(Verdict.UNREVIEWED) == []


def test_only_listings_in_requested_areas_are_fetched(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "A")], "vestfossen": [listing("p2", "B")]},
        reviews={"p1": [review("p1", "r1")], "p2": [review("p2", "r2")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.discover(VESTFOSSEN, terms=["restaurant"], max_per_term=50)

    ingest.fetch_reviews([VESTFOSSEN], full=False, now=NOW)

    assert source.review_calls == [(("p2",), None)]


def test_full_refetch_returning_nothing_for_a_listing_marks_nothing_gone(session: Session) -> None:
    # An empty result for a Listing that had Interactions is far likelier a truncated or failed
    # provider run than every Review vanishing at once.
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria")]},
        reviews={"p1": [review("p1", "r1")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.reviews["p1"] = []
    result = ingest.fetch_reviews([KONGSBERG], full=True, now=LATER)

    assert result.gone_interactions == 0
    assert len(Curation(session).queue(Verdict.UNREVIEWED)) == 1


def test_truncated_run_only_marks_complete_listings_as_fetched(session: Session) -> None:
    source = FakeSource(
        listings={
            "kongsberg": [
                listing("p1", "Ferdig", review_count=1),
                listing("p2", "Avkortet", review_count=2),
            ]
        },
        reviews={"p1": [review("p1", "r1")], "p2": [review("p2", "r2"), review("p2", "r3")]},
        truncate_after=2,  # p1 complete, p2 cut off after one of its two reviews
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)

    result = ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)
    source.truncate_after = None
    ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)

    assert result.incomplete_listings == 1
    # The cut-off Listing is fetched again in full, not incrementally from NOW.
    assert source.review_calls[1:] == [(("p2",), None), (("p1",), NOW)]
    assert len(Curation(session).queue(Verdict.UNREVIEWED)) == 3


def test_truncated_full_refetch_marks_nothing_gone(session: Session) -> None:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Pizzeria", review_count=2)]},
        reviews={"p1": [review("p1", "r1"), review("p1", "r2")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.truncate_after = 1
    result = ingest.fetch_reviews([KONGSBERG], full=True, now=LATER)

    assert result.gone_interactions == 0
    assert len(Curation(session).queue(Verdict.UNREVIEWED)) == 2


def test_truncated_incremental_run_marks_no_listing_as_fetched(session: Session) -> None:
    source = FakeSource(
        listings={
            "kongsberg": [listing("p1", "A", review_count=1), listing("p2", "B", review_count=1)]
        },
        reviews={"p1": [review("p1", "r1")], "p2": [review("p2", "r2")]},
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["restaurant"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)

    source.truncate_after = 1
    ingest.fetch_reviews([KONGSBERG], full=False, now=LATER)
    source.truncate_after = None
    ingest.fetch_reviews([KONGSBERG], full=False, now=datetime(2026, 12, 10, tzinfo=UTC))

    # Counts cannot prove completeness for an incremental batch, so it is retried from NOW.
    assert source.review_calls[-1] == (("p1", "p2"), NOW)


def english_setup(session: Session) -> tuple[Ingest, FakeSource]:
    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Hotell")]},
        reviews={
            "p1": [
                review("p1", "en1", text="Great stay", language="en", reply="Takk for oppholdet!"),
                review("p1", "no1", text="Fint opphold", language="no", reply="Tusen tusen tusen"),
            ]
        },
        english={
            "p1": [
                review("p1", "en1", language="en", reply="Thanks for staying with us!"),
                review("p1", "no1", language="no", reply="A thousand thousand thousand"),
                review("p1", "new", language="en", reply="Only in the English fetch"),
            ]
        },
    )
    ingest = Ingest(session, source)
    ingest.discover(KONGSBERG, terms=["hotell"], max_per_term=50)
    ingest.fetch_reviews([KONGSBERG], full=False, now=NOW)
    return ingest, source


def test_english_replies_are_stored_alongside_without_new_interactions(session: Session) -> None:
    ingest, source = english_setup(session)

    result = ingest.fetch_english_replies([KONGSBERG])

    assert result.updated == 2
    assert source.languages[-1] == "en"
    assert len(Curation(session).queue(Verdict.UNREVIEWED)) == 2


def test_english_review_shows_the_english_reply_first(session: Session) -> None:
    ingest, _ = english_setup(session)
    ingest.fetch_english_replies([KONGSBERG])

    views = {v.review_text: v for v in Curation(session).queue(Verdict.UNREVIEWED)}

    english = views["Great stay"]
    assert (english.reply_text, english.reply_alternate) == (
        "Thanks for staying with us!",
        "Takk for oppholdet!",
    )
    norwegian = views["Fint opphold"]
    assert (norwegian.reply_text, norwegian.reply_alternate) == (
        "Tusen tusen tusen",
        "A thousand thousand thousand",
    )


def test_without_english_fetch_there_is_no_alternate(session: Session) -> None:
    english_setup(session)

    views = Curation(session).queue(Verdict.UNREVIEWED)

    assert all(v.reply_alternate is None for v in views)
