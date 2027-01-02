from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app

CREW = {"vehicle_id": 1, "driver_id": 1}


def status(client, value, number=1):
    return client.put(f"/orders/{number}/status", json={"status": value})


def assign(client, number=1):
    return client.put(f"/orders/{number}/assignment", json=CREW)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "fleet.db")) as c:
        c.auth = ("operator", "test-only")
        c.post("/vehicles", json={"plate": "KR101", "vin": "1"*17})
        c.post("/drivers", json={"name": "Jan Testowy", "employee_no": "D1"})
        c.post("/customers", json={"name": "Demo", "nip": "1234563218"})
        for city in ["Opole", "Katowice"]:
            data = dict(customer_id=1, origin="Kraków", destination=city,
                        service_type="Palety", pickup_on="2027-01-08", delivery_on="2027-01-10")
            assert c.post("/orders", json=data).status_code == 201
        yield c


def test_delivery(client, tmp_path):
    assert assign(client).status_code == 200
    for value in ["w realizacji", "wykonane"]:
        assert status(client, value).json()["status"] == value
        assert status(client, value).status_code == 200
    with TestClient(create_app(tmp_path / "fleet.db")) as reopened:
        reopened.auth = client.auth
        assert reopened.get("/assignments").json()[0]["status"] == "wykonane"
        assert reopened.get("/orders").json()[1]["status"] == "wykonane"


@pytest.mark.parametrize("value", ["w realizacji", "wykonane"])
def test_without_crew(client, value):
    assert status(client, value).status_code == 409
    assert client.get("/orders").json()[1]["status"] == "nowe"


def test_cancel_new(client):
    assert status(client, "anulowane").status_code == 200
    assert assign(client).status_code == 409
    assert client.get("/assignments").json() == []


def test_free_resources(client):
    assign(client)
    assert assign(client, 2).status_code == 409
    assert status(client, "anulowane").status_code == 200
    assert status(client, "anulowane").status_code == 200
    assert assign(client).status_code == 409
    assert assign(client, 2).status_code == 200
    rows = client.get("/assignments").json()
    assert [(r["order_id"], r["status"]) for r in rows] == [(2, "zaplanowane"), (1, "anulowane")]


def test_no_skipping(client):
    assign(client)
    assert status(client, "wykonane").status_code == 409


def test_active_cannot_be_cancelled(client):
    assign(client)
    status(client, "w realizacji")
    assert status(client, "anulowane").status_code == 409
    assert assign(client, 2).status_code == 409


def test_closed_order(client):
    assign(client)
    status(client, "w realizacji")
    status(client, "wykonane")
    assert status(client, "anulowane").status_code == 409
    assert status(client, "w realizacji").status_code == 409
    assert assign(client).status_code == 409


def test_parallel_start_cancel(client):
    assign(client)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda value: status(client, value).status_code,
                                ["w realizacji", "anulowane"]))
    assert sorted(results) == [200, 409]


def test_invalid_status(client):
    assert status(client, "zaplanowane").status_code == 422


def test_unknown_order(client):
    assert status(client, "anulowane", 999).status_code == 404


def test_auth(client):
    assert client.put("/orders/1/status", auth=None, json={"status": "anulowane"}).status_code == 401
