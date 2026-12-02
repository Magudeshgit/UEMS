# UEMS Development Installation

This guide sets up UEMS for local development on Windows PowerShell. It assumes the repository root is the directory containing `manage.py`. Linux/macOS developers can use equivalent virtual-environment activation and path commands.

## 1. Prerequisites

- Git and a checkout of this repository.
- Python 3.12 or newer compatible with the pinned Django 6.0.2 requirement. Use a Python release supported by Django 6.0.
- Node.js and npm if editing/building the Tailwind frontend.
- PowerShell for the commands below.
- Optional service credentials only when exercising integrations: Gmail SMTP credentials (`SMTP_PASS`) for real outbound email, and S3-compatible object-store credentials for file upload URLs.

The default development database is SQLite, so no external database server is required. The checked-in settings do not configure a Celery broker; Celery-backed tasks may need additional broker configuration to run asynchronously.

## 2. Create and activate a Python environment

From the repository root:

```powershell
py --version
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install --upgrade pip
```

If PowerShell blocks activation, allow script execution for the current process and retry:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

## 3. Install Python dependencies

```powershell
python -m pip install -r requirements.txt
```

The requirements file pins Django and the application's Python packages. If installation fails, confirm the active interpreter is the virtual environment and that it meets the Django/Python compatibility requirement.

## 4. Configure local environment variables

Settings load a `.env` file from the project working directory. For core pages with SQLite, no external service credentials are needed. Create `.env` for secrets and optional integrations; never commit credentials. Add `.env` to `.gitignore` if it is not already ignored.

Environment variables read by the application:

| Variable | Purpose | Required when |
|---|---|---|
| `DJANGO_SECRET_KEY` | Signs Django sessions and application tokens. | Always for persistent development and deployment; use a unique random value. |
| `DEBUG` | Enables Django debug mode. | Optional; defaults to `True`. Set `False` outside local development. |
| `ALLOWED_HOSTS` | Comma-separated accepted hostnames. | Set for deployment; default is empty. |
| `BASE_URL` | Base URL inserted into account verification/invitation links. | Set correctly when sending email; defaults to localhost. |
| `EMAIL_HOST` | SMTP server hostname. | Email delivery; defaults to Gmail SMTP. |
| `EMAIL_PORT` | SMTP port. | Email delivery; defaults to `587`. |
| `EMAIL_HOST_USER` | SMTP account and sender address. | Email delivery; no default sender. |
| `SMTP_PASS` | SMTP account password or provider app password. | Email delivery. |
| `ENDPOINT_URL` | S3-compatible storage endpoint and file URL base. | File storage integration. |
| `R2_ACCESS_KEY_ID` | Object storage access key ID. | File storage integration. |
| `R2_SECRET_KEY` | Object storage secret access key. | File storage integration. |

Create `.env` in the repository root (the directory containing `manage.py`) and replace the example values with credentials from your development services:

Example placeholders:

```dotenv
DJANGO_SECRET_KEY=generate-a-unique-random-secret
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost
BASE_URL=http://127.0.0.1:8000
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_HOST_USER=your-sender@example.com
SMTP_PASS=your-smtp-app-password
ENDPOINT_URL=https://your-object-storage-endpoint
R2_ACCESS_KEY_ID=your-object-storage-access-key
R2_SECRET_KEY=your-object-storage-secret-key
```

`SMTP_PASS` supplies the SMTP password; `EMAIL_HOST_USER` identifies the sender. Storage settings are consumed by `provision/fileHelper.py`; the bucket name is currently hard-coded there as `uems`, so review that helper for provider-specific setup. The local fallback signing key is intentionally insecure and must not be used beyond a disposable local environment.

For local email testing without Gmail, configure Django's console email backend in a developer-only settings override; this repository does not currently expose an environment switch for that backend. Signup verification and password reset flows depend on email delivery.

## 5. Initialize the database

The repository has a `db.sqlite3` file, but for a clean development database back it up or remove it only if you explicitly want to discard its local data. A fresh setup can instead use a separate working checkout/database. Django migrations create the schema:

```powershell
python manage.py showmigrations
python manage.py migrate
```

