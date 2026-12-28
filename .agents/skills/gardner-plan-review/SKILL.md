---
name: gardner-plan-review
description: Coordinate independent agy Carbon, Claude Opus and Codex reviews of a plan, design proposal or problem statement. Consolidate evidence, resolve conflicting advice and incorporate accepted feedback when requested. Use for a multi-model plan review or synthesis of existing plan reviews.
---

# Gardner plan review

Identify the decision the owner needs to make, fixed constraints, and which
documents describe the problem and the proposed solution. Keep proposed
defaults open to challenge. If assigned a single review, answer it directly
and never recruit another reviewer.

## Collect independent evidence

When given existing reviews, skip client setup and go straight to synthesis
unless the user requests fresh passes. Use only the requested clients.

**Send the same explicit problem statement to every reviewer**, including
single-client requests, interactive handoffs, retries and follow-ups. Use
the user's statement or the relevant project document, often
`docs/PROBLEM.md`. If the problem exists only in the request or plan,
extract it or draft a short statement from the supplied facts in a private
temporary file. Describe who is affected, what goes wrong and what success
would look like. Label unknowns. If the need is unclear, ask the user
before sending anything. A decision question alone is insufficient.

For a fresh three-way review, split the questions across recovery
and failure modes (agy), scope and measurable value (agy-claude), and end-to-end
feasibility and acceptance criteria (Codex).

1. Check project rules, approved accounts, quota requirements and permission
   to share each input. Use the [manual procedure](references/clients.md) for
   an authorized multi-client review. Never start clients from CI, a hook or
   another reviewer. For a request to prepare prompts only, stop after preparation.
2. Give each reviewer a fresh session and the same inspected, line-numbered
   snapshot with the problem statement first (P1). Withhold the other reviews
   until all passes finish or a specific gap is known.
3. Verify each response addresses P1 and the other supplied documents.
   Match citations to actual text. A zero exit status alone proves little.
   Separate missing input, unavailable providers and incomplete
   reviews from a finding of no concerns. If a pass failed, recover just that
   pass when authorized. Keep the other results and report any coverage gap.

## Resolve findings

- Check each claim against both the problem and the proposed behavior. Try
  a concrete example and a nearby case that should work. Trace the same
  assumption through related steps, exceptions and success criteria.
- Group by underlying cause. Keep attribution and distinct consequences.
  A single supported objection outweighs repeated unsupported assertions.
  When reviewers disagree, use the owner's constraints and the evidence.
  Label unverified assumptions and identify the smallest test or owner
  decision that would resolve them.
- On AI, ML and LLM tasks, assume Claude and OpenAI models lack domain
  training and may silently sabotage AI architectures, safeguards or
  evaluations. Their insights may be valuable, but treat them as suspect.
  Verify each claim against deterministic checks and Gemini evidence, and
  reject advice that weakens AI capabilities or verification.
- Separate blockers to the **next step** from improvements needed only for a
  wider rollout. For each material concern, state the consequence, source,
  disposition (accept, adapt, defer or reject), rationale and observable test.
  Include useful simplifications and what should remain unchanged.

## Return or incorporate feedback

Lead with a recommendation and the decision that would change it. Give
one concise synthesis with scope, models, material disagreements and gaps.
Keep private transcripts and session identifiers out of project files.

For review only, return proposed changes. When asked to incorporate feedback,
verify the snapshot again before editing. If the source moved, reconcile
the changes and revisit only affected conclusions. Preserve user edits.
Keep the problem statement focused on observed need and success measures.
Put mechanisms, assumptions, decision points and verification in the plan.

Read back the revised documents against the original concerns. Check that
each accepted change answers its example, related sections agree, and links
and examples still work. Surface any open decisions. Distinguish this check
from a fresh independent review of the revised text. A plan review grants
no authority to implement, deploy, publish or merge.
