"""Thin synchronous client for OKX public endpoints (no credentials needed)."""

import ipaddress
import os
from contextlib import contextmanager
from collections.abc import Iterator
from typing import Any

import httpx

from .core import parse_funding_rate


class OKXError(Exception):
    """A network, API, or malformed response error suitable for CLI reporting."""


def sanitize_no_proxy(value: str) -> str:
    """Drop bracketed IPv6 literals that httpx misparses in NO_PROXY.

    httpx turns a host-only bypass entry into a wildcard URL pattern. A value
    such as ``[::1]`` therefore becomes ``all://*[::1]`` and is rejected as an
    invalid port. The equivalent unbracketed ``::1`` entry is supported.
    """
    entries = []
    for raw_entry in value.split(","):
        entry = raw_entry.strip()
        if not entry:
            continue
        if entry.startswith("[") and entry.endswith("]"):
            try:
                ipaddress.IPv6Address(entry[1:-1])
            except ipaddress.AddressValueError:
                pass
            else:
                continue
        entries.append(entry)
    return ",".join(entries)


@contextmanager
def _sanitized_proxy_environment() -> Iterator[None]:
    """Filter NO_PROXY for the enclosing lifetime, then restore its values."""
    names = ("NO_PROXY", "no_proxy")
    original = {name: os.environ.get(name) for name in names}
    try:
        for name, value in original.items():
            if value is not None:
                os.environ[name] = sanitize_no_proxy(value)
        yield
    finally:
        for name, value in original.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


class OKXClient:
    def __init__(self, *, transport: httpx.BaseTransport | None = None) -> None:
        # Keep proxy settings sanitized until close. Restore them if
        # construction fails before the client is returned.
        self._proxy_environment = _sanitized_proxy_environment()
        self._proxy_environment.__enter__()
        try:
            self._http = httpx.Client(
                base_url="https://www.okx.com",
                timeout=15.0,
                transport=transport,
            )
        except BaseException as exc:
            self._proxy_environment.__exit__(type(exc), exc, exc.__traceback__)
            raise
        self._closed = False

    def __enter__(self) -> "OKXClient":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._http.close()
        finally:
            self._proxy_environment.__exit__(None, None, None)

    def _get(self, path: str, params: dict[str, str]) -> list[dict[str, Any]]:
        try:
            response = self._http.get(path, params=params)
            response.raise_for_status()
        except httpx.HTTPStatusError as exc:
            raise OKXError(f"OKX HTTP {exc.response.status_code} for {path}") from exc
        except httpx.RequestError as exc:
            raise OKXError(f"OKX request failed ({type(exc).__name__}) for {path}") from exc
        try:
            payload = response.json()
        except ValueError as exc:
            raise OKXError(f"OKX returned invalid JSON for {path}") from exc
        if not isinstance(payload, dict) or "code" not in payload:
            raise OKXError("OKX response is missing its status code")
        if str(payload["code"]) != "0":
            raise OKXError(f"OKX API error {payload['code']}: {payload.get('msg', 'unknown error')}")
        data = payload.get("data")
        if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
            raise OKXError("OKX response has invalid data; expected a list of objects")
        return data

    def instruments(self) -> list[dict[str, Any]]:
        data = self._get("/api/v5/public/instruments", {"instType": "SWAP"})
        if any(not isinstance(row.get("instId"), str) or not row["instId"] for row in data):
            raise OKXError("OKX instruments response has a missing or invalid instId")
        return data

    def funding_rate(self, inst_id: str) -> float:
        data = self._get("/api/v5/public/funding-rate", {"instId": inst_id})
        if not data:
            raise OKXError(f"OKX returned no funding data for {inst_id}")
        if data[0].get("instId", inst_id) != inst_id:
            raise OKXError(f"OKX returned a mismatched instrument for {inst_id}")
        try:
            return parse_funding_rate(data[0])
        except ValueError as exc:
            raise OKXError(f"OKX invalid funding data for {inst_id}: {exc}") from exc
