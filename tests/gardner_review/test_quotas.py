"""Check the shared packet helper with synthetic data and no network access."""

import io
import sys
import unittest
from http.client import HTTPResponse
from unittest.mock import Mock, patch

from review_fixture import ROOT
from test_packet import PacketFixture

SCRIPTS = ROOT / ".agents/skills/gardner-review/scripts"
sys.path.insert(0, str(SCRIPTS))
try:
    import review_packet as packet
    import review_quotas as quotas
finally:
    sys.path.pop(0)

NOW = 10_000


def window(name, left, reset=None):
    return {"name": name, "left": left, "reset": reset}


def source(*windows):
    return {"at": NOW, "failed": False, "stale": False, "value": list(windows)}


class Meter(unittest.TestCase):
    def setUp(self):
        self.sources = {
            "claude": source(window("5-hour", 90), window("Weekly", 9.99)),
            "codex": source(window("Weekly", 10, NOW + 1)),
            "alibaba": source(window("Monthly", 11)),
            "agy": source(window("Gemini · Weekly", 50), window("Claude + GPT · 5-hour", 0)),
            "zai": source(window("Weekly", 0)),
        }
        self.snapshot = {"pending": [], "sources": self.sources}

    def test_every_applicable_window_must_reach_ten_percent(self):
        self.assertEqual(quotas.eligible(self.snapshot, NOW), ("codex", "opencode", "agy"))
        self.sources["alibaba"] = source(window("Monthly", 9), window("5-hour", 100))
        self.sources["agy"] = source(window("Gemini · Weekly", 90), window("Gemini · 5-hour", 4))
        self.assertEqual(quotas.eligible(self.snapshot, NOW), ("codex",))

    def test_configured_pool_only(self):
        self.sources["agy"] = source(window("Claude + GPT · Weekly", 99))
        self.sources["claude"] = source(window("Weekly", 81), window("Weekly · Fable", 0))
        self.assertEqual(quotas.eligible(self.snapshot, NOW), ("claude", "codex", "opencode"))
        self.sources["claude"] = source(window("Weekly · Fable", 100))
        self.assertNotIn("claude", quotas.eligible(self.snapshot, NOW))

    def test_unconfirmed_readings_are_skipped(self):
        self.snapshot["pending"] = ["alibaba"]
        del self.sources["claude"]
        for change in (
            {"failed": True},
            {"stale": True},
            {"at": NOW - 900},
            {"at": None},
            {"at": NOW + 1},
            {"value": []},
            {"value": [window("Weekly", 80, NOW)]},
            {"value": [window("Weekly", 90), None]},
            *({"value": [window("Weekly", v)]} for v in (True, "90", 101, float("nan"))),
        ):
            with self.subTest(change=change):
                self.sources["codex"] = source(window("Weekly", 90)) | change
                self.assertEqual(quotas.eligible(self.snapshot, NOW), ("agy",))
        self.sources["codex"] = {**source(window("Weekly", 80)), "at": True}
        self.assertNotIn("codex", quotas.eligible(self.snapshot, 100))
        self.sources["codex"] = {**source(window("Weekly", 80, True)), "at": 0}
        self.assertNotIn("codex", quotas.eligible(self.snapshot, 0))

    def test_get_only_and_no_repository_data(self):
        with (
            patch.object(quotas, "HTTPConnection") as conn,
            patch.object(quotas, "METER_FILE") as path,
        ):
            path.read_text.return_value = "meter.test:8765\n"
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.isclosed.side_effect = [False, True]
            response.length = 0
            response.read1.return_value = b'{"pending":[],"sources":{}}'
            self.assertEqual(quotas.available(), ())
            conn.assert_called_once_with("meter.test:8765", timeout=2)
            conn.return_value.request.assert_called_once_with("GET", "/api/quotas")
            conn.return_value.close.assert_called_once()
            response.status = 403
            with self.assertRaisesRegex(ValueError, "Meter"):
                quotas.available()
            conn.reset_mock()
            path.read_text.return_value = "   \n"
            with self.assertRaisesRegex(ValueError, "Meter"):
                quotas.available()
            conn.assert_not_called()

    def test_meter_rejects_oversized_and_incomplete_responses(self):
        body = b'{"pending":[],"sources":{}}'
        padded = body.ljust(65536) + b"!"
        with (
            patch.object(quotas, "HTTPConnection") as conn,
            patch.object(quotas, "METER_FILE") as path,
        ):
            path.read_text.return_value = "meter.test:8765"
            for size, data in ((len(body) + 1, body), (len(padded), padded)):
                socket = Mock()
                header = f"HTTP/1.1 200 OK\r\nContent-Length: {size}\r\n\r\n"
                socket.makefile.return_value = io.BytesIO(header.encode() + data)
                response = HTTPResponse(socket)
                response.begin()
                conn.return_value.getresponse.return_value = response
                with self.assertRaisesRegex(ValueError, "Meter"):
                    quotas.available()

    def test_slow_body_stops_at_the_overall_deadline(self):
        body = Mock()
        body.isclosed.return_value = False
        body.read1.return_value = b" "
        sock = Mock()
        with patch.object(quotas, "time") as clock:
            clock.monotonic.side_effect = [1, 1.75, 2.1]
            with self.assertRaises(TimeoutError):
                quotas._read_bounded(body, deadline=2, sock=sock)
        self.assertEqual(body.read1.call_count, 2)
        sock.settimeout.assert_called_with(0.25)

    def test_connection_close_after_last_byte(self):
        body = Mock()
        body.length = 0
        body.isclosed.side_effect = [False, True]
        body.read1.return_value = b"{}"
        sock = Mock()
        with patch.object(quotas, "time") as clock:
            clock.monotonic.return_value = 1
            self.assertEqual(quotas._read_bounded(body, deadline=2, sock=sock), b"{}")
        sock.settimeout.assert_called_once()

    def test_invalid_meter_addresses_and_pending_entries(self):
        for host in (
            "",
            "meter",
            "user@host:44",
            "host:abc",
            "host:0",
            "host:65536",
            "http://host:80",
            "host:80/path",
            "meter :80",
        ):
            with self.subTest(host=host), self.assertRaises(ValueError):
                quotas.parse_address(host)
        for pending in ([None], [123], [""], [{"provider": "codex"}]):
            with self.assertRaises(ValueError):
                quotas.eligible({**self.snapshot, "pending": pending}, NOW)

    def test_sonnet_limit_blocks_the_shared_client(self):
        self.sources["claude"] = source(window("Weekly", 90), window("Weekly · Sonnet", 9))
        self.assertNotIn("claude", quotas.eligible(self.snapshot, NOW))

    def test_retry_timeout_preserves_only_completed_sources(self):
        pending = {**self.snapshot, "pending": ["codex"]}
        with patch.object(quotas, "time") as clock, patch.object(quotas, "fetch") as fetch:
            clock.time.return_value = NOW
            clock.monotonic.side_effect = [0, 4.3, 4.8, 6, 10.9, 11]
            fetch.side_effect = [pending, TimeoutError, pending]
            self.assertEqual(quotas.available(), ("opencode", "agy"))
            self.assertEqual(quotas.available(), ("opencode", "agy"))
            self.assertEqual(fetch.call_count, 3)

    def test_fetch_limits_timeout_to_remaining_poll_budget(self):
        with (
            patch.object(quotas, "HTTPConnection") as conn,
            patch.object(quotas, "METER_FILE") as path,
            patch.object(quotas, "time") as clock,
        ):
            path.read_text.return_value = "[::1]:8765"
            clock.monotonic.side_effect = [4.8, 4.82, 4.85, 4.9]
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.length = 0
            response.isclosed.side_effect = [False, True]
            response.length = 0
            response.read1.return_value = b'{"pending":[],"sources":{}}'
            quotas.fetch(deadline=5)
            self.assertAlmostEqual(conn.call_args.kwargs["timeout"], 0.2)

    def test_bounded_wait_during_refresh(self):
        pending = {**self.snapshot, "pending": ["codex"]}
        with patch.object(quotas, "time") as clock, patch.object(quotas, "fetch") as fetch:
            clock.time.return_value = NOW
            clock.monotonic.side_effect = [0, 1, 2, 3, 9]
            fetch.side_effect = [pending, self.snapshot, pending]
            self.assertEqual(quotas.available(), ("codex", "opencode", "agy"))
            self.assertEqual(quotas.available(), ("opencode", "agy"))
            clock.sleep.assert_called_once()

    def test_failed_meter_or_delayed_codex_check(self):
        with (
            patch.object(quotas, "fetch", side_effect=TimeoutError),
            self.assertRaisesRegex(ValueError, "Meter"),
        ):
            quotas.available()
        with (
            patch.object(sys, "argv", ["check", "codex"]),
            patch.object(quotas, "available", side_effect=[("agy",), ("codex",)]),
        ):
            with self.assertRaises(SystemExit) as stopped:
                quotas.main()
            self.assertEqual(stopped.exception.code, 1)
            quotas.main()


