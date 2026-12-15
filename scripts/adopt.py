"""Preview or copy Gardner review files into an existing repository."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ".agents/skills/gardner-review"
CORE = [
    f"{SKILL}/SKILL.md",
    f"{SKILL}/agents/openai.yaml",
    f"{SKILL}/scripts/review_packet.py",
    ".claude/skills/gardner-review/SKILL.md",
    ".cursor/skills/gardner-review/SKILL.md",
]
POLICIES = [
    "AGENTS.md",
    "REVIEW.md",
    "SECURITY.md",
    ".opencodereview/rule.json",
    "docs/manual-review.md",
]
CHECKS = [
    "scripts/review_ci.py",
    "tests/gardner_review/review_fixture.py",
    "tests/gardner_review/test_ci.py",
    "tests/gardner_review/test_packet.py",
]


def plan(root, files):
    pending = []
    conflicts = []
    for name in files:
        data = (ROOT / name).read_bytes()
        dest = root / name
        parts = dest.relative_to(root).parts
        current = root
        for part in parts:
            current /= part
            if current.is_symlink() or (current != dest and current.is_file()):
                raise ValueError(f"Unexpected path at {current}")
        if not dest.exists():
            pending.append((dest, data))
            print("add", name)
        elif dest.is_file() and dest.read_bytes() == data:
            print("same", name)
        elif name in POLICIES and dest.is_file():
            print("keep", name, "(compare and merge any desired guidance manually)")
        else:
            conflicts.append(name)
    if conflicts:
        raise ValueError(
            "Local files differ. Review before updating: " + ", ".join(conflicts)
        )
    return pending


def install(root, pending):
    # A short write must never look like a user-maintained policy on retry.
    # Publish only complete files. link() also refuses a newly occupied path.
    with tempfile.TemporaryDirectory(dir=root, prefix=".gardner-adopt-") as stage:
        ready = []
        for index, (dest, data) in enumerate(pending):
            source = Path(stage) / str(index)
            if source.write_bytes(data) != len(data):
                raise OSError(f"Short write preparing {dest}")
            ready.append((source, dest))
        for source, dest in ready:
            dest.parent.mkdir(parents=True, exist_ok=True)
            os.link(source, dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "repository", type=Path, help="root of an existing Git checkout"
    )
    parser.add_argument("--apply", action="store_true", help="create missing files")
    parser.add_argument(
        "--policies", action="store_true", help="add missing policy and rule files"
    )
    parser.add_argument(
        "--ci", choices=["github", "forgejo"], help="include one workflow and its tests"
    )
    args = parser.parse_args()
    root = args.repository.resolve()
    files = list(CORE)
    if args.policies:
        files.extend(POLICIES)
    if args.ci:
        files.extend([f".{args.ci}/workflows/gardner-review.yml", *CHECKS])
    try:
        top = subprocess.check_output(
            ["git", "rev-parse", "--show-toplevel"], cwd=root, text=True
        )
        if Path(top.rstrip("\n")).resolve() != root:
            raise ValueError("Specify the repository root")
        pending = plan(root, files)
        if args.apply and pending:
            install(root, pending)
        mode = "Created" if args.apply else "Preview only. Use --apply to create"
        print(f"{mode} {len(pending)} new files")
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"Adoption stopped: {error}\n")


if __name__ == "__main__":
    main()
