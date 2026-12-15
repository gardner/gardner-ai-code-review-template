"""CI should print commands only for the exact event candidate."""

import subprocess
import sys

from review_fixture import ROOT, GitFixture


class Workflow(GitFixture):
    def ci(
        self,
        event_sha: str,
        base: str = "",
        event: str = "pull_request",
        *,
        pr_head: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/review_ci.py")],
            cwd=self.repo,
            env={
                **self.env,
                "EVENT_SHA": event_sha,
                "PR_HEAD_SHA": event_sha if pr_head is None else pr_head,
                "BASE_SHA": base,
                **({"EVENT": event} if event else {}),
            },
            text=True,
            capture_output=True,
            check=False,
        )

    def test_ci_commands(self) -> None:
        result = self.ci(self.head, self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--base {self.base} --head {self.head}", result.stdout)
        self.assertIn("~/.agents/skills/gardner-review/scripts/review_packet.py", result.stdout)
        for event in ("push", "workflow_dispatch"):
            result = self.ci(self.head, event=event, pr_head=self.base)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("--base", result.stdout)

    def test_reject_wrong_head_missing_or_bad_base(self) -> None:
        for head, base in [
            (self.base, self.head),
            (self.head, ""),
            (self.head, "main"),
        ]:
            self.assertNotEqual(self.ci(head, base).returncode, 0)

    def test_pr_requires_its_own_head_even_if_event_sha_matches_checkout(self) -> None:
        for invalid in ("", "main", self.base):
            with self.subTest(pr_head=invalid):
                result = self.ci(self.head, self.base, pr_head=invalid)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("--base", result.stdout)
        # A valid PR head wins even if the event SHA refers to another commit.
        result = self.ci(self.base, self.base, pr_head=self.head)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--head {self.head}", result.stdout)

    def test_reject_whitespace_errors_in_pr_diff(self) -> None:
        self.write("spaces", "trailing  ")
        result = self.ci(self.commit(), self.base)
        self.assertNotEqual(result.returncode, 0)

    def test_missing_event_is_an_explicit_failure(self) -> None:
        result = self.ci(self.head, event="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsupported event", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
