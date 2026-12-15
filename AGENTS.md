# Working on this repository

## One issue and one PR at a time

Before starting, check open PRs including drafts, `git status -sb`,
`git branch -vv` and `git worktree list`. Resume active work first. Confirm
ownership if unclear. Start new work from the updated default branch.

Explain the problem, acceptance criteria, supported cases and plan. Work on
one branch. Write a failing test first where practical, then verify the repair.
Keep any delegated work inside the current issue.

While waiting for checks, reviews or approval, stay on that PR. Do not start
another issue, branch, worktree or draft PR. When blocked, report the evidence
and the decision needed, then stop. Resume the queue only after merge and
verification or explicit abandonment by the user.

## Before publishing

Read [REVIEW.md](REVIEW.md), [SECURITY.md](SECURITY.md) and the
[review guide](docs/manual-review.md). Follow the
[gardner-review skill](.agents/skills/gardner-review/SKILL.md) for substantive
changes. Run focused project checks first. In two fresh manual sessions,
give the selected reviewers separate questions on the same commits. Use
the user's choice of clients and keep the findings independent. Skip model work
for mechanical changes fully covered by deterministic checks.

**Mandatory related-defect investigation** applies to every substantive finding
from any source. Verify the premise and search all related paths before editing.
Repair confirmed in-scope cases together with regression tests. Record the
reviewed SHA, question, model, evidence, gaps and disposition. Recheck open
findings after repairs. A failed review stays incomplete.

Resolve feedback with evidence on the same PR. Verify the current head, required
checks and approvals. Merge only with user authorization. Verify the merged
revision on the default branch before moving on.

## Review tooling

If `tests/gardner_review` is present, run
`python3 -m unittest discover -s tests/gardner_review` after changing the tooling. Add project-specific checks here when adopting the template.
Do not run model jobs from hooks, CI or other reviewers.
