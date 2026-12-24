#!/usr/bin/env python3
"""PostToolUse hook (Edit|Write|MultiEdit matcher): enforce the code-comment rule.

Registered in ~/.claude/settings.json. Rule source: root CLAUDE.md "Code comments" —
comments state what the code does NOW, in one line; never narrate history,
decisions, alternatives, or the conversation.

Checks comment lines the edit ADDED, in code files under ROOTS:
  1. narration phrases ("previously", "no longer", "as discussed", ...)
  2. a ticket key (PROJ-123) with no functional reason on the line; test files exempt
  3. multi-line comment blocks, counted in the file as it now stands (2+ consecutive
     full-line comments around an added one; /** doc */ blocks and shell/Python file
     headers pass)
On a hit it emits {"decision": "block", "reason": ...}. The edit has already landed;
the reason goes back to Claude to fix the comment in its next step. Never blocks on
its own errors (fails open).
"""
import json
import os
import re
import sys

# Only files under these roots are checked (your work checkouts); edit to taste.
ROOTS = tuple(os.path.expanduser(r) for r in ("~/code/",))
BLOCK_CHECK = True  # flag 2+ line comment blocks
HEADER_LINES = 3  # a run starting this early in a HASH file is a file header, not a block
SKIP_PARTS = ("/node_modules/", "/dist/", "/build/", "/.svelte-kit/", "/generated/", "/graphify-out/")
TEST_PARTS = (".test.", ".spec.", "/__tests__/")

SLASH = {".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".svelte", ".vue", ".swift",
         ".kt", ".java", ".go", ".rs", ".cls", ".trigger", ".apex", ".scss", ".css"}
HASH = {".py", ".sh", ".bash", ".zsh", ".rb", ".yaml", ".yml", ".toml"}
DASH = {".sql"}

# Always narration, reason or not.
HARD = re.compile(
    r"(\bpreviously\b(?!\s+(scheduled|assigned|booked|saved|selected)\b)|"
    r"\b(changed (from|to) use|no longer (used|needed|required|necessary|does|calls|uses|reads|writes)|"
    r"used to (be|call|use|read|write|return)|now uses|"
    r"was replaced|moved from|anymore|refactored|"
    r"per (the |our |your )?(discussion|conversation|request|feedback|review)|"
    r"as (discussed|requested|agreed|you asked)|we decided|decided to|you asked|"
    r"the user (asked|wanted|requested)|this is not\b))",
    re.I,
)
# Narration unless the comment also carries a functional reason.
SOFT = re.compile(r"\b(for now|for the time being|temporarily)\b", re.I)
TICKET = re.compile(r"\b[A-Z][A-Z0-9]+-\d+\b")
REASON = re.compile(r"\b(because|so that|so the|required by|otherwise|must|since)\b", re.I)

# Tool directives, not prose.
DIRECTIVE = re.compile(
    r"^(eslint-|@ts-|prettier-ignore|biome-ignore|istanbul|c8 |noqa|type:|pyright:|"
    r"mypy:|pylint:|fmt:|svelte-ignore|#region|#endregion|region\b|endregion\b|/ <reference|"
    r"MARK:|swiftlint:|NOSONAR|language=)",
    re.I,
)


def comment_of(line, ext):
    """Return (comment_text, is_full_line) for a line, or None if it has no comment."""
    s = line.strip()
    if ext in SLASH:
        for opener in ("{/*", "/**", "/*", "<!--", "*/"):
            if s.startswith(opener):
                body = s[len(opener):]
                body = re.sub(r"(\*/\}?|-->)\s*$", "", body).strip()
                return body, True
        if s.startswith("*") and not s.startswith("*/"):
            return s.lstrip("*").strip(), True
        if s.startswith("//"):
            return s.lstrip("/").strip(), True
        m = re.search(r"\s//\s?(.*)$", line)
        if m:
            return m.group(1).strip(), False
        return None
    if ext in HASH:
        if s.startswith("#!"):
            return None
        if s.startswith("#"):
            return s.lstrip("#").strip(), True
        m = re.search(r"\s#\s(.*)$", line)
        if m:
            return m.group(1).strip(), False
        return None
    if ext in DASH:
        if s.startswith("--"):
            return s.lstrip("-").strip(), True
        m = re.search(r"\s--\s(.*)$", line)
        if m:
            return m.group(1).strip(), False
    return None


