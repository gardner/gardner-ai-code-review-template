# Review contract

Check the assigned question against the stated acceptance criteria. Keep the
review read-only and report the exact revision, evidence and unexamined paths.
A change to this document takes effect after it reaches the trusted target.

## Mandatory related-defect investigation

1. State the rule that failed. Give the trigger, expected and observed result,
   impact, and a precise location. Look for evidence that contradicts the claim.
2. Search for the same assumption in unchanged callers, alternate entry points,
   wrappers, retries and cleanup. Trace behavior even when the syntax differs.
3. Test each suspected site independently. Include a failing case and a nearby
   passing control, or explain what prevented reproduction.
4. Group by cause. Record confirmed siblings, cleared sites and remaining gaps.
   Separate introduced regressions from existing defects and unclear intent.
5. The implementing agent repairs confirmed in-scope cases together and adds
   regression coverage. Recheck each original trigger after the fix. Preserve
   unresolved evidence across review rounds.

## Project checks

- Follow one successful user action through its callers. Which result must stay
  compatible for existing clients?
- Interrupt the operation after its first side effect. Can retry duplicate work
  or lose the last valid result?
- Identify a broken implementation the new test would catch. Distinguish an
  exercised assertion from a skipped case.

Report actionable findings first. If there are none, report coverage and gaps.
