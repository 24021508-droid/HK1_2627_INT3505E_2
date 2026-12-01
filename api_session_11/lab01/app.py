from flask import Flask

app = Flask(__name__)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/v1/books")
def books():
    return [{"id": 1, "title": "Designing Data-Intensive Applications"}]
