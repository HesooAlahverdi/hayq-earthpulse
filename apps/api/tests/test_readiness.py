from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.db.session import get_db
from app.main import app


class _WorkingSession:
    def execute(self, *args: object, **kwargs: object) -> None:
        return None


class _BrokenSession:
    def execute(self, *args: object, **kwargs: object) -> None:
        raise SQLAlchemyError("simulated database failure")


def test_ready_when_database_is_reachable(client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: _WorkingSession()

    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ready", "database": "ok", "postgis": "ok"}


def test_ready_when_database_is_unreachable(client: TestClient) -> None:
    app.dependency_overrides[get_db] = lambda: _BrokenSession()

    response = client.get("/ready")

    assert response.status_code == 503
