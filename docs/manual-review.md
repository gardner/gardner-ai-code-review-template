# Run a manual review

Start with one concrete outcome, a passing control, the supported environments
and the failures that would block a merge. Run the relevant project checks.
Use trusted tooling and committed Git history. Keep provider credentials out of CI.

## Prepare one pair

From the repository root, fetch the target and name both commits. Substitute
your PR's actual target for `origin/main`. For an unpublished candidate, commit
the changes on your branch first.

```sh
git fetch origin
packet=.agents/skills/gardner-review/scripts/review_packet.py
target=$(git rev-parse origin/main)
candidate=$(git rev-parse HEAD)
python3 "$packet" pair --base "$target" --head "$candidate" \
  --question "After an interrupted export, can the user still open the last good file?"
```

Replace the question with your acceptance criterion. The helper uses the
merge base for the diff and reads [REVIEW.md](../REVIEW.md) from the trusted
target. Uncommitted edits have no effect. If reviewing an unfamiliar branch,
run a known-good copy of the helper by absolute path from the repository root.

The output contains two separate prompts. Inspect each before sharing. Start
fresh independent sessions in your selected clients. Supply each with its own
prompt and the same context. Allow read-only inspection of the named revision.
Keep findings separate until both return. A reviewer receiving an assignment
can work directly from that prompt without installing the skill.

Use `behavior` or `failures` instead of `pair` to print just one prompt.
For a reviewer without Git access, add `--patch` to a single assignment.
It includes the whole textual diff, including paths excluded by OCR. The
helper rejects patches over 64 KiB. Supply reviewed excerpts for larger
changes and record any gaps. Binary changes require separate inspection.

## Choose clients and rotate the work

Assign one name per client, separated by commas. These labels describe who
receives the prompts. The helper never invokes a client. Use the same list
and round for every pass on an issue. The default list remains
`claude,codex,opencode,agy`.

```sh
# A portable rotation for this shell.
export GARDNER_REVIEWERS=codex,claude,copilot-cli,cursor-agent
python3 "$packet" pair --base "$target" --head "$candidate" --round 2

# Override the list for one command. Two sessions of one client also work.
python3 "$packet" pair --base "$target" --head "$candidate" --reviewers claude
```

With the exported list, each round moves the first assignment one place.

| `--round` | Behavior | Failures | Probe | Repair |
| --- | --- | --- | --- | --- |
| 0 | Codex | Claude Code | Copilot CLI | Cursor Agent |
| 1 | Claude Code | Copilot CLI | Cursor Agent | Codex |
| 2 | Copilot CLI | Cursor Agent | Codex | Claude Code |
| 3 | Cursor Agent | Codex | Claude Code | Copilot CLI |

Round zero is the default. The list wraps for any number of clients. A pair
always prints just two prompts. Advance once per issue for diversity. Record
the actual model since clients may share a model. Use a probe or repair only
for an unresolved question. If a session fails, keep the other review and
reassign only the missing question.

For GitHub Copilot CLI, start `copilot`. The label `copilot-cli` identifies
that client. Use `/skills reload` if you installed the skill during a session.
For Cursor Agent, start `cursor-agent --mode ask` or `agent --mode ask`.
If the client lacks skill discovery, paste the prepared assignment or refer it
to `.agents/skills/gardner-review/SKILL.md` in the trusted checkout.

For the default pair, start `claude` and `codex --sandbox read-only` separately.
Restrict tools to the approved scope. For OpenCode or Antigravity (`agy`),
use a fresh session, confirm the actual model, and refuse edits. The template
includes an optional OpenCode v2 example for a pasted patch. Merge only its
agent entry into your chosen profile. It denies tool use, so supply any
relevant unchanged code manually.

## Investigate and verify

Apply the mandatory related-defect investigation in [REVIEW.md](../REVIEW.md).
For example, if an export removes the previous file before a replacement is
ready, check scheduled exports, manual retries and cleanup for the same ordering.
Reproduce each failure separately. Add tests for failed writes and a successful
replacement. Fix the confirmed cases together.

```sh
python3 "$packet" probe --base "$target" --head "$candidate" \
  --question "Can a cleanup retry remove the last good export?"

# After committing the repair, keep the original target policy.
new_head=$(git rev-parse HEAD)
python3 "$packet" repair --base "$target" --head "$new_head" --since "$candidate" \
  --question "Does the last good export survive a failed write and retry?"
```

A repair reviews only the delta since the previous head. Carry the known
findings and regression evidence into it. After a rebase, changed requirements
or a moved target, prepare a new pair against the current target. Before merging,
check the live head, feedback, approvals, project tests and user authorization.

Keep a short record in the project's work notes. Exclude private material.

```text
Issue / acceptance criterion / target / merge base / head / round
Question / reviewer / model / reviewed paths / incomplete work
Broken rule / original trigger / related sites / passing control
Disposition / repair commit / regression evidence / remaining gaps
```

## Optional OpenCodeReview delegation

With pnpm available, add `--ocr` to the same command. The first invocation can
download [OpenCodeReview](https://github.com/alibaba/open-code-review) 1.14.12.
The helper calls only `delegate preview` and `delegate rule`. It shows exclusions
alongside the complete Git inventory and never starts native inference. Edit
[the path rules](../.opencodereview/rule.json) on the target, most specific first.
If OCR fails, the command exits with an error. Omit `--ocr` to choose Git only.

If using native OCR interactively, assign it one distinct question instead of
repeating a review. Use only an approved provider, model and billing route.
For an Alibaba Personal Token Plan, keep the account profile local, use only
`qwen3.8-max` for Qwen, and stop if unavailable. See the
[plan usage terms](https://www.alibabacloud.com/help/en/model-studio/token-plan-permissions-and-usage).
