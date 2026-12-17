import pytest

from funding_radar.core import (
    DEFAULT_WATCHLIST, annualized_apr, filter_instruments, funding_record,
    is_extreme, parse_funding_rate, sort_rates,
)


@pytest.mark.parametrize("rate, expected", [(0.0001, 10.95), (-0.0001, -10.95), (0, 0)])
def test_apr_conversion(rate, expected):
    assert annualized_apr(rate) == pytest.approx(expected)


@pytest.mark.parametrize("apr, expected", [
    (29.99, False), (30, True), (30.01, True),
    (-29.99, False), (-30, True), (-30.01, True), (0, False),
])
def test_extreme_inclusive(apr, expected):
    assert is_extreme(apr) is expected


def test_custom_threshold():
    assert is_extreme(-10, 10)
    assert not is_extreme(9.99, 10)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf"), 1e308])
def test_nonfinite_apr_rejected(value):
    with pytest.raises(ValueError):
        annualized_apr(value)


@pytest.mark.parametrize("value", [None, "", "nope", "NaN", "Infinity", True, [], {}, 10**400])
def test_bad_funding_rate_rejected(value):
    with pytest.raises(ValueError):
        parse_funding_rate({"fundingRate": value})


@pytest.mark.parametrize("rate, signal", [
    (0.001, "EXTREME: LONGS PAYING"), (-0.001, "EXTREME: SHORTS PAYING"), (0, "normal"),
])
def test_signal_direction(rate, signal):
    assert funding_record("BTC-USDT-SWAP", rate)["signal"] == signal


def test_sort_absolute_apr_and_ties_without_mutating():
    rows = [{"symbol": s, "apr_percent": a} for s, a in [("Z", 30), ("B", -100), ("A", -30), ("C", 0)]]
    assert [r["symbol"] for r in sort_rates(rows)] == ["B", "A", "Z", "C"]
    assert rows[0]["symbol"] == "Z"


def test_watchlist_filtering(instruments_payload):
    rows = instruments_payload["data"]
    assert filter_instruments(rows, ["btc", " ETH "]) == ["BTC-USDT-SWAP", "ETH-USDT-SWAP"]
    assert filter_instruments(rows, []) == []
    assert filter_instruments(rows, ["DOGE"]) == []
    assert filter_instruments(rows + rows + [{}, {"instId": None}]) == [
        "BTC-USDT-SWAP", "ETH-USDT-SWAP", "SOL-USDT-SWAP",
    ]


def test_default_watchlist():
    assert ",".join(DEFAULT_WATCHLIST) == "BTC,ETH,SOL,XRP,DOGE,BNB,ADA,LINK,AVAX,NEAR"
