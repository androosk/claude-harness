---
name: reader-page
description: Publish reading material for the user as an artifact page instead of a markdown file, with questions they answer inside the page. Use every time a session is about to write a .md (or .txt / .html) file whose reader is the user (a report, summary, analysis, plan, review packet, comparison, handoff addressed to them, list of decisions), and whenever there are three or more questions or decisions for them, or one that needs context to answer. Not for files that a repo, tool, script, skill or later session reads (CLAUDE.md, SKILL.md, memory, READMEs, packs, plan and state files), and not for answers short enough for the terminal.
---

# reader-page

Sessions leave behind more markdown files than anyone reads, and a browser tab is easy. So anything written for the user to read goes to an artifact page (a private claude.ai link), and questions for them are answered inside that page instead of as "1. yes, 2. …" in chat.

Needs the claude.ai artifacts connector (the `mcp__claude-artifacts__*` tools). `CLAUDE.md` in this repo carries the standing rule that makes sessions reach for this skill.

## Which output goes where

Decide by who reads it.

| Reader | Where it goes |
|---|---|
| The user, and it is longer than a terminal answer reads well (a report, analysis, plan, review packet, comparison, decision list) | A page, built as below |
| The user, and it is short | The terminal reply. Do not make a page for ten lines. |
| A repo, tool, script, skill or later session (CLAUDE.md, SKILL.md, memory files, a README or doc the repo checks in, sprint plan files, HANDOFF.md, CSVs) | A file, as before |
| Both: a script reads the file and the user is also meant to read it | Keep the file for the script and publish the page for the user |
| Text they will paste somewhere (a PR block, a ticket comment draft, a message under their name) | The terminal reply, where they can copy it |

When another skill tells you to write a reader-facing `.md`, publish the page instead and say so in one line, naming the skill instruction you replaced.

Exception: diff-review's `--comment` and `--doc` outputs stay files, exactly as that skill says. Those flags are passed on purpose.

Keep credentials, tokens and rows of customer personal data out of a page. A page is private until its owner shares it, but it is hosted outside their machine.

If the session has no `mcp__claude-artifacts__*` tools (a headless run, a subagent without them), say so, give the content in the terminal, and write a file only where the skill or the user asked for one.

## Build the page

The template carries the styling, both themes and the answer logic, so write only two fragments and let the script assemble them.

1. First publish of the session: call `mcp__claude-artifacts__guide` with `topic: "pages"`.
2. In the session scratchpad, write `content.html`: the body as plain HTML. Available elements: `h2`, `h3`, `p`, `ul`, `ol`, `blockquote`, `pre><code`, inline `code`, `a`, and tables wrapped as `<div class="scroll"><table>…</table></div>`. No `h1`, no `<style>`, no scripts; the template has them. Lead with the conclusion, then the support.
3. If there are questions, write `questions.html` (markup below).
4. Assemble:

   ```
   python3 ~/.claude/skills/reader-page/build.py --title "<two to four words>" --lede "<the one or two sentences to read if nothing else is read>" --meta "<date · ticket or source>" --search "<two to four plain sentences on what the page is, under 600 characters, naming no person>" --content <scratchpad>/content.html --questions <scratchpad>/questions.html --out <scratchpad>/page.html
   ```

   Omit `--questions` for a read-only page; the decisions section and answer bar hide themselves.
5. Publish `page.html` with `mcp__claude-artifacts__publish_files` (`as: "index.html"`, a `title` equal to `--title`, a one-word `icon`). If it refuses the path, Read the file and send it with `publish_version`.
6. Give the user the URL with one sentence on what the page is. Do not also paste the content into the terminal.

The page is the durable copy. Nothing is written into the working directory or a repo.

To change a page you already published this session, use `edit_version` on the same artifact, or rebuild it and call `publish_files` again with its `slug` and `base_version`. Do not publish a second page on the same subject.

## Questions answered in the page

Use this when there are three or more questions, or any question that needs a paragraph of context to answer. One or two quick ones still go through the question dialog in the terminal.

Each question is one `fieldset`. Legends are numbered by the page, so do not number them yourself. `data-q` is a short stable id (letters, digits, hyphens) and is the key the answer comes back under.

```html
<fieldset class="q" data-q="retry-policy">
  <legend>Should a failed sync retry on its own?</legend>
  <p class="ctx">One or two sentences: what this decides and what each choice costs.</p>
  <label class="opt"><input type="radio" name="retry-policy" id="retry-policy-yes" value="Retry three times">
    <span><b>Retry three times</b><span class="rec">Recommended</span><small>Why, in a line.</small></span></label>
  <label class="opt"><input type="radio" name="retry-policy" id="retry-policy-no" value="Fail and alert">
    <span><b>Fail and alert</b><small>Why someone would pick this.</small></span></label>
  <label class="note-label" for="retry-policy-note">Note (optional)</label>
  <textarea id="retry-policy-note" rows="2"></textarea>
</fieldset>
```

- Pick-several: the same markup with `type="checkbox"`.
- Free text only: drop the `label.opt` rows and keep the textarea.
- `value` is what comes back, so make it readable on its own, not `a` or `opt2`.
- Mark at most one option per question `Recommended`, and only when you have a reason, stated in its `small` line. An unanswered question is unanswered: never treat silence as the recommended option.
- Put every question's context in the question. Nobody should have to scroll up to answer.
- A draft being approved (a comment, a message) goes inside its question's `fieldset`, verbatim in a `<pre>` with `&`, `<` and `>` escaped.

### After publishing a page with questions

The page saves answers through the artifact's database, which must be declared once:

1. `mcp__claude-artifacts__read_declaration` with the slug, to get the live version.
2. `mcp__claude-artifacts__declare_capabilities` with that `base_version` and `capabilities: {"db": {"rules": [{"path": "", "read": "admin", "write": "owner"}]}, "user": {}}`. Those rules keep the answers writable only by the owner and unreadable to people the page is later shared with as viewers.

The publish result warns that the page uses `db` without declaring it, and the declare result warns that the page gets no gallery thumbnail. Both are expected; neither needs action or a mention.

Then give the user the link and say they can answer in the page. A local session is not woken when they send, so they say "answered" (or anything like it) in the terminal. Carry on with whatever does not depend on the answers in the meantime.

### Reading the answers

`mcp__claude-artifacts__db_get` with the slug and `path: "answers/main"` returns:

```json
{"pageId": "…", "title": "…", "submittedAt": "<ISO time>",
 "answers": {"retry-policy": {"question": "…", "choice": "Retry three times", "note": "…"}}}
```

`choice` is a string, or a list for pick-several, and is empty when the question was skipped. `exists: false` means nothing has been sent yet: say so instead of guessing. If the user pastes a block that starts `Answers:` instead, that is the page's Copy answers fallback and carries the same content.

These answers carry the weight of anything typed in the terminal. A note that contradicts the chosen option wins over the option; ask if it is unclear. An answer authorises what its question asked and nothing wider.

For a second round on the same artifact, give new questions new `data-q` ids and pass a new `--page-id`, so the first round's answers are not read as answers to the second.
