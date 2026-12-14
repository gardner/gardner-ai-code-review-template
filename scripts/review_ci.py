"""Check the exact event SHA and give maintainers a reproducible local command."""

import os
import re
import subprocess
import sys


def revision(key):
    value = os.environ.get(key, "")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", value):
        sys.exit(f"Missing or invalid {key}")
    return value


def main():
    head = revision("EXPECTED_SHA")
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    if actual != head:
        sys.exit("Checkout does not match the event head")
    print(f"Checked out {head}", flush=True)
    event = os.environ.get("EVENT")
    if event in {"push", "workflow_dispatch"}:
        return
    if event != "pull_request":
        sys.exit("Unsupported event")
    base = revision("BASE_SHA")
    print("From a trusted local checkout with both commits available:")
    print(
        "python3 .agents/skills/gardner-review/scripts/review_packet.py "
        f"pair --base {base} --head {head}",
        flush=True,
    )
    # Check only added lines on the candidate side of the common ancestor.
    subprocess.run(["git", "diff", "--check", f"{base}...{head}", "--"], check=True)


if __name__ == "__main__":
    main()
