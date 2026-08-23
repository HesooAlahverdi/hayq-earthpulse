"""Pydantic models for validating raw STAC (SpatioTemporal Asset Catalog)
API responses before anything is derived from them or persisted. See
docs/satellite-catalog.md.

These models intentionally allow extra fields (`extra="allow"`) -- a STAC
item/collection carries many provider- and extension-specific properties we
don't otherwise care about, and rejecting an item just because it has an
unfamiliar `properties.*` key would be too brittle for a catalog spanning
multiple providers. The fields explicitly declared here are the ones this
project actually reads.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StacAsset(BaseModel):
    model_config = ConfigDict(extra="allow")

    href: str
    type: str | None = None
    title: str | None = None
    roles: list[str] | None = None


class StacItemProperties(BaseModel):
    model_config = ConfigDict(extra="allow")

    datetime: datetime
    platform: str | None = None
    constellation: str | None = None
    # Common STAC extension fields across Sentinel-2 catalogs on both
    # providers. Aliases below cover the two spellings seen in practice.
    eo_cloud_cover: float | None = Field(default=None, alias="eo:cloud_cover")
    sat_orbit_state: str | None = Field(default=None, alias="sat:orbit_state")
    sat_relative_orbit: int | None = Field(default=None, alias="sat:relative_orbit")
    processing_level: str | None = Field(default=None, alias="processing:level")


class StacItem(BaseModel):
    """A single STAC Item, validated just enough to extract the fields this
    project's catalog stores. `geometry`/`bbox`/`properties`/`assets` are
    required -- a response missing any of these is not a usable scene
    record and is rejected as malformed rather than silently coerced.
    """

    model_config = ConfigDict(extra="allow")

    type: str = "Feature"
    stac_version: str | None = Field(default=None, alias="stac_version")
    id: str
    collection: str | None = None
    geometry: dict[str, Any]
    bbox: list[float]
    properties: StacItemProperties
    assets: dict[str, StacAsset] = Field(default_factory=dict)
    links: list[dict[str, Any]] = Field(default_factory=list)

    @field_validator("bbox")
    @classmethod
    def _bbox_has_plausible_length(cls, value: list[float]) -> list[float]:
        if len(value) not in (4, 6):
            raise ValueError(f"bbox must have 4 or 6 elements, got {len(value)}")
        return value


class StacItemCollection(BaseModel):
    """The response body of a STAC API `/search` call."""

    model_config = ConfigDict(extra="allow")

    type: str = "FeatureCollection"
    features: list[StacItem] = Field(default_factory=list)
    links: list[dict[str, Any]] = Field(default_factory=list)
    numberMatched: int | None = None
    numberReturned: int | None = None
