# Phase 5: Cohorts and attendance

## P5.1 Cohorts
"Your configurations > Create Cohort": CRUD, add members by search or CSV of emails (report unknown ones). Owner-only; usable in own registration configs. A cohort in use cannot be deleted.
**Verify:** Owner-only; CSV with unknown and duplicate emails; in-use delete refused.

## P5.2 Attendance configuration (parallel)
Round-scoped CRUD following the module contract.
**Verify:** Module contract: permissions and date validation.

## P5.3 Marking
Permitted staff mark check-in/check-out per member within the window (`manual_override` opens it). Search by name/register number, bulk check-in. No QR in this release.
Accept: only confirmed members; no duplicates; check_out after check_in.
**Verify:** Non-member, duplicate, outside window and check_out before check_in rejected.

## P5.4 Participant view
Own attendance per round.
**Verify:** Only own records visible.

## Gate
- `python scripts/verify.py --phase 5` passes.
- Manual journey: cohort-restricted round → register → check in and out.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
