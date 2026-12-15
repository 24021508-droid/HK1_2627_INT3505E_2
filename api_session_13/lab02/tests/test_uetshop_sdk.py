import json
from unittest.mock import Mock

import pytest
from requests import Response

from uetshop_sdk import APIError, UetShopClient


@pytest.fixture
def client():
    sdk = UetShopClient("sk_test_uetshop_c1", timeout=3)
    yield sdk
    sdk.close()


def reply(status, body):
    response = Response()
    response.status_code = status
    response._content = json.dumps(body).encode() if isinstance(body, dict) else body.encode()
    return response


def test_wrapper_supplies_paths_parameters_key_and_timeout(client, monkeypatch):
    pricing = {"v": "2026-08-31", "tiers": {"free": {"quota": 10_000, "overage_usd_per_1000_calls": 0.50}}}
    usage = {"v": "2026-08-31", "cid": "c2", "tier": "free", "calls": 12_500, "billable_calls": 2_500, "cost_usd": 1.25}
    get = Mock(side_effect=[reply(200, pricing), reply(200, usage)])
    monkeypatch.setattr(client.session, "get", get)

    assert client.pricing() == pricing
    get.assert_called_once_with("http://127.0.0.1:5001/api/v1/pricing", params=None, timeout=3)
    assert client.usage("c2") == usage
    get.assert_called_with("http://127.0.0.1:5001/api/v1/usage/c2", params={"tier": "free"}, timeout=3)
    assert client.session.headers["Authorization"] == "Bearer sk_test_uetshop_c1"


def test_retries_429_and_503_with_backoff(client, monkeypatch):
    get = Mock(side_effect=[reply(429, "{}"), reply(503, "Unavailable"), reply(200, {"tiers": {}})])
    wait = Mock()
    monkeypatch.setattr(client.session, "get", get)
    monkeypatch.setattr("uetshop_sdk.client.sleep", wait)

    assert client.pricing()["tiers"] == {}
    assert get.call_count == 3
    assert [call.args[0] for call in wait.call_args_list] == [1, 2]


@pytest.mark.parametrize("status", [400, 401, 404, 413])
def test_other_4xx_raise_api_error_without_retry(client, monkeypatch, status):
    get = Mock(return_value=reply(status, {"error": {"code": "bad_call", "message": "Check arguments."}}))
    wait = Mock()
    monkeypatch.setattr(client.session, "get", get)
    monkeypatch.setattr("uetshop_sdk.client.sleep", wait)

    with pytest.raises(APIError) as caught:
        client.usage("c2", tier="invalid")
    assert (caught.value.status, caught.value.code, caught.value.message) == (status, "bad_call", "Check arguments.")
    get.assert_called_once()
    wait.assert_not_called()


def test_retry_exhaustion_preserves_http_status(client, monkeypatch):
    get = Mock(return_value=reply(502, "<html>Bad Gateway</html>"))
    wait = Mock()
    monkeypatch.setattr(client.session, "get", get)
    monkeypatch.setattr("uetshop_sdk.client.sleep", wait)

    with pytest.raises(APIError) as caught:
        client.pricing()
    assert caught.value.status == 502
    assert get.call_count == 4
    assert [call.args[0] for call in wait.call_args_list] == [1, 2, 4]
