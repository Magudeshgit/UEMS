# UEMS agent rules (read every session)

## Project
Configurable college event platform. Django 6 monolith, server-rendered templates, Tailwind + DaisyUI, SQLite, Celery + Redis, S3/R2 presigned uploads, Django SMTP.
Apps: identity (users, access), provision (event and module configuration), participate (participant actions), orchestrate (organizer and juror workflows), audit.

## Before coding
Read this file, the sections of PLAN.md your task names, and your task in phases/. Do not start other tasks.

## Hard rules
- No DRF, SPA or new front-end framework. No PostgreSQL-only features. No third-party mail service.
- Keep modules independent and optional (PLAN.md §3). One module must not require another unless PLAN.md says so.
- Business rules live in `<app>/services/`. Views parse input, call a service, render.
- Every state-changing view: POST only, CSRF on, login required, permission checked through the central policy.
- Never fetch a child object by ID alone. Scope it: `get_object_or_404(Model, id=x, round__track__event=event)`.
- Validate on the server: types, date order, ownership. Client checks are not enough.
- Never log passwords, tokens or signed URLs. Never commit `.env` or `db.sqlite3`.
- Send mail only through the notification service, after `transaction.on_commit`.
- Model changes come with a migration. Never edit an applied migration.
- Reuse existing templates and components. Show real data or an empty state, never placeholder numbers.

## Done means
Acceptance points have tests; `python manage.py check`, `makemigrations --check` and `test` pass; `progress.md` updated as described under Handover.

## Verification
- After each task run its **Verify** block. From Phase 1, write those tests first (file `<app>/tests/test_pN_M_name.py`), see them fail, then implement.
- Never edit `verification/`, `scripts/verify.py` or `scripts/verification.sha256`. Never delete, skip or weaken a test to get a pass. If a test seems wrong, stop, record it in `progress.md` and tell the owner.
- Paste the real command and its summary output in the task's `progress.md` entry. No output means not done.
- After two failed attempts at the same failure, stop and report it.

## Independent review (at each gate, different model from the builder)
"Review the diff for phase N against PLAN.md and phases/phase-N.md. Look for missing permission checks, unscoped lookups, untested refusal cases, weak tests and scope creep. Report findings only; change nothing."

## Handover
Another agent must be able to continue from the repository alone.
- **Start:** read `progress.md`, `assumptions.md`, `reference.md`, then `git status` and `git log -5`. Continue an unfinished task before starting a new one. If the files disagree with the code, trust the code and correct the file.
- **During:** after each meaningful step, update the Current block in `progress.md`. Sessions can end without warning.
- **Assumptions:** record any choice the plan does not settle. If it affects data, permissions or what users see, ask the owner and do not proceed on a guess.
- **Reference:** add only facts that cost effort to discover and will be needed again. Update, don't duplicate.
- **End of task:** tick the task, add a log entry of up to 5 lines (changes, verify command and result, open items), clear Current, commit.
- Never put secrets or personal data in these files.

## Redesign rules (Phases 8-12)
- Read DESIGN.md before touching any template. The whole platform uses one uniform layout like the approved mockups.
- A feature is done only when a user can reach it by clicking from their landing page and complete it on an HTML screen. A JSON endpoint alone is not a feature.
- No `href="#"` or empty links. No raw field names, plain-text error responses or placeholder figures.
- UI tasks: run `python agent/scripts/ui_check.py` with the dev server up, look at the screenshots, and list them in progress.md.
- Never edit `agent/verification/` or `agent/scripts/`.
