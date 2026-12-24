---
name: arch-review
description: Performs architectural review on Jira tickets against one or more codebases, using multiple subagents to independently review, verify, and check for hidden complexity. Use this skill whenever the user asks for an "arch review", "architectural review", "ticket review", or pastes a Jira ticket and wants it evaluated against code. Also trigger when the user mentions reviewing a PM's ticket, breaking down a task into subtasks, or checking whether a ticket as written is actually feasible. The skill produces a review document plus draft subtasks when warranted.
---

# Architectural Review

This skill runs an architectural review of a tracker ticket against the relevant codebase(s). It exists because a single-pass review tends to (a) make unstated assumptions, and (b) miss hidden complexity in tickets that sound simple. The skill solves both by running a clarification pass first, then dispatching independent subagents whose context windows don't pollute each other.

> **Placeholder names & tooling.** Repo/package names like `acme`, `@acme/*`, and `acme-service` are **example placeholders** — replace them with your own. The skill assumes a pnpm/Turborepo monorepo for the deterministic ripple checks (`pnpm m ls`, `turbo … --dry=json`) and an issue tracker reachable via MCP (examples use Jira/Atlassian); adapt both to your stack. The whole point of the "discover names with `pnpm m ls`, never assume" rule is that it works on *your* real names, not these.

## Operating principles (house rules)

These are non-negotiable for every review — they're what make the output trustworthy and directly usable by the engineer who picks the ticket up. The pipeline below is the *mechanism*; these are the *standards*.

**1. Get full context first — from BOTH GitHub and Jira. Never review from memory.**
- **Code:** ground every claim on the *correct branch* of the actual repo. Some repos use an integration branch (e.g. `develop`) as the review base rather than `main`/`master` — confirm the base per repo, don't assume. **Pull latest before you start** — a local checkout is frequently dozens-to-hundreds of commits behind and will produce false "this doesn't exist / this is net-new" findings. Verify every file path and symbol by opening the code, not from recollection.
- **Jira:** fetch the ticket's *full* business context. The real requirements usually live in **custom fields (e.g. Expected Outcome, User Story, Acceptance Criteria), not the Description** — the Description is often empty, so a shallow fetch looks like an empty ticket. Then **cross-map the surrounding tickets**: pull the parent epic's children and the ticket's links/siblings (Jira's search endpoint is `/rest/api/3/search/jql`; the legacy `/search` is retired) so you state *real* dependencies and never re-scope work another ticket already owns. Use the Atlassian MCP or a Jira API token. Carry a working map of **both** the repo and the Jira landscape as you work.
- **Duplicates: the family is NOT the dedup universe — sweep the project's open tickets for the same deliverable before scoping.** Epic children and issue links only catch duplicates someone already noticed and linked. PMs routinely file the same work twice — different epic, different vocabulary, zero links between them — and a review that only walks the family will confidently scope, point, and assign work that is already ticketed, in flight, or merged. It has happened: a ticket was put through review as new build work while another one, the same four work items under a different epic, was already merging the exact symbols; only a reviewer who had personally built the first one caught it. The procedure is Stage 0 below.

**2. Write for the engineer who implements it — easy-read and paste-ready.**
- Output plain text that pastes cleanly into a Jira field: **no Markdown `#` headers, `---` rules, `|` tables, or backticks** — Jira's editor renders those literally. Use CAPS/Title-case headers, `-` bullets, and `1.` numbered lists (Jira auto-formats those on paste).
- Make the actionable part unmistakable: a clearly banner-delimited **DEVELOPER WORK — BUILD THIS** block — an ordered, file-pathed task list with a story-point + stack tag on each item — with CONTEXT (skim) above it and ALREADY DONE / OUT OF SCOPE / OPEN ITEMS around it. Use `templates/tech-scope.md`. A senior should be able to hand the doc to a mid-level dev and have them know exactly where to start.

**3. The requirements a dev reads use TECH-APP terms, not business terms.**
- Translate business vocabulary into the codebase's real object/table names before writing the scope (e.g. a stakeholder's "Account" might map to the `customer` table, their "Case" to the `ticket` object — learn each mapping from the code, don't assume). Business names are ambiguous and actively mislead — a business "Order" may NOT be the `order` table — and they don't tell the dev what to touch. Lead with the code noun; include the business term once only if a reader needs the bridge.

