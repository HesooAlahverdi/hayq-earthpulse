"""Provider-agnostic STAC client interface. See docs/satellite-catalog.md.

This project must not be tightly coupled to one STAC service: any concrete
client (Copernicus, Planetary Computer, or a future provider) implements
`StacClient.search`, and callers depend only on this abstraction plus the
validated `StacItem` schema -- never on a specific provider's request/
response shape.
"""

from __future__ import annotations

import abc
from dataclasses import dataclass
from datetime import date
from typing import Any

from app.schemas.stac import StacItem


class StacProviderError(Exception):
    """Raised when a STAC provider request fails (after retries) or returns
    a response that fails validation."""


@dataclass(frozen=True)
class StacSearchParams:
    collection: str
    aoi_geometry: dict[str, Any]
    date_from: date
    date_to: date
    cloud_cover_max: float | None = None
    limit: int = 100


class StacClient(abc.ABC):
    provider_name: str

    @abc.abstractmethod
    def search(self, params: StacSearchParams) -> list[StacItem]:
        """Returns validated STAC items matching the search parameters.

        Raises StacProviderError if the request ultimately fails (after any
        internal retries) or the response cannot be validated.
        """
        raise NotImplementedError
