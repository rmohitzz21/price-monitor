# Price Monitor

Compare five black VXE R1 mouse models across Neo Macro, GenesisPC and Meckeys. The dashboard flags pricing and restocking opportunities, links to the exact variants and exports an Excel workbook with all 15 observations.

![Price Monitor dashboard with five product comparisons](docs/dashboard.png)

## How the comparison works

The archived R1 SE+ example shows why availability matters. Meckeys listed the mouse at ₹2,399 but had sold out. GenesisPC had stock at ₹2,499.99. Price Monitor uses the available offer and shows Neo Macro’s ₹2,750 sold-out price as a restocking reference.

- FastAPI serves the dashboard and API. SQLAlchemy stores snapshots and their Excel files together.
- Each live run checks three public product pages or feeds. Missing prices stay unknown. Failed checks never count as price drops.
- The optional Windows worker retries transient failures and sends reports over SMTP. Email is disabled by default.

## Run from PowerShell

Tested with Python 3.14 on Windows. The archived sample works offline after installation.

```powershell
git clone https://github.com/rmohitzz21/price-monitor.git
cd price-monitor
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010
```

Open http://127.0.0.1:8010/ and select **Run live check**. Each check reads one product page or feed per store. Use **Details** for individual links, errors and prior verified prices. Use **Runs & reports** for immutable snapshots and Excel files. The initial archived run is the 18 December 2026 sample. Its save time is the time of database setup.

The default database is monitor.db. To use PostgreSQL, set DATABASE_URL to a SQLAlchemy postgresql+psycopg:// connection string before starting. The app creates its runs table on startup. Keep one local server process because overlapping checks are suppressed by a process lock. An interrupted collection must be started again. There is no login or public deployment in this slice.

The fixed variant map is in app/sources.py. Shopify prices use paise in these two Indian stores. Meckeys prices are converted from INR. Check the IDs, store currency and model names again when catalogues change. Failed checks are unknown. Only available competitors enter the benchmark.

Run offline regression tests with `.venv\Scripts\python.exe -m unittest -v test_flow`. API documentation is at /docs. The POST /api/v1/runs endpoint requires the X-Price-Monitor header set to local.

## Docker and PostgreSQL

With Docker Compose available, stop any local server on port 8010 and run these commands from the repository root in PowerShell. Keep the same URL-safe database password for the lifetime of the volume.

```powershell
$env:POSTGRES_PASSWORD = Read-Host 'Local database password' -MaskInput
docker compose up --build --wait
```

Open http://127.0.0.1:8010/. The database stays on the private Compose network. Run `docker compose down` to stop both services and retain the named PostgreSQL volume. This database starts with sample data. Existing Windows SQLite history and the scheduled task stay local.

Web and pilot startup run Alembic automatically. Back up your database before upgrading. Run `python -m alembic current` to check the revision and `python -m alembic check` to check for schema drift. Set DATABASE_URL in the process environment for PostgreSQL. Both postgresql:// and postgresql+psycopg:// URLs use psycopg 3.

## Render demo

The Render Blueprint in `render.yaml` provisions a separate free Docker web service and PostgreSQL database. The demo exposes sample reports publicly and disables live checks server-side. Keep private data and email credentials out of this database and service. The web process uses the assigned PORT and checks database connectivity at /healthz. Free services can sleep and free databases expire after 30 days. See [Render free service limits](https://render.com/docs/free).

## Daily pilot on Windows

Run `.\schedule.ps1` to register a 14-day pilot starting tomorrow. Keep the PC powered, online and the Windows account signed in. Locking the screen is fine. Wake timers depend on Windows power settings. The dashboard can be closed. The worker uses the same local monitor.db. Keep the database connection identical for the worker and web process if you switch to PostgreSQL.

The schedule invokes a short-lived worker every five minutes from 08:00 to 08:55 IST. Each date gets one report. Subsequent invocations resume outstanding work or exit. Only timeouts, network failures and selected transient HTTP errors get two additional attempts. A shared product page is fetched once per affected store per attempt. Successful observations are retained. After 08:45 no new store checks start. Partial results display missing coverage. A total outage produces a notice without the workbook.

### Email configuration

Copy .env.example to .env if needed. Enter SMTP_USER, SMTP_PASSWORD and one approved REPORT_TO address locally. For Gmail use an app password and port 587 with STARTTLS. Port 465 uses implicit TLS. Set SEND_EMAIL_REPORT=true when ready. The worker reads these values on each invocation. Environment variables override file values. Keep .env private. Settings are only checked for completeness until a send occurs.

Run `.venv\Scripts\python.exe -m app.pilot --status` to see saved dates, collection batches and delivery state. The workbook is stored before submission. Disabled email can resume during the same morning window. The worker retries known temporary failures up to twice. Accepted means the SMTP server acknowledged the message. If a send remains sending or uncertain, verify the sender's logs before any manual resend. A rejected message requires operator attention. Use Runs & reports to retrieve a saved file. Unsent days are never mailed automatically on a later date.

To install on a new computer, run `.\schedule.ps1 -Start 'YYYY-MM-DD'` with the intended first date. The script creates a new task and refuses to overwrite an existing one. To pause it, disable the named task in Windows Task Scheduler. Run the full offline suite with `.venv\Scripts\python.exe -m unittest -v test_flow test_pilot`.
