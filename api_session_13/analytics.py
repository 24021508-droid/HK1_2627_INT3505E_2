import sqlite3
from datetime import datetime, timedelta, timezone
from time import perf_counter

from flask import g, request

from db import get_db


BUSINESS_TZ = timezone(timedelta(hours=7))


def install_analytics(app):
    @app.before_request
    def start_request():
        g.started = perf_counter()
        g.request_time = datetime.now(BUSINESS_TZ)

    @app.after_request
    def record_event(response):
        if not request.path.startswith("/api/v1/") or request.path.startswith("/api/v1/admin/"):
            return response

        latency_ms = (perf_counter() - g.started) * 1000
        try:
            with get_db() as db:
                db.execute(
                    """INSERT INTO api_events
                       (requested_at, account_id, method, endpoint, status, latency_ms, had_due_batches)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (
                        int(g.request_time.timestamp()),
                        g.get("account_id"),
                        request.method,
                        request.url_rule.rule if request.url_rule else "unmatched",
                        response.status_code,
                        latency_ms,
                        int(g.get("had_due_batches", False) and response.status_code == 200),
                    ),
                )
        except sqlite3.Error:
            # A telemetry write can fail after the API has already committed a batch.
            app.logger.exception("Could not record API analytics event")
        return response


def collect_metrics():
    now = g.request_time
    end = int(now.timestamp())
    start_30d = int((now - timedelta(days=30)).timestamp())
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    start_7d = int((midnight - timedelta(days=6)).timestamp())

    with get_db() as db:
        db.execute("BEGIN")
        statuses = dict(db.execute(
            """SELECT status, COUNT(*) FROM api_events
               WHERE requested_at BETWEEN ? AND ? GROUP BY status""",
            (start_30d, end),
        ).fetchall())
        active_accounts = db.execute(
            """SELECT COUNT(DISTINCT account_id) FROM api_events
               WHERE requested_at BETWEEN ? AND ? AND status BETWEEN 200 AND 299
                 AND method IN ('GET', 'POST')""",
            (start_30d, end),
        ).fetchone()[0]
        endpoints = db.execute(
            """SELECT method, endpoint, COUNT(*) AS requests,
                      ROUND(AVG(latency_ms), 2) AS avg_latency_ms
               FROM api_events WHERE requested_at BETWEEN ? AND ?
               GROUP BY method, endpoint ORDER BY method, endpoint""",
            (start_30d, end),
        ).fetchall()
        accounts_with_due_batches = db.execute(
            """SELECT COUNT(*) FROM (
                   SELECT account_id FROM api_events
                   WHERE requested_at BETWEEN ? AND ? AND had_due_batches = 1
                     AND account_id IS NOT NULL
                   GROUP BY account_id
                   HAVING COUNT(DISTINCT DATE(requested_at, 'unixepoch', '+7 hours')) >= 2
               )""",
            (start_7d, end),
        ).fetchone()[0]

    total = sum(statuses.values())
    server_errors = sum(count for status, count in statuses.items() if status >= 500)
    return {
        "requests_30d": total,
        "active_accounts_30d": active_accounts,
        "requests_by_status_30d": {str(status): count for status, count in statuses.items()},
        "server_error_rate_30d": server_errors / total if total else 0.0,
        "by_endpoint_30d": [dict(row) for row in endpoints],
        "accounts_with_due_batches_7d": accounts_with_due_batches,
    }
