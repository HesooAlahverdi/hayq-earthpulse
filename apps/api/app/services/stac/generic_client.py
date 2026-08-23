"""Shared implementation for standard STAC API `/search` providers.
Copernicus Data Space and Microsoft Planetary Computer both implement the
same STAC API `POST /search` contract, so the request-building and
response-parsing logic lives here once; `copernicus.py` and
`planetary_computer.py` are thin, explicitly-named subclasses that only
supply the provider name and base URL.
"""

from __future__ import annotations

import httpx
from pydantic import ValidationError

from app.schemas.stac import StacItem, StacItemCollection
from app.services.stac.base import StacClient, StacProviderError, StacSearchParams
from app.services.stac.http import request_with_retry


def _build_search_body(params: StacSearchParams) -> dict:
    datetime_range = (
        f"{params.date_from.isoformat()}T00:00:00Z/{params.date_to.isoformat()}T23:59:59Z"
    )
    body: dict = {
        "collections": [params.collection],
        "intersects": params.aoi_geometry,
        "datetime": datetime_range,
        "limit": params.limit,
    }
    if params.cloud_cover_max is not None:
        body["query"] = {"eo:cloud_cover": {"lte": params.cloud_cover_max}}
    return body


class GenericStacApiClient(StacClient):
    """Base class for any provider implementing the standard STAC API
    `/search` endpoint. Not registered as a provider on its own -- use one
    of the named subclasses so `provider_name` (and hence
    `satellite_scenes.provider`) is always explicit about attribution.
    """

    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float,
        max_retries: int,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.max_retries = max_retries
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(timeout=timeout_seconds)

    def search(self, params: StacSearchParams) -> list[StacItem]:
        body = _build_search_body(params)
        try:
            response = request_with_retry(
                self._client,
                "POST",
                f"{self.base_url}/search",
                max_retries=self.max_retries,
                json=body,
            )
        except StacProviderError:
            raise
        except Exception as exc:  # pragma: no cover - defensive: unexpected transport error
            raise StacProviderError(
                f"{self.provider_name} search request failed: {exc}"
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise StacProviderError(
                f"{self.provider_name} returned a non-JSON response: {exc}"
            ) from exc

        try:
            collection = StacItemCollection.model_validate(payload)
        except ValidationError as exc:
            raise StacProviderError(
                f"{self.provider_name} returned a response that failed STAC validation: {exc}"
            ) from exc

        return collection.features

    def close(self) -> None:
        if self._owns_client:
            self._client.close()
