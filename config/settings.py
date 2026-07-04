"""Central configuration. Loads from .env via pydantic-settings.

All secrets and runtime knobs flow through here — never read os.environ
directly elsewhere in the codebase.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
CACHE_DIR = DATA_DIR / "cache"
SEED_DIR = DATA_DIR / "seed"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # --- Breeze (ICICI Direct) ---
    breeze_api_key: str = Field(default="", alias="BREEZE_API_KEY")
    breeze_api_secret: str = Field(default="", alias="BREEZE_API_SECRET")
    breeze_session_token: str = Field(default="", alias="BREEZE_SESSION_TOKEN")
    breeze_redirect_url: str = Field(default="http://localhost:3000", alias="BREEZE_REDIRECT_URL")

    # --- Other data sources ---
    fred_api_key: str = Field(default="", alias="FRED_API_KEY")

    # --- Runtime ---
    app_env: str = Field(default="development", alias="APP_ENV")
    db_url: str = Field(default=f"sqlite:///{DATA_DIR / 'genie.db'}", alias="DB_URL")

    @property
    def breeze_login_url(self) -> str:
        return f"https://api.icicidirect.com/apiuser/login?api_key={self.breeze_api_key}"

    @property
    def breeze_ready(self) -> bool:
        return bool(self.breeze_api_key and self.breeze_api_secret)


@lru_cache
def get_settings() -> Settings:
    for d in (DATA_DIR, CACHE_DIR, SEED_DIR):
        d.mkdir(parents=True, exist_ok=True)
    return Settings()
