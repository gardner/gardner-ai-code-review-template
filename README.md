# Gardner AI Code Review

Use Codex, Claude Code, GitHub Copilot CLI, Cursor Agent or another text client.
One reviewer traces what the user sees. A second checks what happens when an
operation fails. Both work from the same commit.
When either finds a defect, the implementing agent checks for the same mistake
elsewhere before editing. One issue and one PR stay active through verification.

**Git and Python are enough to prepare a review.** The helper prints prompts.
You choose when to share them. CI uses no model accounts or API keys.

## Start a new project

1. [Create a repository from this template](https://github.com/gardner/gardner-ai-code-review-template/generate).
2. Edit the project checks in [REVIEW.md](REVIEW.md) and the reporting channel
   in [SECURITY.md](SECURITY.md). Add your build and test commands to CI and
   [AGENTS.md](AGENTS.md). Keep the workflow for your host.
3. Commit a change on a branch. From the repository root, prepare two prompts
   against the actual target branch.

```sh
git fetch origin
packet=.agents/skills/gardner-review/scripts/review_packet.py
python3 "$packet" pair --base origin/main --head HEAD --reviewers copilot-cli,cursor-agent
```

The first label gets behavior and the second gets failures. For example,
`--reviewers codex,claude` reverses the default. If you have only one client,
`--reviewers codex` still prepares two independent assignments. The names
never launch a process or select an account.

Give each prompt to its own fresh, read-only session. Include the same
acceptance criteria. Collect both results before sharing findings. The
[manual review guide](docs/manual-review.md) covers rotation, verifying a repair
and optional [OpenCodeReview](https://github.com/alibaba/open-code-review) rules.

## Use your preferred client

You can prepare reviews or take a single assignment in any of these clients.

| Client | Start a session | Find the skill |
| --- | --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `codex --sandbox read-only` | `$gardner-review` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `claude` | `/gardner-review` |
| [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills) | `copilot` | Check `/skills get gardner-review` and ask to use the skill |
| [Cursor Agent](https://cursor.com/docs/context/skills) | `cursor-agent --mode ask` or `agent --mode ask` | Select `gardner-review` in the skills menu if available |

You can always paste one prepared prompt directly. For coordination without
a skill menu, ask the client to read `.agents/skills/gardner-review/SKILL.md`
and prepare the requested assignments. Use a trusted checkout.

## Add to an existing repository

From a trusted clone of this template, preview the files first. The default
copies the [shared skill](.agents/skills/gardner-review/SKILL.md), including
its helper, and small [Claude](.claude/skills/gardner-review/SKILL.md) and
[Cursor](.cursor/skills/gardner-review/SKILL.md) entry points. Codex and
Copilot CLI discover the shared skill directly.

```sh
python3 scripts/adopt.py ../my-project
python3 scripts/adopt.py ../my-project --apply
```

For project instructions and CI, choose just the host you use.

```sh
python3 scripts/adopt.py ../my-project --policies --ci github
python3 scripts/adopt.py ../my-project --policies --ci github --apply
```

Use `--ci forgejo` for Forgejo. The installer creates missing files only.
It reports existing policies for manual comparison and stops before copying if
a tool or workflow differs. It leaves the Git index, hooks and remote settings
untouched. It prepares complete files in a temporary directory and
uses filesystem hard links to create each destination without overwriting it.
If interrupted, inspect the changes and rerun the same command. Review and
commit the resulting changes in your project.

For an earlier installation, compare any differing tool files, merge the
changes you want and rerun the preview. For a one-off review, run the helper
by absolute path from another Git checkout without installing anything.

## What goes where

| Component | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | One active issue, one PR, explicit permission before merging |
| [REVIEW.md](REVIEW.md) | Project expectations and mandatory related-defect investigation |
| [Packet helper](.agents/skills/gardner-review/scripts/review_packet.py) | Pin Git history, list all changed paths and split the questions |
| [OCR rules](.opencodereview/rule.json) | Optional path-specific guidance via `--ocr` and pnpm |
| [OpenCode example](examples/opencode.json) | Optional OpenCode v2 agent for a supplied patch, with tools denied |
| [Backlog goal](docs/goal.md) | Optional instructions for a separately authorized run |

## Checks

Use Python 3.10+ and Git 2.41+ on Linux or macOS. No Python packages are needed.

```sh
python3 -I -m unittest discover -s tests/gardner_review
```

The [GitHub](.github/workflows/gardner-review.yml) and
[Forgejo](.forgejo/workflows/gardner-review.yml) workflows verify the checked-out
commit and run the tooling tests. PR runs also check added lines for whitespace
errors and print the pinned local review command. Push checks target `main`.
Adjust the branch and runner label for your host.

A green job covers this tooling. Add your own application tests and require the
checks you need before merging. The one-PR rule is an agent instruction. The
workflows never call a reviewer, post comments, close PRs or grant merge rights.