The project uses `identity.CustomUser`; do not change `AUTH_USER_MODEL` after initializing a database. Create an administrator account for `/admin/`:

```powershell
python manage.py createsuperuser
```

Use Django admin to establish initial reference/configuration data (such as departments, year-of-study validators, and any active base configuration) as needed by signup and application flows. The exact seed requirements depend on the selected user type and current validation rules.

## 6. Build frontend assets (optional)

The repository includes compiled CSS at `theme/static/css/dist/styles.css`. For frontend development or a clean rebuild:

```powershell
Set-Location theme/static_src
npm ci
npm run build
```

To watch source changes while developing, run this in a separate terminal:

```powershell
Set-Location theme/static_src
npm run dev
```

Return to the repository root before running Django management commands. `theme/static_src/package-lock.json` is checked in and should be used with `npm ci` for reproducible dependency installation.

## 7. Verify the installation

From the repository root with the virtual environment active:

```powershell
python manage.py check
python manage.py showmigrations
```

Optionally run the Django test suite:

```powershell
python manage.py test
```

The repository contains app-level test modules. A successful Django system check confirms settings and app loading, but does not validate external SMTP, object storage, or an unconfigured Celery broker.

## 8. Start and use the application

Start the development server:

```powershell
python manage.py runserver
```

Visit `http://127.0.0.1:8000/`; the root route redirects to the participant dashboard. The admin interface is at `http://127.0.0.1:8000/admin/`.

Typical local operation flow:

1. Sign in to Django admin and create required departments and year-of-study values; review the active `BaseConfiguration` used by signup/signin gates.
2. Create or promote an organizer account through the project's group/permission setup. Organizer access is based on the `organizer` group and event-scoped permissions.
3. Sign in through `/identity/signin/` as an organizer and create an event from the organizer dashboard (`/orchestrate/dashboard/`).
4. Configure event tracks and rounds, then add registration/team, jury/evaluation, and file submission settings appropriate to the event.
5. Sign in as a participant, browse events in `/participation/dashboard/`, open an event detail page, and follow its registration and round requirements.
6. For file uploads, configure the S3-compatible environment and exercise the presigned URL endpoint; a working local Django server alone does not provide object storage.

Signup and account verification can be gated by base configuration and may send real email using the configured Gmail SMTP account. Avoid using real participant data in a local database.

## 9. Common commands

```powershell
python manage.py runserver
python manage.py check
python manage.py test
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
python manage.py collectstatic
```

When changing models, generate and inspect migrations before applying them. For a database reset, stop the server and use Django's documented database/migration workflow; deleting `db.sqlite3` destroys local data and should only be done intentionally.

## 10. Troubleshooting

| Symptom | Checks |
|---|---|
| `ModuleNotFoundError: django` | Activate `.venv` and install `requirements.txt` with that interpreter. |
| Migration prompts or missing tables | Run `python manage.py migrate`; inspect `showmigrations` output. |
| Sign-up blocked or missing choices | Review active `BaseConfiguration`, departments, year-of-study records, and validators in admin. |
| Verification/reset email fails | Set a valid Gmail app password in `SMTP_PASS`; confirm outbound SMTP access. |
| Presigned upload request fails | Check `ENDPOINT_URL`, access key, secret, bucket/provider expectations in `provision/fileHelper.py`, and browser/API request details. |
| CSS changes do not appear | Run `npm ci` and `npm run dev` in `theme/static_src`; verify the generated CSS path. |
| Celery task does not run | Celery is initialized, but broker settings/worker operation are not configured in the checked-in settings. Configure a broker and worker for async operation or adapt local email handling. |

## 11. Operational and security notes

- Set a unique `DJANGO_SECRET_KEY`, `DEBUG=False`, and an appropriate `ALLOWED_HOSTS` before exposing the service. Never commit `.env` or put real secrets in source control.
- Keep `.env`, credentials, local database files, and uploaded data out of commits.
- Database diagrams supplied with the solution proposal are design references; Django models and migrations define the actual schema.
- Do not treat the checked-in SQLite database as a production backup or canonical dataset.
