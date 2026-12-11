"""Runtime configuration, read from environment variables.

Twelve-factor style: the same container image runs in every environment and
only the environment variables change (set by the Helm chart / Kubernetes).
Every variable is prefixed with ``APP_`` so it is obvious which ones belong to
this service, e.g. ``APP_LOG_LEVEL=DEBUG``.
"""

from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="APP_", case_sensitive=False)

    service_name: str = "incident-api"
    environment: str = "local"
    log_level: LogLevel = "INFO"
    # JSON logs for machines (CloudWatch / Loki); plain text is easier to read
    # in a local terminal.
    log_json: bool = True
    # Exposed so Prometheus scraping can be turned off where it is not wanted.
    metrics_enabled: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return one shared Settings instance (parsed once per process)."""
    return Settings()
