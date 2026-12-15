import json
import os
import re
from datetime import date, timezone
from hmac import compare_digest
from pathlib import Path
from uuid import uuid4

from flask import Flask, abort, g, request, url_for
from flask_limiter import Limiter
from werkzeug.exceptions import HTTPException

from analytics import collect_metrics, install_analytics
from db import get_db, init_db


PREFIX = "/api/v1"
DUE_SOON_DAYS = 7
CODE = re.compile(r"[A-Za-z0-9_.-]{1,64}")
KEY = re.compile(r"[!-~]{1,128}")
BATCH_FIELDS = ("location_code", "sku", "lot_code", "expires_on", "quantity_received")
BATCH_COLUMNS = "id, location_code, sku, lot_code, expires_on, quantity_received, created_at"


def parse_date(value, field):
    if isinstance(value, str):
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() == value:
                return parsed
        except ValueError:
            pass
    abort(400, f"{field} must be a valid date in YYYY-MM-DD format.")


def read_as_of():
    value = request.args.get("as_of")
    return g.request_time.date() if value is None else parse_date(value, "as_of")


def read_int_arg(field, default, minimum, maximum):
    message = f"{field} must be an integer from {minimum} to {maximum}."
    try:
        value = int(request.args.get(field, default))
    except ValueError:
        abort(400, message)
    if not minimum <= value <= maximum:
        abort(400, message)
    return value


def validate_code(value, field):
    if not isinstance(value, str) or not CODE.fullmatch(value):
        abort(400, f"{field} must contain 1 to 64 characters from A-Z, a-z, 0-9, _, . and -.")


def serialize_batch(row, as_of):
    batch = dict(row)
    days = (date.fromisoformat(batch["expires_on"]) - as_of).days
    if days < 0:
        status = "expired"
    elif days <= DUE_SOON_DAYS:
        status = "due_soon"
    else:
        status = "upcoming"
    return {**batch, "days_to_expiry": days, "status": status}


