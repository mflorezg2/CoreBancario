from app.core.exceptions import CoreBankingError


class BlockchainError(CoreBankingError):
    """Base para errores de interacción con la blockchain."""


class InvalidAddress(BlockchainError):
    """La dirección no es una address Ethereum válida."""


class InsufficientGas(BlockchainError):
    """La wallet tesorería no tiene suficiente ETH para pagar el gas."""


class TxRevert(BlockchainError):
    """El smart contract revirtió la transacción."""


class TxTimeout(BlockchainError):
    """La transacción no fue confirmada dentro del timeout configurado."""


class RpcUnavailable(BlockchainError):
    """No se pudo conectar al proveedor RPC (Alchemy/Sepolia)."""
