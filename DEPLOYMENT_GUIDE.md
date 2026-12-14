# Deployment guide

## Local development

Follow the PowerShell setup in the [README](README.md). Flask initializes the SQLite schema on startup. Configure VS Code to use `.venv\Scripts\python.exe` for this workspace.

## Run with Waitress

With dependencies installed and a persistent random secret in `.env`:

```powershell
.\.venv\Scripts\waitress-serve.exe --listen=127.0.0.1:8080 app:app
```

Use [local port 8080](http://127.0.0.1:8080) with `COOKIE_SECURE=0` for a local HTTP run. For public service, keep Waitress bound to loopback, put a TLS reverse proxy in front of it, enable `COOKIE_SECURE=1`, and configure request body limits and authentication rate limits at the proxy. Leave Flask debug mode off. Use a dedicated OS account with access to the project and restricted access to the data directory.

Set `SECRET_KEY` to a persistent random value in the deployment environment or `.env`. Changing it invalidates existing sessions. Without a configured secret, local development uses a fresh random value at startup. Public HTTPS mode requires an explicit secret.

## Backup and restore

Stop the application before copying `instance/consumerguard.sqlite3` to backup storage. The database includes uploaded documents. To restore, stop the app, back up the current database, place the backup at that same path and restart. Keep database backups and configuration secrets private. Run the automated tests before deploying an update.
