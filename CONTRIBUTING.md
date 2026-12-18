# Contributing to funding-radar

Thanks for your interest! funding-radar is a small CLI that snapshots OKX
USDT perpetual funding rates, annualizes them as APR, and flags extremes.
It uses public data only — no API keys or accounts.

## Development setup

Requires Python 3.11+.

```sh
git clone https://github.com/BziizB/funding-radar.git
cd funding-radar
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
```

## Running tests

```sh
python -m pytest -q
```

Tests mock the OKX client layer, so no network is needed. CI runs the suite
on Python 3.11 and 3.12.

## What to work on

- Additional exchanges behind the same client interface
- Historical funding views and alert thresholds
- Output formats (JSON/CSV) and watchlist ergonomics
- Docs on reading funding extremes responsibly

## Pull requests

- Keep changes focused; one topic per PR.
- Add or update tests for behavior changes.
- Keep the no-keys, public-data-only design.
- Describe what you changed and why in the PR template.

## Reporting issues

Use the issue templates. For data oddities, include the instrument, the
command you ran, and the timestamp (funding snapshots are time-sensitive).
