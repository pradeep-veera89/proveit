from fastapi.testclient import TestClient

from proveit.main import app


def test_health_answers_ok():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
