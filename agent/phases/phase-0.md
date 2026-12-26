# Phase 0: Safety (PLAN §2, §6)
Finish all of it before any feature work.

## P0.1 Settings and secrets
Env-driven `SECRET_KEY` (no fallback when DEBUG is off), `DEBUG` (default False), `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`; secure cookie/HSTS flags when not DEBUG. Add `.env.example`; untrack `db.sqlite3`. Add `redis` to requirements. Seed command for groups (`organizer`, `event_creator`), active BaseConfiguration, departments, years.
Accept: fresh clone + migrate + seed gives a working sign-up.
**Verify:** Run `manage.py test verification.test_phase0.P01Settings`; then fresh clone, migrate, seed, sign up in a browser. Settings read `DJANGO_DEBUG` (empty = False), `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`.

## P0.2 Test harness
`tests/` per app and factory helpers: users of each profile type, event, rounds, delegate.
Accept: `manage.py test` runs.
**Verify:** `manage.py test` discovers the tests; delete the empty `tests.py` stubs when adding `tests/` packages.

## P0.3 Lock down identity views
`identity/views.py`: delegate_permission_scope, delegate_permission, manage_user_scope, manage_permission, revoke_scope, revoke_round_permission: login + event creator only; revokes become POST; all deletes filtered by event. Remove password print in signin_submit and other debug prints.
Accept: anonymous and non-creator get redirect/403 on each; GET never changes data.
**Verify:** `manage.py test verification.test_phase0.P03IdentityViews`; in a browser the creator can still delegate, edit and revoke.

## P0.4 Lock down APIs (`provision/apiView.py`)
Presign: login required, PUT only, server generates the key, validate extension/size, short expiry. Update `static/js/fileHandler.js` and `create_files` to use server keys; reject keys not issued to that user. Autofill: login + organizer, minimum 3 characters, no `csrf_exempt`. Evaluation template API: permission check, or remove if unused.
Accept: client cannot choose operation or key; anonymous gets 401/403.
**Verify:** `manage.py test verification.test_phase0.P04Apis`; upload a banner in the browser. Contract: presign returns `{original_name: {"key", "url"}}`.

## P0.5 Scope every object lookup
All views in orchestrate: fetch track/round/config/template scoped to the URL event, and check permission against the object's own round, not the URL's `round_id`. Fix `_is_event_creator(track_id)` in `can_update_track` / `can_delete_track`. Deletes are POST only.
Accept: user A cannot read, edit or delete any object of user B's event by changing IDs.
**Verify:** `manage.py test verification.test_phase0.P05ObjectScope`; creator can still edit and delete own items.

## Gate
- `python scripts/verify.py --phase 0` passes.
- Manual journey: creator's existing organizer screens all still work.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
