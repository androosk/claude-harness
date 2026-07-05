#!/usr/bin/env python3
"""PreToolUse hook — auto-approve provably read-only tool calls so review runs
don't stop for permission.

SAFETY MODEL: only ever emits `permissionDecision: "allow"` for calls it can prove
are read-only. For anything ambiguous it prints nothing and exits 0, so the normal
permission flow (settings allowlist, then a prompt) still applies. It NEVER denies
and NEVER blocks. Worst case: a safe command still prompts — never the reverse.

It is allowlist-based: unknown binaries, writes, redirections to a real file,
command substitution `$(…)`/backticks, process substitution, subshells, and
backgrounding `&` all fall through to the normal prompt. The command is split into
pipeline segments with a QUOTE-AWARE scanner (so a `|`, `>`, `=>`, or `\\|` inside a
quoted grep/jq pattern is never mistaken for a shell operator).
"""
import json
import shlex
import sys

READ_TOOLS = {"Read", "Grep", "Glob", "LS", "NotebookRead"}

# Binaries that cannot mutate state or exec other programs.
PLAIN = {
    "cat", "head", "tail", "wc", "ls", "echo", "pwd", "true", "false", "printf",
    "grep", "egrep", "fgrep", "rg", "jq", "base64", "sort", "uniq", "cut", "tr",
    "nl", "comm", "diff", "basename", "dirname", "cmp", "column", "tac", "rev",
    "fold", "test", "date", "du", "df", "stat", "file", "tree", "which", "type",
    "realpath", "readlink", "cksum", "md5sum", "sha1sum", "sha256sum", "seq", "cd",
}
# Read-only git subcommands (mutating ones are deliberately absent).
SAFE_GIT = {
    "diff", "log", "show", "status", "grep", "blame", "cat-file", "ls-files",
    "ls-tree", "rev-parse", "rev-list", "merge-base", "symbolic-ref", "describe",
    "for-each-ref", "shortlog", "whatchanged", "annotate", "name-rev", "cherry",
    "fetch", "ls-remote", "show-ref", "show-branch", "reflog", "count-objects",
}


def emit_allow(reason):
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "permissionDecision": "allow",
        "permissionDecisionReason": reason,
    }}))
    sys.exit(0)


def passthrough():
    sys.exit(0)  # no stdout -> normal permission flow decides


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        passthrough()
    tool = data.get("tool_name", "")
    if tool in READ_TOOLS:
        emit_allow(tool + " is read-only")
    if tool != "Bash":
        passthrough()
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if isinstance(cmd, str) and cmd.strip() and readonly_cmd(cmd):
        emit_allow("read-only shell command")
    passthrough()


def readonly_cmd(cmd):
    segs = split_segments(cmd)
    if segs is None:               # unsafe top-level construct detected
        return False
    for s in segs:
        s = s.strip()
        if not s:
            continue
        try:
            toks = shlex.split(s)
        except ValueError:
            return False
        if not segment_ok(toks):
            return False
    return True


def split_segments(cmd):
    """Split on TOP-LEVEL pipeline operators (| || && ;), respecting quotes.
    Returns the list of segment strings, or None if it sees a construct we won't
    auto-approve: command/process substitution, subshell, backgrounding, or a
    redirection to anything other than /dev/null (or an fd dup like 2>&1)."""
    segs, cur, i, n = [], [], 0, len(cmd)
    sq = dq = False
    while i < n:
        c = cmd[i]
        nxt = cmd[i + 1] if i + 1 < n else ""
        if sq:
            cur.append(c)
            if c == "'":
                sq = False
            i += 1
            continue
        if dq:
            if c == "\\" and nxt:
                cur.append(c); cur.append(nxt); i += 2; continue
            cur.append(c)
            if c == '"':
                dq = False
            i += 1
            continue
        if c == "'":
            sq = True; cur.append(c); i += 1; continue
        if c == '"':
            dq = True; cur.append(c); i += 1; continue
        if c == "\\":
            cur.append(c)
            if nxt:
                cur.append(nxt); i += 2; continue
            i += 1; continue
        if c == "`":
            return None
        if c == "$" and nxt == "(":
            return None
        if c in "<>" and nxt == "(":      # process substitution
            return None
        if c in "()":                      # subshell
            return None
        if c in "<>":                      # redirection
            j = _consume_redirect(cmd, i)
            if j is None:
                return None
            i = j; continue
        if c == "&":
            if nxt == "&":
                segs.append("".join(cur)); cur = []; i += 2; continue
            if nxt == ">":                 # &> redirect
                j = _consume_redirect(cmd, i)
                if j is None:
                    return None
                i = j; continue
            return None                    # lone & == background
        if c == "|":
            segs.append("".join(cur)); cur = []
            i += 2 if nxt == "|" else 1
            continue
        if c in ";\n\r":            # statement separators (newline included!)
            segs.append("".join(cur)); cur = []; i += 1; continue
        cur.append(c); i += 1
    segs.append("".join(cur))
    return segs


