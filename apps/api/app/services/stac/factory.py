"""Builds the configured primary STAC client plus its automatic fallback.

STAC_PROVIDER selects the primary provider ("copernicus" or
"planetary_computer"); the other one is always available as a fallback --
see docs/satellite-catalog.md for why both providers are kept wired up
rather than only the configured one.
"""

from __future__ import annotations

from app.core.config import Settings
from app.services.stac.base import StacClient
from app.services.stac.copernicus import CopernicusStacClient
from app.services.stac.planetary_computer import PlanetaryComputerStacClient

_PROVIDERS = ("copernicus", "planetary_computer")


def build_client(provider: str, settings: Settings) -> StacClient:
    if provider == "copernicus":
        return CopernicusStacClient(
            base_url=settings.stac_copernicus_url,
            timeout_seconds=settings.stac_request_timeout_seconds,
            max_retries=settings.stac_max_retries,
        )
    if provider == "planetary_computer":
        return PlanetaryComputerStacClient(
            base_url=settings.stac_planetary_computer_url,
            timeout_seconds=settings.stac_request_timeout_seconds,
            max_retries=settings.stac_max_retries,
        )
    raise ValueError(
        f"unknown STAC_PROVIDER: {provider!r}; must be one of {_PROVIDERS}"
    )


def build_primary_and_fallback(settings: Settings) -> tuple[StacClient, StacClient]:
    if settings.stac_provider not in _PROVIDERS:
        raise ValueError(
            f"unknown STAC_PROVIDER: {settings.stac_provider!r}; must be one of {_PROVIDERS}"
        )
    fallback_provider = next(p for p in _PROVIDERS if p != settings.stac_provider)
    primary = build_client(settings.stac_provider, settings)
    fallback = build_client(fallback_provider, settings)
    return primary, fallback
