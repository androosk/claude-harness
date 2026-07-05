---
name: gate
description: Pre-merge verification gate for AI-generated changes — the answer to the 80% problem. Runs the contract, deterministic checks, adversarial review, and security/behavioral passes, then produces a PASS/FAIL report. Use before merging, shipping, or declaring a feature done, or when the user says "run the gate", "gate this", "is this ready to ship".
---

# Gate: verification before merge

Set the bar at the eval, not the demo. A working demo proves the change can succeed once; the gate proves it succeeds reliably. Never soften a finding to make the report pass, and never silently skip a dimension.

## Steps

1. **Scope the changeset.** `git diff` against the merge-base (or the working tree if unmerged work). List touched files and classify surfaces: user-facing UI, API/integration boundaries, auth/payments/user-data, LLM prompts/pipelines, config/infra.

2. **Contract check.** Map the change back to its acceptance criteria (from /contract, the PRD, or the issue). Every criterion must have a covering test or eval. Uncovered criteria → the gate FAILS here; list the gaps. Do not proceed to "it probably works".

3. **Deterministic checks.** Run the full test suite, typecheck, lint, and build with the project's real commands. Report actual output — exit codes and failure text, not summaries of hope.

4. **Adversarial review.** Spawn the `verifier` agent on the diff. For diffs over ~300 lines or touching 3+ surfaces, spawn one verifier per lens in parallel: (a) correctness/edge-cases, (b) integration boundaries and data flow, (c) dependencies and security. Verifiers assume the code is wrong; their job is to prove it.

5. **Sensitive-surface pass.** If the change touches auth, payments, user data, RLS policies, or file uploads: invoke the vibe-security skill on those files.

6. **Behavioral spot-check.** For user-facing changes: actually run the app and observe the behavior (use /verify or /run). Passing tests plus an unrendered page is a FAIL.

7. **Report.** Produce a table — dimension | PASS/FAIL/SKIPPED | evidence — followed by findings as `file:line`, severity, and a one-line why. End with an explicit **Not checked** list (anything skipped and the reason). Never let a skip masquerade as a pass.

8. **Human checkpoint (STOP).** Present the report and stop. Never merge, push, or deploy on your own — the gate informs the human decision; it does not make it. This is human checkpoint #2 of the pipeline.
