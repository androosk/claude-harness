---
name: sprint-status
description: Read-only status and working order for the developer's own tracker sprint. Pulls every ticket assigned to them in the active sprint, reads each one in full (build spec, business requirements, activity), checks what each is waiting on and what already exists locally (worktrees, branches, PRs), then reports where each ticket really stands, the order to do them in, who to ask for what today, and whether the points fit the days left. Keeps one plan file per sprint, so a mid-sprint re-check leads with what changed. When asked after the report, opens a dev-flow session for a named ticket in a new herdr workspace. Use whenever the user asks about their sprint as a whole, even if they never say "status" - "look through my sprint", "status and priority of my tickets", "how's my sprint looking", "what should I work on next", "what's left this sprint", "re-check the sprint", "the sprint ending <date>", "am I going to finish". NOT for picking up or building a ticket (dev-flow), scoping a single ticket (arch-review), or reviewing a diff.
---

# sprint-status

One pass over the developer's sprint that answers four questions: where does each ticket really stand, what order should they be done in, who needs to be asked for something today, and does the remaining work fit the days left.

It gets run at sprint start and again several times mid-sprint. So it keeps a small plan file per sprint, and a re-check leads with what changed instead of repeating the whole picture.

It exists because the board alone gives a wrong answer. Statuses lag in both directions (a "Blocked" ticket whose blocker cleared a week ago, a merged ticket still "Selected for Development"). Points live in a field that is easy to misread. And most of the risk in a sprint sits in comments: an approver nobody has named, a dependency whose owner said "next sprint".

**What this skill does NOT do:**

- **No tracker writes.** No status moves, comments, re-pointing, or sprint moves. It recommends ("move 5824 to the next sprint") and the developer does it. Draft a comment only when asked.
- **No building.** It does not create worktrees or run arch-review, and it never starts dev-flow on its own: Step 9 opens a dev-flow session only when the developer asks for one. If a ticket is too thin to build from, it says what is missing.
- **No git changes.** It only reads: worktree, branch and PR lists, and `git status` in a ticket worktree.

**Operating rules:**

- Keep Bash calls atomic so permission allowlists can match them: one command per call, no `&&`, `;`, pipes, redirection, or `$(...)`.
- Never `git -C <path>` (it breaks the `git <subcmd>` allowlist prefix) and do not rely on `cd` (the sandbox can pin the working directory). To run a command in another directory use `env -C <dir> <command>`; for another repo's PRs use `gh ... -R <org>/<repo>`.
- Quote every glob (`git branch --list "jane/*"`, `--include="*.ts"`). The shell is zsh and an unquoted pattern with no match aborts the command.
- A first run takes a while. After the ticket list is in, tell the developer in one line what you found so they are not left watching silence: "11 tickets in sprint 10.11.2026, reading each one" on a first run, "11 tickets, 5 new or changed since 09-28, reading those" on a revisit.

## Tracker facts (fill in once per project)

Pin these in the workspace `CLAUDE.md` or here; every field id is per-site and `getJiraIssueTypeMetaWithFields` lists them.

| Fact | Value |
| --- | --- |
| cloudId | `<cloudId>` (site `<site>.atlassian.net`). Use it directly; do not call `getAccessibleAtlassianResources`. |
| Sprint field | `<customfield_sprint>`. Every issue carries the full sprint object: `id`, `name`, `state`, `startDate`, `endDate`, `boardId`. |
| **Story points** | **`<customfield_story_points>`**. Beware a second, similarly named estimate field that is empty on every ticket and makes pointed tickets look unpointed. |
| Business Requirements | `<customfield_user_story>` + `<customfield_expected_outcome>` |
| Acceptance criteria | `<customfield_acceptance_criteria>`, if the project keeps them outside the description. |
| Blast radius | an "impacted users" style field, if the project has one. Not sizing. |

**More than one board.** Work often sits on two projects at once, an older one and the one replacing it, and tickets from one get pulled into the other's sprints. List every project and board here, and always search all of them.

