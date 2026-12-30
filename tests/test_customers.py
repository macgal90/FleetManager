import pytest
from fastapi.testclient import TestClient

from fleetmanager.web import create_app

COMPANY = {"name": "  Firma   Demo ", "nip": "123-456-32-18"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("FM_ADMIN_PASSWORD", "test-only")
    with TestClient(create_app(tmp_path / "fleet.db")) as c:
        c.auth = ("operator", "test-only")
        yield c


def test_add_customer(client):
    assert client.post("/customers", json=COMPANY).status_code == 201
    assert client.get("/customers").json() == [
        {"id": 1, "name": "Firma Demo", "nip": "1234563218"}
    ]


def test_duplicate(client):
    client.post("/customers", json=COMPANY)
    data = {"name": "Druga firma", "nip": "1234563218"}
    assert client.post("/customers", json=data).status_code == 409
    assert len(client.get("/customers").json()) == 1


@pytest.mark.parametrize("nip", ["123", "1234563219", "0000000000", "123456321X"])
def test_bad_nip(client, nip):
    data = dict(COMPANY, nip=nip)
    assert client.post("/customers", json=data).status_code == 422
    assert not client.get("/customers").json()


def test_blank_name(client):
    assert client.post("/customers", json=dict(COMPANY, name="  ")).status_code == 422


def test_edit_customer(client):
    client.post("/customers", json=COMPANY)
    data = dict(COMPANY, name="Nowa nazwa")
    assert client.put("/customers/1", json=data).status_code == 200
    assert client.get("/customers").json()[0]["name"] == "Nowa nazwa"
    assert client.put("/customers/99", json=data).status_code == 404


def test_edit_conflict(client):
    client.post("/customers", json=COMPANY)
    other = {"name": "Firma B", "nip": "9876543210"}
    assert client.post("/customers", json=other).status_code == 201
    assert client.put("/customers/2", json=COMPANY).status_code == 409
    assert client.get("/customers").json()[1] == dict(other, id=2)


def test_customer_access(client):
    assert client.get("/customers", auth=None).status_code == 401
    assert client.post("/customers", json=COMPANY, auth=None).status_code == 401
