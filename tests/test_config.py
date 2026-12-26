from app.config import Settings


def test_default_database_url_uses_psycopg() -> None:
    default = Settings.model_fields["database_url"].default
    assert default.startswith("postgresql+psycopg://")


def test_provider_secrets_default_empty() -> None:
    for name in ("guardian_api_key", "openai_api_key", "langfuse_secret_key"):
        assert Settings.model_fields[name].default == ""
