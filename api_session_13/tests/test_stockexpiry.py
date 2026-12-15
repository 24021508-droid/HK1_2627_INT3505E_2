from datetime import datetime, timedelta

import pytest

import analytics
from app import create_app


BATCHES = "/api/v1/batches"
METRICS = "/api/v1/admin/metrics"
CUSTOMER = {"X-API-Key": "test-stock-key"}
OTHER_CUSTOMER = {"X-API-Key": "test-other-key"}
ADMIN = {"X-API-Key": "test-admin-key"}


@pytest.fixture
def config(tmp_path):
    return {
        "TESTING": True,
        "DATABASE": tmp_path / "stockexpiry.sqlite3",
        "API_KEYS": {"shop-a": CUSTOMER["X-API-Key"], "shop-b": OTHER_CUSTOMER["X-API-Key"]},
        "ADMIN_KEY": ADMIN["X-API-Key"],
        "API_RATE_LIMIT": "60 per minute",
    }


@pytest.fixture
def client(config):
    return create_app(config).test_client()


def batch_payload(**changes):
    return {
        "location_code": "HN1",
        "sku": "MILK",
        "lot_code": "L01",
        "expires_on": "2026-12-18",
        "quantity_received": 24,
        **changes,
    }


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "invalid"}])
def test_missing_or_wrong_api_key(client, headers):
    response = client.get(BATCHES, headers=headers)
    assert response.status_code == 401
    assert response.json["error"]["code"] == "unauthorized"
    assert response.headers["WWW-Authenticate"] == 'ApiKey realm="StockExpiry"'


def test_create_list_and_read_after_restarting(config, client):
    response = client.post(BATCHES, headers=CUSTOMER, json=batch_payload())
    assert response.status_code == 201
    assert response.headers["X-RateLimit-Remaining"] == "59"
    batch_id = response.json["data"]["id"]
    assert response.headers["Location"] == f"{BATCHES}/{batch_id}"

    reopened = create_app(config).test_client()
    item = reopened.get(f"{BATCHES}/{batch_id}?as_of=2026-12-15", headers=CUSTOMER)
    assert item.status_code == 200
    assert item.json["data"] == {
        **batch_payload(),
        "id": batch_id,
        "created_at": response.json["data"]["created_at"],
        "days_to_expiry": 3,
        "status": "due_soon",
    }
    page = reopened.get(f"{BATCHES}?as_of=2026-12-15", headers=CUSTOMER)
    assert page.status_code == 200
    assert page.json == {"data": [item.json["data"]], "meta": {"as_of": "2026-12-15", "next_offset": None}}
    assert reopened.get(METRICS, headers=ADMIN).json["requests_30d"] == 3


def test_filter_order_and_paginate_by_expiry(client):
    for code, expiry, location in [
        ("NEXT", "2026-12-23", "HN1"),
        ("WEEK", "2026-12-22", "HN1"),
        ("PAST", "2026-12-14", "HN1"),
        ("TODAY", "2026-12-15", "HN1"),
        ("OTHER-STORE", "2026-12-16", "HN2"),
    ]:
        payload = batch_payload(lot_code=code, expires_on=expiry, location_code=location)
        assert client.post(BATCHES, headers=CUSTOMER, json=payload).status_code == 201

    base = f"{BATCHES}?as_of=2026-12-15&location_code=HN1"
    items = client.get(base, headers=CUSTOMER).json["data"]
    assert [(item["lot_code"], item["status"], item["days_to_expiry"]) for item in items] == [
        ("PAST", "expired", -1),
        ("TODAY", "due_soon", 0),
        ("WEEK", "due_soon", 7),
        ("NEXT", "upcoming", 8),
    ]
    first = client.get(f"{base}&status=due_soon&limit=1", headers=CUSTOMER).json
    second = client.get(f"{base}&status=due_soon&limit=1&offset=1", headers=CUSTOMER).json
    assert first["data"] == [items[1]]
    assert first["meta"]["next_offset"] == 1
    assert second["data"] == [items[2]]
    assert second["meta"]["next_offset"] is None
    for status, item in [("expired", items[0]), ("upcoming", items[3])]:
        assert client.get(f"{base}&status={status}", headers=CUSTOMER).json["data"] == [item]


def test_duplicate_batch_and_isolation_between_accounts(client):
    original = client.post(BATCHES, headers=CUSTOMER, json=batch_payload())
    assert original.status_code == 201
    duplicate = client.post(BATCHES, headers=CUSTOMER, json=batch_payload(quantity_received=5))
    assert duplicate.status_code == 409

    location = original.headers["Location"]
    assert client.get(location, headers=CUSTOMER).json["data"]["quantity_received"] == 24
    assert client.get(location, headers=OTHER_CUSTOMER).status_code == 404
    assert client.get(BATCHES, headers=OTHER_CUSTOMER).json["data"] == []
    assert client.post(BATCHES, headers=OTHER_CUSTOMER, json=batch_payload()).status_code == 201


