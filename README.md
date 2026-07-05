# claude-harness

My personal [Claude Code](https://claude.com/claude-code) harness. This is the scaffolding I wrap around the model to do production work as agentic engineering rather than ad-hoc prompting.

A raw model isn't an agent. It becomes one when a harness gives it state, tools, feedback loops, and enforceable constraints. This repo is my harness: the rule files, skills, and sub-agents that turn "generate some code" into a pipeline with a spec, a test-and-eval contract, an adversarial verification gate, and a learning loop.

## The pipeline

```
/prd  →  /contract  →  build  →  /gate  →  /retro
```

| Stage | What it does | Mine? |
|-------|--------------|-------|
| **/prd** | Turn an idea into a spec / acceptance criteria | integrated (see credits) |
| **/contract** | Turn the spec into failing tests + evals *before* implementing. Tests cover deterministic behavior; evals cover judgment-based output. The contract is the definition of done. | ✅ mine |
| build | Implement against the contract (interactively or delegated) | — |
| **/gate** | Pre-merge verification: contract coverage, real test/build output, an adversarial `verifier` pass, a security pass on sensitive surfaces, and a behavioral spot-check. Produces PASS/FAIL — never merges on its own. | ✅ mine |
| **/retro** | End-of-session flywheel: mine the session for failures and corrections, distill each into one preventive rule routed to the right `CLAUDE.md`. | ✅ mine |

Two human checkpoints — approving the contract, and deciding on the gate's report — keep this **orchestrator-with-oversight**, not autopilot.

## What's in here (mine)

- **`skills/contract`** — spec → test-and-eval contract, with an approval checkpoint before any implementation.
- **`skills/gate`** — the answer to the "80% problem": verification before merge, including a parallel adversarial review for larger diffs.
- **`skills/retro`** — the flywheel that turns each session's mistakes into durable configuration, so the harness compounds instead of drifting.
- **`skills/diff-review`** — a hard-coded code-review pipeline: resolve the diff, **ingest and de-dupe against feedback already on the PR** (review bots, teammates — the differentiator), build a blast-radius context pack, fan out independent reviewers, adversarially verify every finding, and print one fixed-format report. Ships with:
  - **`blast_radius.py`** — a deterministic (no-LLM) reader that recovers directed callers/callees, hub centrality, and community-spread from a code graph.
  - **`hooks/readonly-autoapprove.py`** — a `PreToolUse` hook with a quote-aware shell parser that auto-approves *provably* read-only calls so review runs don't stop for permission (never denies, never blocks).
- **`skills/arch-review`** — a ticket-review pipeline: clarify → parallel architectural review + independent complexity scout → adversarial verify → dev-facing Technical Scope + draft subtasks → per-doc fact-check fan-out against the live code. Translates business vocabulary into real code nouns, and produces paste-ready scope docs. Uses **registered** sub-agents (`agents/`) kept in sync with the skill's reference copies by **`sync-agents.sh`**.
- **`agents/verifier.md`** — an adversarial sub-agent that assumes the change is broken until it proves otherwise. Hunts business-logic assumptions, edge cases, integration seams, hallucinated dependencies, and tautological tests.
- **`hooks/smart-lint.sh` / `smart-test.sh`** (+ `common-helpers.sh`) — project-type-aware lint/test hooks that run on every edit (Go/Python/JS-TS/Rust/Nix). My earliest harness work — kept for completeness; less polished than the rest.
- **`CLAUDE.md`** — my always-loaded global rules: the pipeline, code standards, and the flywheel section `/retro` writes into.

## What I integrate but did *not* write (credits)

Honesty matters more in a repo about verification than anywhere else. These are other people's tools that my workflow uses or references — not my work:

- **prd**, **check/next/prompt** — third-party skills/commands I use.
- **vibe-security** — security-audit skill (not mine).
- **claude-council** — multi-advisor deliberation skill, after Karpathy's LLM Council (not mine).
- **ralph** — autonomous-agent runner my pipeline can hand off to (not mine).
- **[graphify](https://github.com/Graphify-Labs/graphify)** — the third-party code-graph tool that `diff-review`'s blast-radius step reads. `blast_radius.py` (the reader) is mine; the graph tool is upstream's, and the step is optional (ripgrep fallback when no graph exists).

## Roadmap

- Add sanitized case studies (e.g. a verification gate catching a real defect static review missed).

## Based on

The design of this harness follows the framework in the whitepaper **"The New SDLC With Vibe Coding: From ad-hoc prompting to Agentic Engineering"** by **Addy Osmani, Shubham Saboo, and Sokratis Kartakis** — available on [Kaggle](https://www.kaggle.com/whitepaper-the-new-SDLC-with-vibe-coding).

The concepts I'm applying here come from that paper:

- **The factory model** — your output is the *system that produces code*, not the code itself.
- **Harness engineering** — `agent = model + harness`; most agent failures are configuration failures, not model failures.
- **The vibe-coding → agentic-engineering spectrum** — the differentiator is how much structure, verification, and human judgment surround the model's output; tests + evals are what move you along it.
- **Context engineering** — static vs. dynamic context, with skills as progressive disclosure.
- **Conductor vs. orchestrator** — this pipeline is built for the orchestrator mode: specify, delegate, verify.

Credit for the framework is theirs; the skills, agents, and rule files in this repo are my implementation of it.

## License

MIT — see [LICENSE](./LICENSE).
