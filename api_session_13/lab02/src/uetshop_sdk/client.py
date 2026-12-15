from time import sleep
from typing import Any, Optional, TypedDict, cast
from urllib.parse import quote

import requests


class PricingTier(TypedDict):
    quota: Optional[int]
    overage_usd_per_1000_calls: float


class Pricing(TypedDict):
    v: str
    tiers: dict[str, PricingTier]


class Usage(TypedDict):
    v: str
    cid: str
    tier: str
    calls: int
    billable_calls: int
    cost_usd: float


class APIError(Exception):
    def __init__(self, code: str, message: str, status: Optional[int] = None):
        self.code = code
        self.status = status
        self.message = message
        prefix = f"HTTP {status} " if status is not None else ""
        super().__init__(f"{prefix}{code}: {message}")


class UetShopClient:
    def __init__(
        self,
        api_key: str,
        base: str = "http://127.0.0.1:5001",
        retries: int = 3,
        timeout: float = 10,
    ):
        if not api_key.startswith(("sk_test_", "sk_live_")) or len(api_key) == 8:
            raise ValueError("API key must start with sk_test_ or sk_live_ and include a token.")
        if retries < 0 or timeout <= 0:
            raise ValueError("retries must be non-negative and timeout must be positive.")
        self.base = base.rstrip("/")
        self.retries = retries
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["Authorization"] = f"Bearer {api_key}"

    def pricing(self) -> Pricing:
        return cast(Pricing, self._get("/api/v1/pricing"))

    def usage(self, cid: str, tier: str = "free") -> Usage:
        return cast(Usage, self._get(f"/api/v1/usage/{quote(cid, safe='')}", {"tier": tier}))

    def close(self) -> None:
        self.session.close()

    def _get(self, path: str, params: Optional[dict[str, str]] = None) -> dict[str, Any]:
        for attempt in range(self.retries + 1):
            try:
                response = self.session.get(f"{self.base}{path}", params=params, timeout=self.timeout)
            except requests.RequestException as error:
                raise APIError("request_failed", str(error)) from error

            status = response.status_code
            if attempt == self.retries or (status != 429 and not 500 <= status < 600):
                break
            sleep(2**attempt)

        try:
            body = response.json()
        except requests.exceptions.JSONDecodeError:
            body = None

        if 200 <= status < 300:
            if isinstance(body, dict):
                return body
            raise APIError("invalid_response", "Expected a JSON object.", status)

        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            raise APIError(error.get("code", "http_error"), error.get("message", f"HTTP {status}"), status)
        raise APIError("http_error", f"HTTP {status}", status)
