# Progress

## Current (overwrite)
Task: P0.2 Test harness
Done so far: Added `tests/` packages in all five apps, profile/event/round/delegate factories, and factory tests.
Next step: Commit P0.2 and begin P0.3.
Uncommitted or broken: P0.1 browser signup check remains unverified as noted below.

## Tasks

### Phase 0
- [x] P0.1 Settings and secrets
- [x] P0.2 Test harness
- [ ] P0.3 Lock down identity views
- [ ] P0.4 Lock down APIs (`provision/apiView.py`)
- [ ] P0.5 Scope every object lookup
- [ ] Phase 0 gate

### Phase 1
- [ ] P1.1 Central policy
- [ ] P1.2 Known bugs
- [ ] P1.3 Lifecycle and validation
- [ ] P1.4 Module registry
- [ ] P1.5 SQLite, Celery, notifications
- [ ] Phase 1 gate

### Phase 2
- [ ] P2.1 Models
- [ ] P2.2 Discovery and event page
- [ ] P2.3 Eligibility service
- [ ] P2.4 Individual registration
- [ ] P2.5 Team request and invites
- [ ] P2.6 Accept, decline, convert
- [ ] P2.7 Mail and expiry
- [ ] P2.8 Participant screens
- [ ] P2.9 Organizer view
- [ ] Phase 2 gate

### Phase 3
- [ ] P3.1 Upload service
- [ ] P3.2 Participant submissions
- [ ] P3.3 Organizer and juror access
- [ ] P3.4 Support files (parallel)
- [ ] Phase 3 gate

### Phase 4
- [ ] P4.1 Models
- [ ] P4.2 Juror workspace
- [ ] P4.3 Ranking
- [ ] P4.4 Advancement and publishing
- [ ] P4.5 Participant results
- [ ] Phase 4 gate

### Phase 5
- [ ] P5.1 Cohorts
- [ ] P5.2 Attendance configuration (parallel)
- [ ] P5.3 Marking
- [ ] P5.4 Participant view
- [ ] Phase 5 gate

### Phase 6
- [ ] P6.1 Reports
- [ ] P6.2 Notifications
- [ ] P6.3 Audit
- [ ] P6.4 Dashboards
- [ ] P6.5 Achievements — BLOCKED
- [ ] Phase 6 gate

### Phase 7
- [ ] P7.1 Production setup
- [ ] P7.2 Data safety
- [ ] P7.3 Observability
- [ ] P7.4 Mail capacity
- [ ] P7.5 Load test
- [ ] P7.6 Release check
- [ ] Phase 7 gate

## Log (newest first)
- P0.2: Replaced empty app `tests.py` stubs with per-app test packages; added user profile, event, round, and delegate factories.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test` — 2 tests passed, 2 found.
- Open item: P0.1 browser signup check remains unverified because no browser tool is available.
- P0.1: Added env-driven Django security settings, `.env.example`, `seed_initial_data`, Redis requirement, and untracked SQLite DB.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P01Settings` — 2 tests passed; `DJANGO_DEBUG=true ../bin/python manage.py seed_initial_data` — success; `DJANGO_DEBUG=true ../bin/python manage.py check` — no issues.
- Browser signup check was unavailable because this session has no browser tool; automated setting checks passed.
