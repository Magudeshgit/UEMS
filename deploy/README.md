# UEMS Ubuntu deployment

These files describe a single-host Ubuntu deployment using Nginx, Gunicorn,
SQLite on local disk, Redis on loopback, and systemd. The example hostname and
mail values are placeholders; do not deploy them unchanged.

## Install

1. Create the `uems` system account and directories `/opt/uems`,
   `/var/lib/uems`, `/var/cache/uems`, and `/var/backups/uems`. Keep the SQLite
   database on the server's local disk at `/var/lib/uems/db.sqlite3`.
2. Create `/opt/uems/venv`, install `requirements.txt`, and check out the
   application under `/opt/uems/current`. Keep code and database directories
   separate.
3. Copy `uems.env.example` to `/etc/uems/uems.env`; replace its host, secret,
   database, administrator, mail, backup, and broker values. Set the confirmed
   SMTP per-minute task rate before starting any service. Keep the file owned
   by root with mode `0600`.
4. Configure Redis to bind only to `127.0.0.1` and `::1`, keep protected mode
   enabled, and do not expose port 6379 through the firewall.
5. Build the CSS and collect Django static assets:

   ```sh
   npm ci --prefix theme/static_src
   npm run build --prefix theme/static_src
   /opt/uems/venv/bin/python manage.py check --deploy --settings=UEMS.production
   /opt/uems/venv/bin/python manage.py migrate --noinput --settings=UEMS.production
   /opt/uems/venv/bin/python manage.py collectstatic --noinput --settings=UEMS.production
   ```

6. Install the unit files from `systemd/` into `/etc/systemd/system/` and
   `journald-uems.conf` into `/etc/systemd/journald.conf.d/uems.conf`. Configure
   the rclone remote in `/etc/rclone/rclone.conf` for the service account.
   Enable Redis, `uems-web`, `uems-worker`, `uems-beat`, `uems-backup.timer`,
   and `uems-monitor.timer`.
7. Replace the sample hostname in `nginx/uems.conf.example`, install it in
   `/etc/nginx/sites-available/uems`, obtain a TLS certificate, enable the
   site, and run `nginx -t` before reloading Nginx. HTTP redirects to HTTPS;
   Gunicorn listens only on loopback.

## SQLite backup and restore drill

`backup_sqlite` uses SQLite's online backup API, checks `PRAGMA integrity_check`,
creates a mode `0600` local file, and optionally runs `rclone copyto`. The
systemd timer runs nightly and retains 30 days locally. Confirm the offsite
remote is outside this host and has restricted access.

For a restore drill, copy a recent offsite backup to a separate machine or
isolated directory, verify it with `sqlite3 backup.sqlite3 'PRAGMA integrity_check;'`,
restore it to that machine's `/var/lib/uems/db.sqlite3`, then start the app
against that copy and sign in with a test account. Never point the drill at the
live database.

## Runtime alerts

`/healthz/live` checks the web process response. `/healthz/ready` checks the
SQLite connection and Redis broker. The monitor timer checks database access,
Celery worker presence, free disk space, and mail stuck in the outbox. It
sends an administrator email only when the check state changes; those emails
contain check names and no request details. Service logs go to journald with a
retention cap and the request logger suppresses paths and exception contents.

The notification worker sends one recipient per message. UEMS reserves at most
500 recipient attempts in any rolling 24-hour period; transport errors consume
the reservation because SMTP may have accepted a message before disconnecting.
`CELERY_TASK_RATE_LIMIT` is required in production and must be set to the
provider-confirmed per-minute cap before starting the worker.

The local test suite verifies these behaviors. Actual reboot recovery, SMTP
provider limits, an offsite restore on another machine, and the full release
journey still require the selected production host and owner-operated checks.
