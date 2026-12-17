"""Pure calculations and transformations; no network or terminal access."""

from collections.abc import Iterable, Mapping
import math
from typing import Any

DEFAULT_WATCHLIST = (
    "BTC", "ETH", "SOL", "XRP", "DOGE", "BNB", "ADA", "LINK", "AVAX", "NEAR"
)
SWAP_SUFFIX = "-USDT-SWAP"


def annualized_apr(funding_rate: float) -> float:
    """Return simple annualized percent APR, assuming three payments per day."""
    apr = funding_rate * 3 * 365 * 100
    if not math.isfinite(apr):
        raise ValueError("funding rate must produce a finite APR")
    return apr


def is_extreme(apr: float, threshold: float = 30.0) -> bool:
    """The threshold is inclusive and expressed in percent APR."""
    if not math.isfinite(threshold) or threshold <= 0:
        raise ValueError("threshold must be a finite number greater than zero")
    if not math.isfinite(apr):
        raise ValueError("APR must be finite")
    return abs(apr) >= threshold


def filter_instruments(
    instruments: Iterable[Mapping[str, Any]],
    watchlist: Iterable[str] | None = None,
) -> list[str]:
    """Return unique USDT swap IDs; None selects all base symbols."""
    symbols = None if watchlist is None else {s.strip().upper() for s in watchlist}
    selected = set()
    for instrument in instruments:
        inst_id = instrument.get("instId")
        if not isinstance(inst_id, str) or not inst_id.endswith(SWAP_SUFFIX):
            continue
        symbol = inst_id.removesuffix(SWAP_SUFFIX)
        if symbol and (symbols is None or symbol in symbols):
            selected.add(inst_id)
    return sorted(selected)


def parse_funding_rate(record: Mapping[str, Any]) -> float:
    """Convert a parsed OKX funding record to a finite numeric rate."""
    raw = record.get("fundingRate")
    if isinstance(raw, bool) or not isinstance(raw, (str, int, float)):
        raise ValueError("missing or invalid fundingRate")
    try:
        rate = float(raw)
    except (ValueError, OverflowError) as exc:
        raise ValueError("invalid fundingRate") from exc
    annualized_apr(rate)  # Also reject rates whose annualization would overflow.
    return rate


def funding_record(inst_id: str, rate: float, threshold: float = 30.0) -> dict:
    """Build the shared text/JSON result, preserving unrounded numeric values."""
    apr = annualized_apr(rate)
    signal = "normal"
    if is_extreme(apr, threshold):
        signal = "EXTREME: LONGS PAYING" if apr > 0 else "EXTREME: SHORTS PAYING"
    return {
        "symbol": inst_id.removesuffix(SWAP_SUFFIX),
        "instrument_id": inst_id,
        "funding_rate": rate,
        "funding_rate_percent": rate * 100,
        "apr_percent": apr,
        "signal": signal,
    }


def sort_rates(records: Iterable[dict]) -> list[dict]:
    """Sort by descending absolute APR, then symbol for deterministic ties."""
    return sorted(records, key=lambda row: (-abs(row["apr_percent"]), row["symbol"]))
