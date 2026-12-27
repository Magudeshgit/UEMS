import csv
import itertools
import json
import os
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit

import requests
from locust import HttpUser, constant_pacing, events, task


def _load_credentials():
    path = Path(os.getenv("LOAD_TEST_CREDENTIALS", "")).expanduser()
    if not path.is_file():
        raise RuntimeError("Set LOAD_TEST_CREDENTIALS to a private CSV file with email,password columns.")
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows or any(not row.get("email") or not row.get("password") for row in rows):
        raise RuntimeError("The load credential CSV must contain usable email and password rows.")
    return iter(rows)


credentials = _load_credentials()
profile = os.getenv("LOAD_PROFILE", "steady").strip().lower()
if profile not in {"steady", "spike"}:
    raise RuntimeError("LOAD_PROFILE must be steady or spike.")
wait_time = constant_pacing(60) if profile == "steady" else constant_pacing(600)
round_id = os.getenv("LOAD_TEST_ROUND_ID", "").strip()
if not round_id.isdigit():
    raise RuntimeError("Set LOAD_TEST_ROUND_ID to an eligible staging round ID.")
payload = b"UEMS staging upload load check\n" * 4096


class UEMSJourneyUser(HttpUser):
    wait_time = wait_time

    @task
    def sign_in_register_and_upload(self):
        # A virtual user stays active and consumes one new credential per paced
        # iteration; only exhausting the one-use credential pool stops it.
        try:
            account = next(credentials)
        except StopIteration:
            self.stop()
            return

        self.client.cookies.clear()
        with self.client.get("/identity/signin/", name="sign-in page", catch_response=True) as landing:
            if landing.status_code != 200:
                landing.failure("sign-in page unavailable")
                return
            csrf = self.client.cookies.get("csrftoken")
            if not csrf:
                landing.failure("CSRF cookie missing")
                return
        with self.client.post(
            "/identity/signin-submit/",
            {"email": account["email"], "password": account["password"]},
            headers={"X-CSRFToken": csrf}, name="sign in",
            allow_redirects=False, catch_response=True,
        ) as signed_in:
            if signed_in.status_code != 302:
                signed_in.failure("sign-in rejected")
                return

        with self.client.post(
            f"/participation/round/{round_id}/register/",
            headers={"X-CSRFToken": self.client.cookies.get("csrftoken", "")},
            name="round registration", allow_redirects=False, catch_response=True,
        ) as registered:
            if registered.status_code != 201:
                registered.failure(f"registration returned HTTP {registered.status_code}")
                return

        upload_name = f"load-{uuid.uuid4().hex}.txt"
        with self.client.post(
            "/api/provision/presigned-url/",
            {"filenameArray": json.dumps([{
                "name": upload_name,
                "size": len(payload),
                "content_type": "application/octet-stream",
            }])},
            headers={"X-CSRFToken": self.client.cookies.get("csrftoken", "")},
            name="upload presign", catch_response=True,
        ) as signed_upload:
            if signed_upload.status_code != 200:
                signed_upload.failure(f"upload presign returned HTTP {signed_upload.status_code}")
                return
            try:
                upload = signed_upload.json()[upload_name]
            except (KeyError, ValueError):
                signed_upload.failure("upload presign response was invalid")
                return
        try:
            safe_parts = urlsplit(upload["url"])
            safe_url = f"{safe_parts.scheme}://{safe_parts.netloc}{safe_parts.path}"
            started = time.perf_counter()
            response = requests.put(
                upload["url"], data=payload,
                headers={"Content-Type": "application/octet-stream"}, timeout=30,
            )
            self.environment.events.request.fire(
                request_type="PUT", name="R2 object upload",
                response_time=(time.perf_counter() - started) * 1000,
                response_length=len(response.content), response=response,
                context={}, exception=None if response.ok else Exception("R2 upload rejected"),
                start_time=time.time(), url=safe_url,
            )
        except requests.RequestException:
            self.environment.events.request.fire(
                request_type="PUT", name="R2 object upload",
                response_time=0, response_length=0, response=None, context={},
                exception=Exception("R2 upload transport failed"),
                start_time=time.time(), url="R2 upload",
            )


@events.quitting.add_listener
def apply_acceptance_threshold(environment, **_kwargs):
    stats = environment.stats.total
    p95 = stats.get_response_time_percentile(0.95) if stats.num_requests else 0
    if stats.num_failures or p95 >= 2000:
        environment.process_exit_code = 1
