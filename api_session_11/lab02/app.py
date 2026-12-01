import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from threading import Lock
from uuid import UUID, uuid4

import jwt
from flask import Flask, g, request
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_talisman import Talisman
from werkzeug.security import check_password_hash, generate_password_hash

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
Talisman(app, force_https=True, content_security_policy={"default-src": "'none'"})
limiter = Limiter(
    get_remote_address, app=app, default_limits=["120 per minute"],
    storage_uri="memory://", headers_enabled=True,
)
secret = secrets.token_hex(32)
users = {
    "student@example.test": generate_password_hash(os.environ["LAB_PASSWORD"]),
}
author_ids = {"student@example.test": "b87aadf9-101f-4ed8-96f6-07f398d07ee2"}
dummy_hash = generate_password_hash(secrets.token_hex(16))
refresh_tokens = {}
posts = {}
lock = Lock()
issuer = "social-api"


@app.errorhandler(429)
def too_many_requests(error):
    return {"error": "rate_limit_exceeded"}, 429


def json_object(required):
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or set(body) != set(required):
        return None
    if any(not isinstance(body[key], str) for key in required):
        return None
    return body


def issue_tokens(email):
    now = datetime.now(timezone.utc)
    access = jwt.encode(
        {"iss": issuer, "aud": "posts-api", "sub": email, "iat": now,
         "exp": now + timedelta(minutes=15), "scopes": ["read:posts", "write:posts"]},
        secret, algorithm="HS256",
    )
    refresh = secrets.token_urlsafe(32)
    with lock:
        expired = [key for key, (_, expiry) in refresh_tokens.items() if expiry <= now]
        for key in expired:
            del refresh_tokens[key]
        refresh_tokens[refresh] = (email, now + timedelta(days=7))
    return {"accessToken": access, "refreshToken": refresh, "expiresIn": 900}


@app.post("/auth/login")
@limiter.limit("5 per minute")
def login():
    body = json_object({"email", "password"})
    if not body or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", body["email"]):
        return {"error": "invalid_login_input"}, 400
    if len(body["email"]) > 254 or not 1 <= len(body["password"]) <= 128:
        return {"error": "invalid_login_input"}, 400
    email = body["email"].lower()
    password_ok = check_password_hash(users.get(email, dummy_hash), body["password"])
    if not password_ok or email not in users:
        return {"error": "invalid_credentials"}, 401
    return issue_tokens(email)


@app.post("/auth/refresh")
@limiter.limit("20 per minute")
def refresh():
    body = json_object({"refreshToken"})
    if not body or not re.fullmatch(r"[A-Za-z0-9_-]{43}", body["refreshToken"]):
        return {"error": "invalid_refresh_input"}, 400
    with lock:
        session = refresh_tokens.pop(body["refreshToken"], None)
    if not session or session[1] <= datetime.now(timezone.utc):
        return {"error": "invalid_refresh_token"}, 401
    return issue_tokens(session[0])


@app.before_request
def authorize_posts():
    if request.endpoint not in {"post_collection", "post_item"}:
        return
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    try:
        if scheme.lower() != "bearer" or not token:
            raise jwt.InvalidTokenError()
        claims = jwt.decode(
            token, secret, algorithms=["HS256"], issuer=issuer, audience="posts-api",
            options={"require": ["exp", "iat", "sub", "scopes"]},
        )
    except jwt.InvalidTokenError:
        return {"error": "invalid_access_token"}, 401, {"WWW-Authenticate": "Bearer"}
    scope = "read:posts" if request.method in {"GET", "HEAD"} else "write:posts"
    if scope not in claims["scopes"]:
        return {"error": "insufficient_scope"}, 403
    g.author_id = author_ids[claims["sub"]]


def content_from_request():
    body = json_object({"content"})
    if body and 1 <= len(body["content"].strip()) <= 1000:
        return body["content"].strip()
    return None


@app.route("/posts", methods=["GET", "POST"])
def post_collection():
    if request.method in {"GET", "HEAD"}:
        with lock:
            return [post for post in posts.values() if post["authorId"] == g.author_id]
    content = content_from_request()
    if content is None:
        return {"error": "invalid_content"}, 400
    post_id = str(uuid4())
    post = {"id": post_id, "content": content, "authorId": g.author_id}
    with lock:
        posts[post_id] = post
    return post, 201, {"Location": f"/posts/{post_id}"}


@app.route("/posts/<uuid:post_id>", methods=["GET", "PUT", "DELETE"])
def post_item(post_id: UUID):
    key = str(post_id)
    with lock:
        post = posts.get(key)
        if post is None:
            return {"error": "post_not_found"}, 404
        if post["authorId"] != g.author_id:
            return {"error": "forbidden"}, 403
        if request.method == "DELETE":
            del posts[key]
            return "", 204
        if request.method == "PUT":
            content = content_from_request()
            if content is None:
                return {"error": "invalid_content"}, 400
            post = {**post, "content": content}
            posts[key] = post
        return post


if __name__ == "__main__":
    tls_port = int(os.environ.get("LAB_TLS_PORT", "5443"))
    app.run(host="127.0.0.1", port=tls_port, ssl_context="adhoc")
