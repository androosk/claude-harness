#!/usr/bin/env python3
"""PreToolUse hook (Bash matcher): deny the commands settings.json denies, with a reason.

A settings deny rule reaches Claude as a bare "Permission ... has been denied", which reads
exactly like the user declining, so agents misreport it and drop the edit. This hook denies
the same commands first and says what to do instead. The settings rules stay as the backstop.

  sed -i / sed -I / perl -i   -> use the Edit tool
  sh|bash|zsh -c              -> run the inner command directly
  git merge / git rebase      -> the user runs these (also catches `git -C <path> merge`)
  git pull without --ff-only  -> a merge or rebase in disguise; same owner

Fails open on its own errors.
"""
import json
import os
import re
import shlex
import sys

SEPARATORS = re.compile(r"^[;&|()]+$")
GIT_OPTS_WITH_ARG = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}
NOT_USER = "This is a settings deny rule, not the user declining — don't report it as their decision. "


def tokens(cmd):
    try:
        lex = shlex.shlex(cmd, posix=True, punctuation_chars=";&|()")
        lex.whitespace_split = True
        return list(lex)
    except ValueError:
        return cmd.split()


def segments(toks):
    seg = []
    for t in toks:
        if SEPARATORS.match(t):
            if seg:
                yield seg
            seg = []
        else:
            seg.append(t)
    if seg:
        yield seg


def sed_inplace(args):
    for a in args:
        if a == "--in-place" or a.startswith("--in-place="):
            return True
        m = re.match(r"-([a-zA-Z]+)", a)
        if m and not a.startswith("--") and ("i" in m.group(1) or "I" in m.group(1)):
            return True
    return False


def perl_inplace(args):
    return any(re.match(r"-[pnlaswtTcCWX0-9]*i", a) for a in args)


def shell_c(args):
    return any(re.match(r"-[a-zA-Z]*c[a-zA-Z]*$", a) for a in args if not a.startswith("--"))


def git_sub(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a in GIT_OPTS_WITH_ARG:
            i += 2
        elif a.startswith("-"):
            i += 1
        else:
            return a
    return None


def check(seg):
    for i, t in enumerate(seg):
        name = os.path.basename(t)
        rest = seg[i + 1:]
        if name in ("sed", "gsed") and sed_inplace(rest):
            return NOT_USER + "In-place sed is denied. Make this change with the Edit tool (Write for a new file)."
        if name == "perl" and perl_inplace(rest):
            return NOT_USER + "In-place perl is denied. Make this change with the Edit tool (Write for a new file)."
        if name in ("sh", "bash", "zsh") and shell_c(rest):
            return NOT_USER + "`<shell> -c` is denied. Run the inner command directly, one command per Bash call."
        if name == "git" and git_sub(rest) in ("merge", "rebase"):
            return NOT_USER + "git merge/rebase are the user's to run. Leave the tree as is and say what's needed."
        if name == "git" and git_sub(rest) == "pull" and "--ff-only" not in rest:
            return NOT_USER + ("git pull without --ff-only is a merge or rebase, which are the user's to run. "
                                 "Use `git pull --ff-only`, or `git fetch origin` and leave the tree as is.")
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    if data.get("tool_name") != "Bash":
        sys.exit(0)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    for seg in segments(tokens(cmd)):
        reason = check(seg)
        if reason:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }}))
            break
    sys.exit(0)


main()
