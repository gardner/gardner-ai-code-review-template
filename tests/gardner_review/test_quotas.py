"""Check the shared packet helper with synthetic data and no network access."""

import io
import itertools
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


def entry(
    entry_id,
    cli,
    provider,
    model,
    left,
    *,
    pool=None,
    tier="high",
    pace=0.0,
    reset=None,
    windows=None,
):
    return {
        "id": entry_id,
        "cli": cli,
        "provider": provider,
        "model": model,
        "pool": pool,
        "tier": tier,
        "left": left,
        "pace": pace,
        "reset": reset,
        "windows": [window("Weekly", left, reset)] if windows is None else list(windows),
    }


class Meter(unittest.TestCase):
    def setUp(self):
        self.ranked = [
            entry(
                "agy-opus",
                "agy",
                "agy",
                "claude-opus-5-5-high",
                100.0,
                pool="Claude + GPT",
                pace=18.0,
                windows=[
                    window("Claude + GPT · Weekly", 100.0),
                    window("Claude + GPT · 5-hour", 100.0),
                ],
            ),
            entry(
                "agy-sonnet",
                "agy",
                "agy",
                "claude-sonnet-5-5-high",
                100.0,
                pool="Claude + GPT",
                tier="standard",
                pace=18.0,
                windows=[
                    window("Claude + GPT · Weekly", 100.0),
                    window("Claude + GPT · 5-hour", 100.0),
                ],
            ),
            entry(
                "opencode-go-qwen4-max",
                "opencode",
                "opencode",
                "opencode-go/qwen4-max#high",
                99.0,
                pace=12.0,
                reset=NOW + 180,
                windows=[
                    window("5-hour", 99.0, NOW + 30),
                    window("Weekly", 100.0, NOW + 180),
                    window("Monthly", 100.0, NOW + 500),
                ],
            ),
            entry(
                "opencode-go-deepseek-v4.1-flash",
                "opencode",
                "opencode",
                "opencode-go/deepseek-v4.1-flash#high",
                99.0,
                tier="standard",
                pace=12.0,
                reset=NOW + 180,
                windows=[
                    window("5-hour", 99.0, NOW + 30),
                    window("Weekly", 100.0, NOW + 180),
                    window("Monthly", 100.0, NOW + 500),
                ],
            ),
            entry(
                "codex-gpt-6.3-astra",
                "codex",
                "codex",
                "gpt-6.3-astra",
                10,
                tier="flagship",
                pace=5.0,
                reset=NOW + 1,
            ),
            entry(
                "claude-fable",
                "claude",
                "claude",
                "fable",
                87.0,
                pool="Fable",
                tier="flagship",
                pace=4.0,
                reset=NOW + 60,
                windows=[
                    window("5-hour", 95.0, NOW + 30),
                    window("Weekly", 87.0, NOW + 60),
                    window("Weekly · Fable", 100.0, NOW + 60),
                ],
            ),
            entry(
                "claude-sonnet",
                "claude",
                "claude",
                "sonnet",
                87.0,
                pool="Sonnet",
                tier="standard",
                pace=4.0,
                reset=NOW + 60,
            ),
            entry(
                "agy-neon",
                "agy",
                "agy",
                "gemini-4-neon-high",
                80.0,
                pool="Gemini",
                tier="flagship",
                pace=-10.0,
                reset=NOW + 120,
                windows=[
                    window("Gemini · Weekly", 80.0, NOW + 120),
                    window("Gemini · 5-hour", 85.0, NOW + 30),
                ],
            ),
            entry(
                "agy-carbon",
                "agy",
                "agy",
                "gemini-4-carbon-high",
                80.0,
                pool="Gemini",
                tier="high",
                pace=-10.0,
                reset=NOW + 120,
                windows=[
                    window("Gemini · Weekly", 80.0, NOW + 120),
                    window("Gemini · 5-hour", 85.0, NOW + 30),
                ],
            ),
            entry(
                "opencode-qwen4-max",
                "opencode",
                "alibaba",
                "alibaba-token-plan/qwen4-max",
                11.0,
                pace=-50.0,
                reset=NOW + 500,
                windows=[window("Monthly", 11.0, NOW + 500)],
            ),
        ]
        self.snapshot = {
            "by": "pace",
            "minLeft": 10,
            "started": NOW,
            "pending": [],
            "ranked": list(self.ranked),
        }

    def test_ranked_entries_preserve_pace_order_and_pick_top_model_per_reviewer(self):
        self.assertEqual(
            quotas.eligible(self.snapshot, NOW),
            (
                "agy-claude",
                "opencode-qwen",
                "opencode-deepseek",
                "codex",
                "agy",
                "agy-carbon",
                "opencode",
            ),
        )
        picks = {rec.reviewer: rec for rec in quotas.ranked(self.snapshot, NOW)}
        self.assertEqual(picks["agy-claude"].cli, "agy")
        self.assertEqual(picks["agy-claude"].model, "claude-opus-5-5-high")
        self.assertNotIn("claude", picks)
        self.assertEqual(picks["opencode-qwen"].model, "opencode-go/qwen4-max#high")
        self.assertEqual(picks["opencode-deepseek"].model, "opencode-go/deepseek-v4.1-flash#high")
        self.assertEqual(picks["agy"].model, "gemini-4-neon-high")
        self.assertEqual(picks["agy-carbon"].model, "gemini-4-carbon-high")
        self.assertEqual(picks["opencode"].model, "alibaba-token-plan/qwen4-max")

    def test_every_applicable_window_must_reach_ten_percent_and_be_unexpired(self):
        self.snapshot["ranked"] = [
            entry(
                "agy-opus",
                "agy",
                "agy",
                "claude-opus-5-5-high",
                9.99,
                pool="Claude + GPT",
                windows=[window("Claude + GPT · Weekly", 9.99)],
            ),
            entry(
                "agy-neon",
                "agy",
                "agy",
                "gemini-4-neon-high",
                80.0,
                pool="Gemini",
                windows=[
                    window("Gemini · Weekly", 80.0, NOW + 60),
                    window("Gemini · 5-hour", 9.0, NOW + 30),
                ],
            ),
            entry(
                "codex-gpt-6.3-astra",
                "codex",
                "codex",
                "gpt-6.3-astra",
                50.0,
                reset=NOW,
                windows=[window("Weekly", 50.0, NOW)],
            ),
            entry(
                "opencode-glm-5.4",
                "opencode",
                "zai",
                "zai-coding-plan/glm-5.4",
                40.0,
                reset=NOW + 60,
                windows=[window("Weekly", 40.0, NOW + 60)],
            ),
        ]
        self.assertEqual(quotas.eligible(self.snapshot, NOW), ("opencode",))

    def test_agy_pool_and_model_mapping_is_strict(self):
        self.snapshot["ranked"] = [
            entry(
                "agy-gpt",
                "agy",
                "agy",
                "gpt-5-high",
                100.0,
                pool="Claude + GPT",
                windows=[window("Claude + GPT · Weekly", 100.0)],
            ),
            entry(
                "agy-other",
                "agy",
                "agy",
                "mystery-model",
                100.0,
                pool="Experimental",
                windows=[window("Experimental · Weekly", 100.0)],
            ),
            entry(
                "agy-sonnet",
                "agy",
                "agy",
                "claude-sonnet-5-5-high",
                100.0,
                pool="Claude + GPT",
                windows=[window("Claude + GPT · Weekly", 100.0)],
            ),
        ]
        picks = quotas.ranked(self.snapshot, NOW)
        self.assertEqual(len(picks), 1)
        self.assertEqual(picks[0].reviewer, "agy-claude")
        self.assertEqual(picks[0].model, "claude-sonnet-5-5-high")

    def test_pending_providers_are_skipped_while_cancelled_claude_pending_does_not_block(self):
        self.snapshot["pending"] = ["claude", "alibaba", "opencode"]
        self.assertEqual(
            quotas.eligible(self.snapshot, NOW),
            ("agy-claude", "codex", "agy", "agy-carbon"),
        )
        only_claude_pending = {**self.snapshot, "pending": ["claude"]}
        with patch.object(quotas, "time") as clock, patch.object(quotas, "fetch") as fetch:
            clock.time.return_value = NOW
            clock.monotonic.side_effect = itertools.count()
            fetch.return_value = only_claude_pending
            self.assertEqual(
                quotas.available(),
                (
                    "agy-claude",
                    "opencode-qwen",
                    "opencode-deepseek",
                    "codex",
                    "agy",
                    "agy-carbon",
                    "opencode",
                ),
            )
            clock.sleep.assert_not_called()

    def test_reviewer_rosters_exclude_claude_code(self):
        self.assertEqual(
            quotas.REVIEWERS,
            ("codex", "opencode-deepseek", "opencode-qwen", "agy-carbon"),
        )
        self.assertEqual(
            quotas.WATCHED_PROVIDERS,
            frozenset({"codex", "alibaba", "agy", "zai", "opencode"}),
        )

    def test_malformed_legacy_claude_rows_do_not_disable_healthy_reviewers(self):
        legacy = self.ranked[5]
        variants = [
            {**legacy, "left": None},
            {**legacy, "pace": "bad"},
            {**legacy, "reset": "bad"},
            {**legacy, "windows": []},
            {**legacy, "windows": [window("Weekly", None)]},
        ]
        for bad in variants:
            snapshot = {**self.snapshot, "ranked": [bad, *self.ranked]}
            with self.subTest(bad=bad):
                self.assertEqual(
                    quotas.eligible(snapshot, NOW),
                    (
                        "agy-claude",
                        "opencode-qwen",
                        "opencode-deepseek",
                        "codex",
                        "agy",
                        "agy-carbon",
                        "opencode",
                    ),
                )

    def test_malformed_rank_snapshots_fail_closed(self):
        bad_snapshots = [
            {**self.snapshot, "ranked": "not-a-list"},
            {**self.snapshot, "ranked": [None]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "model": "bad\nline"}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "cli": "agy --bad"}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "left": True}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "left": 101}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "left": float("nan")}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "reset": True}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "windows": []}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "windows": [None]}]},
            {**self.snapshot, "ranked": [{**self.ranked[0], "windows": [window("Weekly", True)]}]},
            {
                **self.snapshot,
                "ranked": [{**self.ranked[0], "windows": [window("Weekly", 50, True)]}],
            },
            {**self.snapshot, "started": None},
            {**self.snapshot, "started": True},
            {**self.snapshot, "started": NOW - quotas.MAX_AGE},
            {**self.snapshot, "started": NOW + 61},
        ]
        for bad in bad_snapshots:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                quotas.eligible(bad, NOW)

    def test_recommendation_left_never_exceeds_lowest_window(self):
        self.snapshot["ranked"] = [
            entry(
                "agy-opus",
                "agy",
                "agy",
                "claude-opus-5-5-high",
                100.0,
                pool="Claude + GPT",
                windows=[
                    window("Claude + GPT · Weekly", 100.0),
                    window("Claude + GPT · 5-hour", 42.5),
                ],
            ),
        ]
        picks = quotas.ranked(self.snapshot, NOW)
        self.assertEqual(picks[0].left, 42.5)

    def test_get_only_requests_pace_rank_and_no_repository_data(self):
        with (
            patch.object(quotas, "HTTPConnection") as conn,
            patch.object(quotas, "METER_FILE") as path,
        ):
            path.read_text.return_value = "meter.test:8765\n"
            response = conn.return_value.getresponse.return_value
            response.status = 200
            response.isclosed.side_effect = [False, True]
            response.length = 0
            response.read1.return_value = b'{"by":"pace","minLeft":10,"pending":[],"ranked":[]}'
            self.assertEqual(quotas.available(), ())
            conn.assert_called_once_with("meter.test:8765", timeout=2)
            conn.return_value.request.assert_called_once_with("GET", "/api/rank?by=pace&min_left=10")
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
        body = b'{"by":"pace","minLeft":10,"pending":[],"ranked":[]}'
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

    def test_unmapped_or_unusual_model_rows_do_not_disable_healthy_reviewers(self):
        self.snapshot["ranked"] = [
            entry("ollama-qwen", "other", "ollama", "qwen3:30b", 95.0),
            entry("local-1m", "other", "local", "opus[1m]", 95.0),
            entry("claude-1m", "claude", "claude", "opus[1m]", 95.0),
            self.ranked[4],  # codex
            self.ranked[5],  # claude-fable (unmapped legacy claude cli)
        ]
        self.assertEqual(quotas.eligible(self.snapshot, NOW), ("codex",))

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

    def test_deadline_socket_caps_incremental_headers_chunks_and_trailers(self):
        class FakeSocket:
            def __init__(self, chunks, step_clock):
                self.chunks = list(chunks)
                self.step_clock = step_clock
                self.timeouts = []

            def fileno(self):
                return 3

            def settimeout(self, value):
                self.timeouts.append(value)

            def recv_into(self, buffer, nbytes=0, flags=0):
                self.step_clock()
                if not self.chunks:
                    return 0
                data = self.chunks.pop(0)
                limit = len(buffer) if not nbytes else min(nbytes, len(buffer))
                take = data[:limit]
                if len(data) > limit:
                    self.chunks.insert(0, data[limit:])
                buffer[: len(take)] = take
                return len(take)

            def close(self):
                pass

        cases = {
            "headers": [b"HTTP/1.1 200 OK\r\n", b"X-A: 1\r\n", b"X-B: 2\r\n", b"\r\n"],
            "chunks": [
                b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n",
                b"2\r\n",
                b"{}\r\n",
                b"0\r\n\r\n",
            ],
            "trailers": [
                b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n",
                b"X-T1: 1\r\n",
                b"X-T2: 2\r\n",
                b"\r\n",
            ],
        }
        for name, chunks in cases.items():
            with self.subTest(case=name):
                clock_val = [0.0]

                def advance():
                    clock_val[0] += 0.9

                raw = FakeSocket(chunks, advance)
                with patch.object(quotas, "time") as clock:
                    clock.monotonic.side_effect = lambda: clock_val[0]
                    ds = quotas._DeadlineSocket(raw, deadline=2.0)
                    response = HTTPResponse(ds)
                    with self.assertRaises(TimeoutError):
                        response.begin()
                        quotas._read_bounded(response, deadline=2.0, sock=ds)
                    response.close()
                self.assertGreaterEqual(len(raw.timeouts), 2)
                self.assertLess(raw.timeouts[-1], raw.timeouts[0])

        # Fast control completes cleanly within the deadline, including HTTP/1.0
        # where the connection closes the socket wrapper right after headers.
        fast_clock = [0.0]
        closed = []

        class ClosingSocket(FakeSocket):
            def close(self):
                closed.append(True)

            def recv_into(self, buffer, nbytes=0, flags=0):
                if closed:
                    raise OSError(9, "Bad file descriptor")
                return super().recv_into(buffer, nbytes, flags)

        raw_fast = ClosingSocket(
            [b"HTTP/1.0 200 OK\r\nContent-Length: 4\r\n\r\n", b"{}", b"  "],
            lambda: fast_clock.__setitem__(0, fast_clock[0] + 0.1),
        )
        with patch.object(quotas, "time") as clock:
            clock.monotonic.side_effect = lambda: fast_clock[0]
            ds = quotas._DeadlineSocket(raw_fast, deadline=2.0)
            response = HTTPResponse(ds)
            response.begin()
            ds.close()
            self.assertEqual(closed, [])
            self.assertEqual(quotas._read_bounded(response, deadline=2.0, sock=ds), b"{}  ")
            response.close()
            self.assertEqual(closed, [True])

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
        for pending in ([None], [123], [""], ["codex "], [" codex"], [{"provider": "codex"}]):
            with self.subTest(pending=pending), self.assertRaises(ValueError):
                quotas.eligible({**self.snapshot, "pending": pending}, NOW)

    def test_retry_timeout_preserves_only_completed_sources(self):
        pending = {**self.snapshot, "pending": ["codex"]}
        expected = (
            "agy-claude",
            "opencode-qwen",
            "opencode-deepseek",
            "agy",
            "agy-carbon",
            "opencode",
        )
        with patch.object(quotas, "time") as clock, patch.object(quotas, "fetch") as fetch:
            clock.time.return_value = NOW
            clock.monotonic.side_effect = [0, 4.3, 4.8, 6, 10.9, 11]
            fetch.side_effect = [pending, TimeoutError, pending]
            self.assertEqual(quotas.available(), expected)
            self.assertEqual(quotas.available(), expected)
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
            response.read1.return_value = b'{"by":"pace","minLeft":10,"pending":[],"ranked":[]}'
            quotas.fetch(deadline=5)
            self.assertAlmostEqual(conn.call_args.kwargs["timeout"], 0.2)

    def test_bounded_wait_during_refresh(self):
        pending = {**self.snapshot, "pending": ["codex"]}
        with patch.object(quotas, "time") as clock, patch.object(quotas, "fetch") as fetch:
            clock.time.return_value = NOW
            clock.monotonic.side_effect = [0, 1, 2, 3, 9]
            fetch.side_effect = [pending, self.snapshot, pending]
            self.assertEqual(
                quotas.available(),
                (
                    "agy-claude",
                    "opencode-qwen",
                    "opencode-deepseek",
                    "codex",
                    "agy",
                    "agy-carbon",
                    "opencode",
                ),
            )
            self.assertEqual(
                quotas.available(),
                (
                    "agy-claude",
                    "opencode-qwen",
                    "opencode-deepseek",
                    "agy",
                    "agy-carbon",
                    "opencode",
                ),
            )
            clock.sleep.assert_called_once()

    def test_failed_meter_or_delayed_reviewer_check(self):
        with (
            patch.object(quotas, "fetch", side_effect=TimeoutError),
            self.assertRaisesRegex(ValueError, "ask the user which coding agents and models"),
        ):
            quotas.available()
        rec = quotas.Recommendation("agy-claude", "agy", "claude-opus-5-5-high", 100.0, 0.0, None)
        with (
            patch.object(sys, "argv", ["check", "agy-claude"]),
            patch.object(quotas, "available_recommendations", side_effect=[(), (rec,)]),
        ):
            with self.assertRaises(SystemExit) as stopped:
                quotas.main()
            self.assertEqual(stopped.exception.code, 1)
            quotas.main()


