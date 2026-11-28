from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from kongsberg_unfiltered.config import Settings
from kongsberg_unfiltered.curation import Curation
from kongsberg_unfiltered.domain import Verdict
from kongsberg_unfiltered.web.app import create_app
from tests.fakes import FakeSource, listing, review, seed

type ClientFactory = Callable[..., TestClient]


@pytest.fixture
def make_client(engine: Engine) -> ClientFactory:
    def make(*, curate_enabled: bool = False, show_reviewer_names: bool = True) -> TestClient:
        settings = Settings(
            _env_file=None,  # pyright: ignore[reportCallIssue]  # never read a developer's .env
            curate_enabled=curate_enabled,
            show_reviewer_names=show_reviewer_names,
        )
        return TestClient(create_app(settings, engine))

    return make


@pytest.fixture
def seeded(session: Session) -> Curation:
    seed(
        session,
        FakeSource(
            listings={"kongsberg": [listing("p1", "Pizzeria Sølvverket", "Pizzarestaurant")]},
            reviews={
                "p1": [
                    review("p1", "r1", text="Kald pizza.", reply="Varm da den forlot ovnen."),
                    review("p1", "r2", text="Treg service.", reply="Vi tar oss god tid."),
                ]
            },
        ),
    )
    return Curation(session)


def gem_first(curation: Curation) -> int:
    first = curation.queue(Verdict.UNREVIEWED)[-1]
    curation.set_verdict(first.id, Verdict.GEM)
    return first.id


def test_feed_shows_gems(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)

    page = make_client().get("/")

    assert page.status_code == 200
    assert "Pizzeria Sølvverket" in page.text
    assert "Kald pizza." in page.text
    assert "Varm da den forlot ovnen." in page.text
    assert "Reviewer r1" in page.text
    assert "https://maps.example/review/r1" in page.text
    assert "Treg service." not in page.text


def test_reviewer_names_can_be_hidden(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)

    page = make_client(show_reviewer_names=False).get("/")

    assert "Reviewer r1" not in page.text
    assert "Anmelder" in page.text


def test_feed_filters_by_rating(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)

    assert "Kald pizza." not in make_client().get("/?rating=5").text
    assert "Kald pizza." in make_client().get("/?rating=1&category=").text


