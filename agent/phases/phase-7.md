# Phase 7: Launch (stays on SQLite)

## P7.1 Production setup
Nginx + Gunicorn + Whitenoise, TLS, systemd units for web, worker and beat, Redis on localhost, built Tailwind assets, custom 403/404/500, institutional favicon and logo.
**Verify:** `manage.py check --deploy` clean; reboot server, all services return.

## P7.2 Data safety
`db.sqlite3` outside the code folder on local disk (never network storage); nightly `sqlite3 .backup` copied off the server; tested restore.
**Verify:** Restore last night's backup on another machine and sign in.

## P7.3 Observability
Rotating logs without personal data, error mail to admins, health check, disk and queue alerts.
**Verify:** Force a 500 and stop the worker: both raise alerts.

## P7.4 Mail capacity
Confirm the SMTP account's daily and per-minute limits; set the queue rate below them.
**Verify:** Send a batch at the configured rate without SMTP rejection.

## P7.5 Load test
Simulate 2000 users/hour plus a deadline spike (300 registering/uploading within 5 minutes). Accept: p95 under 2 s, no "database is locked". If it fails, fix slow queries and long transactions first; then bring forward PostgreSQL.
**Verify:** Attach the load-test report with p95 and error count.

## P7.6 Release check
One full journey with mail: create → configure all modules → publish → team register → submit → judge → publish results → attendance → reports.
**Verify:** Owner performs the journey personally.

## Gate
- `python scripts/verify.py --phase 7` passes.
- Manual journey: P7.6.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
