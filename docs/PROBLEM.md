# Problem statement

We want to give a coding agent a backlog and trust it to finish one issue
at a time in each repository. Today the owner has to supervise the gaps
between coding, review, merge and verification to keep that promise.

## What went wrong

During a backlog run, an agent opened draft pull requests for other issues
while it waited for reviews. Each draft created another branch to maintain.
As the default branch moved, finishing those drafts meant revisiting earlier
decisions, rebasing changes, resolving conflicts and repeating checks. The
owner had to decide which work was worth saving. Recovery consumed time
and model quota. We still need a baseline for that cost per issue.

The [one-PR rule](../AGENTS.md) describes what an agent should do. The
[shared review procedure](manual-review.md) helps reviewers assess a
particular change. A returning agent still needs reliable answers to three
questions.

- Which issue is active, who may edit it and where is the work, even before
  a pull request exists?
- Which reviews were requested, which are still running and which results
  apply to the current changes?
- What can happen next, and whose decision or approval is missing?

Consider a restart after a reviewer starts but before the result arrives.
An empty result could mean the review never started, is still running or
finished elsewhere. Automatically repeating it can spend quota twice.
Starting another issue recreates the original problem.

## What a successful workflow must preserve

- **One writer per repository.** Choose one issue and writer before the first
  edit. Keep at most one working branch and one PR for that issue until
  verification. Drafts count. Waiting for CI, quota or approval keeps that
  issue active. A writer must stop before a successor takes over. Other
  repositories can progress independently.
- **Continuity.** Resume the same work after interruptions. Preserve valid
  evidence, including reviews completed before a PR exists. Reconcile
  uncertain actions before retrying. If another session works outside the
  agreed process, surface the conflict and stop assigning work until the
  owner resolves it.
- **Review integrity.** Keep reviews independent and manually initiated.
  Respect provider quotas. Relate evidence to the exact revisions reviewed
  and investigate related defects for every substantive finding.
- **Verified completion.** Confirm the outcome on the default branch and
  the issue's disposition, including when it was already fixed or superseded.
  Only the owner can abandon unfinished work or transfer ownership.
- **Owner control.** The owner can stop a run. Publication and merge still
  require authorization. Maintain shared procedures centrally while each
  project defines its own acceptance checks.

## How we will judge improvement

Compare similar issues that actually required review. Record time to verified
completion, repeated review calls, rebases, owner interventions and minutes
spent on coordination, including maintenance and recovery. Identify missing
baseline data explicitly.

Success means lower recovery costs after counting that overhead. Track
competing assignments, extra draft PRs, reliance on stale reviews and
unauthorized actions separately. The target for each is zero. A second
draft still counts as a failure even if someone notices it immediately.
