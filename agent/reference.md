# Reference
Facts from the initial code audit; verify before relying on one after its task is done.

## Layout
- identity: users, profiles, AccessControl, invitations; `permissionservice.py`, `decorators.py`
- provision: event and module models; `apiView.py` (JSON endpoints), `fileHelper.py` (R2/S3)
- participate: team, registration, submission, attendance models; views are stubs
- orchestrate: organizer views (`views.py`), `signals.py` creates default track, round and registration config
- `static/js/fileHandler.js`: browser uploads; `theme/`: Tailwind

## Gotchas
- `AccessControl.object_id` holds a round ID or event ID depending on `content_type`
- `handle_invited_user_signup` grants the organizer group to every invitee
- `TeamConfiguration` belongs to an event, not a round
- `identity/tasks.py` and `identity/helpers.py` both define `send_verification_email`; views use the helper
- `BASE_URL` is hard-coded in `UEMS/settings.py`
- Sign-in and sign-up need a `BaseConfiguration` row with `active=True`

## Commands
- `python manage.py check`
- `python manage.py test verification`
- `python scripts/verify.py --phase N`
