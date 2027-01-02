from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app

CREW = {"vehicle_id": 1, "driver_id": 1}


def order(client, start=8, end=10):
    data = dict(customer_id=1, origin="Kraków", destination="Opole",
                service_type="Palety", pickup_on=f"2027-01-{start:02}",
                delivery_on=f"2027-01-{end:02}")
    return client.post("/orders", json=data).json()["id"]


def assign(client, number, **changes):
    return client.put(f"/orders/{number}/assignment", json=dict(CREW, **changes))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "fleet.db")) as c:
        c.auth = ("operator", "test-only")
        for i in [1, 2]:
            c.post("/vehicles", json=dict(plate=f"KR10{i}", vin=str(i)*17))
            c.post("/drivers", json=dict(name="Jan Demo", employee_no=str(i)))
        c.post("/customers", json={"name": "Demo", "nip": "1234563218"})
        assert order(c) == 1
        yield c


def test_history(client, tmp_path):
    assert assign(client, 1).status_code == 200
    with TestClient(create_app(tmp_path / "fleet.db")) as reopened:
        reopened.auth = client.auth
        assert reopened.get("/orders").json()[0]["status"] == "zaplanowane"
        row, = reopened.get("/assignments").json()
        assert (row["order_id"], row["plate"], row["employee_no"]) == (1, "KR101", "1")
        assert (row["start_date"], row["end_date"]) == ("2027-01-08", "2027-01-10")


@pytest.mark.parametrize("change", [{"vehicle_id": 99}, {"driver_id": 99}])
def test_bad_resource(client, change):
    assert assign(client, 1, **change).status_code == 404
    assert client.get("/orders").json()[0]["status"] == "nowe"
    assert client.get("/assignments").json() == []


def test_missing_order(client):
    assert assign(client, 99).status_code == 404


def test_repeat(client):
    first = assign(client, 1)
    assert first.status_code == 200
    assert assign(client, 1).json() == first.json()
    assert assign(client, 1, driver_id=2).status_code == 409
    assert len(client.get("/assignments").json()) == 1


@pytest.mark.parametrize("start,end", [(7, 8), (9, 9), (10, 12), (7, 11)])
@pytest.mark.parametrize("change,reason", [({"driver_id": 2}, "Pojazd"),
                                           ({"vehicle_id": 2}, "Kierowca")])
def test_conflict(client, start, end, change, reason):
    assert assign(client, 1).status_code == 200
    other = order(client, start, end)
    response = assign(client, other, **change)
    assert response.status_code == 409
    assert reason in response.json()["detail"]
    assert client.get("/orders").json()[0]["status"] == "nowe"
    assert assign(client, other, vehicle_id=2, driver_id=2).status_code == 200


def test_next_day(client):
    assert assign(client, 1).status_code == 200
    assert assign(client, order(client, 11, 12)).status_code == 200


def test_parallel(client):
    ids = [1, order(client)]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda i: assign(client, i).status_code, ids))
    assert sorted(results) == [200, 409]
    assert len(client.get("/assignments").json()) == 1


def test_auth(client):
    assert client.get("/assignments", auth=None).status_code == 401
    assert client.put("/orders/1/assignment", json=CREW, auth=None).status_code == 401
