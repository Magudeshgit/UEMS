# Staging load run

Run only against an isolated staging deployment. Do not run this against the
live event registration window. It creates registrations and uploads objects;
use dedicated test users, an unpublished load event configured for enough
capacity, and a staging R2 bucket.

Install `requirements-load.txt` in an isolated load-runner environment (it is
separate from the application dependency lock). Create a private CSV with
one verified, eligible test account per expected journey (`email,password`),
mode `0600`. Supply at least 2,040 unique rows for the steady run. Each Locust
user stays active and consumes one new account every 60 seconds; 34 users
approximate 2,040 journeys per hour. The spike profile runs one journey per
user within five minutes and should use at least 300 distinct accounts.

```sh
export LOAD_TEST_CREDENTIALS=/secure/path/uems-load-users.csv
export LOAD_TEST_ROUND_ID=123
export LOAD_PROFILE=steady
locust -f deploy/load/locustfile.py --headless --host https://staging.example.edu \
  --users 34 --spawn-rate 34 --run-time 1h --csv reports/uems-steady

export LOAD_PROFILE=spike
locust -f deploy/load/locustfile.py --headless --host https://staging.example.edu \
  --users 300 --spawn-rate 1.2 --run-time 5m --csv reports/uems-spike
```

Locust exits nonzero if there are failed requests or the aggregate p95 is at
least 2 seconds. Keep both CSV reports with the release evidence. Confirm the
application journal has no SQLite `database is locked` errors. The R2 upload
step uses the signed staging URL and records only a redacted host/path in the
load report; it does not print signed query parameters.
