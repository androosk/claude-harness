#!/usr/bin/env bash
#
# sync-agents.sh — keep the arch-review subagent prompts consistent across the
# TWO locations that exist for every agent:
#
#   (a) SKILL reference copies : <skill>/agents/<name>.md   '# <name>' header, no frontmatter.
#                                Cited by SKILL.md; what ships in a distributable bundle.
#   (b) REGISTERED definitions : ~/.claude/agents/<name>.md  YAML frontmatter (name/description
#                                /tools). THIS is what the Agent tool actually spawns at runtime.
#
# Only the PROMPT BODY is shared between them; the registered file's frontmatter is
# metadata that lives only in (b). This script syncs bodies, never frontmatter.
#
# Usage:
#   ./sync-agents.sh                 # default: report drift only, change nothing (exit 1 if drift)
#   ./sync-agents.sh --check         # same as default
#   ./sync-agents.sh --from-skill    # push skill bodies  -> registered  (run AFTER installing a new bundle)
#   ./sync-agents.sh --from-registered  # push registered bodies -> skill copies (run AFTER tuning a registered agent)
#
# Safe by design: with no clear direction it only reports. Pick the direction that
# matches what you just edited so you never clobber the newer copy.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SKILL_AGENTS="${SCRIPT_DIR}/agents"
REGISTERED="${HOME}/.claude/agents"

AGENTS=(arch-reviewer arch-verifier complexity-scout subtask-verifier)

MODE="${1:---check}"

# body of a skill copy: drop a leading '# ...' header line, then leading blank lines
skill_body()      { awk 'NR==1 && /^# /{next} {print}' "$1" | awk 'NF{p=1} p'; }
# body of a registered file: everything after the closing '---' of frontmatter, then leading blanks
registered_body() { awk 'NR==1&&$0=="---"{fm=1;next} fm{if($0=="---"){fm=0;b=1;next};next} b{print}' "$1" | awk 'NF{p=1} p'; }
# frontmatter block of a registered file: first '---' through the closing '---', inclusive
frontmatter()     { awk 'NR==1&&$0=="---"{print;fm=1;next} fm{print; if($0=="---")exit}' "$1"; }
# blank-line-insensitive normalization, for comparing two bodies
norm()            { sed '/^[[:space:]]*$/d'; }

drift=0
for a in "${AGENTS[@]}"; do
  sk="${SKILL_AGENTS}/${a}.md"
  rg="${REGISTERED}/${a}.md"

  if [ ! -f "$sk" ]; then echo "  ${a}: MISSING skill copy ($sk) — skipped"; drift=1; continue; fi
  if [ ! -f "$rg" ]; then
    echo "  ${a}: NOT REGISTERED ($rg missing) — registered agents need YAML frontmatter; create it once, then re-run --from-skill"
    drift=1; continue
  fi

  same=0
  if diff -q <(skill_body "$sk" | norm) <(registered_body "$rg" | norm) >/dev/null; then same=1; fi

  case "$MODE" in
    --check)
      if [ "$same" = 1 ]; then echo "  ${a}: in sync ✓"; else echo "  ${a}: DRIFT ✗ (bodies differ)"; drift=1; fi
      ;;
    --from-skill)
      if [ "$same" = 1 ]; then echo "  ${a}: already in sync"; else
        { frontmatter "$rg"; echo; skill_body "$sk"; } > "${rg}.tmp" && mv "${rg}.tmp" "$rg"
        echo "  ${a}: registered <- skill (body updated)"
      fi
      ;;
    --from-registered)
      if [ "$same" = 1 ]; then echo "  ${a}: already in sync"; else
        { echo "# ${a}"; echo; registered_body "$rg"; } > "${sk}.tmp" && mv "${sk}.tmp" "$sk"
        echo "  ${a}: skill copy <- registered (body updated)"
      fi
      ;;
    *)
      echo "Unknown mode: $MODE"; echo "Use --check | --from-skill | --from-registered"; exit 2
      ;;
  esac
done

if [ "$MODE" = "--check" ] && [ "$drift" = 1 ]; then
  echo
  echo "Drift detected. Resolve with:"
  echo "  ./sync-agents.sh --from-skill        (if you just installed/edited the skill bundle)"
  echo "  ./sync-agents.sh --from-registered   (if you just tuned a registered agent in ~/.claude/agents/)"
  exit 1
fi
