import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "test.db")) as c:
        c.auth = ("operator", "test-only")
        yield c


def test_normalized_vehicle(client):
    data = {"plate": " kr 12345 ", "vin": "wvwzzz1jzxw000001"}
    response = client.post("/vehicles", json=data)
    assert response.status_code == 201
    assert response.json()["plate"] == "KR12345"
    assert response.json()["vin"] == data["vin"].upper()


@pytest.mark.parametrize("letter", ["I", "O", "Q"])
def test_invalid_vin(client, letter):
    data = {"plate": "KR12345", "vin": "1" * 16 + letter}
    response = client.post("/vehicles", json=data)
    assert response.status_code == 422
    assert "VIN" in response.json()["detail"]
    assert client.get("/vehicles").json() == []


def test_duplicates(client):
    data = {"plate": "KR12345", "vin": "1" * 17}
    client.post("/vehicles", json=data)
    plate = client.post("/vehicles", json=dict(data, plate="kr 12345", vin="2" * 17))
    vin = client.post("/vehicles", json=dict(data, plate="KR67890"))
    assert plate.status_code == vin.status_code == 409
    assert "rejestracyjny" in plate.json()["detail"]
    assert "VIN" in vin.json()["detail"]


def test_driver(client):
    data = {"name": "  Łukasz   Nowak-Kowalski ", "employee_no": "k-21"}
    response = client.post("/drivers", json=data)
    assert response.status_code == 201
    assert response.json()["name"] == "Łukasz Nowak-Kowalski"
    assert response.json()["employee_no"] == "K-21"


@pytest.mark.parametrize("name,number", [("Jan123", "D1"), ("Jan Testowy", "---")])
def test_bad_driver(client, name, number):
    response = client.post("/drivers", json={"name": name, "employee_no": number})
    assert response.status_code == 422
    assert client.get("/drivers").json() == []
