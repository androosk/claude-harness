# Technical Scope output template (dev-facing, Jira-pasteable)

Use this for the per-ticket deliverable the engineer reads and that gets pasted into a Jira description/field. It is PLAIN TEXT on purpose — see house rule #2. Do NOT use Markdown `#` headers, `---` rules, `|` tables, or backticks in the actual output (they render literally in Jira). The skeleton below uses `<>` placeholders; replace and delete the guidance in parentheses.

Reproduce this shape exactly (CAPS/Title headers; `-` bullets; `1.` numbered items; the `=====` banner only around DEVELOPER WORK):

```
<Feature> — <area: web / backend / web + backend> (Technical Scope)
Scope: <one or two sentences. State the target object(s) in TECH-APP terms, what's net-new vs. reuse, and the audience. End with: Verified against <repo> <branch> @ <commit>.>

CONTEXT (background — skim)
What already exists (cite = file + symbol, NOT line numbers):
- <existing thing> (<path -> symbol>) ...
- ...
Related tickets (coordinate / do not rebuild what these own):
- <TICKET-KEY> (<what it owns and how it relates>) ...

=====================================================
DEVELOPER WORK — BUILD THIS (start here)
=====================================================
Delta only; each item independently reviewable. (pts = mid-level engineer hours.)

1. <Imperative task title>  [~<N> pts, <web|backend|web + backend>]   <optional: DEPENDS ON <KEY> / GATED / RISK: HIGH>
   - <File: path -> what changes>
   - <sub-steps; reuse-this-pattern pointers; what NOT to do>
2. ...

ALREADY DONE / DO NOT BUILD
- <thing that already works> (<cite>). <why it's done / what NOT to rebuild>
- ...
=====================================================

OUT OF SCOPE — TRACK FOR THE FUTURE (do not build here)
- <thing> — <which ticket owns it / why deferred>

OPEN ITEMS (genuine business decisions only)
<lettered or numbered. ONLY items you could not answer from the code. Each: the decision, the options, and your recommendation. Anything code-answerable must already be resolved in the body, not parked here.>
```

## Story points
Fibonacci = HOURS for a mid-level engineer (not abstract complexity): 1 ≤ 1h, 2 ≈ 1–2h, 3 ≈ half-day, 5 ≈ >half-day, 8 ≈ ~1 day, 13 ≈ ~2 days, 21 = too big, split it. One-line basis when it's not obvious. Tag each item's stack (web / backend / web + backend).

## Companion: the PM blocker block (business terms)
The OPEN ITEMS above are for the user/engineer. For the subset that are genuine **business** decisions, ALSO produce a SEPARATE, copy-pasteable block addressed to the PM/business, phrased in **business terminology** (the domain terms the business uses) so they can answer without reading code. Keep it OUT of the dev-facing description — it is meant to be **pasted into a comment on the ticket and tag the PM**, not put in the description field. Save it as its own file (e.g. `<TICKET-KEY>-business-questions.txt`) so the user can grab it directly. Example shape:

```
Business questions for <TICKET-KEY> (<plain-language feature name>)
@PM — these are decisions only the business can make; engineering has resolved everything answerable from the system itself.
1. <plain-business-language question, no code symbols>
2. ...
```

This separation is the point of house rule #4: tech terms for the implementer, business terms for the blocker questions. Any open item the user can decide (an engineering/product call) you resolve WITH the user and fold into the doc — only true business decisions go in this block.
