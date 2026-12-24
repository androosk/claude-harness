# Feedback patterns behind the Stage 4 rules

Evidence file for `SKILL.md`. Each Stage 4 rule cites one incident in the body; the counts and the rest of the incidents are here, with identifying details removed. Source: a sweep of three months (August to October 2026) of PR review feedback on one developer's dev-flow output across six repos.

The method is reusable and is the harness's flywheel: mine what the later gates caught, group it into shapes, and turn each shape into one checkable rule at the stage that could have caught it first.

## What was counted

| Source | Volume |
| --- | --- |
| Feature PRs | 89 (one monorepo 49, an integration service 21, four smaller repos 19) |
| Bot inline comments on those PRs (two review bots) | 130 |
| Human inline comments | 1 |
| Local headless diff-review reports spawned by Stage 5 | 95 runs, 70 tickets |
| Retro comments on tickets (dev-flow ended with one during this window) | 50 retros, 251 Done-when verdicts |

Human reviewers approve without inline comments, so the bots are the whole post-PR signal. An unanswered bot P1 is counted as fixed without comment; two revert PRs are excluded.

First local review of each ticket, before any fix round: 5/5 on 25 tickets, 4/5 on 24, 3/5 on 12, 2/5 on 8, 1/5 on 1. First-run findings: 5 blocking, 73 should-fix, about 220 nits.

Bot comments per thousand lines changed, by month: August 2.4, September 4.3, October 1.4. Of 98 bot findings on tickets that had a local review, 73 landed in a file the local review had already flagged: the gap is depth in the main files, not missed files.

Retro verdicts: clear 139, ambiguous 72, wrong-premise 26, untestable 9, superseded 5. Unnamed work appears on 45 of 49 tickets, and ten retros say the PR review bug was inside that unnamed work. That is why Stage 4 gives unnamed work a checklist number and a test before code.

## How to run the sweep

1. List the developer's PRs for the window: `gh search prs --author <login> --owner <org> --created ">=<date>"`.
2. Per PR, pull the three comment surfaces: `pulls/<n>/comments`, `issues/<n>/comments`, `pulls/<n>/reviews`.
3. The headless review report Stage 5 spawned is the last assistant turn of the transcript under the worktree's project directory in `~/.claude/projects/`.
4. Tag every finding with a shape (the list below), count, and rank.
5. For each shape with more than a handful of hits, write one rule at the earliest stage that could have caught it, with one incident as its citation. Hold the reviewer checklist fixed for a cycle so the before/after is comparable.

## Shapes that escape to the PR, ranked by count

**Server trusts a request field that decides pay, scope or visibility (13).** Three P1s and four review rounds moving a client-supplied seller server-side; an audit row keyed on a client-supplied record id; a direct PATCH assigning a contact the picker excludes; a detail view visible to any viewer and a list with no org filter; notifications exposing a record to readers the thread blocks; a cache crossing viewer sessions; schedule rows crossing the org boundary. Locally: one id attaches files to any record; a sort parameter accepts any field name. Rule: Who decides the value.

**Boundaries (11).** A dashboard date in local time beside UTC-windowed numbers; overnight blocks measured from different midnights; a reassignment converted with the old user's timezone; day-boundary pairing; a replaced record with no owner falling through to a default attribution; credit cleared mid-job because a stage flag and a status disagree; a $0 drop typed as a promotion instead of a saving; exactly the threshold value; two texts in the same second; non-unique `createdAt` ordering. Rule: Boundary rows.

**Two writers, or a write that commits halfway (10).** Overlapping add and removal of the same association; a credit query between two related saves; audit identity across writes a minute apart; duplicate alerts on concurrent failures; concurrent moves; cancellation between read and write; a status committing before its cascade. Two retros list "failure and ordering behavior no item named" as unnamed work. Rule: Two writers.

**A result lands after its context changed (9).** In a call-center UI, a skip, save, lookup or script pick resolving after the dialer switched customers (five PRs). In the integration service, a cached appointment crediting the wrong technician and a cached price used after it changed. Reverse form: a guard validating the current record while the write uses the incoming one. Rule: State that outlives its context.

**A second path or caller does the same thing (8).** A shared planner's second caller in the workers package; a filter in one read but not its sibling; a check wired into one path but not the alert path; a single path checked and the bulk path not; one roster checked and two others not; a gate in two places. Rule: Entry paths at Stage 2.

**A cap, window or fallback silently drops data (7).** One PR carried four: null-location rows skipped though they inherit coordinates, a six-hour query window shorter than some events, a five-candidate cap, an envelope check on the parent range when the day rows are the schedule. Locally: a rule query reading the first 2000 rows; a report keeping the oldest 200 changes under a window chosen without sizing the volume. Rule: A failure is not an empty result, and a cap says what it dropped.

