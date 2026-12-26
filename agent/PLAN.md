# UEMS completion plan

## 1. Vision and scope
Organizers configure events from pluggable modules instead of building one app per event.
Release scope: everything in the participant and organizer sidebars, notifications, juror scoring.
Target: one Linux server, ~3000 users, peak 2000 users/hour. No existing data must be preserved.

## 2. Current state (from code audit)
| Area | State |
|---|---|
| Event/track/round CRUD | Works, weak validation |
| Registration config | Partial; team lookup uses nonexistent `TeamConfiguration.round` |
| Jury panel, evaluation template, team config, file submission config | Mostly built |
| Manage access | Built, unsafe |
| Participant dashboard | Static mock-up |
| Event page | Display only |
| Registration, team, submission, attendance, support file, cohort | Models only or partial models |
| Scoring, reports, notifications, audit, achievements | Missing |
| Tests | None |

## 3. Architecture
Hierarchy: Event > Track > Round. `EXECUTION` events get a default track and public round; `CONTAINER` events group child events through `macro_event`.

### Module contract
| Module | Attaches to | Config model | Participant side |
|---|---|---|---|
| Registration | round (one) | RegistrationConfiguration | register |
| Team formation | event, linked by a registration config | TeamConfiguration | invite, accept |
| Jury template | event, linked by a jury panel | EvaluationTemplate, EvaluationCriteria | none |
| Jury panel | round | JuryPanelConfiguration | juror scoring |
| File submission | round | FileSubmissionManager + Configuration | upload |
| Support files | user library, attached to rounds | SupportFile, SupportFileEventConfiguration | download, acknowledge |
| Cohort | user library, referenced by registration | Cohort | eligibility only |
| Attendance | round (one) | AttendanceConfiguration | marked by staff |

Each module provides: config model, organizer screens, permission codes, a service, a participant/juror hook (if any), report or export, tests.
A module with no config for a round is simply off: no menu item, no error, no requirement.
Add `provision/modules.py`: a small registry (key, label, scope, model, URL name, permission suffix) used by sidebar, permission screens and round coverage. No dynamic plugin loading.

Layout: `<app>/services/<module>.py` for rules; split the large `orchestrate/views.py` into `views/<module>.py` as each module is touched.

## 4. Data model changes
| Model | Change |
|---|---|
| Event | `status`: DRAFT / PUBLISHED / CANCELLED |
| EventRound | `results_published_at` (nullable) |
| RegistrationRequest (new) | round, leader, team_name, status PENDING / CONVERTED / CANCELLED / EXPIRED, registration (nullable), timestamps |
| RegistrationInvite (new) | request, email, user (nullable), status INVITED / ACCEPTED / DECLINED / REVOKED; unique(request, email) |
| Registration | keep; rows are confirmed only |
| RegistrationMember (new) | registration, round, user; unique(round, user) |
| Evaluation (new) | panel, juror, registration, status DRAFT / SUBMITTED, comment; unique(panel, juror, registration) |
| EvaluationScore (new) | evaluation, criteria (PROTECT), score; unique(evaluation, criteria) |
| ProgressionState | unique(registration, round) |
| RoundFileSubmission | unique(registration, file_submission_requirement) |
| AttendanceLog | `check_out` nullable; unique(attendance_configuration, user) |
| AttendanceConfiguration | `attendance_window_close` becomes DateTimeField |
| Notification (new) | user, title, body, link, read_at |
| EmailLog (new) | to, template, context, status, attempts, error, dedupe_key (unique) |
| AuditEntry (new) | actor, action, object type/id, event, data, created_at |

`ProgressionState(registration, round=R)` means the outcome of that registration in round R.

## 5. Lifecycles
- Event: DRAFT → PUBLISHED → CANCELLED. Upcoming / Ongoing / Completed is derived from dates. Only published events are public.
- Round dates lie inside event dates; a progressive round starts after its previous round.
- Completed event: configuration is read-only; results, reports and exports stay available.
- Registration request: PENDING → CONVERTED, CANCELLED or EXPIRED. Holds no seat.
- Submission: replaceable until its window closes, then locked.
- Evaluation: DRAFT → SUBMITTED; editable until the judging window closes.
- Results: scores → organizer marks QUALIFIED / ELIMINATED → publish. Participants see nothing before publishing.
- Config with participant data against it cannot be deleted or structurally changed.

## 6. Access control
Keep `AccessControl(user, event, content_type, object_id, code_name)`. `object_id` is the round ID for round modules, the event ID for event modules.
Codes: `{create,read,update,delete}_` + `registration_config | jury_panel | file_submission | support_file_config | attendance_configuration | team_configuration | cohort_config`; `read_{event,attendance,evaluation,file_submission}_report`; existing event/track/round codes as found in the permission templates.
One function, `identity/policy.py: can(user, code, event, obj=None)`. Exact code match only; no `icontains`.

| Actor | Can |
|---|---|
| Event creator | everything on own event, including advancement and publishing |
| Delegate | only granted codes on that event |
| Juror | view assigned registrations and submissions, score them; no organizer access |
| Participant | own registrations, teams, files, published results |
| Anonymous | published event pages, sign up, sign in |

Jury template permissions follow `jury_panel` codes (existing behaviour).

## 15. Agent protocol
- One agent, one task. Run tasks in order unless marked (parallel).
- Never run two agents that edit models/migrations or `identity/policy.py` at once.
- One branch and commit per task, named with the task ID. Review the diff before merging.
- If the code contradicts the plan, stop and record it under the task.

## Phases
One file each in `phases/`, 0 to 7. Status lives only in `progress.md`.
