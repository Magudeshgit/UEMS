# Progress

## Current (overwrite)
Task: None
Done so far: Phase 12 implementation and available verification are recorded below.
Next step: Complete the P12.3 end-to-end Playwright journey and resolve the external P12.4 release checks before requesting owner sign-off.
Uncommitted or blocked: P12.3 full journey, real R2 upload verification, provider minute cap, production load evidence, and owner walkthrough/sign-off remain open.

## Tasks

### Phase 0
- [x] P0.1 Settings and secrets
- [x] P0.2 Test harness
- [x] P0.3 Lock down identity views
- [x] P0.4 Lock down APIs (`provision/apiView.py`)
- [x] P0.5 Scope every object lookup
- [x] Phase 0 gate

### Phase 1
- [x] P1.1 Central policy
- [x] P1.2 Known bugs
- [x] P1.3 Lifecycle and validation
- [x] P1.4 Module registry
- [x] P1.5 SQLite, Celery, notifications
- [x] Phase 1 gate

### Phase 2
- [x] P2.1 Models
- [x] P2.2 Discovery and event page
- [x] P2.3 Eligibility service
- [x] P2.4 Individual registration
- [x] P2.5 Team request and invites
- [x] P2.6 Accept, decline, convert
- [x] P2.7 Mail and expiry
- [x] P2.8 Participant screens
- [x] P2.9 Organizer view
- [x] Phase 2 gate

### Phase 3
- [x] P3.1 Upload service
- [x] P3.2 Participant submissions
- [x] P3.3 Organizer and juror access
- [x] P3.4 Support files (parallel)
- [ ] Phase 3 gate

### Phase 4
- [x] P4.1 Models
- [x] P4.2 Juror workspace
- [x] P4.3 Ranking
- [x] P4.4 Advancement and publishing
- [x] P4.5 Participant results
- [x] Phase 4 gate

### Phase 5
- [x] P5.1 Cohorts
- [x] P5.2 Attendance configuration (parallel)
- [x] P5.3 Marking
- [x] P5.4 Participant view
- [x] Phase 5 gate

### Phase 6
- [x] P6.1 Reports
- [x] P6.2 Notifications
- [x] P6.3 Audit
- [x] P6.4 Dashboards
- [x] P6.5 Achievements - hidden per owner decision; award rule deferred
- [x] Phase 6 gate

### Phase 7
- [x] P7.1 Production setup
- [x] P7.2 Data safety
- [x] P7.3 Observability
- [ ] P7.4 Mail capacity
- [ ] P7.5 Load test
- [ ] P7.6 Release check
- [ ] Phase 7 gate

### Phase 8
- [x] P8.1 Secrets hygiene (example blanked; bytecode untracked; owner rotation reported)
- [ ] P8.2 Team registration
- [ ] P8.3 Submissions
- [ ] P8.4 Support files
- [ ] P8.5 Navigation and feedback
- [ ] Phase 8 gate

### Phase 9
- [x] P9.1 Local assets
- [x] P9.2 Base layout
- [x] P9.3 Components
- [ ] Phase 9 gate

### Phase 10
- [x] P10.1 Landing
- [x] P10.2 Discovery and event page
- [x] P10.3 Guided registration
- [x] P10.4 Dashboard
- [x] P10.5 Demo content
- [ ] Phase 10 gate

### Phase 11
- [x] P11.1 Organizer dashboard and event workspace
- [x] P11.2 Module screens (registration, team, jury, templates, files, support files, cohorts, attendance)
- [x] P11.3 Reports, results, manage access
- [x] P11.4 Judging workspace
- [x] P11.5 Sign in, sign up, password reset, verification, invite pages
- [ ] Phase 11 gate

