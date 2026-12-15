import sqlite3
from contextlib import closing

import pytest

from lab01.app import create_app


@pytest.fixture
def db_path(tmp_path):
    return tmp_path / "usage.sqlite3"


@pytest.fixture
def client(db_path):
    return create_app(db_path).test_client()


def test_pricing_200(client):
    response = client.get("/api/v1/pricing")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "public, max-age=60"
    assert response.json["tiers"] == {
        "free": {"quota": 10_000, "overage_usd_per_1000_calls": 0.50},
        "pro": {"quota": 1_000_000, "overage_usd_per_1000_calls": 0.30},
        "ent": {"quota": None, "overage_usd_per_1000_calls": 0.10},
    }


def test_version_match(client):
    pricing = client.get("/api/v1/pricing")
    usage = client.get("/api/v1/usage/c1")
    assert pricing.headers["X-Pricing-Version"] == pricing.json["v"]
    assert usage.headers["X-Pricing-Version"] == usage.json["v"] == pricing.json["v"]


def test_free_zero(client):
    response = client.get("/api/v1/usage/c1?tier=free")
    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json["calls"] == 8_000
    assert response.json["billable_calls"] == response.json["cost_usd"] == 0


@pytest.mark.parametrize(
    ("cid", "tier", "billable", "cost"),
    [("c2", "free", 2_500, 1.25), ("c3", "pro", 205_000, 61.50), ("c3", "ent", 0, 0.0)],
)
def test_usage_cost(client, cid, tier, billable, cost):
    response = client.get(f"/api/v1/usage/{cid}?tier={tier}")
    assert response.status_code == 200
    assert response.json["billable_calls"] == billable
    assert response.json["cost_usd"] == cost


@pytest.mark.parametrize(
    ("url", "status", "code"),
    [
        ("/api/v1/usage/c1?tier=invalid", 400, "invalid_tier"),
        ("/api/v1/usage/unknown", 404, "customer_not_found"),
    ],
)
def test_usage_errors_are_uncached(client, url, status, code):
    response = client.get(url)
    assert response.status_code == status
    assert response.json["error"]["code"] == code
    assert response.headers["Cache-Control"] == "no-store"


def test_usage_reads_database_and_preserves_counter_after_restart(client, db_path):
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute("UPDATE customer_usage SET calls = ? WHERE customer_id = ?", (10_005, "c1"))

    for api in (client, create_app(db_path).test_client()):
        response = api.get("/api/v1/usage/c1")
        assert response.json["calls"] == 10_005
        assert response.json["cost_usd"] == 0.0025