**4. You (the team) are the tech expert — own the "does it exist?" calls, then triage open items by audience.**
- If a question is answerable from the code, **answer it yourself**. Do not punt "does X exist / where does Y come from / is this already built" back to the user or the PM — the spec's "please confirm from a dev perspective" questions are yours to resolve from the code.
- **For Salesforce metadata questions, query the index before hand-sweeping the metadata — `tools/sf-index/` (see its README; skip this if your stack has no Salesforce org).** "Can X reference a Lead at all", "is this flow callable from a backend or is it a screen flow", "what creates or updates this object", "what is required on an API insert" are each one search of a TSV rather than an hour across a thousand object files. Two rules when you use it: read `SOURCE.txt` first, because the index is only as fresh as the last metadata pull and a **negative** finding ("nothing references Lead") is only true as of that snapshot; and read `WHAT-CHANGED.md`, which flags org changes that invalidate an earlier review (a flow flipping Active↔Draft, a lookup's `referenceTo` moving). Apex is the code graph's half, not the index's.
- Sort every remaining open item into three buckets: (a) **resolved from code** — state the answer and move on; (b) **an engineering/user call** — surface it for the user to decide; (c) a **genuine business decision** — escalate to the PM/business as a **blocker**.
- For the blockers, help the user by producing a **PM-ready question block phrased in BUSINESS terminology** (the domain terms the business actually uses) so the business can answer it — while the dev-facing scope itself stays in tech terms. Keep the two audiences separate: **tech terms for the implementer, business terms for the blocker questions.**
- **A comment's register follows its ADDRESSEE — the person expected to act on it.** A comment addressed to a PM or business reader is in business language. A comment addressed to engineers is written in ONE register, technical and compact, with no plain-language preamble; "a PM might read the thread later" never changes that. Key it to the ROLE the reader acts in for THIS comment, not their job title: someone who is both an engineer and the ticket's PM gets the technical register when the ask is engineering work (own / size / build a gap) and business language when the ask is a product decision. When one comment genuinely must serve both audiences, the ceiling is ONE plain-summary sentence on top of the technical body — never the same content written twice in two registers.
- **Comment LENGTH: write for experienced readers — cite, don't teach.** Lead with the finding in 2-3 sentences; one short paragraph per distinct problem; evidence as compact cites (symbol + a one-line behavior claim). Full query text, WHERE clauses, field formulas, verification-coverage logs, and probe provenance do NOT go in comments — they belong in the review doc or the ticket's Description, and the comment states the conclusion and names where the evidence lives. Past ~200 words a comment needs a reason (a formal PM blocker block enumerating several gated decisions qualifies; "being thorough" does not). Auditability means the evidence EXISTS somewhere linkable, not that it is inlined wherever the finding is mentioned.

When an epic says "most of this is already built," the highest-value output is an honest **exists-vs-delta audit**: an ALREADY DONE / DO NOT BUILD list (with cites) is as important as the build list — it stops devs re-writing working code.

## Inputs you need before starting

1. **The ticket itself** — the user will give you a ticket key like PROJ-1234. Use the Atlassian MCP tools to fetch the full ticket: description, business context, comments, linked tickets, and acceptance criteria. If the user pastes ticket content directly instead of a key, use what they gave you. If they give you only a key and the MCP fetch fails, ask them to paste the ticket as a fallback.
2. **The repos involved** — usually one or two. The user runs Claude Code from the parent directory containing them. 
   - Identify the path to the main monorepo (e.g. a pnpm/Turborepo TypeScript workspace).
   - If the scope involves shared types, API contracts, server state, or gateway integrations, explicitly confirm whether a separate standalone repo (a backend service, mobile app, etc.) is involved. 
   - Ask the user to confirm the absolute path of any repo that isn't obvious from the launching context. Don't guess paths or directory structures.
3. **Anything the user already knows** — sometimes they'll tell you "this is mostly a frontend change" or "ignore the auth service, it's already done". Capture that, it scopes the review.

If any of the above is missing, ask for it in one message before doing anything else. Don't start the review pipeline with gaps.

## The pipeline

The skill runs a duplicate sweep, then five stages. Stages 2a and 2b run in parallel. Stage 3 runs after both complete. Stage 5 fans out one verifier per produced doc.

```
0. Duplicate sweep  →  1. Clarification pass  →  user answers / relays to PM  →
2a. arch-reviewer        ┐
                         ├→  3. arch-verifier  →  4. Deliverable  →  5. subtask-verifier  →  reconcile fixes  →  hand off
2b. complexity-scout     ┘                                             (one per doc, parallel)
```

### Stage 0: Duplicate sweep

Run this in the main context before spending a clarification pass and three subagents on the ticket.

1. Pull 3–6 distinctive nouns from the ticket: business terms AND their code translations AND synonyms. The duplicate is usually worded in the *other* vocabulary.
2. Probe every non-Done ticket in the project, one search per noun, light fields only (`summary,status,assignee,parent`): `project = <PROJ> AND statusCategory != Done AND text ~ "<noun>"`. Three gotchas:
   - **`text ~` may not search custom fields.** A ticket specced only in a User Story or Expected Outcome field is INVISIBLE to it, so pair each probe with `cf[<user story id>] ~ "<noun>" OR cf[<expected outcome id>] ~ "<noun>"`.
   - `~` is a stemmed whole-word match. Probe short distinctive nouns or phrases, not sentences.
   - A probe returning 30+ hits is too generic to skim honestly. Tighten the term instead of skimming, and mind the page cap.
3. Compare the plausible candidates at the DELIVERABLE level (what ships when it's done), not the wording level. Check each candidate's code reality too, by its merged and open PRs' file lists: a duplicate's work can be merged while its ticket still reads To Do.
4. Act on the result:
   - **Full overlap** → stop. Report it with cites (ticket keys + PR file lists) and recommend consolidating; never scope it.
   - **Partial overlap** → scope THIS ticket as the explicit delta, with boundary statements carving out what the other ticket owns. Carry the overlap map (candidate keys + what each owns) into every later stage.
   - **Overlap riding an open PR** → put the finding on the PR as well as the ticket, once the user approves the comment.
5. RECORD the sweep in the review output: the probes run + the verdict. A "no overlap" claim is then auditable, and the verifier can re-probe with different terms.

When several tickets are reviewed together, dedup the batch against itself first: two PMs filing the same ask land in the same queue with near-duplicate summaries and no links. Compare the bodies and take only one of the pair into deep review.

### Stage 1: Clarification pass

Spawn the `arch-reviewer` subagent in **questions-only mode**. Tell it explicitly: do not produce a review yet, only produce the list of questions it would need answered to do the review well. Pass it the ticket and the repo paths.

See `agents/arch-reviewer.md` for the full subagent prompt — the questions-only mode is the first section.

When it returns, present the questions to the user as a **single batched list**. Group them by who is best positioned to answer:

- **For you (the engineer)**: questions about codebase conventions, recent changes, internal context
- **For the PM**: questions about business intent, scope, acceptance criteria, priority

Format the PM questions as a copy-pasteable block the user can drop into Slack or email. Something like:

```
**Questions for the PM on [TICKET-123]:**

1. ...
2. ...
3. ...
```

Then stop and wait. The user will come back with answers (some immediately, some after the PM responds). Do not proceed until they explicitly say to.

### Stage 2: Parallel review + complexity scan

Once the user has provided answers, **first compute the workspace snapshot once** (see below), then dispatch two subagents **in parallel** (single message, two Task calls):

- **`arch-reviewer`** in full-review mode — produces the primary architectural review
- **`complexity-scout`** — independently looks for hidden complexity, cross-repo coupling, and whether the ticket should be split into subtasks

Both get: the ticket, the user's clarification answers, the repo paths, the workspace snapshot, and the Stage 0 duplicate-sweep result (overlap candidates + what each owns, or "no overlap" with the probes run). Neither sees the other's output. This is intentional — they should produce findings independently.

**Workspace snapshot (compute once, reuse through Stage 5).** For each repo in scope that is a pnpm/Turborepo workspace, run these **once** in the main context and capture the output:

- `pnpm m ls --json` → the package-name↔path map (the real `@acme/*` names and their on-disk locations).
- For each shared package the ticket touches, `npx turbo run build --filter=...<pkg> --dry=json` → its dependents (the ripple set — e.g. which apps a `packages/validators` change reaches).

Pass this snapshot verbatim into every subagent dispatch from here through Stage 5, with the instruction: *"Use this snapshot as the ground-truth package map — do not re-run `pnpm m ls`; only run `turbo … --dry=json` yourself for a ripple query it doesn't already cover."* Computing it once and sharing it removes two variance sources: N agents each re-deriving the map and diverging, and the per-agent "did it run the command?" inconsistency. It's a run-start snapshot of **live** state (no staleness) — but if Stage 2 resumes long after the clarification pass, or the code moved underneath you, recompute it before dispatching.

### Stage 3: Verification

After both stages 2a and 2b return, dispatch the `arch-verifier` subagent. It gets:

- The ticket and clarification answers (same inputs as stage 2)
- The Stage 0 duplicate-sweep result (the probes run + the verdict)
- The `arch-reviewer`'s output
- The `complexity-scout`'s output

Its job is **adversarial**: find what the reviewer got wrong, what assumptions slipped in, what files or call sites the reviewer didn't check, where the complexity scout over- or under-called scope. It's not there to validate. See `agents/arch-verifier.md`.

The verifier returns a list of corrections, contested claims, and confidence calls. Its brief includes the duplicate sweep: it re-probes the tracker with DIFFERENT terms than Stage 0 used (swap business↔code vocabulary, add synonyms), because vocabulary mismatch is exactly how a duplicate survives the first sweep.

### Stage 4: Reconcile and produce the deliverable

You (the main orchestrator) now have three subagent outputs. Reconcile them:

- Where the verifier confirms the reviewer, keep the reviewer's claim
- Where the verifier contests a claim, either drop it, soften it, or note the disagreement explicitly in the final doc (your call based on which side has stronger evidence — re-read the relevant code if needed)
- Merge the complexity scout's findings into the scope section
- If the complexity scout proposed subtasks, render them using `templates/subtask.md` as the format

Produce the deliverable(s):

1. **Per-ticket Technical Scope** (the primary, dev-facing deliverable) — use `templates/tech-scope.md`. This is the plain-text, Jira-pasteable doc the implementing engineer reads and that gets pasted into the ticket: CONTEXT (skim) → the banner-delimited DEVELOPER WORK — BUILD THIS block → ALREADY DONE / OUT OF SCOPE / OPEN ITEMS, in **tech-app terms** (house rules #2–#4). Write one per ticket/child in scope. For an epic with child stories, the children ARE the decomposition — produce one Technical Scope per child rather than free-floating subtasks.
2. **Review document** — use `templates/review.md` when the user wants the longer narrative architectural review rather than (or alongside) the per-ticket scope.
3. **Draft subtasks** — use `templates/subtask.md` only when the complexity scout recommends splitting a ticket further than its existing children. If the ticket is appropriately scoped as-is, say so and skip them.

Whichever you produce, also run the OPEN-ITEMS triage from house rule #4: resolve code-answerable questions in the body, and emit a separate **PM blocker block in business terminology** for the genuine business decisions (see `templates/tech-scope.md`).

**Story-point estimation**: every subtask gets a Fibonacci story-point estimate. Points represent **hours for a mid-level engineer**, NOT abstract complexity. Banded scale:

| Points | Mid-level effort |
|---|---|
| 1  | trivial, ≤ 1h |
| 2  | ~1–2h |
| 3  | easy half-day (~3–4h) |
| 5  | more than half a day, under a full day (~5–6h) |
| 8  | slightly more than a day (~8–10h) |
| 13 | ~2 days (~13–16h) |
| 21 | ~3 days — too big; treat as a **split signal** and decompose further rather than leaving it as one subtask |

Include a one-line basis with each estimate (what drives the number). The complexity-scout proposes an initial estimate per subtask; you (orchestrator) refine it against the verified findings before writing the subtask files. Anything you'd price above 13 should usually be split.

**Stack labels**: give every subtask an explicit `Stack` label (Backend / web / React Native / a mix). The common leak is a shared schema/DTO/enum change (in a `packages/db|validators|utils`-style shared package) that ripples into the mobile app via type inference or a shared map. Handle it by keeping the backend change **additive / backward-compatible** so the mobile build isn't forced to change in lockstep, then put the mobile call-site migration in a separate RN subtask that depends on the backend one. Note that "FE" in these projects usually means **web, not React Native** — label precisely so the two don't get conflated.

**Minimize cross-references between tickets — do it ONLY when absolutely necessary.** Subtask and review docs must read as self-contained units. Do NOT cross-reference other tickets/subtasks except for a genuine **hard blocker** the implementer cannot start without. When a reference is truly required, confine it to the single `Depends on:` line — do NOT scatter "(see 265-ST1)", "(reuse 263-ST4)", "(per Foundational A)", "(coordinate with…)" through the description, scope, acceptance criteria, or notes. **Rationale:** these placeholder names (`265-ST1`, `Foundational A`) are not real Jira keys, so every reference is manual find-and-replace work for whoever files the tickets — and it's a nightmare at volume. Default to **describing the work directly** instead of pointing at another doc. If you catch yourself writing a third reference to the same sibling, you're over-coupling the doc — cut it.

Save both to the current working directory. Stage 5 reads them back from disk, so they must be written before it runs.

### Stage 5: Per-subtask fact-check against the codebase

The subtask docs from Stage 4 are full of concrete, checkable claims — file paths, symbol names, "X currently does Y", "Z doesn't exist yet". These are exactly what drifts or gets hallucinated between the review and the code. Before handing anything to the user, verify each doc against the live code.

**First, scope the repos per doc.** A subtask doc can reference a repo in its *prose* (technical notes, scope) that is NOT on its `Repos touched` line — e.g. a acme ticket that calls into a separate sibling repo. Before dispatching, scan each doc for every repo/path it names and pass the **union** of referenced repos, each resolved to an absolute path. If you can't resolve a referenced repo to a path, ask the user — don't let the verifier guess. Skipping this is what produces false "fabricated" findings: a verifier can only check repos it was given.

Dispatch the `subtask-verifier` subagent **one instance per subtask file, all in a single message** — this is the fan-out, so N docs verify in parallel. Each instance gets:

- The absolute path to **one** subtask file (it verifies only that one)
- The absolute paths to **every** repo that doc references (not just its `Repos touched` line)
- The parent ticket + clarification answers, for cross-checking scope claims
- The **Stage 2 workspace snapshot** (package map + dependents), so it reuses the package graph instead of re-deriving it

The verifier is **report-only** — it has no write tools and does not touch the docs. Per doc it returns a verdict, a list of findings (nonexistent symbols, wrong-described behavior, stale negative claims, wrong repo, line-number anchors that violate the file-path+symbol convention, stack-label mismatches), what it confirmed, and a confidence call. See `agents/subtask-verifier.md`.

**[Monorepo deterministic checks]** When a repo in scope is a pnpm/Turborepo workspace, have the verifier ground its findings with tooling rather than text-matching alone — all **report-only** (it writes nothing into the repo). Pass it the **Stage 2 workspace snapshot** so it reuses the package map instead of recomputing; it runs these itself only for gaps:
1. `pnpm m ls --json` — confirm the package namespaces (`@acme/*` here; discover the real names, don't assume `@repo/*`) and on-disk paths the doc names.
2. `npx turbo run build --filter=...<package> --dry=json` — verify the doc's dependency/ripple claims. The leading `...` lists the package and every workspace that depends on it, so an "isolated" claim that actually reaches `@acme/mobile`/`-web` is a finding. (Neither this nor `--graph` builds.)
3. `pnpm --filter <workspace> exec tsc --noEmit` — confirm a *current-state* type claim only. The verifier does NOT apply or compile the doc's *proposed* change: that's implementation work and it has no write tools. A "would this break downstream" question is answered from the dependency graph (step 2); if you want a real compile-proof of a proposed change, run it as a separate worktree spike outside this stage.

**If no subtasks were warranted** (the ticket is fine as-is), run a single `subtask-verifier` over the **review doc's** technical claims instead — the code claims still need checking even when there's no split.

When all verifiers return, **you (the orchestrator) reconcile and apply the fixes** in the main context — you own the docs, the verifiers don't. For each finding:

- Objective factual errors (nonexistent symbol, wrong path, wrong-described behavior, stale "doesn't exist" claim) → fix the doc. Re-open the code yourself first if it's a judgment call.
- Line-number anchors flagged → convert to file-path + symbol per the convention.
- Anything a verifier flagged that is actually an intentional placeholder or cross-ticket reference (`265-ST1`, `Foundational A`, ST#, PR numbers, PROJ-xxx) → ignore it; those are deliberate (see Operating notes and "Minimize cross-references").
- `unverifiable` findings (verifier flagged a repo/path it wasn't given) → not an error. Re-scope and re-dispatch that one verifier with the missing repo added, then fold its result in. Don't "fix" the doc based on an unverifiable finding.

After applying fixes, tell the user the filenames and a one-line summary of what the fact-check changed — or state that the fact-check found no inaccuracies if the docs were clean.

## Operating notes

**Repos**: When passing repo paths to subagents, pass absolute paths. Subagents have their own working directory and won't inherit yours reliably.

**When the user pastes a ticket mid-pipeline**: if a new ticket comes in while you're still working on one, ask whether to queue it, swap to it, or treat it as related context. Don't silently switch.

**When the verifier disagrees with the reviewer on something significant**: don't just average them. Open the relevant file yourself in the main context, look at the actual code, and make a call. The whole point of the verifier is to surface these moments — they're the highest-value part of the output.

**Cross-repo tickets**: if two repos are involved and the reviewer found cross-cutting concerns (shared types, API contracts, event schemas), make sure the complexity scout was specifically prompted to look at the boundary. If you forgot, run the scout again with that focus before producing the deliverable.

**Monorepo scoping (Turborepo & pnpm):** When the workspace is a pnpm/Turborepo monorepo, don't let subagents grep the whole tree blindly — map boundaries deterministically. To find which workspaces a shared-package change ripples into, run:
```bash
npx turbo run build --filter=...<package-name> --dry=json
```
The leading `...` resolves the package plus all its dependents (e.g. a change to `@acme/ui` surfaces `@acme/mobile`/`-web`). Pass that dependent list to `complexity-scout` and `subtask-verifier` so they know exactly which downstream apps are exposed. (Use `--dry=json` for parsing; the `--graph=file` form's write is unreliable. Neither builds.)

**Cross-repo (`acme-service`):** If a ticket touches shared types, API schemas, or backend logic that crosses into the separate **`acme-service`** repo, explicitly prompt `complexity-scout` and `subtask-verifier` to grep `acme-service` at its absolute path for the exact symbols/contracts, to catch contract drift across the boundary. Remember a doc can reference `acme-service` in its prose without listing it under `Repos touched` (see Stage 5's repo-scoping note).

**Don't skip the verifier even if the review looks clean.** The reviewer's confident-sounding output is exactly when assumptions are most likely to be hiding.

**Posting the review back to Jira**: After producing the final deliverable, ask the user if they want the review posted as a comment on the parent ticket and the subtasks filed as actual Jira subtasks under it. Don't do this without explicit confirmation — the user may want to edit the review first, or file under a different parent.

## Files in this skill

- `agents/arch-reviewer.md` — primary review subagent prompt (has both questions-only and full-review modes)
- `agents/arch-verifier.md` — adversarial verification subagent prompt
- `agents/complexity-scout.md` — complexity / subtask-detection subagent prompt
- `agents/subtask-verifier.md` — per-doc fact-checker; verifies one finished subtask doc against the live codebase (Stage 5), report-only
- `templates/tech-scope.md` — the primary dev-facing deliverable: the plain-text, Jira-pasteable per-ticket Technical Scope (DEVELOPER WORK block, tech-app terms) + the companion business-terminology PM blocker block
- `templates/review.md` — output structure for the longer narrative review doc
- `templates/subtask.md` — output structure for each draft subtask
- `tools/sf-index/` — optional, for Salesforce orgs: `build_index.py` + README, a searchable TSV index of the declarative metadata (`.object` / `.flow`) that a code graph does not cover. Generated output is gitignored; rebuild it after each metadata pull
