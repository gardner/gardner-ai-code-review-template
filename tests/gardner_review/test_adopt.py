"""An adoption should be a reviewable local change, even on the second run."""

import resource
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/adopt.py"
SKILL = Path(".agents/skills/gardner-review/SKILL.md")


class Adoption(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "test project"
        subprocess.check_call(["git", "init", "-q", "-b", "main", str(self.root)])

    def adopt(self, *args, success=True):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)
        return result.stdout + result.stderr

    def test_dry_run_then_policies_only_and_idempotent(self):
        self.assertIn("REVIEW.md", self.adopt())
        self.assertFalse((self.root / ".agents").exists())
        self.adopt("--apply")
        self.assertFalse((self.root / SKILL).exists())
        self.assertTrue((self.root / "AGENTS.md").exists())
        self.assertFalse((self.root / ".github").exists())
        self.assertIn("0 new", self.adopt("--apply"))

    def test_existing_policy_is_preserved_and_reported(self):
        policy = self.root / "AGENTS.md"
        policy.write_text("Existing instructions")
        report = self.adopt("--policies", "--apply")
        self.assertIn("keep AGENTS.md", report)
        self.assertEqual(policy.read_text(), "Existing instructions")
        self.assertTrue((self.root / "REVIEW.md").is_file())
        self.assertTrue((self.root / "docs/manual-review.md").is_file())

    def test_picks_one_ci_and_does_not_stage_files(self):
        self.adopt("--ci", "forgejo", "--apply")
        self.assertTrue((self.root / ".forgejo/workflows/gardner-review.yml").is_file())
        self.assertFalse((self.root / ".github").exists())
        self.assertTrue((self.root / "scripts/review_ci.py").is_file())
        self.assertFalse((self.root / "tests/gardner_review/test_adopt.py").exists())
        self.assertFalse((self.root / "tests/gardner_review/test_packet.py").exists())
        self.assertTrue((self.root / "tests/gardner_review/test_ci.py").is_file())
        self.assertFalse((self.root / ".agents").exists())
        self.assertEqual(subprocess.check_output(["git", "ls-files"], cwd=self.root), b"")

    def test_conflicting_tool_prevents_partial_installation(self):
        skill = self.root / "scripts/review_ci.py"
        skill.parent.mkdir(parents=True)
        skill.write_text("Modified instructions")
        self.adopt("--apply", "--ci", "github", success=False)
        self.assertEqual(skill.read_text(), "Modified instructions")
        self.assertFalse((self.root / ".github").exists())

    def test_refuse_symlinked_parent(self):
        (self.root / "docs").symlink_to(self.root.parent, target_is_directory=True)
        self.adopt("--apply", success=False)
        self.assertFalse((self.root.parent / "manual-review.md").exists())

    def test_short_write_leaves_no_partial_policy_and_retry_recovers(self):
        def limit_file_size():
            resource.setrlimit(resource.RLIMIT_FSIZE, (32, 32))

        interrupted = subprocess.run(
            [sys.executable, str(SCRIPT), str(self.root), "--policies", "--apply"],
            preexec_fn=limit_file_size,
            capture_output=True,
            check=False,
        )
        self.assertNotEqual(interrupted.returncode, 0)
        self.assertFalse((self.root / "AGENTS.md").exists())
        self.adopt("--policies", "--apply")
        self.assertEqual((self.root / "AGENTS.md").read_bytes(), (ROOT / "AGENTS.md").read_bytes())

    def test_never_copies_agent_skills(self):
        self.adopt("--apply", "--ci", "github")
        for folder in (".agents", ".claude", ".cursor"):
            self.assertFalse((self.root / folder).exists())

    def test_preserves_an_existing_local_skill_and_reports_it(self):
        dest = self.root / SKILL
        dest.parent.mkdir(parents=True)
        dest.write_text("Local override")
        report = self.adopt("--apply")
        self.assertEqual(dest.read_text(), "Local override")
        self.assertIn("local review", report.lower())
        self.assertTrue((self.root / "AGENTS.md").exists())
