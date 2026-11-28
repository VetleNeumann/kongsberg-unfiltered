"""Runtime settings, read from `KU_*` environment variables and `.env`."""

from __future__ import annotations

from decimal import Decimal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="KU_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///data/kongsberg.db"

    # Web
    host: str = "127.0.0.1"
    port: int = 8000
    curate_enabled: bool = False
    # Reviewer names are public on the Platforms; this switch exists for the go-public decision.
    show_reviewer_names: bool = True

    # Scraping (Apify)
    apify_token: SecretStr | None = None
    # Hard ceiling Apify enforces per actor run.
    max_charge_usd: Decimal = Decimal(50)
    # Conservative list prices used for the pre-run estimate; check apify.com for current ones.
    usd_per_1k_places: Decimal = Decimal("4.00")
    usd_per_1k_reviews: Decimal = Decimal("0.60")
