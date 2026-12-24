# <workspace> — working conventions

This is the per-workspace `CLAUDE.md` that sits in the folder holding your repos. It carries the facts a session needs every time and that no skill can know: where things are, which branch is the base, how the tracker is laid out, which words mean what. Procedures stay in skills; universal rules stay in the global `CLAUDE.md`. Keep it under a screen.

## Repo map
- `<monorepo>` — primary monorepo (pnpm + turbo); most day-to-day work happens here. Integration branch is `development` (origin/HEAD points at `master`; don't base work on it).
- `<integration-service>` — the layer that talks to <external system>; base `master`.
- `<scheduling-service>` — standalone TypeScript service; base `master`.
- Anything else sits at the root of this directory; base is the repo's `origin/HEAD`.

## Workflow
- When I start work on a ticket, invoke `/dev-flow` first; it defines the full pathway (ticket → worktree → implement → verify → `/diff-review` → PR).
- All new work happens in a git worktree created for the ticket, at `worktrees/<repo>/<KEY>`. Branch naming: `<code-owner>/<KEY>/brief-summary`. Don't infer conventions from existing branches; they get pruned.
- I handle git myself. Creating the branch and worktree up front is welcome; don't offer commits or PRs, I'll ask.
- Do NOT run `/arch-review` when picking up a ticket; tickets that reach me have already been through it. I invoke it separately.
- Capability that talks to <external system> has TWO homes: `<integration-service>` and `<monorepo>/packages/<client-package>`. Sweep BOTH before writing code that touches it; extend-vs-duplicate, and which home new code belongs in, are flagged decisions, never silent ones.

## Tracker conventions (<PROJ> project)
- Atlassian cloudId: `<cloudId>` (site `<site>.atlassian.net`). Use it directly instead of calling `getAccessibleAtlassianResources`.
- Ticket content lives in up to three places; read every one that is populated, any subset may carry the scope:
  - **Technical Tab** = the issue Description field (build/acceptance spec).
  - **Business Requirements** = User Story (`<customfield_user_story>`) + Expected Outcome (`<customfield_expected_outcome>`).
  - **Activity** = issue comments; often carries scope changes and decisions that supersede the description.
- Story points are `<customfield_story_points>`; a second estimate field is empty everywhere and misleads.
- `<customfield_impacted_users>` is blast radius, not sizing.

## Domain vocabulary (ticket language vs repo names)
- **"<Product word>" is overloaded; known trap.** In ticket language it means <the business surface>. It is NOT `<monorepo>/apps/<similar-name>`, despite the name. When a ticket says "in <product word>", resolve which surface is meant from the epic/team context, state which reading you adopted, and flag it if the reading changes scope.

## Code comments
- Be parsimonious. A comment earns its place only by stating what the code cannot, in ONE line. When in doubt, no comment.
- Comments describe what the code does NOW, functionality only. Never narrate decisions, alternatives, history, or our conversations.

## Command hygiene
- One command per Bash call; no `&&`, `;`, pipes, redirection, or `$(…)`; `cd` into the repo once as its own call, then bare commands (never `git -C <path>`).
