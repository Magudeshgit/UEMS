# Phase 2: Registration and teams (PLAN §4-5)

## P2.1 Models
RegistrationRequest, RegistrationInvite, RegistrationMember and constraints.
**Verify:** Constraint tests: duplicate (round,user) and (request,email) raise IntegrityError.

## P2.2 Discovery and event page
Published events list (Upcoming), search by tag/date, event page with rounds and a register button showing the exact reason when unavailable.
**Verify:** Draft events are 404 to the public; each unavailable reason is shown.

## P2.3 Eligibility service
`eligibility(user_or_email, round)`: window, profile type flags, RegistrationScopeMap (department/year), cohort restriction (overrides department/year), already registered, required support-file acknowledgement (hook; Phase 3).
Rule to keep: no scope rows for an allowed category means all of that category.
Accept: table-driven tests.
**Verify:** Table test: each user type, department/year, cohort override, window edges.

## P2.4 Individual registration
In one transaction: recheck eligibility and seats, create Registration + RegistrationMember. `max_participants` counts registrations (a team = 1 seat).
Accept: concurrent attempts on the last seat give exactly one success.
**Verify:** `TransactionTestCase` with a file-based test DB and threads: one seat, many attempts, exactly one row.

## P2.5 Team request and invites
Leader submits team name and member emails within team size limits → PENDING request. No Team, Registration or seat yet. Invite links are signed; unregistered invitees sign up first and the verified email must match. Do NOT use UserInvitation / `handle_invited_user_signup` (it grants the organizer group). Show the leader that the seat is not reserved.
Leader can revoke/replace invites or cancel while PENDING and the window is open.
**Verify:** Request creates no Team or Registration and uses no seat; size limits enforced; wrong email cannot accept.

## P2.6 Accept, decline, convert
Accept checks the member's eligibility. When every non-revoked invite is ACCEPTED and size is valid, in one transaction: recheck window, eligibility of all, seats and one-team-per-round, then create Team, MemberMap, Registration, RegistrationMember rows; mark CONVERTED. A member who joins one confirmed team has other pending invites for that round declined. If seats are full: stay PENDING, tell the leader; the leader can retry if a seat frees before close. A declined invite must be replaced or revoked first.
Accept: two teams finishing together for one seat → one confirmed.
**Verify:** All accept → one Registration; declined, full, expired and already-registered cases create none. Browser: two accounts complete a team.

## P2.7 Mail and expiry
Leader: submitted (pending), each accept/decline, confirmed, full, 24 h before close, expired. Members: invite, confirmed. Beat job expires PENDING requests at registration_end.
**Verify:** Assert recipients per event; expiry job run twice sends once.

## P2.8 Participant screens
Replace mock dashboard: Registrations (confirmed and pending, clearly distinct), Teams (member status), invites inbox, cancel own registration before close (leader for teams; frees seat).
**Verify:** User sees only own items; pending is labelled; non-leader cannot cancel.

## P2.9 Organizer view
Registration list per round with pending requests shown separately and excluded from counts.
**Verify:** Pending excluded from counts; no permission → 403.

## Gate
- `python scripts/verify.py --phase 2` passes.
- Manual journey: publish → individual and team registration → organizer list.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
