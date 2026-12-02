"""The web app's pages and API respond."""
import pytest
from fastapi.testclient import TestClient

from paytrace.web.server import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.mark.parametrize("path", ["/", "/investigate", "/protect", "/cases", "/history"])
def test_pages_load(client, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "PayTrace" in r.text


def test_meta_and_demo_cases(client):
    assert client.get("/api/meta").status_code == 200
    assert len(client.get("/api/cases").json()) == 15


def test_investigate_api(client):
    r = client.get("/api/investigate", params={"q": "TXN111728"})
    assert r.status_code == 200
    assert r.json()["type"] == "report"


def test_receipt_api(client):
    r = client.post("/api/protect/receipt", json={"text": "Amount: $10.00\nRef No: NOPE"})
    assert r.status_code == 200
    assert r.json()["verdict"]["code"] not in ("real", "real_short")
