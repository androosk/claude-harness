# Global rules

These load into every session. Facts about one workspace (repo map, base branches, tracker field ids, domain vocabulary) belong in that workspace's `CLAUDE.md` (see `templates/project-CLAUDE.md`), not here. Procedures belong in skills. This file holds only what is true everywhere.

## Workflow
- Picking up a ticket: `/dev-flow` defines the pathway (ticket → worktree → tests-first → fresh-instance review → hand-off). Do not run `/arch-review` on pickup; tickets that reach implementation have been through it.
- Reviewing a diff or PR: `/diff-review`. Reviewing a ticket's scope: `/arch-review`. Checking the sprint: `/sprint-status`. Drafting anything that goes out under my name: `/ai-responses` first.
- All new work happens in a git worktree created for the ticket. Never edit a shared checkout directly.
- I handle git myself: staging, commits, pushes, PRs. Creating the branch and worktree up front is welcome; leave everything else in the working tree and do not offer commits or PRs.
- If a project memory and a skill disagree on procedure, the skill wins; flag the stale memory.
- If you deliberately deviate from an explicit skill instruction, for any reason, announce it in one line, naming what you are following instead. Silent deviations are how conventions rot.

## Reading material goes in artifact pages, not markdown files
- Never write a `.md` file for me to read. Anything whose reader is me and is too long for a terminal reply (report, summary, analysis, plan, review packet, comparison, decision list) is published as an artifact page: load the `reader-page` skill and follow it.
- Files that a repo, tool, script, skill or later session reads stay files (CLAUDE.md, SKILL.md, memory, READMEs and docs a repo checks in, plan and state files). If I'm also meant to read one, keep the file and publish the page as well.
- Three or more questions or decisions for me, or one that needs context to answer: make them answerable inside the page and read my answers back from it. Don't ask me to reply "1. yes, 2. …" in chat.
- This holds inside skills: where a skill says to write a reader-facing `.md`, publish the page instead and say so in one line. Exception: diff-review's `--comment` and `--doc` outputs stay files.

## Follow-ups list
- I keep one list of things owed; `~/.claude/followups.md` says where it lives, its format and its rules. When work ends with something left for me to do or wait for, add it; when a listed thing gets done, mark it done. No need to ask me before updating the list. If that file does not exist, skip this.

## Code comments
- Be parsimonious. A comment earns its place only by stating what the code cannot: a non-obvious constraint, invariant, or why, in ONE line, not a block. When in doubt, no comment.
- Comments describe what the code does NOW, functionality only. Never narrate decisions, alternatives, history, or our conversation. No "this is not X, but Y", no "changed from…", no "per discussion…". Just state what it is. (Enforced by `hooks/comment-narration-check.py`.)

## Command hygiene
- Keep Bash calls atomic so the permission allowlist can match them: one command per call; no `&&`, `;`, pipes, redirection, or `$(…)`; `cd` into the repo once as its own call, then issue bare commands (never `git -C <path>`).
- A settings deny rule is not me declining. When a command is denied, read the reason the hook prints and do what it says; do not report it as my decision.
