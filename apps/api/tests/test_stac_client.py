"""STAC client tests: parsing, empty results, malformed responses, timeout
retry, and server-error retry. All exercised against a mocked httpx
transport -- no live internet is used.
"""

import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.services.stac.base import StacProviderError, StacSearchParams
from app.services.stac.copernicus import CopernicusStacClient
from app.services.stac.planetary_computer import PlanetaryComputerStacClient

FIXTURES = Path(__file__).parent / "fixtures" / "stac"


def _load(name: str) -> dict:
    return json.loads((FIXTURES / name).read_text())


def _params() -> StacSearchParams:
    return StacSearchParams(
        collection="sentinel-2-l2a",
        aoi_geometry={
            "type": "Polygon",
            "coordinates": [
                [
                    [46.35, 39.10],
                    [46.57, 39.10],
                    [46.57, 39.32],
                    [46.35, 39.32],
                    [46.35, 39.10],
                ]
            ],
        },
        date_from=date(2026, 8, 1),
        date_to=date(2026, 8, 20),
        cloud_cover_max=30,
    )


def _client(handler, *, max_retries: int = 2) -> CopernicusStacClient:
    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    return CopernicusStacClient(
        base_url="https://stac.dataspace.copernicus.eu/v1/",
        timeout_seconds=5,
        max_retries=max_retries,
        http_client=http_client,
    )


def test_successful_sentinel2_search_parses_items():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        body = json.loads(request.content)
        assert body["collections"] == ["sentinel-2-l2a"]
        assert body["query"]["eo:cloud_cover"]["lte"] == 30
        return httpx.Response(200, json=_load("sentinel2_search_success.json"))

    items = _client(handler).search(_params())

    assert len(items) == 2
    assert items[0].id.startswith("S2A_MSIL2A")
    assert items[0].collection == "sentinel-2-l2a"
    assert items[0].properties.eo_cloud_cover == 12.4
    assert items[0].properties.platform == "sentinel-2a"
    assert set(items[0].assets.keys()) == {"B04", "B08", "thumbnail"}


def test_empty_result_returns_empty_list():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_load("empty_search.json"))

    items = _client(handler).search(_params())

    assert items == []


def test_malformed_response_raises_stac_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_load("malformed_response.json"))

    with pytest.raises(StacProviderError):
        _client(handler).search(_params())


def test_non_json_response_raises_stac_provider_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="this is not json")

    with pytest.raises(StacProviderError):
        _client(handler).search(_params())


def test_timeout_is_retried_then_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 3:
            raise httpx.TimeoutException("simulated timeout")
        return httpx.Response(200, json=_load("sentinel2_search_success.json"))

    items = _client(handler, max_retries=2).search(_params())

    assert attempts["count"] == 3
    assert len(items) == 2


def test_timeout_exhausts_retries_and_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("simulated timeout")

    with pytest.raises(StacProviderError):
        _client(handler, max_retries=2).search(_params())


def test_server_error_is_retried_then_succeeds():
    attempts = {"count": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] < 2:
            return httpx.Response(503, json={"error": "temporarily unavailable"})
        return httpx.Response(200, json=_load("sentinel2_search_success.json"))

    items = _client(handler, max_retries=2).search(_params())

    assert attempts["count"] == 2
    assert len(items) == 2


def test_planetary_computer_client_has_distinct_provider_name():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_load("empty_search.json"))

    transport = httpx.MockTransport(handler)
    http_client = httpx.Client(transport=transport)
    client = PlanetaryComputerStacClient(
        base_url="https://planetarycomputer.microsoft.com/api/stac/v1",
        timeout_seconds=5,
        max_retries=1,
        http_client=http_client,
    )

    assert client.provider_name == "planetary_computer"
    assert client.search(_params()) == []
