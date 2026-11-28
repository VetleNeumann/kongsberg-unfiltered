import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kongsberg_unfiltered.sources.apify import parse_place, parse_review

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> list[dict[str, Any]]:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def test_review_with_owner_reply_is_normalised() -> None:
    item = load("apify_google_reviews.json")[0]

    record = parse_review(item)

    assert record is not None
    assert record.platform == "google"
    assert record.listing_external_id == "ChIJ-kongsberg-pizza"
    assert record.external_id == "rev-001"
    assert record.reviewer_name == "Kari Nordmann"
    assert record.reviewer_url == "https://www.google.com/maps/contrib/1001"
    assert record.reviewer_photo_url == "https://lh3.googleusercontent.com/a/kari=s64"
    assert record.rating == 1
    assert record.text == "Pizzaen var kald og servitøren himlet med øynene."
    assert record.review_language == "no"
    assert record.published_at == datetime(2025, 3, 14, 18, 22, 5, tzinfo=UTC)
    assert record.owner_reply_text == (
        "Kjære Kari, øynene hans er sånn fra naturen. Pizzaen var varm da den forlot ovnen."
    )
    assert record.owner_reply_at == datetime(2025, 3, 15, 9, 1, tzinfo=UTC)
    assert record.url == "https://www.google.com/maps/reviews/data=rev-001"
    assert record.raw == item


def test_review_without_owner_reply_has_no_reply() -> None:
    record = parse_review(load("apify_google_reviews.json")[1])

    assert record is not None
    assert record.owner_reply_text is None
    assert record.owner_reply_at is None


def test_review_without_text_keeps_owner_reply() -> None:
    record = parse_review(load("apify_google_reviews.json")[2])

    assert record is not None
    assert record.review_language is None
    assert record.text is None
    assert record.detailed_rating == {"Mat": 3, "Service": 4, "Stemning": 2}
    assert record.review_context == {
        "Måltidstype": "Lunsj",
        "Pris per person": "200\u2013300\u00a0kr",
    }
    assert record.owner_reply_text == "Takk for at du tok deg tid til å ikke skrive noe."


def test_review_without_id_is_skipped() -> None:
    assert parse_review(load("apify_google_reviews.json")[3]) is None


def test_place_is_normalised() -> None:
    item = load("apify_google_places.json")[0]

    record = parse_place(item)

    assert record is not None
    assert record.platform == "google"
    assert record.external_id == "ChIJ-kongsberg-pizza"
    assert record.name == "Pizzeria Sølvverket"
    assert record.platform_category == "Pizzarestaurant"
    assert record.address == "Storgata 1, 3611 Kongsberg"
    assert record.latitude == 59.6689
    assert record.longitude == 9.6502
    assert record.url == "https://www.google.com/maps/place/?q=place_id:ChIJ-kongsberg-pizza"
    assert record.review_count == 412
    assert record.raw == item


def test_place_without_id_is_skipped() -> None:
    assert parse_place(load("apify_google_places.json")[1]) is None


def test_html_line_breaks_and_entities_become_plain_text() -> None:
    item = {
        **load("apify_google_reviews.json")[0],
        "text": "Bra mat &amp; god stemning.<br>Kommer igjen!",
        "responseFromOwnerText": "Hei Kari!<br><br>Tusen takk.<BR/>Med vennlig hilsen",
    }

    record = parse_review(item)

    assert record is not None
    assert record.text == "Bra mat & god stemning.\nKommer igjen!"
    assert record.owner_reply_text == "Hei Kari!\n\nTusen takk.\nMed vennlig hilsen"


def test_place_image_is_kept() -> None:
    record = parse_place(load("apify_google_places.json")[0])

    assert record is not None
    assert record.image_url == "https://lh3.googleusercontent.com/p/pizzeria.jpg"
