# ConsumerGuard project report

## Problem and outcome

Shoppers need access to evidence and deadlines after checkout. ConsumerGuard gives each user one place to check a shopping URL, preserve receipts, track coverage and refunds, and prepare a written complaint.

## Architecture

Flask serves Jinja templates and static CSS and JavaScript. Flask-Login handles authentication and Flask-WTF protects form submissions with CSRF tokens. SQLAlchemy stores accounts, purchases, warranties, refunds, refund events, scans, complaints and alert read markers in SQLite. Chart.js visualizes the signed-in user's records and Lucide supplies interface icons.

Warranty and refund records reference a purchase. Refund timeline entries reference their refund. SQLite foreign keys enforce cascade deletion. Monetary values are stored as integer paise. Generated complaint letters remain editable and are downloaded as UTF-8 text. Uploaded files are stored as deferred database blobs and served as authenticated attachment downloads.

## Risk assessment and reminders

The website checker scores properties such as HTTP, IP address hosts, embedded user information, nonstandard ports, internationalized hostnames and unusual domain structure. It caps the total at 100 and presents the rules that matched. It stores the scheme, host and optional port. The result cannot verify seller identity, certificate validity or site content.

The app calculates reminders when the signed-in user opens the dashboard or notifications page. Warranty and refund date comparisons use IST calendar dates. Refund status history records changes made in the workspace. Scan and timeline timestamps are stored in UTC.

## Operational scope

The project targets local use and small single-instance deployments. SQLite stores personal records and uploaded documents, so access to the database and its backups should be restricted. Upload screening checks file type signatures and size. Public deployments need HTTPS, login throttling and a managed backup schedule. Schema changes after this release will require a migration strategy. No account recovery email, external refund synchronization or complaint submission integration is included.

Official resources used in the complaint workspace. [National Consumer Helpline](https://consumerhelpline.gov.in/public/) · [e-Jagriti](https://e-jagriti.gov.in/)