class Routing(PacketFixture):
    def test_one_snapshot_for_pair_uses_meter_rank_order_and_roster(self):
        self.env["HOME"] = str(self.repo)
        with patch.object(quotas, "available", return_value=("codex", "agy")) as available:
            selected = packet.assignments("pair", ["claude", "agy", "codex"], 0, None, True)
            self.assertEqual(selected, [("behavior", "codex"), ("failures", "agy")])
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

    def test_model_family_independence_blocks_claude_with_agy_claude_and_allows_agy(self):
        roster = ["claude", "codex", "agy-claude", "agy", "opencode"]
        with patch.object(quotas, "available", return_value=("agy-claude", "claude", "agy")):
            self.assertEqual(
                packet.assignments("pair", roster, 0, None, True),
                [("behavior", "agy-claude"), ("failures", "agy")],
            )
            self.assertEqual(
                packet.assignments("failures", roster, 0, None, True),
                [("failures", "agy")],
            )
            self.assertEqual(
                packet.assignments("failures", roster, 0, "claude", True),
                [("failures", "agy")],
            )
            self.assertEqual(
                packet.assignments("failures", roster, 0, "agy", True),
                [("failures", "agy-claude")],
            )
            self.assertEqual(
                packet.assignments("repair", roster, 0, None, True),
                [("repair", "agy-claude")],
            )
        with patch.object(quotas, "available", return_value=("agy-claude", "claude")):
            for role in ("pair", "behavior", "failures"):
                with self.subTest(role=role), self.assertRaises(ValueError):
                    packet.assignments(role, roster, 0, None, True)
            with self.assertRaises(ValueError):
                packet.assignments("failures", roster, 0, "claude", True)
            self.assertEqual(
                packet.assignments("failures", roster, 0, "codex", True),
                [("failures", "agy-claude")],
            )
            self.assertEqual(
                packet.assignments("probe", roster, 0, None, True),
                [("probe", "agy-claude")],
            )

    def test_meter_pick_prints_recommended_model_in_packet_with_single_fetch(self):
        recs = (
            quotas.Recommendation(
                "opencode-qwen", "opencode", "opencode-go/qwen4-max#high", 99.0, 12.0, None
            ),
            quotas.Recommendation("claude", "claude", "fable", 87.0, 10.0, NOW + 60),
            quotas.Recommendation("codex", "codex", "gpt-6.3-astra", 91.0, 5.0, NOW + 120),
            quotas.Recommendation(
                "agy-carbon", "agy", "gemini-4-carbon-high", 82.0, -5.0, NOW + 120
            ),
        )
        args = packet.argparse.Namespace(
            role="pair",
            base="main",
            head="HEAD",
            reviewers=packet.reviewers(packet.DEFAULT_REVIEWERS),
            since=None,
            round=0,
            question="",
            ocr=False,
            patch=False,
            meter=True,
            paired_with=None,
        )
        with (
            patch.object(quotas, "available_recommendations", return_value=recs) as fetch_recs,
            patch.object(packet, "git", side_effect=lambda *a: self._git_bytes(*a)),
        ):
            output = packet.prepare(args)
        fetch_recs.assert_called_once_with()
        self.assertIn("Assignment for opencode-qwen (behavior).", output)
        self.assertIn("Meter pick: opencode / opencode-go/qwen4-max#high (99% left)", output)
        self.assertIn("Assignment for codex (failures).", output)
        self.assertIn("Meter pick: codex / gpt-6.3-astra (91% left)", output)
        self.assertNotIn("Assignment for claude", output)

    def _git_bytes(self, *args):
        import subprocess

        return subprocess.check_output(["git", *args], cwd=self.repo, env=self.env)

    def test_reassign_only_the_missing_question_when_balances_change(self):
        roster = ["agy-claude", "codex", "agy"]
        with patch.object(
            quotas, "available", side_effect=[("codex", "agy"), ("agy-claude", "codex")]
        ):
            first = packet.assignments("behavior", roster, 0, None, True)
            second = packet.assignments("failures", roster, 0, first[0][1], True)
            self.assertEqual(first, [("behavior", "codex")])
            self.assertEqual(second, [("failures", "agy-claude")])

    def test_required_meter_cannot_fall_back_or_be_enabled_by_candidate(self):
        self.env["HOME"] = str(self.repo)
        self.write(".config/quota-review/meter", "")
        self.write("REVIEW.md", "<!-- gardner-review: require-meter -->")
        self.commit()
        self.assertIn("Assignment for", self.packet())
        self.assertIn("Meter", self.packet("--meter", success=False))
        self.assertIn("Meter", self.require_meter())
        self.packet("pair", "--paired-with", "agy-claude", success=False)

    def require_meter(self):
        target = self.git("rev-parse", "HEAD")
        self.write("next", "candidate")
        self.commit()
        return self.packet(base=target, success=False)
