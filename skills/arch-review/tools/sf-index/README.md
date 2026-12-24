# Salesforce metadata index

A searchable extract of the **declarative** half of a Salesforce org (`.object`, `.flow`), which code-graph parsers do not read. It turns "sweep a thousand object files" into one search, and it is the first thing to reach for before hand-searching metadata during an arch review.

## Setup

You need a metadata snapshot: a Metadata API retrieve with `src/objects/*.object` and `src/flows/*.flow`, ideally committed to a git repo so the index can stamp which commit it came from.

```
python3 build_index.py /path/to/metadata-snapshot
SF_METADATA_REPO=/path/to/metadata-snapshot python3 build_index.py
```

Output lands beside this script (override with `SF_INDEX_OUT`) and is gitignored. It is regenerable, and it describes a real org, so it never gets committed. Re-run after every metadata pull.

The **Apex** half is the code graph's job (`graphify`), not this script's.

| File | One row per |
|---|---|
| `fields.tsv` | field on an object |
| `objects.tsv` | object |
| `flows.tsv` | flow |
| `recordtypes.tsv` | record type |
| `validationrules.tsv` | validation rule |
| `SOURCE.txt` | which snapshot this was cut from, and how stale it was |
| `WHAT-CHANGED.md` | org delta since the previous build |

All `.tsv` files are tab-separated with a header row. `.prev/` is a throwaway copy of the last run, kept only so the next one can diff.

## Read WHAT-CHANGED.md first

Every rebuild diffs against the previous one: objects, fields, flows, record types and validation rules added, removed, or altered. Changes that can **invalidate a prior review** are promoted to a section at the top:

- a flow's `status` flipping Active ↔ Draft, or its `processType` / `isScreenFlow` changing: a screen flow becoming backend-callable, or an Active flow you traced going dormant
- a field's `referenceTo` moving: `WorkOrder.AccountId: Account → Account|Lead` can revive a feature an earlier review called impossible
- a record type or validation rule being switched on or off

If that section is empty, nothing you previously concluded from this index has been undermined.

## The questions this exists to answer in one second

**"Can X reference a Lead at all?"** The schema-level refutation; answers "is this AC even buildable". Swap `Lead` for any object. If the object in the ticket is not in the list, in either direction, the feature needs a schema change.

```
awk -F'\t' '$4 ~ /(^|\|)Lead(\||$)/ {print $1}' fields.tsv | sort -u
```

**"Is this flow callable from a backend?"** `isScreenFlow` true means no.

```
awk -F'\t' '$4=="true" {print $1"\t"$2}' flows.tsv
awk -F'\t' '$1=="Some_Flow.flow"' flows.tsv
```

**"What is this flow actually called?"** Filenames lie: a file named like a test can be the live flow. Search by label.

```
grep -i "check availability" flows.tsv
```

**"What writes to this object?"** Every flow that creates, updates or deletes it, without opening any.

```
awk -F'\t' '$9 ~ /WorkOrder/ {print $1" CREATES"}' flows.tsv
awk -F'\t' '$10 ~ /WorkOrder/ {print $1" UPDATES"}' flows.tsv
awk -F'\t' '$11 ~ /WorkOrder/ {print $1" DELETES"}' flows.tsv
```

**"Does this object have record types?"** A design that assumes one is dead on arrival if the count is 0.

```
awk -F'\t' '$1=="WorkOrder"' objects.tsv
awk -F'\t' '$1=="WorkOrder"' recordtypes.tsv
```

**"What must I supply on insert?"** API inserts do not get UI defaults.

```
awk -F'\t' '$1=="Invoice__c" && $6=="true" {print $2"\t"$3}' fields.tsv
```

**"What will reject my write?"** Validation rules fire on API writes too.

```
awk -F'\t' '$1=="Lead" && $3=="true" {print $2": "$4}' validationrules.tsv
```

**"Which flows call this Apex class?"** The seam between declarative and code.

```
awk -F'\t' '$14 ~ /SchedulerService/ {print $1"\t"$14}' flows.tsv
```

## Column reference

`fields.tsv`: object, field, type, referenceTo, relationshipName, required, unique, externalId, formula, picklistValues, label. `referenceTo` is `|`-joined for polymorphic fields, so match with `(^|\|)Name(\||$)` rather than a bare substring.

`flows.tsv`: file, label, processType, isScreenFlow, status, apiVersion, screenCount, triggerObject, creates, updates, deletes, lookups, subflows, apexCalls. `isScreenFlow` is true when `processType` is `Flow` **or** the flow has any screens.

## Limits

Snapshot-only, and it inherits whatever your `package.xml` omitted (quick actions, page layouts, permission sets). It reads the Metadata API layout, not the decomposed source format (`objects/X/fields/*.field-meta.xml`). Managed packages expose no internals, so anything under a package namespace still needs an empirical probe.
