# JiraniNet — Design Specification

**Version:** 1.2

**Date:** 2 December 2026

**Author:** Solo developer — Kiroween 2026 Hackathon

**Based on:** Requirements Specification v1.2

**Status:** MVP implemented — §0 describes the as-built architecture

---

## Revision History

| Version | Date | Changes |
|---|---|---|
| 1.0 | 14 Nov 2026 | Initial design specification |
| 1.1 | 14 Nov 2026 | Applied approved technical decisions: TD-01 sessionStorage docs; TD-02 mock-first AI provider, configurable model; TD-05 seed-version marker, 5-minute interval (26,208 records); TD-06 CSP nonce/hash approach; Technical Decision Register added |
| 1.2 | 2 Dec 2026 | Added §0 As-Built Architecture from a code-level audit. §0 supersedes sections 1–15 wherever they differ (single-page app, `/static/` paths, `CorrelationEngine`/`TelemetryManager` classes, `/api/nodes*` and `/api/admin/*` routes, simulation registry and `simulation_state` table, Background Sync, CSP middleware, Chart.js). |

---

## 0. As-Built Architecture (v1.2)

**Precedence:** this section describes the implementation as of 2 December 2026. Sections 1–15 record the original plan. Where they conflict with §0 (for example the single-page app, `/static/` paths, `CorrelationEngine`/`TelemetryManager` classes, `/api/nodes*` and `/api/admin/*` routes, the simulation registry and `simulation_state` table, Background Sync, CSP middleware and Chart.js), **§0 is authoritative** and those planned items are not implemented.

### 0.1 Components

| Layer | Actual implementation |
|---|---|
| Frontend | Multi-page static HTML (`frontend/*.html`), one stylesheet (`frontend/css/style.css`), vanilla JS in `frontend/js/`. Served by FastAPI through explicit page routes plus `/css`, `/js`, `/assets` `StaticFiles` mounts and `/sw.js`. |
| Backend | FastAPI app factory `backend/main.py` (`create_app`), routers under `/api`, global handler for unhandled errors, optional dev middleware adding `Cache-Control: no-cache` to HTML/CSS/JS when `JIRANINET_DEV_NO_CACHE=1`. |
| Database | SQLite via SQLAlchemy (`backend/database.py`, foreign keys on, WAL). Timestamps stored as ISO-8601 text. |
| Background work | One `NetworkSimulation` thread (`backend/services/simulation.py`) started and stopped in the lifespan. |
| AI | `AIService` (`backend/services/ai_service.py`) with providers mock / OpenAI / Gemini (`backend/services/providers/`). |

### 0.2 Backend modules

- **Routers** (`backend/routers/`): `health.py`, `alerts.py`, `dashboard.py`, `insights.py`, `reports.py`, `ai.py`, `simulation.py`.
- **Services** (`backend/services/`):
  - `anomaly_detection.py`: `calculate_baseline`, `evaluate_metric`, `evaluate_telemetry_record`.
  - `alert_manager.py`: `process_alert`.
  - `report_correlation.py`: `assess_report`, `save_correlation_assessment`.
  - `simulation.py`: `NetworkSimulation` and `VALID_SCENARIOS`.
  - `timestamp_confidence.py`.
  - `resident_identity.py`.
  - `ai_service.py` and `providers/{base,factory,mock_provider,openai_provider,gemini_provider}.py`.
- **Models** (`backend/models/`):
  - `network_node.py`, `telemetry_record.py` (`node_id` → network_nodes)
  - `alert.py` (`node_id` → network_nodes)
  - `resident.py`, `resident_report.py` (`resident_id` → residents)
  - `correlation_record.py` (`report_id` → resident_reports)
  - `ai_conversation.py` (`user_id`, `role`) and `ai_message.py` (`conversation_id` → ai_conversations)
  - `seed_meta.py`
- **Schemas:** `schemas/resident_report.py` (create, response with computed confidence, detail) and `schemas/correlation.py`.
- **Seeders:** `seed/seeder.py` (13 nodes, 7 days of telemetry, keyed on `seed_meta` version), `resident_seeder.py`, `report_seeder.py`.

### 0.3 API routes (all under `/api`)

| Method | Path | Access | Notes |
|---|---|---|---|
| GET | `/health` | Public | |
| GET | `/dashboard/overview`, `/dashboard/performance`, `/dashboard/nodes` | Admin | |
| GET | `/alerts`, `/alerts/{id}` | Admin | `status=active\|resolved`; no pagination |
| GET | `/insights/summary`, `/insights/config` | Admin | Config returns provider and model only |
| GET | `/simulation/status` | Admin | running, scenario, interval, scenarios, downtime targets |
| POST | `/simulation/scenario` | Admin | `{"scenario": ...}`; unknown or empty → 422; repeat → `changed:false` |
| POST | `/simulation/start`, `/simulation/stop` | Admin | Idempotent; serialised by a lock; stop returns 503 if the thread does not stop in time |
| POST | `/reports` | Resident | 201 new; 200 existing report for a repeated `idempotency_key`; 409 if the key belongs to another resident; 422 validation (incl. future `occurred_at`) |
| GET | `/reports/mine`, `/reports/profile`, `/reports/connectivity/summary` | Resident | |
| GET | `/reports` | Admin | All reports |
| GET | `/reports/{id}`, `/reports/{id}/history` | Admin, or resident for own reports (403 otherwise) | Detail includes latest `outcome` and `rationale`; history oldest first |
| POST | `/reports/{id}/reassess` | Admin | 200 with the new `reassessment` record |
| POST | `/ai/chat` | Admin or resident | `{question, conversation_id?}`; 400, 404 (conversation not found for this owner and role), 503 |
| GET | `/docs`, `/redoc`, `/openapi.json` | Public | |

Report responses include `timestamp_confidence` (`high`/`medium`/`low`/`unknown`) and `submission_delay_minutes`.

### 0.4 Authentication

- **Tokens:** `backend/auth/dependencies.py`. `get_current_role` compares the bearer token with `JIRANINET_ADMIN_TOKEN` or `JIRANINET_RESIDENT_TOKEN` (`hmac.compare_digest`). `require_admin` and `require_resident` return 403 for the wrong role.
- **Resident identity:** an HMAC of the resident token, mapped to a single "live resident" (`get_or_create_live_resident`). All holders of the demo resident token share one identity.
- **Browser storage:**
  - `sessionStorage`: tokens (`jiraninet_admin_token`, `jiraninet_resident_token`) and chat state.
  - `localStorage`: admin settings (`jiraninet_admin_settings`, `jiraninet_admin_last_auto_refresh`) and resident settings.

### 0.5 Frontend pages and shared scripts

- **Public:** `index.html`, `login.html`, `resident-login.html`.
- **Admin:**
  - `dashboard.html` (Overview + Community Reports panel)
  - `performance.html`, `nodes.html`, `alerts.html`
  - `simulation.html`
  - `admin-reports.html`, `report-detail.html`
  - `ai-insights.html`, `settings.html`
- **Resident:** `resident-dashboard.html`, `connectivity.html`, `reports.html` (form only), `my-reports.html` (history only), `offline-reports.html`, `resident-profile.html`, `resident-settings.html`.
- **Shared scripts:**
  - `resident-nav.js`: mobile sidebar with backdrop, ✕ close, Escape and close-on-link. Used by admin and resident pages despite its name.
  - `admin-refresh-status.js`: status line and Auto Refresh disabled time.
  - `admin-reports-shared.js`: report API calls, report cards, outcome and confidence labels.
  - `jirani-chat.js`: AI widget. Role taken from `data-role`.
  - `offline-db.js`: IndexedDB wrapper.
  - `offline-sync.js`: shared synchronization.
  - `sw-register.js`: service worker registration.

### 0.6 Simulation

`app.state.simulation` points to the single `NetworkSimulation`.
- **Scenarios:** `normal`, `high_latency_packet_loss` and `node_downtime` (see requirements §0.1).
- **State:** the scenario is held in memory behind a lock and applies from the next cycle. It is not persisted: a restart returns to `normal` with the worker running.

### 0.7 Correlation, timestamp confidence and reassessment

- **When it runs:** `POST /api/reports` saves the report and runs `save_correlation_assessment(..., "initial")` in the same transaction.
- **How it decides:** `assess_report` evaluates every zone node for the issue's metrics in `[occurred_at − 15 min, occurred_at]` against a 7-day same-hour baseline. Any sufficient anomaly gives Corroborated (`other` needs two metrics). Evidence with no anomaly gives Unverified. No sufficient evidence gives Blind Spot.
- **Storage:** results are stored as insert-only `correlation_records` with a JSON `rationale` (summary, metrics, evidence).
- **Reassessment:** inserts a new `reassessment` record.
- **Admin detail page:** `report-detail.html` reads `/reports/{id}` and `/reports/{id}/history` and offers Reassess.
- **Timestamp confidence:** computed on read from `occurred_at` and `submitted_at` (UTC). Thresholds: 15 min (High), 60 min (Medium), above that Low. Occurrence times more than 5 minutes ahead are tolerated as clock skew up to that limit, and rejected at submission beyond it. Confidence never influences correlation.

### 0.8 OfflineConnect and service worker

- **IndexedDB:** database `jiraninet-offline`, store `pending_reports`, keyed by `idempotency_key`, indexes on `status` and `created_at`. Report fields include `status`, `attempts`, `next_retry_at`, `sync_started_at`, `last_error` and `synced_at`. No tokens are stored.
- **Report form** (`reports.js`): saves to IndexedDB as `pending` when offline, on a network error, or on 408/429/5xx. The original key is kept.
- **Sync** (`offline-sync.js`, all resident pages):
  - **Triggers:** page load, `online`, a retry timer, and Sync Now on Offline Reports.
  - **Concurrency:** one run at a time, using an in-page flag plus `navigator.locks` (`ifAvailable`).
  - **Outcomes:** 200/201 → `synced`. Network error, 408, 429 or 5xx → `pending` with backoff (30 s × 2^(n−1), max 10 min). 401/403 → `auth_required`, which stops the run and is retried only on page load or Sync Now. Other 4xx → `failed` with the server's message.
  - **Stale runs:** a report left in `syncing` for more than 2 minutes is retried.
  - **Deletion:** sync never deletes reports.
- **Service worker** (`sw.js`, cache `jiraninet-static-v11`):
  - **Precache:** resident pages and their scripts, including `offline-sync.js`, `resident-nav.js`, `jirani-chat.js` and `offline-db.js`.
  - **Strategy:** pages cache-first, `/css/` and `/js/` network-first with cache fallback.
  - **Never handled:** `/api/*` and non-GET requests. There is no Background Sync, push or manifest.

### 0.9 Jirani AI

- **Provider:** chosen per request by `providers/factory.py` from `AI_PROVIDER`. It falls back to mock when the selected key is missing.
- **Context by role:** admins get node-level alert and telemetry detail. Residents get zone-level context without node names or values.
- **Resident responses:** `context_references` is blanked.
- **Conversations:** scoped by owner (`1` for admin, the live resident id for residents) and by role. Admin and resident sessions use separate tokens and separate browser chat state.

### 0.10 Not implemented (deferred beyond the current MVP)

- **Telemetry and reports:** telemetry history endpoint and charts; admin report filters and pagination; side-by-side assessment comparison.
- **Offline and PWA:** Background Sync; cached FAQ/contact pages; web app manifest and icons.
- **Security:** CSP and `no-store` headers; per-resident accounts and isolation.
- **Backend behaviour:** persisted simulation state; the §11.2 payload-conflict 409; the correlation-failure Blind Spot fallback; the zero standard deviation guard.
- **AI:** historical incident retrieval and an AI history endpoint.
- **Tests:** property-based and browser tests.

---

## Table of Contents

