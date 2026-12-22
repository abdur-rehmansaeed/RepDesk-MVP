from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app


def test_health_returns_status_name_and_version():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "name": settings.app_name,
        "version": settings.app_version,
    }
