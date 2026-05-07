from fastapi import FastAPI

from app.api.routes import accounts, blockchain, customers, transactions, whatsapp
from app.whatsapp.webhook import router as whatsapp_webhook_router

app = FastAPI(title="Core Bancario Simulado", version="0.1.0")

app.include_router(customers.router)
app.include_router(accounts.router)
app.include_router(transactions.router)
app.include_router(blockchain.router)
app.include_router(whatsapp.router)
app.include_router(whatsapp_webhook_router)


@app.get("/health", tags=["health"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok"}
