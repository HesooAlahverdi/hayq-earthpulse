"""Strips query strings (and fragments) from asset URLs.

Planetary Computer's SAS-signed URLs carry a temporary access token in the
query string (`?st=...&se=...&sig=...`). That signature must never be
logged, returned from the API, or written to the database -- only the
stable, unsigned asset reference is (see docs/scene-quality-assessment.md,
Milestone 5B-1 requirement #11). Stripping the entire query string, not
just token-shaped parameter names, is deliberate: it's correct regardless
of which provider or parameter naming scheme produced the signature.
"""

from __future__ import annotations

from urllib.parse import urlsplit, urlunsplit


def strip_query(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