def test_random_redirects_to_a_gem(make_client: ClientFactory, seeded: Curation) -> None:
    client = make_client()
    assert client.get("/tilfeldig", follow_redirects=False).headers["location"] == "/"

    gem_id = gem_first(seeded)

    response = client.get("/tilfeldig", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == f"/perle/{gem_id}"
    assert "Kald pizza." in client.get(response.headers["location"]).text


def test_non_gems_have_no_public_page(make_client: ClientFactory, seeded: Curation) -> None:
    unreviewed = seeded.queue(Verdict.UNREVIEWED)[0]

    assert make_client().get(f"/perle/{unreviewed.id}").status_code == 404


def test_business_page(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)
    business_id = seeded.queue(Verdict.GEM)[0].business_id
    client = make_client()

    page = client.get(f"/bedrift/{business_id}")

    assert page.status_code == 200
    assert "Pizzeria Sølvverket" in page.text
    assert "Kald pizza." in page.text
    assert client.get("/bedrift/999").status_code == 404


def test_curate_mode_is_off_by_default(make_client: ClientFactory, seeded: Curation) -> None:
    client = make_client()
    interaction_id = seeded.queue(Verdict.UNREVIEWED)[0].id

    assert client.get("/kurater").status_code == 404
    assert (
        client.post(f"/kurater/{interaction_id}/verdict", data={"verdict": "gem"}).status_code
        == 404
    )
    assert "/kurater" not in client.get("/").text


def test_curate_queue_lists_unreviewed(make_client: ClientFactory, seeded: Curation) -> None:
    page = make_client(curate_enabled=True).get("/kurater")

    assert page.status_code == 200
    assert "Kald pizza." in page.text
    assert "Treg service." in page.text


def test_judging_a_gem_publishes_it(make_client: ClientFactory, seeded: Curation) -> None:
    client = make_client(curate_enabled=True)
    interaction = seeded.queue(Verdict.UNREVIEWED)[-1]

    card = client.post(f"/kurater/{interaction.id}/verdict", data={"verdict": "gem"})

    assert card.status_code == 200
    assert "verdict-gem" in card.text
    assert "Kald pizza." in client.get("/").text
    assert "Kald pizza." not in client.get("/kurater").text


def test_invalid_verdict_is_rejected(make_client: ClientFactory, seeded: Curation) -> None:
    client = make_client(curate_enabled=True)
    interaction_id = seeded.queue(Verdict.UNREVIEWED)[0].id

    assert (
        client.post(f"/kurater/{interaction_id}/verdict", data={"verdict": "meh"}).status_code
        == 422
    )
    assert client.post("/kurater/999/verdict", data={"verdict": "gem"}).status_code == 404


def test_tagging_in_curate_mode(make_client: ClientFactory, seeded: Curation) -> None:
    client = make_client(curate_enabled=True)
    interaction_id = seeded.queue(Verdict.UNREVIEWED)[0].id

    added = client.post(f"/kurater/{interaction_id}/tags", data={"tag": "Savage"})
    removed = client.post(f"/kurater/{interaction_id}/tags/fjern", data={"tag": "savage"})

    assert '<span class="tag">savage</span>' in added.text
    assert '<span class="tag">savage</span>' not in removed.text


def test_malformed_rating_filter_is_ignored(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)

    page = make_client().get("/", params={"rating": "²"})

    assert page.status_code == 200
    assert "Kald pizza." in page.text


def test_card_shows_business_image_and_names_the_replier(
    make_client: ClientFactory, seeded: Curation
) -> None:
    gem_first(seeded)

    page = make_client().get("/").text

    assert 'src="https://images.example/p1.jpg"' in page
    assert "Svar fra Pizzeria Sølvverket" in page


def test_multiline_reply_keeps_its_line_breaks(
    make_client: ClientFactory, session: Session
) -> None:
    seed(
        session,
        FakeSource(
            listings={"kongsberg": [listing("p1", "Kro")]},
            reviews={"p1": [review("p1", "r1", reply="Hei!\n\nTakk.")]},
        ),
    )
    curation = Curation(session)
    gem_first(curation)

    page = make_client().get("/").text

    assert "Hei!\n\nTakk." in page
    assert "&lt;br&gt;" not in page


def test_card_shows_reviewer_photo_and_sub_ratings(
    make_client: ClientFactory, session: Session
) -> None:
    seed(
        session,
        FakeSource(
            listings={"kongsberg": [listing("p1", "Garden")]},
            reviews={
                "p1": [review("p1", "r1", text="", detailed_rating={"Mat": 3, "Stemning": 2})]
            },
        ),
    )
    gem_first(Curation(session))

    page = make_client().get("/").text

    assert 'src="https://images.example/reviewer/r1.jpg"' in page
    assert "Mat: 3" in page
    assert "Stemning: 2" in page
    assert "ingen tekst" not in page


def test_reviewer_photo_hidden_with_names(make_client: ClientFactory, seeded: Curation) -> None:
    gem_first(seeded)

    page = make_client(show_reviewer_names=False).get("/").text

    assert "images.example/reviewer" not in page


def test_card_shows_review_context(make_client: ClientFactory, session: Session) -> None:
    seed(
        session,
        FakeSource(
            listings={"kongsberg": [listing("p1", "Taj")]},
            reviews={
                "p1": [
                    review(
                        "p1",
                        "r1",
                        review_context={
                            "Måltidstype": "Lunsj",
                            "Spesielle kostholdsbehov": "Dårlig service.",
                        },
                    )
                ]
            },
        ),
    )
    gem_first(Curation(session))

    page = make_client().get("/").text

    assert "Måltidstype" in page
    assert "Lunsj" in page
    assert "Spesielle kostholdsbehov" in page
    assert "Dårlig service." in page


def test_card_offers_the_other_reply_version(make_client: ClientFactory, session: Session) -> None:
    from kongsberg_unfiltered.areas import Area
    from kongsberg_unfiltered.ingest import Ingest

    source = FakeSource(
        listings={"kongsberg": [listing("p1", "Hotell")]},
        reviews={"p1": [review("p1", "r1", language="en", reply="Takk for oppholdet!")]},
        english={"p1": [review("p1", "r1", language="en", reply="Thanks for staying!")]},
    )
    seed(session, source)
    Ingest(session, source).fetch_english_replies(
        [Area(slug="kongsberg", name="Kongsberg", location_query="x")]
    )
    gem_first(Curation(session))

    page = make_client().get("/").text

    assert page.index("Thanks for staying!") < page.index("Takk for oppholdet!")
    assert "Vis norsk versjon" in page
