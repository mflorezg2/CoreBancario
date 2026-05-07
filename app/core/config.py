from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict
from decimal import Decimal


class Settings(BaseSettings):
    database_url: str
    max_per_transaction: Decimal = Decimal("2500000")
    min_per_transaction: Decimal = Decimal("1")
    daily_amount_limit: Decimal = Decimal("5552000")
    daily_txn_limit: int = 15
    timezone: str = "America/Bogota"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")


@lru_cache
def get_settings() -> Settings:
    """Retorna configuración cacheada para evitar releer archivo en cada request."""
    return Settings()