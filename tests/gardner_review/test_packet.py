import json
import os
import subprocess
import sys

from review_fixture import ROOT, GitFixture

PACKET = ROOT / ".agents/skills/gardner-review/scripts/review_packet.py"


class PacketFixture(GitFixture):
    def packet(
        self, *args: str, base: str = "main", head: str = "HEAD", success: bool = True
    ) -> str:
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


class PacketTests(PacketFixture):
    def test_pair_pins_same_range_and_ignores_uncommitted_edits(self):
        self.write("feature.txt", "Dirty worktree")
        self.write("REVIEW.md", "Working policy")
        self.write("untracked.txt", "Ignore me")
        output = self.packet()
        for value in ("behavior", "failures", "codex", "opencode-deepseek"):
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
        packet = self.packet("repair", "--question", "Did retry work?", "--since", self.head)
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
        expected_roster = ("codex", "opencode-deepseek", "opencode-qwen", "agy-carbon")
        for turn in range(len(expected_roster)):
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
            assigned = [line.split("Assignment for ", 1)[1].split(" (", 1)[0] for line in first_lines]
            self.assertEqual(len(set(assigned)), 4)
            for tool in assigned:
                self.assertIn(tool, expected_roster)

    def test_pair_cycles_through_all_ordered_pairs_across_rounds(self):
        roster = ("codex", "opencode-deepseek", "opencode-qwen", "agy-carbon")
        pairs = []
        for turn in range(len(roster) * (len(roster) - 1)):
            output = self.packet("pair", "--round", str(turn))
            lines = [line for line in output.splitlines() if line.startswith("Assignment for ")]
            behavior = lines[0].split("Assignment for ", 1)[1].split(" (", 1)[0]
            failures = lines[1].split("Assignment for ", 1)[1].split(" (", 1)[0]
            self.assertNotEqual(behavior, failures)
            # Separate behavior/failures invocations match pair for the same round.
            self.assertTrue(
                self.packet("behavior", "--round", str(turn)).startswith(
                    f"Assignment for {behavior} (behavior)."
                )
            )
            self.assertTrue(
                self.packet("failures", "--round", str(turn)).startswith(
                    f"Assignment for {failures} (failures)."
                )
            )
            pairs.append((behavior, failures))
        self.assertEqual(len(set(pairs)), 12)
        for reviewer in roster:
            self.assertEqual(sum(1 for b, _ in pairs if b == reviewer), 3)
            self.assertEqual(sum(1 for _, f in pairs if f == reviewer), 3)

    def test_offline_pair_prevents_same_model_family_and_allows_agy_with_agy_claude(self):
        self.packet("--reviewers", "claude,agy-claude", success=False)
        self.packet(
            "failures", "--reviewers", "claude,agy-claude", "--paired-with", "claude", success=False
        )
        paired = self.packet("--reviewers", "claude,agy-claude,codex")
        self.assertIn("for claude (behavior)", paired)
        self.assertIn("for codex (failures)", paired)
        rotated = self.packet("--reviewers", "claude,agy-claude,codex", "--round", "1")
        self.assertIn("for agy-claude (behavior)", rotated)
        self.assertIn("for codex (failures)", rotated)
        agy_pair = self.packet("--reviewers", "agy,agy-claude")
        self.assertIn("for agy (behavior)", agy_pair)
        self.assertIn("for agy-claude (failures)", agy_pair)
        self.packet("--reviewers", "agy,agy-carbon", success=False)
        opencode_pair = self.packet("--reviewers", "opencode-deepseek,opencode-qwen")
        self.assertIn("for opencode-deepseek (behavior)", opencode_pair)
        self.assertIn("for opencode-qwen (failures)", opencode_pair)
        single = self.packet("--reviewers", "agy-claude")
        self.assertIn("for agy-claude (behavior)", single)
        self.assertIn("for agy-claude (failures)", single)

    def test_large_patch_requires_local_inspection(self):
        self.write("big.txt", "x" * 65537)
        self.commit()
        self.packet("behavior", "--patch", success=False)
        self.assertIn("big.txt", self.packet("behavior"))

    def test_ocr_only_runs_on_request_and_uses_target_rules_once_for_both_roles(self):
        self.packet("--ocr", success=False)  # No rules at the current target.
        self.write(".opencodereview/rule.json", '{"rules":[]}')
        target = self.commit()
        self.write(".opencodereview/rule.json", '{"rules":["candidate-only-rule"]}')
        self.write("new.lock", "example")
        self.commit()
        fake = self.repo / "pnpm"
        log = self.repo / "calls"
        fake.write_text("""#!/usr/bin/env python3
import json, sys
from pathlib import Path
args = sys.argv[1:]
assert args[:3] == ["dlx", "@alibaba-group/open-code-review@1.14.12", "delegate"]
rule = Path(args[args.index("--rule") + 1])
assert json.loads(rule.read_text()) == {"rules":[]}
repo = Path(args[args.index("--repo") + 1])
with (repo / "calls").open("a") as stream:
    print(args[3], file=stream)
if args[3] == "preview":
    print(json.dumps({"reviewable_files":[{"path":"new.lock"}],"excluded_files":[]}))
else:
    assert args[3] == "rule" and args[-2:] == ["--", "new.lock"]
    print(json.dumps({"groups":[{"files":["new.lock"],"rule":"check versions"}]}))
""")
        fake.chmod(0o755)
        self.env["PATH"] = str(self.repo) + os.pathsep + self.env["PATH"]
        self.packet(base=target)
        self.assertFalse(log.exists())
        pair = self.packet("--ocr", base=target)
        self.assertEqual(log.read_text().splitlines(), ["preview", "rule"])
        self.assertEqual(pair.count("check versions"), 2)
        self.assertNotIn("candidate-only-rule", pair)

    def test_pair_can_be_assigned_to_any_clients_without_changing_the_range(self):
        expected = self.packet()
        for clients in ("copilot-cli,cursor-agent", "codex,agy-claude", "local-a,local-b"):
            first, second = clients.split(",")
            output = self.packet("--reviewers", clients)
            self.assertEqual(
                output,
                expected.replace("for codex (behavior)", f"for {first} (behavior)").replace(
                    "for opencode-deepseek (failures)", f"for {second} (failures)"
                ),
            )

    def test_single_client_gets_two_independent_questions(self):
        for client in ("codex", "claude", "copilot-cli", "cursor-agent"):
            output = self.packet("--reviewers", client)
            self.assertIn(f"for {client} (behavior)", output)
            self.assertIn(f"for {client} (failures)", output)
            self.assertEqual(output.count("Assignment for "), 2)

    def test_roster_rotates_every_role_and_can_be_overridden(self):
        clients = ["codex", "claude", "copilot-cli", "cursor-agent"]
        self.env["GARDNER_REVIEWERS"] = ", ".join(clients)
        for index, role in enumerate(("behavior", "failures", "probe", "repair")):
            args = [role, "--round", "1", "--question", "Check export"]
            if role == "repair":
                args.extend(["--since", self.base])
            output = self.packet(*args)
            self.assertTrue(
                output.startswith(f"Assignment for {clients[(index + 1) % 4]} ({role})")
            )
        override = self.packet("--reviewers", "opencode,agy")
        self.assertIn("for opencode (behavior)", override)
        self.assertIn("for agy (failures)", override)

    def test_reviewer_labels_are_names_only(self):
        for invalid in (
            "",
            " ",
            ",codex",
            "claude,,codex",
            "claude,CLAUDE",
            "copilot --help",
            "one\ntwo",
            "../bin/tool",
        ):
            self.packet("--reviewers", invalid, success=False)

    def test_packet_helper_runs_in_isolated_python_mode(self):
        result = subprocess.run(
            [sys.executable, "-I", str(PACKET), "behavior", "--base", "main", "--head", "HEAD"],
            cwd=self.repo,
            env=self.env,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Assignment for codex (behavior).", result.stdout)
