# Phase 3: File submissions and support files

## P3.1 Upload service
Server-issued key, private by default (`public_viewable=False`), confirm with `head_object` (size, type) before marking `presence_verified`. Downloads through a permission-checked view returning a short-lived URL. Posters/banners stay public. Beat job removes unconfirmed uploads.
**Verify:** Mock storage: missing, oversized or wrong-type object is not verified; private files never get a public URL. One manual upload to the real bucket.

## P3.2 Participant submissions
For each FileSubmissionConfiguration of rounds the registration participates in (public round, or QUALIFIED in previous round): upload, replace and view within the window, per MIME/size rules. Any team member may upload; record who.
Accept: late, oversized, wrong type, non-member and pending team are all rejected server-side.
**Verify:** Each rejection in the task, plus replace inside the window.

## P3.3 Organizer and juror access
List and download per round; missing-submission view.
**Verify:** Unassigned juror, other event's organizer and participant of another team get 403.

## P3.4 Support files (parallel)
"Your configurations > Support Files": personal library (upload, rename, delete if unused), attach to rounds with `restrict_registration_until_download`. Participant downloads and acknowledges; acknowledgement before registration needs user+requirement, so make `registration` nullable and add `user` to SupportFileAcknowledgement. For teams, only the leader must acknowledge.
Accept: restricted round cannot be registered without it.
**Verify:** Restricted round blocks until acknowledged; used file cannot be deleted.

## Gate
- `python scripts/verify.py --phase 3` passes.
- Manual journey: support file acknowledged → register → submit → organizer downloads.
- Independent review (AGENTS.md) has no open findings.
Do not start the next phase until all three are done.