**A failure renders as the empty or clean result (6).** `.catch(() => false)` hiding a billing lookup; a failed sign-out navigating anyway; a retired-offer lookup showing "None"; a transient photo failure cached as "no photo"; health staying 200 after session loss. Locally: a script exiting 0 after a delete throws; an API failure returning `[]`; a failed report run looking like a clean day. Same rule.

**Paired-repo contract changes (5).** A preview wrong when the live client omits a new field; every downgrade typed Unknown if the service deploys first; a wire change across a web/api gap; migration version ordering. Rule: Wire contract.

## What the local review catches every time

**Tests that cannot fail (about 35 findings on 20 tickets).** A proof test that passes with the `await` it proves removed; a test that passes with or without the change because both candidates share an id; fixtures where two records carry the same type; a fake that returns the same rows for any query; two rules with the same minimum; role tests that never call the role code; a count assertion that is a floor; tests that grep component source instead of rendering; a process-global mock replacing a client for every sibling test; a new route with no HTTP test. Rule: Red before green, kill check, fixtures.

**Comments that are wrong or narrate (about 30 findings on 20 tickets).** A comment describing a check the function does not make; a rationale false for one mode (four on one ticket); a comment naming a function that does not exist; stale comments after a deletion; a cause stated as fact that was never confirmed; a comment naming the ticket and the decision; the "not X" form. Three reached the PR as bot nits. Rule: gate line 9, plus the `comment-narration-check` hook.

## Measuring the rules

Hold the reviewer checklist for one cycle so first-run readiness stays comparable. Primary metric: PR bot comments per thousand lines changed (baseline 1.4 in the last month of the window; only comparable while the same bots run, and note the repo mix beside the number). Secondary: share of tickets whose first local review is 3/5 or worse (baseline 30 percent). Per-kloc is dominated by big PRs, so report the share of PRs with any P1 or blocking beside it and treat one month as noisy.

## Addendum: the same metrics on an agent loop's output

A later pass scored the same developer's last 40 merged PRs on the monorepo (two months of dev-flow output) beside 70 PRs merged on that repo in three days by an unattended coding loop (self-merged, no human review). Same script over both sets: the vendor bot's confidence from the PR body, both bots' root inline comments from `pulls/N/comments`, the team bot's readiness from the review summaries, hand-written lines with lockfiles, migrations, snapshots and generated files excluded.

| | dev-flow, 40 PRs | loop, 70 PRs |
| --- | --- | --- |
| Hand-written lines per PR, median | 550 | 100 |
| PRs touching a test file | 37 of 40 | 42 of 60 code PRs |
| Vendor bot confidence, mean | 4.90 (38 at 5/5) | 4.57 (45 at 5, 22 at 4) |
| Vendor bot root comments per kloc | 2.1 (34 P1, 18 P2) | 3.3 (26 P1, 33 P2) |
| Vendor bot P1 per kloc | 1.4 | 1.5 |
| Team bot root comments per kloc, in-scope PRs | about 3.4 | about 6.7 (86 of 106 nits) |
| Team bot blocking plus should-fix per kloc | about 1.3 | about 1.3 |
| Minutes open before merge, median | 93 | 30 (21 merged under 10) |

Serious-finding density is the same; the loop's diffs are a fifth the size and draw twice the nits per line. Its defects were between changes, not inside them, and three of them became rules:

**A tightened guard gets a census.** One change added an organization match to dispatch and refused every legacy appointment whose organization was NULL; dispatch was blocked for hours until a follow-up admitted the NULL population. A status-only update that read a stale status and refused a legitimate change, and override-role holders locked out of an assignment, were the same shape on the same weekend: a new invariant, no count of the rows or roles that already violated it. Rule: Stage 4 census, gate line 10.

**Stacked branches name the base PR.** One change was cherry-picked to the release branch without the PR that held the schema import it used, and a production API and worker crash-looped for hours until a hotfix. The developer's own stacked PRs carry the same exposure. Rule: Stage 4 wire contract, gate line 11.

**The PR round.** The loop reacted to every bot finding by closing and reopening the PR, so its merged diffs carry its fixes; dev-flow stopped at the PR block, and 59 of the 130 bot comments in the first sweep had no reply. Stage 6 now has a PR round that ledgers every finding with a `missed` column and drafts replies, posted only on request.

**Depth, not coverage.** 73 of the 98 escapes landed in files the local review had already flagged, so the Stage 5 hand-off now names the two or three files carrying the behavior change and asks for a per-file pass.

Measurement is unchanged: the rules from the first sweep had no merged PR behind them yet when this pass ran, so their effect is unmeasured. The GitHub half of the sweep (bot comments per kloc, severity split, reply rate) is scriptable and is what this pass computed; the transcript and tracker halves are still manual.
