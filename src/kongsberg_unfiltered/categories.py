"""Map a Platform's own category label onto the site's coarse Categories."""

from __future__ import annotations

OTHER = "annet"

# First match wins; keywords are matched against the lower-cased platform category.
_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("kafé", ("kafé", "kafe", "café", "cafe", "kaffe", "coffee", "bakeri", "konditori")),
    ("bar", ("bar", "pub", "nattklubb")),
    ("gatekjøkken", ("gatekjøkken", "kebab", "burger", "hurtigmat", "fast food")),
    ("restaurant", ("restaurant", "pizza", "sushi", "grill", "bistro", "spisested")),
    ("hotell", ("hotell", "hotel", "motell", "overnatting", "camping")),
    ("butikk", ("butikk", "store", "shop", "forretning", "supermarked", "kiosk", "senter")),
]


def categorise(platform_category: str | None) -> str:
    if not platform_category:
        return OTHER
    label = platform_category.lower()
    for category, keywords in _RULES:
        if any(keyword in label for keyword in keywords):
            return category
    return OTHER