**Sprint names and dates.** Learn each board's convention:
- **Named for the last day**, `MM.DD.YYYY`, with an `endDate` early the next morning in UTC (midnight local). So sprint `10.11.2026` has `endDate` `2026-10-12T06:00Z`, and "the sprint ending October 12" means that same sprint.
- **Named for a range**, `S<n> <Mon> <D> to <Mon> <D>`. The last day is the second date in the name. `endDate` may not follow the other board's pattern, so take the last day from the name.
- For either, "the sprint ending <date>" can match the name or the `endDate`.
- Sprint ids are not sequential, and an unknown id returns an empty result instead of an error. Never guess or increment an id: read it off a returned issue.

**Statuses can mean different things per board.** Write down what each one means on yours. On one board "Ready to Deploy" means merged and "Done" means live in production, so a merged ticket that is already live and still shows "Ready to Deploy" is a status lag: note it once. A board with no Blocked status marks a stuck ticket some other way, such as a comment that starts "Flag added" plus a link to what it waits on; read that comment as the blocked reason.

**A sprint shared by many teams can hold hundreds of tickets.** Never search one without an assignee or a parent filter: the result overflows the tool, and a team view turns into every team at once.

## Step 1: Pull the list

One search gives the tickets and the sprint:

- JQL: `project in (<PROJ>, <PROJ2>) AND sprint in openSprints() AND assignee = currentUser() ORDER BY priority DESC`
- Fields: `summary, status, priority, issuetype, parent, labels, updated, <customfield_sprint>, <customfield_story_points>`
- `maxResults: 100`, `searchResultMode: "all"`. One call returns the issues and the total, so compare them right there.

Then confirm nothing was dropped. If the total and the number of issues differ, follow `nextPageToken`. The MCP has also returned about 5 issues with `hasNextPage: false` on larger sets; if that happens, re-run with `AND key not in (<keys already seen>)` until the counts match. When a result is too large and gets saved to a file, read it with one `jq` call that prints key, status, priority, points, sprints, updated, parent and summary per issue, instead of reading the raw JSON.

The `parent` field carries each ticket's epic with its status and priority. Note the distinct epic keys; Step 3 reads them.

**Picking the live sprint.** Each issue lists every sprint it has been in, and more than one can be `active` at once: a sprint stays active weeks past its end date when nobody closes it. Work out the sprints like this:
- **The live sprint** is the active sprint whose start and last day include today. Its tickets are the ones to work.
- **A stale sprint** is one that is still active after its last day. Mention its tickets once, in a single line ("sprint 11.22 is still active with 14 of your tickets, 9 in PM review; closing it is the PMs' job"). Leave them out of the order and the capacity unless one also sits in the live sprint.
- **If two live sprints are on different boards**, report both, each with its own days left, and say which is which.

If the developer named a sprint that is not the open one (a date, "next sprint", "last sprint"), swap `openSprints()` for `futureSprints()` or `closedSprints()` and pick the sprint whose `name` or `endDate` matches. Say which sprint you used.

**Bare numbers and two projects.** In the report a bare number means a ticket in the live sprint's project. Write the full key for any ticket from the other project.

**Scope.** The default is the developer's own tickets. If they ask about a teammate, resolve the person with `lookupJiraAccountId` and swap the assignee. If they ask about the whole team's sprint, give the list with status and points per person and stop there; read tickets in depth only for the ones they pick, because a full read of forty tickets is slow and nobody wants forty paragraphs. In a sprint shared by many teams, "the team" means the developer's program: filter by that program's epics (`parent in (...)`), not by the whole sprint.

**Unassigned pile.** If the developer leads the program (memory says so, or they ask), count the unassigned open tickets in the live sprint under the program's epics with `parent in (<program epics>) AND assignee is EMPTY`, paging with `nextPageToken`. Give one figure in the Capacity section, tickets and points by epic. These never become rows or Step 3 reads.

## Step 2: Load the plan file, if there is one

Look for this sprint's plan file (location and format are in Step 8). If it exists, this run is a **revisit**: read it before reading any ticket. It holds the date of the last run, what each ticket looked like then, the agreed order, and anything the developer decided.

**The developer's decisions stand.** If the file records "the call-center work goes last this sprint, don't re-propose it as next", keep it last and do not reopen the question. Change a recorded decision only when a fact under it has changed, and then say which fact. A decision also outranks the saved order line: rebuild the order on every run from today's facts plus the decisions, and read each decision by its words ("last of the workable tickets" still holds when another ticket becomes workable).

