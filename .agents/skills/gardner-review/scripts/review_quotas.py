"""Read Meter's ranked quotas. No provider calls, repository data or model credentials."""

import argparse
import io
import json
import math
import re
import sys
import time
from contextlib import closing
from http.client import HTTPConnection, HTTPException, HTTPResponse

_HTTPConnection = HTTPConnection
from pathlib import Path
from socket import socket
from typing import NamedTuple, TypeGuard
from urllib.parse import urlsplit

METER_FILE = Path.home() / ".config" / "quota-review" / "meter"
MIN_LEFT = 10
MAX_AGE = 16 * 60
MAX_BODY_BYTES = 65536
FETCH_TIMEOUT = 2
POLL_SECONDS = 5
RANK_BY = "pace"
RANK_MODES = ("pace", "quota", "tier")
REVIEWERS = ("codex", "opencode-deepseek", "opencode-qwen", "agy-carbon")
ALL_REVIEWERS = (*REVIEWERS, "agy-claude", "agy", "opencode")
WATCHED_PROVIDERS = frozenset({"codex", "alibaba", "agy", "zai", "opencode"})
SAFE_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:-]*")
SAFE_MODEL_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/:#-]*")


class Recommendation(NamedTuple):
    reviewer: str
    cli: str
    model: str
    left: float
    pace: float | None
    reset: int | None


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


class _DeadlineRawIO(io.RawIOBase):
    def __init__(self, owner: "_DeadlineSocket", deadline: float) -> None:
        self._owner = owner
        self._deadline = deadline

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray | memoryview) -> int:
        return self._owner.recv_into(buffer)

    def close(self) -> None:
        if not self.closed:
            try:
                super().close()
            finally:
                self._owner._release_ref()


class _DeadlineSocket:
    """Enforce one absolute deadline across HTTP status, header, chunk and trailer I/O."""

    def __init__(self, sock: object, deadline: float) -> None:
        self._sock = sock
        self._deadline = deadline
        self._refs = 0
        self._closed = False

    def _limit(self) -> None:
        _limit_wait(self._sock, self._deadline)  # type: ignore[arg-type]

    def sendall(self, data: bytes | bytearray | memoryview, flags: int = 0) -> None:
        self._limit()
        self._sock.sendall(data, flags)  # type: ignore[attr-defined]

    def send(self, data: bytes | bytearray | memoryview, flags: int = 0) -> int:
        self._limit()
        return self._sock.send(data, flags)  # type: ignore[attr-defined]

    def recv(self, bufsize: int, flags: int = 0) -> bytes:
        self._limit()
        return self._sock.recv(bufsize, flags)  # type: ignore[attr-defined]

    def recv_into(self, buffer: bytearray | memoryview, nbytes: int = 0, flags: int = 0) -> int:
        self._limit()
        return self._sock.recv_into(buffer, nbytes, flags)  # type: ignore[attr-defined]

    def makefile(self, mode: str = "r", buffering: int | None = None) -> io.BufferedReader:
        if "r" not in mode or "w" in mode:
            raise ValueError("Unsupported socket makefile mode")
        self._refs += 1
        return io.BufferedReader(_DeadlineRawIO(self, self._deadline))

    def _release_ref(self) -> None:
        self._refs -= 1
        if self._closed and self._refs <= 0:
            self._sock.close()  # type: ignore[attr-defined]

    def fileno(self) -> int:
        return self._sock.fileno()  # type: ignore[attr-defined]

    def settimeout(self, value: float | None) -> None:
        self._sock.settimeout(value)  # type: ignore[attr-defined]

    def close(self) -> None:
        if not self._closed:
            self._closed = True
            if self._refs <= 0:
                self._sock.close()  # type: ignore[attr-defined]

    def __getattr__(self, name: str) -> object:
        return getattr(self._sock, name)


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


def fetch(
    timeout: float = FETCH_TIMEOUT, *, deadline: float | None = None, by: str = RANK_BY
) -> dict[str, object]:
    if by not in RANK_MODES:
        raise ValueError("Invalid Meter rank mode")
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
    conn = HTTPConnection(address, timeout=effective_timeout)
    if isinstance(conn, _HTTPConnection):
        orig_connect = conn.connect

        def _connect() -> None:
            orig_connect()
            if conn.sock is not None:
                conn.sock = _DeadlineSocket(conn.sock, read_deadline)  # type: ignore[assignment]

        conn.connect = _connect  # type: ignore[method-assign]
    with closing(conn):
        conn.request("GET", f"/api/rank?by={by}&min_left={MIN_LEFT}")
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
    return [_safe_token(item) for item in pending]


def _safe_token(value: object) -> str:
    if not isinstance(value, str) or not SAFE_TOKEN_RE.fullmatch(value):
        raise ValueError("Invalid Meter snapshot")
    return value


def _valid_percent(value: object) -> float:
    if (
        not isinstance(value, int | float)
        or isinstance(value, bool)
        or not math.isfinite(value)
        or not (0 <= value <= 100)
    ):
        raise ValueError("Invalid Meter snapshot")
    return float(value)


def _valid_reset(value: object) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError("Invalid Meter snapshot")
    return value


def _valid_pace(value: object) -> float | None:
    if value is None:
        return None
    if not isinstance(value, int | float) or isinstance(value, bool) or not math.isfinite(value):
        raise ValueError("Invalid Meter snapshot")
    return float(value)


