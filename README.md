# claude-harness

My personal [Claude Code](https://claude.com/claude-code) harness. This is the scaffolding I wrap around the model to do production work as agentic engineering rather than ad-hoc prompting.

A raw model isn't an agent. It becomes one when a harness gives it state, tools, feedback loops, and enforceable constraints. This repo is my harness: the rule files, skills, sub-agents, hooks, and deterministic helpers that turn "generate some code" into a pipeline with a spec read from the tracker, a tests-first contract, an adversarial review gate, and a periodic sweep that turns what the later gates caught into rules at the earlier ones.

Everything here is a sanitized copy of what I run every day on a real team's codebases. Employer, product, repo, and people names are replaced with placeholders; the procedures are unchanged.

## The pipeline

```
/sprint-status ──► /dev-flow ─────────────────────────────────────► PR ──► merge
                    │  ticket → worktree → tests-first → fresh-instance /diff-review → hand-off
                    │
   /arch-review ────┘  (upstream: turns a ticket into a scope a dev can build without deciding it)
   /ai-responses       (beside: anything that goes out under my name)
   /reader-page        (beside: anything written for me to read, and the decisions I owe)
```

| Stage | What it does | Where |
|-------|--------------|-------|
| **/arch-review** | Reviews a tracker ticket against the code: a duplicate sweep across the project's open tickets (the same work gets filed twice in different words), a clarification pass, then an architectural review and an independent complexity scout in parallel, an adversarial verifier over both, a dev-facing **Technical Scope** in the codebase's own nouns with draft subtasks, and a per-document fact-check fan-out against the live code. Business questions come out as a separate block in business terms. | `skills/arch-review` |
| **/sprint-status** | Read-only: where every ticket in my sprint really stands (the board lies in both directions), the order to do them in, who to ask for what today, and whether the points fit the days left. Handles more than one board, and sprints nobody closed. Keeps one plan file per sprint so a re-check leads with what changed, and opens a dev-flow session for a ticket in its own terminal workspace when asked. | `skills/sprint-status` |
| **/dev-flow** | Ticket pickup to reviewed branch: read all three places a ticket's scope lives, sweep for prior art and every entry path, create a convention-named worktree off the fetched base, **tests first** (red on the assertion before green, pins kill-checked), an eleven-line pre-review gate, then a review in a **fresh headless instance** so the author never grades its own homework, every finding worked to a disposition, a copy-paste PR block, and a PR round that puts the bots' findings in the same ledger. | `skills/dev-flow` |
| **/diff-review** | Reviews a PR or local branch: whole-file grounding at the PR head in a throwaway worktree, a blast-radius context pack from a code graph, parallel reviewers, **adversarial verification of every finding** on the strongest model, de-dupe against feedback already on the PR, acceptance-criteria validation against the ticket, a **deterministic N/5 readiness score**, a plain author summary, inline posting that edits itself in place across pushes, and a reply loop that re-verifies at HEAD before resolving or countering. | `skills/diff-review` |
| **/ai-responses** | The voice, routing, and authority rules for anything drafted under my name, plus the audit every question to the business must pass before it is asked. Shipped as a template with my structure and placeholder samples. | `skills/ai-responses` |
| **/reader-page** | Reports, plans and decision lists go to a private artifact page instead of another markdown file nobody opens. Questions are answered inside the page and the session reads the answers back, so a ten-item decision list isn't "1. yes, 2. no" in chat. A small script assembles the page from a template; the model writes only the content. | `skills/reader-page` |

Two human checkpoints keep this **orchestrator-with-oversight**, not autopilot: the tracker write at the end of arch-review (nothing is posted or filed without a yes), and the PR itself (every git state change is mine; the agent leaves the tree ready and stops).

## What's in here (mine)

- **`skills/`** — the six skills above. Each `SKILL.md` is the whole procedure: the prompts the sub-agents get travel inline, so one file is the source of truth.
- **`skills/diff-review/*.py`** — the deterministic half of review, no LLM in any of them:
  - `blast_radius.py` reads a code graph and recovers directed callers vs callees, hub centrality, and community spread for the changed symbols;
  - `verify_findings.py` re-anchors every finding at HEAD and kills the provable duds (cited code gone, already raised, exact duplicate) before any model verifies the rest;
  - `readiness.py` turns verified severities and AC verdicts into the N/5 score by a fixed cap-ladder, with a why-line and a round-over-round progress line;
  - `incremental_delta.py` computes the interdiff for a re-review (what the PR changes now that it didn't at the last review), so a base merge is a $0 skip instead of a re-review;
  - `cost_report.py` sums the orchestrator and every sub-agent transcript into the real cost of a review, priced per model;
  - `jira_ac.py` fetches a ticket's acceptance criteria over REST when no MCP is available (headless bots);
  - `sync_to_plugin.py` ports the skill into a team plugin marketplace with the machine-specific wording transformed and verified absent.
- **`agents/`** — `diff-reviewer` and `diff-verifier`: thin worker definitions whose job is to pin effort and lock the tool set (read-only, never execute project code).
- **`skills/arch-review/agents/`** — the four arch-review prompts (reviewer, complexity scout, verifier, subtask verifier) as reference copies, with `sync-agents.sh` keeping them aligned with the registered copies under `~/.claude/agents`.
- **`skills/arch-review/tools/sf-index/`** — optional, for Salesforce orgs: indexes the declarative metadata a code graph skips (objects, fields, flows, validation rules) into searchable TSVs, and flags org changes between builds that invalidate an earlier review.
- **`hooks/`** — four `PreToolUse`/`PostToolUse` hooks, each a rule that prose failed to hold: `readonly-autoapprove.py` (prove a call read-only and clear it; never deny), `deny-rule-explainer.py` (deny with a reason, so an agent stops mistaking a settings deny for the user saying no), `worktree-guard.py` (worktree layout and branch naming, enforced), `comment-narration-check.py` (code comments state what the code does now, one line, no history). See `hooks/README.md`.
- **`config/settings.example.json`** — the permission allow/deny shape and hook registration that make a review run prompt-free and keep merges, rebases, and in-place edits off the agent.
- **`CLAUDE.md`** and **`templates/project-CLAUDE.md`** — the split I settled on: a lean global file for what is true everywhere, a per-workspace file for facts (repo map, base branches, tracker field ids, domain vocabulary). Procedures live in skills, never in either.
- **`tools/publish-check.sh`** — greps the repo for the private term list (gitignored) before anything is pushed. Verification applies to the harness too.

## Design rules I keep coming back to

- **Deterministic where judgment isn't needed.** Scoring, re-anchoring, de-duplication, interdiffs, and cost are scripts. The model's judgment is spent on severity and verdicts, once, and then gated.
- **Compute context once, pass it verbatim.** N agents each re-deriving the blast radius diverge; one pack shared by all of them doesn't.
- **The adversarial gate never runs on the cheap tier.** A verifier at the finders' own tier rubber-stamps instead of refuting; finders and orchestrator can be cheapened, the gate can't.
- **A fresh instance reviews; the authoring session fixes.** The author's context biases review toward "this is fine"; the author's context is also the best fixer. Split the roles across processes.
- **The ticket is the source of truth, never the author's checklist.** A reviewer grading against the author's reading inherits the author's misreadings.
- **Rules the model keeps forgetting become hooks.** Each hook here was a `CLAUDE.md` line first.
- **The posted review is written for the reviewee; the pipeline is invisible.** Operator-only material (what was weighed and declined, the cost, the self-review flag) stays in the terminal.

## The flywheel, as it actually runs now

The first version of this repo had a `/retro` skill that mined one session for rules. A later one ended every ticket with a structured retro comment. Both are gone: they taught me something (the "unnamed work" rule came from them), but a standing retro only earns its upkeep while someone reads it. What survived:

1. **Every finding gets a recorded disposition.** The dev-flow review ledger and its PR round end each finding as applied, declined, or decided, and tag what the local review missed. That makes the misses countable.
2. **A periodic feedback sweep** reads months of PR-bot comments and local review reports, groups what the later gates caught into shapes, and turns each shape into one checkable rule at the earliest stage that could have caught it. The first sweep covered 89 PRs and 130 bot comments, plus the ticket retros that still existed then; a later pass ran the same metrics over an unattended agent loop's output on the same repo and added three more rules. The counts and the rules are in `skills/dev-flow/references/feedback-patterns.md`.
3. **Rules the model still breaks become hooks.** The comment hook and the worktree guard both came out of sweeps.
4. Claude Code's own persistent memory holds the per-project facts and the corrections between sweeps; skills win over memory when they disagree, and a session says so.

## Install

1. Copy `skills/*` to `~/.claude/skills/`, `hooks/*.py` to `~/.claude/hooks/`, `agents/*.md` to `~/.claude/agents/`. For arch-review, create its four registered agents under `~/.claude/agents/` (each needs YAML frontmatter), then run `skills/arch-review/sync-agents.sh --from-skill` to fill in the prompt bodies.
2. Merge `config/settings.example.json` into `~/.claude/settings.json`. Edit the three constants at the top of `hooks/worktree-guard.py` and `ROOTS` in `hooks/comment-narration-check.py`.
3. Fill in the placeholders: the per-repo config and domain glossary in `skills/diff-review/SKILL.md`, the base-branch table in `skills/dev-flow/SKILL.md`, the tracker facts in `skills/sprint-status/SKILL.md`, your voice samples in `skills/ai-responses/SKILL.md`, and a `CLAUDE.md` in your workspace from `templates/project-CLAUDE.md`. `reader-page` needs the claude.ai artifacts connector; without it, drop the "Reading material" rule from `CLAUDE.md`. The follow-ups rule points at a `~/.claude/followups.md` you write yourself (where your list lives and how to update it) and does nothing until that file exists.
4. Optional: install [graphify](https://github.com/Graphify-Labs/graphify) and run it once per repo for real blast radius; without a graph the skills fall back to ripgrep.
5. Try the hooks with the sample calls in `hooks/README.md` before trusting them.

## What I integrate but did *not* write (credits)

- **[graphify](https://github.com/Graphify-Labs/graphify)** — the third-party code-graph tool whose `graphify-out/graph.json` the blast-radius step reads. `blast_radius.py` (the reader) is mine; the graph tool is upstream's, and the step is optional.
- **vibe-security** — security-audit skill (not mine) that `/diff-review --security` defers deep audits to.

## Status and roadmap

- **arch-review** here is my original version plus the parts I added later: the duplicate sweep, the comment register and length rules, and the Salesforce metadata index. The one I use day to day has since become a team-maintained pipeline that is mostly other people's work, so it stays where it lives.
- **diff-review** also runs headless as a review bot on the team's PRs (a separate deployment, not in this repo). Two things it taught me are already in the skill: cost tracks blast radius and token volume, not diff size, and a cheaper verifier model collapses the adversarial gate.
 - **The code graph is swappable.** `blast_radius.py` reads one `graph.json` schema and does not care what wrote it. I use graphify; I also built a [TypeScript-compiler-based
extractor](https://github.com/androosk/codegraph) that writes the same schema and resolves the barrel re-exports that name matching misses. It is its own project, not part of this repo.

## Based on

The design of this harness follows the framework in the whitepaper **"The New SDLC With Vibe Coding: From ad-hoc prompting to Agentic Engineering"** by **Addy Osmani, Shubham Saboo, and Sokratis Kartakis** — available on [Kaggle](https://www.kaggle.com/whitepaper-the-new-SDLC-with-vibe-coding).

The concepts I'm applying here come from that paper:

- **The factory model** — your output is the *system that produces code*, not the code itself.
- **Harness engineering** — `agent = model + harness`; most agent failures are configuration failures, not model failures.
- **The vibe-coding → agentic-engineering spectrum** — the differentiator is how much structure, verification, and human judgment surround the model's output; tests + evals are what move you along it.
- **Context engineering** — static vs. dynamic context, with skills as progressive disclosure.
- **Conductor vs. orchestrator** — this pipeline is built for the orchestrator mode: specify, delegate, verify.

Credit for the framework is theirs; the skills, agents, hooks, and rule files in this repo are my implementation of it.

## License

MIT — see [LICENSE](./LICENSE).