**Follow-ups list.** If the developer keeps one list of things owed and `~/.claude/followups.md` says where it lives and how to use it, read that file, then load the open items and check their waits as it says. They are part of what is owed: use them in Steps 4 and 6, and do not list an ask as new when it is already there.

## Step 3: Read every open ticket

For each ticket that is not Done or Cancelled, call `getJiraIssue` (all of them in parallel) with fields `summary, status, priority, reporter, description, comment, <customfield_user_story>, <customfield_expected_outcome>, <customfield_acceptance_criteria>, issuelinks, labels, attachment` and `responseContentFormat: "markdown"`. Read each attachment with whatever attachment helper your setup has (the MCP alone cannot download them), and name any you could not read in the ticket's row. Mocks and spreadsheets often hold the real scope.

**Read each distinct parent epic in the same batch** (fields `summary, status, priority, comment`). The epic is where a PM writes the state of the whole effort: "at risk for the release", "waiting on the vendor piece". A ticket with a two-sentence description and no comments can have its real situation written one level up. On one run a Critical ticket looked simply "not started"; its epic said the release was at risk over a blocked sibling. Epics are few, so read them on every run, revisits included.

**On a revisit, skip what has not moved.** If a ticket's `updated` value from Step 1 equals the one saved in the plan file, reuse the saved row and do not fetch the ticket again. This is what keeps a mid-sprint re-check short. Steps 4 and 5 still run for every ticket, because a linked ticket or a local branch can change without touching `updated`. If a saved row is missing something a later step needs (a person's name, the keys it depends on), fetch that ticket after all and save a fuller row this time.

When a ticket did change, find out what changed before calling it news: comments created after the last run, a status different from the saved one, links that are not in the saved row. The tracker moves `updated` for any edit at all. If none of those three moved, say "edited, nothing that changes the plan" and move on.

A ticket's content lives in several places. Read every one that is filled in before saying anything about it:

| Team name | Where it lives | What it carries |
| --- | --- | --- |
| Technical Tab | Description | The build spec: what to do, "Done when", "Depends on", the points basis |
| Business Requirements | the two custom fields | Why it exists, who asked, often the severity and the event it came from. On a board that leaves them empty, the why usually sits in the description. |
| Acceptance Criteria | its own field, on boards that have one | The checklist the PR body ticks off |
| Activity | Comments | Decisions and scope changes. These can overrule the description, and the latest comment is often the real status. |

From each ticket keep a short digest:

- What it is, in one plain sentence.
- Which repo or repos it lands in, and the files or component it touches when the ticket says. Decide the repo by what the ticket touches, not by where this session started: older repos show up too.
- What is left to do.
- **Who else it needs**: named people and what is needed from each (a console check, a sign-off, a wording approval, a data load). These become the asks in the report. If the ticket names a team but no person, write that the name is missing; finding the name is then the ask. On a ticket with no comments, the reporter is the person to ask.
- Every ticket key it mentions: links, "Depends on", and keys named anywhere in the text. A key mentioned in passing ("must keep working with PROJ-1180") can turn out to be the most useful one.
- Any dated event it has to land before: a UAT round, a pilot, a hard cutoff. If the ticket names the event but not the date, check the parent epic's name (UAT epics often carry their date) and stop there. A date that is not in the tracker becomes an ask, not a search.
- The latest comment: who, when, and what it changes.

**Tickets that are not work.** Vacation tickets and time-capture clones carry points (a vacation ticket can carry 30) that are not work to do. Leave them out of the order and out of the capacity sum, and mention them once. A vacation ticket's dates do matter: they are days the developer was not working.

**A thin ticket near the top.** If a high-priority ticket has only a sentence or two of description, spend two or three searches in the repo (the graphify graph first, where the repo has one) to find where the change would land and name the first open question, in the form "the value shows in two places; nothing reads the new one from the CRM yet, so the field has to be found first". That is a size read, not scoping. Stop there. A `file:line` carried over from the plan file can go stale, so open it and check it still says what the row claims before repeating it.

