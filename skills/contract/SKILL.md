---
name: contract
description: Turn a spec, PRD, or feature description into a test-and-eval contract BEFORE any implementation. Tests cover deterministic behavior; evals cover judgment-based quality (LLM outputs, UX). Use when starting any feature, after /prd, or when the user says "write the contract", "contract this", "tests first". Do NOT start implementing the feature itself while this skill is active.
---

# Contract: tests and evals before code

The contract is the communication mechanism with the implementing agent (this session, a subagent, or Ralph). A well-written contract specifies intent more precisely than any prose prompt. Implementation is DONE only when the contract passes — that definition is what makes this agentic engineering instead of vibe coding.

## Steps

1. **Gather the spec.** Input is a PRD (from /prd), an issue, or a prose description. Extract every acceptance criterion. If criteria are missing or ambiguous, ask the user — at most 3 sharp questions — before writing anything.

2. **Classify each criterion:**
   - **Deterministic** (given input X, output/state Y) → automated test
   - **Judgment-based** (LLM output quality, tone, relevance, UX correctness) → eval: labeled examples + scoring rubric + LLM-judge prompt where applicable
   - **Unverifiable as written** → flag it; rewrite it with the user until it's one of the above. Never silently drop it.

3. **Write the failing tests** in the project's existing framework and style. If no test infra exists, set up the minimal viable one (e.g. vitest for TS) and say so explicitly. Tests must assert real behavior — a test that mirrors the implementation or asserts a mock was called is not a contract.

4. **Write the evals** for judgment-based criteria. Put them in `evals/` (or the project's convention): input cases, expected qualities, a rubric with pass/fail anchors, and a judge prompt if scoring is automated. Even 5 labeled examples beat zero.

5. **Checkpoint (STOP).** Present a table: criterion → verification mechanism → file. Get explicit approval before any implementation starts. This is human checkpoint #1 of the pipeline.

6. **Hand off.** After approval, implementation may proceed (interactively, via subagents, or /ralph). Remind whoever implements: the contract defines done. Then /gate verifies before merge.
