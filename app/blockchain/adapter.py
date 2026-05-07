import json
import logging
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any

from eth_account import Account as EthAccount
from web3 import Web3
from web3.exceptions import ContractLogicError, TimeExhausted, TransactionNotFound, Web3Exception

from app.blockchain.config import BlockchainSettings, get_blockchain_settings
from app.blockchain.exceptions import (
    BlockchainError,
    InsufficientGas,
    InvalidAddress,
    RpcUnavailable,
    TxRevert,
    TxTimeout,
)

logger = logging.getLogger(__name__)

_ABI_PATH = Path(__file__).parent / "contract_abi.json"
_DECIMALS_FACTOR = Decimal(10) ** 18


def _load_abi() -> list[dict[str, Any]]:
    with _ABI_PATH.open("r", encoding="utf-8") as fh:
        artifact = json.load(fh)
    return artifact["abi"]


def to_token_units(amount: Decimal) -> int:
    """Convierte un importe humano (Decimal) a unidades mínimas del token (10^18)."""
    return int((amount * _DECIMALS_FACTOR).to_integral_value())


def from_token_units(raw: int) -> Decimal:
    """Convierte unidades mínimas del token a importe humano (Decimal)."""
    return Decimal(raw) / _DECIMALS_FACTOR


class BlockchainAdapter:
    """Adapter sincrónico sobre web3.py para interactuar con PesoToken."""

    def __init__(self, settings: BlockchainSettings | None = None) -> None:
        self._settings = settings or get_blockchain_settings()
        self._w3 = Web3(Web3.HTTPProvider(self._settings.sepolia_rpc_url))
        if not self._w3.is_connected():
            raise RpcUnavailable(f"No se pudo conectar al RPC {self._settings.sepolia_rpc_url}")

        self._abi = _load_abi()
        self._contract_address = Web3.to_checksum_address(self._settings.contract_address)
        self._contract = self._w3.eth.contract(address=self._contract_address, abi=self._abi)

        self._treasury_account = EthAccount.from_key(self._settings.treasury_private_key)
        self._treasury_address = Web3.to_checksum_address(self._settings.treasury_address)
        if self._treasury_account.address.lower() != self._treasury_address.lower():
            raise BlockchainError(
                "TREASURY_PRIVATE_KEY no corresponde a TREASURY_ADDRESS configurada"
            )

    @property
    def w3(self) -> Web3:
        return self._w3

    @property
    def contract(self):  # type: ignore[no-untyped-def]
        return self._contract

    @property
    def contract_address(self) -> str:
        return self._contract_address

    @staticmethod
    def normalize_address(address: str) -> str:
        try:
            return Web3.to_checksum_address(address)
        except (ValueError, TypeError) as exc:
            raise InvalidAddress(f"Dirección inválida: {address}") from exc

    def get_balance(self, address: str) -> Decimal:
        checksum = self.normalize_address(address)
        try:
            raw = self._contract.functions.balanceOf(checksum).call()
        except Web3Exception as exc:
            raise BlockchainError(f"Error consultando balance: {exc}") from exc
        return from_token_units(raw)

    def get_total_supply(self) -> Decimal:
        try:
            raw = self._contract.functions.totalSupply().call()
        except Web3Exception as exc:
            raise BlockchainError(f"Error consultando totalSupply: {exc}") from exc
        return from_token_units(raw)

    def mint(self, user_address: str, amount: Decimal) -> dict[str, Any]:
        to_checksum = self.normalize_address(user_address)
        raw_amount = to_token_units(amount)
        fn = self._contract.functions.mint(to_checksum, raw_amount)
        return self._send_and_confirm(fn, op="mint", extra={"to": to_checksum, "amount": str(amount)})

    def burn(self, user_address: str, amount: Decimal) -> dict[str, Any]:
        from_checksum = self.normalize_address(user_address)
        raw_amount = to_token_units(amount)
        fn = self._contract.functions.burn(from_checksum, raw_amount)
        return self._send_and_confirm(fn, op="burn", extra={"from": from_checksum, "amount": str(amount)})

    def _send_and_confirm(self, fn, *, op: str, extra: dict[str, Any]) -> dict[str, Any]:
        try:
            nonce = self._w3.eth.get_transaction_count(self._treasury_address, "pending")
            gas_price = self._w3.eth.gas_price
            tx = fn.build_transaction(
                {
                    "chainId": self._settings.sepolia_chain_id,
                    "from": self._treasury_address,
                    "nonce": nonce,
                    "gasPrice": gas_price,
                }
            )
            try:
                tx["gas"] = int(self._w3.eth.estimate_gas(tx) * 1.2)
            except ContractLogicError as exc:
                raise TxRevert(f"{op} revertido por el contrato: {exc}") from exc

            signed = self._treasury_account.sign_transaction(tx)
            raw_tx = getattr(signed, "raw_transaction", None) or getattr(signed, "rawTransaction")
            tx_hash = self._w3.eth.send_raw_transaction(raw_tx)
            logger.info("blockchain.%s enviada tx=%s %s", op, tx_hash.hex(), extra)

            receipt = self._w3.eth.wait_for_transaction_receipt(
                tx_hash, timeout=self._settings.tx_confirmation_timeout
            )
            if receipt.status != 1:
                raise TxRevert(f"{op} falló on-chain tx={tx_hash.hex()}")

            return {
                "tx_hash": tx_hash.hex(),
                "block_number": receipt.blockNumber,
                "gas_used": receipt.gasUsed,
                "status": receipt.status,
                **extra,
            }
        except TimeExhausted as exc:
            raise TxTimeout(f"{op} no confirmó en {self._settings.tx_confirmation_timeout}s") from exc
        except (TransactionNotFound, TxRevert, InvalidAddress):
            raise
        except ValueError as exc:
            msg = str(exc).lower()
            if "insufficient funds" in msg or "intrinsic gas" in msg:
                raise InsufficientGas(str(exc)) from exc
            raise BlockchainError(f"{op} falló: {exc}") from exc
        except Web3Exception as exc:
            raise BlockchainError(f"{op} falló: {exc}") from exc


@lru_cache
def get_adapter() -> BlockchainAdapter:
    """Singleton del adaptador para reutilizar la conexión Web3."""
    return BlockchainAdapter()
