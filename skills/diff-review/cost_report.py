#!/usr/bin/env python3
"""diff-review cost reporter — deterministic, no LLM.

Sums token usage and $ cost across a Claude Code session transcript AND its
subagent transcripts, scoped to a review window via --since. This is the only
accurate per-review cost source: the model can't self-report its own tokens, and
the fan-out reviewers/verifiers are separate transcripts that dominate the spend.

Transcript layout it reads (Claude Code):
  ~/.claude/projects/<proj>/<sid>.jsonl                    orchestrator (main loop)
  ~/.claude/projects/<proj>/<sid>/subagents/agent-*.jsonl  reviewers / verifiers
Each `assistant` line carries .message.model and .message.usage
(input_tokens / cache_read_input_tokens / cache_creation_input_tokens{.ephemeral_5m,.ephemeral_1h}
/ output_tokens) plus a top-level .timestamp (ISO-8601 UTC).

Pricing: cache read = 0.10x input; cache write 5m = 1.25x, 1h = 2.0x; output = output rate.
Per-message pricing by model, so a mixed Opus/Sonnet fan-out is costed correctly.

Usage:
  cost_report.py --repo <repo-root> [--since <ISO8601>] [--session <sid|path>]
                 [--per-model] [--per-agent] [--json]
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

# $ per 1M tokens: (input, output). Source: claude-api skill, 2026-06-24.
RATES = {
    "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-opus-4-5": (5.0, 25.0),
    "claude-fable-5": (10.0, 50.0),
    "claude-sonnet-5": (3.0, 15.0),      # intro $2/$10 through 2026-08-31; standard used here
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-4-5": (1.0, 5.0),
}
DEFAULT_RATE = (5.0, 25.0)  # unknown model -> assume Opus-tier (flagged in output)
CACHE_READ_MULT, CACHE_W5M_MULT, CACHE_W1H_MULT = 0.10, 1.25, 2.0


def rate_for(model):
    if model:
        for k, v in RATES.items():
            if model.startswith(k):
                return v, False
    return DEFAULT_RATE, True


def blank():
    return dict(fresh_in=0, cache_read=0, cache_w5m=0, cache_w1h=0, out=0, cost=0.0)


def toks(d):
    return d["fresh_in"] + d["cache_read"] + d["cache_w5m"] + d["cache_w1h"] + d["out"]


def iter_usage(path, since):
    try:
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if obj.get("type") != "assistant":
                    continue
                if since and (obj.get("timestamp") or "") < since:
                    continue
                msg = obj.get("message") or {}
                u = msg.get("usage")
                if u:
                    yield msg.get("model"), u
    except FileNotFoundError:
        return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", help="repo root; used to locate the project transcript dir")
    ap.add_argument("--project-dir", help="override: absolute path to ~/.claude/projects/<proj>")
    ap.add_argument("--session", help="session id or path to its .jsonl (default: newest in project dir)")
    ap.add_argument("--since", help="ISO-8601 UTC; count only assistant turns at/after this")
    ap.add_argument("--per-model", action="store_true")
    ap.add_argument("--per-agent", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    projects = Path.home() / ".claude" / "projects"
    # The running session's own transcript wins over --repo. A session started
    # outside the reviewed repo (an orchestration root, a worktree) records under
    # its own cwd's project dir, so --repo either misses it ("project dir not
    # found") or silently picks the newest *other* session in the repo's dir.
    env_sid = os.environ.get("CLAUDE_CODE_SESSION_ID")
    if not a.session and not a.project_dir and env_sid:
        hits = sorted(projects.glob(f"*/{env_sid}.jsonl"))
        if hits:
            a.session = str(hits[0])
    sp = Path(a.session) if a.session else None
    if sp is not None and sp.suffix == ".jsonl" and sp.exists():
        pdir = sp.parent          # subagent transcripts live beside the session file
    elif a.project_dir:
        pdir = Path(a.project_dir)
    elif a.repo:
        pdir = projects / re.sub(r"[^A-Za-z0-9]", "-", os.path.abspath(a.repo))
    else:
        print("cost_report: need --repo or --project-dir", file=sys.stderr)
        return 2
    if not pdir.exists():
        print(f"cost_report: project dir not found: {pdir}", file=sys.stderr)
        return 2

    if a.session:
        if sp.suffix == ".jsonl" and sp.exists():
            main_jsonl, sid = sp, sp.stem
        else:
            sid = a.session
            main_jsonl = pdir / f"{sid}.jsonl"
    else:
        cands = sorted(pdir.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
        if not cands:
            print(f"cost_report: no session transcripts in {pdir}", file=sys.stderr)
            return 2
        main_jsonl, sid = cands[0], cands[0].stem

    files = []
    if main_jsonl.exists():
        files.append(("orchestrator", main_jsonl))
    for f in sorted((pdir / sid / "subagents").glob("agent-*.jsonl")):
        files.append((f.stem.replace("agent-", "agent:"), f))

    total, by_model, by_agent, unknown = blank(), {}, {}, set()
    for label, path in files:
        ag = by_agent.setdefault(label, blank())
        for model, u in iter_usage(path, a.since):
            (rin, rout), unk = rate_for(model)
            if unk and model:
                unknown.add(model)
            fresh = u.get("input_tokens") or 0
            cr = u.get("cache_read_input_tokens") or 0
            cw = u.get("cache_creation_input_tokens") or 0
            cc = u.get("cache_creation") or {}
            w5, w1 = cc.get("ephemeral_5m_input_tokens"), cc.get("ephemeral_1h_input_tokens")
            if w5 is None and w1 is None:
                w5, w1 = cw, 0            # no TTL split -> price all writes as 5m
            else:
                w5, w1 = (w5 or 0), (w1 or 0)
            out = u.get("output_tokens") or 0
            cost = (fresh * rin + cr * rin * CACHE_READ_MULT
                    + w5 * rin * CACHE_W5M_MULT + w1 * rin * CACHE_W1H_MULT
                    + out * rout) / 1e6
            for tgt in (total, ag, by_model.setdefault(model or "unknown", blank())):
                tgt["fresh_in"] += fresh
                tgt["cache_read"] += cr
                tgt["cache_w5m"] += w5
                tgt["cache_w1h"] += w1
                tgt["out"] += out
                tgt["cost"] += cost

    if a.json:
        out = {"session": sid, "since": a.since,
               "total": {**total, "total_tokens": toks(total)},
               "by_model": {k: {**v, "total_tokens": toks(v)} for k, v in by_model.items()},
               "unknown_models": sorted(unknown)}
        if a.per_agent:
            out["by_agent"] = {k: {**v, "total_tokens": toks(v)} for k, v in by_agent.items()}
        print(json.dumps(out, indent=2))
        return 0

    def line(name, d):
        return (f"  {name:<26} ${d['cost']:>8.2f}   up={d['fresh_in']:>10,}  "
                f"cacheR={d['cache_read']:>11,}  cacheW={d['cache_w5m'] + d['cache_w1h']:>10,}  "
                f"down={d['out']:>9,}")

    scope = f"since {a.since}" if a.since else "whole session"
    print(f"=== diff-review cost · session {sid[:8]} · {scope} · {len(files)} transcript(s) ===")
    print(line("TOTAL", total))
    print(f"  total tokens: {toks(total):,}")
    if a.per_model:
        print("  -- by model --")
        for m, d in sorted(by_model.items(), key=lambda kv: -kv[1]["cost"]):
            print(line(m, d))
    if a.per_agent:
        print("  -- by transcript --")
        for m, d in sorted(by_agent.items(), key=lambda kv: -kv[1]["cost"]):
            print(line(m, d))
    if unknown:
        print(f"  ! unknown model(s) priced at Opus rates: {', '.join(sorted(unknown))}")
    # machine-readable line for the skill (or any benchmark tally) to parse:
    print(f"CSV cost_usd={total['cost']:.2f} in_tok={total['fresh_in']} "
          f"cache_read_tok={total['cache_read']} cache_write_tok={total['cache_w5m'] + total['cache_w1h']} "
          f"out_tok={total['out']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
