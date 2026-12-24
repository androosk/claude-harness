#!/usr/bin/env python3
"""PreToolUse guard (Bash matcher): deterministic enforcement of worktree conventions.

Registered in ~/.claude/settings.json. Exit 2 blocks the tool call and feeds
stderr back to Claude; exit 0 allows. Two rules:

  1. `git worktree add` under the work root must follow the layout:
       path   -> <WORK_ROOT>/worktrees/<repo>/<KEY>-<n>
       branch -> <code-owner>/<KEY>-<n>/<brief-summary>   (when -b/-B creates one)
     where <KEY> is any project key in TICKET_PREFIXES.
  2. `graphify update` must never run inside a git worktree: graphify-out there
     is a symlink to the MAIN checkout's graph, so an update would rewrite the
     shared graph with this branch's uncommitted WIP.

Convention source: the dev-flow skill, Stage 3, and the workspace CLAUDE.md. Hooks are
the place for rules the agent should never forget but often does: a prose rule lost to a
stale memory once; this guard cannot be argued with.

Edit the three constants below for your machine.
"""
import json
import os
import re
import shlex
import sys

WORK_ROOT = os.path.expanduser("~/code")       # the folder that holds your repos
TICKET_PREFIXES = ("PROJ",)                    # your tracker's project keys, one entry per project
CODE_OWNER = r"[a-z][a-z0-9-]*"                # regex for the branch prefix; pin to your name to be strict

WORKTREES = os.path.join(WORK_ROOT, "worktrees")
KEY = "|".join(TICKET_PREFIXES)
KEY_RE = r"(?:" + "|".join(re.escape(p) for p in TICKET_PREFIXES) + r")"
PATH_RE = re.compile(r"^" + re.escape(WORKTREES) + r"/[^/]+/" + KEY_RE + r"-\d+/?$")
BRANCH_RE = re.compile(r"^" + CODE_OWNER + r"/" + KEY_RE + r"-\d+/[A-Za-z0-9._-]+$")


def deny(msg):
    print(msg, file=sys.stderr)
    sys.exit(2)


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # unparseable input: never block on our own bug
    if data.get("tool_name") != "Bash":
        sys.exit(0)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    cwd = data.get("cwd") or ""

    # Rule 2: graphify update inside a worktree (.git as a *file* marks a worktree)
    if re.search(r"\bgraphify\s+update\b", cmd):
        if os.path.isfile(os.path.join(cwd, ".git")) or "/worktrees/" in cwd + "/":
            deny(
                "BLOCKED: `graphify update` inside a git worktree. graphify-out here is a "
                "symlink to the MAIN checkout's graph; updating from a worktree would rewrite "
                "the shared graph with this branch's uncommitted WIP. cd to the main checkout "
                "to update, or keep using the graph read-only from here."
            )

    # Rule 1: git worktree add layout + branch naming
    m = re.search(r"\bgit\b(.*?)\bworktree\s+add\b(.*)$", cmd, re.DOTALL)
    if not m:
        sys.exit(0)
    # Carve-out: diff-review's throwaway, read-only review worktree (detached HEAD,
    # never a branch, auto-removed when the review ends) is NOT ticket dev work.
    if "--detach" in m.group(2) and "diff-review" in m.group(2):
        sys.exit(0)
    if WORK_ROOT not in cmd and not cwd.startswith(WORK_ROOT):
        sys.exit(0)  # only police work under the work root
    try:
        args = shlex.split(m.group(2))
    except ValueError:
        args = m.group(2).split()

    branch = None
    positionals = []
    i = 0
    while i < len(args):
        a = args[i]
        if a in ("-b", "-B"):
            if i + 1 < len(args):
                branch = args[i + 1]
            i += 2
        elif a in ("--reason", "--orphan"):
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            positionals.append(a)
            i += 1

    path = positionals[0] if positionals else None
    if path and not os.path.isabs(path):
        path = os.path.normpath(os.path.join(cwd, path))

    problems = []
    if path and not PATH_RE.match(path):
        problems.append(
            f"worktree path must be {WORKTREES}/<repo>/<{KEY}>-<n>  (got: {path})"
        )
    if branch and not BRANCH_RE.match(branch):
        problems.append(
            f"branch must be <code-owner>/<{KEY}>-<n>/<brief-summary>  (got: {branch})"
        )
    if problems:
        deny(
            "BLOCKED by worktree convention guard:\n- "
            + "\n- ".join(problems)
            + "\nCorrect shape:\n  git worktree add --no-track "
            + WORKTREES
            + f"/<repo>/{TICKET_PREFIXES[0]}-1234 -b <code-owner>/{TICKET_PREFIXES[0]}-1234/short-slug origin/<base>\n"
            "Convention source: the dev-flow skill, Stage 3, and the workspace CLAUDE.md. "
            "If this block is wrong for a legitimate edge case, stop and ask the developer."
        )
    sys.exit(0)


main()
