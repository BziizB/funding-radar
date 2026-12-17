import os

import httpx
import pytest

from funding_radar.client import OKXClient, OKXError, sanitize_no_proxy


def test_sanitize_no_proxy_drops_bracketed_ipv6_entries():
    assert sanitize_no_proxy(" localhost, [::1],example.org,::1, ") == "localhost,example.org,::1"


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
def test_client_sanitizes_proxy_environment_for_lifetime(name, monkeypatch):
    monkeypatch.setenv(name, "localhost,[::1]")
    original = os.environ[name]

    with OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(200))):
        assert os.environ[name] == "localhost"

    assert os.environ[name] == original


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
def test_client_close_restores_proxy_environment(name, monkeypatch):
    monkeypatch.setenv(name, "localhost,[::1]")
    client = OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(200)))
    try:
        assert os.environ[name] == "localhost"
    finally:
        client.close()
    assert os.environ[name] == "localhost,[::1]"

    monkeypatch.setenv(name, "example.org")
    client.close()
    assert os.environ[name] == "example.org"


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
def test_client_constructs_with_bracketed_ipv6_proxy_environment(name, monkeypatch):
    for proxy_name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(proxy_name, raising=False)
    for proxy_name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                       "http_proxy", "https_proxy", "all_proxy"):
        monkeypatch.setenv(proxy_name, "http://127.0.0.1:8080")
    monkeypatch.setenv(name, "localhost,[::1]")

    # Use the real transport so httpx parses environment proxy patterns.
    # Construction and close do not make any network requests.
    with OKXClient():
        assert os.environ[name] == "localhost"
    assert os.environ[name] == "localhost,[::1]"


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
def test_failed_construction_restores_proxy_environment(name, monkeypatch):
    monkeypatch.setenv(name, "localhost,[::1]")

    def invalid_client(**kwargs):
        assert os.environ[name] == "localhost"
        raise httpx.InvalidURL("invalid proxy")

    monkeypatch.setattr(httpx, "Client", invalid_client)
    with pytest.raises(httpx.InvalidURL, match="invalid proxy"):
        OKXClient()
    assert os.environ[name] == "localhost,[::1]"


@pytest.mark.parametrize("name", ["NO_PROXY", "no_proxy"])
def test_failed_close_restores_proxy_environment(name, monkeypatch):
    monkeypatch.setenv(name, "localhost,[::1]")

    client = OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(200)))

    def fail_close():
        assert os.environ[name] == "localhost"
        raise RuntimeError("client cleanup failed")
    monkeypatch.setattr(client._http, "close", fail_close)
    with pytest.raises(RuntimeError, match="client cleanup failed"):
        client.close()
    assert os.environ[name] == "localhost,[::1]"


def test_context_body_error_restores_proxy_environment(monkeypatch):
    monkeypatch.setenv("NO_PROXY", "localhost,[::1]")
    monkeypatch.delenv("no_proxy", raising=False)
    with pytest.raises(RuntimeError, match="body failed"):
        with OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(200))):
            assert os.environ["NO_PROXY"] == "localhost"
            assert "no_proxy" not in os.environ
            raise RuntimeError("body failed")
    assert os.environ["NO_PROXY"] == "localhost,[::1]"
    assert "no_proxy" not in os.environ


def test_funding_parsing_and_request(funding_payload):
    def handler(request):
        assert request.method == "GET"
        assert str(request.url) == "https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP"
        assert request.extensions["timeout"] == dict.fromkeys(("connect", "read", "write", "pool"), 15.0)
        assert "authorization" not in request.headers
        return httpx.Response(200, json=funding_payload)

    with OKXClient(transport=httpx.MockTransport(handler)) as client:
        assert client.funding_rate("BTC-USDT-SWAP") == 0.0001


def test_instruments_parsing(instruments_payload):
    def handler(request):
        assert str(request.url) == "https://www.okx.com/api/v5/public/instruments?instType=SWAP"
        return httpx.Response(200, json=instruments_payload)

    with OKXClient(transport=httpx.MockTransport(handler)) as client:
        assert client.instruments() == instruments_payload["data"]


@pytest.mark.parametrize("payload, message", [
    ({"code": "50011", "msg": "Rate limit reached", "data": []}, "50011.*Rate limit"),
    ([], "status code"), ({"data": []}, "status code"),
    ({"code": "0", "data": {}}, "invalid data"),
    ({"code": "0", "data": [None]}, "invalid data"),
    ({"code": "0", "data": []}, "no funding data"),
    ({"code": "0", "data": [{}]}, "invalid funding data"),
    ({"code": "0", "data": [{"fundingRate": "NaN"}]}, "invalid funding data"),
    ({"code": "0", "data": [{"instId": "ETH-USDT-SWAP", "fundingRate": "0.01"}]}, "mismatched"),
])
def test_bad_api_payloads(payload, message):
    with OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json=payload))) as client:
        with pytest.raises(OKXError, match=message):
            client.funding_rate("BTC-USDT-SWAP")


@pytest.mark.parametrize("status, body, message", [(503, "down", "HTTP 503"), (200, "oops", "invalid JSON")])
def test_http_and_json_errors(status, body, message):
    with OKXClient(transport=httpx.MockTransport(lambda request: httpx.Response(status, text=body))) as client:
        with pytest.raises(OKXError, match=message):
            client.instruments()


def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("timed out", request=request)

    with OKXClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(OKXError, match="ReadTimeout"):
            client.instruments()


def test_invalid_instrument():
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"code": "0", "data": [{}]}))
    with OKXClient(transport=transport) as client:
        with pytest.raises(OKXError, match="instId"):
            client.instruments()
