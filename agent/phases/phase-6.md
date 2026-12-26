# Phase 6: Visibility

## P6.1 Reports
Event Registrations, Participant Attendance, Jury Evaluation Sheets, File Submissions: filter by track/round/department, paginate, CSV export (escape cells starting with = + - @), print stylesheet. Each gated by its report code. Pending requests excluded from totals.
**Verify:** Rows match fixtures; pending excluded; `=1+1` is escaped in CSV; no report code → 403.

## P6.2 Notifications
Bell count, list, mark read, using Notification rows from Phase 1.
**Verify:** Cannot read or mark another user's notification.

## P6.3 Audit
Explicit `audit.record()` calls in services: access changes, config delete, registration changes, score submit, advancement, publish. No blanket post_save signals. Read-only view for creator.
**Verify:** Each listed action writes exactly one entry.

## P6.4 Dashboards
Real figures for participant, organizer and event dashboards with efficient queries.
**Verify:** Figures match fixtures; `assertNumQueries` does not grow with row count.

## P6.5 Achievements — BLOCKED
Awaiting the owner's rule for points, rank and awards. Until then hide the Achievements link and points/rank cards. Do not invent a formula.
Release scope includes this, so it must be decided before launch.
**Verify:** Hidden until decided.

## Gate
- `python scripts/verify.py --phase 6` passes.
- Manual journey: open each report, export, check audit entries.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
