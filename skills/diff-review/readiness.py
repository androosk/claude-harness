#!/usr/bin/env python3
"""Deterministic PR-readiness score (N/5) for diff-review — a pure function of the
*verified* finding severities and AC verdicts, so the same review always yields the same
number and the number is fully explainable (unlike a model-mood score).

The model's judgment is spent UPSTREAM — assigning each finding's severity per the rubric
(house rule #7) and each AC's verdict, both adversarially verified. This script does NOT
re-judge; it only gates.

Cap-ladder — readiness doesn't average (an average lets nits dilute a blocker); the score
is the LOWEST tier any finding forces. Nits are optional polish and never lower it.

    H = #BLOCKING + #UNMET-AC      (hard fails — a must-fix before merge)
    S = #SHOULD-FIX + #PARTIAL-AC  (soft fails — real, but not blocking)

    H >= 2            -> 1  far from ready
    H == 1            -> 2  blocked
    H == 0, S >= 3    -> 3  needs work
    H == 0, 1<=S<=2   -> 4  ready after minor fixes
    H == 0, S == 0    -> 5  ready to merge

PARTIAL ACs are SOFT by design: a requirement can be unclear or unachievable within the
ticket's scope, so a half-done AC is "finish this," not a hard fail. CANT-TELL ACs and
scope-drift are NOT scored (the first isn't a failure, the second is ambiguous) — they
stay noted in their own report sections. FOLLOW-UP findings are never passed in. With no
ticket, the AC counts are 0 and the score rests on severities alone.

Label — the label names the cause. When every hard fail is an UNMET AC (no BLOCKING
finding), score 2 reads `unmet AC` and score 1 reads `unmet ACs` instead of `blocked` /
`far from ready`, so a review with no blockers never calls itself blocked. The number is
unchanged.

Why line — the verdict line tallies ACs apart from findings, so a score held down only by
PARTIAL/UNMET ACs reads as "fixes needed" with no finding to fix. Whenever an AC counts
against the score, this also emits a `why_line` naming every scored item by count, and
says outright when no code finding counts. It explains the score, never alters it.

Progress line (re-reviews) — the cap-ladder means one surviving blocker holds the score at
2/5 however much else was fixed, so a score alone hides motion. Given the PRIOR review's
verdict line (--prior) and its round (--prior-round), this also emits a `progress_line`
that puts the prior tallies beside the current ones (AC met and accepted, so a criterion
moving to ACCEPTED doesn't read as a lost MET), names the cap when the score didn't move,
and calls out a rise in blockers. It is a tally, never a grade, and never alters the score.

Usage:
    readiness.py --blocking B --should-fix SF --nit N \
                 [--ac-met M --ac-partial P --ac-unmet U --ac-cant-tell CT --ac-accepted A] \
                 [--prior "<prior Readiness: line>" --prior-round R]
Emits JSON: {score, label, hard, soft, verdict_line, why_line, round, round_marker, progress_line, prior}.
"""
import argparse
import json
import re
import sys

LABELS = {5: "ready to merge", 4: "ready after minor fixes",
          3: "needs work", 2: "blocked", 1: "far from ready"}
AC_LABELS = {2: "unmet AC", 1: "unmet ACs"}


def score_readiness(blocking, should_fix, ac_unmet, ac_partial):
    hard = blocking + ac_unmet
    soft = should_fix + ac_partial
    if hard >= 2:
        score = 1
    elif hard == 1:
        score = 2
    elif soft >= 3:
        score = 3
    elif soft >= 1:
        score = 4
    else:
        score = 5
    return score, hard, soft


def label_for(score, blocking):
    if blocking == 0 and score in AC_LABELS:
        return AC_LABELS[score]
    return LABELS[score]


def tally_str(blocking, should_fix, nit):
    parts = []
    if blocking:
        parts.append(f"{blocking} blocking")
    if should_fix:
        parts.append(f"{should_fix} should-fix")
    if nit:
        parts.append(f"{nit} nit{'s' if nit != 1 else ''}")
    return ", ".join(parts) or "no findings"


def ac_str(met, partial, unmet, cant_tell, accepted=0):
    total = met + partial + unmet + cant_tell + accepted
    if total == 0:
        return ""  # no ticket / AC validation skipped
    extra = []
    if partial:
        extra.append(f"{partial} partial")
    if unmet:
        extra.append(f"{unmet} unmet")
    if accepted:
        extra.append(f"{accepted} accepted")
    if cant_tell:
        extra.append(f"{cant_tell} can't-tell")
    tail = f" ({', '.join(extra)})" if extra else ""
    return f"AC {met}/{total} met{tail}"


_PRIOR_RE = {
    "score": re.compile(r"Readiness:\s*(\d)/5"),
    "blocking": re.compile(r"(\d+)\s+blocking"),
    "should_fix": re.compile(r"(\d+)\s+should-fix"),
    "nit": re.compile(r"(\d+)\s+nits?\b"),
    "ac": re.compile(r"AC\s+(\d+)/(\d+)\s+met"),
    "accepted": re.compile(r"(\d+)\s+accepted"),
}


