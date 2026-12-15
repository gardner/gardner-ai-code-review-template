"""Read Meter's cached quotas. No provider calls, repository data or model credentials."""

import argparse
import json
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException, HTTPResponse
from pathlib import Path
from socket import socket
from typing import TypeGuard
from urllib.parse import urlsplit

METER_FILE = Path.home() / ".config" / "quota-review" / "meter"
MIN_LEFT = 10
MAX_AGE = 15 * 60
MAX_BODY_BYTES = 65536
FETCH_TIMEOUT = 2
POLL_SECONDS = 5
PROVIDERS = {"claude": "claude", "codex": "codex", "opencode": "alibaba", "agy": "agy"}


def record(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def rows(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def parse_address(raw: str) -> str:
    """Validate a bare ``host:port`` Meter address (explicit port 1..65535)."""
    address = raw.strip()
    if not address or "://" in address or any(ch.isspace() for ch in address):
        raise ValueError("Invalid Meter address")
    parts = urlsplit(f"//{address}")
    if (
        not parts.hostname
        or parts.path
        or parts.query
        or parts.fragment
        or parts.username is not None
        or parts.password is not None
    ):
        raise ValueError("Invalid Meter address")
    port = parts.port
    port_text = parts.netloc.rsplit(":", 1)[1] if ":" in parts.netloc else ""
    if (
        port is None
        or not (1 <= port <= 65535)
        or not (port_text.isascii() and port_text.isdigit())
    ):
        raise ValueError("Invalid Meter port")
    return address


def _limit_wait(sock: socket | None, deadline: float) -> None:
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError("Meter response read timed out")
    if sock is not None and sock.fileno() != -1:
        sock.settimeout(remaining)


def _read_bounded(response: HTTPResponse, *, deadline: float, sock: socket | None) -> bytes:
    """Check the remaining time before each read, including streaming responses."""
    data = bytearray()
    while not response.isclosed():
        _limit_wait(sock, deadline)
        chunk = response.read1(MAX_BODY_BYTES + 1 - len(data))
        if not chunk:
            break
        data.extend(chunk)
        if len(data) > MAX_BODY_BYTES:
            raise ValueError("Meter response exceeds maximum size")
    if time.monotonic() > deadline:
        raise TimeoutError("Meter response read timed out")
    if response.length:
        raise ValueError("Incomplete Meter response")
    return bytes(data)


def fetch(timeout: float = FETCH_TIMEOUT, *, deadline: float | None = None) -> dict[str, object]:
    try:
        raw_address = METER_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        raw_address = "127.0.0.1:8765"
    address = parse_address(raw_address)
    now = time.monotonic()
    effective_timeout = timeout
    if deadline is not None:
        remaining = deadline - now
        if remaining <= 0:
            raise TimeoutError("Meter request timed out")
        effective_timeout = min(timeout, remaining)
    read_deadline = now + effective_timeout
    with closing(HTTPConnection(address, timeout=effective_timeout)) as conn:
        conn.request("GET", "/api/quotas")
        # HTTP/1.0 may detach this socket from the connection on getresponse().
        sock = conn.sock
        _limit_wait(sock, read_deadline)
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Unexpected Meter status")
        with closing(response):
            raw_body = _read_bounded(response, deadline=read_deadline, sock=sock)
        data = json.loads(raw_body)
    if not record(data):
        raise ValueError("Invalid Meter data")
    return data


def _pending_providers(snapshot: dict[str, object]) -> list[str]:
    pending = snapshot.get("pending")
    if not rows(pending):
        raise ValueError("Invalid Meter snapshot")
    validated: list[str] = []
    for item in pending:
        if not isinstance(item, str) or not item.strip():
            raise ValueError("Invalid Meter snapshot")
        validated.append(item)
    return validated


def applies(reviewer: str, name: str) -> bool:
    if reviewer == "agy":
        return name.startswith("Gemini · ")
    if reviewer == "claude":
        # The manual Claude assignment uses Sonnet and shares the all-model limits.
        return " · " not in name or "sonnet" in name.casefold()
    return True


def healthy(window: dict[str, object], now: int) -> bool:
    left = window.get("left")
    reset = window.get("reset")
    return (
        isinstance(left, int | float)
        and not isinstance(left, bool)
        and MIN_LEFT <= left <= 100
        and (
            reset is None
            or (isinstance(reset, int) and not isinstance(reset, bool) and reset > now)
        )
    )


def sufficient(reviewer: str, source: object, now: int) -> bool:
    if not record(source):
        return False
    if source.get("failed") is not False or source.get("stale") is not False:
        return False
    at = source.get("at")
    if not isinstance(at, int) or isinstance(at, bool) or not 0 <= now - at < MAX_AGE:
        return False
    windows = source.get("value")
    if not rows(windows):
        return False
    found = False
    for window in windows:
        if not record(window):
            return False
        name = window.get("name")
        if not isinstance(name, str) or not name.strip():
            return False
        if applies(reviewer, name):
            if not healthy(window, now):
                return False
            found = True
    return found


def eligible(snapshot: dict[str, object], now: int) -> tuple[str, ...]:
    pending = _pending_providers(snapshot)
    sources = snapshot.get("sources")
    if not record(sources):
        raise ValueError("Invalid Meter snapshot")
    return tuple(
        reviewer
        for reviewer, provider in PROVIDERS.items()
        if provider not in pending and sufficient(reviewer, sources.get(provider), now)
    )


def _poll_pending(snapshot: dict[str, object], deadline: float) -> dict[str, object]:
    """Give an in-progress background refresh a bounded window to settle."""
    while True:
        pending = _pending_providers(snapshot)
        if not any(key in pending for key in PROVIDERS.values()):
            return snapshot
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return snapshot
        time.sleep(min(0.5, remaining))
        if deadline - time.monotonic() <= 0:
            return snapshot
        try:
            snapshot = fetch(deadline=deadline)
        except TimeoutError:
            return snapshot


def available() -> tuple[str, ...]:
    try:
        deadline = time.monotonic() + POLL_SECONDS
        snapshot = _poll_pending(fetch(deadline=deadline), deadline)
        choices = eligible(snapshot, int(time.time()))
    except (OSError, HTTPException, ValueError, RecursionError) as exc:
        raise ValueError("Cannot read Meter /api/quotas. Check the host and retry.") from exc
    skipped = [reviewer for reviewer in PROVIDERS if reviewer not in choices]
    if skipped:
        print(f"Skipped (below {MIN_LEFT}% or unconfirmed): {', '.join(skipped)}", file=sys.stderr)
    return choices


def main() -> None:
    parser = argparse.ArgumentParser(description="Check one reviewer's current quota.")
    parser.add_argument("reviewer", choices=PROVIDERS)
    args = parser.parse_args()
    try:
        if args.reviewer not in available():
            parser.exit(1, f"{args.reviewer} is ineligible. Reassign or retry later.\n")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
