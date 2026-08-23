"""A small, provider-agnostic retry wrapper around httpx, shared by every
STAC client. Retries on timeouts, transport errors, and 5xx responses;
gives up (raising `StacProviderError`) after `max_retries` additional
attempts.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from app.services.stac.base import StacProviderError

# Small, fixed backoff -- generous enough to smooth over a transient
# provider hiccup, short enough that unit tests exercising the retry path
# (with a mocked transport) don't meaningfully slow down the suite.
_RETRY_BACKOFF_SECONDS = 0.05


def request_with_retry(
    client: httpx.Client,
    method: str,
    url: str,
    *,
    max_retries: int,
    sleep_fn: Any = time.sleep,
    **kwargs: Any,
) -> httpx.Response:
    last_exc: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            response = client.request(method, url, **kwargs)
            if response.status_code >= 500:
                raise httpx.HTTPStatusError(
                    f"server error {response.status_code}",
                    request=response.request,
                    response=response,
                )
            return response
        except (httpx.TimeoutException, httpx.TransportError, httpx.HTTPStatusError) as exc:
            last_exc = exc
            if attempt < max_retries:
                sleep_fn(_RETRY_BACKOFF_SECONDS)
                continue

    raise StacProviderError(
        f"request to {url} failed after {max_retries + 1} attempt(s): {last_exc}"
    ) from last_exc
