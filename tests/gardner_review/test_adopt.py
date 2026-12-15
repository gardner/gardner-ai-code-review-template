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

    def test_dry_run_then_skill_only_and_idempotent(self):
        self.assertIn("SKILL.md", self.adopt())
        self.assertFalse((self.root / ".agents").exists())
        self.adopt("--apply")
        self.assertTrue((self.root / SKILL).exists())
        self.assertFalse((self.root / "AGENTS.md").exists())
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
        self.assertEqual(
            subprocess.check_output(["git", "ls-files"], cwd=self.root), b""
        )

    def test_conflicting_tool_prevents_partial_installation(self):
        skill = self.root / SKILL
        skill.parent.mkdir(parents=True)
        skill.write_text("Modified instructions")
        self.adopt("--apply", "--ci", "github", success=False)
        self.assertEqual(skill.read_text(), "Modified instructions")
        self.assertFalse((self.root / ".github").exists())

    def test_refuse_symlinked_parent(self):
        (self.root / ".agents").symlink_to(self.root.parent, target_is_directory=True)
        self.adopt("--apply", success=False)
        self.assertFalse((self.root.parent / "skills").exists())

    def test_short_write_leaves_no_partial_policy_and_retry_recovers(self):
        self.adopt("--apply")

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
        self.assertEqual(
            (self.root / "AGENTS.md").read_bytes(), (ROOT / "AGENTS.md").read_bytes()
        )

    def test_skill_only_install_works_for_all_clients(self):
        self.adopt("--apply")
        for directory in (".claude", ".cursor"):
            entry = self.root / directory / "skills/gardner-review/SKILL.md"
            self.assertTrue(entry.is_file())
            self.assertIn(SKILL.as_posix(), entry.read_text())
        self.assertTrue(
            (self.root / SKILL.parent / "scripts/review_packet.py").is_file()
        )
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_preserves_existing_client_skill_without_a_partial_install(self):
        dest = self.root / ".claude/skills/gardner-review/SKILL.md"
        dest.parent.mkdir(parents=True)
        dest.write_text("Local override")
        self.adopt("--apply", success=False)
        self.assertEqual(dest.read_text(), "Local override")
        self.assertFalse((self.root / SKILL).exists())