class Routing(PacketFixture):
    def test_one_snapshot_for_pair_and_explicit_roster(self):
        self.env["HOME"] = str(self.repo)
        with patch.object(quotas, "available", return_value=("codex", "agy")) as available:
            selected = packet.assignments("pair", ["claude", "agy", "codex"], 0, None, True)
            self.assertEqual(selected, [("behavior", "agy"), ("failures", "codex")])
            available.assert_called_once_with()
            for i in range(4):
                result = packet.assignments("pair", ["codex", "agy"], i, None, True)
                self.assertEqual({r for _, r in result}, {"codex", "agy"})
            with self.assertRaises(ValueError):
                packet.assignments("pair", ["claude", "codex"], 0, None, True)
            with self.assertRaises(ValueError):
                packet.assignments("probe", ["claude"], 0, None, True)
            result = packet.assignments("failures", ["codex", "agy"], 0, "agy", True)
            self.assertEqual(result, [("failures", "codex")])
            with self.assertRaises(ValueError):
                packet.assignments("failures", ["agy"], 0, "agy", True)
            self.assertEqual(
                packet.assignments("repair", ["agy"], 0, None, True), [("repair", "agy")]
            )

    def test_reassign_only_the_missing_question_when_balances_change(self):
        roster = ["claude", "codex", "agy"]
        with patch.object(quotas, "available", side_effect=[("codex", "agy"), ("claude", "codex")]):
            first = packet.assignments("behavior", roster, 0, None, True)
            second = packet.assignments("failures", roster, 0, first[0][1], True)
            self.assertEqual(first, [("behavior", "codex")])
            self.assertEqual(second, [("failures", "claude")])

    def test_required_meter_cannot_fall_back_or_be_enabled_by_candidate(self):
        self.env["HOME"] = str(self.repo)
        self.write(".config/quota-review/meter", "")
        self.write("REVIEW.md", "<!-- gardner-review: require-meter -->")
        self.commit()
        self.assertIn("Assignment for", self.packet())
        self.assertIn("Meter", self.packet("--meter", success=False))
        self.assertIn("Meter", self.require_meter())
        self.packet("pair", "--paired-with", "claude", success=False)

    def require_meter(self):
        target = self.git("rev-parse", "HEAD")
        self.write("next", "candidate")
        self.commit()
        return self.packet(base=target, success=False)
