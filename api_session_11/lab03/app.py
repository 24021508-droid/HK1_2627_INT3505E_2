from time import sleep

from flask import Flask
from prometheus_flask_exporter import PrometheusMetrics

app = Flask(__name__)
metrics = PrometheusMetrics(app, buckets=(0.01, 0.025, 0.05, 0.1, 0.2, 0.4, 1))


@app.get("/api/books")
def books():
    sleep(0.02)
    return [{"id": 1, "title": "Designing Data-Intensive Applications"}]


@app.get("/api/books/slow")
def slow_books():
    sleep(0.25)
    return books()


@app.get("/api/books/error")
def demo_error():
    sleep(0.04)
    return {"error": "demo_service_unavailable"}, 503
