from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://hayq:changeme@localhost:5432/hayq_earthpulse"
    # Comma-separated browser origins allowed to call this API (the
    # dashboard's map/filters/status fetch client-side, so the browser
    # enforces CORS even though server-to-server calls never hit it).
    cors_origins: str = "http://localhost:3000"

    # --- Satellite scene discovery (Milestone 5A) ---
    # "copernicus" or "planetary_computer". The other provider is always
    # used as an automatic fallback if the primary fails after retries --
    # see app/services/stac/factory.py.
    stac_provider: str = "copernicus"
    # Current official Copernicus Data Space STAC endpoint. Do NOT point
    # this at the deprecated catalogue.dataspace.copernicus.eu/stac host.
    stac_copernicus_url: str = "https://stac.dataspace.copernicus.eu/v1/"
    stac_planetary_computer_url: str = "https://planetarycomputer.microsoft.com/api/stac/v1"
    stac_request_timeout_seconds: float = 30.0
    stac_max_retries: int = 3
    # Planetary Computer's SAS-token signing endpoint (Milestone 5B-1) --
    # required to read most of their blob-hosted COG assets. See
    # docs/scene-quality-assessment.md.
    planetary_computer_sas_sign_url: str = "https://planetarycomputer.microsoft.com/api/sas/v1/sign"

    # --- Derived spectral-comparison artifacts (Milestone 5C-2) ---
    # Durable root for persisted preview PNGs. Every
    # `spectral_comparison_artifacts.relative_path` is resolved and
    # validated under this root (never allowed to escape it) by
    # app/services/spectral/artifact_paths.py -- never raw satellite
    # bands, signed provider URLs, or complete SAFE products. See
    # docs/spectral-comparison.md.
    derived_data_root: str = "data/derived"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
