from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

# LiteLLM and Langfuse read the process environment, not this Settings object.
load_dotenv()


class Settings(BaseSettings):
    """Runtime configuration from the environment, then a local .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # psycopg 3. `localhost` matches the port Compose publishes.
    database_url: str = "postgresql+psycopg://gazette:gazette@localhost:5433/gazette"

    guardian_api_key: str = ""
    openai_api_key: str = ""
    extraction_model: str = "openai/gpt-4o-mini"
    synthesis_model: str = "openai/gpt-4o"
    embedding_model: str = "openai/text-embedding-3-small"
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"


settings = Settings()
