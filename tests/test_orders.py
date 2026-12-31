import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app

ORDER = dict(customer_id=1, origin="Kraków", destination="Opole",
             service_type="Palety", pickup_on="2027-01-08", delivery_on="2027-01-10")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "fleet.db")) as c:
        c.auth = ("operator", "test-only")
        for name, nip in [("Firma A", "1234563218"), ("Firma B", "9876543210")]:
            assert c.post("/customers", json={"name": name, "nip": nip}).status_code == 201
        yield c


def test_new_order(client):
    result = client.post("/orders", json=dict(ORDER, origin=" Kraków ", status="wykonane"))
    assert result.status_code == 201
    assert result.json() == dict(ORDER, id=1, status="nowe")


def test_same_day(client):
    data = dict(ORDER, delivery_on=ORDER["pickup_on"])
    assert client.post("/orders", json=data).status_code == 201


@pytest.mark.parametrize("changes, code", [
    ({"customer_id": 99}, 404),
    ({"delivery_on": "2027-01-07"}, 422),
    ({"pickup_on": "2027-02-31"}, 422),
    ({"origin": " "}, 422),
    ({"destination": ""}, 422),
    ({"service_type": "   "}, 422),
])
def test_bad_order(client, changes, code):
    assert client.post("/orders", json=dict(ORDER, **changes)).status_code == code
    assert client.get("/orders").json() == []


def test_filter_by_customer(client):
    for i in [1, 2, 1]:
        assert client.post("/orders", json=dict(ORDER, customer_id=i)).status_code == 201
    assert [o["id"] for o in client.get("/orders?customer_id=1").json()] == [3, 1]
    assert [o["id"] for o in client.get("/orders?customer_id=2").json()] == [2]


def test_persistence(client, tmp_path):
    client.post("/orders", json=ORDER)
    with TestClient(create_app(tmp_path / "fleet.db")) as reopened:
        reopened.auth = client.auth
        assert reopened.get("/orders").json() == [dict(ORDER, id=1, status="nowe")]
        assert len(reopened.get("/customers").json()) == 2


def test_login_required(client):
    assert client.get("/orders", auth=None).status_code == 401
    assert client.post("/orders", json=ORDER, auth=None).status_code == 401
