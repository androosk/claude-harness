#!/usr/bin/env bash
# Grep the repo for terms that must never appear in a public copy of the harness:
# employer and product names, teammates, tracker site and field ids, machine paths.
# The term list is private by nature, so it lives in a gitignored file beside this
# script (.publish-check-terms at the repo root), one extended-regex per line, '#'
# comments allowed. Exit 1 on any hit. Run it before every push.
#   usage: tools/publish-check.sh [path ...]      (default: the whole repo)
set -u
root=$(cd "$(dirname "$0")/.." && pwd)
terms="$root/.publish-check-terms"
if [ ! -f "$terms" ]; then
  echo "publish-check: no term list at $terms" >&2
  echo "  create it with one regex per line, e.g. your employer, your org slug, teammates'" >&2
  echo "  names, your tracker site, customfield ids, and your home directory path." >&2
  exit 2
fi
pattern=$(grep -v -E '^\s*(#|$)' "$terms" | paste -sd '|' -)
if [ -z "$pattern" ]; then
  echo "publish-check: term list is empty" >&2
  exit 2
fi
targets=("$@")
[ ${#targets[@]} -eq 0 ] && targets=("$root")
hits=$(grep -rn -i -E "$pattern" "${targets[@]}" \
  --exclude-dir=.git --exclude-dir=__pycache__ --exclude='.publish-check-terms' 2>/dev/null)
if [ -n "$hits" ]; then
  echo "$hits"
  echo "publish-check: FAIL ($(printf '%s\n' "$hits" | wc -l | tr -d ' ') hit(s))"
  exit 1
fi
echo "publish-check: clean"
