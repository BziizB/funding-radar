"""Command-line arguments, orchestration, and rendering."""

import argparse
import json
import math
import sys
from collections.abc import Sequence

import httpx

from .client import OKXClient, OKXError
from .core import DEFAULT_WATCHLIST, SWAP_SUFFIX, filter_instruments, funding_record, sort_rates


def positive_threshold(value: str) -> float:
    try:
        result = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("threshold must be a number") from exc
    if not math.isfinite(result) or result <= 0:
        raise argparse.ArgumentTypeError("threshold must be finite and greater than zero")
    return result


def positive_limit(value: str) -> int:
    try:
        result = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit must be an integer") from exc
    if result <= 0:
        raise argparse.ArgumentTypeError("limit must be greater than zero")
    return result


def parse_watchlist(value: str) -> tuple[str, ...]:
    symbols = tuple(dict.fromkeys(part.strip().upper() for part in value.split(",")))
    if any(not symbol or not symbol.isascii() or not symbol.isalnum() for symbol in symbols):
        raise argparse.ArgumentTypeError("watchlist must be comma-separated base symbols, e.g. BTC,ETH")
    return symbols


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="funding-radar",
        description="Monitor public OKX USDT perpetual funding rates (8-hour APR assumption).",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--watchlist", type=parse_watchlist, default=DEFAULT_WATCHLIST,
        metavar="BTC,ETH", help="comma-separated base symbols (default: %(default)s)",
    )
    selection.add_argument("--all", action="store_true", help="fetch every listed USDT perpetual swap")
    parser.add_argument("--threshold", type=positive_threshold, default=30.0,
                        metavar="PERCENT", help="positive extreme APR threshold (default: 30)")
    parser.add_argument("--json", action="store_true", help="emit a JSON object with rates and errors")
    parser.add_argument("--limit", type=positive_limit, metavar="N",
                        help="show the top N results after sorting by absolute APR")
    return parser


def render_table(records: list[dict]) -> str:
    headers = ("SYMBOL", "FUNDING RATE (%)", "APR (%)", "SIGNAL")
    rows = [
        (row["symbol"], f"{row['funding_rate_percent']:.6f}",
         f"{row['apr_percent']:.2f}", row["signal"])
        for row in records
    ]
    widths = [max(len(row[i]) for row in [headers, *rows]) for i in range(4)]

    def format_row(row: tuple) -> str:
        return "  ".join(
            value.rjust(widths[i]) if i in (1, 2) else value.ljust(widths[i])
            for i, value in enumerate(row)
        ).rstrip()

    lines = [format_row(headers), "  ".join("-" * width for width in widths)]
    lines.extend(format_row(row) for row in rows)
    if not rows:
        lines.append("No funding rates available.")
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    rates: list[dict] = []
    errors: list[dict] = []
    try:
        with OKXClient() as client:
            instruments = client.instruments()
            selected = filter_instruments(instruments, None if args.all else args.watchlist)
            if not args.all:
                available = set(selected)
                for symbol in args.watchlist:
                    inst_id = symbol + SWAP_SUFFIX
                    if inst_id not in available:
                        errors.append({"instrument_id": inst_id, "message": "USDT swap not listed by OKX"})
            elif not selected:
                errors.append({"instrument_id": None, "message": "OKX returned no USDT swaps"})
            for inst_id in selected:
                try:
                    rates.append(funding_record(inst_id, client.funding_rate(inst_id), args.threshold))
                except OKXError as exc:
                    errors.append({"instrument_id": inst_id, "message": str(exc)})
    except (OKXError, ValueError) as exc:
        # ValueError also covers invalid local HTTP/proxy configuration.
        errors.append({"instrument_id": None, "message": str(exc)})
    except (httpx.HTTPError, httpx.InvalidURL) as exc:
        # Construction errors (notably InvalidURL from environment proxy
        # settings) and any uncaught request errors should stay user-facing.
        print(
            f"funding-radar: network/configuration error ({type(exc).__name__}): {exc}",
            file=sys.stderr,
        )
        return 1

    rates = sort_rates(rates)
    if args.limit is not None:
        rates = rates[:args.limit]
    if args.json:
        print(json.dumps({"threshold_percent": args.threshold, "rates": rates,
                          "errors": errors, "error_count": len(errors)}, indent=2, allow_nan=False))
    else:
        print(render_table(rates))
    if errors:
        print(f"funding-radar: {len(errors)} error(s)", file=sys.stderr)
        for error in errors:
            label = error["instrument_id"] or "request"
            print(f"  {label}: {error['message']}", file=sys.stderr)
    return 1 if errors else 0
