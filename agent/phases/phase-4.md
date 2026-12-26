# Phase 4: Evaluation and results

## P4.1 Models
Evaluation, EvaluationScore. Template criteria lock once any score exists. A panel needs a template before scoring.
**Verify:** Criteria cannot change after a score; score above max rejected.

## P4.2 Juror workspace
New "Judging" area for any user assigned to a panel: assigned rounds, confirmed eligible registrations, their submissions, score form, draft/submit, progress. Only inside the judging window (`manual_override` opens it). Jurors must not receive the organizer group.
Accept: juror sees only own panels and own scores.
**Verify:** Outside window and unassigned registration rejected; juror cannot read others' scores.

## P4.3 Ranking
Juror total = 100 × Σ(score/max_score × weightage) / Σweightage. Registration score = mean of SUBMITTED evaluations across the round's panels. Ties share a rank. Show juror count and flag incomplete ones.
Accept: hand-computed fixtures match.
**Verify:** Hand-worked example: two criteria, two jurors, a tie, one draft ignored.

## P4.4 Advancement and publishing
Creator sets QUALIFIED / ELIMINATED (top-N helper), records `attested_member`, publishes the round. Publishing notifies participants; unpublish is audited. Rounds without a jury panel can still be decided manually.
Accept: next progressive round opens only to QUALIFIED; nothing leaks before publish.
**Verify:** Nothing visible before publish; only QUALIFIED reach next round; delegate cannot publish.

## P4.5 Participant results
Status per round on the dashboard; scores hidden unless a later decision says otherwise.
**Verify:** Participant pages contain status but no scores.

## Gate
- `python scripts/verify.py --phase 4` passes.
- Manual journey: submit → two jurors score → shortlist → publish → next round.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
