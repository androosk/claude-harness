#!/usr/bin/env python3
"""Sync a local diff-review-family skill → its marketplace plugin, applying the packaging
transforms, and verify the result is machine-agnostic. Does NOT touch git — review
`git diff` in the repo, then commit + open a PR yourself (main is branch-protected).

Handles `diff-review` (default) and `diff-review-deep` (`--skill diff-review-deep`): the
two skills share helpers, agents, and hook, and differ only in SKILL.md.

Transforms applied to SKILL.md (local → plugin):
  - strip the personal "## Benchmarking vs Greptile" section + its --blind/--vs-greptile
    invocation lines, the house-rule-2 exception, and the Stage-0 skip clause;
  - rewrite helper-script paths (~/.claude or /Users/.../.claude) → ${CLAUDE_PLUGIN_ROOT};
  - de-machine agent / hook / settings references to "bundled …" language;
  - "personal counterpart" → "code counterpart";
  - swap the local explicit-invoke-only description for the plugin's auto-trigger one
    (diff-review-deep only — locally it must not compete with diff-review for triggers).
Agents, hook, and the helper .py's copy verbatim (already machine-agnostic).

SAFETY: after transforming, it greps the plugin SKILL for any surviving machine path
(/Users/… or ~/.claude/…) or benchmarking token. If ANY survive — usually because the
skill's wording drifted and a replacement below no longer matches — it prints them and
EXITS NONZERO without leaving a broken plugin. Fix the offending REPLACEMENT and re-run.

Usage:
  sync_to_plugin.py [--skill diff-review|diff-review-deep] [--repo DIR] [--version X.Y.Z] [--check]
    --skill     which local skill to sync (default: diff-review)
    --repo      marketplace checkout to write into (default: the main claude-skills-repo checkout)
    --version   also bump plugin.json + the marketplace entry to X.Y.Z
    --check     dry-run: transform in memory, report notes + verify, write nothing
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SRC_AGENTS = HOME / ".claude/agents"
SRC_HOOK = HOME / ".claude/hooks/readonly-autoapprove.py"
DEFAULT_REPO = Path(os.environ.get("SKILLS_MARKETPLACE_REPO", HOME / "src/claude-skills-repo"))
SKILLS = ("diff-review", "diff-review-deep")
HELPERS = ["blast_radius.py", "cost_report.py", "verify_findings.py", "readiness.py", "jira_ac.py",
           "incremental_delta.py"]


def verbatim_files(skill, plugin):
    """(src, dst) pairs copied unchanged — no per-file transform needed."""
    src_skill_dir = HOME / ".claude/skills" / skill
    pairs = [(src_skill_dir / h, plugin / "skills" / skill / h) for h in HELPERS]
    pairs += [
        (SRC_AGENTS / "diff-reviewer.md", plugin / "agents/diff-reviewer.md"),
        (SRC_AGENTS / "diff-verifier.md", plugin / "agents/diff-verifier.md"),
        (SRC_HOOK, plugin / "hooks/readonly-autoapprove.py"),
    ]
    return pairs


# Wording-specific de-machining (local text → plugin text). If the skill's wording
# changes, the VERIFY step below will flag the leftover machine path so you know to
# update the matching entry here.
REPLACEMENTS = [
    ("pinned to `effort: high` via `~/.claude/agents/diff-reviewer.md`",
     "pinned to `effort: high` (the plugin's bundled agent, locked to `tools: Read, Bash`)"),
    ("(pinned `effort: high` via `~/.claude/agents/diff-verifier.md`)",
     "(the plugin's bundled agent, pinned `effort: high`, locked to `tools: Read, Bash`)"),
    ("is allowlisted in `~/.claude/settings.json`, and subagents prefer Read/Grep/Glob (no approval) over shelling out",
     "is auto-cleared by the plugin's bundled `readonly-autoapprove` hook, and subagents prefer the Read tool over shelling out"),
    ("The worktree is created with `git worktree add --detach` (allowlisted, and exempted from the `worktree-guard` convention hook) and removed in Stage 4.",
     "The worktree is created with `git worktree add --detach` (a write — add `Bash(git worktree:*)` to your allow, per the README, to keep it prompt-free) and removed in Stage 4."),
    ("As a global backstop, a `PreToolUse` hook (`~/.claude/hooks/readonly-autoapprove.py`) auto-approves",
     "As the backstop, the plugin's bundled `readonly-autoapprove` `PreToolUse` hook auto-approves"),
    ("plus the `~/.claude/agents/diff-reviewer.md` and `diff-verifier.md` agent definitions",
     "plus the bundled `diff-reviewer` and `diff-verifier` agent definitions"),
    ("This is the personal counterpart to arch-review", "This is the code counterpart to arch-review"),
]

# Per-skill frontmatter description swap (local line → plugin line). The local deep skill is
# explicit-invoke only so it never competes with the local diff-review for auto-triggers; the
# plugin ships the real trigger description because a teammate installs one or the other.
PLUGIN_DESCRIPTIONS = {
    "diff-review-deep": (
        "description: Full-strength variant of the diff-review skill — same pipeline, but the Stage 3 adversarial gate inherits the session model instead of being pinned to Opus. Source of the diff-review-deep plugin. Invoke ONLY when explicitly asked for \"diff-review-deep\" / \"deep\" / a full-strength review — this must not auto-trigger; for a normal \"review this PR\" / \"review my diff\" request, use diff-review instead.",
        "description: Full-strength variant of diff-review — the same code-diff review pipeline (graphify blast-radius context pack, independent reviewer fan-out, adversarial verification of every finding, Jira acceptance-criteria check, deterministic N/5 readiness score, de-dupe against feedback already on the PR), but the Stage 3 adversarial gate inherits your session model instead of being pinned to Opus, so nothing on the quality path is capped below the model you run. Use whenever the user asks to \"review this PR\", \"review my diff/branch/changes\", \"code review\", asks for a \"deep review\", or pastes a PR number/URL and wants the code evaluated. Run it from an Opus-or-better session; on a Sonnet session prefer diff-review. The code counterpart to arch-review (which reviews Jira tickets).",
    ),
}


def transform_skill(text, skill):
    notes = []
    cmd = re.escape("/" + skill)

    def sub(pattern, repl, label, flags=0):
        nonlocal text
        new = re.sub(pattern, repl, text, flags=flags)
        if new != text:
            text = new
            notes.append(label)

    # strip the whole "## Benchmarking vs Greptile" section (up to the next "## ")
    sub(r"\n## Benchmarking vs Greptile.*?(?=\n## )", "\n", "stripped Benchmarking section", re.DOTALL)
    # strip the --blind / --vs-greptile invocation lines
    sub(rf"^{cmd} .*--blind.*\n", "", "stripped --blind invocation line", re.M)
    sub(rf"^{cmd} .*--vs-greptile.*\n", "", "stripped --vs-greptile invocation line", re.M)
    # house-rule-2 --blind exception parenthetical
    sub(r" \(Exception: \*\*`--blind`\*\*.*?Benchmarking vs Greptile\*\.\)", "",
        "stripped house-rule-2 --blind exception", re.DOTALL)
    # Stage-0 skip clause
    sub(r"(\*\*Ingest existing PR feedback \(house rule #2\)\.\*\*) \*\*Skip this entire step.*?Otherwise, whenever there is an associated PR",
        r"\1 Whenever there is an associated PR", "stripped Stage-0 --blind skip clause", re.DOTALL)
    # helper-script paths → ${CLAUDE_PLUGIN_ROOT}
    sub(rf"(?:~|/Users/[^/]+)/\.claude/skills/{re.escape(skill)}/([A-Za-z_]+\.py)",
        rf"${{CLAUDE_PLUGIN_ROOT}}/skills/{skill}/\1", "rewrote helper paths → ${CLAUDE_PLUGIN_ROOT}")
    # wording-specific de-machining
    for old, new in REPLACEMENTS:
        if old in text:
            text = text.replace(old, new)
            notes.append(f"de-machined: {old[:48]}…")
    # per-skill description swap
    if skill in PLUGIN_DESCRIPTIONS:
        old, new = PLUGIN_DESCRIPTIONS[skill]
        if old in text:
            text = text.replace(old, new)
            notes.append("swapped local description → plugin trigger description")
        else:
            notes.append("!! local description line not found — plugin keeps the explicit-invoke-only description")
    return text, notes


def verify(skill_text):
    """Return a list of offending lines (machine paths / benchmarking) — empty == clean."""
    bad = []
    # `~/.claude/projects/**` is Claude Code's universal internal-storage path (same on every
    # install) — the skill's "never read it" hygiene rule ships verbatim, so exempt it. Every
    # other ~/.claude/<dir> (skills, agents, hooks, settings) is this machine's layout and
    # must not survive the transform.
    for i, line in enumerate(skill_text.splitlines(), 1):
        if re.search(r"/Users/[^/]+/\.claude(?!/projects)|~/\.claude(?!/projects)|--blind|vs-greptile|Benchmarking", line):
            bad.append(f"  SKILL.md:{i}: {line.strip()[:120]}")
    return bad


def bump_versions(ver, check, repo, plugin, skill):
    pj = plugin / ".claude-plugin/plugin.json"
    mj = repo / ".claude-plugin/marketplace.json"
    t1 = re.sub(r'("version":\s*")[^"]+(")', rf'\g<1>{ver}\g<2>', pj.read_text(), count=1)
    t2 = re.sub(rf'("name":\s*"{re.escape(skill)}",.*?"version":\s*")[^"]+(")', rf'\g<1>{ver}\g<2>',
                mj.read_text(), count=1, flags=re.DOTALL)
    if not check:
        pj.write_text(t1); mj.write_text(t2)
    print(f"  bumped plugin.json + marketplace {skill} entry → {ver}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skill", default="diff-review", choices=SKILLS, help="which local skill to sync")
    ap.add_argument("--repo", default=str(DEFAULT_REPO), help="marketplace checkout to write into")
    ap.add_argument("--version", help="bump plugin.json + marketplace entry to X.Y.Z")
    ap.add_argument("--check", action="store_true", help="dry-run: write nothing")
    a = ap.parse_args()

    skill = a.skill
    repo = Path(a.repo).expanduser().resolve()
    plugin = repo / "plugins" / skill
    src_skill_dir = HOME / ".claude/skills" / skill
    verbatim = verbatim_files(skill, plugin)

    if not plugin.exists():
        print(f"error: plugin dir not found: {plugin}", file=sys.stderr)
        return 2

    src_skill = (src_skill_dir / "SKILL.md").read_text(encoding="utf-8")
    new_skill, notes = transform_skill(src_skill, skill)
    bad = verify(new_skill)

    print(f"=== sync {skill} → plugin {'(CHECK — no writes)' if a.check else ''} ===")
    print(f"repo: {repo}")
    print("transforms:")
    for n in notes:
        print(f"  ✓ {n}")

    if bad:
        print("\n✗ VERIFY FAILED — machine paths / benchmarking survived the transform:")
        print("\n".join(bad))
        print("\nThe skill's wording likely drifted. Update the matching REPLACEMENT in "
              "sync_to_plugin.py and re-run. (Nothing was left half-written.)")
        return 1

    if a.check:
        print("\n✓ VERIFY OK — transform is clean. (dry-run; nothing written)")
        print(f"  would copy {len(verbatim)} files verbatim (agents, hook, {len(HELPERS)} helpers)")
        return 0

    # write SKILL + copy verbatim files
    (plugin / "skills" / skill / "SKILL.md").parent.mkdir(parents=True, exist_ok=True)
    (plugin / "skills" / skill / "SKILL.md").write_text(new_skill, encoding="utf-8")
    for src, dst in verbatim:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
    # never ship bytecode
    for pc in plugin.rglob("__pycache__"):
        shutil.rmtree(pc, ignore_errors=True)
    print(f"\n✓ wrote SKILL.md + copied {len(verbatim)} files")

    if a.version:
        bump_versions(a.version, a.check, repo, plugin, skill)

    # validate
    r = subprocess.run(["claude", "plugin", "validate", "."], cwd=repo,
                       capture_output=True, text=True)
    print("\n" + (r.stdout or r.stderr).strip())
    if r.returncode != 0:
        return 1

    print("\nNext: `cd", str(repo) + "` → `git diff` to review → branch, commit, open a PR.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
