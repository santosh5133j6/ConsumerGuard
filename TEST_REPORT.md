# ConsumerGuard test report

## Results

| Check | Result |
| --- | --- |
| Pytest on Windows with Python 3.10.11 | 14 passed in 8.03 seconds |
| Headless Chrome desktop and mobile smoke check | Passed at 1440 × 1000 and 390 × 844 |
| Waitress process restart with the same SQLite database | Saved purchase and authenticated session persisted |

The pytest suite exercises registration, login and logout, profile and theme settings, password change and session revocation, CSRF rejection, purchase search and edit, CSV export, attachment validation and access controls, warranty and refund reminders, repeat alert updates, timelines, cascade deletion, complaint generation and editing, scan scoring and deletion, analytics date filters, custom error responses, and persistence with a fresh Flask app instance.

The Chrome check used the running Waitress application. It verified local Lucide icons, account registration, purchase entry, database-driven dashboard totals and Chart.js rendering, mobile navigation at 390 pixels, URL scoring and delete cancellation and confirmation. The final run reported no browser console errors. The running server was then stopped and started again with the same SQLite database and test signing key. The dashboard still showed the saved purchase and its exact total.

An initial Chrome run logged a missing resource. The favicon was added and the Chrome checks were rerun successfully.

## Reproduce the automated suite

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Automated tests use isolated SQLite files. Chrome smoke coverage is limited to the listed flows and viewport sizes. Deployment load and formal accessibility audits were outside this verification.
