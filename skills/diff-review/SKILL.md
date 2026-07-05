---
name: diff-review
description: Reviews a code diff — a GitHub PR or your local branch — for correctness bugs and convention/idiom problems, grounded in the actual code and de-duplicated against feedback already on the PR (review bots, teammates). Runs end-to-end with no clarification pauses: resolves the diff, builds a blast-radius context pack, fans out independent reviewers, adversarially verifies every finding, and prints one consistent terminal report. Use whenever the user asks to "review this PR", "review my diff/branch/changes", "code review", or pastes a PR number/URL and wants the code evaluated.
---

# diff-review

Reviews a diff — a GitHub PR or the local working branch — and prints one consistent report to the terminal. It exists because a general-purpose review drifts: it scales coverage to the effort level and — most painfully — ignores the feedback already sitting on the PR (review bots, teammates) and then repeats it. This skill hard-codes the pipeline so every run does the same things in the same order: ground every claim in the real code, ingest and de-dupe against existing PR feedback, use a code graph for blast-radius, adversarially verify before reporting, and write the result in a fixed format.

It runs **end-to-end with no clarification pause**. The only time it stops is a hard blocker (not in a git repo; a PR target given but `gh` unavailable).

> **Optional dependency — [graphify](https://github.com/Graphify-Labs/graphify) (not my project).** The blast-radius step reads a `graphify-out/graph.json` produced by graphify, a third-party code-graph tool. If you don't use it, the skill falls back to ripgrep caller-tracing automatically — graphify is an enhancement, never a requirement. `blast_radius.py` (mine) is a deterministic reader of that graph; credit for the graph tool itself is upstream's.

## Operating principles (house rules)

Non-negotiable every run. The pipeline is the mechanism; these are the standards.

**1. Never review from memory — ground every finding in the actual file and line.** Pull the base latest first (`git fetch`); a stale local checkout produces false "this is broken / this is net-new" findings. For a PR, the diff is computed server-side by `gh` so it's fresh; for a local branch, diff against the *fetched* base. Open the changed files and read them **whole**, not just the hunks — most false positives come from judging a hunk without its surrounding code.

**2. Ingest existing PR feedback and de-dupe against it — never repeat what's already been said.** Before reviewing, pull every comment already on the PR: review-bot summaries (e.g. Greptile, CodeRabbit), inline review comments, and review bodies (REQUEST_CHANGES / APPROVE). A finding that overlaps existing feedback is **dropped**, not reported. The de-dupe is enforced as a verification gate (Stage 3), not left to hope. The report then **shows what was skipped** ("bot already flagged X at f:12 — not repeating") so the reader trusts the de-dupe instead of cross-checking by hand. This is the whole point — do not cut it.

**3. Blast-radius is mandatory context — read the graph correctly, don't just query it.** When a graph exists, every run shells `blast_radius.py` over the repo's `graphify-out/graph.json` to extract, for the changed files/symbols: their **directed** callers vs callees (recovered from each edge's `source→target`, since the graphs are built undirected and the graph CLI alone can't tell the two apart), the **community** each lives in (and whether the change sprawls across many — an architectural-spread signal), **hub/god-node** centrality (top-1% degree = high blast radius), edge **provenance** (`EXTRACTED` vs `INFERRED`) and `source_location` for grounded cites, and the graph's **`built_at_commit`** for staleness. If no graph exists, fall back to ripgrep and nudge to build one — never block, never silently skip the context step.

**4. Every finding is adversarially verified before it reaches the user.** A separate verifier re-opens the code for each finding and tries to kill it: is it real, is it a duplicate of prior feedback, is the severity honest, what did the reviewers miss. A quiet, correct review beats a noisy one. Confident-sounding reviewer output is exactly when verification matters most.

**5. One consistent output, terminal-only by default.** Same template every run (see Output). Do not write a doc or post PR comments unless the user passes `--comment` or `--doc`. Print and stop.

**6. Repo-aware.** Apply the right base branch and conventions per repo (see Per-repo config). Some repos don't use `main`/`master` as the review base, and some are monorepo workspaces while others are standalone — the config table encodes that.

**7. Severity discipline.** Separate blocking bugs from should-fix from nits. Don't inflate a nit into a blocker, and don't bury a data-loss bug under style. If nothing is wrong, say "No new issues found" — a clean review is a valid result.

**8. (Optional) Validate against a linked ticket's acceptance criteria.** If your team links each PR's issue tracker ticket (e.g. a Jira key in `README.md`), the review (a) confirms that link exists — a **missing or malformed link is a finding** — and (b) fetches the ticket and checks the diff against **each** acceptance criterion, verdicting it `MET` / `PARTIAL` / `UNMET` / `CANT-TELL` with evidence from the actual changes. ACs frequently live in tracker **custom fields** (e.g. Expected Outcome, User Story, Acceptance Criteria), not the Description — fetch the full issue, don't trust an empty Description. Be strict: an AC is `MET` only if the diff actually implements it, not if it merely looks related. Also flag **scope drift** — substantial changes no AC asked for. Turn this off by removing Reviewer C if your team doesn't track tickets this way.

**9. Command hygiene — keep every Bash call atomic, or the allowlist can't match it.** The permission system only matches a call against the allowlist when it can *statically analyze* it. A compound command is unanalyzable and **prompts even though every piece is allowlisted** — this is the #1 cause of "stop, stop, stop." So:
- **One command per Bash call.** Never chain with `&&`, `;`, or `||`.
- **`cd <repo>` once** at the start (its own call), then issue **bare** commands (`git diff …`, `gh pr view …`, `git grep …`). Never `git -C <path> …` (it breaks the `git <subcmd>` allowlist prefix) and never `cd … && …`.
- **No command substitution** (`$(…)`, backticks). It's both unanalyzable *and* broken here — env vars don't persist between calls. Instead: run the value-producing command alone, read its printed output, and **paste the literal value** into the next command.
- **No pipes or redirection** (`| grep`, `2>/dev/null`, `>`). Prefer single-command flags (`--jq`, `-q`, `-H "Accept: …raw"`) or the Read/Grep/Glob tools.

The bundled `hooks/readonly-autoapprove.py` (a `PreToolUse` hook) is a global backstop: it auto-approves any *provably* read-only call — including compound reads the static allowlist can't match — and stays silent for anything that writes. Install it (see Setup) so a stray compound read still won't stop the run.

## Invocation

```
/diff-review                 # review the current local branch vs its base (and uncommitted changes)
/diff-review 1234            # review GitHub PR #1234 in the current repo
/diff-review <PR-URL>        # review a PR by URL
/diff-review --base master   # override the base branch for the local diff
/diff-review --comment       # also post findings as inline PR comments (otherwise terminal-only)
/diff-review --doc           # also write the report to ./diff-review-<target>.md
/diff-review --build-graph   # if no code graph exists, build one first (costs tokens) instead of grep fallback
/diff-review --security --perf  # add the optional security / performance reviewers to the default fan-out
/diff-review --ticket PROJ-123  # supply the ticket key directly when README.md has no link (AC validation otherwise auto-detects it)
```

Default fan-out covers **correctness/bugs** and **conventions/idioms**. `--security` and `--perf` add those lenses on request.

## The pipeline

```
0. Resolve target + ingest existing feedback   (deterministic, allowlisted)
1. Build the context pack                       (whole files + blast-radius + monorepo ripple + prior feedback)
2. Fan out reviewers                            ┐  correctness  ┐  independent, parallel
                                                 ┘  conventions  ┘
3. Adversarial verify                           (kill false positives + duplicates-of-prior; find misses)
4. Synthesize → terminal report                 (fixed template)
```

Stages 0–1 run in the main context (deterministic commands). Stage 2 dispatches reviewers in parallel (single message, multiple Agent calls). Stage 3 runs after both return. Stage 4 is the orchestrator reconciling and printing.

### Stage 0 — Resolve target and ingest existing feedback

**Identify the repo.** Run `git rev-parse --show-toplevel` (its own call) for the repo root, then `cd` into it once — every later command runs bare in that dir (house rule #9). If not in a git repo, stop and say so. Detect a monorepo by checking for `pnpm-workspace.yaml` / `turbo.json` at the root with the **Glob/Read tool** (not `ls … 2>/dev/null`).

**Resolve the diff target:**

- **PR mode** (a PR number or URL was given, or `gh pr view` finds a PR for the current branch):
  ```bash
  cd <repo-abs-path>               # once; every later call runs bare in this dir (house rule 9)
  gh repo view --json owner,name   # read owner/name; paste the literal <owner>/<repo> into later calls
  gh pr view <n> --json number,title,body,author,baseRefName,headRefName,headRefOid,files,additions,deletions,url
  # from the gh pr view output above, read headRefOid; call it <HEAD_SHA> and paste it literally   # pin everything to PR HEAD
  git fetch -q origin <HEAD_SHA>                                # make the SHA available locally
  gh pr diff <n>                                                 # the diff (merge-base..HEAD) — fresh from the server
  ```
  **Pin every read to `HEAD_SHA`, never the working tree.** The local checkout is frequently on a different branch or carries uncommitted work, so read PR files with `git show <HEAD_SHA>:<path>` and search with `git grep <pattern> <HEAD_SHA>`. Use `gh pr diff <n>` for the diff — never reconstruct it with `git diff <base>...HEAD`, because merge commits from other tickets contaminate the 3-dot range and inflate the file list. Pass `HEAD_SHA` into every reviewer/verifier so they all judge the same snapshot.
- **Local mode** (no PR arg and no PR for the branch):
  ```bash
  cd <repo-abs-path>
  git fetch --quiet
  git merge-base <BASE> HEAD                          # read the printed SHA; paste it as <MB> below
  git diff --name-only <MB>                           # changed files (committed + uncommitted)
  git diff <MB>                                       # full net diff incl. working-tree edits
  ```
  `<BASE>` = the per-repo base (see Per-repo config) or `--base`. To detect a default base, run `gh repo view --json defaultBranchRef -q .defaultBranchRef.name` as its own call (avoid the `git symbolic-ref | sed` pipe).

**Ingest existing PR feedback (house rule #2).** Whenever there is an associated PR — in local mode, detect it with `gh pr view --json number,url` — pull all three comment surfaces and normalize to `{source, author, file, line, body}`. Substitute the literal `<owner>/<repo>` (from `gh repo view` above); run each line as its own call (no `\` continuations):

```bash
gh api repos/<owner>/<repo>/issues/<n>/comments --paginate --jq '.[] | {source:"issue", author:.user.login, body:.body}'
gh api repos/<owner>/<repo>/pulls/<n>/comments --paginate --jq '.[] | {source:"inline", author:.user.login, file:.path, line:(.line // .original_line), body:.body}'
gh api repos/<owner>/<repo>/pulls/<n>/reviews --paginate --jq '.[] | select(.body!="") | {source:"review", author:.user.login, state:.state, body:.body}'
```

Treat resolved/outdated comments as still "already raised" (they're handled — definitely don't repeat them). If `gh` is unauthenticated or there's no remote, skip ingestion with a one-line note and continue — don't block.

**Extract the ticket key (house rule #8, optional).** If your team links tickets in `README.md`, read the README at the PR head (or the working tree in local mode) and scan for a tracker URL or a bare key:

```bash
gh api repos/<owner>/<repo>/contents/README.md?ref=<HEAD_SHA> -H "Accept: application/vnd.github.raw"
```

Read the returned text yourself and take the first ticket key matching `(https://…atlassian.net/browse/)?[A-Z][A-Z0-9]+-[0-9]+`. In local mode, open `README.md` with the Read tool. If the PR's diff edits a `README.md`, prefer the key in the **added** lines. `--ticket <KEY>` overrides. If none is found, record a compliance finding — `Missing required ticket link in README.md` — and skip AC validation; the rest of the review still runs. (Remove this step entirely if your team doesn't track tickets this way.)

### Stage 1 — Build the context pack (compute once, share to every agent)

Compute context once and pass it verbatim to all agents — it removes the variance of N agents each re-deriving context.

1. **Changed-files list + the full diff** (from Stage 0). Reviewers will `Read` the whole current files themselves; pass them the paths plus the diff.
2. **Blast-radius (house rule #3).** Check `test -f graphify-out/graph.json` at the repo root.
   - **Graph present:** collect the changed files (and any enclosing symbols from the diff's `@@ … @@` hunk headers) and run the deterministic reader:
     ```bash
     python3 ~/.claude/skills/diff-review/blast_radius.py --repo <root> --files <changed files> [--symbols <changed symbols>]
     ```
     It returns, per changed node: **directed** callers (`called/used BY` — the dependents that break if a contract changes) vs callees (`depends ON`), each tagged `relation`/`confidence`/`source_location`; the node's community + degree percentile + a `*HUB*` flag; the set of communities the change spans; any net-new files not yet in the graph; and `built_at_commit`. Then **check staleness**: compare `built_at_commit` to the review base (`git merge-base`) — if the graph is far behind, note it in the report (and refresh the graph first when `--refresh` or `--build-graph` is set).
   - **No graph:** print `No code graph for <repo> — falling back to ripgrep caller-tracing for this run.` Then `rg -n "<symbol>"` across the repo for each changed symbol to approximate callers. (If `--build-graph` was passed, build the graph first, then read it.)
3. **Monorepo package ripple (any pnpm+turbo repo, deterministic & free).** Once: `pnpm m ls --json` (package↔path map). For each changed package, `npx turbo run build --filter=...<pkg> --dry=json` → the dependent apps the change reaches (note **web vs mobile/React Native** — a shared-package change can ripple into a mobile app via type inference). Skip for standalone repos.
4. **Prior feedback set** (from Stage 0), normalized.
5. **Ticket + acceptance criteria** (when a key was found in Stage 0, and AC validation is enabled). Fetch the full issue via your tracker's API/MCP and pull summary, description, and the AC-bearing custom fields. Add the ACs **verbatim** to the context pack.

Bundle 1–5 into the **context pack** and pass it verbatim into every reviewer and the verifier.

### Stage 2 — Fan out reviewers (independent, parallel)

Dispatch the default reviewers in a **single message** (parallel Agent calls, `subagent_type="general-purpose"` — reviewers must read files fully and reason; a read-only search agent does not audit). Each gets the context pack and returns findings in the standard format below. Neither sees the other's output.

In every reviewer/verifier prompt, instruct the agent: **use the built-in Read / Grep / Glob tools** (which need no approval) for reading and searching files — do not shell out to `cat`/`grep`/`find`. Reach for Bash only for git-history and graph queries (`git show <HEAD_SHA>:<path>`, `git grep`, `git log`), which are allowlisted. This keeps the whole run prompt-free. When reviewing a PR, pass them the literal `<HEAD_SHA>` and tell them to read at that SHA, not the working tree.

**Reviewer A — Correctness & bugs.** Prompt:

> You are reviewing a code diff for **correctness bugs only**. Repo: <repo> at <root>, base <base>, target <PR #n "title" | local branch>.
> Here is the diff:
> <DIFF>
> Blast-radius context (callers/dependents of changed symbols):
> <BLAST_RADIUS>
> **Already-raised feedback on this PR (DO NOT repeat any of these — they are handled):**
> <PRIOR_FEEDBACK>
> Steps: (1) `Read` each changed file in full — judge hunks in context, never in isolation. (2) Hunt for: logic errors, wrong/edge-case-missing conditions, null/undefined/optional hazards, async/await/promise-ordering and unhandled-rejection bugs, error-handling gaps, broken or changed contracts vs callers (use the blast-radius), off-by-one, race conditions, data-shape/type mismatches, and regressions vs the base behavior. (3) For each candidate, confirm against the actual code before reporting. (4) **Drop anything already covered by the feedback above.** Report only NEW, real correctness issues. If none, say "No findings."
> The blast-radius pack lists each changed symbol's **directed** callers/callees with `relation`/`confidence`/`source_location`. A changed contract whose callers are listed is a prime correctness risk — check those call sites. Quote `source_location` when you reference one, and treat `INFERRED` edges as weaker evidence than `EXTRACTED`.
> Return findings in this exact format:
> `- [BLOCKING|SHOULD-FIX|NIT] <file>:<line> — <title>` / `  Why: <grounded in the code>` / `  Fix: <concrete>` / `  Confidence: high|med|low` / `  Overlaps-prior: no | yes (<which>)`

**Reviewer B — Conventions & idioms.** Same envelope, but the focus is: repo-specific patterns and idioms (see Per-repo config), naming, file/module structure, type usage and `any` leaks, import hygiene, error/logging conventions, test patterns and whether the change is tested consistently with its neighbors, and consistency with the surrounding code. Same "read whole files, drop anything already raised, return in the standard format" rules.

**Optional reviewers** (only if `--security` / `--perf`): Security — authz/authn, secrets, injection, client-trust, unsafe deserialization. Performance — N+1 queries, hot-path allocations, unbounded fetches/loops, blocking calls on the request path.

**Reviewer C — Acceptance-criteria validation** (runs whenever a ticket key was found and AC validation is enabled; house rule #8). Prompt:

> You are checking whether a PR satisfies its ticket's acceptance criteria. Ticket <KEY>: <SUMMARY>. Acceptance criteria (verbatim): <ACS>. Diff: <DIFF>. Changed files: <FILES> — `Read` them in full. Blast-radius pack: <BLAST_RADIUS>.
> For **each** AC, decide: `MET` (cite the `file:line` in the diff that satisfies it), `PARTIAL` (what's implemented vs what's missing), `UNMET` (nothing in the diff addresses it), or `CANT-TELL` (not verifiable from the diff alone — e.g. needs a migration, config, or manual step). Be strict: `MET` requires the diff to actually implement the criterion, not merely touch related code. Then flag **scope drift**: substantial changes that no AC asked for.
> Return: `- <AC>: <MET|PARTIAL|UNMET|CANT-TELL> — <evidence or gap, with file:line>` per criterion, then `SCOPE-DRIFT:` a list (or "none").

### Stage 3 — Adversarial verification (the consistency lever)

After reviewers return, dispatch one `general-purpose` verifier with the diff, the context pack, the prior-feedback set, and the **union of all reviewer findings**. Prompt:

> You are an **adversarial verifier**. Do not validate — try to kill each finding. For every finding below, re-open the actual code and decide:
> - **REAL** — the code genuinely does what the finding claims; keep it. Quote the line that proves it.
> - **FALSE-POSITIVE** — the finding misreads the code; drop it. Say why.
> - **DUPLICATE-OF-PRIOR** — it overlaps feedback already on the PR (listed below); drop it and name the overlapping comment.
> Also: sanity-check each severity (downgrade inflated ones), and do one independent pass over the diff for **anything the reviewers missed** — especially contract breaks visible only via the blast-radius. If AC verdicts were produced, re-check each `MET`: confirm the cited diff lines actually satisfy that criterion, and downgrade it to `PARTIAL`/`UNMET` if they don't — an over-claimed `MET` is the most dangerous error here.
> Findings to verify: <REVIEWER_FINDINGS>. Prior feedback: <PRIOR_FEEDBACK>. Diff: <DIFF>. Blast-radius: <BLAST_RADIUS>.
> Return: per finding, `VERDICT: real|false-positive|duplicate-of-prior — <reason + line cite>`; then `MISSED:` a list of any new real issues in the standard finding format.

When the verifier contests a reviewer on something significant, the orchestrator re-opens the file itself and makes the call — don't just average them. That moment is the highest-value part of the review.

### Stage 4 — Synthesize and print

Reconcile: keep `real` findings, drop `false-positive` and `duplicate-of-prior`, fold in verified `MISSED` items, apply severity corrections. Then print the **Output** template below to the terminal. Terminal-only unless `--comment` (post each finding as an inline PR comment via the review-comments API at its file:line) or `--doc` (also write `./diff-review-<target>.md`). Do not ask first when those flags are present; do not post anything when they're absent.

## Output (fixed template)

```
═══ diff-review · <repo> ═══
Target:   PR #<n> "<title>"   |   local <branch> vs <base>
Range:    <base>..<head>  ·  <X> files, +<add>/-<del>
Context:  graph <on | fallback:grep> · turbo ripple: <pkgs or n/a> · prior feedback: <k> (bots <g>, humans <h>) · ticket <KEY | none>

── Findings (verified) ──
BLOCKING
  1. <file>:<line> — <title>
     <why, one or two lines, grounded>
     → <fix>
SHOULD-FIX
  2. ...
NIT
  3. ...
  (or, if empty:  "No new issues found.")

── Already raised — not repeating ──
  • <bot|author> @ <file>:<line>: <one-line gist>
  (or:  "No prior feedback on this PR.")

── Acceptance-criteria validation (<KEY> "<summary>") ──   (omit whole section if AC validation is off)
  README link: <present | MISSING — compliance finding raised>
  ✓ MET       <AC> — <evidence file:line>
  ~ PARTIAL   <AC> — <what's missing>
  ✗ UNMET     <AC> — <gap>
  ? CANT-TELL <AC> — <why not verifiable from the diff>
  Scope drift: <none | list>

── Blast radius ──
  Graph: <built_at_commit short> (<fresh | ~N behind base · stale>) · communities touched: <k><, broad spread if >6>
  HUB CHANGES: <symbol (deg pXX)> ← high-risk, many dependents     (omit this line if none)
  <changed symbol/pkg> → called by <top dependents @source_location> · depends on <…>  [INFERRED edges flagged]

── Verdict ──
  <e.g. "1 blocking, 2 should-fix, 1 nit · NOT ready">  |  "LGTM with nits"  |  "LGTM"
```

The **Already raised** section is mandatory whenever prior feedback existed — it's the proof the de-dupe happened.

## Per-repo config

Base branch + conventions per repo. Auto-detect the base when not listed; `--base` always overrides. Fill this in for your own repos — this is the only repo-specific part of the skill:

```
# <repo-name>   base: <branch>        <monorepo? stack notes / conventions>
#
# examples:
# my-monorepo    base: develop        pnpm + turbo. Shared-package changes ripple into web AND mobile —
#                                      check turbo dependents; label web vs React Native.
# my-service     base: <auto-detect>  standalone repo (NOT a workspace). Skip the turbo step.
```

To onboard a new repo, add a line here with its base + stack. Nothing else in the skill is repo-specific.

## Setup

1. Put this skill at `~/.claude/skills/diff-review/` (so `blast_radius.py` resolves at the path used in Stage 1).
2. Install the read-only auto-approve hook so review runs don't stop for permission. Copy `hooks/readonly-autoapprove.py` to `~/.claude/hooks/` and register it as a `PreToolUse` hook in `~/.claude/settings.json`. It only ever *allows* provably read-only calls and stays silent otherwise — it never denies or blocks.
3. Optionally allowlist the common read commands (git history, `gh` reads, `rg`/`jq`) in `~/.claude/settings.json` so even the atomic calls never prompt.
4. (Optional) Install [graphify](https://github.com/Graphify-Labs/graphify) and build a graph per repo for real blast-radius; without it the skill uses a ripgrep fallback.

## Operating notes

- **No clarification pause.** Run start-to-finish. Only stop on a hard blocker (not a git repo; PR target but no `gh`). Everything else degrades gracefully with a one-line note.
- **Runs prompt-free (it's a read-only skill).** Every command diff-review and its subagents use to *read* — git history, `gh` PR/issue/api reads, `rg`/`grep`/`cat`/`jq`/`base64`, the blast-radius helper — is meant to be allowlisted, and subagents prefer Read/Grep/Glob (no approval) over shelling out. Only **writes** prompt by design: posting PR comments (`--comment`), writing the doc (`--doc`), and building/refreshing a graph (`--build-graph`/`--refresh`). The `readonly-autoapprove.py` backstop auto-approves any provably read-only call the static allowlist can't match.
- **`gh` not authenticated / no remote.** Skip feedback ingestion and PR metadata; review the local diff. Note it once.
- **No code graph.** Grep fallback + a one-line nudge (house rule #3). `--build-graph` opts into building first.
- **Graphs are undirected** (`directed:false`); `blast_radius.py` recovers caller-vs-callee direction from each edge's `source→target`, so the read is precise without a rebuild.
- **Staleness.** The helper prints `built_at_commit`; the skill compares it to the base and flags a stale graph in the report.
- **Large diff.** If the diff is very large, reviewers still read whole files but the orchestrator may chunk the changed-file set across additional reviewer instances of the same lens (same prompt) — never silently cap; say how many files were split.
- **Pass absolute paths to agents.** Subagents don't inherit the orchestrator's cwd reliably.
- **Don't skip the verifier even when the review looks clean** — that's when false positives hide.

## Tinkering guide

- **Add a review dimension:** copy a Stage 2 reviewer block, change the focus, add it to the parallel dispatch. Gate it behind a flag if it should be opt-in.
- **Change severities/format:** edit the standard finding format (Stage 2) and the Output template together — they must match.
- **Make the graph mandatory (build, never grep):** change house rule #3 / Stage 1 to always build when the graph is missing, or default `--build-graph` on.
- **Tune the graph read:** `blast_radius.py` owns the hub cutoff (top-1% degree), which `relation`s count as structural, and how many callers/callees to show (`--per`/`--top`). Pure Python, no LLM — edit it directly.
- **Drop the AC step:** if your team doesn't link tickets, remove Reviewer C, house rule #8, and the AC section of the Output template.
- These reviewer/verifier prompts are **inline** on purpose — edit them here, in one file, with no agent-registration to keep in step.
