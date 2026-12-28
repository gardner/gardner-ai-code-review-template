# Independent manual reviews

Use the [packet helper](../scripts/review_packet.py) from the repository root.
A reviewer assigned one pass should perform it without recruiting others.
For coordination, use two fresh read-only sessions with the same acceptance
criteria and committed range. Reserve additional passes for an unresolved
question. Skip optional model work when focused checks settle the change.

## Prepare a pair

Use the actual PR target and current candidate. Refresh the target first.
Set `skill` to the folder containing the trusted SKILL.md. The example uses
the shared user installation. The helper needs Python 3.10+ and Git.

```sh
skill="$HOME/.agents/skills/gardner-review"
packet="$skill/scripts/review_packet.py"
base=$(git rev-parse origin/main)
head=$(git rev-parse HEAD)
python3 "$packet" pair --base "$base" --head "$head"
```

Apply the project's required flags to every invocation, including follow-ups.
The helper reads REVIEW.md from the target and lists committed changes. It
prints assignments without launching clients. Inspect each prompt before
sharing it. Omit credentials, private records and unapproved code.

- Give **behavior** to one reviewer and **failures** to the other. Keep
  findings separate until both return.
- The default order is Antigravity Claude (`agy-claude`), Codex (`codex`),
  Antigravity Gemini (`agy`) and OpenCode (`opencode`).
  Use `--reviewers copilot-cli,cursor-agent` or another ordered list to override
  `GARDNER_REVIEWERS`. Labels are for manual handoff. Pairs enforce model-family
  independence: `agy` (Gemini) and `agy-claude` (Claude) belong to different
  model families and may pair (while `claude` and `agy-claude` share the Claude
  family and will not be paired together).
  One label permits two sessions of the same client only if the project allows
  it and Meter is off.
- Use `--round N` to rotate reviewers across PRs. On successive review or
  repair iterations of the same change set, consider trying a new harness-model
  combination when eligible options are available (for example by incrementing
  `--round` or picking another pair from different model families, such as
  `agy-claude` paired with `codex` or `agy`). Under Meter's pace ranking, an
  untouched rolling pool like `agy-claude` (`pace: 0`, no active reset timer
  yet) can sit behind already-ticking pools at `--round 0`, so rotating
  `--round` helps put that quota to use and brings a fresh perspective.
- Use `--ocr` with a trusted target's `.opencodereview/rule.json` and pnpm to
  select files and rules via the pinned OpenCodeReview delegation CLI.
  Account for exclusions and deletions separately. `--patch` includes the
  entire diff up to 64 KiB for a single role. Inspect sensitive content first.

## Quota policy

Use `--meter` when requested. The exact marker
`<!-- gardner-review: require-meter -->` in the trusted target's REVIEW.md
also requires it. When neither `--meter` nor `require-meter` is specified, do
not assume offline defaults on the user's behalf: **ask the user what to do**
(whether to run with `--meter`, or which coding agents and models to use
offline). The helper itself still runs offline when explicitly invoked without
`--meter`.
The [quota helper](../scripts/review_quotas.py) reads a trusted host and port
from `~/.config/quota-review/meter` or uses `127.0.0.1:8765`. It requires a
Meter server exposing `/api/rank` and sends an HTTP GET to
`/api/rank?by=pace&min_left=10` without any project data. Never put the
address in Git.

Meter requires **at least 10% left in every applicable window** and ranks
eligible CLI/model pools by **pace** ("use it or lose it", prioritizing quota
ahead of its reset window). It covers Antigravity's `Claude + GPT` Anthropic
pool (`agy-claude`), Codex (`codex`), Antigravity's `Gemini` pool (`agy`) and
OpenCode (`opencode`), printing the recommended CLI and model for each
assignment. Confirm the actual model and billing route manually. Keep personal
plans interactive. Unmapped clients, failed, missing, pending, expired and
stale readings are ineligible. A pair requires two eligible reviewers from
different model families.

Meter checks **fail closed**: if Meter is unavailable, errors, or leaves fewer
than two eligible reviewers from different model families, stop—never silently
fall back or disable a required check. Report the failure and **ask the user
which coding agents and models to use** (or whether to wait and retry). A
required check that cannot run leaves a gap.

For a delayed launch, check again with
`python3 "$skill/scripts/review_quotas.py" agy-claude` (or `codex`, `agy`,
`opencode`) using the actual client. Retain completed work and reassign
only the outstanding question, e.g. `failures --paired-with agy-claude` when
`agy-claude` already covered behavior. If the completed pass used the legacy
`claude` client before its removal, include `claude` explicitly in
`--reviewers` for the follow-up so its pairing still resolves, and check its
quota manually: `review_quotas.py` no longer covers it.

## Reconcile and follow up

Apply the mandatory related-defect investigation to every substantive finding.
Record the reviewed head, actual model, question, evidence, coverage, affected
and cleared sites, gaps and disposition. Never authorize changes, a push or
a merge from a review. Check that the candidate is still current.

```sh
python3 "$packet" probe --base "$base" --head "$head" \
  --question "Can replay after an interrupted write duplicate the result?"
python3 "$packet" repair --base "$base" --head "$new_head" --since "$head" \
  --question "Do both retry paths now preserve the first result?"
```

Keep the required flags (`--meter`, `--ocr`) and pass the prior evidence to a
repair reviewer. On follow-up or repair passes of the same change set, you can
increment `--round` (or pick another eligible harness-model pair from different
model families) when you want a fresh perspective on the updated code.
Recompute from the target after a rebase. A failed, incomplete or quiet review
cannot clear prior findings.
