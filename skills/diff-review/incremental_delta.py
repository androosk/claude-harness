#!/usr/bin/env python3
"""Interdiff for an incremental re-review: what the PR changes NOW that it did not change at
the previously reviewed head.

Both inputs are PR diffs measured against the base branch (merge-base..head), so a base
merge or rebase between the two heads cancels out. A two-head `git diff <prev> <head>`
would carry the base branch's own movement inside the PR's files, and a reviewer told
"this is the author's new work" builds a well-argued finding on code nobody in the PR wrote.

    incremental_delta.py --pr <n> --prev <SHA_prev> --base <BASE> [--repo DIR]   # runs gh + git itself
    gh pr diff <n> | incremental_delta.py --head - --prev <SHA_prev> --base <BASE> [--repo DIR]
    incremental_delta.py --head head.diff --prev-diff prev.diff                   # both diffs from files

With --prev/--base it runs `git merge-base <BASE> <SHA_prev>` and `git diff <mb> <SHA_prev>`
itself (read-only) — the PR's diff as it stood at the prior review.

Emits JSON:
  scope      {path: {new_lines: [HEAD line numbers of `+` lines absent from the prior diff],
                     removed:   [{old_line, text}: `-` lines absent from the prior diff]}}
  unchanged  paths whose PR diff is content-identical to before (hunks shifted, nothing authored)
  dropped    paths the PR no longer touches
  summary    one terminal line
An empty `scope` means base-merge only — skip the re-review.

Matching is by line content per file (a multiset, order-aware for repeats), so a hunk that
merely moved down 40 lines because the base grew is not new. Its price: an identical line
the author added a second time counts once, and a rename since the prior review reads as
one dropped path plus one new file.
"""
import argparse
import json
import re
import subprocess
import sys
from collections import Counter

_HUNK = re.compile(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@")
_SKIP = ("diff --git", "index ", "old mode", "new mode", "rename ", "similarity ",
         "new file", "deleted file", "Binary ")


def _path(marker):
    p = marker[4:].strip()
    if p == "/dev/null":
        return None
    return p[2:] if p[:2] in ("a/", "b/") else p


def parse(diff):
    """{path: [(kind, new_no, old_no, text), ...]}; kind ∈ {'+','-',' '}. A deleted file is
    keyed by its old path so its removed lines still count."""
    files, path, oldp, newno, oldno = {}, None, None, None, None
    for ln in diff.splitlines():
        if ln.startswith("--- "):
            oldp = _path(ln)
            continue
        if ln.startswith("+++ "):
            path = _path(ln) or oldp
            newno = oldno = None
            continue
        if ln.startswith(_SKIP):
            continue
        m = _HUNK.match(ln)
        if m:
            oldno, newno = int(m.group(1)), int(m.group(2))
            continue
        if path is None or newno is None:
            continue
        rows = files.setdefault(path, [])
        if ln.startswith("+"):
            rows.append(("+", newno, None, ln[1:]))
            newno += 1
        elif ln.startswith("-"):
            rows.append(("-", None, oldno, ln[1:]))
            oldno += 1
        elif ln.startswith("\\"):
            continue
        else:
            rows.append((" ", newno, oldno, ln[1:] if ln.startswith(" ") else ln))
            newno += 1
            oldno += 1
    return files


def _new_since(rows, kind, prior_count):
    """Rows of `kind` whose content occurs more times now than it did in the prior diff."""
    seen, out = Counter(), []
    for k, newno, oldno, text in rows:
        if k != kind:
            continue
        seen[text] += 1
        if seen[text] > prior_count.get(text, 0):
            out.append((newno, oldno, text))
    return out


def interdiff(head_diff, prev_diff):
    head, prev = parse(head_diff), parse(prev_diff)
    scope, unchanged = {}, []
    for path, rows in head.items():
        prows = prev.get(path, [])
        prev_plus = Counter(t for k, _, _, t in prows if k == "+")
        prev_minus = Counter(t for k, _, _, t in prows if k == "-")
        head_plus = Counter(t for k, _, _, t in rows if k == "+")
        head_minus = Counter(t for k, _, _, t in rows if k == "-")
        if head_plus == prev_plus and head_minus == prev_minus:
            unchanged.append(path)
            continue
        added = [n for n, _, _ in _new_since(rows, "+", prev_plus)]
        removed = [{"old_line": o, "text": t} for _, o, t in _new_since(rows, "-", prev_minus)]
        if added or removed:
            scope[path] = {"new_lines": added, "removed": removed}
        else:
            unchanged.append(path)  # only lines the PR stopped changing; nothing to review
    dropped = sorted(p for p in prev if p not in head)
    return scope, sorted(unchanged), dropped


def _run(cmd, repo):
    r = subprocess.run(cmd, cwd=repo, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"{' '.join(cmd[:3])} failed: {r.stderr.strip()}")
    return r.stdout


def main():
    ap = argparse.ArgumentParser(description="Interdiff for an incremental diff-review re-review.")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--pr", type=int, help="PR number — runs `gh pr diff <n>` itself for the current diff")
    src.add_argument("--head", help="current PR diff (merge-base..HEAD) — a file, or - for stdin")
    ap.add_argument("--prev", help="the previously reviewed head SHA (with --base)")
    ap.add_argument("--base", help="the PR's base ref, e.g. origin/development (with --prev)")
    ap.add_argument("--prev-diff", help="the prior PR diff from a file, instead of --prev/--base")
    ap.add_argument("--repo", default=None, help="repo checkout for gh/git (default: cwd)")
    a = ap.parse_args()

    if a.pr is not None:
        head_diff = _run(["gh", "pr", "diff", str(a.pr)], a.repo)
    elif a.head == "-":
        head_diff = sys.stdin.read()
    else:
        head_diff = open(a.head, encoding="utf-8", errors="replace").read()

    mb = None
    if a.prev_diff:
        prev_diff = open(a.prev_diff, encoding="utf-8", errors="replace").read()
    elif a.prev and a.base:
        git = ["git", "-c", "color.ui=never"]
        mb = _run(git + ["merge-base", a.base, a.prev], a.repo).strip()
        prev_diff = _run(git + ["diff", "-M", "--no-ext-diff", mb, a.prev], a.repo)
    else:
        ap.error("give --prev-diff FILE, or --prev SHA with --base REF")

    scope, unchanged, dropped = interdiff(head_diff, prev_diff)
    since = f" since {a.prev[:9]}" if a.prev else ""
    summary = (f"{len(scope)} file(s) with PR-authored change{since} · "
               f"{len(unchanged)} unchanged · {len(dropped)} dropped"
               + ("" if scope else " → base-merge only, skip the re-review"))
    print(json.dumps({"prev_head": a.prev, "prev_merge_base": mb, "scope": scope,
                      "unchanged": unchanged, "dropped": dropped, "summary": summary},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