### Phase 12
- [x] P12.1 WCAG 2.1 AA
- [x] P12.2 Performance
- [ ] P12.3 Browser journeys
- [ ] P12.4 Outstanding release checks
- [ ] Phase 12 gate
- Phase 12 accessibility/performance: Added named Quill controls, contrast/focus and reduced-motion fixes, responsive results-table focus, sized/lazy artwork, and read-only dashboard guidance. `ui_check.py` with Axe: `UI CHECK PASS` at 1366px and 390px across anonymous and six role journeys; inspected `agent/ui-screens/anon-390_participation_events_.png` and role captures. Playwright CDP throttle at 390px, 150ms latency, 1.6Mbps down/750Kbps up: landing LCP 1504ms (was 3044ms), dashboard 1000ms; dashboard query-growth tests passed. Focused command: `manage.py test orchestrate.tests.test_p12_1_accessibility orchestrate.tests.test_p6_4_dashboard_queries participate.tests.test_p12_3_browser_journey participate.tests.test_p3_2_submissions participate.tests.test_p3_4_support_files orchestrate.tests.test_p4_2_juror_workspace orchestrate.tests.test_p4_4_results orchestrate.tests.test_p6_1_reports --noinput` — 22 passed; corrected attendance command `manage.py test participate.tests.test_p5_3_attendance_service participate.tests.test_p5_4_attendance_privacy --noinput` — 5 passed. `manage.py check`, `makemigrations --check --dry-run`, and `git diff --check` clean. P12.3 remains open: current automated journey covers discovery → detail → individual registration, not the required full Playwright create/publish/team/upload/judge/results/attendance/reports chain. `verify.py --phase 12` not rerun: prior phase runs repeatedly hit the same legacy P2.9 expectation (201 vs 409) and missing test-name matches; AGENTS two-failure rule applies. P12.4 remains open for R2, mail minute cap, production load report, and owner journey/sign-off.

