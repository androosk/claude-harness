# Hooks

Hooks are where a rule goes once prose has failed to hold it. A line in `CLAUDE.md` is advice the model weighs against everything else in context; a hook is code the harness runs on every tool call, and it cannot be argued with, forgotten, or overridden by a stale memory. Each hook here started life as a rule in a `CLAUDE.md` or a skill that an agent broke anyway.

Every hook fails open on its own errors: an exception or unparseable input exits 0 and the normal permission flow decides. Register them in `~/.claude/settings.json`; `config/settings.example.json` shows the exact blocks.

| Hook | Event | What it does | Direction |
|---|---|---|---|
| `readonly-autoapprove.py` | `PreToolUse` on `Bash\|Read\|Grep\|Glob\|LS\|NotebookRead` | Auto-approves calls it can **prove** are read-only: an allowlist of plain binaries, read-only `git`/`gh`/`pnpm`/`npm`/`turbo` subcommands, slice-only `sed`/`awk`, plain `curl` GETs, and compound pipelines of those, parsed with a quote-aware scanner. Exists so a deep review (hundreds of read commands) runs without a prompt per call. | **Allow only.** Never denies. A write, redirect, `$(…)`, subshell, background `&`, or unknown binary makes it print nothing, so your allowlist and then a prompt apply unchanged. Worst case: a safe command still prompts. |
| `deny-rule-explainer.py` | `PreToolUse` on `Bash` | Denies the same commands the settings `deny` list denies (`sed -i`, `perl -i`, `sh -c`, `git merge`, `git rebase`, `git pull` without `--ff-only`) but **with a reason**. A bare settings deny reaches the model as "Permission has been denied", which reads exactly like the user saying no, so agents misreport it as a decision and drop the edit. | Deny with explanation; the settings rules stay as the backstop. |
| `worktree-guard.py` | `PreToolUse` on `Bash`, filtered to `git *` and `graphify *` | Enforces the worktree layout (`<root>/worktrees/<repo>/<KEY>`) and branch naming (`<code-owner>/<KEY>/<slug>`) on `git worktree add`, and blocks `graphify update` inside a worktree (the graph there is a symlink to the main checkout's; an update would overwrite it with branch WIP). Edit the three constants at the top for your machine; `TICKET_PREFIXES` takes one entry per tracker project. | Deny (exit 2) with the correct shape printed. A detached `diff-review` worktree is exempt. |
| `comment-narration-check.py` | `PostToolUse` on `Edit\|Write\|MultiEdit` | Reads the comment lines an edit **added** and blocks on: narration of history or decisions ("previously", "no longer", "as discussed", "this is not X"), a ticket key with no functional reason, or a 2+ line comment block in the landed file. The edit has already landed; the reason goes back to the model to fix the comment in its next step. Scoped to `ROOTS` so it never fires on files outside your work checkouts. | Block with the offending lines listed. Turn the block-length check off with `BLOCK_CHECK`. |

## Safety model, in one paragraph

Approval hooks only ever widen what runs **without a prompt**, and only for what they can prove; denial hooks only ever narrow it, and say why. Nothing here grants a write. Read each one before installing: hooks run on every tool call in every session, and a plugin that ships a hook is a supply-chain surface on every machine that installs it.

## Testing a hook

Each hook reads one JSON object on stdin, the same shape Claude Code sends. Feed it a sample and read the decision:

```
printf '%s' '{"tool_name":"Bash","tool_input":{"command":"git log --oneline -5"}}' | python3 hooks/readonly-autoapprove.py
```

An approval prints a JSON decision, a denial prints the reason (exit 2 for the guards), and silence means the hook left the call to the normal permission flow. A table of such cases in a shell script, with no network and no model, is the whole test harness a hook needs.
