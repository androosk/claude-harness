#!/usr/bin/env python3
"""Extract a searchable index from a Salesforce metadata snapshot.

Covers the declarative half (.object / .flow) that code-graph parsers skip. Apex is the
code graph's job.

Re-run after every metadata refresh:

    python3 build_index.py <path-to-metadata-snapshot>

The snapshot is a Metadata API retrieve with src/objects/ and src/flows/. Pass its path as
the argument or set $SF_METADATA_REPO.

Output goes next to this script unless $SF_INDEX_OUT says otherwise.
"""

import csv
import datetime
import os
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))


def looks_like_snapshot(path):
    return os.path.isdir(os.path.join(path, "src", "objects"))


def resolve_repo():
    for label, path in (("argument", sys.argv[1] if len(sys.argv) > 1 else None),
                        ("SF_METADATA_REPO", os.environ.get("SF_METADATA_REPO"))):
        if path:
            if looks_like_snapshot(path):
                return os.path.abspath(path)
            sys.exit(f"{label} points at {path!r}, which has no src/objects/ — refusing to guess.")
    sys.exit(
        "No metadata snapshot given.\n"
        "Pass it explicitly:  python3 build_index.py /path/to/metadata-snapshot\n"
        "or set SF_METADATA_REPO."
    )


REPO = resolve_repo()
SRC = os.path.join(REPO, "src")
OUT = os.environ.get("SF_INDEX_OUT", HERE)
PREV = os.path.join(OUT, ".prev")
os.makedirs(OUT, exist_ok=True)
NS = "{http://soap.sforce.com/2006/04/metadata}"

TABLES = ["objects.tsv", "fields.tsv", "flows.tsv", "recordtypes.tsv", "validationrules.tsv"]

# Identity of a row, per table.
KEYS = {
    "objects.tsv": ("object",),
    "fields.tsv": ("object", "field"),
    "flows.tsv": ("file",),
    "recordtypes.tsv": ("object", "recordType"),
    "validationrules.tsv": ("object", "rule"),
}

# Columns whose change is worth reporting. Everything else is noise.
WATCH = {
    "objects.tsv": ["recordTypeCount", "sharingModel"],
    "fields.tsv": ["type", "referenceTo", "required", "picklistValues"],
    "flows.tsv": ["processType", "isScreenFlow", "status", "screenCount", "creates", "updates", "deletes", "apexCalls"],
    "recordtypes.tsv": ["active"],
    "validationrules.tsv": ["active"],
}

# Changes that invalidate a prior review outright rather than merely informing it.
CRITICAL = {("flows.tsv", "status"), ("flows.tsv", "processType"), ("flows.tsv", "isScreenFlow"), ("fields.tsv", "referenceTo"), ("recordtypes.tsv", "active"), ("validationrules.tsv", "active")}

MAX_LISTED = 40


def text(el, name, default=""):
    child = el.find(NS + name)
    return child.text.strip() if child is not None and child.text else default


def all_text(el, name):
    return [c.text.strip() for c in el.findall(NS + name) if c.text]


def parse_objects(objects_dir):
    fields, recordtypes, objects, validations = [], [], [], []
    for fname in sorted(os.listdir(objects_dir)):
        if not fname.endswith(".object"):
            continue
        obj = fname[: -len(".object")]
        try:
            root = ET.parse(os.path.join(objects_dir, fname)).getroot()
        except ET.ParseError as exc:
            print(f"  ! unparseable {fname}: {exc}", file=sys.stderr)
            continue

        field_els = root.findall(NS + "fields")
        rt_els = root.findall(NS + "recordTypes")

        for f in field_els:
            refs = all_text(f, "referenceTo")
            picklist = f.find(NS + "valueSet")
            n_values = 0
            if picklist is not None:
                n_values = sum(1 for _ in picklist.iter(NS + "value"))
            fields.append(
                {
                    "object": obj,
                    "field": text(f, "fullName"),
                    "type": text(f, "type"),
                    "referenceTo": "|".join(refs),
                    "relationshipName": text(f, "relationshipName"),
                    "required": text(f, "required", "false"),
                    "unique": text(f, "unique", "false"),
                    "externalId": text(f, "externalId", "false"),
                    "formula": "true" if f.find(NS + "formula") is not None else "false",
                    "picklistValues": n_values or "",
                    "label": text(f, "label"),
                }
            )

        for rt in rt_els:
            recordtypes.append(
                {
                    "object": obj,
                    "recordType": text(rt, "fullName"),
                    "label": text(rt, "label"),
                    "active": text(rt, "active", "false"),
                }
            )

        for vr in root.findall(NS + "validationRules"):
            validations.append(
                {
                    "object": obj,
                    "rule": text(vr, "fullName"),
                    "active": text(vr, "active", "false"),
                    "errorMessage": text(vr, "errorMessage").replace("\n", " ")[:200],
                }
            )

        objects.append(
            {
                "object": obj,
                "custom": "true" if obj.endswith(("__c", "__mdt", "__e")) else "false",
                "kind": "mdt" if obj.endswith("__mdt") else ("platform_event" if obj.endswith("__e") else ("custom" if obj.endswith("__c") else "standard")),
                "fieldCount": len(field_els),
                "recordTypeCount": len(rt_els),
                "sharingModel": text(root, "sharingModel"),
            }
        )
    return fields, recordtypes, objects, validations