@pytest.mark.parametrize("changes", [
    {"expires_on": "2026-02-30"},
    {"expires_on": "20261218"},
    {"quantity_received": True},
    {"quantity_received": 0},
    {"sku": ""},
    {"extra_field": "unexpected"},
])
def test_invalid_batch_returns_400(client, changes):
    response = client.post(BATCHES, headers=CUSTOMER, json=batch_payload(**changes))
    assert response.status_code == 400
    assert response.json["error"]["code"] == "bad_request"


@pytest.mark.parametrize(("content_type", "status"), [("application/json", 400), ("text/plain", 415)])
def test_bad_body_returns_json_error(client, content_type, status):
    response = client.post(BATCHES, headers=CUSTOMER, data="{", content_type=content_type)
    assert response.status_code == status
    assert response.is_json


@pytest.mark.parametrize("query", ["status=unknown", "limit=101", "offset=-1", "as_of=2026-13-01"])
def test_invalid_list_query_returns_400(client, query):
    assert client.get(f"{BATCHES}?{query}", headers=CUSTOMER).status_code == 400


def test_limit_is_shared_by_account_across_routes(config):
    client = create_app({**config, "API_RATE_LIMIT": "2 per minute"}).test_client()
    created = client.post(BATCHES, headers=CUSTOMER, json=batch_payload())
    detail = client.get(created.headers["Location"], headers=CUSTOMER)
    blocked = client.get(BATCHES, headers=CUSTOMER)

    assert created.status_code == 201
    assert created.headers["X-RateLimit-Remaining"] == "1"
    assert detail.status_code == 200
    assert detail.headers["X-RateLimit-Remaining"] == "0"
    assert blocked.status_code == 429
    assert blocked.json["error"]["code"] == "too_many_requests"
    assert blocked.headers["X-RateLimit-Remaining"] == "0"
    assert int(blocked.headers["Retry-After"]) > 0
    assert client.get(BATCHES).status_code == 401
    assert client.get(BATCHES, headers=OTHER_CUSTOMER).status_code == 200

    stats = client.get(METRICS, headers=ADMIN).json
    assert stats["requests_by_status_30d"] == {"200": 2, "201": 1, "401": 1, "429": 1}
    assert stats["active_accounts_30d"] == 2
    assert stats["requests_30d"] == 5


def test_admin_key_required_for_metrics(client):
    assert client.get(METRICS).status_code == 401
    assert client.get(METRICS, headers=CUSTOMER).status_code == 403
    empty = client.get(METRICS, headers=ADMIN)
    assert empty.status_code == 200
    assert empty.json["requests_30d"] == 0
    assert empty.json["by_endpoint_30d"] == []


def test_north_star_counts_two_distinct_business_days(client, monkeypatch):
    class Clock(datetime):
        instant = datetime(2026, 12, 15, 23, 55, tzinfo=analytics.BUSINESS_TZ)

        @classmethod
        def now(cls, tz):
            return cls.instant.astimezone(tz)

    monkeypatch.setattr(analytics, "datetime", Clock)
    assert client.post(BATCHES, headers=CUSTOMER, json=batch_payload()).status_code == 201
    due = f"{BATCHES}?status=due_soon"
    for _ in range(2):
        assert client.get(due, headers=CUSTOMER).json["data"]
    assert client.get(METRICS, headers=ADMIN).json["accounts_with_due_batches_7d"] == 0

    Clock.instant += timedelta(minutes=10)
    assert client.get(f"{due}&as_of=2026-12-15", headers=CUSTOMER).json["data"]
    assert client.get(due, headers=OTHER_CUSTOMER).json["data"] == []
    assert client.get(METRICS, headers=ADMIN).json["accounts_with_due_batches_7d"] == 0
    assert client.get(due, headers=CUSTOMER).json["data"]
    stats = client.get(METRICS, headers=ADMIN).json
    assert stats["accounts_with_due_batches_7d"] == 1
    assert stats["requests_30d"] == 6
    assert stats["by_endpoint_30d"][0]["avg_latency_ms"] >= 0

    Clock.instant += timedelta(days=31)
    stats = client.get(METRICS, headers=ADMIN).json
    assert stats["accounts_with_due_batches_7d"] == stats["active_accounts_30d"] == stats["requests_30d"] == 0
