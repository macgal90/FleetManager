import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app

CAR = {"plate": "KR12345", "vin": "1" * 17}
DRIVER = {"name": "Jan Testowy", "employee_no": "K-1"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "edit.db")) as c:
        c.auth = ("operator", "test-only")
        c.post("/vehicles", json=CAR)
        c.post("/drivers", json=DRIVER)
        yield c


def test_edit_vehicle(client):
    data = {"plate": "kr 98765", "vin": "2" * 17}
    result = client.put("/vehicles/1", json=data)
    assert result.status_code == 200
    assert client.get("/vehicles").json() == [
        {"id": 1, "plate": "KR98765", "vin": "2" * 17}
    ]


def test_edit_driver(client):
    data = {"name": "Anna  Nowak", "employee_no": "k-2"}
    assert client.put("/drivers/1", json=data).status_code == 200
    assert client.get("/drivers").json() == [
        {"id": 1, "name": "Anna Nowak", "employee_no": "K-2"}
    ]


@pytest.mark.parametrize("endpoint,other,change,reason", [
    ("vehicles", {"plate": "KR22222", "vin": "2"*17}, {"plate": "KR22222", "vin": "3"*17}, "rejestracyjny"),
    ("vehicles", {"plate": "KR22222", "vin": "2"*17}, dict(CAR, vin="2"*17), "VIN"),
    ("drivers", dict(DRIVER, employee_no="K-2"), {"name": "Anna Nowak", "employee_no": "k-2"}, "numerem"),
])
def test_conflict(client, endpoint, other, change, reason):
    url = "/" + endpoint
    assert client.post(url, json=other).status_code == 201
    before = client.get(url).json()
    result = client.put(url + "/1", json=change)
    assert result.status_code == 409
    assert reason in result.json()["detail"]
    assert client.get(url).json() == before


@pytest.mark.parametrize("url,data", [("/vehicles/", CAR), ("/drivers/", DRIVER)])
def test_missing_record(client, url, data):
    assert client.put(url + "99", json=data).status_code == 404


def test_invalid_vin(client):
    assert client.put("/vehicles/1", json=dict(CAR, vin="123")).status_code == 422
    assert client.get("/vehicles").json()[0]["vin"] == CAR["vin"]


def test_login_required(client):
    assert client.put("/drivers/1", json=DRIVER, auth=None).status_code == 401