def _reviewer_for(cli: str, provider: str, model: str, pool: str | None) -> str | None:
    model_key = model.casefold()
    if cli == "agy" and provider == "agy":
        if pool is None:
            return None
        pool_key = pool.casefold()
        if pool_key == "claude + gpt" and "claude" in model_key:
            return "agy-claude"
        if pool_key == "gemini":
            return "agy-carbon" if "carbon" in model_key else "agy"
        return None
    if cli == "codex" and provider == "codex":
        return "codex"
    if cli == "opencode":
        if provider == "opencode":
            if "deepseek" in model_key:
                return "opencode-deepseek"
            if "qwen" in model_key:
                return "opencode-qwen"
            return "opencode"
        if provider in ("alibaba", "zai"):
            return "opencode"
    return None


def ranked(snapshot: dict[str, object], now: int) -> tuple[Recommendation, ...]:
    pending = set(_pending_providers(snapshot))
    items = snapshot.get("ranked")
    if not rows(items):
        raise ValueError("Invalid Meter snapshot")
    started = snapshot.get("started")
    if items:
        if (
            not isinstance(started, int)
            or isinstance(started, bool)
            or not -60 <= now - started < MAX_AGE
        ):
            raise ValueError("Invalid Meter snapshot")
    elif started is not None and (not isinstance(started, int) or isinstance(started, bool)):
        raise ValueError("Invalid Meter snapshot")
    picks: list[Recommendation] = []
    seen: set[str] = set()
    for item in items:
        if not record(item):
            raise ValueError("Invalid Meter snapshot")
        raw_cli = item.get("cli")
        raw_provider = item.get("provider")
        raw_model = item.get("model")
        if any(
            not isinstance(v, str)
            or not v
            or any(ch.isspace() or ord(ch) < 32 for ch in v)
            for v in (raw_cli, raw_provider, raw_model)
        ):
            raise ValueError("Invalid Meter snapshot")
        assert isinstance(raw_cli, str) and isinstance(raw_provider, str) and isinstance(raw_model, str)
        pool = item.get("pool")
        if pool is not None and (
            not isinstance(pool, str)
            or not pool.strip()
            or pool != pool.strip()
            or "\n" in pool
            or "\r" in pool
        ):
            raise ValueError("Invalid Meter snapshot")
        reviewer = _reviewer_for(raw_cli, raw_provider, raw_model, pool)
        if reviewer is None:
            continue
        if (
            not SAFE_TOKEN_RE.fullmatch(raw_cli)
            or not SAFE_TOKEN_RE.fullmatch(raw_provider)
            or not SAFE_MODEL_RE.fullmatch(raw_model)
        ):
            continue
        left = _valid_percent(item.get("left"))
        reset = _valid_reset(item.get("reset"))
        pace = _valid_pace(item.get("pace"))
        windows = item.get("windows")
        if not rows(windows) or not windows:
            raise ValueError("Invalid Meter snapshot")
        windows_ok = True
        min_left = left
        for window in windows:
            if not record(window):
                raise ValueError("Invalid Meter snapshot")
            name = window.get("name")
            if not isinstance(name, str) or not name.strip():
                raise ValueError("Invalid Meter snapshot")
            w_left = _valid_percent(window.get("left"))
            w_reset = _valid_reset(window.get("reset"))
            min_left = min(min_left, w_left)
            if w_left < MIN_LEFT or (w_reset is not None and w_reset <= now):
                windows_ok = False
        if (
            not windows_ok
            or raw_provider in pending
            or left < MIN_LEFT
            or (reset is not None and reset <= now)
            or reviewer in seen
        ):
            continue
        seen.add(reviewer)
        picks.append(Recommendation(reviewer, raw_cli, raw_model, min_left, pace, reset))
    return tuple(picks)


def eligible(snapshot: dict[str, object], now: int) -> tuple[str, ...]:
    return tuple(rec.reviewer for rec in ranked(snapshot, now))


def _poll_pending(snapshot: dict[str, object], deadline: float) -> dict[str, object]:
    """Give an in-progress background refresh a bounded window to settle."""
    while True:
        pending = _pending_providers(snapshot)
        if not any(key in pending for key in WATCHED_PROVIDERS):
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


def available_recommendations() -> tuple[Recommendation, ...]:
    try:
        deadline = time.monotonic() + POLL_SECONDS
        snapshot = _poll_pending(fetch(deadline=deadline), deadline)
        picks = ranked(snapshot, int(time.time()))
    except (OSError, HTTPException, ValueError, RecursionError) as exc:
        raise ValueError(
            "Cannot read Meter /api/rank. Check the host, retry, or ask the user "
            "which coding agents and models to use."
        ) from exc
    chosen = {rec.reviewer for rec in picks}
    skipped = [reviewer for reviewer in REVIEWERS if reviewer not in chosen]
    if skipped:
        print(f"Skipped (below {MIN_LEFT}% or unconfirmed): {', '.join(skipped)}", file=sys.stderr)
    return picks


def available() -> tuple[str, ...]:
    return tuple(rec.reviewer for rec in available_recommendations())


def main() -> None:
    parser = argparse.ArgumentParser(description="Check one reviewer's current quota.")
    parser.add_argument("reviewer", choices=ALL_REVIEWERS)
    args = parser.parse_args()
    try:
        picks = {rec.reviewer: rec for rec in available_recommendations()}
        rec = picks.get(args.reviewer)
        if rec is None:
            parser.exit(1, f"{args.reviewer} is ineligible. Reassign or retry later.\n")
        print(f"{rec.reviewer}: {rec.cli} / {rec.model} ({rec.left:g}% left)")
    except ValueError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
