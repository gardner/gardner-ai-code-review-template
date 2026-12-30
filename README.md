# Gardner AI Code Review

This repository maintains two shared skills.

- [gardner-review](.agents/skills/gardner-review/SKILL.md) covers direct code review,
  independent manual assignments, mandatory related-defect investigation and repair verification.
- [gardner-plan-review](.agents/skills/gardner-plan-review/SKILL.md) gathers independent
  plan reviews and reconciles the findings before implementation.

Keep each project's acceptance criteria, checks, data handling and CI in that project.

## Install once per workstation

Use a trusted checkout and [Skillshare](https://github.com/runkids/skillshare).
If Skillshare is already configured, keep its settings. For a first installation,
the following sets up the shared agent directory without importing existing
skills.

```sh
skillshare init --targets universal --mode merge --no-copy --no-skill --no-git
```

From the root of this repository, link each skill you want once.

```sh
skillshare link "$PWD/.agents/skills/gardner-review" --name gardner-review --enable --global
skillshare link "$PWD/.agents/skills/gardner-plan-review" --name gardner-plan-review --enable --global
skillshare sync --global --dry-run
skillshare sync --global
```

The link follows edits and branch switches immediately. Keep that checkout
on a trusted revision. Review updates in Git and fast-forward the checkout
to the approved revision. Use `skillshare sync --global` after adding a client
or changing the link. No need to update every project's files. Without
Skillshare, use the trusted skill folder directly.

## Review a plan

For example, ask `$gardner-plan-review Review docs/PROBLEM.md and plan.md with agy
Carbon, Claude Opus and Codex. Reconcile their findings and incorporate the
accepted changes into both drafts.` In Antigravity or other clients select
`gardner-plan-review`.

Every reviewer gets the same problem statement. If there is no separate
document, the coordinator can draft it from the request or plan.
Ask for feedback only to leave the documents unchanged. If you already have
reviews, supply them to skip fresh calls. The [manual procedure](.agents/skills/gardner-plan-review/references/clients.md)
keeps each reviewer on the same snapshot and checks for changes before editing.

## Review a change

In Codex ask `$gardner-review Review the current change and check related cases`.
In Antigravity or other clients select `gardner-review` or ask the client to
read the trusted SKILL.md. A direct review needs no dashboard, provider
configuration or extra reviewer.

To prepare independent prompts from a project with Git and Python 3.10+,
substitute its actual target branch. The default roster cycles through Codex
(`codex`), OpenCode Go DeepSeek (`opencode-deepseek`), OpenCode Go Qwen
(`opencode-qwen`) and Antigravity Carbon (`agy-carbon`), mixing behavior and
failure-path assignments across `--round` values.

```sh
packet="$HOME/.agents/skills/gardner-review/scripts/review_packet.py"
python3 "$packet" pair --base origin/main --head HEAD
python3 "$packet" pair --base origin/main --head HEAD --reviewers copilot-cli,cursor-agent
```

Choose one command. Inspect each prompt and give it to a fresh manual session.
The [coordination guide](.agents/skills/gardner-review/references/coordination.md)
covers `--meter`, `--ocr`, rotation, independent questions and repair verification.
Use Meter for supported plans only. It excludes clients below 10% in any
applicable window and fails closed if readings are unavailable; if Meter fails,
or neither `--meter` nor `require-meter` is specified, ask the user how to
proceed and which coding agents and models to use.

## Adopt project policies and CI

For a new or existing Git project, run the installer from this checkout.
GitHub's “Use this template” copies the full repository, including the skill
source. Use the installer to keep one shared implementation instead.

```sh
python3 scripts/adopt.py ../my-project --ci forgejo
python3 scripts/adopt.py ../my-project --ci forgejo --apply
```

Choose `--ci github` for GitHub or omit `--ci` for policies only. Preview
first. The installer adds missing policies, documentation and review rules.
It preserves existing policies, flags local review tools, and stops on
conflicting CI files. It never copies the skill or alters Git settings.
Tailor REVIEW.md, SECURITY.md, AGENTS.md, the OCR rules and local CI. For
existing installations compare project differences before removing vendored
skills and their packet tests. Keep any project checks.

CI verifies the checked-out revision and PR diff and prints a local command.
It requires no Skillshare installation, model credentials or access to Meter.
Test the shared implementation here with
`python3 -I -m unittest discover -s tests/gardner_review`.
