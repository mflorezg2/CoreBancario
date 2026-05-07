class CoreBankingError(Exception):
    """Base para errores controlados del core bancario."""


class RuleViolationError(CoreBankingError):
    def __init__(self, rule_code: str, detail: str):
        super().__init__(detail)
        self.rule_code = rule_code
        self.detail = detail


class IdempotencyConflict(CoreBankingError):
    """Se lanza cuando la referencia ya existe y la operación debe ser idempotente."""