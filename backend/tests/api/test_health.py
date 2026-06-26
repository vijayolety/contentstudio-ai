"""
Integration tests for the /health endpoint.
Uses FastAPI TestClient; no database or Redis required.
"""
from __future__ import annotations


class TestHealthEndpoint:
    def test_health_returns_200(self, client):
        response = client.get("/api/v1/health")
        assert response.status_code == 200

    def test_health_response_is_json(self, client):
        response = client.get("/api/v1/health")
        assert response.headers["content-type"].startswith("application/json")

    def test_health_status_field_is_healthy(self, client):
        response = client.get("/api/v1/health")
        data = response.json()
        assert data["status"] == "healthy"

    def test_health_service_field_present(self, client):
        response = client.get("/api/v1/health")
        data = response.json()
        assert "service" in data

    def test_health_service_name_correct(self, client):
        response = client.get("/api/v1/health")
        data = response.json()
        assert data["service"] == "ai-content-studio-api"

    def test_health_no_auth_required(self, client):
        """Health endpoint must be publicly accessible without authentication."""
        # No Authorization header — should still return 200
        response = client.get("/api/v1/health", headers={})
        assert response.status_code == 200

    def test_wrong_method_returns_405(self, client):
        response = client.post("/api/v1/health")
        assert response.status_code == 405
