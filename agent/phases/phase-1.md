# Phase 1: Foundations (PLAN §3-6)

## P1.1 Central policy
`identity/policy.py` with a code catalogue; replace PermissionService string matching and decorators; align permission screen field names with stored codes; data migration for existing rows. `delegate_permission` passes a nonexistent `round=` field: fix.
Accept: test matrix of creator / delegate per code / stranger.
**Verify:** Matrix test: creator, delegate with each code, delegate without it, stranger, anonymous. A code for one round grants nothing on another.

## P1.2 Known bugs
TeamConfiguration queries use `event=event`; evaluation template list checks jury_panel (not teamconfiguration); broken `__str__` in Registration, AccessControlMap, SupportFile, AttendanceConfiguration; unrendered `registration_capacity` tag in event_dashboard; creator shown as "Delegate" scope; round coverage badges disagreeing with lists; hard-coded dashboard stats (compute or hide).
Accept: every existing sidebar page renders for creator and delegate.
**Verify:** GET every organizer and participant URL as creator and delegate: 200, no `{{` or `{%` in the HTML.

## P1.3 Lifecycle and validation
Event status + publish action; Django Forms for event, round and all configs (date order, containment, team min<=max, positive sizes); read-only rule for completed events; block destructive edits once participant data exists. File submission and criteria edits must update rows in place, not delete and recreate. Default registration config shows as "not set up" until its window is edited.
Accept: each rule has a failing-input test.
**Verify:** Each rule: one accepted and one rejected input. Editing a file config or template keeps existing row IDs.

## P1.4 Module registry
`provision/modules.py`; drive sidebar and round coverage from it.
**Verify:** Sidebar and coverage list every registry entry; a round without a module shows no error.

## P1.5 SQLite, Celery, notifications
SQLite OPTIONS: `transaction_mode="IMMEDIATE"`, `timeout=20`, `init_command` enabling WAL. (`select_for_update` does nothing on SQLite; this setting serialises writers.) Celery app with Redis and beat. `notify(user_or_email, template, context, dedupe_key)`: writes Notification and EmailLog, sends via task with retry and configurable rate limit. Move all existing mail (verification, invites, jury) onto it. Fix invite/verification token expiry: verification 24 h, invites 7 days.
Accept: SMTP failure does not fail the request; retried; no duplicate send.
**Verify:** Mail with a failing backend: request succeeds, EmailLog records retry; same dedupe_key sends once; rollback sends nothing.

## Gate
- `python scripts/verify.py --phase 1` passes.
- Manual journey: create event → configure every module → delegate → delegate edits one.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
