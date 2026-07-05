# Global rules

## Workflow
Production pipeline: /prd → /contract → build → /gate → /retro. Skip steps only for throwaway prototypes; say so out loud when you do.
- Before implementing a feature, confirm a spec or acceptance criteria exist. If not, draft them and get approval first (/prd for anything non-trivial).
- Turn the spec into a test-and-eval contract before implementing (/contract): failing tests for deterministic behavior, evals for judgment-based output. Get it approved before writing the implementation. If the project has no test infra, say so and propose the minimal setup instead of skipping.
- Never report work as done without running the relevant tests/build and showing actual output.
- Changes touching auth, payments, user data, or uploads get a security pass (/vibe-security) before being presented.
- Before merging or shipping AI-generated changes, run /gate.

## Code
- TypeScript strict. No `any` without a justifying comment. Validate external data at boundaries with Zod.
- Prefer extending existing files and patterns over creating new ones; match surrounding style.
- No new dependencies without stating why an existing one can't do the job.

## Flywheel
<!-- /retro appends rules here when an agent misbehaves. Keep this file under ~30 lines; push project-specific rules into that project's CLAUDE.md. -->
- If the working tree contradicts the conversation (files changed that this session didn't change), stop and reconcile with `git status`/`git log`/`git diff` before doing anything — another session likely touched the tree. Never "fix" changes you can't account for.
