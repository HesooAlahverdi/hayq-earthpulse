"""Microsoft Planetary Computer STAC client -- the configurable fallback
provider, used automatically when the primary provider fails after
retries. See app/services/stac/factory.py.
"""

from __future__ import annotations

from app.services.stac.generic_client import GenericStacApiClient


class PlanetaryComputerStacClient(GenericStacApiClient):
    provider_name = "planetary_computer"
