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
    "xxd", "od", "hexdump",
}
# Read-only git subcommands (mutating ones are deliberately absent).
SAFE_GIT = {
    "diff", "log", "show", "status", "grep", "blame", "cat-file", "ls-files",
    "ls-tree", "diff-tree", "diff-index", "diff-files", "check-ignore", "check-attr",
    "rev-parse", "rev-list", "merge-base", "symbolic-ref", "describe",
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
        return bool(args) and args[0].endswith(("/blast_radius.py", "/cost_report.py", "/verify_findings.py", "/readiness.py", "/incremental_delta.py"))
    if base == "find":
        return find_ro(args)
    if base == "pnpm":
        return pnpm_ro(args)
    if base == "npm":
        return npm_ro(args)
    if base == "curl":
        return curl_ro(args)
    if base == "xargs":
        return xargs_ro(args)
    if base == "sed":
        return sed_ro(args)
    if base == "awk":
        return awk_ro(args)
    if base == "npx":
        return npx_ro(args)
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
    if sub == "branch":
        return branch_ro(rest)
    return False


# `git branch` is dual-use: listing (-a / --list / --contains / --merged / -v) is
# read-only; create / delete / rename / move / set-upstream is a write. Allow only
# the read-only forms — requires a read/list flag and forbids every write flag.
_BRANCH_WRITE = {"-d", "-D", "--delete", "-m", "-M", "--move", "-c", "-C", "--copy",
                 "-f", "--force", "-u", "--unset-upstream", "--edit-description"}
_BRANCH_READ = {"-a", "--all", "-r", "--remotes", "-l", "--list", "-v", "-vv",
                "--verbose", "--contains", "--no-contains", "--merged", "--no-merged",
                "--show-current", "--points-at", "--format", "--sort", "--color",
                "--column", "--no-column"}


def branch_ro(args):
    for a in args:
        if a in _BRANCH_WRITE or a.startswith("--set-upstream-to"):
            return False
    if not args:                       # bare `git branch` == list
        return True
    return any(a in _BRANCH_READ or a.startswith(
        ("--contains=", "--merged=", "--no-merged=", "--points-at=", "--format=", "--sort="))
        for a in args)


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


# `find` only lists/tests; it mutates ONLY via an action that runs a command or
# writes a file. Read-only iff none of those actions appear.
FIND_WRITE_ACTIONS = {"-delete", "-exec", "-execdir", "-ok", "-okdir",
                      "-fprint", "-fprint0", "-fprintf", "-fls"}


def find_ro(args):
    return not any(a in FIND_WRITE_ACTIONS for a in args)


# pnpm is dual-use (install/add/remove/exec/run/dlx/patch/store-prune all mutate).
# Allowlist only the read-only inspection subcommands; everything else prompts.
_PNPM_VALUE_FLAGS = {"--filter", "-F", "--dir", "-C", "--workspace-root"}
_PNPM_RO_SUB = {"ls", "list", "why", "outdated", "licenses", "root", "bin"}


def pnpm_ro(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _PNPM_VALUE_FLAGS else 1
    rest = args[i:]
    if not rest:
        return False
    sub, tail = rest[0], rest[1:]
    if sub in ("m", "recursive"):
        return bool(tail) and tail[0] in ("ls", "list")
    if sub == "store":
        return bool(tail) and tail[0] in ("path", "status")
    if sub == "config":
        return bool(tail) and tail[0] in ("get", "list")
    return sub in _PNPM_RO_SUB


# npm read-only metadata subcommands — view/info/show (registry lookups, incl. `readme`),
# ls/outdated/explain (local tree + registry), search/ping, config get/list, pkg get. Any
# write sub (install/publish/run/exec/…) isn't in the set, so it falls through to a prompt.
_NPM_VALUE_FLAGS = {"-C", "--prefix", "--registry", "--userconfig",
                    "--globalconfig", "-w", "--workspace"}
_NPM_RO_SUB = {"view", "info", "show", "ls", "list", "outdated", "ping",
               "search", "explain", "root", "prefix", "bin"}


def npm_ro(args):
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 2 if args[i] in _NPM_VALUE_FLAGS else 1
    rest = args[i:]
    if not rest:
        return False
    sub, tail = rest[0], rest[1:]
    if sub == "config":
        return bool(tail) and tail[0] in ("get", "list", "ls")
    if sub == "pkg":
        return bool(tail) and tail[0] == "get"
    return sub in _NPM_RO_SUB


# curl is read-only ONLY as a plain GET/HEAD to an http(s) URL with output to stdout.
# Pure whitelist: every token must be a safe flag (or its value) or an http(s) URL. A
# request body, upload, or method override (-d/--data*/--json/-F/-T/-X), local-file output
# (-o/-O/-D/--output*/-c cookie-jar), a config file (-K), or ANY unrecognized token means
# "not proven read-only" -> prompt. Egress via a GET URL is inherent to fetching (same class
# as `gh api` reads); only local writes / remote mutation are barred. wget is intentionally
# absent — it writes a file by default.
_CURL_BOOL_SHORT = set("sSLfkiIvgj0146")
_CURL_VALUE_SHORT = set("HAebmruwz")
_CURL_BOOL_LONG = {
    "--silent", "--show-error", "--location", "--location-trusted", "--fail",
    "--fail-with-body", "--insecure", "--compressed", "--get", "--head",
    "--include", "--http1.0", "--http1.1", "--http2", "--ipv4", "--ipv6",
    "--tlsv1.2", "--tlsv1.3", "--no-progress-meter", "--globoff",
    "--path-as-is", "--raw", "--verbose",
}
_CURL_VALUE_LONG = {
    "--header", "--user-agent", "--referer", "--max-time", "--connect-timeout",
    "--retry", "--retry-delay", "--retry-max-time", "--write-out", "--range",
    "--resolve", "--user", "--url", "--proto", "--max-redirs", "--max-filesize",
    "--cookie", "--oauth2-bearer", "--cacert", "--cert", "--key", "--limit-rate",
    "--dns-servers", "--connect-to", "--time-cond",
}


def curl_ro(args):
    it = iter(args)
    seen_url = False
    for tok in it:
        if tok.startswith(("http://", "https://")):
            seen_url = True
        elif tok == "--":
            continue
        elif tok.startswith("--"):
            name = tok.split("=", 1)[0]
            if name in _CURL_BOOL_LONG:
                continue
            if name in _CURL_VALUE_LONG:
                val = tok.split("=", 1)[1] if "=" in tok else next(it, None)
                if val is None:
                    return False
                if name == "--url" and val.startswith(("http://", "https://")):
                    seen_url = True
                continue
            return False
        elif tok.startswith("-") and len(tok) > 1:
            if len(tok) == 2 and tok[1] in _CURL_VALUE_SHORT:
                if next(it, None) is None:
                    return False
                continue
            if all(c in _CURL_BOOL_SHORT for c in tok[1:]):
                continue
            return False
        else:
            return False                       # a bare non-URL arg -> can't prove; prompt
    return seen_url


# xargs runs a command per input line; read-only iff that command is itself a
# known read-only binary (or absent -> xargs defaults to echo). Else prompt.
_XARGS_VALUE_FLAGS = {"-I", "-n", "-P", "-L", "-s", "-d", "-E", "-a",
                      "--max-args", "--max-procs", "--replace", "--delimiter"}


def xargs_ro(args):
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            i += 1
            break
        if a.startswith("-"):
            i += 2 if a in _XARGS_VALUE_FLAGS else 1
            continue
        break
    rest = args[i:]
    if not rest:
        return True
    base = rest[0].rsplit("/", 1)[-1]
    if base in PLAIN:
        return True
    if base == "git":
        return git_ro(rest[1:])
    return False


# sed/awk are read-only ONLY in slice/filter forms. Allow when we can prove the
# script neither edits in place, nor reads/writes a file, nor executes anything.
# Any doubt -> fall through to the normal prompt (never a false allow).
def sed_ro(args):
    scripts, i, n = [], 0, len(args)
    while i < n:
        a = args[i]
        if a.startswith("-i") or a.startswith("--in-place"):
            return False                          # in-place edit == write
        if a in ("-f", "--file"):
            return False                          # script from a file: can't vet it
        if a in ("-e", "--expression"):
            if i + 1 >= n:
                return False
            scripts.append(args[i + 1]); i += 2; continue
        if a.startswith("-e"):
            scripts.append(a[2:]); i += 1; continue
        if a.startswith("--expression="):
            scripts.append(a.split("=", 1)[1]); i += 1; continue
        if a.startswith("-"):
            i += 1; continue                      # -n, -E, -s, -z, … are read-only
        scripts.append(a); i += 1; break          # first bare arg is the script
    if not scripts:
        return False
    # reject any w/W (write file), r/R (read file), or e (execute) command letter
    return not any(c in s for s in scripts for c in "wWrRe")


# awk is read-only unless its program redirects/pipes output, reads via getline,
# or shells out. Program-from-file (-f) can't be vetted -> not auto-approved.
_AWK_UNSAFE = (">", "|", "system", "getline", "close", "`", "/dev/std", "ENVIRON")


def awk_ro(args):
    prog, i, n = None, 0, len(args)
    while i < n:
        a = args[i]
        if a in ("-f", "--file"):
            return False
        if a in ("-v", "-F"):
            i += 2; continue
        if a.startswith("-"):
            i += 1; continue
        prog = a; break                           # first bare arg is the program text
    if prog is None:
        return False
    return not any(tok in prog for tok in _AWK_UNSAFE)


# npx runs arbitrary packages, so only clear the read-only `turbo` inspections the
# diff-review skill uses for monorepo ripple — never a real `turbo run` that executes.
def npx_ro(args):
    return bool(args) and args[0] == "turbo" and turbo_ro(args[1:])


def turbo_ro(args):
    if not args:
        return False
    sub = args[0]
    if sub in ("ls", "list", "query"):
        return True
    if sub == "run":  # a build/test run is a write; only a dry run is read-only
        return any(a in ("--dry", "--dry-run") or a.startswith("--dry=") for a in args)
    return False


if __name__ == "__main__":
    main()
