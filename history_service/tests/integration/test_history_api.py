"""Pruebas de integracion HTTP de la API REST de History Service."""

from __future__ import annotations

from fastapi.testclient import TestClient

from history_service.tests.conftest import FakeAuditClient


def test_health_endpoint_returns_healthy(api_client: TestClient) -> None:
    response = api_client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "history-service"
    assert body["status"] == "healthy"
    assert body["database"] == "connected"


def test_full_history_lifecycle_via_http(
    api_client: TestClient,
    fake_audit: FakeAuditClient,
    sample_timestamp: str,
) -> None:
    # 1. VM2 (Message Service) registra creacion
    create_resp = api_client.post(
        "/api/v1/history/entries",
        headers={"X-Service-Token": "msg-service-token"},
        json={
            "message_id": "msg-api-1",
            "conversation_id": "conv-1",
            "actor_id": "user-ari",
            "action": "CREATED",
            "new_content": "Mensaje original de prueba",
            "content_type": "TEXT",
            "is_encrypted": False,
            "occurred_at": sample_timestamp,
        },
    )
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["version_number"] == 1
    history_id = created["history_id"]

    # 2. VM2 registra modificacion del mismo mensaje
    edit_resp = api_client.post(
        "/api/v1/history/entries",
        headers={"X-Service-Token": "msg-service-token"},
        json={
            "message_id": "msg-api-1",
            "conversation_id": "conv-1",
            "actor_id": "user-ari",
            "action": "MODIFIED",
            "previous_content": "Mensaje original de prueba",
            "new_content": "Mensaje editado con exito",
            "content_type": "TEXT",
            "is_encrypted": False,
            "occurred_at": sample_timestamp,
        },
    )
    assert edit_resp.status_code == 201
    assert edit_resp.json()["version_number"] == 2

    # 3. VM1 consulta todas las versiones del mensaje
    versions_resp = api_client.get(
        "/api/v1/history/messages/msg-api-1/versions",
        headers={"Authorization": "Bearer user-token-ari"},
    )
    assert versions_resp.status_code == 200
    assert versions_resp.json()["total_versions"] == 2

    # 4. VM1 consulta historial paginado de la conversacion
    conv_resp = api_client.get(
        "/api/v1/history/conversations/conv-1?limit=10&offset=0",
        headers={"Authorization": "Bearer user-token-ari"},
    )
    assert conv_resp.status_code == 200
    assert conv_resp.json()["total"] == 2

    # 5. VM1 busca por palabra clave
    search_resp = api_client.get(
        "/api/v1/history/conversations/conv-1/search?keyword=editado",
        headers={"Authorization": "Bearer user-token-ari"},
    )
    assert search_resp.status_code == 200
    assert search_resp.json()["total"] == 1

    # 6. Usuario sin acceso a conv-1 recibe 403
    forbidden_resp = api_client.get(
        "/api/v1/history/conversations/conv-1",
        headers={"Authorization": "Bearer user-token-otro"},
    )
    assert forbidden_resp.status_code == 403

    # 7. Borrado logico por el autor
    delete_resp = api_client.delete(
        f"/api/v1/history/entries/{history_id}",
        headers={"Authorization": "Bearer user-token-ari"},
    )
    assert delete_resp.status_code == 204
    assert len(fake_audit.events) >= 5
