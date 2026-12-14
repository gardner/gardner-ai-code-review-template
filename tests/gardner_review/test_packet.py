"""Exercise the actual command in a separate consumer repository."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKET = ROOT / ".agents/skills/gardner-review/scripts/review_packet.py"


class ReviewCase(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.repo = Path(scratch.name)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        self.write("REVIEW.md", "Approved project rule")
        self.write("gone file", "old")
        self.base = self.commit()
        self.git("switch", "-qc", "feature")
        self.write("REVIEW.md", "Candidate policy")
        self.write("feature.txt", "Committed payload")
        (self.repo / "gone file").unlink()
        self.head = self.commit()

    def git(self, *args):
        return subprocess.check_output(
            ["git", *args], cwd=self.repo, env=self.env, text=True
        ).strip()

    def write(self, name, value):
        path = self.repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(value + "\n", encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        return self.git("rev-parse", "HEAD")

    def packet(self, *args, base="main", head="HEAD", success=True):
        result = subprocess.run(
            [sys.executable, str(PACKET), *args, "--base", base, "--head", head],
            cwd=self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )
        if success:
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        return result.stderr

    def test_pair_pins_same_range_and_ignores_uncommitted_edits(self):
        self.write("feature.txt", "Dirty worktree")
        self.write("REVIEW.md", "Working policy")
        self.write("untracked.txt", "Ignore me")
        output = self.packet()
        for value in ("behavior", "failures", "claude", "codex"):
            self.assertIn(value, output)
        self.assertEqual(output.count(f"{self.base}..{self.head}"), 2)
        self.assertEqual(output.count("Approved project rule"), 2)
        for text in (
            "Dirty worktree",
            "Working policy",
            "Candidate policy",
            "Committed payload",
            "untracked.txt",
        ):
            self.assertNotIn(text, output)
        self.assertIn("gone file", output)

    def test_uses_merge_base_and_target_policy_in_a_different_checkout(self):
        self.git("switch", "-q", "main")
        self.write("main-only", "Unrelated change")
        self.write("REVIEW.md", "Updated target policy")
        target = self.commit()
        packet = self.packet("behavior", "--patch", head="feature")
        self.assertIn(f"{self.base}..{self.head}", packet)
        self.assertIn(target, packet)
        self.assertIn("Updated target policy", packet)
        self.assertIn("+Committed payload", packet)
        self.assertNotIn("main-only", packet)

    def test_rejects_empty_unknown_and_ambiguous_assignments(self):
        self.packet("behavior", head="main", success=False)
        self.packet("behavior", head="absent", success=False)
        self.packet("pair", "--patch", success=False)
        self.packet("failures", "--round", "-1", success=False)
        for role in ("probe", "repair"):
            self.packet(role, success=False)
            self.packet(role, "--question", " ", success=False)

    def test_follow_up_excludes_old_diff_and_requires_an_ancestor_for_repair(self):
        self.write("next", "Fix retry")
        newer = self.commit()
        packet = self.packet(
            "repair", "--question", "Did retry work?", "--since", self.head
        )
        self.assertIn("Approved project rule", packet)
        self.assertNotIn("Candidate policy", packet)
        self.assertIn("Did retry work?", packet)
        self.assertIn(f"{self.head}..{newer}", packet)
        self.assertNotIn("feature.txt", packet)
        self.git("switch", "-q", "main")
        self.write("different", "Diverged target")
        self.commit()
        self.packet(
            "repair",
            "--question",
            "Still valid?",
            "--since",
            "main",
            head=newer,
            success=False,
        )
        self.packet("repair", "--question", "Missing earlier head?", success=False)

    def test_bootstrap_without_review_md_and_unusual_paths(self):
        self.git("rm", "-q", "REVIEW.md")
        previous = self.commit()
        strange = "file\nwith\ttabs.txt"
        self.write(strange, "test")
        self.commit()
        output = self.packet("failures", base=previous)
        self.assertIn(json.dumps(strange), output)

    def test_one_of_each_reviewer_per_round(self):
        for turn in range(4):
            first_lines = [
                self.packet(
                    role,
                    "--round",
                    str(turn),
                    "--question",
                    "Scope?",
                    *(["--since", self.base] if role == "repair" else []),
                ).splitlines()[0]
                for role in ("behavior", "failures", "probe", "repair")
            ]
            for tool in ("claude", "codex", "opencode", "agy"):
                self.assertEqual(sum(tool in line for line in first_lines), 1)
