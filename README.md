# UEMS

UEMS is a Django web application for configuring and running institutional and inter-institutional events. It supports event organizers and participants through account onboarding, event setup, registration, file submission, attendance, and event-scoped access management.

> **Implementation note:** this document describes the checked-in code. The supplied proposal and database diagrams describe intended design; where they differ, the running Django models and migrations are authoritative. The diagrams are conceptual and should not be used as a database migration specification.

## Capabilities

- Email-based accounts with internal student, external student, and faculty profiles.
- Organizer-managed events, tracks, rounds, registration/team settings, jury panels, evaluation templates, and file requirements.
- Participant event discovery and event details, team membership, registrations, round file submissions, support-file acknowledgements, and attendance records.
- Event and round-scoped permissions, invitations, and object-level access middleware.
- File metadata and presigned upload URL support for S3-compatible object storage.
- Tailwind CSS/DaisyUI frontend assets.

## Technology

| Area | Implementation |
|---|---|
| Backend | Python, Django 6.0.2 |
| Database | SQLite by default (`db.sqlite3`) |
| Authentication | Django auth with `identity.CustomUser` (email login) |
| Frontend | Django templates, Tailwind CSS 3, DaisyUI 4 |
| Background work | Celery 5.6.2 is configured; a broker is not configured in checked-in settings |
| File storage | Presigned upload integration using boto3 and environment credentials |
| Email | SMTP settings supplied through environment variables |
| Time zone | `Asia/Kolkata` |

## Repository map

```text
UEMS/                 Django project settings, URL routing, WSGI/ASGI, Celery app
identity/             Custom user, profile models, signup/signin, invitations, permissions
provision/            Events, tracks, rounds, configurations, files, upload API
participate/          Participant dashboards and registration/submission/attendance models
orchestrate/          Organizer workflows and event configuration views
audit/                Audit app (currently minimal)
theme/                Shared templates and Tailwind build source
static/               Static images, JavaScript and compiled CSS
templates/            Shared error templates
manage.py              Django command entry point
requirements.txt       Pinned Python dependencies
db.sqlite3             Local development database currently present in this checkout
```

## Application architecture

The project is a server-rendered Django monolith. `UEMS/urls.py` routes `/identity/`, `/participation/`, and `/orchestrate/` to their application URL configurations; three provision APIs are mounted under `/api/provision/`. The root URL redirects to the participant dashboard. Models and migrations are split across Django apps; the custom user model is selected in settings, so it must remain configured before initial database creation.

### Main applications

- **identity** — `CustomUser` extends Django's `AbstractUser`, removes username as the login field, and uses unique email. Student, external student, and faculty profile models carry type-specific information. The app also contains signup controls, invitations, event/round access control, permission helpers, middleware, and email tasks.
- **provision** — Defines the event lifecycle and configuration domain: `Event`, `EventTrack`, `EventRound`, registration/team configuration, jury and evaluation configuration, file submission configuration, file metadata, support files, cohorts, and attendance configuration. Presigned URL generation is implemented through `provision/apiView.py` and `provision/fileHelper.py`.
- **participate** — Participant-facing dashboard and event-detail views, plus team/member, registration, round submission, acknowledgement, and attendance log models.
- **orchestrate** — Organizer-facing dashboards and create/edit/delete workflows for events, tracks, rounds, access, registration/team settings, jury panels, evaluation templates, and file submissions.
- **audit** — Audit app scaffold; confirm current implementation before depending on it for a complete audit trail.
- **theme** — Shared base template and Tailwind CSS source/build configuration.

## Core domain flow

1. An organizer account is granted organizer access and creates an event.
2. The organizer configures tracks, rounds, and the applicable registration, team, jury/evaluation, and file requirements.
3. Participants create accounts/sign in, view available events, and register (individually or as a team when configured).
4. Participants submit requested files and acknowledge support files. Configured rounds may also capture attendance.
5. Organizers administer event-scoped access and review configured event activity through organizer views.

Exact availability and enforcement of each flow is controlled by view logic and configuration; the proposal diagrams alone do not guarantee a feature is active.

## Technical handoff

- Start with `identity/models.py`, `provision/models.py`, and `participate/models.py`; these are the persisted domain contracts. Check their migrations when changing fields or relationships.
- `identity.CustomUser` is the configured `AUTH_USER_MODEL`. Use references to that model in new code and do not replace it casually after database creation.
- Authorization is spread across `identity/permissionservice.py`, `identity/accesscontrol.py`, decorators, and `ObjectAccessMiddleware`. Review all of these before changing event/round access behavior.
- Invitations can attach users to context-specific objects; relevant models may implement `process_user_attachment`.
- Uploaded file records are metadata. Upload URL creation uses the storage integration; actual object bytes are expected in external object storage, not in Django's `MEDIA_ROOT` flow.
- Migrations are numerous and reflect iterative schema changes. Make changes with `makemigrations`, inspect generated migrations, and apply with `migrate`; do not edit applied migration history.
- Runtime credentials and the Django signing key are read from environment variables. A local fallback signing key exists only to let a developer boot without configuring secrets; set `DJANGO_SECRET_KEY` for any persistent/shared environment. Never deploy with `DEBUG=True` or the fallback key.
- There is a checked-in SQLite database, but treat it as local/sample state rather than a portable or authoritative schema. Use migrations to build a fresh database.
- `audit` and some asynchronous behavior appear incomplete; inspect current code before promising operational guarantees.

## Developer quick start

For full prerequisites, environment configuration, database setup, verification, and troubleshooting, see [Installation.md](Installation.md).

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. The development server uses SQLite by default. For frontend changes, install Node.js dependencies under `theme/static_src` and run the Tailwind watcher as described in [Installation.md](Installation.md).

## Tests and maintenance

Run Django checks with `python manage.py check`. The apps include Django test modules (`identity/tests.py`, `provision/tests.py`, `participate/tests.py`, `orchestrate/tests.py`, and `audit/tests.py`); execute the suite with `python manage.py test` when appropriate. No CI configuration or dedicated deployment configuration is present in the repository inventory reviewed for this document.

Useful commands:

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py showmigrations
python manage.py collectstatic
```

## Reference material

The supplied `UEMS Proposal.docx` and `UEMS - 1 DB.png` / `UEMS - 2 DB.png` are solution/design references, not runtime configuration. The diagrams show planned relationships and example field concepts. The implementation currently uses SQLite by default and its Django models/migrations should be consulted for actual names, types, and constraints.