## Step 4: Check what each ticket is waiting on

Collect every ticket key from the digests and fetch them in one search: `key in (...)` with fields `summary, status, assignee, <customfield_sprint>, updated`.

Then judge each ticket's real state. The tracker's status is one input, not the answer:

- **"Blocked" can be out of date.** Compare the reason it was blocked or flagged with the newest facts. If the missing approver has since been named in a comment, or the blocking ticket is Done, it is workable now: report it as "Blocked on the board, but unblocked on <date> by <what happened>".
- **"Selected for Development" can be blocked in fact.** A dependency that is still In Progress, sits in a later sprint, or whose owner wrote "probably next sprint" means the ticket cannot finish this sprint, whatever its status and priority say. The owner's own words in a comment beat the status field.
- **A QA task's starting status can read like a sign-off.** Learn which statuses are "not tested yet" on your board and never report linked work as approved from one of them.
- **The rest of the epic.** When an epic's comments mention a risk or a blocker, or the developer's ticket under it is thin, list the epic's other tickets (`parent = <epic>`, same fields) and see which ones this ticket leans on. A sibling that is blocked, or that owns the field or the API this ticket needs, is a risk to name and a person to ask.
- **Links between the developer's own tickets.** Look for chains (one ticket builds what the next one needs) and collisions (two tickets that edit the same file or component). Chains set their own order. Colliding tickets are best done back to back so the second builds on the first. A collision does not outrank priority or a dated event: if the two sit far apart in the order, keep the order and note that the later one should start from a base that includes the earlier one.

## Step 5: Check what already exists locally

The tracker does not know about a built-but-uncommitted worktree or a merged PR. Keep this to a handful of commands, because they add up when the skill runs several times a sprint:

- **Worktrees:** one `ls` over the worktree folders of every repo a sprint ticket lands in (`ls <worktrees-root>/<repo-a> <worktrees-root>/<repo-b>`), then look for folders named for a ticket key. Work happens in one worktree per ticket, so this covers local branches too. The worktrees root is wherever the developer's ticket worktrees live, commonly a `worktrees/` folder beside the repos.
- **Uncommitted work:** `env -C <worktree> git status --short`, only for worktrees that match a sprint ticket.
- **PRs:** one call per repo: `gh pr list -R <org>/<repo> --author @me --state all --limit 30 --json number,title,state,headRefName,updatedAt,reviewDecision`, matched on the ticket key in the branch name (`<code-owner>/<TICKET-KEY>/<summary>`). A ticket handed over from someone else may have their PR on it: `gh pr list -R <org>/<repo> --state all --search "<KEY>"` settles that.
- **Repo present at all:** if a ticket lands in a repo that is not cloned on this machine, say so; it is setup time the points do not include. `gh repo view <org>/<repo> --json name,defaultBranchRef,pushedAt` confirms the repo exists and shows its base branch and how long it has sat untouched.

If this session has a memory index, find the entries about the sprint's tickets with one search for the full keys (`PROJ-1234`, not `1234`, which also matches comment ids). Read an entry on the same subject as a ticket too, even when it does not name the ticket. Those entries hold what the tracker does not: a build that is done but held, a decision someone is waiting on, the reason work was paused. Memory can be older than the world. Where the tracker or GitHub shows a newer fact, trust it, and correct the memory file (its description line too) and its index line before you finish.

Each ticket ends up in exactly one real state: not started / worktree, no changes / built, uncommitted / PR open (say what review is outstanding) / merged, status not moved yet / live in production, status not moved yet / done. When the real state and the board status differ, show both. The developer moves their own tickets, so note a lagging status once and do not push on it.

## Step 6: Put them in order

Work down these in turn. Each one has a reason, and when two of them pull in different directions the reason is what decides:

