import json

import httpx
import pytest

from funding_radar import cli


def test_json_shape_sorting_and_limit(mock_okx, capsys):
    requests = mock_okx()
    assert cli.main(["--all", "--json", "--limit", "2"]) == 0
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert set(result) == {"threshold_percent", "rates", "errors", "error_count"}
    assert result["threshold_percent"] == 30
    assert result["errors"] == []
    assert result["error_count"] == 0
    assert captured.err == ""
    assert [row["symbol"] for row in result["rates"]] == ["ETH", "SOL"]
    assert len(requests) == 4  # All three rates fetched before applying the limit.
    assert result["rates"][0] == {
        "symbol": "ETH", "instrument_id": "ETH-USDT-SWAP", "funding_rate": -0.001,
        "funding_rate_percent": -0.1, "apr_percent": pytest.approx(-109.5),
        "signal": "EXTREME: SHORTS PAYING",
    }


def test_table_and_watchlist(mock_okx, capsys):
    requests = mock_okx()
    assert cli.main(["--watchlist", " btc, ETH,btc ", "--threshold", "10"]) == 0
    captured = capsys.readouterr()
    assert "SYMBOL" in captured.out and "FUNDING RATE (%)" in captured.out
    assert "APR (%)" in captured.out and "SIGNAL" in captured.out
    assert "EXTREME: LONGS PAYING" in captured.out
    assert "EXTREME: SHORTS PAYING" in captured.out
    assert captured.out.index("ETH") < captured.out.index("BTC")
    assert len(requests) == 3
    assert captured.err == ""


def test_default_watchlist(mock_okx, instruments_payload, capsys):
    instruments_payload["data"].append({"instId": "OTHER-USDT-SWAP"})
    requests = mock_okx()
    assert cli.main(["--json"]) == 1  # Seven default symbols absent from fixture.
    result = json.loads(capsys.readouterr().out)
    assert {row["symbol"] for row in result["rates"]} == {"BTC", "ETH", "SOL"}
    assert result["error_count"] == 7
    assert len(requests) == 4


def test_partial_failure_continues(mock_okx, capsys):
    requests = mock_okx(failures=("BTC-USDT-SWAP",))
    assert cli.main(["--all", "--json"]) == 1
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert [row["symbol"] for row in result["rates"]] == ["ETH", "SOL"]
    assert result["error_count"] == 1
    assert result["errors"][0]["instrument_id"] == "BTC-USDT-SWAP"
    assert "1 error(s)" in captured.err and "Rate limit reached" in captured.err
    assert len(requests) == 4


@pytest.mark.parametrize("options, count", [({"fatal": True}, 1), ({"all_fail": True}, 3)])
def test_total_failure_is_valid_json(mock_okx, capsys, options, count):
    mock_okx(**options)
    assert cli.main(["--all", "--json"]) == 1
    captured = capsys.readouterr()
    result = json.loads(captured.out)
    assert result["rates"] == []
    assert result["error_count"] == count
    assert "Traceback" not in captured.err


def test_missing_symbol_reported(mock_okx, capsys):
    requests = mock_okx()
    assert cli.main(["--watchlist", "UNKNOWN", "--json"]) == 1
    captured = capsys.readouterr()
    assert json.loads(captured.out)["error_count"] == 1
    assert "UNKNOWN-USDT-SWAP" in captured.err and "not listed" in captured.err
    assert len(requests) == 1


def test_empty_instruments(mock_okx, instruments_payload, capsys):
    instruments_payload["data"] = []
    mock_okx()
    assert cli.main(["--all"]) == 1
    captured = capsys.readouterr()
    assert "No funding rates available" in captured.out
    assert "no USDT swaps" in captured.err


@pytest.mark.parametrize("argv", [
    ["--threshold", "nan"], ["--threshold", "inf"], ["--threshold", "-1"],
    ["--threshold", "0"], ["--threshold", "bad"], ["--limit", "0"],
    ["--limit", "-1"], ["--limit", "1.5"], ["--watchlist", ""],
    ["--watchlist", "BTC,,ETH"], ["--watchlist", "BTC-USDT-SWAP"],
    ["--all", "--watchlist", "BTC"],
])
def test_invalid_arguments_do_not_fetch(argv, monkeypatch, capsys):
    def forbidden():
        pytest.fail("invalid arguments must not open a client")

    monkeypatch.setattr(cli, "OKXClient", forbidden)
    with pytest.raises(SystemExit) as exc:
        cli.main(argv)
    assert exc.value.code == 2
    assert "error:" in capsys.readouterr().err


def test_help_without_network(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    assert "--watchlist" in capsys.readouterr().out


@pytest.mark.parametrize("error", [
    httpx.InvalidURL("Invalid port: ':1]'"),
    httpx.HTTPError("connection failed"),
])
def test_invalid_url_during_client_construction_is_clean_error(error, monkeypatch, capsys):
    def invalid_client():
        raise error

    monkeypatch.setattr(cli, "OKXClient", invalid_client)

    assert cli.main(["--watchlist", "BTC,ETH"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err.count("\n") == 1
    assert f"network/configuration error ({type(error).__name__}): {error}" in captured.err
    assert "Traceback" not in captured.err
