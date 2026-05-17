"""Script de benchmark para el core bancario BankChain.

Mide la latencia de las operaciones del core y calcula el throughput secuencial,
para alimentar las métricas de rendimiento del documento de tesis.

Requisitos:
    - La API debe estar corriendo:  uvicorn app.main:app
    - PostgreSQL disponible y migrado.

Uso:
    python benchmark.py

Este benchmark mide la LATENCIA DEL BACKEND (core bancario). Los endpoints de
/transactions son operaciones de core: crean y validan registros en la base de
datos. NO ejecutan mint/burn on-chain ni esperan confirmacion en la blockchain;
la sincronizacion con la red ocurre por separado mediante el proceso listener.
Por lo tanto, el tiempo de confirmacion de la red Sepolia NO se mide aqui.

    * Seccion A: operaciones de lectura y alta de entidades.
    * Seccion B: operaciones transaccionales de escritura (deposito).
"""
from __future__ import annotations

import time
import uuid
from statistics import mean, median

import httpx

# --------------------------------------------------------------------------
# Configuracion
# --------------------------------------------------------------------------
BASE_URL = "http://127.0.0.1:8000"

N_CORE = 50        # iteraciones por cada operacion medida



# --------------------------------------------------------------------------
# Utilidades
# --------------------------------------------------------------------------
def _documento() -> str:
    """Genera un numero de documento unico."""
    return str(uuid.uuid4().int)[:12]


def _referencia() -> str:
    """Genera una referencia de transaccion unica."""
    return f"bench-{uuid.uuid4().hex[:16]}"


def medir(operacion, n: int) -> list[float]:
    """Ejecuta `operacion` n veces y devuelve la lista de tiempos en milisegundos."""
    tiempos: list[float] = []
    for _ in range(n):
        inicio = time.perf_counter()
        operacion()
        tiempos.append((time.perf_counter() - inicio) * 1000)
    return tiempos


def reportar(nombre: str, tiempos: list[float]) -> None:
    """Imprime el resumen estadistico de una serie de mediciones."""
    print(
        f"  {nombre:<34} "
        f"promedio={mean(tiempos):8.1f} ms   "
        f"mediana={median(tiempos):8.1f} ms   "
        f"min={min(tiempos):8.1f} ms   "
        f"max={max(tiempos):8.1f} ms   "
        f"(n={len(tiempos)})"
    )


def _post(cliente: httpx.Client, ruta: str, datos: dict) -> httpx.Response:
    """POST que muestra el detalle del cuerpo de la respuesta si esta falla."""
    respuesta = cliente.post(ruta, json=datos)
    if respuesta.is_error:
        print(f"\n  ERROR {respuesta.status_code} en POST {ruta}")
        print(f"  Payload enviado: {datos}")
        print(f"  Detalle de la respuesta: {respuesta.text}\n")
        respuesta.raise_for_status()
    return respuesta


# --------------------------------------------------------------------------
# Benchmark
# --------------------------------------------------------------------------
def main() -> None:
    cliente = httpx.Client(base_url=BASE_URL, timeout=180.0)

    # Verificacion de disponibilidad del servicio
    try:
        salud = cliente.get("/health")
        salud.raise_for_status()
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: no se pudo contactar la API en {BASE_URL}.")
        print(f"       Asegurate de ejecutar 'uvicorn app.main:app' primero. ({exc})")
        return

    print("=" * 90)
    print("BENCHMARK DEL CORE BANCARIO - BankChain")
    print("=" * 90)

    # ----------------------------------------------------------------------
    # SECCION A - Operaciones de core puro (solo base de datos)
    # ----------------------------------------------------------------------
    print("\n[Seccion A] Operaciones del core (solo base de datos)\n")

    # A.1 - Registro de usuario (POST /customers)
    def crear_cliente() -> None:
        respuesta = cliente.post(
            "/customers",
            json={"full_name": "Benchmark User", "document_number": _documento()},
        )
        respuesta.raise_for_status()

    t_registro = medir(crear_cliente, N_CORE)
    reportar("Registro de usuario", t_registro)

    # Se crea un cliente base para las cuentas
    resp_cliente = cliente.post(
        "/customers",
        json={"full_name": "Benchmark Base", "document_number": _documento()},
    )
    resp_cliente.raise_for_status()
    customer_id = resp_cliente.json()["customer_id"]

    # A.2 - Creacion de cuenta (POST /accounts)
    numeros_cuenta: list[str] = []

    def crear_cuenta() -> None:
        respuesta = cliente.post(
            "/accounts",
            json={"customer_id": customer_id, "currency": "COP"},
        )
        respuesta.raise_for_status()
        numeros_cuenta.append(respuesta.json()["account_number"])

    t_cuenta = medir(crear_cuenta, N_CORE)
    reportar("Creacion de cuenta", t_cuenta)

    # A.3 - Consulta de cuenta (GET /accounts/{numero}) -> lectura "Fase 1 - DB"
    numero_cuenta = numeros_cuenta[0]

    def consultar_cuenta() -> None:
        respuesta = cliente.get(f"/accounts/{numero_cuenta}")
        respuesta.raise_for_status()

    t_consulta = medir(consultar_cuenta, N_CORE)
    reportar("Consulta de cuenta (lectura)", t_consulta)

    # A.4 - Throughput secuencial: consultas de cuenta encadenadas
    inicio = time.perf_counter()
    for _ in range(N_CORE):
        cliente.get(f"/accounts/{numero_cuenta}").raise_for_status()
    total_segundos = time.perf_counter() - inicio
    throughput = N_CORE / total_segundos
    print(f"\n  Throughput secuencial (lectura)    {throughput:8.1f} operaciones/segundo "
          f"({N_CORE} operaciones en {total_segundos:.2f} s)")

    # ----------------------------------------------------------------------
    # SECCION B - Operaciones transaccionales del core (escritura)
    # ----------------------------------------------------------------------
    print("\n[Seccion B] Operaciones transaccionales del core (escritura)\n")

    # Deposito via POST /transactions/deposit: crea una Transaction, valida las
    # reglas de negocio, genera el TransactionEntry y actualiza el saldo. Es una
    # operacion de core (base de datos); no ejecuta mint on-chain.
    def depositar() -> None:
        _post(
            cliente,
            "/transactions/deposit",
            {
                "account_number": numero_cuenta,
                "amount": "1000",
                "currency": "COP",
                "reference": _referencia(),
            },
        )

    t_deposito = medir(depositar, N_CORE)
    reportar("Deposito transaccional", t_deposito)

    cliente.close()
    print("\n" + "=" * 90)
    print("Fin del benchmark.")
    print("=" * 90)


if __name__ == "__main__":
    main()