def read_credentials(config):
    keys = config["API_KEYS"]
    if isinstance(keys, str):
        try:
            keys = json.loads(keys)
        except ValueError:
            raise ValueError("STOCKEXPIRY_API_KEYS must be a JSON object.") from None
    if not isinstance(keys, dict) or not keys or any(
        not isinstance(account, str) or not CODE.fullmatch(account)
        or not isinstance(key, str) or not KEY.fullmatch(key)
        for account, key in keys.items()
    ):
        raise ValueError("STOCKEXPIRY_API_KEYS must map account IDs to printable API keys.")
    admin_key = config["ADMIN_KEY"]
    if not isinstance(admin_key, str) or not KEY.fullmatch(admin_key):
        raise ValueError("Set STOCKEXPIRY_ADMIN_KEY to a printable API key.")
    if len({admin_key, *keys.values()}) != len(keys) + 1:
        raise ValueError("Every account and the admin must have a distinct API key.")
    return {account: key.encode() for account, key in keys.items()}, admin_key.encode()


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.getenv("STOCKEXPIRY_DB") or Path(app.instance_path) / "stockexpiry.sqlite3",
        API_KEYS=os.getenv("STOCKEXPIRY_API_KEYS", "{}"),
        ADMIN_KEY=os.getenv("STOCKEXPIRY_ADMIN_KEY"),
        API_RATE_LIMIT=os.getenv("STOCKEXPIRY_RATE_LIMIT", "60 per minute"),
        MAX_CONTENT_LENGTH=16 * 1024,
    )
    if config is not None:
        app.config.update(config)
    account_keys, admin_key = read_credentials(app.config)
    init_db(app)
    install_analytics(app)

    @app.before_request
    def authorize():
        if not request.path.startswith(f"{PREFIX}/"):
            return
        supplied_key = request.headers.get("X-API-Key", "").encode()
        is_admin = compare_digest(supplied_key, admin_key)
        if request.endpoint == "admin_metrics" and is_admin:
            g.rate_limit_key = "admin"
            return

        for account, key in account_keys.items():
            if compare_digest(supplied_key, key):
                if request.endpoint == "admin_metrics":
                    abort(403, "Use the admin API key for metrics.")
                g.account_id = account
                g.rate_limit_key = f"account:{account}"
                return
        abort(401, "Provide a valid X-API-Key for this endpoint.")

    Limiter(
        lambda: g.get("rate_limit_key", "public"),
        app=app,
        application_limits=[app.config["API_RATE_LIMIT"]],
        storage_uri="memory://",
        headers_enabled=True,
        retry_after="delta-seconds",
    )

    @app.after_request
    def disable_api_caching(response):
        if request.path.startswith(f"{PREFIX}/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def json_error(error):
        response = error.get_response()
        response.set_data(app.json.dumps({
            "error": {"code": error.name.lower().replace(" ", "_"), "message": error.description},
        }))
        response.content_type = "application/json"
        if error.code == 401:
            response.headers["WWW-Authenticate"] = 'ApiKey realm="StockExpiry"'
        return response

    @app.get(f"{PREFIX}/batches")
    def list_batches():
        as_of = read_as_of()
        limit = read_int_arg("limit", 25, 1, 100)
        offset = read_int_arg("offset", 0, 0, 2**63 - 1)
        status = request.args.get("status")
        location = request.args.get("location_code")

        first_day = as_of.isoformat()
        last_day = date.fromordinal(min(as_of.toordinal() + DUE_SOON_DAYS, date.max.toordinal())).isoformat()
        filters = {
            "expired": ("expires_on < ?", (first_day,)),
            "due_soon": ("expires_on BETWEEN ? AND ?", (first_day, last_day)),
            "upcoming": ("expires_on > ?", (last_day,)),
        }
        conditions = ["account_id = ?"]
        params = [g.account_id]
        if status is not None:
            if status not in filters:
                abort(400, "status must be expired, due_soon or upcoming.")
            condition, dates = filters[status]
            conditions.append(condition)
            params.extend(dates)
        if location is not None:
            validate_code(location, "location_code")
            conditions.append("location_code = ?")
            params.append(location)

        where = " AND ".join(conditions)
        rows = get_db().execute(
            f"""SELECT {BATCH_COLUMNS} FROM batches WHERE {where}
                ORDER BY expires_on, id LIMIT ? OFFSET ?""",
            (*params, limit + 1, offset),
        ).fetchall()
        g.had_due_batches = (
            request.method == "GET" and status == "due_soon" and bool(rows)
            and as_of == g.request_time.date()
        )
        return {
            "data": [serialize_batch(row, as_of) for row in rows[:limit]],
            "meta": {"as_of": first_day, "next_offset": offset + limit if len(rows) > limit else None},
        }

    @app.post(f"{PREFIX}/batches")
    def create_batch():
        payload = request.get_json()
        if not isinstance(payload, dict) or set(payload) != set(BATCH_FIELDS):
            abort(400, f"Expected exactly these JSON fields: {', '.join(BATCH_FIELDS)}.")
        for field in ("location_code", "sku", "lot_code"):
            validate_code(payload[field], field)
        parse_date(payload["expires_on"], "expires_on")
        quantity = payload["quantity_received"]
        if type(quantity) is not int or not 1 <= quantity <= 1_000_000:
            abort(400, "quantity_received must be an integer from 1 to 1000000.")

        batch_id = str(uuid4())
        created_at = g.request_time.astimezone(timezone.utc).isoformat(timespec="seconds")
        with get_db() as db:
            row = db.execute(
                f"""INSERT INTO batches (account_id, {BATCH_COLUMNS})
                    VALUES (:account_id, :id, :location_code, :sku, :lot_code,
                            :expires_on, :quantity_received, :created_at)
                    ON CONFLICT (account_id, location_code, sku, lot_code) DO NOTHING
                    RETURNING {BATCH_COLUMNS}""",
                {**payload, "account_id": g.account_id, "id": batch_id, "created_at": created_at},
            ).fetchone()
        if row is None:
            abort(409, "A batch with this location, SKU and lot code already exists.")
        as_of = g.request_time.date()
        body = {"data": serialize_batch(row, as_of), "meta": {"as_of": as_of.isoformat()}}
        return body, 201, {"Location": url_for("get_batch", batch_id=batch_id)}

    @app.get(f"{PREFIX}/batches/<uuid:batch_id>")
    def get_batch(batch_id):
        as_of = read_as_of()
        row = get_db().execute(
            f"SELECT {BATCH_COLUMNS} FROM batches WHERE account_id = ? AND id = ?",
            (g.account_id, str(batch_id)),
        ).fetchone()
        if row is None:
            abort(404, "Batch not found.")
        return {"data": serialize_batch(row, as_of), "meta": {"as_of": as_of.isoformat()}}

    @app.get(f"{PREFIX}/admin/metrics")
    def admin_metrics():
        return collect_metrics()

    return app


if __name__ == "__main__":
    create_app().run()
