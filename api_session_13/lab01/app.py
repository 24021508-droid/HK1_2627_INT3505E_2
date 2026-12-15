import os
import sqlite3
from contextlib import closing
from decimal import Decimal
from pathlib import Path

from flask import Flask, request


PRICING_VERSION = "2026-08-31"
# Quota and US cents per 1,000 calls above quota.
TIERS = {"free": (10_000, 50), "pro": (1_000_000, 30), "ent": (None, 10)}
DEMO_USAGE = {"c1": 8_000, "c2": 12_500, "c3": 1_205_000}
DEFAULT_DB = Path(__file__).parent / "instance" / "usage.sqlite3"


def create_app(database=None):
    app = Flask(__name__)
    db_path = Path(database or os.getenv("UETSHOP_USAGE_DB") or DEFAULT_DB)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as db, db:
        db.execute(
            """CREATE TABLE IF NOT EXISTS customer_usage (
                   customer_id TEXT PRIMARY KEY,
                   calls INTEGER NOT NULL CHECK (calls >= 0)
               )"""
        )
        db.executemany(
            """INSERT INTO customer_usage (customer_id, calls) VALUES (?, ?)
               ON CONFLICT (customer_id) DO NOTHING""",
            DEMO_USAGE.items(),
        )

    @app.get("/api/v1/pricing")
    def pricing():
        tiers = {
            name: {"quota": quota, "overage_usd_per_1000_calls": cents / 100}
            for name, (quota, cents) in TIERS.items()
        }
        return {"v": PRICING_VERSION, "tiers": tiers}, {
            "X-Pricing-Version": PRICING_VERSION,
            "Cache-Control": "public, max-age=60",
        }

    @app.get("/api/v1/usage/<cid>")
    def usage(cid):
        headers = {"X-Pricing-Version": PRICING_VERSION, "Cache-Control": "no-store"}
        tier = request.args.get("tier", "free")
        if tier not in TIERS:
            return {"error": {"code": "invalid_tier", "message": "Use free, pro or ent."}}, 400, headers

        with closing(sqlite3.connect(db_path)) as db:
            row = db.execute("SELECT calls FROM customer_usage WHERE customer_id = ?", (cid,)).fetchone()
        if row is None:
            return {"error": {"code": "customer_not_found", "message": "Customer not found."}}, 404, headers

        calls = row[0]
        quota, cents = TIERS[tier]
        billable_calls = max(0, calls - quota) if quota is not None else 0
        cost_usd = round(Decimal(billable_calls * cents) / 100_000, 4)
        return {
            "v": PRICING_VERSION,
            "cid": cid,
            "tier": tier,
            "calls": calls,
            "billable_calls": billable_calls,
            "cost_usd": float(cost_usd),
        }, headers

    return app


if __name__ == "__main__":
    create_app().run(port=5001)
