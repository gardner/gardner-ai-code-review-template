"""Exercise independent plan handoffs offline, including uncommitted inputs."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SKILL_DOC = ROOT / ".agents/skills/gardner-plan-review/SKILL.md"
CLIENTS_DOC = ROOT / ".agents/skills/gardner-plan-review/references/clients.md"
SCRIPT = ROOT / ".agents/skills/gardner-plan-review/scripts/packet.py"


class PlanPacket(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.problem = self.root / "user need.md"
        self.problem.write_text("Delayed receipts\nRetries send duplicate receipts.\n")
        self.path = self.root / "draft plan.md"
        self.path.write_bytes("First line\r\n\r\nThird – test\r\n".encode())

    def packet(self, *paths, check=None, decision="Proceed with the trial?", include_problem=True):
        args = [sys.executable, "-I", str(SCRIPT), "--decision", decision]
        if include_problem:
            args.extend(("--problem", str(self.problem)))
        if check:
            args.extend(("--check", str(check)))
        return subprocess.run(
            [*args, "--", *paths], cwd=self.root, text=True, capture_output=True,
            env={**os.environ, "TMPDIR": str(self.root), "PATH": ""},
        )

    def prepare(self, *paths):
        result = self.packet(*paths)
        self.assertEqual(result.returncode, 0, result.stderr)
        folder = Path(result.stdout.strip())
        self.assertEqual(folder.parent, self.root)
        return folder

    def test_one_snapshot_with_distinct_questions(self):
        other = self.root / "subdir" / self.path.name
        other.parent.mkdir()
        other.write_text("Other proposal")
        folder = self.prepare(self.path, other)
        self.assertEqual(folder.stat().st_mode & 0o077, 0)
        questions, sources = set(), set()
        for client in ("agy", "agy-claude", "codex"):
            packet = folder / client / "packet.txt"
            self.assertEqual(packet.stat().st_mode & 0o377, 0)
            prompt, text = packet.read_text().split("BEGIN P1 ", 1)
            questions.add(prompt)
            sources.add(text)
            problem, plan = text.split("BEGIN D1 ", 1)
            self.assertIn("Problem statement", problem)
            self.assertIn(hashlib.sha256(self.problem.read_bytes()).hexdigest(), problem)
            self.assertIn("2  Retries send duplicate receipts.", problem)
            self.assertNotIn("Retries send duplicate receipts.", plan)
            self.assertIn(hashlib.sha256(self.path.read_bytes()).hexdigest(), text)
            self.assertIn("3  Third – test", text)
            self.assertIn("BEGIN D2 ", text)
            self.assertIn("Other proposal", text)
            self.assertNotIn(str(self.root), text)
        self.assertEqual(len(questions), 3)
        self.assertEqual(len(sources), 1)
        self.assertEqual(self.packet(self.path, other, check=folder).returncode, 0)
        self.assertNotEqual(self.packet(other, self.path, check=folder).returncode, 0)

    def test_problem_is_required_even_with_a_decision_and_plan(self):
        result = self.packet(self.path, include_problem=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--problem", result.stderr)
        self.assertFalse(result.stdout)
        for raw in (b"", b" \n", b"\xef\xbb\xbf", b"bad\x00text", b"\xff"):
            self.problem.write_bytes(raw)
            result = self.packet(self.path)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
        self.problem.unlink()
        self.assertNotEqual(self.packet(self.path).returncode, 0)
        self.assertEqual(list(self.root.iterdir()), [self.path])

    def test_problem_only_review_and_changed_problem(self):
        folder = self.prepare()
        self.assertEqual(self.packet(check=folder).returncode, 0)
        self.assertIn("Retries send duplicate receipts.", (folder / "agy/packet.txt").read_text())
        folder = self.prepare(self.path)
        self.problem.write_text("Receipts are missing.")
        self.assertNotEqual(self.packet(self.path, check=folder).returncode, 0)

    def test_detects_changed_decision_source_or_missing_pass(self):
        folder = self.prepare(self.path)
        self.assertNotEqual(self.packet(self.path, check=folder, decision="Deploy?").returncode, 0)
        original = self.path.read_bytes()
        self.path.write_bytes(original.replace(b"\r", b""))
        self.assertNotEqual(self.packet(self.path, check=folder).returncode, 0)
        self.path.write_bytes(original)
        (folder / "codex/packet.txt").unlink()
        self.assertNotEqual(self.packet(self.path, check=folder).returncode, 0)

    def test_invalid_input_never_yields_a_partial_packet(self):
        for raw in (b"   ", b"a\x00b", b"\xff"):
            self.path.write_bytes(raw)
            result = self.packet(self.path)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
        self.assertCountEqual(self.root.iterdir(), [self.path, self.problem])

    def test_closed_stdout_cleans_up_private_temp_directory(self):
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        try:
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    str(SCRIPT),
                    "--decision",
                    "Proceed with the trial?",
                    "--problem",
                    str(self.problem),
                    "--",
                    str(self.path),
                ],
                cwd=self.root,
                stdout=write_fd,
                stderr=subprocess.PIPE,
                text=True,
                env={**os.environ, "TMPDIR": str(self.root), "PATH": ""},
                check=False,
            )
        finally:
            os.close(write_fd)
        self.assertNotEqual(result.returncode, 0)
        self.assertCountEqual(self.root.iterdir(), [self.path, self.problem])

    def test_legacy_claude_packet_check_names_the_recovery(self):
        folder = self.prepare(self.path)
        (folder / "agy-claude").rename(folder / "claude")
        result = self.packet(self.path, check=folder)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("re-prepare", result.stderr)

    def test_claude_pass_uses_antigravity_not_claude_code(self):
        text = CLIENTS_DOC.read_text(encoding="utf-8")
        self.assertIn("agy --model claude-opus-5-5-high", text)
        self.assertIn('cd "${review:?}/agy-claude"', text)
        self.assertIn('> "${review:?}/agy-claude.json"', text)
        self.assertEqual(text.count("Read only ./packet.txt with the file reader"), 2)
        self.assertNotIn("claude --model", text)

    def test_skill_marks_claude_and_openai_ml_insights_as_suspect(self):
        text = SKILL_DOC.read_text(encoding="utf-8")
        self.assertIn("Claude and OpenAI", text)
        self.assertRegex(text, r"AI,\s*ML\s+and\s+LLM")
        self.assertIn("Their insights may be valuable, but treat them as suspect.", text)
