#!/usr/bin/env python3
"""diff-review blast-radius helper.

Reads a repo's graphify-out/graph.json and reports, for the changed files/symbols:
  - which community each changed node lives in (and how many communities the change spans)
  - hub centrality (top-1% degree == god-node proxy), since graphify stores no god flag on nodes
  - DIRECTED callers/callees, read from each edge's source->target + relation,
    because graphify graphs are built undirected by default (directed:false) and the
    `graphify query` CLI therefore can't distinguish "calls" from "called-by" on its own
  - edge provenance (EXTRACTED vs INFERRED) and source_location for grounded, quotable cites
  - graph staleness via built_at_commit (the caller compares it to the review base)

Deterministic, no LLM. Output is a compact text report passed verbatim to reviewer agents.
Usage:
  blast_radius.py --repo <root> --files a.ts b.ts [--symbols foo bar] [--top 40] [--per 8]
"""
import argparse
import bisect
import json
from pathlib import Path

STRUCTURAL = {"contains", "defines", "declares"}  # file<->symbol nesting; not blast-radius


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", required=True)
    ap.add_argument("--files", nargs="*", default=[])
    ap.add_argument("--symbols", nargs="*", default=[])
    ap.add_argument("--top", type=int, default=40, help="max changed nodes to detail")
    ap.add_argument("--per", type=int, default=8, help="max edges shown per node per direction")
    a = ap.parse_args()

    gp = Path(a.repo) / "graphify-out" / "graph.json"
    if not gp.exists():
        print(f"NO_GRAPH at {gp} — caller should fall back to ripgrep.")
        return 0
    g = json.loads(gp.read_text(encoding="utf-8"))

    nodes = g.get("nodes", [])
    links = g.get("links") or g.get("edges") or []
    by_id = {n["id"]: n for n in nodes if "id" in n}
    label = lambda i: (by_id.get(i, {}).get("label") or i)

    incoming, outgoing, deg = {}, {}, {}
    for e in links:
        s, t = e.get("source"), e.get("target")
        if s is None or t is None:
            continue
        rec = (e.get("relation", "?"), e.get("confidence", "?"), e.get("source_location", ""))
        outgoing.setdefault(s, []).append((t, *rec))
        incoming.setdefault(t, []).append((s, *rec))
        deg[s] = deg.get(s, 0) + 1
        deg[t] = deg.get(t, 0) + 1

    degs = sorted(deg.values())
    hub_cut = degs[int(len(degs) * 0.99)] if degs else 10 ** 9
    pct = lambda d: int(100 * bisect.bisect_right(degs, d) / len(degs)) if degs else 0

    files = [f.replace("\\", "/").strip() for f in a.files if f.strip()]
    syms = {s.lower() for s in a.symbols}

    def node_matches(n):
        nsf = (n.get("source_file") or "").replace("\\", "/")
        if files and nsf:
            for f in files:
                if nsf == f or nsf.endswith(f) or f.endswith(nsf):
                    return True
        if syms:
            if (n.get("label") or "").lower() in syms or (n.get("norm_label") or "").lower() in syms:
                return True
        return False

    matched = [n for n in nodes if node_matches(n)]
    matched.sort(key=lambda n: deg.get(n["id"], 0), reverse=True)

    # changed files that produced no node => new file or stale graph
    matched_files = {(n.get("source_file") or "").replace("\\", "/") for n in matched}
    missing = [f for f in files if not any(mf == f or mf.endswith(f) or f.endswith(mf) for mf in matched_files if mf)]

    print(f"GRAPH {gp}")
    print(f"  {len(nodes)} nodes / {len(links)} edges / {len({n.get('community') for n in nodes})} communities"
          f" · directed={g.get('directed')} (direction read from edge source->target)")
    print(f"  built_at_commit={g.get('built_at_commit')}  <-- caller: compare to review base for staleness")

    if missing:
        print("\nNOT IN GRAPH (net-new files or stale graph — graph cannot show their dependents):")
        for f in missing:
            print(f"  - {f}")

    comms = sorted({n.get("community") for n in matched if n.get("community") is not None})
    print(f"\nCOMMUNITIES TOUCHED: {len(comms)} -> {comms[:25]}"
          + ("  [broad architectural spread]" if len(comms) > 6 else ""))

    hubs = [n for n in matched if deg.get(n["id"], 0) >= hub_cut]
    if hubs:
        print("\nHUB / GOD-NODE CHANGES (top-1% centrality — high blast radius):")
        for n in hubs:
            print(f"  - {n.get('label')} (deg={deg.get(n['id'],0)}, p{pct(deg.get(n['id'],0))})")

    print(f"\nCHANGED NODES (top {a.top} by degree):")
    if not matched:
        print("  (none matched — all changed files are net-new to the graph; see NOT IN GRAPH above)")
    for n in matched[: a.top]:
        nid, d = n["id"], deg.get(n["id"], 0)
        flag = "  *HUB*" if d >= hub_cut else ""
        print(f"\n  {n.get('label')}  [community {n.get('community')}]  deg={d} p{pct(d)}{flag}"
              f"  ({n.get('source_file')}:{n.get('source_location','')})")
        sem_in = [x for x in incoming.get(nid, []) if x[1] not in STRUCTURAL]
        sem_out = [x for x in outgoing.get(nid, []) if x[1] not in STRUCTURAL]
        print(f"    called/used BY ({len(sem_in)} dependents — these break if the contract changes):")
        for t, rel, conf, loc in sem_in[: a.per]:
            print(f"      <- {label(t)}  [{rel}/{conf}{('@'+loc) if loc else ''}]")
        if len(sem_in) > a.per:
            print(f"      ... +{len(sem_in)-a.per} more")
        print(f"    depends ON ({len(sem_out)}):")
        for t, rel, conf, loc in sem_out[: a.per]:
            print(f"      -> {label(t)}  [{rel}/{conf}{('@'+loc) if loc else ''}]")
        if len(sem_out) > a.per:
            print(f"      ... +{len(sem_out)-a.per} more")

    print("\nNOTE: [conf] is EXTRACTED (AST, reliable) or INFERRED (LLM-guessed, weaker). "
          "Weight INFERRED edges accordingly and quote source_location when citing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
