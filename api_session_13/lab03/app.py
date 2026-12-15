import os
from pathlib import Path

from flask import g, request

from lab01.app import create_app as create_pricing_app

from .analytics import install_analytics


DEFAULT_DB = Path(__file__).parent / "instance" / "analytics.sqlite3"
DEMO_CUSTOMERS = {f"sk_test_uetshop_{cid}": cid for cid in ("c1", "c2", "c3")}


def create_app(database=None):
    db_path = Path(database or os.getenv("UETSHOP_ANALYTICS_DB") or DEFAULT_DB).resolve()
    app = create_pricing_app(db_path)
    install_analytics(app, db_path)

    @app.before_request
    def identify_customer():
        scheme, _, key = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() == "bearer":
            g.customer_id = DEMO_CUSTOMERS.get(key)

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


if __name__ == "__main__":
    create_app().run(port=5003)
