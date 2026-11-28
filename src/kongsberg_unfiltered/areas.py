"""Configured Areas (see areas.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from importlib.resources import files
from typing import Any

from kongsberg_unfiltered.sources.base import AreaQuery


@dataclass(frozen=True)
class Area:
    slug: str
    name: str
    location_query: str
    point: tuple[float, float] | None = None
    radius_km: float | None = None

    def query(self) -> AreaQuery:
        return AreaQuery(
            slug=self.slug,
            location_query=self.location_query,
            point=self.point,
            radius_km=self.radius_km,
        )


@dataclass(frozen=True)
class AreaConfig:
    areas: list[Area]
    default_terms: list[str]

    def get(self, slug: str) -> Area:
        for area in self.areas:
            if area.slug == slug:
                return area
        known = ", ".join(a.slug for a in self.areas)
        msg = f"Unknown Area {slug!r}. Known: {known}"
        raise KeyError(msg)


def load_area_config() -> AreaConfig:
    text = files("kongsberg_unfiltered").joinpath("areas.toml").read_text(encoding="utf-8")
    data: dict[str, Any] = tomllib.loads(text)
    areas = [
        Area(
            slug=a["slug"],
            name=a["name"],
            location_query=a["location_query"],
            point=(float(a["point"][0]), float(a["point"][1])) if "point" in a else None,
            radius_km=float(a["radius_km"]) if "radius_km" in a else None,
        )
        for a in data["area"]
    ]
    return AreaConfig(areas=areas, default_terms=list(data["default_terms"]))