def parse_flows(flows_dir):
    flows = []
    for fname in sorted(os.listdir(flows_dir)):
        if not fname.endswith(".flow"):
            continue
        try:
            root = ET.parse(os.path.join(flows_dir, fname)).getroot()
        except ET.ParseError as exc:
            print(f"  ! unparseable {fname}: {exc}", file=sys.stderr)
            continue

        process_type = text(root, "processType")
        screens = root.findall(NS + "screens")
        starts = root.find(NS + "start")
        trigger_obj = text(starts, "object") if starts is not None else ""

        creates = [text(e, "object") for e in root.findall(NS + "recordCreates")]
        updates = [text(e, "object") for e in root.findall(NS + "recordUpdates")]
        deletes = [text(e, "object") for e in root.findall(NS + "recordDeletes")]
        lookups = [text(e, "object") for e in root.findall(NS + "recordLookups")]
        subflows = [text(e, "flowName") for e in root.findall(NS + "subflows")]
        apex = [text(e, "actionName") for e in root.findall(NS + "actionCalls") if text(e, "actionType") == "apex"]
        apex += [text(e, "apexClass") for e in root.findall(NS + "apexPluginCalls")]

        flows.append(
            {
                "file": fname,
                "label": text(root, "label"),
                "processType": process_type,
                "isScreenFlow": "true" if (process_type == "Flow" or screens) else "false",
                "status": text(root, "status"),
                "apiVersion": text(root, "apiVersion"),
                "screenCount": len(screens),
                "triggerObject": trigger_obj,
                "creates": "|".join(sorted(set(c for c in creates if c))),
                "updates": "|".join(sorted(set(u for u in updates if u))),
                "deletes": "|".join(sorted(set(d for d in deletes if d))),
                "lookups": "|".join(sorted(set(l for l in lookups if l))),
                "subflows": "|".join(sorted(set(s for s in subflows if s))),
                "apexCalls": "|".join(sorted(set(a for a in apex if a))),
            }
        )
    return flows


def write(name, rows, cols):
    path = os.path.join(OUT, name)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, delimiter="\t", extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"  {len(rows):>6}  {name}")
    return path


def archive_previous():
    """Stash the last run so this one can diff against it. Returns True if there is a baseline."""
    existing = [t for t in TABLES if os.path.exists(os.path.join(OUT, t))]
    if not existing:
        return False
    shutil.rmtree(PREV, ignore_errors=True)
    os.makedirs(PREV, exist_ok=True)
    for name in existing + ["SOURCE.txt"]:
        src = os.path.join(OUT, name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(PREV, name))
    return True


def prev_snapshot_line():
    path = os.path.join(PREV, "SOURCE.txt")
    if not os.path.exists(path):
        return "unknown"
    commit = date = "?"
    with open(path) as fh:
        for line in fh:
            if line.startswith("source commit:"):
                commit = line.split(":", 1)[1].strip()
            elif line.startswith("snapshot date:"):
                date = line.split(":", 1)[1].strip().split(" ")[0]
    return f"{commit} ({date})"


def load_tsv(path, key_cols):
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as fh:
        return {tuple(r[c] for c in key_cols): r for r in csv.DictReader(fh, delimiter="\t")}


def diff_table(name):
    key_cols = KEYS[name]
    before = load_tsv(os.path.join(PREV, name), key_cols)
    after = load_tsv(os.path.join(OUT, name), key_cols)

    added = sorted(set(after) - set(before))
    removed = sorted(set(before) - set(after))
    changed = []
    for key in sorted(set(before) & set(after)):
        for col in WATCH[name]:
            old, new = before[key].get(col, ""), after[key].get(col, "")
            if old != new:
                changed.append((key, col, old, new))
    return added, removed, changed


def render_section(title, keys, limit=MAX_LISTED):
    if not keys:
        return []
    out = [f"**{title}** ({len(keys)})", ""]
    for key in keys[:limit]:
        out.append(f"- `{' / '.join(key)}`")
    if len(keys) > limit:
        out.append(f"- …and {len(keys) - limit} more")
    out.append("")
    return out


