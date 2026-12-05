"""The application's settings: secrets and addresses, loaded once on import."""

from pathlib import Path

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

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


settings = Settings()
