# Core Bancario Simulado

Guía paso a paso para implementar un API de core bancario (depósitos, retiros y transferencias) usando FastAPI, SQLAlchemy y PostgreSQL.

## 1. Checklist de Instalación

- **Python 3.11+**  
  ```bash
  python3 --version
  ```
- **pip / virtualenv**  
  ```bash
  python3 -m venv .venv
  source .venv/bin/activate
  python -m pip --version
  ```
- **PostgreSQL 14+**  
  ```bash
  psql --version
  createdb core_bank
  ```
- **Git (opcional)**  
  ```bash
  git --version
  ```
- **Docker (opcional)**  
  ```bash
  docker --version
  docker compose version
  ```
- **Instalar dependencias del proyecto**  
  ```bash
  python -m pip install --upgrade pip
  pip install -r requirements.txt
  pip show fastapi sqlalchemy alembic psycopg
  ```

## 2. Estructura del Proyecto

```
app/
  api/
    routes/
      accounts.py
      customers.py
      transactions.py
    __init__.py
    dependencies.py
  core/
    config.py
    enums.py
    exceptions.py
    __init__.py
  db/
    base.py
    session.py
    __init__.py
  models/
    account.py
    customer.py
    transaction.py
    transaction_entry.py
    __init__.py
  repositories/
    account_repository.py
    customer_repository.py
    transaction_repository.py
    __init__.py
  schemas/
    account.py
    customer.py
    transaction.py
    transaction_entry.py
    __init__.py
  services/
    account_service.py
    transaction_rules.py
    transaction_service.py
    __init__.py
  main.py
alembic/
  versions/
  env.py
  script.py.mako
.env.example
requirements.txt
README.md
tests/
  unit/
  integration/
```

## 3. Configuración y Variables de Entorno

1. Copia `.env.example` a `.env` y ajusta valores.
2. Variables principales:
   - `DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/core_bank`
   - `MAX_PER_TRANSACTION=2500000`
   - `MIN_PER_TRANSACTION=1`
   - `DAILY_AMOUNT_LIMIT=5552000`
   - `DAILY_TXN_LIMIT=15`

## 4. Migraciones con Alembic

1. Inicializar (ya reflejado en repo):
   ```bash
   alembic init alembic
   ```
2. Ajustar `alembic.ini` y `alembic/env.py` para usar la URL de la configuración.
3. Crear migración inicial:
   ```bash
   alembic revision -m "create core tables"
   ```
4. Editar `alembic/versions/<id>_create_core_tables.py` con las tablas `customers`, `accounts`, `transactions`, `transaction_entries`.
5. Ejecutar:
   ```bash
   alembic upgrade head
   ```

## 5. Modelado con SQLAlchemy

- Usar `UUID(as_uuid=True)` con `default=uuid.uuid4`.
- Usar `Numeric(18, 2)` para importes (`Decimal`).
- Configurar el contexto decimal en el arranque (`from decimal import getcontext; getcontext().prec = 28`) y desactivar el uso de floats en validaciones para evitar errores de redondeo.
- Enums para estados (`ACTIVE`, `FROZEN`, etc.).
- `Transaction` debe incluir `reason` cuando se rechace.
- `TransactionEntry` guarda `balance_before` y `balance_after`.

## 6. Servicios y Reglas del Core

`TransactionService` debe:

1. Crear `Transaction` con estado `REQUESTED`.
2. Validar reglas (ver tabla más abajo).
3. Si falla, marcar `REJECTED` y `reason` sin crear entries.
4. Si pasa, ejecutar dentro de transacción DB:
   - Actualizar saldos (`apply_debit`/`apply_credit`).
   - Generar `TransactionEntry` con balances.
   - Marcar `Transaction` como `POSTED` y `posted_at`.

### Reglas

| Regla | Descripción | Implementación sugerida |
|-------|-------------|--------------------------|
|1|Saldo suficiente|`validate_withdrawable_balance` usa `SELECT ... FOR UPDATE`|
|2|Máximo por transacción|Compara `amount` con `settings.max_per_transaction`|
|3|Mínimo por transacción|Compara contra `settings.min_per_transaction`|
|4|Límite diario monto|Suma montos `POSTED` del día por cuenta (withdraw/transfer)|
|5|Límite diario número|Cuenta transacciones `TRANSFER` del día|
|6|Cliente/cuenta activos|Valida `customer.status` y `account.status`|
|7|Moneda consistente|Comparar `transaction.currency` con `account.currency`|
|8|Idempotencia|Consulta por `reference`; retorna existente|
|9|Atomicidad|Usar `with session.begin()` al procesar transferencias|
|10|Auditoría|Guardar `reason` y `TransactionEntry` solo si se postea|

## 7. Endpoints Mínimos

1. `POST /customers`
2. `POST /accounts`
3. `GET /accounts/{account_number}`
4. `POST /transactions/deposit`
5. `POST /transactions/withdraw`
6. `POST /transactions/transfer`
7. `GET /transactions/{reference}`
8. `GET /accounts/{account_number}/ledger?date=YYYY-MM-DD`

Los endpoints deben usar esquemas Pydantic (`schemas/`) y repositorios para operaciones con la base de datos.

## 8. Plan de Pruebas

- **Pytest** con fixtures de sesión transaccional.
- Casos felices para depósito, retiro y transferencia.
- Casos negativos cubriendo cada regla (monto máximo, saldo insuficiente, etc.).
- Prueba de idempotencia (misma `reference`).
- Prueba de concurrencia simulada (dos retiros simultáneos) usando `asyncio.gather` o hilos.
- Pruebas manuales con HTTPie:
  ```bash
  uvicorn app.main:app --reload
  http POST :8000/customers full_name="Ana" document_number="123" status="ACTIVE"
  http POST :8000/accounts customer_id=<uuid> currency="COP"
  http POST :8000/transactions/deposit account_number=... amount:=100000 reference="ref-1" currency="COP"
  http GET :8000/accounts/<account_number>
  http GET :8000/transactions/ref-1
  http GET :8000/accounts/<account_number>/ledger date==2026-02-11
  ```

## 9. Checklist Core Funcional

- [ ] Dependencias instaladas
- [ ] `.env` configurado y base creada
- [ ] Migraciones Alembic aplicadas
- [ ] Modelos SQLAlchemy definidos
- [ ] Servicios con reglas y auditoría
- [ ] Endpoints expuestos y probados
- [ ] Idempotencia verificada
- [ ] Pytest/HTTPie cubrieron casos felices y reglas
- [ ] Documentación OpenAPI revisada con `/docs`

## 10. Próximos pasos sugeridos

1. Implementar repositorios/servicios siguiendo esta guía.
2. Desarrollar pruebas unitarias e integraciones.
3. Automatizar pipeline (CI) para lint/tests.