def write_change_report(prev_line, now_line):
    lines = [
        "# What changed since the last index build",
        "",
        f"`{prev_line}` → `{now_line}`",
        "",
        "Generated by `build_index.py`. Regenerated on every run — copy anything you need to keep.",
        "",
    ]

    critical, normal, any_change = [], [], False

    for name in TABLES:
        added, removed, changed = diff_table(name)
        if not (added or removed or changed):
            continue
        any_change = True
        body = [f"## {name}", ""]
        body += render_section("Added", added)
        body += render_section("Removed", removed)

        if changed:
            body += [f"**Changed** ({len(changed)})", ""]
            for key, col, old, new in changed[:MAX_LISTED]:
                flag = " ⚠️" if (name, col) in CRITICAL else ""
                body.append(f"- `{' / '.join(key)}` · **{col}**: `{old or '∅'}` → `{new or '∅'}`{flag}")
            if len(changed) > MAX_LISTED:
                body.append(f"- …and {len(changed) - MAX_LISTED} more")
            body.append("")

        for key, col, old, new in changed:
            if (name, col) in CRITICAL:
                critical.append(f"- `{' / '.join(key)}` · **{col}**: `{old or '∅'}` → `{new or '∅'}`")

        normal += body

    if not any_change:
        lines.append("No differences. The snapshot moved but nothing this index tracks changed.")
    else:
        if critical:
            lines += [
                "## ⚠️ Review-invalidating changes",
                "",
                "A flow's status or type flipped, a lookup target moved, or a record type / validation",
                "rule was switched on or off. Any prior review that leaned on these is now suspect.",
                "",
            ] + critical[:MAX_LISTED]
            if len(critical) > MAX_LISTED:
                lines.append(f"- …and {len(critical) - MAX_LISTED} more")
            lines.append("")
        lines += normal

    path = os.path.join(OUT, "WHAT-CHANGED.md")
    with open(path, "w") as fh:
        fh.write("\n".join(lines) + "\n")

    if critical:
        print(f"\n  ⚠️  {len(critical)} review-invalidating change(s) — see WHAT-CHANGED.md")
    elif any_change:
        print("\n  Changes recorded in WHAT-CHANGED.md")
    else:
        print("\n  No tracked changes since last build")


def stamp_source():
    """Record which snapshot this index was cut from; it is only ever as fresh as that snapshot."""
    try:
        head = subprocess.run(
            ["git", "-C", REPO, "log", "-1", "--format=%h|%ad", "--date=short"],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        commit, snapshot_date = head.split("|")
    except Exception as exc:
        commit, snapshot_date = "unknown", f"unknown ({exc})"

    built = datetime.date.today().isoformat()
    age = ""
    try:
        age = f" ({(datetime.date.today() - datetime.date.fromisoformat(snapshot_date)).days} days old at build time)"
    except ValueError:
        pass

    path = os.path.join(OUT, "SOURCE.txt")
    with open(path, "w") as fh:
        fh.write(
            f"source repo:    {REPO}\n"
            f"source commit:  {commit}\n"
            f"snapshot date:  {snapshot_date}{age}\n"
            f"index built:    {built}\n\n"
            "This index is exact about the SNAPSHOT, not about production. If the snapshot date\n"
            "above is old, anything deployed to production since then is invisible here -- confirm\n"
            "against a live org before calling something absent.\n"
        )
    print(f"\nSnapshot {commit} dated {snapshot_date}{age}")
    return f"{commit} ({snapshot_date})"


def main():
    has_baseline = archive_previous()
    prev_line = prev_snapshot_line() if has_baseline else None
    now_line = stamp_source()
    print("Parsing objects...")
    fields, recordtypes, objects, validations = parse_objects(os.path.join(SRC, "objects"))
    print("Parsing flows...")
    flows = parse_flows(os.path.join(SRC, "flows"))

    print("\nWrote:")
    write("fields.tsv", fields, ["object", "field", "type", "referenceTo", "relationshipName", "required", "unique", "externalId", "formula", "picklistValues", "label"])
    write("recordtypes.tsv", recordtypes, ["object", "recordType", "label", "active"])
    write("objects.tsv", objects, ["object", "custom", "kind", "fieldCount", "recordTypeCount", "sharingModel"])
    write("validationrules.tsv", validations, ["object", "rule", "active", "errorMessage"])
    write("flows.tsv", flows, ["file", "label", "processType", "isScreenFlow", "status", "apiVersion", "screenCount", "triggerObject", "creates", "updates", "deletes", "lookups", "subflows", "apexCalls"])

    if has_baseline:
        write_change_report(prev_line, now_line)
    else:
        print("\n  First build — no baseline to diff. The next run will report changes.")


if __name__ == "__main__":
    main()
