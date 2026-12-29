import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "test.db")) as c:
        c.auth = ("operator", "test-only")
        yield c


def test_access(client):
    assert client.get("/vehicles", auth=None).status_code == 401


def test_vehicle(client):
    data = {"plate": "KR12345", "vin": "WVWZZZ1JZXW000001"}
    assert client.post("/vehicles", json=data).status_code == 201
    assert client.post("/vehicles", json=data).status_code == 409
    assert client.get("/vehicles").json() == [{"id": 1, **data}]


def test_short_vin(client):
    assert client.post("/vehicles", json={"plate": "KR123", "vin": "123"}).status_code == 422


def test_driver(client):
    data = {"name": "Jan Testowy", "employee_no": "D1"}
    assert client.post("/drivers", json=data).status_code == 201
    assert client.post("/drivers", json=data).status_code == 409
    assert client.get("/drivers").json()[0]["name"] == data["name"]