def parse_prior(line):
    """Tallies from a posted `Readiness:` line. `tally_str` omits zero counts, so an absent
    part means 0; an absent AC clause means the prior review had no ticket."""
    def num(key):
        m = _PRIOR_RE[key].search(line)
        return int(m.group(1)) if m else 0

    ac = _PRIOR_RE["ac"].search(line)
    return {
        "score": num("score") or None,
        "blocking": num("blocking"),
        "should_fix": num("should_fix"),
        "nit": num("nit"),
        "ac_met": int(ac.group(1)) if ac else None,
        "ac_total": int(ac.group(2)) if ac else None,
        "ac_accepted": num("accepted"),
    }


def count_list(*pairs):
    """`(2, "partial AC"), (1, "should-fix finding")` → "2 partial ACs and 1 should-fix finding"; zero counts drop out."""
    parts = [f"{n} {word}{'s' if n != 1 else ''}" for n, word in pairs if n]
    if len(parts) < 2:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def why_line(blocking, should_fix, ac_unmet, ac_partial):
    if not (ac_unmet or ac_partial):
        return None
    items = count_list((blocking, "blocking finding"), (ac_unmet, "unmet AC"),
                       (should_fix, "should-fix finding"), (ac_partial, "partial AC"))
    tail = "" if blocking or should_fix else ". No code finding counts against the score"
    return f"What keeps it from 5/5: {items}{tail}."


def cap_reason(blocking, should_fix, ac_unmet, ac_partial):
    """The items that set the score's tier: the hard fails when there are any, else the soft ones."""
    if blocking or ac_unmet:
        return count_list((blocking, "blocking finding"), (ac_unmet, "unmet AC"))
    return count_list((should_fix, "should-fix finding"), (ac_partial, "partial AC")) or None


def ac_progress(met, total, accepted):
    return f" · AC {met}/{total} met" + (f", {accepted} accepted" if accepted else "")


def progress_line(round_no, prior, score, cap, blocking, should_fix, nit, ac_met, ac_total, ac_accepted):
    was = tally_str(prior["blocking"], prior["should_fix"], prior["nit"])
    if prior["ac_met"] is not None:
        was += ac_progress(prior["ac_met"], prior["ac_total"], prior["ac_accepted"])
    now = tally_str(blocking, should_fix, nit)
    if ac_total:
        now += ac_progress(ac_met, ac_total, ac_accepted)
        if prior["ac_met"] is None:
            now += " (first check)"
    elif prior["ac_met"] is not None:
        now += " · AC not checked this run"
    line = f"Round {round_no} · was {was} → now {now}"
    if blocking > prior["blocking"]:
        line += f" · blockers rose {prior['blocking']}→{blocking}"
    if prior["score"] is None:
        return line
    if score == prior["score"]:
        if was == now:
            line += " · no change"
        else:
            line += (f" · score unchanged, still held at {score}/5 by {cap}" if cap
                     else " · score unchanged")
    else:
        line += f" · score {prior['score']}/5 → {score}/5"
    return line


def main():
    ap = argparse.ArgumentParser(description="Deterministic diff-review readiness score.")
    ap.add_argument("--blocking", type=int, default=0)
    ap.add_argument("--should-fix", type=int, default=0)
    ap.add_argument("--nit", type=int, default=0)
    ap.add_argument("--ac-met", type=int, default=0)
    ap.add_argument("--ac-partial", type=int, default=0)
    ap.add_argument("--ac-unmet", type=int, default=0)
    ap.add_argument("--ac-cant-tell", type=int, default=0)
    ap.add_argument("--ac-accepted", type=int, default=0,
                    help="PARTIAL/UNMET ACs the review VERIFIED are by-design or a sanctioned dependency — excluded from the score, like cant-tell")
    ap.add_argument("--prior", default=None,
                    help="the prior posted review's `Readiness:` line, verbatim — enables the progress line")
    ap.add_argument("--prior-round", type=int, default=None,
                    help="the prior review's round from its <!-- dr-round:n --> marker (default 1 when --prior is given)")
    a = ap.parse_args()

    score, hard, soft = score_readiness(a.blocking, a.should_fix, a.ac_unmet, a.ac_partial)
    label = label_for(score, a.blocking)
    tally = tally_str(a.blocking, a.should_fix, a.nit)
    ac = ac_str(a.ac_met, a.ac_partial, a.ac_unmet, a.ac_cant_tell, a.ac_accepted)
    verdict = f"Readiness: {score}/5 — {label} · {tally}" + (f" · {ac}" if ac else "")

    prior = parse_prior(a.prior) if a.prior else None
    round_no = ((a.prior_round or 1) + 1) if prior else 1
    ac_total = a.ac_met + a.ac_partial + a.ac_unmet + a.ac_cant_tell + a.ac_accepted
    cap = cap_reason(a.blocking, a.should_fix, a.ac_unmet, a.ac_partial)
    progress = (progress_line(round_no, prior, score, cap, a.blocking, a.should_fix, a.nit,
                              a.ac_met, ac_total, a.ac_accepted) if prior else None)

    print(json.dumps({"score": score, "label": label, "hard": hard,
                      "soft": soft, "verdict_line": verdict,
                      "why_line": why_line(a.blocking, a.should_fix, a.ac_unmet, a.ac_partial),
                      "round": round_no, "round_marker": f"<!-- dr-round:{round_no} -->",
                      "progress_line": progress, "prior": prior}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
