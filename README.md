# ConsumerGuard

ConsumerGuard is a personal purchase and consumer protection workspace. It combines URL risk checks, purchase and receipt records, warranty reminders, refund timelines, editable complaint letters and spending analytics.

## Run on Windows 11

Open PowerShell in the project directory and run:

```powershell
py -3.10 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
if (-not (Test-Path -LiteralPath '.env')) {
    $guardSecret = & .\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
    @("SECRET_KEY=$guardSecret", "COOKIE_SECURE=0") | Set-Content -Encoding ascii -LiteralPath '.env'
}
.\.venv\Scripts\python.exe -m flask --app app run --host 127.0.0.1 --port 5000
```

Open [ConsumerGuard](http://127.0.0.1:5000) and create an account. Use the installed version selector, such as `py -3.12`, if you have a newer Python. Run the last command again after stopping the server with Ctrl+C. No activation or execution-policy change is required.

## Use the workspace

- **Purchases** supports search, filters, sorting, CSV export and receipt downloads. Export uses the current search, category and sort.
- **Warranties and refunds** link to existing purchases. Warranty alerts start 30 days before expiry. Refund reminders appear after an open refund's expected date. Record refund status changes as you receive them from the retailer.
- **Website checker** scores visible URL characteristics without contacting the site. The score is a rule-based aid. Verify sellers independently before paying.
- **Complaints** generates an editable letter you can copy or download. Visit the official grievance portals directly to submit a complaint. [National Consumer Helpline](https://consumerhelpline.gov.in/public/) · [e-Jagriti](https://e-jagriti.gov.in/)
- **Analytics** filters purchases by purchase date, warranties by start date, refunds by request date and scans by saved date. Chart data is also available as text.
- **Settings** updates your profile, password and theme. Changing the password ends other sessions.

Uploads accept PDF, PNG and JPEG, up to 5 MB each. An upload on an edit replaces the previous attachment. The database and uploaded documents live together in `instance/consumerguard.sqlite3`. Removing a purchase also removes its linked warranties and refunds. See the deployment guide for backup instructions.

## Verify

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

See [project report](PROJECT_REPORT.md), [test report](TEST_REPORT.md), [deployment guide](DEPLOYMENT_GUIDE.md) and [project checklist](PROJECT_CHECKLIST.md).
