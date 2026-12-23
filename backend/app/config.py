from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", "../.env"), extra="ignore")

    database_url: str = "postgresql+psycopg://elitex:elitex@localhost:5432/elitex"
    jwt_secret: str = ""
    cookie_secure: bool = True
    setup_code: str = ""  # required to create the first (owner) account when set
    twelvedata_api_key: str = ""
    td_daily_credits: int = 800
    td_minute_credits: int = 8
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-opus-5-6"
    openai_api_key: str = ""
    openai_model: str = "gpt-6.2-sol"
    ai_daily_limit: int = 50
    trade_cost_usd: float = 0.30
    poll: bool = True


@lru_cache
def settings() -> Settings:
    s = Settings()
    if len(s.jwt_secret) < 32:
        raise RuntimeError("JWT_SECRET must be set to at least 32 random characters. Run: openssl rand -hex 32")
    return s
