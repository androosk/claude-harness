#!/usr/bin/env python3
"""Fill the reader-page template from HTML fragments and write one publishable page."""
import argparse
import datetime
import html
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--title", required=True, help="page name, two to four words")
    p.add_argument("--lede", required=True, help="the one or two sentences to read if nothing else is read")
    p.add_argument("--meta", default="", help="small line above the title; defaults to today's date")
    p.add_argument("--search", required=True, help="two to four plain sentences describing the page, under 600 chars")
    p.add_argument("--content", required=True, help="file holding the body HTML fragment")
    p.add_argument("--questions", help="file holding the fieldset.q blocks; omit for a read-only page")
    p.add_argument("--page-id", help="keep the same id when rebuilding a page whose sent answers should still load")
    p.add_argument("--out", required=True)
    a = p.parse_args()

    today = datetime.date.today().isoformat()
    content = pathlib.Path(a.content).read_text(encoding="utf-8")
    questions = pathlib.Path(a.questions).read_text(encoding="utf-8") if a.questions else ""

    ids = re.findall(r'<fieldset[^>]*\bdata-q="([^"]+)"', questions)
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        print(f"duplicate data-q ids: {', '.join(dupes)}", file=sys.stderr)
        return 1
    if a.questions and not ids:
        print("questions file has no <fieldset class=\"q\" data-q=\"...\"> blocks", file=sys.stderr)
        return 1
    if len(a.search) > 600:
        print("--search is over 600 characters", file=sys.stderr)
        return 1

    slug = re.sub(r"[^a-z0-9]+", "-", a.title.lower()).strip("-") or "page"
    page = (HERE / "template.html").read_text(encoding="utf-8")
    for key, value in {
        "{{TITLE}}": a.title,
        "{{LEDE}}": a.lede,
        "{{META}}": a.meta or today,
        "{{SEARCH}}": a.search,
        "{{PAGE_ID}}": a.page_id or f"{today}-{slug}",
    }.items():
        page = page.replace(key, html.escape(value, quote=True))
    page = page.replace("<!-- CONTENT -->", content).replace("<!-- QUESTIONS -->", questions)

    pathlib.Path(a.out).write_text(page, encoding="utf-8")
    print(f"wrote {a.out} ({len(page)} bytes, {len(ids)} questions)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
