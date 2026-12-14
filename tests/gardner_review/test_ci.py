"""CI should print commands only for the exact event candidate."""

import subprocess
import sys

from review_fixture import ROOT, GitFixture


class Workflow(GitFixture):
    def ci(self, head, base="", event="pull_request"):
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts/review_ci.py")],
            cwd=self.repo,
            env={
                **self.env,
                "EXPECTED_SHA": head,
                "BASE_SHA": base,
                **({"EVENT": event} if event else {}),
            },
            text=True,
            capture_output=True,
            check=False,
        )

    def test_ci_commands(self):
        result = self.ci(self.head, self.base)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--base {self.base} --head {self.head}", result.stdout)
        for event in ("push", "workflow_dispatch"):
            result = self.ci(self.head, event=event)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("--base", result.stdout)

    def test_reject_wrong_head_missing_or_bad_base(self):
        for head, base in [
            (self.base, self.head),
            (self.head, ""),
            (self.head, "main"),
        ]:
            self.assertNotEqual(self.ci(head, base).returncode, 0)

    def test_reject_whitespace_errors_in_pr_diff(self):
        self.write("spaces", "trailing  ")
        result = self.ci(self.commit(), self.base)
        self.assertNotEqual(result.returncode, 0)

    def test_missing_event_is_an_explicit_failure(self):
        result = self.ci(self.head, event="")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Unsupported event", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
