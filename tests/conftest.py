"""Representative OKX payloads and a network-free client factory."""

import httpx
import pytest

from funding_radar import cli
from funding_radar.client import OKXClient


@pytest.fixture
def instruments_payload():
    return {"code": "0", "msg": "", "data": [
        {"instId": "BTC-USDT-SWAP", "instType": "SWAP"},
        {"instId": "ETH-USDT-SWAP", "instType": "SWAP"},
        {"instId": "SOL-USDT-SWAP", "instType": "SWAP"},
        {"instId": "BTC-USD-SWAP", "instType": "SWAP"},
        {"instId": "BTC-USDT-261225", "instType": "FUTURES"},
    ]}


@pytest.fixture
def funding_payload():
    return {"code": "0", "msg": "", "data": [
        {"instId": "BTC-USDT-SWAP", "fundingRate": "0.0001"}
    ]}


@pytest.fixture
def mock_okx(monkeypatch, instruments_payload):
    def install(*, failures=(), fatal=False, all_fail=False):
        requests = []
        values = {"BTC-USDT-SWAP": "0.0001", "ETH-USDT-SWAP": "-0.001", "SOL-USDT-SWAP": "0.0005"}

        def handler(request):
            requests.append(request)
            if request.url.path.endswith("/instruments"):
                assert request.url.params["instType"] == "SWAP"
                if fatal:
                    return httpx.Response(503)
                return httpx.Response(200, json=instruments_payload)
            assert request.url.path == "/api/v5/public/funding-rate"
            inst_id = request.url.params["instId"]
            if all_fail or inst_id in failures:
                return httpx.Response(200, json={"code": "50011", "msg": "Rate limit reached", "data": []})
            return httpx.Response(200, json={"code": "0", "msg": "", "data": [
                {"instId": inst_id, "fundingRate": values[inst_id]}
            ]})

        monkeypatch.setattr(cli, "OKXClient", lambda: OKXClient(transport=httpx.MockTransport(handler)))
        return requests

    return install
