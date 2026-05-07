from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class BlockchainSettings(BaseSettings):
    sepolia_rpc_url: str
    sepolia_chain_id: int = 11155111
    contract_address: str
    treasury_address: str
    treasury_private_key: str
    listener_poll_seconds: int = 12
    listener_start_block: int = 0
    listener_block_window: int = 10
    listener_max_windows_per_tick: int = 30
    tx_confirmation_timeout: int = 180

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore")


@lru_cache
def get_blockchain_settings() -> BlockchainSettings:
    return BlockchainSettings()