def added_lines(tool, inp):
    """Lines the edit introduced (Edit/MultiEdit: not present in old_string)."""
    if tool == "Write":
        return (inp.get("content") or "").splitlines()
    pairs = inp.get("edits") if tool == "MultiEdit" else [inp]
    out = []
    for p in pairs or []:
        old = {l.strip() for l in (p.get("old_string") or "").splitlines()}
        out.extend(l for l in (p.get("new_string") or "").splitlines() if l.strip() not in old)
    return out


def file_lines(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return [l.rstrip("\n") for l in f]
    except OSError:
        return []


def line_no(lines, text):
    for i, l in enumerate(lines, 1):
        if l == text:
            return i
    return "?"


def block_lines(lines, ext):
    """Indices of lines that count toward a comment block: full-line comments that are
    not directives and not part of a /** doc */ block."""
    counted = set()
    in_doc = False
    for i, raw in enumerate(lines):
        s = raw.strip()
        if ext in SLASH and s.startswith("/**"):
            in_doc = "*/" not in s[3:]
            continue
        if in_doc:
            if "*/" in s:
                in_doc = False
            continue
        c = comment_of(raw, ext)
        if c is None or not c[0] or DIRECTIVE.match(c[0]):
            continue
        if c[1]:
            counted.add(i)
    return counted


def block_problems(lines, ext, added_full):
    """For each added full-line comment, the run of consecutive counted lines around it
    in the file as it now stands. One problem per run."""
    counted = block_lines(lines, ext)
    problems = []
    seen_starts = set()
    for raw in added_full:
        for i, l in enumerate(lines):
            if l != raw or i not in counted:
                continue
            start = i
            while start - 1 in counted:
                start -= 1
            end = i
            while end + 1 in counted:
                end += 1
            if start in seen_starts:
                break
            seen_starts.add(start)
            if ext in HASH and start < HEADER_LINES:
                break
            if end - start + 1 >= 2:
                first = comment_of(lines[start], ext)[0]
                problems.append(
                    f"line {start + 1}: {end - start + 1}-line comment block — "
                    f"keep it to one line stating what the code does: '{first[:70]}'"
                )
            break
    return problems


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = data.get("tool_name", "")
    inp = data.get("tool_input") or {}
    path = inp.get("file_path") or ""
    if not path.startswith(ROOTS) or any(p in path for p in SKIP_PARTS):
        sys.exit(0)
    ext = os.path.splitext(path)[1].lower()
    if ext not in SLASH | HASH | DASH:
        sys.exit(0)
    is_test = any(p in path for p in TEST_PARTS)

    lines = file_lines(path)
    problems = []
    added_full = []
    in_doc = False

    for raw in added_lines(tool, inp):
        s = raw.strip()
        if ext in SLASH and s.startswith("/**"):
            in_doc = "*/" not in s[3:]
        c = comment_of(raw, ext)
        if c is None or not c[0] or DIRECTIVE.match(c[0]):
            if in_doc and "*/" in s:
                in_doc = False
            continue
        text, full = c
        if HARD.search(text) or (SOFT.search(text) and not REASON.search(text)):
            problems.append(f"line {line_no(lines, raw)}: narrates history/decision — '{text[:90]}'")
        elif TICKET.search(text) and not is_test and not REASON.search(text):
            problems.append(
                f"line {line_no(lines, raw)}: names a ticket with no functional reason — '{text[:90]}' "
                f"(state the constraint the ticket imposes, or drop the key)"
            )
        if in_doc:
            if "*/" in s:
                in_doc = False
        elif full and not s.startswith("/**"):
            added_full.append(raw)

    if BLOCK_CHECK and added_full and lines:
        problems.extend(block_problems(lines, ext, added_full))

    if problems:
        print(json.dumps({
            "decision": "block",
            "reason": (
                f"Comment rule (root CLAUDE.md) in {path}:\n- " + "\n- ".join(problems[:8])
                + "\nRewrite each as one line stating what the code does now (or a non-obvious "
                "why/constraint), or delete it. No history, alternatives, or conversation. "
                "If a hit is a false positive, leave it and say so."
            ),
        }))
    sys.exit(0)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)
