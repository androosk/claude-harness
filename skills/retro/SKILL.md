---
name: retro
description: End-of-session harness flywheel. Mines the session for agent failures, user corrections, and repeated friction, then distills each into a preventive rule for CLAUDE.md or a proposed skill. Use at the end of a work session or when the user says "retro", "run the retro", "what should the harness learn".
---

# Retro: the harness flywheel

Most agent failures are configuration failures — a missing rule, a vague instruction, an absent guardrail. Each session is evidence about where the harness leaks. This skill turns that evidence into configuration, which is what makes the harness compound instead of drift.

## Steps

1. **Mine the session.** Scan the conversation for: moments the user corrected course or re-explained something; wrong assumptions that survived several turns; tool calls that failed and were retried blind; rules in CLAUDE.md that were violated; any step of the pipeline (/prd, /contract, /gate) that was skipped and later regretted.

2. **Distill each into one preventive line.** A good rule is checkable and specific ("run `pnpm typecheck` before presenting TS changes"), not aspirational ("be more careful with types"). Discard incidents that were one-off, not structural.

3. **Route each rule:**
   - Universal workflow behavior → global `~/.claude/CLAUDE.md` (under `## Flywheel`)
   - Stack- or repo-specific → that project's `CLAUDE.md`
   - A repeated multi-step *procedure* (not a one-liner) → propose extracting a new skill instead; a rule file is the wrong home for procedures

4. **Propose the exact diff** to each file before applying. Apply on approval.

5. **Prune.** Static context is paid for on every interaction. If a CLAUDE.md exceeds ~30 lines, propose merging overlapping rules or demoting stale ones. A rule that hasn't prevented anything in months is a candidate for deletion.
