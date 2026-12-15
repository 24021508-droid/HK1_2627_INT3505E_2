import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone

from lab03 import analytics
from lab03.app import create_app


METRICS = "/api/v1/admin/metrics"
PRICING = "/api/v1/pricing"
C1 = {"Authorization": "Bearer sk_test_uetshop_c1"}
C2 = {"Authorization": "Bearer sk_test_uetshop_c2"}
C3 = {"Authorization": "Bearer sk_test_uetshop_c3"}


def test_metrics_count_calls_and_unique_customers(tmp_path):
    database = tmp_path / "events.sqlite3"
    client = create_app(database).test_client()
    assert client.get(METRICS).json == {
        "today_calls": 0,
        "calls_30d": 0,
        "api_mau_30d": 0,
        "avg_latency_ms_30d": 0.0,
    }

    assert client.get(PRICING, headers=C1).status_code == 200
    assert client.get("/api/v1/usage/c2", headers=C1).status_code == 200
    assert client.get("/api/v1/usage/c2?tier=invalid", headers=C2).status_code == 400
    assert client.get(PRICING).status_code == 200
    assert client.get("/health", headers=C3).status_code == 200

    response = client.get(METRICS)
    assert response.headers["Cache-Control"] == "no-store"
    assert response.json["today_calls"] == response.json["calls_30d"] == 4
    assert response.json["api_mau_30d"] == 2
    assert response.json["avg_latency_ms_30d"] >= 0

    with closing(sqlite3.connect(database)) as db:
        events = db.execute(
            "SELECT customer_id, endpoint, status, latency_ms FROM api_events ORDER BY id"
        ).fetchall()
    assert [row[:3] for row in events] == [
        ("c1", PRICING, 200),
        ("c1", "/api/v1/usage/<cid>", 200),
        ("c2", "/api/v1/usage/<cid>", 400),
        (None, PRICING, 200),
    ]
    assert all(row[3] >= 0 for row in events)


def test_today_uses_vietnam_midnight_and_mau_uses_30_days(tmp_path, monkeypatch):
    now = datetime(2026, 12, 15, 17, 1, tzinfo=timezone.utc)
    midnight = now - timedelta(minutes=1)
    instant = now
    monkeypatch.setattr(analytics, "utc_now", lambda: instant)
    database = tmp_path / "events.sqlite3"
    client = create_app(database).test_client()

    for instant, headers in (
        (now - timedelta(days=30, seconds=1), C1),
        (now - timedelta(days=30), C2),
        (midnight - timedelta(seconds=1), C3),
        (midnight, C2),
    ):
        assert client.get(PRICING, headers=headers).status_code == 200

    instant = now
    reopened = create_app(database).test_client()
    metrics = reopened.get(METRICS).json
    assert metrics["today_calls"] == 1
    assert metrics["calls_30d"] == 3
    assert metrics["api_mau_30d"] == 2