def _consume_redirect(cmd, i):
    """At a redirection operator; return index past `op target` iff the target is
    /dev/null or an fd duplication (e.g. 2>&1), else None."""
    n = len(cmd)
    j = i
    op = ""
    while j < n and cmd[j] in "<>&":
        op += cmd[j]; j += 1
    while j < n and cmd[j] in " \t":
        j += 1
    k = j
    while k < n and cmd[k] not in " \t|&;<>\n":
        k += 1
    target = cmd[j:k]
    if ">" in op and target == "/dev/null":
        return k
    if "&" in op and target.isdigit():     # fd dup: >&1, 2>&1, &>… handled by digit
        return k
    return None


def segment_ok(toks):
    while toks and toks[0] in ("do", "then", "else", "{", "!", "time"):
        toks = toks[1:]                       # strip leading structural keywords
    if not toks:
        return True
    head = toks[0]
    if head in ("done", "fi", "esac", "}"):   # block terminators (split isolates them)
        return True
    if head == "for":                          # `for VAR in <literals>` only (no cmd runs)
        return "in" in toks
    if head in ("while", "until", "if", "elif", "case", "function", "((", "[[", "coproc"):
        return False                           # runs a condition cmd / unsupported -> prompt
    if "=" in head and head.split("=")[0].isidentifier():  # VAR=val prefix
        return False
    base = head.rsplit("/", 1)[-1]
    args = toks[1:]
    if base in PLAIN:
        return True
    if base == "git":
        return git_ro(args)
    if base == "gh":
        return gh_ro(args)
    if base == "graphify":
        return bool(args) and args[0] in ("query", "explain", "path")
    if base in ("python3", "python"):
        return bool(args) and args[0].endswith("/blast_radius.py")
    return False


def git_ro(args):
    i = 0
    while i < len(args):  # skip leading global options (-C path, -c k=v, --no-pager …)
        a = args[i]
        if a in ("-C", "--git-dir", "--work-tree", "-c"):
            i += 2; continue
        if a.startswith(("--git-dir=", "--work-tree=")) or a in ("--no-pager", "--paginate", "-P"):
            i += 1; continue
        break
    args = args[i:]
    if not args:
        return False
    sub, rest = args[0], args[1:]
    if sub in SAFE_GIT:
        return True
    if sub == "config":
        return any(t in ("--get", "--get-all", "--get-regexp", "--list", "-l") for t in rest)
    if sub == "remote":
        return (not rest) or rest[0] in ("-v", "show", "get-url")
    return False


def gh_ro(args):
    if not args:
        return False
    grp, rest = args[0], args[1:]
    if grp == "api":  # GET only — reject any write-method / field flag
        for t in rest:
            if t.split("=")[0] in ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"):
                return False
            if t.startswith("-X") or t.startswith("--method"):
                return False
        return True
    if grp == "pr":
        return bool(rest) and rest[0] in ("view", "diff", "list", "checks", "status")
    if grp == "repo":
        return bool(rest) and rest[0] in ("view", "list")
    if grp == "issue":
        return bool(rest) and rest[0] in ("view", "list", "status")
    if grp == "search":
        return True
    return False


if __name__ == "__main__":
    main()
