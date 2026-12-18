# funding-radar

[![CI](https://github.com/BziizB/funding-radar/actions/workflows/ci.yml/badge.svg)](https://github.com/BziizB/funding-radar/actions/workflows/ci.yml)

A small Python CLI that takes a snapshot of current funding rates for OKX USDT
perpetual swaps. Requires Python 3.11 or newer. No API keys or accounts are needed.

Funding extremes can signal crowded positioning and potential carry opportunities.
Positive funding means longs pay shorts; negative funding means shorts pay longs.
This tool highlights those extremes and ranks instruments by absolute annualized APR.

## Install

From a checkout of this repository, preferably in a virtual environment:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install .
```

Or install the checkout in an isolated CLI environment with pipx:

```sh
pipx install .
```

## Usage

```sh
funding-radar
funding-radar --watchlist BTC,ETH --threshold 30
funding-radar --all --limit 20
funding-radar --watchlist BTC,ETH,SOL --json
python3 -m funding_radar --help
```

The default watchlist is `BTC,ETH,SOL,XRP,DOGE,BNB,ADA,LINK,AVAX,NEAR`.
Symbols are case-insensitive; spaces and duplicates are normalized.
`--all` and `--watchlist` are mutually exclusive. Only instrument IDs ending in
`-USDT-SWAP` are included. Missing requested symbols are reported as errors.

`--threshold` is a finite, positive percent APR (default: 30). A rate is extreme
when `abs(APR) >= threshold`. `--limit N` accepts a positive integer and limits
output **after** fetching and sorting all selected instruments; it does not reduce
the number of API requests. Each invocation fetches one snapshot and exits.

Live run on 2026-12-17 (values change constantly):

```text
$ funding-radar --watchlist BTC,ETH,SOL,XRP,DOGE
SYMBOL  FUNDING RATE (%)  APR (%)  SIGNAL
------  ----------------  -------  ------
DOGE            0.010000    10.95  normal
ETH             0.010000    10.95  normal
XRP             0.010000    10.95  normal
SOL             0.007953     8.71  normal
BTC             0.006288     6.89  normal

$ funding-radar --all --limit 8
SYMBOL  FUNDING RATE (%)   APR (%)  SIGNAL
------  ----------------  --------  ----------------------
EGLD           -1.000000  -1095.00  EXTREME: SHORTS PAYING
BTW            -0.755153   -826.89  EXTREME: SHORTS PAYING
CYPH            0.336862   368.86  EXTREME: LONGS PAYING
EDEN           -0.243823  -266.99  EXTREME: SHORTS PAYING
STRN           -0.223734  -244.99  EXTREME: SHORTS PAYING
MEME           -0.200150  -219.16  EXTREME: SHORTS PAYING
ANUU           -0.166722  -182.56  EXTREME: SHORTS PAYING
ROK            -0.147459  -161.47  EXTREME: SHORTS PAYING
```

The calculation is simple annualization, without compounding:

```text
APR (%) = funding_rate * 3 * 365 * 100
```

It assumes funding every eight hours, or three payments per day, for every
instrument. Actual funding schedules can differ; this is an assumption-based
comparison, not a forecast of realized returns. A raw rate of `0.0001` means
`0.01%` per payment and `10.95%` annualized under this assumption. Funding can
change, and fees, basis changes, and price risk affect outcomes.

## JSON and errors

`--json` writes one JSON object to stdout. Numeric values are not rounded:

```json
{
  "threshold_percent": 30.0,
  "rates": [
    {
      "symbol": "BTC",
      "instrument_id": "BTC-USDT-SWAP",
      "funding_rate": 0.0001,
      "funding_rate_percent": 0.01,
      "apr_percent": 10.95,
      "signal": "normal"
    }
  ],
  "errors": [],
  "error_count": 0
}
```

Errors contain `instrument_id` (or `null` for a global failure) and `message`.
A failed instrument does not stop the remaining requests: successful rows still
appear and stderr receives an error count and details. Global failures also emit
the JSON envelope when requested. Exit codes: **0** for success, **1** for any
fetch, data, or missing-instrument error (including partial success), **2** for
invalid arguments. Argument errors use argparse's stderr text even with `--json`.

The HTTP client uses httpx with a 15-second timeout and public GET endpoints:

- `https://www.okx.com/api/v5/public/instruments?instType=SWAP`
- `https://www.okx.com/api/v5/public/funding-rate?instId=BTC-USDT-SWAP`

There is one funding request per selected instrument, performed sequentially.
Large `--all` runs may take time; API and rate-limit errors are reported without
automatic retries. Data is public OKX data. This project is not financial advice.

## Development

```sh
pip install -e '.[dev]'
python3 -m pytest -q
```

Tests use fixture payloads and an injected httpx mock transport; they make no
real network requests. Pure calculations, filtering, and sorting live in
`core.py`; HTTP and API validation live in `client.py`; argument handling and
rendering live in `cli.py`. Contributions are welcome; include tests for behavior
changes. CI runs pytest on Python 3.11 and 3.12.

## License

MIT. Copyright (c) 2026 Bzi. See [LICENSE](LICENSE).
