"""Read Meter's cached quotas. No provider calls, repository data or model credentials."""

import argparse
import json
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException
from pathlib import Path
from typing import TypeGuard

METER_FILE = Path.home() / ".config" / "quota-review" / "meter"
MIN_LEFT = 10
MAX_AGE = 15 * 60
PROVIDERS = {"claude": "claude", "codex": "codex", "opencode": "alibaba", "agy": "agy"}


def record(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def rows(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def fetch() -> dict[str, object]:
    try:
        address = METER_FILE.read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        address = "127.0.0.1:8765"
    if not address:
        raise ValueError("Empty Meter address")
    with closing(HTTPConnection(address, timeout=2)) as conn:
        conn.request("GET", "/api/quotas")
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError("Unexpected Meter status")
        data = json.loads(response.read(65536))
    if not record(data):
        raise ValueError("Invalid Meter data")
    return data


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
    pending = snapshot.get("pending")
    sources = snapshot.get("sources")
    if not rows(pending) or not record(sources):
        raise ValueError("Invalid Meter snapshot")
    return tuple(
        reviewer
        for reviewer, provider in PROVIDERS.items()
        if provider not in pending and sufficient(reviewer, sources.get(provider), now)
    )


def available() -> tuple[str, ...]:
    try:
        snapshot = fetch()
        # Give an in-progress background refresh a few seconds to settle.
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            pending = snapshot.get("pending")
            if not rows(pending) or not any(key in pending for key in PROVIDERS.values()):
                break
            time.sleep(0.5)
            snapshot = fetch()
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
