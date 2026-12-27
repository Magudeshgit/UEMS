# Phase 8: Repair broken journeys
Function first; use existing styling where DESIGN.md components do not exist yet.

## P8.1 Secrets hygiene
`.env.example` gets blank placeholders only. Confirm `git log -p` holds no live credential; report to owner (owner rotates keys and SECRET_KEY). Untrack `__pycache__`.
**Verify:** `git ls-files | grep pycache` is empty; example file has no values for KEY, SECRET, PASS.

## P8.2 Team registration
Individual registration service refuses rounds with a team configuration. Event page shows team form (name, member emails, size limits) for those rounds. Leader can see status, revoke and replace invites, cancel. Invitee can accept or decline from email and dashboard.
**Verify:** `test_phase8` team tests; two browser accounts complete a team.

## P8.3 Submissions
HTML screens: participant upload/replace with progress, rules and deadline; organizer and juror lists with download and missing files. Keep JSON views only as helpers for these screens.
**Verify:** upload journey in browser against the real bucket (owner supplies keys).

## P8.4 Support files
HTML screens: library, attach to round, participant download and acknowledge before registering.
**Verify:** restricted round journey by clicking.

## P8.5 Navigation and feedback
Real pages for Upcoming, Registrations, Teams; Profile page (view/edit basic details); remove Settings. Link organizer submission list. Confirmation notification and mail for individual registration. Styled errors and 404 instead of plain text.
**Verify:** `test_phase8` navigation tests; ui_check reports no dead links.

## Gate
`python agent/scripts/verify.py --phase 8`, ui_check, independent review, owner completes team and submission journeys.