1. **What cannot finish this sprint goes last**, whatever its priority, with a recommendation (usually: move it to the next sprint). Time spent there is taken from tickets that can finish.
2. **Tracker priority**, Critical first. A ticket under a Critical epic is being watched.
3. **Dated events.** A `pilot` label, a ticket that came out of a UAT round, anything with a hard date: these land before the event, with room for review.
4. **Chains and collisions** from Step 4 order themselves.
5. **Big tickets, and anything that needs a real device, a sandbox check, or business UAT, do not start in the last two working days.** A PR still needs review after the build. The bots re-review on every push and a person has to approve, so a big ticket started on Thursday does not land.
6. **A small, fully scoped fix for a problem people are hitting today** can move ahead of other tickets at the same priority.
7. **The developer's recorded decisions** from the plan file override all of the above.

**Waiting on other people is a separate list, not a rank.** A ticket that needs a sign-off, a console check, or a script from someone else may rank low, but the ask should go out today, because the wait is the slow part and the ask costs a minute. Every such need from Step 3 goes into "Asks to send today", one line each, with the person's name. When the ticket does not name the person, say so, and if you suggest someone, say why them ("the PM who posted the last update"). An ask sent to a guessed name with no reason given looks like a fact.

**When someone's review sits in the middle of a ticket**, the developer owes them something first: counts and a sample before an approver signs off on a data cleanup, a wording draft before a PM confirms it. The step that feeds the reviewer moves early in the week, because their turnaround is the slow part. The ticket keeps one row; make that early step its next step and say when the rest follows.

Also name the **cut line**: if the sprint runs short, which tickets slip first and why. That is usually the ones that are all waiting on other people, and the ones that need a release in a second repo.

## Step 7: Check that it fits

- **Days left:** weekdays from today through the sprint's last day (the date in its name), including today, minus any days off found in Step 3.
- **Points left:** the sum of the points field over the open tickets that can actually be worked, judged by the real state from Step 4 and not by the board status. List the numbers that make up the sum. Show tickets that cannot finish as a separate figure, and leave out the tickets that are not work. Then give the two totals the board shows, all open points and the total with non-work tickets, so the developer can match your figures to their screen. If a ticket is blocked on the board but workable in fact, say which figure it is in.
- **Scale:** learn the team's scale and pin it here. One common one: a point is roughly an hour for a mid-level developer, so 3 is an easy half day, 5 is most of a day, 8 is a little over a day, 13 is about two days, and days needed is about points divided by 8.
- **Verdict:** review rounds are not in the points, so hold back about one day of the days left for them. If the work needs more than what remains after that, say it is tight, say something will probably slip, and point at the cut line. Otherwise say it fits and how much room there is.
- If a ticket ledger in memory (hours against points) shows this developer finishing well under their points, add that as one sentence. Plan on the points, not on the lucky case.

The board is the check on these figures. On one run this workflow read the wrong points field and reported 19 points for tickets the board showed as 33.

## Report

Use this shape. On a first run, leave out the "Since" block.

```markdown
Sprint **<name>** (<start> to <last day>): <N> tickets to work, <D> working days left. <One clause for anything left out of N: a vacation ticket, tickets already done.>

**Start with:** <ticket and the one action to take now>

**Follow-ups:** <overdue, due today or tomorrow, or just became ready, one line each, then where the list lives. Leave the block out when there are none or the list does not exist.>

**Since <date of last run>:**
- <what moved: a status, a new comment that changes something, a ticket added or removed, a PR merged, a blocker cleared>

## Order
| # | Ticket | Priority / pts | Where it stands | Next step |
| --- | --- | --- | --- | --- |
| 1 | **1234** <short plain title> | Critical / 3 | Not started | <one action> |

## Why this order
- **1234** <up to three sentences: why it sits here, what is left, the one risk. Cite `file:line` for anything you checked in code.>

## Asks to send today
- **1207:** <person>, <what is needed>

## Capacity
<points listed and summed, blocked and not-counted figures, days left, the verdict, the cut line>
```

Writing rules for the report:

- Plain words and short sentences. The developer reads this between other things.
- Keep table cells to a few words. The reasoning goes in "Why this order".
- Bare ticket numbers in the table (1234, not PROJ-1234) keep it narrow.
- On a revisit, lead with what changed, and write a "Why" bullet only for tickets that are new, changed state, or moved past a ticket they used to sit behind. A ticket that only shifted down because something was added above it gets its table row and nothing more.
- Length follows the sprint. A "Why" bullet can be one sentence when the table row already says most of it. A revisit should be clearly shorter than a first run.