1. [System Overview](#1-system-overview)
2. [High-Level Architecture](#2-high-level-architecture)
3. [Backend Design](#3-backend-design)
4. [Frontend Design](#4-frontend-design)
5. [Database Design](#5-database-design)
6. [API Design](#6-api-design)
7. [Correlation and Anomaly Detection Design](#7-correlation-and-anomaly-detection-design)
8. [Authentication and Security Design](#8-authentication-and-security-design)
9. [OfflineConnect and PWA Design](#9-offlineconnect-and-pwa-design)
10. [Jirani AI Design](#10-jirani-ai-design)
11. [Network Simulation Design](#11-network-simulation-design)
12. [Testing Strategy](#12-testing-strategy)
13. [Implementation Sequence](#13-implementation-sequence)
14. [Requirements Traceability](#14-requirements-traceability)
15. [Technical Decisions and Risks](#15-technical-decisions-and-risks)

---

## 1. System Overview

### 1.1 Purpose

JiraniNet is a single-origin web application that combines simulated network telemetry, resident-reported connectivity experiences and AI-assisted analysis into one demonstrable platform. Its central innovation — the Resident Ground-Truth Correlation engine — classifies every resident report against objective telemetry evidence and stores a permanent, immutable record of that classification and its supporting evidence.

The platform has two user roles (Administrator, Resident) and four capabilities (NetworkWatch, Resident Ground-Truth Correlation, Jirani AI, OfflineConnect). The initial version uses entirely simulated telemetry.

### 1.2 Major Components

| Component | Responsibility |
|---|---|
| **FastAPI backend** | All business logic: report ingestion, correlation analysis, telemetry storage, anomaly detection, AI context retrieval, simulation lifecycle, authentication middleware |
| **SQLite database** | Persistent storage for all entities: nodes, telemetry, alerts, reports, correlation analyses, AI conversations |
| **Simulation service** | Background thread generating periodic telemetry; manages scenario transitions; invokes Anomaly Detection Service |
| **Anomaly Detection Service** | Shared module evaluating metric values against statistical baselines; used by both simulation and correlation engine |
| **Correlation engine** | Evaluates resident reports per-node per-metric; produces Corroborated / Unverified / Blind Spot classifications with full evidence |
| **AI service** | Provider-independent interface for LLM interaction; handles context retrieval, prompt construction and grounding constraints |
| **Frontend SPA** | HTML/CSS/JavaScript single-page application; renders all four capability views; registers the Service Worker |
| **Service Worker** | Controls caching strategy; handles Background Sync where available; intercepts GET requests for offline support |
| **IndexedDB store** | Browser-side queue for offline resident reports; source of truth for pending sync state |

### 1.3 User Roles and Interactions

**Administrator:** Accesses the application via a browser. Interacts with the NetworkWatch dashboard, the correlation analysis inspector, the reassessment trigger, the simulation control panel and the Jirani AI interface. All requests carry the admin demo token in the `Authorization` header.

**Resident:** Accesses the OfflineConnect portal and the Jirani AI interface. Submits connectivity reports online or offline. All requests carry the resident demo token in the `Authorization` header. Report ownership is enforced server-side.

### 1.4 Technology Stack with Justification

| Technology | Role | Justification |
|---|---|---|
| **Python 3.11+** | Backend language | Required by spec; strong ecosystem for data analysis; async support in FastAPI |
| **FastAPI** | Web framework | Required by spec; native async, automatic OpenAPI docs, clean dependency injection for auth middleware |
| **SQLite** | Database | Required by spec; zero-config, file-based, adequate for single-machine hackathon; SQLAlchemy abstracts it cleanly |
| **SQLAlchemy 2.x (ORM)** | Database access | Required by spec; prevents raw SQL; enables clean model definitions; supports FK constraints |
| **Pandas / NumPy** | Baseline computation | Required by spec; vectorised mean/std operations on telemetry DataFrames are correct and fast |
| **Uvicorn** | ASGI server | Standard FastAPI deployment server; supports lifespan events for thread lifecycle management |
| **HTML / CSS / JavaScript (vanilla)** | Frontend | Required by spec; no build toolchain needed; reduces solo-developer complexity |
| **Chart.js** | Visualisations | Required by spec; CDN-deliverable; straightforward time-series charts |
| **Service Worker + Cache API** | Offline caching | Required by spec; browser-native PWA mechanism |
| **IndexedDB** | Offline report queue | Required by spec; browser-native persistent storage |
| **LLM API (configurable)** | AI responses | Required by spec; provider selected via config; isolated behind AIProvider abstraction |
| **Pytest** | Backend testing | Required by spec |
| **Hypothesis** | Property-based testing | Required by spec |

---

## 2. High-Level Architecture

### 2.1 Architecture Diagram

```mermaid
graph TB
    subgraph Browser
        SPA["Frontend SPA\n(HTML/CSS/JS)"]
        SW["Service Worker"]
        IDB["IndexedDB\n(offline queue)"]
        SPA -- "registers" --> SW
        SPA -- "reads/writes" --> IDB
        SW -- "cache-first\n(static assets)" --> StaticCache["Static Asset Cache"]
        SW -- "network-first\n(GET API)" --> BackendAPI
        SW -- "bypass\n(POST/PUT/PATCH/DELETE)" --> BackendAPI
    end

    subgraph FastAPI Backend
        BackendAPI["API Routes\n(FastAPI)"]
        AuthMW["Auth Middleware\n(demo token check)"]
        ReportMgr["Report Manager"]
        CorrEngine["Correlation Engine"]
        AnomalyDS["Anomaly Detection\nService"]
        AlertMgr["Alert Manager"]
        SimSvc["Simulation Service\n(background thread)"]
        AISvc["AI Service\n(AIProvider interface)"]
        TelemetryMgr["Telemetry Manager"]
        BackendAPI --> AuthMW
        AuthMW --> ReportMgr
        AuthMW --> TelemetryMgr
        AuthMW --> AlertMgr
        AuthMW --> AISvc
        AuthMW --> SimSvc
        ReportMgr --> CorrEngine
        CorrEngine --> AnomalyDS
        SimSvc --> TelemetryMgr
        SimSvc --> AnomalyDS
        AnomalyDS --> AlertMgr
    end

    subgraph Database ["SQLite Database"]
        DB[("SQLite\n(SQLAlchemy ORM)")]
    end

    subgraph External
        LLM["LLM API\n(OpenAI / Gemini / etc.)"]
    end

    BackendAPI <--> DB
    AISvc --> LLM
```

### 2.2 Frontend Architecture

The frontend is a vanilla JavaScript single-page application (SPA) served as static files by FastAPI. Navigation between views is handled client-side by swapping visible sections rather than full page loads, keeping the Service Worker and IndexedDB state alive across navigation.

There is no frontend framework (no React, Vue or Angular). This eliminates a build pipeline and reduces solo-developer overhead, which is appropriate for the hackathon timeline.

The Service Worker is registered at the root scope (`/sw.js`) so it can intercept all same-origin requests.

### 2.3 Backend Architecture

The FastAPI application uses a lifespan context manager to start the simulation background thread on startup and stop it cleanly on shutdown. All routes are grouped by domain in separate router modules. Auth middleware is implemented as a FastAPI dependency injected at the router level, so it can be replaced without touching route handlers.

The correlation engine runs asynchronously (via `asyncio.create_task` or `BackgroundTasks`) immediately after a report is persisted, satisfying the 5-second SLA (FR-RC-001).

### 2.4 Database Architecture

A single SQLite file (`jiraninet.db`) holds all application data. SQLAlchemy ORM models map directly to the data models in the requirements specification. Foreign key enforcement is enabled explicitly on each connection (SQLite requires `PRAGMA foreign_keys = ON`). The database is created and seeded by a startup routine that checks whether seed data already exists before inserting.

### 2.5 AI Integration Architecture

An abstract `AIProvider` base class defines the interface. A single concrete implementation (e.g. `OpenAIProvider`) is instantiated at startup based on the `AI_PROVIDER` config value. The AI service layer handles context retrieval from the database, prompt construction, provider invocation and response formatting. The provider implementation is the only module that imports the LLM client library.

### 2.6 Network Simulation Architecture

A `SimulationService` class manages a single `threading.Thread`. It is started via the FastAPI lifespan event and stopped by setting a threading event flag. A module-level registry (a dict keyed by application instance) prevents duplicate threads during Uvicorn's development-mode reload. The simulation reads the current scenario from an in-memory state object (also persisted to a lightweight config table so it survives restarts).

### 2.7 PWA and Offline Architecture

The Service Worker (`/static/sw.js`) implements two cache strategies:

- **Cache-first** for all files under `/static/` (HTML, CSS, JS, fonts, icons).
- **Network-first / no-cache** for all requests to `/api/`. GET requests to `/api/` are fetched from the network and not stored. POST/PUT/PATCH/DELETE requests pass through without interception.

Offline reports are stored in IndexedDB under the `jiraninet` database, `pending_reports` object store. Background Sync registers the tag `sync-reports`; the online-event fallback calls the same sync function.

### 2.8 Component Communication

| Communication | Mechanism |
|---|---|
| Browser ↔ Backend | HTTP REST over JSON (fetch API) |
| Auth | `Authorization: Bearer <token>` header on every API request |
| Correlation trigger | FastAPI `BackgroundTasks` after POST /api/reports |
| Simulation → DB | Direct SQLAlchemy session within the simulation thread |
| Simulation → Alert | Calls `AnomalyDetectionService.evaluate()` after each cycle |
| AI context retrieval | Direct SQLAlchemy queries within the AI service |
| SW ↔ IndexedDB | Browser-native APIs within the Service Worker and page scripts |

---

## 3. Backend Design

### 3.1 Module Responsibilities and Dependencies

```
backend/
├── main.py                  # FastAPI app, lifespan, router registration
├── config.py                # All configuration values (thresholds, tokens, timezone, etc.)
├── database.py              # SQLAlchemy engine, session factory, FK pragma
├── models/
│   ├── __init__.py
│   ├── node.py              # NetworkNode ORM model
│   ├── telemetry.py         # TelemetryRecord ORM model
│   ├── alert.py             # Alert ORM model
│   ├── report.py            # ResidentReport ORM model
│   ├── correlation.py       # CorrelationAnalysis ORM model
│   └── ai.py                # AIConversation, AIMessage ORM models
├── schemas/
│   ├── __init__.py
│   ├── report.py            # Pydantic request/response schemas for reports
│   ├── telemetry.py         # Pydantic schemas for telemetry/nodes
│   ├── alert.py             # Pydantic schemas for alerts
│   ├── correlation.py       # Pydantic schemas for correlation analyses
│   └── ai.py                # Pydantic schemas for AI conversations
├── auth/
│   ├── __init__.py
│   └── dependencies.py      # get_current_role(), require_admin(), require_resident()
├── routers/
│   ├── __init__.py
│   ├── nodes.py             # GET /api/nodes, GET /api/nodes/{id}/telemetry
│   ├── alerts.py            # GET /api/alerts
│   ├── reports.py           # POST /api/reports, GET /api/reports (resident), GET /api/admin/reports
│   ├── correlation.py       # GET /api/admin/reports/{id}/analyses, POST reassessment
│   ├── simulation.py        # GET/POST /api/admin/simulation/scenario
│   └── ai.py                # POST /api/ai/chat
├── services/
│   ├── __init__.py
│   ├── anomaly.py           # AnomalyDetectionService (shared)
│   ├── correlation.py       # CorrelationEngine
│   ├── alert.py             # AlertManager
│   ├── simulation.py        # SimulationService + SimulationThread
│   ├── telemetry.py         # TelemetryManager (baseline queries)
│   ├── ai_service.py        # AIService (context retrieval, prompt construction)
│   └── providers/
│       ├── __init__.py
│       ├── base.py          # Abstract AIProvider
│       ├── mock_provider.py # MockAIProvider — returns deterministic canned responses; default when AI_PROVIDER=mock or no key set
│       └── openai_provider.py  # Concrete OpenAI implementation
└── seed/
    ├── __init__.py
    └── seeder.py            # Idempotent seeder: 13 nodes + 7-day telemetry at 5-min intervals (26,208 records per node); seed_meta version guard; optional CLI reset
```

### 3.2 Authentication and Authorization

**Module:** `auth/dependencies.py`

Three FastAPI dependencies are defined:

- `get_current_role(authorization: str = Header(...))` — validates the token against config values; returns `"admin"` or `"resident"` or raises HTTP 401.
- `require_admin(role = Depends(get_current_role))` — raises HTTP 403 if role is not admin.
- `require_resident(role = Depends(get_current_role))` — raises HTTP 403 if role is not resident.

The `resident_session_id` for a new report is set within the POST /api/reports route handler by calling `get_current_role()` and using the raw token value directly — it is never read from the request body (FR-AUTH-007, SR-011).

Traceability: FR-AUTH-001 through FR-AUTH-011, SR-001 through SR-004, SR-009.

### 3.3 Resident Report Management

**Module:** `routers/reports.py`

Handles report creation (POST) and resident report retrieval (GET). On POST:

1. Validate request body (Pydantic schema).
2. Extract `resident_session_id` from the Authorization header token.
3. Check for existing `client_report_id` in the database.
   - If found with matching payload: return HTTP 200 (already received).
   - If found with conflicting payload: return HTTP 409 with conflict details.
4. Insert new ResidentReport.
5. Enqueue correlation analysis via `BackgroundTasks`.

Traceability: FR-RC-001, FR-AUTH-007, FR-AUTH-011, §11.1, §11.2.

### 3.4 Network Telemetry Management

**Module:** `routers/nodes.py`, `services/telemetry.py`

`TelemetryManager` provides:
- `get_current_node_status()` — latest record per node.
- `get_node_history(node_id, start, end)` — time-range query for Chart.js.
- `get_baseline(node_id, metric, occurred_at, config)` — rolling 7-day same-hour query with temporal constraint; returns mean, σ, n.
- `get_window_telemetry(zone, window_start, window_end)` — correlation window retrieval.

Traceability: FR-NW-001 through FR-NW-004, FR-RC-002, FR-RC-004.

### 3.5 Anomaly Detection Service

**Module:** `services/anomaly.py`

Stateless service. Accepts a metric name, current value, baseline (μ, σ, n) and config. Returns an `AnomalyResult` with fields: `is_anomaly` (bool), `evidence_state` (anomaly_confirmed / no_anomaly / insufficient_evidence), `threshold_applied`, `reason`.

Both the simulation pipeline and the correlation engine import this module. Configuration is read from `config.py` in both cases (NFR-017, NFR-025).

Handles: zero-σ guard, minimum-sample guard, null values, all four metric rules.

Traceability: FR-NW-005, FR-RC-005, FR-RC-006, §8.3–§8.6.

### 3.6 Correlation Engine

**Module:** `services/correlation.py`

`CorrelationEngine.analyse(report_id, db_session)`:

1. Load the report from the database.
2. Determine evaluated metrics from the symptom-to-metric mapping.
3. Retrieve window telemetry for all nodes in the zone.
4. For each (node, metric) pair: compute baseline (temporal constraint enforced), call `AnomalyDetectionService.evaluate()`, record evidence state.
5. Aggregate evidence states to produce classification (§9.2 rules).
6. Build rationale string (§9.4).
7. Persist `CorrelationAnalysis` record.

For reassessment: same logic, same temporal constraint on baseline, `is_reassessment=True`, `triggered_by=administrator`.

Traceability: FR-RC-001 through FR-RC-016, §7, §8, §9.

### 3.7 Alert Management

**Module:** `services/alert.py`

`AlertManager.process(node_id, metric, anomaly_result, db_session)`:

1. If `anomaly_result.is_anomaly`:
   - Query for existing unresolved alert for `(node_id, metric)`.
   - If found: update `actual_value`. Do not insert.
   - If not found: insert new Alert record.
2. If not anomaly:
   - Query for existing unresolved alert.
   - If found: set `resolved_at = utcnow()`.

Traceability: FR-NW-005, FR-NW-006, FR-NW-012, §8.8, SR-014 (insert discipline).

### 3.8 AI Service and Provider Abstraction

**Module:** `services/ai_service.py`, `services/providers/base.py`, `services/providers/openai_provider.py`

`AIProvider` (abstract base class) defines one method: `complete(system_prompt: str, messages: list[dict]) -> str`.

`AIService.chat(question, role, conversation_id, db_session)`:

1. Retrieve context: last 10 relevant alerts, last 10 relevant correlation records (or historical if question references a specific period), current node status, relevant telemetry.
2. Build system prompt (grounding instructions, role-specific tone).
3. Load conversation history from `AIMessage` records.
4. Call `AIProvider.complete()`.
5. Persist user and assistant messages with `context_references`.
6. Return response.

Traceability: FR-AI-001 through FR-AI-011, §10.

### 3.9 Simulation Service

**Module:** `services/simulation.py`

`SimulationService` manages the background thread lifecycle. `SimulationThread` runs a loop:

1. Sleep for `config.SIMULATION_INTERVAL_SECONDS` (default 60).
2. Read current scenario from `SimulationState`.
3. For each active node: generate metrics based on scenario.
4. Write `TelemetryRecord` batch to database.
5. For each node's metrics: call `AlertManager.process()`.

A module-level `_simulation_registry: dict[int, SimulationService]` keyed by `id(app)` prevents duplicate threads (FR-SIM-005).

Traceability: FR-SIM-001 through FR-SIM-010, NFR-005.

### 3.10 Offline Synchronization Endpoints

The POST /api/reports endpoint serves both online submission and offline sync. The `sync_source` field in the request body distinguishes them (`online` vs `offline_sync`). The idempotency logic (§11.2) handles re-submissions transparently. No separate sync endpoint is required.

Traceability: FR-OC-012, FR-OC-013, FR-OC-014, §11.2.

---

## 4. Frontend Design

### 4.1 Application Pages and Components

The frontend is a single HTML file (`index.html`) with sections that are shown or hidden via CSS class toggling. Each section corresponds to one capability view.

**Navigation bar** — persistent; shows active view; displays online/offline indicator and pending sync count.

#### NetworkWatch Dashboard (`#view-networkwatch`)
- Node grid: 13 cards, one per node, grouped by zone. Each card shows node name, UP/DOWN badge, latency, packet loss, throughput, last-updated timestamp.
- Alert panel: scrollable list of active alerts, most recent first. Each alert shows node, metric, actual value, threshold, triggered time.
- Historical chart panel: appears when a node card is clicked; Chart.js line chart; time-range selector.
- Simulation control panel (admin only): three scenario buttons with active state indicator.

#### Resident Report Portal (`#view-report`)
- Report submission form: zone selector, issue type selector, occurred_at datetime (pre-filled, editable), optional description textarea.
- My Reports list (resident only): table of own reports, showing zone, issue type, occurred_at, submitted_at, latest correlation classification with label and UI note.
- Online/offline indicator reused from nav.

#### Correlation Evidence View (`#view-correlation`)
Admin only. Rendered when an admin selects a report from the full report list.
- Report summary at top.
- Timeline of analyses (all records, chronological), latest marked "Latest Assessment".
- Per-analysis detail panel: classification badge + UI note, rationale text, per-node per-metric evidence table (node, metric, baseline μ/σ/n, window values, evidence state), correlation window timestamps, triggered_by.
- Reassess button (triggers POST /api/admin/reports/{id}/reassessment).

#### Administrator Reports View (`#view-admin-reports`)
Admin only.
- Filter bar: zone, issue type, classification.
- Sortable table of all reports with latest classification badge.
- Row click navigates to Correlation Evidence View.

#### Jirani AI Interface (`#view-ai`)
- Chat panel with conversation history.
- Text input + Send button.
- Each assistant message shows cited source IDs (alert IDs, analysis IDs, node names) in a collapsible references section.
- Resident responses displayed in plain-language style.

#### OfflineConnect Status (`#view-offline`)
- Online/offline status badge.
- Pending reports count.
- Last sync result (timestamp, success/failure/conflict details).
- Sync Now button.
- Report form (same as resident report portal, functions offline).
- Cached community resources (FAQ, contact info) — static HTML injected on Service Worker cache.

### 4.2 Frontend Folder Structure

```
frontend/
├── index.html               # Single HTML file; all views as sections
├── static/
│   ├── css/
│   │   └── styles.css       # All styles
│   ├── js/
│   │   ├── app.js           # Navigation, view switching, session token management
│   │   ├── auth.js          # Token storage/retrieval (sessionStorage), Authorization header helper
│   │   ├── api.js           # Fetch wrapper (adds Authorization header, handles errors)
│   │   ├── networkwatch.js  # NetworkWatch dashboard logic and Chart.js rendering
│   │   ├── reports.js       # Report form, my reports list
│   │   ├── correlation.js   # Correlation evidence view
│   │   ├── admin.js         # Admin reports table, filters
│   │   ├── ai.js            # AI chat interface
│   │   ├── offline.js       # IndexedDB operations, sync logic, UUID generation
│   │   └── utils.js         # Shared helpers (date formatting, HTML encoding)
│   ├── sw.js                # Service Worker
│   └── icons/               # PWA icons
└── resources/
    ├── faq.html             # Cached FAQ page
    └── contact.html         # Cached contact page
```

### 4.3 Key Frontend Design Decisions

**HTML encoding:** A shared `utils.js` function `encodeHtml(str)` converts `&`, `<`, `>`, `"`, `'` to HTML entities before any user-supplied content is inserted into the DOM via `textContent` (not `innerHTML`). AI response content is rendered via `textContent` only (SR-006, SR-007).

**Navigation:** `app.js` manages a `currentView` variable. All view transitions call `showView(viewId)` which hides all sections and shows the target. No URL hash routing is used to avoid token leakage.

**API fetch wrapper:** `api.js` exports a single `apiFetch(path, options)` function that reads the token from `auth.js` and sets the `Authorization` header on every request. This is the only place the token is read.

---

## 5. Database Design

### 5.1 Schema

#### Table: `network_nodes`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `name` | TEXT | NOT NULL |
| `zone` | TEXT | NOT NULL |
| `is_active` | INTEGER (boolean) | NOT NULL DEFAULT 1 |
| `created_at` | TEXT (ISO 8601 UTC) | NOT NULL |

Indexes: `(zone)` for zone-based lookups.

#### Table: `telemetry_records`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `node_id` | INTEGER | NOT NULL, FK → network_nodes(id) |
| `recorded_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `latency_ms` | REAL | NULLABLE |
| `packet_loss_pct` | REAL | NULLABLE |
| `throughput_mbps` | REAL | NULLABLE |
| `is_up` | INTEGER (boolean) | NOT NULL |
| `scenario` | TEXT | NULLABLE |

Indexes: `(node_id, recorded_at)` — primary access pattern for window queries and baseline computation. `(recorded_at)` — for zone-wide window queries joining via `network_nodes`.

#### Table: `alerts`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `node_id` | INTEGER | NOT NULL, FK → network_nodes(id) |
| `metric` | TEXT | NOT NULL |
| `threshold_value` | REAL | NOT NULL |
| `actual_value` | REAL | NOT NULL |
| `triggered_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `resolved_at` | TEXT (ISO 8601 UTC) | NULLABLE |
| `scenario` | TEXT | NULLABLE |

Indexes: `(node_id, metric, resolved_at)` — used for active-alert deduplication lookup (§8.8). A partial index (WHERE `resolved_at IS NULL`) would be ideal; SQLite supports this.

Constraint (enforced at application level per SR-014): no UPDATE or DELETE except for setting `resolved_at` and updating `actual_value` on active alerts. These two mutations are permitted by SR-014's intent (the deduplication rule requires them); the insert-only constraint in the requirements applies to CorrelationAnalysis, not to Alert.

#### Table: `resident_reports`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `client_report_id` | TEXT (UUID v4) | NOT NULL, UNIQUE |
| `resident_session_id` | TEXT | NOT NULL |
| `zone` | TEXT | NOT NULL |
| `issue_type` | TEXT | NOT NULL |
| `occurred_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `description` | TEXT | NULLABLE |
| `submitted_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `sync_source` | TEXT | NOT NULL DEFAULT 'online' |

Indexes: `(client_report_id)` — unique constraint serves as index. `(resident_session_id)` — resident-scoped report queries. `(zone, issue_type)` — admin filter queries.

#### Table: `correlation_analyses`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `report_id` | INTEGER | NOT NULL, FK → resident_reports(id) |
| `analysed_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `classification` | TEXT | NOT NULL (corroborated / unverified / blind_spot) |
| `rationale` | TEXT | NOT NULL |
| `is_reassessment` | INTEGER (boolean) | NOT NULL DEFAULT 0 |
| `telemetry_snapshot` | TEXT (JSON) | NOT NULL |
| `baseline_summary` | TEXT (JSON) | NOT NULL |
| `window_start` | TEXT (ISO 8601 UTC) | NOT NULL |
| `window_end` | TEXT (ISO 8601 UTC) | NOT NULL |
| `triggered_by` | TEXT | NOT NULL (automatic / administrator) |

Indexes: `(report_id, analysed_at)` — retrieve all analyses for a report in order.

No UPDATE or DELETE permitted on this table (SR-014). Enforced by: no SQLAlchemy update statements; application-level assertion in `CorrelationEngine`.

#### Table: `ai_conversations`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `role` | TEXT | NOT NULL (administrator / resident) |
| `started_at` | TEXT (ISO 8601 UTC) | NOT NULL |

#### Table: `ai_messages`

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `conversation_id` | INTEGER | NOT NULL, FK → ai_conversations(id) |
| `role` | TEXT | NOT NULL (user / assistant) |
| `content` | TEXT | NOT NULL |
| `sent_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `context_references` | TEXT (JSON) | NULLABLE |

Indexes: `(conversation_id, sent_at)` — load conversation history in order.

#### Table: `simulation_state` (lightweight config table)

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY |
| `current_scenario` | TEXT | NOT NULL DEFAULT 'normal' |
| `updated_at` | TEXT (ISO 8601 UTC) | NOT NULL |

Single row (id=1). Persists scenario across server restarts.

#### Table: `seed_meta` (seed-version marker)

| Column | Type | Constraints |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY |
| `seed_version` | TEXT | NOT NULL |
| `seeded_at` | TEXT (ISO 8601 UTC) | NOT NULL |
| `record_counts` | TEXT (JSON) | NOT NULL |

Single row (id=1). The seeder writes this row after completing a full seed pass. On subsequent startups, the application checks whether a row exists with the expected `seed_version` value before inserting any seed data. If the version matches, seeding is skipped entirely. If the version differs (e.g. schema change), the seeder re-runs. This prevents duplicate nodes, duplicate telemetry and duplicate zones regardless of how many times the application restarts (TD-05).

### 5.2 Entity Relationship Diagram

```mermaid
erDiagram
    NETWORK_NODES {
        int id PK
        text name
        text zone
        int is_active
        text created_at
    }

    TELEMETRY_RECORDS {
        int id PK
        int node_id FK
        text recorded_at
        real latency_ms
        real packet_loss_pct
        real throughput_mbps
        int is_up
        text scenario
    }

    ALERTS {
        int id PK
        int node_id FK
        text metric
        real threshold_value
        real actual_value
        text triggered_at
        text resolved_at
        text scenario
    }

    RESIDENT_REPORTS {
        int id PK
        text client_report_id UK
        text resident_session_id
        text zone
        text issue_type
        text occurred_at
        text description
        text submitted_at
        text sync_source
    }

    CORRELATION_ANALYSES {
        int id PK
        int report_id FK
        text analysed_at
        text classification
        text rationale
        int is_reassessment
        text telemetry_snapshot
        text baseline_summary
        text window_start
        text window_end
        text triggered_by
    }

    AI_CONVERSATIONS {
        int id PK
        text role
        text started_at
    }

    AI_MESSAGES {
        int id PK
        int conversation_id FK
        text role
        text content
        text sent_at
        text context_references
    }

    SIMULATION_STATE {
        int id PK
        text current_scenario
        text updated_at
    }

    SEED_META {
        int id PK
        text seed_version
        text seeded_at
        text record_counts
    }

    NETWORK_NODES ||--o{ TELEMETRY_RECORDS : "produces"
    NETWORK_NODES ||--o{ ALERTS : "triggers"
    RESIDENT_REPORTS ||--o{ CORRELATION_ANALYSES : "has"
    AI_CONVERSATIONS ||--o{ AI_MESSAGES : "contains"
```

---

## 6. API Design

All API routes are prefixed with `/api`. Static files are served from `/static`. All `/api` routes require a valid `Authorization: Bearer <token>` header unless noted.

### 6.1 Node and Telemetry Endpoints

#### `GET /api/nodes`
- **Purpose:** Current status of all 13 nodes.
- **Role:** Admin or Resident.
- **Response:** Array of node objects with latest telemetry values and UP/DOWN status.
- **Status codes:** 200, 401.

#### `GET /api/nodes/{node_id}/telemetry`
- **Purpose:** Historical telemetry for a node over a time range.
- **Role:** Admin.
- **Query params:** `start` (ISO 8601), `end` (ISO 8601).
- **Response:** Array of telemetry records.
- **Status codes:** 200, 401, 403, 404, 422.

### 6.2 Alert Endpoints

#### `GET /api/alerts`
- **Purpose:** Active and recent alerts.
- **Role:** Admin.
- **Query params:** `resolved` (bool, optional, default false), `limit` (int, default 50).
- **Response:** Array of alert objects ordered by `triggered_at` descending.
- **Status codes:** 200, 401, 403.

### 6.3 Report Endpoints

#### `POST /api/reports`
- **Purpose:** Submit a resident connectivity report (online or offline sync).
- **Role:** Resident.
- **Request body:**
  ```json
  {
    "client_report_id": "uuid-v4-string",
    "zone": "Zone A",
    "issue_type": "slow_connection",
    "occurred_at": "2026-11-14T14:00:00Z",
    "description": "optional text",
    "sync_source": "online"
  }
  ```
- **Validation:** All fields per §11.1. `resident_session_id` set server-side from token; ignored if present in body.
- **Response (201):** Created report object including server-assigned `id` and `submitted_at`.
- **Response (200):** `{ "status": "already_received", "report_id": <id> }` — duplicate identical payload.
- **Response (409):** `{ "error": { "code": "CONFLICT", "message": "...", "conflicting_fields": ["zone"] } }` — duplicate UUID with different payload.
- **Status codes:** 201, 200, 409, 422, 401, 403.

#### `GET /api/reports`
- **Purpose:** Resident retrieves their own reports.
- **Role:** Resident.
- **Query params:** `limit` (default 20), `offset` (default 0).
- **Response:** Array of report objects with latest correlation classification, ordered by `submitted_at` descending.
- **Filter:** Backend automatically filters by `resident_session_id` from token.
- **Status codes:** 200, 401, 403.

### 6.4 Admin Report Endpoints

#### `GET /api/admin/reports`
- **Purpose:** All reports with filtering.
- **Role:** Admin.
- **Query params:** `zone` (optional), `issue_type` (optional), `classification` (optional), `limit` (default 50), `offset` (default 0).
- **Response:** Paginated array of report objects with latest classification.
- **Status codes:** 200, 401, 403, 422.

#### `GET /api/admin/reports/{report_id}`
- **Purpose:** Full report detail with all correlation analyses.
- **Role:** Admin.
- **Response:** Report object plus array of all `CorrelationAnalysis` records in chronological order, latest flagged.
- **Status codes:** 200, 401, 403, 404.

#### `POST /api/admin/reports/{report_id}/reassessment`
- **Purpose:** Trigger a fresh correlation analysis for a report.
- **Role:** Admin.
- **Request body:** Empty or `{}`.
- **Response (202):** `{ "status": "queued", "report_id": <id> }` — analysis runs asynchronously.
- **Status codes:** 202, 401, 403, 404.

### 6.5 Simulation Endpoints

#### `GET /api/admin/simulation/scenario`
- **Purpose:** Get current simulation scenario.
- **Role:** Admin.
- **Response:** `{ "scenario": "normal" }`.
- **Status codes:** 200, 401, 403.

#### `POST /api/admin/simulation/scenario`
- **Purpose:** Set simulation scenario.
- **Role:** Admin.
- **Request body:** `{ "scenario": "high_latency" }` — one of: `normal`, `high_latency`, `node_downtime`.
- **Response:** `{ "scenario": "high_latency", "effective_at_next_cycle": true }`.
- **Status codes:** 200, 401, 403, 422.

### 6.6 AI Endpoints

#### `POST /api/ai/chat`
- **Purpose:** Send a message to Jirani AI.
- **Role:** Admin or Resident.
- **Request body:**
  ```json
  {
    "conversation_id": null,
    "message": "Is Zone B experiencing issues?"
  }
  ```
  Pass `null` for `conversation_id` to start a new conversation; pass existing ID to continue.
- **Response:**
  ```json
  {
    "conversation_id": 42,
    "response": "...",
    "context_references": {
      "alert_ids": [15, 16],
      "analysis_ids": [7],
      "node_names": ["Node B1"]
    }
  }
  ```
- **Status codes:** 200, 401, 503 (AI provider unavailable), 422.

---

## 7. Correlation and Anomaly Detection Design

### 7.1 Processing Workflow

#### Step 1 — Report received
POST /api/reports persists the `ResidentReport` record and enqueues `CorrelationEngine.analyse(report_id)` as a FastAPI `BackgroundTask`.

#### Step 2 — Zone and metric selection
The engine reads the report's `zone` and `issue_type`. It looks up the symptom-to-metric mapping (§7) to determine which metrics to evaluate.

#### Step 3 — Correlation window
`window_start = occurred_at − 15 minutes`
`window_end = occurred_at + 15 minutes`

#### Step 4 — Telemetry retrieval
`TelemetryManager.get_window_telemetry(zone, window_start, window_end)` returns all `TelemetryRecord` rows for all nodes in the zone within the window, joined with `NetworkNode` to get zone membership.

#### Step 5 — Per-node per-metric baseline computation
For each `(node_id, metric)` pair in the evaluation set:

1. Query `TelemetryRecord` where:
   - `node_id = <node_id>`
   - `recorded_at < occurred_at` (temporal constraint — strictly before the incident)
   - `recorded_at >= occurred_at − 7 days`
   - The hour of `recorded_at`, converted to community timezone, falls within ±30 minutes of the hour of `occurred_at` in community timezone.
2. Filter out null values for the target metric.
3. Count `n`. If `n < 5`: evidence state = `insufficient_evidence`. Record n and stop for this pair.
4. Compute `μ = mean(values)`, `σ = population_std(values)`.

#### Step 6 — Anomaly evaluation
For each `(node, metric)` pair with `n ≥ 5`:

Call `AnomalyDetectionService.evaluate(metric, window_values, μ, σ, config)`:

- **Uptime:** any `is_up = False` record in the window → anomaly confirmed.
- **Latency:** `max(window_values) > μ + multiplier × σ` → anomaly confirmed.
- **Packet loss:** `max(window_values) > μ + multiplier × σ` OR `max(window_values) > absolute_threshold` → anomaly confirmed.
- **Throughput:** `min(window_values) < μ − multiplier × σ` → anomaly confirmed.
- Zero-σ guard applied before division.
- If all window values are null for this metric: evidence state = `insufficient_evidence`.

Returns `AnomalyResult(is_anomaly, evidence_state, threshold_applied, reason)`.

#### Step 7 — Classification aggregation
Apply §9.2 rules across all (node, metric) pair results:

- Any `anomaly_confirmed` for a relevant metric → Corroborated (except "Other" needs ≥2 distinct metric types).
- All pairs have `no_anomaly` (at least one with sufficient evidence) → Unverified.
- All pairs `insufficient_evidence` → Blind Spot.

#### Step 8 — Rationale construction
Build a structured rationale string per §9.4 requirements, covering window, timezone, per-pair details and overall classification reason.

#### Step 9 — Persist CorrelationAnalysis
Insert one immutable `CorrelationAnalysis` record with full `telemetry_snapshot` JSON (all window records used) and `baseline_summary` JSON (per-pair μ, σ, n).

#### Step 10 — Reassessment
When an admin triggers POST /api/admin/reports/{id}/reassessment, the same logic runs with:
- `is_reassessment = True`
- `triggered_by = "administrator"`
- Fresh baseline computed at reassessment time, same temporal constraint on `occurred_at`.
- Latest available telemetry in the original window retrieved (not the stored snapshot).

### 7.2 Alert Lifecycle (NetworkWatch)

After each simulation cycle, for every (node, metric) generated:

1. `AnomalyDetectionService.evaluate()` is called.
2. Result passed to `AlertManager.process(node_id, metric, result)`.
3. Alert deduplication per §8.8: check for unresolved alert on (node, metric); update or insert or resolve.

The correlation engine does not create alerts. Alerts are exclusively managed by the simulation pipeline.

### 7.3 Sequence Diagram — Resident Report to Classification

```mermaid
sequenceDiagram
    participant R as Resident Browser
    participant API as FastAPI
    participant DB as SQLite
    participant CE as Correlation Engine
    participant ADS as Anomaly Detection Service
    participant TM as Telemetry Manager

    R->>API: POST /api/reports (with Authorization header)
    API->>API: Validate token → extract resident_session_id
    API->>API: Validate request body fields
    API->>DB: Check client_report_id uniqueness
    DB-->>API: Not found
    API->>DB: INSERT ResidentReport
    DB-->>API: report_id = 42
    API-->>R: 201 Created {report_id: 42}
    API->>CE: BackgroundTask: analyse(report_id=42)

    CE->>DB: Load ResidentReport 42
    CE->>CE: Map issue_type → metrics (§7)
    CE->>TM: get_window_telemetry(zone, window_start, window_end)
    TM->>DB: SELECT telemetry in window for zone nodes
    DB-->>TM: Telemetry rows
    TM-->>CE: Window telemetry

    loop For each (node, metric) pair
        CE->>TM: get_baseline(node_id, metric, occurred_at)
        TM->>DB: SELECT historical telemetry (pre-incident, same hour band)
        DB-->>TM: Baseline rows
        TM-->>CE: μ, σ, n
        CE->>ADS: evaluate(metric, window_values, μ, σ, config)
        ADS-->>CE: AnomalyResult(evidence_state, is_anomaly, reason)
    end

    CE->>CE: Aggregate evidence states → classification
    CE->>CE: Build rationale string
    CE->>DB: INSERT CorrelationAnalysis (immutable)
    DB-->>CE: analysis_id = 7
```

---

## 8. Authentication and Security Design

### 8.1 Demo Token Generation and Validation

Two tokens are defined in environment variables:

```
JIRANINET_ADMIN_TOKEN=<random 32-char hex string>
JIRANINET_RESIDENT_TOKEN=<random 32-char hex string>
```

The FastAPI dependency `get_current_role()` strips `"Bearer "` from the Authorization header value and compares the remainder against the two config values using a constant-time comparison (Python `hmac.compare_digest`) to prevent timing attacks even in a demo context.

### 8.2 Role-Based Authorization

Three dependency functions:
- `get_current_role()` — returns role string; raises HTTP 401 if token invalid.
- `require_admin()` — calls `get_current_role()`, raises HTTP 403 if not admin.
- `require_resident()` — calls `get_current_role()`, raises HTTP 403 if not resident.

Applied at router level via `dependencies=[Depends(require_admin)]` or `dependencies=[Depends(require_resident)]`. Route handler functions receive the role as a parameter but do not perform auth checks themselves (FR-AUTH-008).

### 8.3 Server-Side `resident_session_id` Extraction

Within the POST /api/reports route handler, `resident_session_id` is set to the raw token string retrieved from the Authorization header by the auth dependency. The request body Pydantic schema does not include a `resident_session_id` field. Even if the client sends one (e.g. from a manually crafted request), Pydantic will silently ignore extra fields by default. The database stores only the server-extracted value.

### 8.4 Token Persistence Across Page Refreshes

**Decision: `sessionStorage`** (TD-01, approved)

Rationale for options considered:

| Option | Persistence | XSS risk | Scope |
|---|---|---|---|
| `sessionStorage` | Tab lifetime (survives page refresh) | Present if JS is compromised | Same tab only; cleared on tab close |
| `localStorage` | Indefinite | Same as sessionStorage | All tabs on same origin |
| In-memory JS variable | Page lifetime only | Same | Cleared on refresh — unusable |
| HttpOnly cookie | Session | No JS access | Auto-sent on requests; needs CSRF protection |
| URL parameter | Never acceptable | Exposed in history, logs | Prohibited by FR-AUTH-003 |

**Chosen approach: `sessionStorage`**

`sessionStorage` persists through page refreshes within the same browser tab session. It is cleared when the tab is closed. It does not require CSRF token management, which would add infrastructure complexity out of scope for the MVP.

**How it works:** A minimal demo "login" screen (shown before any other view) accepts the demo token and writes it to `sessionStorage`. All subsequent requests read it via `auth.js`. The token is never placed in a URL parameter, a cookie, or any frontend source file.

**Documented limitations (required in README and auth module comment):**
- `sessionStorage` is accessible from JavaScript on the same page. A stored XSS vulnerability could expose the token. This is accepted for a demo with no real users.
- This is a demo-only security compromise. In production, replace with HttpOnly cookies and proper CSRF protection, or JWT-based auth as described in §15.4.
- Tokens persist across page refreshes within the same tab. Closing the tab clears the token.

Traceability: FR-AUTH-003, §15.9.

### 8.5 Secure Same-Origin Token Handling

- The token is never appended to any URL (FR-AUTH-003).
- The Service Worker script (`/static/sw.js`) does not contain any token value and does not read from `sessionStorage` (Service Workers cannot access `sessionStorage`). The Service Worker passes requests through; the page script sets the Authorization header before each fetch via the `api.js` wrapper.
- Static assets (`/static/`) are served without auth and are therefore cacheable by the Service Worker (FR-AUTH-004).

### 8.6 XSS Prevention

- All user-supplied content inserted into the DOM uses `.textContent` assignment, never `.innerHTML`.
- A shared `encodeHtml(str)` utility function in `utils.js` is available for cases where HTML strings must be constructed (e.g. template interpolation), converting `&`, `<`, `>`, `"`, `'` to entities.
- AI response content is rendered via `.textContent` only. If Markdown rendering is desired in a future version, a library that sanitises output must be used.
- FastAPI / Pydantic validates and strips leading/trailing whitespace from string fields before storage.
- Content-Security-Policy header: set by FastAPI middleware. The policy avoids `unsafe-inline` for scripts. Chart.js is loaded from `/static/js/chart.min.js` (self-hosted) rather than a CDN, so `script-src 'self'` is sufficient. If any inline scripts are genuinely unavoidable during development, a per-request nonce (`Content-Security-Policy: script-src 'self' 'nonce-<random>'`) is used instead of `unsafe-inline`. Each nonce is a cryptographically random value generated per response and embedded in the HTML `<script nonce="...">` tag by the FastAPI template renderer. Any remaining CSP exceptions are documented in `config.py` with a comment explaining the security implication.

  **Baseline MVP CSP:**
  ```
  default-src 'self';
  script-src 'self';
  style-src 'self' 'unsafe-inline';
  img-src 'self' data:;
  connect-src 'self';
  font-src 'self';
  frame-ancestors 'none';
  ```
  `style-src 'unsafe-inline'` is permitted because Chart.js applies canvas styles inline and suppressing it would require a nonce on every Chart.js render cycle, which is disproportionate for a local demo. This exception is documented. If inline styles become a concern post-MVP, migrate to CSS classes and remove `unsafe-inline`.

Traceability: SR-005, SR-006, SR-007, SR-008, NFR-018.

### 8.7 Input Validation

All report field validation is enforced in Pydantic schemas before the route handler runs. FastAPI returns HTTP 422 with a structured error body automatically on Pydantic validation failure. The API error response schema (§11.3) is used for application-level errors; Pydantic errors are mapped to the same format by a custom exception handler.

### 8.8 Protection of Private API Responses

- `Cache-Control: no-store` header is set on all `/api/` responses by FastAPI middleware, preventing browser and proxy caching.
- The Service Worker explicitly excludes `/api/` responses from its cache (FR-OC-003).
- No route returns unbounded datasets (SR-012); all list endpoints accept `limit` and `offset`.

### 8.9 Secret and API Key Management

- `JIRANINET_ADMIN_TOKEN`, `JIRANINET_RESIDENT_TOKEN`, `AI_API_KEY` are read from environment variables by `config.py`.
- A `.env` file is supported via `python-dotenv` for local development.
- `.env` is listed in `.gitignore` and `.gitignore` is committed.
- `config.py` raises a warning (not an error) at startup if `AI_API_KEY` is absent (FR-AI-011 — do not prevent startup).

---

## 9. OfflineConnect and PWA Design

### 9.1 Service Worker Registration

`app.js` registers `/static/sw.js` on page load:

```
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/static/sw.js', { scope: '/' })
}
```

The registration uses scope `/` so the Service Worker intercepts all same-origin requests.

### 9.2 Application Shell and Static Caching

On Service Worker `install` event, a cache named `jiraninet-static-v1` is populated with the application shell:

- `/index.html`
- `/static/css/styles.css`
- All JS files under `/static/js/`
- `/static/icons/*`
- `/frontend/resources/faq.html`
- `/frontend/resources/contact.html`

Cache-first strategy: on `fetch` event, if the request URL matches `/static/*`, return from cache; if not found, fetch from network and cache the response.

### 9.3 GET Request Caching Strategy (API routes)

For requests to `/api/*`: the Service Worker applies a **network-first, no-store** strategy. It attempts the network; if the network fails and a cached response exists, it returns the cache. However, it does not cache the response — it sets `Cache-Control: no-store` intent and does not write to the cache. This means API routes degrade gracefully (last cached state, if any) but never leak authenticated data into a persistent cache.

**Design decision:** For the MVP demonstration, it is simpler and safer to make API routes pass-through in the Service Worker (no caching at all for `/api/`). The offline story is entirely about report submission, not about reading stale dashboard data. This is reflected in FR-OC-003.

### 9.4 Mutation Request Bypass

In the Service Worker `fetch` handler:

```
if (request.method !== 'GET') {
    return fetch(request)  // bypass entirely
}
```

POST, PUT, PATCH and DELETE never enter the cache logic (FR-OC-003).

### 9.5 IndexedDB Structure

Database name: `jiraninet-offline`
Object store: `pending_reports`

| Field | Type | Notes |
|---|---|---|
| `client_report_id` | String (UUID v4) | keyPath (primary key) |
| `zone` | String | |
| `issue_type` | String | |
| `occurred_at` | String (ISO 8601) | |
| `description` | String or null | |
| `sync_source` | String | Always `"offline_sync"` |
| `status` | String | `"pending"` / `"synced"` / `"failed"` / `"conflict"` |
| `created_at` | String (ISO 8601) | When first created in browser |
| `last_sync_attempt` | String or null | ISO 8601 timestamp of last attempt |
| `sync_error` | String or null | Server error message on failure |

### 9.6 Offline Report Creation

When the resident submits the report form:

1. `offline.js` generates a UUID v4 using `crypto.randomUUID()`.
2. Builds the report object including `client_report_id`.
3. Writes to `pending_reports` object store with `status = "pending"`.
4. If online: immediately attempts sync (calls `syncPendingReports()`).
5. If offline: registers Background Sync tag `sync-reports` (where supported); otherwise waits for `online` event.

### 9.7 UUID Preservation

The `client_report_id` is set at creation time and stored in IndexedDB. It is never regenerated. Every sync attempt reads the same UUID from the IndexedDB record and includes it in the POST body.

### 9.8 Synchronisation and Duplicate Handling

`syncPendingReports()` (called from Service Worker Background Sync handler, online event listener and Sync Now button):

1. Query `pending_reports` for all records with `status = "pending"`.
2. For each: POST to `/api/reports` with the stored report payload.
3. On HTTP 201 (created) or HTTP 200 (already received): update status to `"synced"`.
4. On HTTP 409 (conflict): update status to `"conflict"`, store `sync_error` from response body.
5. On HTTP 422 (validation error): update status to `"failed"`, store server error message.
6. On network error or HTTP 5xx: leave status as `"pending"` (retry on next trigger).
7. Update the UI: re-read IndexedDB and refresh pending count and last-sync display.

### 9.9 Background Sync and Online-Event Fallback

```
// In Service Worker
self.addEventListener('sync', event => {
    if (event.tag === 'sync-reports') {
        event.waitUntil(syncPendingReports())
    }
})

// In page script (offline.js) — fallback
window.addEventListener('online', () => syncPendingReports())
```

The Sync Now button calls `syncPendingReports()` directly.

### 9.10 Page-Refresh Restoration

On page load, `offline.js` runs `restoreOfflineState()`:

1. Open IndexedDB.
2. Count records with `status = "pending"`.
3. Update the pending count display in the navigation bar and OfflineConnect view.
4. Display the last sync result from IndexedDB metadata (stored in a separate `sync_meta` object store with key `last_sync`).

This satisfies FR-OC-015's page-reload restore requirement.

### 9.11 Conflict Handling in UI

Records with `status = "conflict"` are displayed in the OfflineConnect view in a "Conflicts" section. Each shows the report details and the conflicting fields returned by the server. The resident is informed that the report was not submitted and shown what was stored. No automatic retry for conflicts.

### 9.12 Offline Report Submission Sequence Diagram

```mermaid
sequenceDiagram
    participant R as Resident Browser
    participant IDB as IndexedDB
    participant SW as Service Worker
    participant API as FastAPI

    R->>R: Fill report form (offline)
    R->>R: crypto.randomUUID() → client_report_id
    R->>IDB: Store report {status: "pending", client_report_id}
    R->>R: Update pending count display
    R->>SW: Register BackgroundSync tag "sync-reports"
    Note over R,SW: Device remains offline

    Note over SW: Connectivity restored
    SW->>IDB: Query pending_reports WHERE status="pending"
    IDB-->>SW: [report_1]

    SW->>API: POST /api/reports {client_report_id, zone, ...}
    API-->>SW: 201 Created

    SW->>IDB: Update report_1 status → "synced"
    SW->>R: postMessage({type: "SYNC_COMPLETE"})
    R->>R: Refresh UI: pending count → 0, show sync success
```

---

## 10. Jirani AI Design

### 10.1 AIProvider Interface

Defined in `services/providers/base.py` as a Python abstract base class:

```
class AIProvider (ABC):
    @abstractmethod
    def complete(self, system_prompt: str, messages: list[dict[str, str]]) -> str:
        """
        messages format: [{"role": "user"|"assistant", "content": "..."}]
        Returns the assistant's response text.
        Raises AIProviderError on failure.
        """
```

### 10.2 Provider Implementations

**MockAIProvider** (`services/providers/mock_provider.py`) is the default provider. It returns deterministic canned responses based on simple keyword matching in the question (e.g. questions containing "Zone B" receive a canned Zone B status response). It requires no API key and is used in all automated tests and as the fallback when `AI_API_KEY` is absent or `AI_PROVIDER=mock`. This satisfies TD-02: a real API key is not mandatory for the MVP demonstration.

**OpenAIProvider** (`services/providers/openai_provider.py`) implements `complete()` using the OpenAI Python client. It reads the following from `config.py`:
- `AI_API_KEY` — from environment variable `JIRANINET_AI_API_KEY`
- `AI_MODEL` — from environment variable `AI_MODEL`, default `gpt-4o-mini`
- `AI_TIMEOUT_SECONDS` — from environment variable `AI_TIMEOUT_SECONDS`, default `30`

The model is fully configurable so that a different OpenAI model (or a compatible API-compatible endpoint) can be used without code changes.

**Provider selection:** `config.py` contains a provider factory function that reads `AI_PROVIDER` from the environment (values: `mock`, `openai`). If `AI_PROVIDER=openai` but `AI_API_KEY` is absent, the factory logs a warning and falls back to `MockAIProvider`. This ensures the application always starts and the AI view always functions, even without credentials.

Credentials are never embedded in frontend files, never logged, and never committed to version control (SR-004).

Traceability: FR-AI-003, FR-AI-011, NFR-014, NFR-024, SR-004.

### 10.3 Context Retrieval

`AIService.build_context(question, role, db_session)` returns a structured context dict:

1. **Zone/node detection:** Parse the question for zone names ("Zone A"–"Zone E") and node names ("Node A1" etc.) using simple substring matching. Fall back to all zones if none detected.

2. **Alerts:** Query `alerts` for the 10 most recent records matching the detected zones, ordered by `triggered_at` descending. For questions containing temporal hints ("yesterday", "last week", a specific date), extend the query to retrieve relevant historical alerts.

3. **Correlation records:** Query `correlation_analyses` joined with `resident_reports` filtered by the detected zone, 10 most recent by `analysed_at`. Same temporal hint extension applies.

4. **Current node status:** `TelemetryManager.get_current_node_status()` for all nodes in the detected zone (or all zones if unspecified).

5. **Relevant telemetry:** 10 most recent telemetry records for the detected nodes.

Traceability: FR-AI-004, FR-AI-005.

### 10.4 Role-Based Context Restrictions

Resident context omits raw telemetry values and node IDs from the system prompt; the AI is instructed to use only zone-level language. Administrator context includes full node-level detail.

### 10.5 Prompt Construction

The system prompt has two parts:

**Grounding instructions (always present):**
```
You are Jirani AI, a network intelligence assistant for the JiraniNet platform.
You must answer ONLY using the data provided in this context. Do not invent metric
values, node names, timestamps or incidents. If you do not have sufficient data to
answer, say so clearly.
When referencing a Corroborated classification, you must use qualified language such
as "consistent with" or "suggests" — never state that correlation proves causation.
Always cite the specific record IDs (alert IDs, analysis IDs, node names) you used.
```

**Role-specific instruction:**
- Resident: "Explain your answer in plain, everyday language. Avoid technical jargon."
- Administrator: "You may include technical detail including metric values and node identifiers."

**Context block:** Structured JSON inserted after the system prompt containing the retrieved alerts, correlation records, node status and telemetry.

Traceability: FR-AI-007, FR-AI-008, FR-AI-010.

### 10.6 Evidence References and Context Snapshot

After the AI returns a response, `AIService` stores two things in the `AIMessage` record:

1. **`context_references`** (JSON): The IDs and types of all records passed in the context (alert IDs, analysis IDs, node names). These are stored regardless of whether the AI explicitly cited them in its response.

2. **`context_snapshot`** (not a separate DB field — stored within `context_references` as a nested object): A condensed version of the context dict actually sent to the provider, sufficient for a human reviewer to verify what information the AI had access to.

**Approved MVP limitation (TD-04):** Determining which of the provided records the AI actually cited in its prose would require parsing the response text, which is unreliable with current LLMs. The MVP stores all context-passed records as `context_references`. This is accurate in that the AI could only have used these records; it is conservative in that some may not have been referenced in the final answer. This limitation is documented in the README.

**Role-based retrieval:** The context retrieval function enforces role-based restrictions before building the context dict. Resident queries exclude raw node IDs and other residents' session information. Administrator queries receive full detail. No session-identifying information from other residents is ever included in any context dict.

**Secret protection:** API keys and tokens are never included in the context dict or stored in `context_references` (SR-004).

Traceability: FR-AI-006, SR-004.

### 10.7 Response Validation and Error Handling

- If `AIProvider.complete()` raises `AIProviderError`, `AIService.chat()` returns a structured error message string instead of a provider response. The error is not stored as an `AIMessage` record.
- If the retrieved context is empty: include `"No relevant records were found for this query."` in the context block so the AI can respond honestly.
- The API route catches all AI service exceptions and returns HTTP 503.

Traceability: FR-AI-011.

### 10.8 Conversation History

Each chat session starts by calling POST /api/ai/chat with `conversation_id: null`. The API creates a new `AIConversation` record and returns its ID. Subsequent messages pass the same `conversation_id`. The `AIService` loads the message history for the conversation from `AIMessage` and passes it to the provider as the `messages` list (enabling multi-turn conversation). Session conversation history is displayed in the frontend AI view.

---

## 11. Network Simulation Design

### 11.1 Node and Zone Initialisation

The seed script (`seed/seeder.py`) runs on application startup if `network_nodes` is empty. It creates the 13 fixed nodes from §15.3:

| Zone | Nodes |
|---|---|
| Zone A | Node A1, A2, A3 |
| Zone B | Node B1, B2, B3 |
| Zone C | Node C1, C2, C3 |
| Zone D | Node D1, D2 |
| Zone E | Node E1, E2 |

All nodes are created with `is_active = True`.

### 11.2 Historical Telemetry Seeding

The seeder generates 7 days of historical records at **5-minute intervals** (7 × 24 × 12 = 2,016 records per node × 13 nodes = **26,208 records total**). This interval provides sufficient baseline samples for the correlation engine: within any ±30-minute same-hour band over 7 days, each node accumulates approximately 84 qualifying records per metric per day-of-week hour band, far exceeding the minimum-5-sample guard.

The 5-minute interval was chosen over the original 60-second interval for two reasons:
1. It reduces seed data volume by 12× (from 131,040 to 26,208 records), making the seeder fast enough to run at application startup without noticeable delay.
2. It still produces dense enough time-series data for realistic Chart.js visualisations over a 1-hour or 6-hour window.

Live simulation continues to generate records at the configurable 60-second interval (FR-SIM-003). The baseline computation treats both seeded and live records identically.

**Idempotency:** The seeder checks the `seed_meta` table for a row with `seed_version = "1.0"` before inserting any data. If the row exists, the seeder exits immediately. After a successful full seed pass, it writes the `seed_meta` row. This ensures repeated application startups never produce duplicate nodes or telemetry records.

**CLI reset:** A command `python -m seed.seeder --reset` drops all seed data and the `seed_meta` row, then re-seeds from scratch. This is intended for development use only and is documented as destructive.

A `numpy.random.default_rng(seed=42)` generator produces all values deterministically. Per-node baseline parameters:

| Metric | Normal mean | Normal std | Unit |
|---|---|---|---|
| Latency | 25–45 (varies by node) | 3–6 | ms |
| Packet loss | 0.5–2.0 | 0.3–0.8 | % |
| Throughput | 80–120 | 5–15 | Mbps |
| Uptime | 99%+ probability UP | — | boolean |

These values are configured in `config.py` under `NODE_BASELINE_PARAMS`, keyed by node name. This allows the same config to drive both seeding and anomaly threshold calculation.

Traceability: FR-SIM-001, FR-SIM-002, AC-SIM-01.

### 11.3 Live Simulation Lifecycle

`SimulationThread.run()` loop:

1. Wait for `stop_event` with timeout = `config.SIMULATION_INTERVAL_SECONDS`.
2. If `stop_event` is set: exit loop (clean shutdown).
3. Read current scenario from `SimulationState` (in-memory, also written to `simulation_state` DB table).
4. For each active node:
   - Try to generate metrics for the scenario.
   - On exception: log error, skip node, continue loop (NFR-005).
5. Bulk insert `TelemetryRecord` batch.
6. For each node's generated metrics: call `AlertManager.process()`.

Traceability: FR-SIM-003, FR-SIM-004, FR-SIM-010.

### 11.4 Scenario Management

Three scenarios defined in `config.py`:

| Scenario | Latency | Packet loss | Throughput | Uptime |
|---|---|---|---|---|
| `normal` | Within baseline (μ ± 1σ) | Within baseline | Within baseline | 99%+ UP |
| `high_latency` | μ + 3σ to μ + 5σ | μ + 3σ or > 15% | Degraded (μ − 2σ) | UP |
| `node_downtime` | N/A (node DOWN) | 100% | 0 Mbps | DOWN |

For `node_downtime`, a configurable subset of nodes is marked DOWN. Default: Node B2, Node D1 (one node per zone with 2+ nodes to keep the zone partially operational).

Scenario transitions write to both `SimulationState` (in-memory) and the `simulation_state` DB table (persists across restarts).

Traceability: FR-SIM-006, FR-SIM-007, FR-SIM-008, FR-SIM-009.

### 11.5 Fixed Random Seed

The live simulation generator also uses a seeded RNG, but the seed increments per cycle (e.g. `seed = BASE_SEED + cycle_count`) so each cycle produces deterministic but varied output. This keeps demonstrations reproducible if the application is restarted and replayed from the same cycle count. `cycle_count` is stored in `simulation_state`.

Traceability: FR-SIM-002, AC-SIM-01.

### 11.6 Background Task Lifecycle and Shutdown

```
# In main.py lifespan context manager
@asynccontextmanager
async def lifespan(app):
    sim = SimulationService(app)
    sim.start()
    yield
    sim.stop()   # sets stop_event; thread exits cleanly within one interval
```

`SimulationService` registers itself in `_simulation_registry[id(app)]` on start and checks the registry before starting to prevent duplicates during Uvicorn's development-mode reload (FR-SIM-005, AC-SIM-05).

---

## 12. Testing Strategy

### 12.1 Test File Structure

```
tests/
├── unit/
│   ├── test_anomaly_service.py
│   ├── test_correlation_engine.py
│   ├── test_simulation_generator.py
│   ├── test_alert_deduplication.py
│   ├── test_idempotency.py
│   ├── test_report_ownership.py
│   ├── test_input_validation.py
│   ├── test_ai_context.py
│   ├── test_mock_provider.py
│   └── test_seed_idempotency.py
├── integration/
│   ├── test_report_flow.py
│   ├── test_reassessment.py
│   ├── test_simulation_lifecycle.py
│   ├── test_auth_enforcement.py
│   └── test_ai_endpoint.py
├── property/
│   └── test_hypothesis.py
└── conftest.py     # Shared fixtures: in-memory SQLite, test client, mock AIProvider
```

### 12.2 Unit Tests

| Module | Key Scenarios | Backend-only? |
|---|---|---|
| `AnomalyDetectionService` | All four metric rules; zero-σ; null exclusion; minimum sample; boundary values; config override | Yes |
| `CorrelationEngine` | Per-node independence; temporal constraint; each issue type; "Other" ≥2 metrics; priority order | Yes |
| `SimulationGenerator` | Deterministic with seed; Normal within thresholds; High Latency exceeds thresholds; Node Downtime = DOWN | Yes |
| `AlertManager` | Create on first anomaly; update (not duplicate) on repeat; resolve on normalisation | Yes |
| `Idempotency` | 200 on identical re-submit; 409 on conflicting payload; original unchanged | Yes |
| `Report ownership` | `resident_session_id` from token; body field ignored | Yes |
| `Input validation` | Valid/invalid zone, issue_type, UUID, timestamps | Yes |
| `AI context retrieval` | Correct record counts; zone-based prioritisation; role-based retrieval excludes other-resident data; secrets absent from context | Yes (mock DB) |
| `MockAIProvider` | Returns non-empty string; no API key required; deterministic output per keyword input; raises `AIProviderError` gracefully | Yes |
| `Seed idempotency` | Second startup does not add duplicate nodes or telemetry; `seed_meta` version guard fires; node count = 13 after any number of restarts | Yes |

### 12.3 Integration Tests

| Scenario | Coverage | Requires DB? |
|---|---|---|
| POST /api/reports → CorrelationAnalysis created | Full flow | Yes (in-memory SQLite) |
| Duplicate POST → 200, no duplicate | Assert row counts | Yes |
| Conflicting POST → 409, original unchanged | Assert payload unchanged | Yes |
| `resident_session_id` from body ignored | Assert stored value = token | Yes |
| Reassessment creates new record, preserves old | Assert record counts | Yes |
| Reassessment baseline respects temporal constraint | Assert sample set | Yes |
| AI endpoint returns context_references | Assert non-empty | Yes (mock AIProvider) |
| Simulation thread lifecycle | Single thread on start; clean stop | Yes |
| Demo token enforcement | 401 / 403 cases | Yes |
| Alert deduplication — two cycles | One active alert | Yes |

### 12.4 Property-Based Tests (Hypothesis)

| Property | Invariant |
|---|---|
| Classification completeness | Always returns one of three values |
| Baseline temporal monotonicity | Post-incident additions do not change baseline |
| Reassessment non-destructive | Record count strictly increases |
| Threshold config | Any positive multiplier → no exception |
| Alert count invariant | Unresolved alerts per (node, metric) ≤ 1 |
| Idempotency | Same (client_report_id, identical payload) → 1 report, 1 analysis |
| Conflict invariant | Same UUID, different zone → 409, original unchanged |

### 12.5 Frontend Tests

The following require a real browser (or Playwright / browser automation):

| Scenario | Mechanism |
|---|---|
| Service Worker registers | `navigator.serviceWorker.ready` resolves |
| Cache-first serves static on network failure | DevTools offline mode + reload |
| POST not intercepted by SW | Confirm network tab shows direct POST |
| IndexedDB populated on offline submit | DevTools Application panel |
| Pending count displayed correctly on page reload | Manual: submit offline, reload, check count |
| Background Sync / online-event fallback | DevTools offline toggle |
| Sync Now button triggers sync | Manual click test |
| Conflict displayed correctly | Inject 409 response via mock server |
| HTML encoding of user content | Inject `<script>alert(1)</script>` as description; verify not executed |

### 12.6 Manual Demonstration Scenarios

Directly from §14.4 of the requirements:

1. High Latency scenario active → submit report → verify Corroborated with per-node evidence.
2. Normal scenario → submit report → verify Unverified with disclaimer note.
3. Submit report with thin historical data → verify Blind Spot.
4. Device offline → submit report → restore → verify auto-sync, IndexedDB status = synced.
5. Offline → submit → Sync Now → verify sync.
6. Same UUID identical payload × 2 → one DB record, HTTP 200 on second.
7. Same UUID conflicting zone → HTTP 409, original unchanged.
8. AI question during active alert → verify cited record IDs in response.
9. Admin reassessment → verify new record, old preserved, side-by-side view.
10. Scenario switch → verify dashboard updates within one cycle.
11. Resident cannot see another resident's reports.

---

## 13. Implementation Sequence

### Overall Timeline

| Date | Milestone |
|---|---|
| 14 Nov | Requirements and design approved |
| 15–16 Nov | Milestone 1: Foundation |
| 17–19 Nov | Milestone 2: Simulation and NetworkWatch |
| 20–22 Nov | Milestone 3: Resident Reports and Correlation |
| 23–25 Nov | Milestone 4: Jirani AI |
| 26–28 Nov | Milestone 5: OfflineConnect |
| 29 Nov – 1 Dec | Milestone 6: Integration and polish |
| 2–3 Dec | Integration testing, deployment, demo prep |
| 4 Dec | Submission |

---

### Milestone 1 — Foundation (15–16 Nov)

**Features:**
- Project directory structure created.
- FastAPI application with lifespan, health check endpoint.
- SQLAlchemy database setup with all ORM models, including `seed_meta`.
- `config.py` with all configurable values.
- Database seed script: 13 nodes created; `seed_meta` version guard implemented.
- Demo auth middleware: token validation, role extraction, `sessionStorage` documented.
- `MockAIProvider` implemented and unit-tested (no API key required).
- `.env` file, `.gitignore`, README skeleton.

**Dependencies:** None.

**Deliverables:** Running FastAPI server; `GET /api/health` returns 200; all tables created on startup; auth middleware returns 401 / 403 correctly; repeated startups do not duplicate seed data.

**Acceptance criteria:**
- `pytest tests/unit/test_input_validation.py` passes.
- `pytest tests/integration/test_auth_enforcement.py` passes.
- Server starts cleanly from empty database.
- Server started a second time does not add duplicate nodes or telemetry.
- `MockAIProvider.complete()` returns a non-empty string without raising.

---

### Milestone 2 — Simulation and NetworkWatch (17–19 Nov)

**Features:**
- Seeder generates 7-day historical telemetry at 5-minute intervals (26,208 records total, deterministic, seed_meta guard).
- `SimulationService` background thread starts, generates metrics at 60-second intervals, writes to DB.
- `AnomalyDetectionService` with all four metric rules and safeguards.
- `AlertManager` with deduplication logic.
- GET /api/nodes, GET /api/nodes/{id}/telemetry, GET /api/alerts endpoints.
- GET/POST /api/admin/simulation/scenario endpoints.
- NetworkWatch dashboard HTML/CSS/JS: node grid, alert panel.
- Chart.js historical chart (P2 — implement if time allows, else stub).

**Dependencies:** Milestone 1 complete.

**Deliverables:** Dashboard displays 13 nodes with live metrics; anomaly alerts appear when High Latency scenario is active; no duplicate alerts.

**Acceptance criteria:**
- `pytest tests/unit/test_anomaly_service.py` passes.
- `pytest tests/unit/test_alert_deduplication.py` passes.
- `pytest tests/unit/test_simulation_generator.py` passes.
- `pytest tests/integration/test_simulation_lifecycle.py` passes.
- Manual: dashboard shows nodes; switch to High Latency; alerts appear within one cycle.

---

### Milestone 3 — Resident Reports and Correlation (20–22 Nov)

**Features:**
- POST /api/reports with full validation, idempotency, ownership extraction.
- GET /api/reports (resident-scoped).
- GET/POST /api/admin/reports, GET /api/admin/reports/{id}.
- POST /api/admin/reports/{id}/reassessment.
- `CorrelationEngine` with per-node per-metric evaluation, baseline computation (temporal constraint), classification logic, rationale builder, evidence storage.
- Resident report form (online).
- My Reports view (resident).
- Admin Reports view with Correlation Evidence view.
- Reassess button.

**Dependencies:** Milestone 2 complete (needs seeded historical data for correlation baselines).

**Deliverables:** Report submitted → CorrelationAnalysis created within 5 seconds with correct classification; reassessment creates new record, preserves old.

**Acceptance criteria:**
- `pytest tests/unit/test_correlation_engine.py` passes.
- `pytest tests/unit/test_idempotency.py` passes.
- `pytest tests/unit/test_report_ownership.py` passes.
- `pytest tests/integration/test_report_flow.py` passes.
- `pytest tests/integration/test_reassessment.py` passes.
- `pytest tests/property/test_hypothesis.py` passes.
- Manual: demo scenarios 1, 2, 3, 6, 7, 9, 11.

---

### Milestone 4 — Jirani AI (23–25 Nov)

**Features:**
- `AIProvider` abstract base class (already created in Milestone 1).
- `OpenAIProvider` concrete implementation (MockProvider already functional from Milestone 1).
- `AIService` with context retrieval, role-based restrictions, prompt construction, context snapshot storage, conversation history.
- POST /api/ai/chat endpoint.
- Jirani AI frontend view.
- AI error handling (503 if provider unavailable; fallback to MockProvider if key absent).
- Provider selection via `AI_PROVIDER` environment variable; model configurable via `AI_MODEL`.

**Dependencies:** Milestone 3 (needs reports and correlations to retrieve as context).

**Deliverables:** AI answers questions about network conditions; cites record IDs; does not invent data; resident receives plain-language responses.

**Acceptance criteria:**
- `pytest tests/unit/test_ai_context.py` passes.
- `pytest tests/integration/test_ai_endpoint.py` passes (mock provider).
- Manual: demo scenario 8.

---

### Milestone 5 — OfflineConnect (26–28 Nov)

**Features:**
- Service Worker (`sw.js`): registration, cache-first static, mutation bypass, no API caching.
- IndexedDB module: `pending_reports` store, `sync_meta` store.
- `offline.js`: UUID generation, offline form submit, `syncPendingReports()`, Background Sync registration, online-event fallback, page-reload restore.
- Sync Now button.
- OfflineConnect view: online/offline indicator, pending count, last sync result, conflict display.
- Cached community resources (FAQ, contact) — P3, implement if time allows.

**Dependencies:** Milestone 1 (Service Worker needs static assets to exist).

**Deliverables:** Resident can submit report offline; pending reports sync automatically on reconnect; Sync Now works; page refresh restores pending count.

**Acceptance criteria:**
- Manual: demo scenarios 4, 5, 6 (offline paths).
- Browser tests: SW registers; POST not cached; IndexedDB populated on offline submit; pending count restores on reload.

---

### Milestone 6 — Integration and Polish (29 Nov – 1 Dec)

**Features:**
- P2 items not yet implemented: Chart.js historical charts (if not in M2), report filtering, side-by-side comparison view, Background Sync API (if not in M5), AI older incident retrieval.
- End-to-end cross-milestone testing.
- Error handling review: all API errors return structured JSON; no stack traces exposed.
- README with setup instructions, demo token setup, known limitations.
- Content-Security-Policy header.
- `Cache-Control: no-store` on all API responses.

**Dependencies:** Milestones 1–5 complete.

**Deliverables:** All P1 and achievable P2 items functional; full manual demonstration scenario list passes.

**Acceptance criteria:**
- Full pytest suite passes.
- All 11 manual demonstration scenarios pass.
- No console errors in browser during demonstration flow.

---

## 14. Requirements Traceability

| Requirement Group | Design Section | Backend Module | API Endpoint(s) | DB Entities | Tests |
|---|---|---|---|---|---|
| FR-NW-001–004 (dashboard display) | §4.1, §3.4 | `routers/nodes.py`, `services/telemetry.py` | GET /api/nodes, GET /api/nodes/{id}/telemetry | network_nodes, telemetry_records | unit: simulation_generator; integration: simulation_lifecycle |
| FR-NW-005–007, FR-NW-012 (alerts) | §3.7, §7.2, §8.8 | `services/alert.py`, `services/anomaly.py` | GET /api/alerts | alerts | unit: alert_deduplication, anomaly_service |
| FR-NW-009–010 (simulation control) | §11.4, §3.9 | `routers/simulation.py`, `services/simulation.py` | GET/POST /api/admin/simulation/scenario | simulation_state | integration: simulation_lifecycle |
| FR-NW-011, FR-SIM-001–002 (seeding) | §11.2 | `seed/seeder.py` | — | telemetry_records, seed_meta | unit: simulation_generator, seed_idempotency |
| FR-SIM-003–010 (simulation lifecycle) | §11.3–11.6, §3.9 | `services/simulation.py` | — | telemetry_records, alerts, simulation_state | integration: simulation_lifecycle; property: alert_count_invariant |
| FR-RC-001–016 (correlation) | §7, §3.6, §3.5 | `services/correlation.py`, `services/anomaly.py`, `services/telemetry.py` | POST /api/admin/reports/{id}/reassessment | resident_reports, correlation_analyses, telemetry_records | unit: correlation_engine; integration: report_flow, reassessment; property: all correlation properties |
| FR-AI-001–011 (Jirani AI) | §10, §3.8 | `services/ai_service.py`, `services/providers/` | POST /api/ai/chat | ai_conversations, ai_messages | unit: ai_context, mock_provider; integration: ai_endpoint |
| FR-OC-001–016 (OfflineConnect) | §9, §4.1 | `static/sw.js`, `static/js/offline.js` | POST /api/reports | IndexedDB pending_reports | browser: SW tests; manual: scenarios 4, 5 |
| FR-AUTH-001–011 (authentication) | §8, §3.2 | `auth/dependencies.py` | All protected routes | — (no DB table) | unit: ownership; integration: auth_enforcement |
| NFR-001–004 (performance) | §1.4, §3 | FastAPI async, background tasks | — | Indexes on telemetry_records | integration: report_flow (timing assertion) |
| NFR-013–017 (maintainability) | §3, §8.5, §10.1 | `config.py`, `services/anomaly.py`, `services/providers/base.py` | — | — | unit: anomaly_service (config override) |
| NFR-018–021 (security) | §8.6–8.9 | `auth/dependencies.py`, FastAPI middleware | All routes | — | integration: auth_enforcement; browser: XSS test |
| SR-005–008 (input security / XSS) | §8.6, §4.3 | Pydantic schemas, `static/js/utils.js` | POST /api/reports, POST /api/ai/chat | — | unit: input_validation; browser: XSS test |
| SR-013–016 (data integrity) | §5.1 | SQLAlchemy models | — | FK constraints, UNIQUE on client_report_id | integration: report_flow, idempotency |

---

## 15. Technical Decisions and Risks

### 15.1 Architecture Decisions

| Decision | Chosen Approach | Alternatives Considered | Reason |
|---|---|---|---|
| Frontend framework | Vanilla JS | React, Vue | No build toolchain; reduces solo-dev friction; no deployment complexity |
| Correlation trigger | FastAPI BackgroundTasks | Celery + Redis, asyncio.create_task | BackgroundTasks is in-process, zero infra; adequate for single-machine demo |
| Simulation threading | `threading.Thread` | `asyncio` task, APScheduler | Thread keeps simulation independent of async event loop; simpler lifecycle management |
| SQLite timestamps | ISO 8601 TEXT strings | SQLAlchemy DateTime native | SQLite has no native DateTime; TEXT is explicit and portable |
| AI context references | Store all passed-in records (context snapshot) | Parse AI response for cited IDs | Parsing AI prose is unreliable; storing input context is accurate and safe |
| Token persistence | `sessionStorage` | `localStorage`, HttpOnly cookie | Clears on tab close; no CSRF needed; appropriate for demo; documented limitation |
| Service Worker API cache | No caching (pass-through) | Cache with no-store intent | Simplest and safest; no risk of leaking authenticated data |
| AI provider default | `MockAIProvider` (no key required) | Require real key | Keeps MVP functional without credentials; real provider opt-in via env var |
| AI model | Configurable via `AI_MODEL` env var, default `gpt-4o-mini` | Hardcoded | Allows switching without code change |
| Seed interval | 5-minute intervals (26,208 records) | 60-second (131k records), 1-hour (2,184 records) | Balances startup speed, baseline density and Chart.js visualisation quality |
| Seed idempotency | `seed_meta` version-marker table | COUNT check on telemetry_records | Version marker is reliable across schema changes; COUNT check is fragile |
| CSP inline scripts | Nonce-based for genuinely unavoidable inline; no `unsafe-inline` for scripts | `unsafe-inline` | Security best practice; Chart.js self-hosted so `script-src 'self'` is sufficient |

### 15.2 Technical Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| Seeding 26,208 telemetry records too slow at startup | Low | Delays first demo start | Seed takes ~2–5 seconds at 5-min intervals; seed_meta guard skips on subsequent startups; also exposable as one-time CLI command |
| LLM API unavailable or key missing | Medium | Jirani AI non-functional | App starts without key (warning only); AI view shows graceful error; demo can proceed without AI |
| Background Sync not available in demo browser | Medium | Offline sync relies on online-event fallback | Fallback is P1; demo on Chrome (which supports Background Sync) |
| Hypothesis tests run slowly on CI | Low | Slow test suite | Set `max_examples=50` for hackathon; increase for production |
| SQLite concurrent access from simulation thread and web requests | Low | Database lock contention | SQLAlchemy connection pool with `check_same_thread=False`; WAL mode enabled |
| Correlation engine exceeds 5-second SLA with thin DB | Low | Classification delayed | BackgroundTasks runs in-process; no network hops; baseline query is indexed |

### 15.3 Deferred Decisions

The following decisions were acknowledged during requirements but intentionally deferred to design:

| Decision | Resolution in This Document |
|---|---|
| Token persistence mechanism | `sessionStorage` (§8.4) |
| Specific LLM provider | OpenAI as default; configurable (§10.2) |
| Nodes designated as DOWN in Node Downtime scenario | Node B2 and Node D1 as defaults; configurable in `config.py` (§11.4) |
| AI context parsing vs input-recording for citations | Input-recording approach (§10.6) |

### 15.4 MVP Limitations

| Limitation | Location in Spec |
|---|---|
| Demo auth not production-ready | §8.1, SR-001, README |
| `sessionStorage` token accessible to JS | §8.4 |
| AI citations record all context-passed records, not only cited ones | §10.6 |
| Semantic search not implemented | §13.2 out-of-scope |
| Cached community resources may not be implemented if P3 time runs short | FR-OC-016, §13.1 P3 |
| Side-by-side comparison view is P2; may not be delivered if Milestone 6 is tight | FR-RC-018, §13.1 P2 |
| Background Sync is P2; online-event fallback is P1 | FR-OC-009, §13.1 |

### 15.5 P1 Requirement Coverage Check

Every P1 requirement from §13.1 of the requirements specification is represented in this design:

| P1 Requirement | Design Coverage |
|---|---|
| Seeded historical telemetry | §11.2, Milestone 2 |
| Simulation background thread + lifecycle | §11.3, §11.6, Milestone 2 |
| Simulation scenario control | §11.4, §6.5, Milestone 2 |
| NetworkWatch dashboard | §4.1, §6.1, Milestone 2 |
| Unified Anomaly Detection Service | §3.5, §8.5, Milestone 2 |
| Active alert deduplication | §3.7, §8.8, §6.3, Milestone 2 |
| Resident report submission — online | §3.3, §6.3, Milestone 3 |
| Offline report submission + IndexedDB queuing | §9.5–9.6, Milestone 5 |
| Auto-sync + Sync Now | §9.8–9.9, Milestone 5 |
| client_report_id UUID + idempotency | §3.3, §6.3, §9.6, Milestone 3 |
| resident_session_id ownership | §3.2, §8.3, Milestone 3 |
| Automatic correlation analysis | §3.6, §7.1, Milestone 3 |
| Classification with per-node evidence | §7.1, §9.3, Milestone 3 |
| Symptom-to-metric mapping + anomaly detection | §3.5, §3.6, §7.1, Milestone 3 |
| Baseline temporal constraint | §7.1 Step 5, FR-RC-004, Milestone 3 |
| Minimum-sample guard + Blind Spot fallback | §3.5, §7.1, Milestone 3 |
| Jirani AI + AIProvider abstraction | §10, §3.8, Milestone 4 |
| Demo tokens via Authorization header | §8.1–8.3, Milestone 1 |
| Service Worker + cache-first static | §9.1–9.3, Milestone 5 |
| Administrator reassessment trigger | §3.6, §6.4, §9.6 (reassessment), Milestone 3 |

No P1 requirement is unrepresented. No requirement has been identified that cannot be implemented using the proposed architecture.

---

## Unresolved Technical Decisions Requiring Approval

All six technical decisions raised in the v1.0 design specification have now been approved and applied. No unresolved decisions remain.

---

## Technical Decision Register

This register is the authoritative record of every significant technical decision made during design. It is frozen as of Design Specification v1.1.

| ID | Decision | Approved Approach | Status | Design Section |
|---|---|---|---|---|
| **TD-01** | Demo token storage across page refresh | `sessionStorage`; documented as demo-only compromise; never URL parameters | ✅ Approved | §8.4 |
| **TD-02** | LLM provider | `MockAIProvider` as default (no key required); `OpenAIProvider` as real provider; model configurable via `AI_MODEL` env var; real key never mandatory | ✅ Approved | §10.2 |
| **TD-03** | Node Downtime affected nodes | Node B2 and Node D1; configurable in `config.py` | ✅ Approved | §11.4 |
| **TD-04** | AI citation approach | Store all context-passed records as `context_references`; role-based retrieval enforced; no secrets stored; documented MVP limitation | ✅ Approved | §10.6 |
| **TD-05** | Database seeding | Idempotent startup seeding via `seed_meta` version-marker table; 5-minute seed interval (26,208 records total); CLI reset for development | ✅ Approved | §11.2, §5.1 |
| **TD-06** | Content Security Policy | No `unsafe-inline` for scripts; Chart.js self-hosted; `script-src 'self'`; nonce-based for any genuinely unavoidable inline scripts; `style-src 'unsafe-inline'` permitted for Chart.js canvas with documented justification | ✅ Approved | §8.6 |


## Report Timestamp Integrity and Confidence

### FR-TI-001: Preserve Client and Server Timestamps
Every resident report shall retain:
- `occurred_at`: the client-provided time when the connectivity issue reportedly occurred.
- `submitted_at`: the server-generated time when the backend received the report.

The server shall never allow the client to overwrite `submitted_at`.

### FR-TI-002: Timestamp Confidence Assessment
The backend shall calculate a separate timestamp confidence label using the difference between `occurred_at` and `submitted_at`.

Initial prototype thresholds:

| Condition | Confidence |
|---|---|
| Delay of 0–15 minutes | HIGH |
| Delay greater than 15 minutes and up to 2 hours | MEDIUM |
| Delay greater than 2 hours | LOW |
| Client timestamp more than 5 minutes in the future | LOW |
| Client timestamp up to 5 minutes in the future | MEDIUM |

The assessment shall be performed server-side.

### FR-TI-003: Separate Confidence from Correlation Outcome
Timestamp confidence shall remain separate from the correlation outcome:
- CORROBORATED
- UNVERIFIED
- BLIND_SPOT

A report may have any valid correlation outcome alongside any timestamp confidence label.

A low timestamp confidence shall not automatically invalidate a report or change its correlation outcome.

### FR-TI-004: Offline Submission Considerations
Reports submitted after being queued offline may have a substantial difference between their incident and server-received timestamps.

The system shall preserve both timestamps and reflect the resulting timestamp confidence. A delay alone shall not be treated as proof of dishonest reporting.

The interface shall distinguish timestamp confidence from network-correlation evidence.

---

*End of JiraniNet Design Specification v1.1*
