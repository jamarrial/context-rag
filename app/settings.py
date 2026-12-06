"""The application's settings: secrets and addresses, read from ``.env``."""

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
ENV_FILE = ROOT / ".env"

# Export .env into the process environment as well. Settings below reads the
# file into typed fields, but SDKs such as Pydantic AI read their API keys
# straight from os.environ. A variable that is already set wins over the file.
load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    """Secrets and addresses. Model names live in the catalog, not here."""

    # hide_input_in_errors keeps secrets out of a validation error's message.
    model_config = SettingsConfigDict(
        env_file=ENV_FILE, extra="ignore", hide_input_in_errors=True
    )

    database_url: str
    mlflow_tracking_uri: str = "http://127.0.0.1:5000"
    mlflow_backend_store_uri: str | None = None
    ollama_base_url: str = "http://localhost:11434/v1"
    anthropic_api_key: SecretStr
    blob_dir: Path = Path("var/blobs")

    @property
    def blob_root(self) -> Path:
        """The folder uploaded files are kept in, as an absolute path.

        A relative ``blob_dir`` starts at the project folder.
        """
        return self.blob_dir if self.blob_dir.is_absolute() else ROOT / self.blob_dir


@lru_cache
def get_settings() -> Settings:
    """Read the settings once per process, on first use.

    Raises:
        pydantic.ValidationError: ``.env`` is missing or lacks a required variable.
    """
    return Settings()


if TYPE_CHECKING:
    settings: Settings


def __getattr__(name: str) -> Settings:
    """Serve ``settings`` on first access, so importing this module needs no ``.env``."""
    if name == "settings":
        return get_settings()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
