#!/usr/bin/env python3
"""diff-review deterministic pre-verifier — kill/correct findings before the LLM verifiers.

A sibling of blast_radius.py / cost_report.py: pure Python, no LLM. It runs the
*mechanical* half of Stage 3 over the reconciled reviewer findings so the expensive
adversarial verifiers only ever see claims that need actual judgment. It:

  - **auto-corrects** each finding's line — re-anchors the finding's `token` (a
    distinctive code string) in its file at HEAD (this is the Stage-4 re-anchor,
    done once, deterministically, no shell/parse-error surface);
  - **auto-kills** the provable duds — the cited code isn't in the file at HEAD
    (stale / misread), the fingerprint matches a prior review (already raised), or
    it's an exact duplicate of another finding this run;
  - **tags** each survivor `file_in_diff` and `inline_ok` (is (file, line) a
    RIGHT-side diff line? — the `--post` 422 guard), computed once.

Conservative by design: it only auto-kills on high-confidence signals (missing
code, prior-fingerprint, exact dup). Everything else it keeps and flags for the
LLM verifiers — it never drops a finding on a soft signal.

Input findings JSON (a list); each finding: {id, severity, file, line, title,
  token?, fingerprint?}. Emits JSON: {kept, killed, corrected, stats}.

Usage:
  verify_findings.py --findings f.json --repo <worktree> [--diff patch.diff] [--prior prior.json]
"""
import argparse
import json
import re
import sys
from pathlib import Path


def parse_diff(patch_text):
    """{path: set(RIGHT-side line numbers)} from a unified diff — the added + context
    lines GitHub will accept an inline comment on."""
    files, cur, newline = {}, None, None
    for line in patch_text.splitlines():
        if line.startswith("+++ "):
            p = line[4:].strip()
            p = p[2:] if p.startswith("b/") else p
            cur = None if p == "/dev/null" else p
            if cur:
                files.setdefault(cur, set())
            newline = None
        elif line.startswith("@@") and cur is not None:
            m = re.search(r"\+(\d+)", line)
            newline = int(m.group(1)) if m else None
        elif cur is not None and newline is not None:
            if line.startswith("+"):
                files[cur].add(newline); newline += 1
            elif line.startswith("-") or line.startswith("\\"):
                pass  # removed line (no RIGHT number) / "No newline at end of file"
            else:
                files[cur].add(newline); newline += 1  # context line
    return files


def find_token_line(repo, path, token):
    """1-based line of the first occurrence of `token` in repo/path, or None."""
    try:
        text = (Path(repo) / path).read_text(encoding="utf-8", errors="replace")
    except (FileNotFoundError, IsADirectoryError, OSError):
        return None
    for i, ln in enumerate(text.splitlines(), 1):
        if token in ln:
            return i
    return None


def norm(s):
    return re.sub(r"\s+", " ", (s or "").strip().lower())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--findings", required=True)
    ap.add_argument("--repo", required=True, help="worktree/checkout whose files are the PR HEAD")
    ap.add_argument("--diff", help="unified diff: a patch file, or '-' to read from stdin "
                                   "(e.g. `gh pr diff <n> | verify_findings.py … --diff -`) — enables file_in_diff + inline_ok")
    ap.add_argument("--prior", help="JSON list of prior-comment fingerprints to de-dupe against")
    a = ap.parse_args()

    findings = json.loads(Path(a.findings).read_text(encoding="utf-8"))
    if a.diff == "-":
        right = parse_diff(sys.stdin.read())
    elif a.diff:
        right = parse_diff(Path(a.diff).read_text(encoding="utf-8"))
    else:
        right = {}
    changed = set(right.keys())
    prior = set(json.loads(Path(a.prior).read_text(encoding="utf-8"))) if a.prior else set()

    kept, killed, corrected, seen = [], [], [], {}
    for fnd in findings:
        fid, path = fnd.get("id"), fnd.get("file")

        fp = fnd.get("fingerprint")
        if fp and fp in prior:
            killed.append({"id": fid, "reason": "already raised in a prior review (fingerprint match)"})
            continue

        token = fnd.get("token")
        if token and path:
            hit = find_token_line(a.repo, path, token)
            if hit is None:
                killed.append({"id": fid, "reason": f"cited code {token!r} not found in {path} at HEAD — stale or misread"})
                continue
            if hit != fnd.get("line"):
                corrected.append({"id": fid, "old": fnd.get("line"), "new": hit})
                fnd["line"] = hit

        # flags for the LLM verifiers + the posting step (NOT auto-kills)
        fnd["file_in_diff"] = (not a.diff) or (path in changed)
        fnd["inline_ok"] = bool(a.diff) and path in right and fnd.get("line") in right.get(path, set())

        key = (path, fnd.get("line"), norm(fnd.get("title")))
        if key in seen:
            killed.append({"id": fid, "reason": f"exact duplicate of finding {seen[key]}"})
            continue
        seen[key] = fid
        kept.append(fnd)

    print(json.dumps({
        "kept": kept, "killed": killed, "corrected": corrected,
        "stats": {"in": len(findings), "kept": len(kept),
                  "killed": len(killed), "corrected": len(corrected)},
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
