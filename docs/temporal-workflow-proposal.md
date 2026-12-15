# One active issue per repository with Temporal and SQLite

**Draft for review** · No implementation or rollout authorized

## Decision requested

Approve a recovery experiment in a disposable repository. Hold the five-issue
Disco pilot until the experiment passes and the owner reviews the results.
Leave Firmstead and Aotearopia outside this pilot.

The [problem](PROBLEM.md) is losing control of work while waiting. **A
repository waiting on a review can offer only the current issue.** The
writer can end its session without opening another draft. Other repositories
can progress independently.

Temporal would serialize assignments and remember pending work across
sessions. An agent with independent Git or forge access can still bypass
the workflow. The pilot must detect a competing draft and stop. The
[first review](#review-of-the-first-draft) identified a decision for the
owner before live use. Is detection sufficient, or must only the operator
have permission to publish? If prevention is required, restrict access
before using the workflow on a live repository.

## What resuming should feel like

Suppose the machine restarts after the operator requests the second review.
The owner and the next session should see the same answer.

```text
disco   issue #42   draft PR #51   writer A   attempt 3
Range   base 9b74ec1   head 71c3ac9
Done    focused checks and behavior review
Open    failure review requested, result unknown
Next    locate that review before requesting another
Claim   denied to writer B
```

If the reviewer finished, record that result. If the reviewer never started,
the operator can reissue just that question. If nobody can tell, pause.
A timeout never transfers ownership.

## Smallest pilot

| Where | Responsibility |
| --- | --- |
| This template | One Python workflow, CLI, worker and read-only Git and Forgejo checks. Reuse the [shared review skill](../.agents/skills/gardner-review/SKILL.md). Defer GitHub support. |
| User account | One local Temporal service and one worker as restartable systemd user services. Map participating checkouts to their forge identities. |
| Each project | Its own acceptance checks, instructions and review rules. Point to the shared CLI. |
| Git and Forgejo | Authoritative branches, revisions, PRs, checks, approvals and issue disposition. |

Use one approved, read-only revision of the shared tools throughout the run.
Drain active runs before upgrading. Read project policy from the trusted
target. The writer cannot relax that policy through the proposed change.
Keep credentials, raw diffs and transcripts out of workflow history.

### Local persistence

Illustrative command for initial setup only.

```sh
umask 077
mkdir -p "$HOME/.local/share/temporal"
temporal server start-dev \
  --ip 127.0.0.1 --ui-ip 127.0.0.1 \
  --db-filename "$HOME/.local/share/temporal/temporal.db"
```

[The CLI persists state with this flag](https://docs.temporal.io/cli/command-reference/server).
[Temporal limits SQLite to development and testing](https://docs.temporal.io/self-hosted-guide/small-deployment).
Only explicit first-time setup may create the database. Record its expected
location in the user configuration outside the SQLite directory. Normal
startup requires both that record and an initialized database that passes
an integrity check. Stop on missing, empty, corrupt or inconsistent state.
Move to a supported database before relying on irreplaceable history.

Git and Forgejo cannot recover an unpublished assignment or a manual review.
Keep the existing review notes outside the database in an owner-only folder
per issue. Include the writer, checkout, attempt, review requests, exact
revisions, outcomes and unresolved findings. Reuse these notes for recovery
without maintaining a second queue. After loss, the owner reconciles them
with Git, the forge and the reviewers. Restore verified evidence only.
Pause if ownership or an in-flight request remains uncertain.

## Who can move the issue forward

The owner starts an explicit [backlog run](goal.md) with an issue limit.
Use one [Workflow ID](https://docs.temporal.io/workflow-execution/workflowid-runid)
per forge host and stable repository ID in a single namespace, across all
clones and worktrees. Reject competing starts. Serialize claims within the
workflow before granting a writer permission to start.

The CLI would offer `start`, `claim`, `status`, `check`, `record`, `pause` and
`resume`. Once assigned, the writer checks the issue against current
behavior and runs focused tests before requesting a review. Prefer removing
obsolete code when that meets the acceptance criteria.

| Action | Decision and evidence |
| --- | --- |
| Claim | Inspect registered checkouts, branches, dirty worktrees, open PRs and drafts. Resume existing work first. Pause on conflicts. Otherwise select the highest-priority ready issue and bind one writer, checkout, branch and attempt before editing. |
| Record progress | The current writer can submit progress and check references for this issue and attempt. Reject stale attempts and deduplicate repeated requests. Writer reports cannot approve a review or release the issue. |
| Transfer or abandon | The owner confirms the old writer has stopped and accounts for outstanding edits, PRs and reviews. Invalidate the old attempt. Transfer the same issue or explicitly record its abandonment. |
| Finish with a PR | Before an authorized merge, refresh the target, head, checks, reviews, findings and approvals. After merge, verify the merge result on the default branch, run acceptance checks and confirm issue disposition. Failed verification retains the issue. |
| Finish without a PR | For an existing fix or superseded issue, require default-branch evidence, applicable checks and owner confirmation of the disposition. An unsupported assertion keeps the issue active. |

Each selected issue counts once toward the limit, including abandonment or
completion without code. A transfer or retry does not consume another place.
Refresh the backlog after release. Stop at the limit or when no work is ready.

The operator manually starts coding and review sessions. Only the owner
confirms decisions such as transfer, abandonment, review exceptions and
resume. This pilot trusts the local operator. A CLI role label cannot
authenticate an owner on a shared account. Exercise those decisions with
the human present. Publishing, merging and closing issues still need their
own authorization. Never replay an interrupted action before checking its
actual result.

This applies [Principles of Loop Engineering](https://jonathannen.com/principles-of-loop-engineering/)
to the existing [one-PR policy](../AGENTS.md). A wait limits new work, the
project defines success and the writer cannot change its own instructions.

## What review evidence counts

Reuse [manual review](manual-review.md) and the existing
[quota rules](../.agents/skills/gardner-review/references/coordination.md).
Rotate eligible clients between issues. With Meter enabled, wait if fewer
than two eligible clients from different model families qualify. Every applicable window needs a current
reading of at least 10% remaining. Keep personal plans interactive.

1. **Before launch**, record the assignment ID, issue, attempt, question,
   client, base and head. Reserve separate behavior and failure reviews.
   Treat a reservation with no result as potentially in progress.
2. **On return**, require an independently checkable reference or operator
   confirmation of the actual model, question, exact revisions, evidence
   and gaps. Reconcile a late result against the current assignment. A
   writer's self-report alone cannot clear a review.
3. **After feedback**, perform mandatory related-defect investigation for
   every substantive finding. Verify the premise, inspect related paths,
   record affected and cleared sites, repair in-scope cases together and
   add regression checks. Unresolved findings block completion.
4. **When revisions change**, retain old results as context. A new base or
   rebase requires reassessing the whole range. For a head-only repair,
   each role must confirm coverage on the new range. A focused recheck
   can satisfy its own role if it accounts for all changes since its prior
   review. It cannot satisfy the other role. Reuse both results when the
   range and accepted evidence are unchanged. Only the owner can confirm
   a project-permitted mechanical exemption backed by deterministic checks.

## Detecting conflicts and stopping

Immediately before each commit, push, PR creation or merge, the acting
session calls `check` with its issue, attempt, checkout, expected base and
current head. Refuse a stale attempt, changed range, pause, stop or outage.
Use revision preconditions on the actual operation where available. If the
target can move between check and write, recheck the outcome. Neither a
local hook nor a prior check can guarantee exclusion of a direct writer.
Do not transfer work while the previous writer can still act.

Use a [Query for status and Updates for changes](https://docs.temporal.io/develop/python/workflows/message-passing).
Run bounded read-only checks in [Activities](https://docs.temporal.io/activities).
Reconcile before handoffs, on evidence submission and once a minute
while an issue is active. Show the last successful observation in status.
A failed check or an observation older than five minutes blocks assignments.

Pause and alert the owner on an unexpected competing branch or PR, two
unsuccessful repairs of the same finding or failed post-merge verification.
Quota waits do not count as repair attempts. Check a per-project pause and
the owner-controlled `~/.config/gardner/STOP` before every handoff.
Already running commands may finish. An unavailable controller means no
new work.

## How we decide whether to expand

First exercise these cases in a disposable repository.

| Trial | Required observation |
| --- | --- |
| Race two clones before a PR exists | One claim succeeds. A writer cannot authorize transfer or abandonment through a progress report. |
| Suspend A before a write, stop or simulate transfer, then resume A in the fixture | The cooperating client aborts before writing. A late update fails. Repeat with a changed target. Test direct bypass separately. |
| Open an extra draft outside the CLI | A healthy worker detects it at the next check, pauses and alerts the owner within five minutes. Record the extra draft as a failure of prevention. |
| Restart during a review and after one result | No duplicate request. Recover only the missing answer. Reject an unverified result. |
| Change just the base, then separately test a head-only repair | List the exact outstanding roles and checks in both cases. A stale result cannot unblock merge. |
| Interrupt a merge, fail an acceptance check and try a no-change issue | Reconcile the merge once. Retain failed work. Release an already-solved issue only with evidence. |
| Remove, empty and corrupt a test database in separate mid-review trials | Startup blocks claims. Recover an independently documented result without another call. With missing notes, keep the review unresolved. |

Before a live pilot, select five comparable completed Disco issues and
five candidates likely to require review. Record the [baseline measures](PROBLEM.md#how-we-will-judge-improvement)
from available records. Mark missing observations unknown. If recovery cost
is unknown, measure a manual baseline first. Compare per-issue counts,
elapsed time and operator minutes, including setup, maintenance and recovery.
Require at least one actual review wait and resumption.

Expand only after a separate owner decision, zero breaches of the one-issue,
evidence and authorization rules, and a measured reduction in recovery
effort after overhead. Five issues can expose problems but cannot establish
long-term reliability. To roll back, pause assignments, reconcile the
current issue, stop both services and resume that issue manually.

## Review of the first draft

The reviewers considered the same working copies of the problem
(`dd1135a2e2f5`) and proposal (`a9a481b53f06`). These are SHA-256 prefixes.
All three recommended revising the draft before live use. Carbon's
resumed pass focused on two recovery risks. The following decisions are
proposed revisions. The recovery trials have yet to run.

| Review | Disposition |
| --- | --- |
| agy Carbon High flagged a former writer acting after handoff. | Add a last check before each write and test a stalled writer. Defer Git hooks because they cannot prevent writes outside the controlled path. |
| Carbon flagged silent database recreation and loss of unpublished evidence. | Separate first setup from restart. Retain minimal review notes independently and test recovery with and without them. |
| Claude Opus 5.5 questioned whether the worker prevents extra drafts and saves enough effort. | Narrow the experiment to Forgejo. Test a deliberate bypass and count recovery and operating costs against a manual baseline. |
| Opus suggested deferring quota checks. | Reuse the existing manual quota procedure wherever required. Defer new integration work. |
| Opus and Codex questioned who can clear a review or give up an issue. | Separate writer progress from owner decisions. Require independent evidence or operator confirmation. |
| Codex flagged interrupted review requests, revision changes and issues already resolved. | Record intent before launching a reviewer. Recheck both roles on a changed range and require evidence for completion without a PR. |
