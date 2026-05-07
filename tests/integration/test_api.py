"""Tests de integración de los endpoints HTTP usando FastAPI TestClient."""
from __future__ import annotations

from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client() -> TestClient:
    return TestClient(app)


@pytest.mark.integration
class TestHealth:
    def test_health_returns_ok(self, client):
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


@pytest.mark.integration
class TestOpenAPI:
    def test_openapi_schema_available(self, client):
        response = client.get("/openapi.json")
        assert response.status_code == 200
        schema = response.json()
        assert "paths" in schema

    def test_critical_endpoints_registered(self, client):
        response = client.get("/openapi.json")
        paths = response.json()["paths"]
        assert "/health" in paths
        assert "/blockchain/mint" in paths
        assert "/blockchain/burn" in paths
        assert "/webhooks/whatsapp" in paths


@pytest.mark.integration
class TestMintEndpointValidation:
    def test_mint_with_invalid_address_returns_400(self, client):
        response = client.post(
            "/blockchain/mint",
            json={"wallet_address": "0xINVALID", "amount": "100"},
        )
        assert response.status_code == 400
        assert "inválida" in response.json()["detail"].lower()

    def test_mint_with_missing_amount_returns_422(self, client):
        response = client.post(
            "/blockchain/mint",
            json={"wallet_address": "0x6BE0A08beb0D619e53804Bc77e9f5D814326c10a"},
        )
        assert response.status_code == 422  # Pydantic validation


@pytest.mark.integration
class TestWebhookEndpoint:
    def test_webhook_responds_to_unknown_phone_gracefully(self, client):
        response = client.post(
            "/webhooks/whatsapp",
            data={"From": "whatsapp:+573000000000", "Body": "saldo"},
        )
        # Debe responder 200 incluso si el número no está registrado
        # (la lógica de error la maneja el bot internamente)
        assert response.status_code == 200
        assert "<Response" in response.text

    def test_webhook_requires_from_field(self, client):
        response = client.post(
            "/webhooks/whatsapp",
            data={"Body": "saldo"},
        )
        assert response.status_code == 422  # Falta campo requerido

    def test_webhook_accepts_empty_body(self, client):
        response = client.post(
            "/webhooks/whatsapp",
            data={"From": "whatsapp:+573000000000", "Body": ""},
        )
        assert response.status_code == 200


@pytest.mark.integration
class TestBalanceEndpoint:
    def test_unknown_customer_returns_404(self, client):
        fake_uuid = "00000000-0000-0000-0000-000000000000"
        response = client.get(f"/blockchain/balance/{fake_uuid}")
        assert response.status_code == 404

    def test_invalid_uuid_returns_422(self, client):
        response = client.get("/blockchain/balance/not-a-uuid")
        assert response.status_code == 422