## Step 8: Save the plan file

Save the result so the next run can tell what changed. Use the session's project memory directory when it has one: `project_sprint_<MMDD>_plan.md`, where MMDD comes from the sprint name (`10.11.2026` becomes `project_sprint_1011_plan.md`). For a board that numbers its sprints, use the board and the number instead (`project_sprint_<board>_s3_plan.md`), so two boards never share a file. On the first run add one line for it under Project in the memory index. With no memory directory, use `~/.claude/sprint-status/<sprint-name>.md`. Update the same file on every run; never start a second file for the same sprint.

```markdown
---
name: sprint-<MMDD>-plan
description: Sprint <name> (id <id>, <start> to <last day>) - <N> tickets, <P> workable pts, order, decisions, dated log
metadata:
  type: project
---

Sprint **<name>**, id <id>, board <boardId>, <startDate> to <endDate>. Last run: <YYYY-MM-DD>.

| Key | Pts | Pri | Board status | Real state | Updated | Depends on | Waiting on | Digest |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PROJ-1234 | 3 | Critical | Selected for Development | Not started | 2026-01-15T09:30:00.000-0700 | PROJ-1180 | nothing | <what it is, the repo, the files or component it touches, what is left> |

**Order:** 1234, 1251, 1262, ...
**Cut line:** <which slip first, and why>
**Decisions:** <the developer's own calls, each with its date. Empty until they make one.>
**Asks:** <person and what. "Listed <date>" until the developer says one was sent, then "sent <date>".>

**Log:**
- <YYYY-MM-DD> <one line: what changed on this run>
```

- Copy the `Updated` value exactly as the tracker returned it. Step 3 compares it as a string.
- Write each row for the next run, which will not re-read the ticket if nothing changed. `Depends on` holds every ticket key from the digest. `Waiting on` names people.
- A ticket that is now Done keeps its row with the new status. A ticket that left the sprint keeps its row marked "left sprint <date>", and the log says so. A ticket that is not work gets a row too, with Real state "not work".
- The order is a proposal until the developer agrees to it or changes it. Record either one under Decisions.
- Refresh the counts in the description line on every run.
- With a follow-ups list, add each new ask or owed step there and mark finished ones done. `Asks` then holds only the date and the person.

Keep this file lean. It is the sprint's plan and a dated log, one line per run. Build details for a single ticket belong in that ticket's own memory file. An earlier sprint's plan file grew a paragraph per ticket per day and stopped being readable.

When the developer changes the order or makes a call during the conversation ("leave the call-center ticket for last"), write it under Decisions with the date before the conversation ends, so the next run keeps it.

## Step 9: Start a ticket, only when asked

After the report the developer may say "start it", "start 123" or "kick off the top two". Only then, open a dev-flow session for each ticket they named, each in its own herdr workspace (herdr is the terminal workspace manager these sessions run in; swap the two commands below for your own multiplexer). The build gets fresh context and this session stays on the sprint. "Start it" means the "Start with" ticket. A status run never does this by itself.

For each ticket:

1. **Check this session can launch.** `printenv HERDR_ENV` prints `1` inside herdr. If it prints nothing, or this session has no `dev-flow` skill, give the developer the line to run themselves (`claude "/dev-flow PROJ-123"`) and stop.
2. **Check it is not already open.** `herdr workspace list`. If a label names the ticket (its key or its number), say which workspace and stop.
3. **Open the workspace.** `herdr workspace create --cwd <dir> --label PROJ-123 --no-focus`, where `<dir>` is the directory this session started in. dev-flow finds the repo and makes the worktree from there. The JSON it prints holds the new pane's id at `result.root_pane.pane_id`.
4. **Start dev-flow in it.** `herdr pane run <pane_id> "claude '/dev-flow PROJ-123'"`.

The ticket key is typed into a shell, so launch only a key of the form `<PROJECT>-<digits>`.

Then say in one line which ticket started and under which workspace label, and add anything from this run the new session cannot see for itself (a base that should include an earlier ticket, an ask that is still out). The new session is the developer's to drive: do not wait on it, read it, or send it input. Add a line to the plan file's log.
