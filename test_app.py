import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine, select

import main
import worker


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Every test gets its own empty database
    engine = create_engine(f"sqlite:///{tmp_path}/test.db")
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(worker, "engine", engine)
    SQLModel.metadata.create_all(engine)
    return TestClient(main.app)


def add(client):
    body = {"name": "Shop", "url": "https://example.com"}
    return client.post("/monitors", json=body).json()["id"]


def save_check(monitor_id, error):
    with Session(worker.engine) as session:
        session.add(main.Check(monitor_id=monitor_id, error=error))
        session.commit()
        worker.update_incident(session, monitor_id)
        session.commit()


def incidents():
    with Session(worker.engine) as session:
        return session.exec(select(main.Incident)).all()


def test_invalid_url_is_rejected(client):
    response = client.post("/monitors", json={"name": "x", "url": "hello"})
    assert response.status_code == 422


def test_incident_opens_after_three_failures(client):
    monitor_id = add(client)
    save_check(monitor_id, "down")
    save_check(monitor_id, "down")
    assert incidents() == []
    save_check(monitor_id, "down")
    assert len(incidents()) == 1


def test_incident_resolves_on_recovery(client):
    monitor_id = add(client)
    for _ in range(3):
        save_check(monitor_id, "down")
    save_check(monitor_id, None)
    assert incidents()[0].resolved_at is not None


def test_delete_removes_monitor_and_history(client):
    monitor_id = add(client)
    for _ in range(3):
        save_check(monitor_id, "down")
    assert client.delete(f"/monitors/{monitor_id}").status_code == 204
    assert client.get("/monitors").json() == []
    assert incidents() == []
