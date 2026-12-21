from fastapi.testclient import TestClient

from proveit.main import app


def test_health_answers_ok_with_a_database(connection):
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_answers_503_without_a_database(monkeypatch):
    # Nothing listens on port 1, so the connection is refused at once.
    monkeypatch.setenv("DATABASE_URL", "postgresql://nobody@127.0.0.1:1/nothing")

    response = TestClient(app).get("/health")

    assert response.status_code == 503
    assert response.json() == {"detail": "database not reachable"}