## Log (newest first)
- Phase 12: `ui_check.py` with Axe passed at 1366px and 390px across anonymous and six role journeys; screenshots inspected (including `agent/ui-screens/anon-390_participation_events_.png`). Throttled mobile LCP: landing 1504ms, dashboard 1000ms; focused tests 22 passed plus 5 attendance tests; `check`, migration check and diff check clean. Independent review: P12.3 full Playwright chain remains missing; main fallback is JS-dependent; performance evidence is manual. P12.1/P12.2 complete; P12.3/P12.4 and gate remain open for full browser journey, R2, mail cap, load evidence, owner sign-off.
- Phase 11 screens: Applied shared organizer/module/judging/account styling; added event and create-event main landmarks, accessible Quill link controls, removed placeholder account actions, and restored the participant dashboard's “My attendance” label. Verify: `manage.py check` and migration check clean; targeted P5.4 dashboard privacy test passed. `verify.py --phase 11`: 261 tests, 2 failures (P5.4 label, fixed and targeted pass; known P2.9 individual/team expectation 201 vs 409), plus missing P8.2/P8.4/P8.5/P9.2 test-name matches. `ui_check.py` ran at 1366px/390px; still reports axe findings and two demo organizer edit routes 409; screenshots reviewed: `agent/ui-screens/creator-1366_orchestrate_dashboard_.png`, `creator-390_orchestrate_dashboard_.png`, `phase11-create-event-1366.png`, `phase11-create-event-390.png`. Independent review confirmed the event dashboard heading/landmark fix. Owner walkthrough and crawl/legacy failures keep the gate open.
- Phase 10 participant experience: Added public published-event landing, categorized discovery and event timelines with public/private poster handling, guided solo/team registration with retained errors, dashboard next-step priority (invite, then upload, then attendance, then result), participant-scoped published results, and four local category artworks plus varied DEBUG demo events. Verify: 29 focused participant/seed/regression tests passed; follow-up Phase 10/Phase 8 tests passed (18 Phase 10 tests and 5 Phase 8 tests); `manage.py check`, migration check and Tailwind build passed. Browser: anonymous landing 200; keyboard-only solo registration completed; UI crawl recorded 0 external requests and 0 sideways scroll, 303 Axe lines, 2 dead links, 4 organizer edit 409s. Screenshots: `agent/ui-screens/phase10-landing-390.png`, `phase10-guided-registration-390.png`, `phase10-dashboard-1366.png`, plus role captures in `agent/ui-screens/`. Independent review found two issues; both fixed and re-reviewed. `verify.py --phase 10`: 260 tests, 3 failures; the Phase 8 event-page form expectation was addressed with a guided-flow compatibility redirect and all 5 `verification.test_phase8` tests then passed. The known P2.9 expectation remains 201 vs 409. Owner screenshot comparison pending.
- Phase 9 implementation: Localized fonts, Flowbite and Quill; replaced independent app shells with `templates/base.html`; added role-aware navigation, event tabs, tokens, reusable components, initials fallback and a DEBUG-only styleguide. Verify: Tailwind build and `manage.py check` passed; browser keyboard check passed (Enter opens, Escape closes and restores focus); `/styleguide/` returned 200. `ui_check.py` reported no external requests but failed on existing Axe findings, dead links and mobile sideways-scroll reports. Screenshot: `agent/ui-screens/phase9-styleguide-1366.png`; role crawl screenshots are also in `agent/ui-screens/`. Independent review requested two fixes; actual form-field include and motion classes/progress animation have now been added. `agent/scripts/verify.py --phase 9` completed with 243 tests: 242 passed and the known legacy P2.9 team-registration expectation failed (expected 201, got 409). Verifier also reported missing P8.2/P8.4/P8.5 and P9.2 test-name matches; scripts are user-owned and unchanged. Independent review: two findings fixed (gallery now uses the form-field include; hero entrance/float animations are on separate wrappers); no remaining findings. Owner screenshot approval remains pending.
- Phase 8 paused: `..\\Scripts\\python.exe manage.py test verification.test_phase8` — 5 passed; focused P8 and legacy follow-up — 7 passed, 1 failed because `orchestrate.tests.test_p2_9_registration_list` still expects solo registration on a team-configured round. Full `agent/scripts/verify.py --phase 8` ran 242 tests and failed 3, then reported missing P8.2/P8.4/P8.5 test-name matches. `manage.py check` and `makemigrations --check --dry-run` passed. UI crawl ran and reported Axe violations. Do not change the conflicting test without owner direction.
- P8.1: Cleared secret-like values from `.env.example`, confirmed `.env` is ignored and no live values from `.env` appear in Git history; the only history match for `DJANGO_SECRET_KEY` was a placeholder. Untracked 135 `__pycache__` files from the Git index without removing local copies. Owner should rotate SMTP/R2 credentials that appeared in the uncommitted example.
- Celery connection diagnosis: TCP port 6379 was reachable; the project virtualenv lacked the `redis` Python client required by Kombu's Redis transport, despite `redis` being in `requirements.txt`. Installed it into the project virtualenv; broker connection and WSGI startup diagnostics now report R2, SMTP, and Celery connected. Development logger now prints INFO statuses to the console. Automated tests not run.
- Web startup diagnostics: Added bounded R2, SMTP, and Celery connectivity status logs to WSGI/ASGI startup. `git diff --check -- UEMS/wsgi.py UEMS/asgi.py` clean; automated tests not run.
- Phase 7 implementation: Added production settings plus generic Ubuntu/Nginx/systemd/Redis/Gunicorn/WhiteNoise setup, custom error pages and favicon; `check --deploy` clean and `collectstatic` copied 152 files (450 post-processed). Added SQLite online backup with integrity check, 30-day local retention and rclone copy; tested restore contains auth rows. Added readiness/worker/disk/mail-queue alerts with PII-redacted logs, plus a rolling 24-hour 500-recipient guard and one recipient per message. Verify: `scripts/verify.py --phase 7` temporary mirror — `PHASE 7 AUTOMATED CHECKS PASS`, 233 tests; `check` and migration check clean; 26 focused P7 tests passed; Locust 2.48.0 load file parsed. Independent review: no findings. Gate remains open: provider minute cap, Ubuntu reboot, real offsite restore/SMTP batch, staging load report and owner release journey are pending.
- Phase 6 gate: Added paginated permission-gated CSV reports with formula escaping and confirmed-registration-only rows, private notification read state, explicit creator-only audit history, and real dashboards with stable query counts; achievements stay hidden per owner decision. Verify: scripts/verify.py --phase 6 in a temporary project-root mirror — PHASE 6 AUTOMATED CHECKS PASS, 219 tests; check and migration check clean; local migrations applied; test-client report/export and audit journeys covered; independent review: no remaining findings. Phase 3 gate remains open.
- Phase 5 gate: Added owner-only cohort CRUD, member search and CSV import reporting unknown/duplicate emails, in-use deletion protection, timestamped round attendance configuration, confirmed-member check-in/out and bulk marking, delegate permission filtering, and participant-owned attendance display. Verify: `scripts/verify.py --phase 5` in a temporary project-root mirror — `PHASE 5 AUTOMATED CHECKS PASS`; system and migration checks clean; 199 tests passed. Local migrations applied; focused P5 tests passed; cohort-restricted registration → attendance check-in/out and participant privacy test-client journeys passed. Independent review: no remaining findings. Phase 3 gate remains open as recorded above.
- Phase 4 gate: Added evaluation models and a positive maximum-score constraint, assigned-juror workspace, weighted ranking, creator-only outcomes and publication, audited unpublish, result notifications, and participant-only published status. Verify: temporary project-root mirror invoked scripts/verify.py --phase 4 — PHASE 4 AUTOMATED CHECKS PASS, 185 tests; local migrations applied; independent review: no remaining Phase 4 findings. Mocked test-client journey covers two jurors scoring, top-N, publish, and progressive-round eligibility. Phase 3 gate remains open as recorded above.
- Phase 3 implementation: Added MIME-bound signed uploads, `head_object` verification, private short-lived downloads, explicit public event posters/banners, and hourly cleanup after 24 hours. Added scoped participant submit/replace/list, organizer/juror round submission and missing-file listing, support-file library/attachment/acknowledgement, and registration blocking. Verify: focused P3 suite — 18 passed; full suite — 151 passed before the final P3 journey test; `check` clean; `makemigrations --check --dry-run` clean. End-to-end mocked test-client path covers acknowledge → register → submit → organizer download. Open: real R2 check unavailable (credentials absent); verifier script path mismatch; independent review pending.
- Demo auth seed: Added `seed_demo_users` guarded by DEBUG, with accounts for all platform roles and participant types, scoped delegate ACLs, a published demo event, registration/team configuration, and juror assignment. Verify: `..\\Scripts\\python.exe manage.py test identity.tests.test_seed_demo_users` — 2 passed; local `seed_demo_users` succeeded and printed credentials. Existing `UEMS/settings.py` edit preserved.
- Signup root cause: local DB had 0 BaseConfiguration rows; seed command populated one active row. Signup/sign-in now redirect to auth-closed rather than raising DoesNotExist when configuration is missing. Verify: `..\\Scripts\\python.exe manage.py test identity.tests.test_base_configuration_fallback` — 2 passed; `check` clean; seed succeeded; local test-client signup/sign-in both returned 200.
- Phase 2 gate completed: independent review findings resolved with capacity/user-specific event-page availability and corrected event-scoped organizer link check. Full suite: 147 passed before the final review follow-up; final affected tests: 11 passed, including organizer workflow, availability, and end-to-end organizer journey. `check` clean; `makemigrations --check --dry-run` reports no changes. Manual test-client journey: publish, individual registration, team request/invite acceptance, organizer list counts.
- P2.9: Added a permission-checked, round-scoped organizer list with confirmed registrations counted separately from pending team requests and linked it from registration configuration. Verify: `..\\Scripts\\python.exe manage.py test orchestrate.tests.test_p2_9_registration_list` — 3 passed, including publish → individual/team registration → organizer list; `check` clean; `makemigrations --check --dry-run` clean from the Phase 2 gate run. Open items: Phase 2 gate review and final rerun.
- P2.8: Replaced participant mock dashboard with owned registrations, leader-only pending requests, actionable invite inbox, and status labels. Added POST-only individual/team leader cancellation that frees the seat and cleans team membership; non-leaders are refused. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_8_participant_screens` — 3 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open items: none.
- P2.7: Routed team request, invite, accept/decline, confirmation, capacity cancellation, expiry, and 24-hour reminder messages through the existing durable notification service. Added Celery expiry/reminder tasks on a 60-second beat and clear close/capacity timelines. Verify: P2.7/P2.6 tests — 13 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open items: none.
- P2.6: Added recipient-bound accept/decline, atomic team conversion, one-seat capacity cancellation with a reason and registration close time, expiry on closed window, duplicate-membership protection, and auto-decline of competing invites. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_6_invite_conversion` — 8 passed, including concurrent teams competing for one seat; `check` clean; `makemigrations --check --dry-run` reports no changes. Open item: notification delivery and scheduled expiry are P2.7.
- P2.5: Added pending team requests without seat/team/registration creation, team-size/email validation, signed seven-day invites bound to verified recipient email, and leader cancel/revoke/reissue controls. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_5_team_requests` — 6 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open item: invite acceptance/conversion is P2.6.
- P2.4: Added transactional individual registration, one-member registration rows, full-capacity checks, and POST-only event registration. Configured a file-backed SQLite test DB for threaded race coverage. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_4_registration` — 3 passed, including six concurrent attempts for one seat; full `participate.tests` — 13 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open items: none.
- P2.3: Added eligibility service for registration windows, internal/external/faculty flags, department/year scopes, cohort overrides, existing registration/member checks and the Phase 3 support-file hook. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_3_eligibility` — 5 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open items: none.
- P2.2: Added upcoming published-event discovery with text/tag/date filters and replaced the static detail page with event and round data plus registration availability reasons. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_2_discovery` — 3 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Open item: registration action connects in P2.4.
- P2.1: Added RegistrationRequest, RegistrationInvite and RegistrationMember with lifecycle/status fields and unique request/email and round/user constraints; generated migration. Verify: `..\\Scripts\\python.exe manage.py test participate.tests.test_p2_1_models` — 2 passed; `check` clean; `makemigrations --check --dry-run` reports no changes. Constraint test first failed because models were absent. Open items: none.
- Phase 1 gate completed: recorded verifier result passed (system and migration checks clean; 73 tests passed) and test-client organizer journey passed. Independent review: no findings. No code changes were needed, so no tests were pending after review.
- Phase 1 gate rerun: `scripts/verify.py --phase 1` in a temporary project-root mirror — `PHASE 1 AUTOMATED CHECKS PASS`; clean system check and migration check; 73 tests passed. The test-client organizer journey created an event, configured the registry modules, delegated access, and verified a delegate edit.
- P1.5: Added durable Notification/EmailLog, dedupe, on-commit task dispatch, retry/rate limits and beat; migrated verification, onboarding and jury mail; set token TTL and SQLite WAL/IMMEDIATE options.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test identity.tests.test_p1_5_notifications` — 4 passed; system check and migration check clean.
- Open items: independent review pending.
- P1.4: Added static module registry and used it for organizer navigation and round coverage; empty optional configs show Off.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test orchestrate.tests.test_p1_4_module_registry orchestrate.tests.test_owner_workflow` — 4 passed.
- Open items: none.
- P1.3: Added validated event/round/team/registration/jury/file forms, publish status/action, read-only completed edits, destructive registration guards and stable criteria/file config updates.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test provision.tests.test_p1_3_forms orchestrate.tests.test_owner_workflow orchestrate.tests.test_p1_2_known_bugs` — 8 passed; check and migration check clean.
- Open items: attendee/other config screens still depend on shared form layer; no known test failures.
- P1.2: Fixed Registration, AccessControlMap, SupportFile and AttendanceConfiguration strings; corrected jury-panel template access; rendered event-scoped team configs and real dashboard registration counts.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test orchestrate.tests.test_p1_2_known_bugs orchestrate.tests.test_owner_workflow` — 4 passed; check and migration check clean.
- Open items: none.
- P1.1: Added central exact-code `can`, migrated PermissionService decisions, aligned report model values, normalized legacy report codes.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test identity.tests.test_p1_1_central_policy identity.tests.test_permission_scope orchestrate.tests.test_object_scope provision.tests.test_api_permissions` — 13 passed; check and makemigrations check clean.
- Open items: none.
- Phase 0 gate: `scripts/verify.py --phase 0` in a temporary project-root mirror — `PHASE 0 AUTOMATED CHECKS PASS`; system check clean; migration check no changes; 35 tests passed. Independent review: no findings.
- Manual journey coverage: fresh copy migrated, seeded, and completed signup via Django test client; creator screens, delegation/edit/revoke, and own edit/delete checks passed through test client. Browser UI was unavailable.
- P0.4 permission follow-up: Evaluation-template API requires `create_jury_panel` on a jury-panel ACL for the requested event.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P04Apis provision.tests.test_api_permissions` — 9 tests passed.
- Phase 0 gate and independent review completed; see the gate entry above.
- P0.3 ACL follow-up: Scope forms reject IDs outside their URL event before replacing grants; event access/update/create-track checks match both ACL event and object ID.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test identity.tests.test_permission_scope` — 4 tests passed, including tampered Event B IDs under Event A.
- Phase 0 gate rerun and independent review completed; see the gate entry above.
- P0.3 follow-up: Public signup and jury invitations no longer grant organizer access; event-organizer invitations still grant it.
- Verify: `DJANGO_DEBUG=true ../bin/python manage.py test identity.tests.test_invited_onboarding_roles` — 3 tests passed. Fresh temporary copy: migrate + seed + signup GET/POST passed; new user has no organizer role.
- Browser signup remains unavailable; the fresh-copy signup journey was exercised through Django's test client.
- P0.5: Scoped orchestrator track/round/module/template lookups to the URL event; module permissions use the config's own round; all delete views require POST; fixed track creator checks and access-screen round annotations.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P05ObjectScope` — 4 tests passed; organizer screen and scope regression tests — 4 tests passed. Independent review: no remaining findings.
- P0.5 creator screen journey ran via Django test client; browser UI checks remain unavailable.
- P0.4: Secured presign, autofill, and evaluation-template endpoints; added signed upload grants, server-side key/size checks, and updated the upload client.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P04Apis provision.tests.test_upload_grants` — 10 tests passed.
- Browser banner upload could not run because no browser tool is available.
- P0.3: Permission delegation and management now require login and event ownership; revokes are POST-only and event-scoped; removed debug prints and corrected the nonexistent `round` ACL field.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P03IdentityViews` — 4 tests passed.
- Browser creator journey could not run because no browser tool is available.
- P0.2: Replaced empty app `tests.py` stubs with per-app test packages; added user profile, event, round, and delegate factories.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test` — 2 tests passed, 2 found.
- Fresh-copy migration, seed, and signup are now verified through Django's test client; browser UI remains unavailable.
- P0.1: Added env-driven Django security settings, `.env.example`, `seed_initial_data`, Redis requirement, and untracked SQLite DB.
- Verify: `PYTHONPATH=agent DJANGO_DEBUG=true ../bin/python manage.py test verification.test_phase0.P01Settings` — 2 tests passed; `DJANGO_DEBUG=true ../bin/python manage.py seed_initial_data` — success; `DJANGO_DEBUG=true ../bin/python manage.py check` — no issues.
- Fresh-copy migration, seed, and signup GET/POST passed through Django's test client; no browser tool was available.
