# JiraniNet

**Connecting communities. Understanding networks. Empowering people.**

JiraniNet is an AI-assisted, offline-first community network intelligence platform. It combines simulated network telemetry, resident-submitted connectivity reports and plain-language AI explanations so a community network's operators and its residents can see the same picture of how the network is really performing.

Built as a solo project for the Kiroween 2026 hackathon.

---

## Contents

- [The problem](#the-problem)
- [Current status](#current-status)
- [Implemented features](#implemented-features)
- [Application pages](#application-pages)
- [Technology stack](#technology-stack)
- [Project structure](#project-structure)
- [Local setup](#local-setup)
- [Testing](#testing)
- [Deployment guidance](#deployment-guidance)
- [Known limitations and deferred work](#known-limitations-and-deferred-work)
- [Specifications](#specifications)
- [License and contributions](#license-and-contributions)

---

## The problem

Network monitoring tools show technical measurements but miss what people actually experience. Residents, meanwhile, often have no reliable way to report connectivity problems, especially when the connection itself is down, or to find out whether the network was really affected.

JiraniNet bridges that gap:

- **Network administrators** see node health, anomaly alerts and resident reports checked against telemetry, so they can tell confirmed problems from unverified ones and from places the network cannot see (blind spots).
- **Residents** can report problems even while offline, follow what happened to their reports, and ask questions about their connection in plain language.

## Current status

**Live demo:** [https://jiraninet.onrender.com](https://jiraninet.onrender.com)

The MVP described in the v1.2 specifications is implemented, **deployed and live on Render**, with a Neon PostgreSQL database. It can also be run locally with SQLite (see [Local setup](#local-setup)). Every requirement's as-built status is recorded in [requirements.md §0](.kiro/specs/jiraninet/requirements.md) and the actual architecture in [design.md §0](.kiro/specs/jiraninet/design.md). Network telemetry is **simulated**; JiraniNet is not connected to real network equipment.

Sign-in uses two shared master access tokens (one per role), which the browser exchanges for signed, expiring session tokens. This is a demonstration access model and is **not a substitute for per-user accounts**. See [Authentication](#authentication) and [Known limitations](#known-limitations-and-deferred-work).

---

## Implemented features

### NetworkWatch: monitoring and anomaly detection
- 13 simulated network nodes across 5 zones, with 7 days of seeded telemetry (5-minute intervals) and live telemetry every 60 seconds.
- Latency, packet loss, throughput and up/down status for every node.
- Statistical anomaly detection against a 7-day, same-hour baseline. One active alert per node and metric; alerts resolve when readings return to normal.
- Admin Overview with optional automatic refresh (30 s, 1 min or 5 min), configured in admin Settings.

### Resident reporting and telemetry correlation
- Residents report a zone, issue type, description and when the problem happened.
- Each report is immediately checked against telemetry from every node in the zone for the 15 minutes before the reported time, and classified as:
  - **Corroborated:** telemetry shows a matching anomaly.
  - **Unverified:** telemetry exists but shows no matching anomaly.
  - **Blind Spot:** not enough telemetry to judge.
- Each assessment stores its evidence and a summary.

### Timestamp confidence
Derived from the delay between when the resident says the issue happened and when the server received the report:

| Level | Delay |
|---|---|
| High | 0 to 15 minutes |
| Medium | more than 15, up to 60 minutes |
| Low | more than 60 minutes |
| Unknown | invalid timestamps |

Occurrence times more than 5 minutes in the future are rejected with a clear message. Confidence is informational only and never changes the correlation outcome.

### Admin report assessment, reassessment and history
- Community Reports lists every report with its outcome and timestamp confidence.
- The report detail page shows the full report, the complete assessment history (oldest first, latest marked, initial assessment distinguished from reassessments) and a telemetry evidence table.
- Administrators can **reassess** a report against the latest telemetry; earlier assessments are kept.

### Network simulation controls (admin)
The Network Simulation page shows the simulation state and lets an administrator start or stop the simulation and switch scenarios:

- `normal`: metrics follow each node's baseline.
- `high_latency_packet_loss`: all nodes get 3× latency, at least 12% packet loss and halved throughput.
- `node_downtime`: the configured downtime nodes (Node B2 and Node D1 by default) report DOWN.

Scenario changes apply from the next simulation cycle. The scenario is held in memory and returns to `normal` when the server restarts.

### Jirani AI
- A floating chat assistant on every signed-in admin and resident page.
- Admins get answers grounded in node-level alerts and telemetry; residents get zone-level answers without node names or raw values.
- Admin and resident conversations are kept separate.
- Provider modes: **mock** (default, no key needed), **Gemini** and **OpenAI**. If the selected provider's API key is missing, JiraniNet falls back to mock.

### OfflineConnect

**Verified: offline page and form access.**
- Resident pages, their scripts and the stylesheet are cached by a service worker after the first online visit, so the resident pages and the report form open without a connection.

**Implemented, not yet independently verified end to end: offline report synchronization.** The behaviour below is what the code is designed to do and is covered by the Node unit tests in `tests/frontend/offline-sync.test.mjs`. It has not been independently verified against the deployed site in real offline conditions.
- Reports made offline, or during a temporary server problem, are saved in the browser (IndexedDB) and are intended to be sent when a resident page loads, when the connection returns, on a retry timer, or with **Sync Now** on the Offline Reports page.
- Every retry resends the report's original idempotency key, so the server should never create the same report twice.
- Statuses: Pending, Syncing, Synced, Failed (with the server's explanation) and Sign-in required (when the session has expired). Synchronization does not delete saved reports.
- No access or session tokens are written to IndexedDB; sending a saved report needs a valid resident session in the browser.

### Authentication
- Two roles, **administrator** and **resident**. Each role has one shared master access token, set on the server as `JIRANINET_ADMIN_TOKEN` and `JIRANINET_RESIDENT_TOKEN`.
- **Signed sessions.** The sign-in pages send the master token once to `POST /api/auth/session`, which returns a signed, expiring session token (HMAC-SHA256, prefix `jns1.`). The browser stores only this session token, never the master token. A session token cannot be used to obtain a new one, so sessions always end at their expiry.
- **Signing key.** Session tokens are signed with `JIRANINET_SESSION_SECRET` (at least 32 characters). On Render this secret is required; without it, browser sign-in is disabled (HTTP 503). In local development only, if the secret is unset, a key is derived from the two master tokens (each must be at least 16 characters and not a placeholder). Changing the secret, or in development either master token, signs every browser out.
- **Remember me.** Without it, the session token is kept in `sessionStorage` only, lasts up to 12 hours (`JIRANINET_SESSION_TTL_HOURS`) and ends when the tab closes. With it, the session lasts up to 7 days (`JIRANINET_REMEMBER_TTL_DAYS`) and a copy with its expiry is also kept in `localStorage`, so it survives closing the browser. Expired remembered sessions are discarded; signing out, or any 401 response, clears both copies.
- **Resident identity.** Every resident session maps to one fixed, server-side resident identity, `live_demo_resident` ("Live Demo Resident"). It is not derived from the resident token and is never supplied by the browser, so rotating `JIRANINET_RESIDENT_TOKEN` does not change which reports the resident owns. Because the resident token is shared, everyone who signs in as a resident acts as this same resident.
- The server checks every request's role: residents cannot use admin endpoints, and resident endpoints only return the live resident's own reports. API clients can still authenticate with a master token as the bearer token.

---

## Application pages

Start at `http://127.0.0.1:8000/` and choose **Administrator** or **Resident**.

### Administrator (sign in at `/login.html`)

| Page | What it does |
|---|---|
| Overview (`dashboard.html`) | Network summary, alert summary, five most recent community reports, manual and automatic refresh |
| Performance (`performance.html`) | Average latency, throughput and packet loss |
| Network Nodes (`nodes.html`) | Every node with status and latest metrics |
| Alerts (`alerts.html`) | Active and resolved anomaly alerts with filtering |
| Simulation (`simulation.html`) | Simulation state, scenarios, start and stop |
| Community Reports (`admin-reports.html`) | All resident reports with outcomes and timestamp confidence |
| Report Details (`report-detail.html?id=…`) | Full report, assessment history and Reassess |
| AI Insights (`ai-insights.html`) | Rule-based network summary, reports by zone and suggested actions |
| Settings (`settings.html`) | Auto refresh, panel visibility, AI provider info, sign out |

### Resident (sign in at `/resident-login.html`)

| Page | What it does |
|---|---|
| Overview (`resident-dashboard.html`) | Report counts and shortcuts |
| Connectivity (`connectivity.html`) | Community network status |
| Report an Issue (`reports.html`) | Submit a connectivity report (works offline) |
| My Reports (`my-reports.html`) | Your submitted reports, assessment and time accuracy |
| Offline Reports (`offline-reports.html`) | Reports saved on this device, their sync status and Sync Now |
| Profile (`resident-profile.html`) | Account information and activity |
| Settings (`resident-settings.html`) | Preferences and sign out |

Residents cannot see simulation controls, reassessment, other residents' reports or admin-only evidence.

---

## Technology stack

| Area | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Database | SQLAlchemy. **Local development:** SQLite (default, tables created automatically). **Production:** Neon PostgreSQL via Psycopg 3 |
| Migrations | Alembic (PostgreSQL schema only); `scripts/migrate_sqlite_to_postgres.py` copies a SQLite database into an empty PostgreSQL database |
| Hosting | Render (production) |
| Configuration | python-dotenv locally; environment variables on the host in production |
| Frontend | Multi-page HTML, CSS and vanilla JavaScript served by FastAPI |
| Offline | Service worker, IndexedDB |
| AI | Provider abstraction with mock, Gemini (`google-genai`) and OpenAI (`openai`) providers |
| Testing | pytest (unit, integration and optional PostgreSQL tests), Node's built-in test runner for offline sync and browser sessions |
| Specifications | Kiro specs in `.kiro/specs/jiraninet/` |

## Project structure

```text
JiraniNet/
├── .kiro/specs/jiraninet/
│   ├── requirements.md      # Requirements v1.2 (§0: implementation status)
│   └── design.md            # Design v1.2 (§0: as-built architecture)
├── backend/
│   ├── auth/                # Master-token and signed-session authentication, role checks
│   ├── models/              # SQLAlchemy models
│   ├── routers/             # API routes (alerts, dashboard, insights, reports, ai, simulation, health)
│   ├── schemas/             # Pydantic request and response schemas
│   ├── seed/                # Node, telemetry, resident and demo report seeders
│   ├── services/            # Anomaly detection, alerts, correlation, simulation, resident
│   │   └── providers/       #   identity, timestamp confidence and AI (mock, Gemini, OpenAI)
│   ├── config.py
│   ├── database.py
│   └── main.py              # FastAPI app, page routes and startup
├── frontend/
│   ├── *.html               # 19 admin, resident and public pages
│   ├── css/style.css
│   ├── js/                  # Page scripts and shared components
│   ├── assets/
│   └── sw.js                # Service worker
├── migrations/              # Alembic environment and versions (PostgreSQL schema)
├── scripts/                 # SQLite-to-PostgreSQL migration utility
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── postgres/            # Optional PostgreSQL tests (skipped unless TEST_DATABASE_URL is set)
│   ├── frontend/            # OfflineConnect sync and session tests (Node)
│   └── conftest.py
├── .env.example
├── .python-version
├── alembic.ini
├── pytest.ini
├── requirements.txt
└── README.md
```

---

## Local setup

### Prerequisites

- **Python:** `.python-version` specifies **Python 3.14.5**, the version the project has been developed and tested with.
- **Node.js:** only needed for the frontend tests and syntax checks (tested with Node 24).
- Git and Windows PowerShell (the commands below are for PowerShell).

### 1. Clone the repository

```powershell
git clone https://github.com/natasha666-collab/JiraniNet.git
cd JiraniNet
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

If PowerShell blocks the activation script, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once, or call `.\.venv\Scripts\python.exe` directly instead of `python`.

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure the environment

```powershell
Copy-Item .env.example .env
```

Then edit `.env`:

- **Replace both master tokens.** `JIRANINET_ADMIN_TOKEN` and `JIRANINET_RESIDENT_TOKEN` are what administrators and residents type to sign in. Use long random values, for example:

  ```powershell
  python -c "import secrets; print(secrets.token_hex(32))"
  ```

  If `JIRANINET_SESSION_SECRET` is left empty, the `change-me-…` placeholders from `.env.example` cannot be used to derive a signing key, so browser sign-in stays disabled until both tokens are replaced.

- **Session secret (optional locally).** `JIRANINET_SESSION_SECRET` signs browser session tokens. Locally you can leave it empty, and a key is derived from the two master tokens. To set one (at least 32 characters, never reuse a master token):

  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

- **AI provider.** `AI_PROVIDER=mock` works with no key. To use a real provider:
  - Gemini: install `google-genai` (`python -m pip install google-genai`), set `AI_PROVIDER=gemini` and uncomment `GEMINI_API_KEY`.
  - OpenAI: install `openai` (`python -m pip install openai`), set `AI_PROVIDER=openai` and uncomment `JIRANINET_AI_API_KEY`.

  These SDKs are not in `requirements.txt`. If the selected provider's key is empty, JiraniNet falls back to mock.

- `JIRANINET_DEV_NO_CACHE=1` is a development-only option that makes browser refreshes pick up edited HTML, CSS and JavaScript. Leave it at `0` otherwise.

Never commit `.env`; it is listed in `.gitignore`.

### 5. Start the application

```powershell
python -m uvicorn backend.main:app --reload
```

On startup JiraniNet automatically:

1. Creates the SQLite database and its tables (`jiraninet.db` by default, set by `DATABASE_URL`). With a PostgreSQL `DATABASE_URL`, no tables are created at startup; the schema must already exist (see [Deployment guidance](#deployment-guidance)).
2. Seeds 13 nodes and 7 days of telemetry, demo residents and demo reports, but only when the seed version (`SEED_VERSION`) has not been applied yet. The first start can take a little longer.
3. Starts the live simulation.

Then open:

- Application: `http://127.0.0.1:8000/`
- Health check: `http://127.0.0.1:8000/api/health`
- API documentation: `http://127.0.0.1:8000/api/docs`

`--reload` is for development only; restart the server after changing Python code if you run without it.

---

## Testing

Run the full Python test suite (uses an in-memory database and test tokens; it does not touch `jiraninet.db`):

```powershell
python -m pytest -q
```

The PostgreSQL tests in `tests/postgres/` are skipped unless `TEST_DATABASE_URL` is set to a direct (unpooled) URL of a **non-production** database; each run uses a temporary schema.

Run the OfflineConnect synchronization and browser session tests:

```powershell
node --test tests/frontend/offline-sync.test.mjs tests/frontend/session.test.mjs
```

Check the syntax of every frontend script and the service worker:

```powershell
Get-ChildItem frontend\js\*.js, frontend\sw.js | ForEach-Object { node --check $_.FullName; if ($LASTEXITCODE) { "FAILED: $($_.Name)" } }
```

**Latest confirmed result:**

- pytest: **303 passed, 11 skipped**.

No current confirmed results are recorded here for the Node tests or the frontend syntax check. Run the commands above to check them.

There are no automated browser tests; the user interface is verified manually.

---

## Deployment guidance

JiraniNet is deployed on **Render** as a single web service, with **Neon PostgreSQL** as the production database. The points below describe what the code requires of that deployment; they also apply to any other host.

- **Start command** used by the deployed Render service (migrations first, then the server with no `--reload` and exactly one worker):

  ```bash
  python -m alembic upgrade head && python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT --workers 1
  ```

  The server starts only if the migration succeeds. Render supplies the port in `$PORT`. The network simulation runs as a background thread inside the server process. Running more than one worker or instance would start several simulations that write duplicate telemetry.

- **Database (Neon PostgreSQL):**
  - `DATABASE_URL` is the **pooled** Neon connection string (host ends in `-pooler`). `postgres://` and `postgresql://` URLs are both accepted and use the Psycopg 3 driver.
  - `ALEMBIC_DATABASE_URL` is the **direct** (unpooled) Neon connection string (host without `-pooler`), used only for migrations. The schema is managed only by Alembic and is never created by the application itself; the start command above runs `alembic upgrade head` before the server starts. To run migrations manually:

    ```bash
    ALEMBIC_DATABASE_URL=<direct Neon URL> python -m alembic upgrade head
    ```

    If `ALEMBIC_DATABASE_URL` is unset, Alembic falls back to `DATABASE_URL`, which would run migrations over the pooled connection. Set `ALEMBIC_DATABASE_URL` in the Render environment so migrations use the direct connection.
  - On startup the app seeds nodes, telemetry, demo residents and demo reports only if the current `SEED_VERSION` has not been applied, then starts the simulation.
  - To move existing SQLite data into an empty PostgreSQL database, use `scripts/migrate_sqlite_to_postgres.py` (dry run by default; `TARGET_DATABASE_URL` must be a direct URL).

- **Environment variables:** set them in Render's environment settings rather than committing a `.env` file. Required: strong, unique `JIRANINET_ADMIN_TOKEN` and `JIRANINET_RESIDENT_TOKEN`, a separate `JIRANINET_SESSION_SECRET` of at least 32 characters, and `DATABASE_URL`. Render sets `RENDER=true`, which makes the session secret mandatory: without it, browser sign-in returns HTTP 503. Keep `JIRANINET_DEV_NO_CACHE` at `0`. See `.env.example` for every option.

- **HTTPS:** serve the site over HTTPS (Render does this by default). Browsers only allow service workers (and therefore OfflineConnect) on HTTPS or `localhost`, and tokens are sent in request headers. The service worker is served from the site root (`/sw.js`), so the app must run at the root of its domain.

- **Access model:** the two master tokens are shared by everyone in a role. Do not use this access model to protect real personal data.

---

## Known limitations and deferred work

### Limitations of the current implementation
- **Shared access tokens:** one master token per role, shared by everyone in that role. Signed sessions keep the master token out of the browser, but there are no per-user accounts. All residents act as the single `live_demo_resident` identity, so reports and AI conversations are not isolated between different people.
- **Remember me storage:** a remembered session token is kept in `localStorage` until it expires (7 days by default), so anyone with access to that browser profile can use it until then or until the user signs out.
- **Offline synchronization** has not been independently verified end to end on the deployed site (see [OfflineConnect](#offlineconnect)).
- **Simulated telemetry only;** the scenario resets to `normal` on restart.
- **Correlation window:** only the 15 minutes before the reported time; `no_signal` checks uptime only.
- Alerts for latency, packet loss and throughput stay active while a node is DOWN.
- Lists (alerts, reports) have no pagination.
- Synchronization only runs while a resident page is open. The service worker is registered from three resident pages, and the app has no web app manifest, so it cannot be installed.
- Automatic refresh applies to the admin Overview only.
- Most API errors use FastAPI's standard `{"detail": ...}` format.

### Deferred beyond the current MVP (not implemented)
- Telemetry history charts.
- Admin report filters and a side-by-side assessment comparison.
- Background Sync and cached help pages.
- Content-Security-Policy and `no-store` headers.
- Per-resident accounts.
- Persisted simulation state.
- AI answers about older incidents and an AI history endpoint.
- Property-based and browser tests.

The full status of every requirement is in [requirements.md §0](.kiro/specs/jiraninet/requirements.md).

---

## Specifications

- [Requirements specification (v1.2)](.kiro/specs/jiraninet/requirements.md): original requirements plus §0 implementation status.
- [Design specification (v1.2)](.kiro/specs/jiraninet/design.md): original design plus §0 as-built architecture, which takes precedence where they differ.

## License and contributions

This repository is licensed under the MIT License. See [LICENSE](LICENSE).

There is no contribution guide. This is a solo hackathon project.

---

**Connecting communities. Understanding networks. Empowering people.**
