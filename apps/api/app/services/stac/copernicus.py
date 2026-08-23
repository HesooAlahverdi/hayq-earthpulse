"""Copernicus Data Space Ecosystem STAC client -- the project's primary
satellite scene provider.

Uses the current official endpoint (https://stac.dataspace.copernicus.eu/v1/),
never the deprecated catalogue.dataspace.copernicus.eu/stac host. The
endpoint is configured via STAC_COPERNICUS_URL (see app/core/config.py),
not hardcoded here, so it can be overridden in tests/config.
"""

from __future__ import annotations

from app.services.stac.generic_client import GenericStacApiClient


class CopernicusStacClient(GenericStacApiClient):
    provider_name = "copernicus"
