# JiraniNet — Requirements Specification

**Version:** 1.2

**Date:** 2 December 2026

**Author:** Solo developer — Kiroween 2026 Hackathon

**Submission Deadline:** 4 December 2026

**Status:** MVP implemented — see §0 Implementation Status for the as-built state of every requirement

---

## Revision History

| Version | Date | Changes |
|---|---|---|
| 1.0 draft | 14 Nov 2026 | Initial specification |
| 1.0 rev 1 | 14 Nov 2026 | Applied corrections: idempotency UUID; report ownership; explicit node distribution; per-node/per-metric correlation evaluation; unified anomaly detection service; PWA Background Sync with fallback; auth boundary clarifications; XSS output encoding; UTC/timezone timestamp consistency; MVP priority adjustments |
| 1.1 | 14 Nov 2026 | Applied audit must-fix corrections: resident_session_id server-side extraction (FR-AUTH-007, §11.1); conflicting-payload HTTP 409 handling (§11.2, §11.4); Service Worker mutation bypass and no authenticated-response caching (FR-OC-003); demo-token page-refresh and IndexedDB restore behaviour (FR-AUTH-003, §15); MVP priority split for reassessment trigger vs comparison view (§13.1); version and cross-reference consistency pass |
| 1.2 | 2 Dec 2026 | Added §0 Implementation Status from a code-level audit of the MVP: simulation control panel, timestamp confidence and future-time validation, admin report detail/history/reassessment, OfflineConnect shared synchronization. Original requirement text, IDs and priorities are unchanged; §0 records what is actually implemented. |

---

## 0. Implementation Status (as built, v1.2)

This section is authoritative for **current behaviour**. Sections 1–15 keep the original requirement text, IDs and priorities unchanged. Where an implementation differs from the original wording, the difference is stated here. Status values:

- **Implemented**: supported by current code (and backend tests where noted).
- **Partially implemented**: some of the requirement is met; the gap is stated.
- **Implemented differently**: the goal is met in a different way; the actual behaviour is stated.
- **Deferred beyond the current MVP — not implemented.**

Evidence is code-level and from the pytest suite. Frontend behaviour has not been verified by automated browser tests; manual browser testing is the owner's responsibility.

### 0.1 NetworkWatch (FR-NW)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-NW-001, FR-NW-002 | Implemented | `GET /api/dashboard/nodes`, `/overview`, `/performance` (admin-only); 13 nodes in 5 zones seeded by `backend/seed/seeder.py`. |
| FR-NW-003 | Partially implemented | Auto refresh (30/60/300 s, default 60) applies to the admin Overview only, configured in browser `localStorage` (`jiraninet_admin_settings`). Other sections refresh manually. A shared status line shows "Data loaded/refreshed at …" and "Auto Refresh disabled at …". |
| FR-NW-004 | **Deferred beyond the current MVP — not implemented.** | No telemetry history endpoint and no time-series charts. |
| FR-NW-005, FR-NW-012 | Implemented | `simulation.run_once` → `anomaly_detection.evaluate_telemetry_record` → `alert_manager.process_alert`; one active alert per node/metric, resolved on a NORMAL reading. Known gap: latency/loss/throughput alerts stay active while a node is DOWN (no reading resolves them). |
| FR-NW-006 | Implemented differently | Alert fields are `current_value`, `threshold`, `reason`, `status`, `first_detected_at`, `last_detected_at`, `resolved_at`; there is no `scenario` field. |
| FR-NW-007 | Partially implemented | `GET /api/alerts` sorted by `last_detected_at` desc; no pagination. |
| FR-NW-008 | Partially implemented | `is_up` is exposed and shown in the Nodes table; not browser-verified. |
| FR-NW-009, FR-NW-010 | Implemented | Admin **Network Simulation** page (`simulation.html`) and `/api/simulation/*` (admin-only). Three scenarios: `normal`, `high_latency_packet_loss` (all nodes: latency ×3, packet loss ≥12%, throughput ×0.5), `node_downtime` (nodes in `NODE_DOWNTIME_TARGETS`, default B2 and D1, reported DOWN with NULL metrics). Changes apply from the next cycle. Start/stop of the single worker. |
| FR-NW-011 | Implemented | 7 days at 5-minute intervals per node. |

### 0.2 Simulation (FR-SIM)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-SIM-001, 003, 004, 006, 010 | Implemented | `NetworkSimulation` singleton started/stopped in the FastAPI lifespan; default interval 60 s. |
| FR-SIM-002 | Partially implemented | Seeded values are reproducible (`random.Random(SEED_RANDOM_SEED + node_id)`); timestamps are anchored to the current time. |
| FR-SIM-005 | Implemented differently | Single module-level instance; `start()` does nothing while the thread is alive. Exposed to the API through `app.state.simulation`. |
| FR-SIM-007, FR-SIM-008 | Implemented differently | Scenario names and values as in FR-NW-009 above; downtime stores NULL metrics, not zero throughput. |
| FR-SIM-009 | Partially implemented | Scenario held in memory (thread-safe); resets to `normal` and the worker restarts when the server restarts. Not persisted to the database. |

### 0.3 Resident ground-truth correlation (FR-RC, §7, §9)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-RC-001 | Implemented differently | Correlation runs synchronously inside `POST /api/reports`, before the 201 response. |
| FR-RC-002, FR-RC-013 | Implemented differently | Window is `[occurred_at − 15 min, occurred_at]` (one-sided), all nodes in the zone. |
| FR-RC-003, 005, 006, 010 | Implemented | Per node/metric evaluation through the shared anomaly service; minimum 5 baseline samples; assessments are insert-only. |
| FR-RC-004 | Implemented differently | 7-day same-hour (±30 min, community timezone) baseline ending at `occurred_at − 15 min`; sample standard deviation; DOWN records excluded. |
| FR-RC-007 | Partially implemented | `no_signal` evaluates uptime only (spec also lists packet loss). |
| FR-RC-008, FR-RC-009, FR-RC-016 | Partially implemented | Outcomes `CORROBORATED` / `UNVERIFIED` / `BLIND_SPOT`; evidence, baseline and summary stored in one JSON `rationale` (one selected reading per node/metric). |
| FR-RC-011 | Implemented | Admin **Report Detail** page (`report-detail.html`) shows every assessment from `GET /api/reports/{id}/history`, oldest first, latest marked, initial vs reassessment distinguished, with summary, window, metrics and an evidence table. |
| FR-RC-012 | Implemented | Admin-only Reassess button calling `POST /api/reports/{id}/reassess` (200, synchronous); adds a new `reassessment` record, previous records unchanged. |
| FR-RC-014, FR-RC-015 | Partially implemented | The rationale summary explains each outcome; the exact explanatory notes in §9.5 are not displayed. |
| FR-RC-017 | **Deferred beyond the current MVP — not implemented.** | No filtering or pagination of admin reports. |
| FR-RC-018 | **Deferred beyond the current MVP — not implemented.** | No side-by-side comparison view (the history list is chronological). |
| §9.6 reassessment rules | Implemented differently | Stored as `assessment_type = "reassessment"`; no `triggered_by` field; "Latest" label shown in the admin UI. |

### 0.4 Jirani AI (FR-AI)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-AI-001 | Implemented | `POST /api/ai/chat` for admin and resident tokens. Floating widget (`jirani-chat.js`) on every admin page and all seven resident pages; each page reads only its own role's token (`data-role="resident"` on resident pages). |
| FR-AI-002, 007, 008, 010, 011 | Implemented | Read-only context; grounding rules in the system prompt; resident context strips node names and values; provider failure returns 503. |
| FR-AI-003 | Implemented | Providers: mock (default), OpenAI, Gemini via `providers/factory.py`; falls back to mock when a key is missing. |
| FR-AI-004, FR-AI-006 | Partially implemented | Context uses latest active alerts, latest correlations and latest telemetry per node; admin responses include alert/analysis ids; resident responses return `context_references: {}`. |
| FR-AI-005 | **Deferred beyond the current MVP — not implemented.** | No retrieval of older incidents by time period. |
| FR-AI-009 | Partially implemented | Conversations stored in `ai_conversations` / `ai_messages`, scoped by owner and role; history shown from browser `sessionStorage`; no read-history endpoint. |

### 0.5 OfflineConnect (FR-OC)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-OC-001 | Partially implemented | Multi-page app with a service worker; no web app manifest or icons, so it is not installable. |
| FR-OC-002 | Partially implemented | `sw-register.js` is included on three resident pages (dashboard, profile, settings). |
| FR-OC-003 | Implemented differently | The service worker never intercepts `/api/*` or non-GET requests, so authenticated responses are never cached. |
| FR-OC-004, FR-OC-005 | Implemented differently | Resident pages precached (cache-first); CSS/JS network-first with cache fallback; offline use requires one earlier online visit. Cache name `jiraninet-static-v11`. |
| FR-OC-006, 007, 008 | Implemented differently | Client UUID field is `idempotency_key` (not `client_report_id`); reports queued in IndexedDB `jiraninet-offline` / `pending_reports`; every retry resends the original key; the server returns the existing report for a repeated key. |
| FR-OC-009 | **Deferred beyond the current MVP — not implemented.** | No Background Sync API. |
| FR-OC-010, 011, 012, 013 | Implemented | Shared `js/offline-sync.js` on all seven resident pages: runs on page load, on the `online` event, on a retry timer and via Sync Now; one run at a time (in-page flag + Web Locks across tabs). |
| FR-OC-014 | Implemented | Network errors, 408, 429, 5xx → `pending` with backoff (30 s doubling, max 10 min). 400/409/422 and other 4xx → `failed` with the server's message. 401/403 → `auth_required`, run stops, retried only on page load or Sync Now. Reports are never deleted by sync. |
| FR-OC-015 | Partially implemented | Statuses (Pending, Syncing, Synced, Failed, Sign-in required) and explanations shown on Offline Reports only. |
| FR-OC-016 | **Deferred beyond the current MVP — not implemented.** | No cached FAQ/contact pages. |

### 0.6 Authentication and security (FR-AUTH, SR)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-AUTH-001 to 006, 008 to 011 | Implemented | Two demo bearer tokens from `.env`, compared with `hmac.compare_digest`; 401 missing/invalid, 403 wrong role; tokens in `sessionStorage`; residents see only their own reports. |
| FR-AUTH-007, SR-011 | Implemented differently | The resident identity is an HMAC derived from the token, mapped to one "live resident" record. **Known limitation:** one shared resident token means one resident identity, so isolation between different residents does not exist in this demo. |
| SR-005 | Partially implemented | Zone, issue type, UUID, timezone and future-time checks; no whitespace stripping. |
| SR-006 | Implemented differently | Some admin views use `innerHTML` with every dynamic value HTML-escaped; newer views use `textContent`. |
| SR-012 | **Deferred beyond the current MVP — not implemented.** | List endpoints have no limit/offset. |
| SR-016 | Implemented differently | Unique `idempotency_key`. |
| CSP header, `Cache-Control: no-store` on API | **Deferred beyond the current MVP — not implemented.** | Optional dev-only `Cache-Control: no-cache` for frontend files when `JIRANINET_DEV_NO_CACHE=1`. |

### 0.7 Timestamp integrity (FR-TI)

| ID | Status | Current behaviour / gap |
|---|---|---|
| FR-TI-001 | Implemented | `occurred_at` as submitted (never adjusted); `submitted_at` set by the server. |
| FR-TI-002 | Implemented | Derived on read by `backend/services/timestamp_confidence.py` from the two stored timestamps (normalised to UTC): **High** 0–15 min, **Medium** >15–60 min, **Low** >60 min, **Unknown** for invalid timestamps or an occurrence more than 5 minutes after submission. Returned as `timestamp_confidence` and `submission_delay_minutes` on every report response. |
| FR-TI-003 | Implemented | Confidence never affects correlation; low-confidence reports are still correlated (tested). |
| FR-TI-004 | Implemented | `occurred_at` more than 5 minutes in the future is rejected with 422 ("occurred_at cannot be in the future."), shown to the resident. Admin views show level, both times and the delay; resident My Reports shows plain-language "Time accuracy". |

### 0.8 Validation, errors and tests

| Item | Status | Current behaviour / gap |
|---|---|---|
| §11.2 Case B (same key, different payload → 409) | **Deferred beyond the current MVP — not implemented.** | A repeated key returns 200 with the existing report; 409 only when the key belongs to another resident. |
| §11.3 error body | Partially implemented | Only unhandled errors use `{"error": {...}}`; other errors use FastAPI's `{"detail": ...}`. |
| §11.5 correlation failure → Blind Spot | **Deferred beyond the current MVP — not implemented.** | A correlation error rolls back the report submission (500). |
| §8.4 zero standard deviation guard | **Deferred beyond the current MVP — not implemented.** | |
| §14 tests | Partially implemented | Pytest unit and integration suites (incl. simulation API, timestamp confidence, report detail/history/reassess) and Node `node --test tests/frontend/offline-sync.test.mjs` (11 tests) for offline sync logic. No property-based or browser tests. |

### 0.9 Features implemented beyond the original specification

Resident portal pages (Overview, Connectivity, Report an Issue, My Reports, Offline Reports, Profile, Settings); admin Settings (auto refresh, interval, panel visibility); shared admin refresh-status line; Overview Community Reports panel; shared mobile navigation (`resident-nav.js`) on admin and resident pages; Home and Back to Overview navigation; Jirani AI on all signed-in pages; `/api/insights/*`, `/api/reports/profile`, `/api/reports/connectivity/summary`, `/api/health`.

---

## Table of Contents

1. [Introduction](#1-introduction)
2. [Stakeholders and User Roles](#2-stakeholders-and-user-roles)
3. [User Stories](#3-user-stories)
4. [Functional Requirements](#4-functional-requirements)
5. [Non-Functional Requirements](#5-non-functional-requirements)
6. [Data Models](#6-data-models)
7. [Symptom-to-Metric Mapping](#7-symptom-to-metric-mapping)
8. [Anomaly Detection Rules](#8-anomaly-detection-rules)
9. [Correlation Classification Rules](#9-correlation-classification-rules)
10. [EARS-Style Acceptance Criteria](#10-ears-style-acceptance-criteria)
11. [Validation and Error Handling](#11-validation-and-error-handling)
12. [Security Requirements](#12-security-requirements)
13. [MVP Priorities and Out-of-Scope Features](#13-mvp-priorities-and-out-of-scope-features)
14. [Test Requirements](#14-test-requirements)
15. [Constraints and Assumptions](#15-constraints-and-assumptions)

---

## 1. Introduction

### 1.1 Purpose

JiraniNet is an AI-assisted, offline-first community network intelligence platform. Its central innovation is the **Resident Ground-Truth Correlation** engine, which systematically compares residents' lived connectivity experiences against objective network telemetry to produce classified, evidence-backed assessments of reported issues.

The platform serves two audiences: administrators who monitor and analyse network health, and residents who report connectivity problems and query network conditions. The initial version uses simulated network telemetry rather than physical networking equipment, making it demonstrable in a controlled environment.

### 1.2 Scope

This document covers all requirements for the JiraniNet MVP. The four capabilities in scope are:

- **NetworkWatch** — a network monitoring dashboard displaying simulated telemetry, historical metrics and anomaly alerts.
- **Resident Ground-Truth Correlation** — automated classification of resident reports against telemetry, with administrator-triggered reassessment.
- **Jirani AI** — a read-only AI assistant that answers questions about network conditions using retrieved telemetry, alerts and correlation records.
- **OfflineConnect** — an offline-first resident portal for submitting connectivity reports and accessing cached community resources.

### 1.3 Hackathon Context

This project is developed by a single student developer for the Kiroween 2026 hackathon. The final two days before the 4 December 2026 deadline (2–3 December) are reserved for integration, testing, deployment and demonstration. All MVP features must be functionally complete by 1 December 2026.

### 1.4 Glossary

| Term | Definition |
|---|---|
| **Telemetry** | Automated measurements from simulated network nodes: latency, packet loss, uptime and throughput. |
| **Node** | A simulated network device within a zone that produces telemetry. |
| **Zone** | A named geographic area containing two or three network nodes. |
| **Correlation window** | The ±15-minute time range around a resident's reported occurrence timestamp used to retrieve relevant telemetry. |
| **Historical baseline** | The rolling 7-day same-hour average and standard deviation for a given metric on a given node, computed using only observations that precede the incident timestamp. |
| **Corroborated** | A classification meaning available telemetry shows an anomaly consistent with the reported symptom on at least one node with sufficient evidence. |
| **Unverified** | A classification meaning relevant telemetry with sufficient baseline evidence exists but no metric shows an anomaly matching the reported symptom. Does not mean the resident's report is false. |
| **Blind Spot** | A classification meaning no metric on any node in the zone has sufficient telemetry and baseline evidence to evaluate the report. |
| **Anomaly** | A metric value that exceeds its configured statistical threshold relative to the historical baseline. |
| **Reassessment** | A new correlation analysis run against the latest available telemetry for the same report, preserving all prior records. |
| **Anomaly Detection Service** | The shared module used by both NetworkWatch and the Correlation engine to evaluate whether a metric value constitutes an anomaly. |
| **client_report_id** | A UUID generated in the browser when a report is first created, used to enforce idempotent submission. |
| **resident_session_id** | The demo session token value used to associate a report with the resident who submitted it. |
| **EARS** | Easy Approach to Requirements Syntax — a structured format for writing testable requirements. |
| **PWA** | Progressive Web Application — a web app with offline capabilities delivered via Service Workers. |
| **Background Sync** | A Web API that allows a Service Worker to retry queued operations when connectivity is restored, where the browser supports it. |
| **IndexedDB** | A browser-side database used to queue resident reports while the device is offline. |
| **AIProvider** | The abstract interface through which the backend communicates with an LLM API. |
| **Community timezone** | The configured local timezone used to define "same hour" for baseline comparisons. All stored timestamps are UTC; timezone conversion is applied only during baseline bucket calculation. |

---

## 2. Stakeholders and User Roles

### 2.1 Administrator

Administrators monitor network health, review resident reports, inspect correlation analyses and interact with the Jirani AI assistant. In the MVP they access admin functionality via a demo session token passed in an authorisation header. They do not manage individual resident accounts.

**Permissions:**
- View the NetworkWatch dashboard (all zones, all nodes)
- View, filter and inspect all resident reports from all residents
- View correlation analyses and their full supporting evidence
- Request reassessment of any resident report
- Compare previous and current assessments for a report
- Query Jirani AI
- View simulation control panel and trigger scenario changes

### 2.2 Resident

Residents submit connectivity reports and access community resources via the OfflineConnect portal. They can submit reports while offline and query the Jirani AI assistant. They cannot access raw telemetry, individual correlation records or other residents' reports.

**Permissions:**
- Submit a connectivity report (online or offline)
- View the status of their own submitted reports only
- Query Jirani AI
- Access cached community resources via OfflineConnect

### 2.3 Production Security Limitation

> ⚠️ **Important:** The MVP uses hardcoded demo session tokens for administrator and resident access. This is strictly for demonstration purposes and is not suitable for any production or real-user deployment. The codebase is structured so that proper authentication middleware (e.g. JWT-based auth) can replace the demo token system without redesigning routes or permission logic. This limitation must be documented in the project README and stated clearly during the hackathon demonstration.

---

## 3. User Stories

### 3.1 Administrator Stories

#### NetworkWatch

- **US-ADM-01:** As an administrator, I want to see a live dashboard of all network nodes across all zones so that I can assess overall network health at a glance.
- **US-ADM-02:** As an administrator, I want to view latency, packet loss, uptime and throughput metrics for each node so that I can identify which nodes are degraded.
- **US-ADM-03:** As an administrator, I want to see historical metric charts for any node over a selectable time range so that I can identify trends and recurring issues.
- **US-ADM-04:** As an administrator, I want to receive threshold-based anomaly alerts so that I am notified when a node's metrics exceed normal operating conditions.
- **US-ADM-05:** As an administrator, I want to control the simulation scenario (normal, high latency/packet loss, node downtime) so that I can demonstrate system behaviour during the hackathon presentation.

#### Resident Ground-Truth Correlation

- **US-ADM-06:** As an administrator, I want to view all resident reports with their correlation classifications so that I can understand which reports have been substantiated by telemetry.
- **US-ADM-07:** As an administrator, I want to inspect the full supporting evidence for any correlation analysis — including the per-node telemetry snapshot, baseline summary and classification rationale — so that I can verify the system's reasoning.
- **US-ADM-08:** As an administrator, I want to request a reassessment of any resident report so that updated telemetry can be applied to produce a fresh classification.
- **US-ADM-09:** As an administrator, I want to compare previous and current assessments side by side so that I can understand how additional telemetry has changed the classification.
- **US-ADM-10:** As an administrator, I want to filter reports by zone, issue type and classification so that I can focus on specific problem areas.

#### Jirani AI

- **US-ADM-11:** As an administrator, I want to ask Jirani AI questions about current network conditions so that I can get a concise, evidence-grounded summary without manually reviewing all records.
- **US-ADM-12:** As an administrator, I want Jirani AI to cite the specific alerts, telemetry and correlation records it used in its answer so that I can verify its sources.

#### System

- **US-ADM-13:** As an administrator, I want the system to operate with a clear demo session so that I can present it to judges without managing real user accounts.

### 3.2 Resident Stories

#### OfflineConnect — Report Submission

- **US-RES-01:** As a resident, I want to submit a connectivity report by selecting my zone, issue type and timestamp so that the system can investigate the problem I experienced.
- **US-RES-02:** As a resident, I want to add an optional description to my report so that I can provide context that metrics alone cannot capture.
- **US-RES-03:** As a resident, I want to submit a connectivity report while I am offline so that a poor connection does not prevent me from reporting a problem.
- **US-RES-04:** As a resident, I want my queued offline reports to synchronize automatically when my connection returns so that I do not have to remember to resend them.
- **US-RES-05:** As a resident, I want a manual "Sync Now" button so that I can trigger synchronization at a moment of my choosing if automatic sync has not yet fired.
- **US-RES-06:** As a resident, I want to see how many reports are queued for sync and the current sync status so that I know my reports have been received.
- **US-RES-07:** As a resident, I want to view the status of my own submitted reports so that I can see whether they have been processed.

#### Jirani AI

- **US-RES-08:** As a resident, I want to ask Jirani AI whether my zone is experiencing network problems so that I can understand whether my issue is widespread.
- **US-RES-09:** As a resident, I want Jirani AI to explain its answer in plain language so that I can understand it without technical knowledge.

---

## 4. Functional Requirements

### 4.1 NetworkWatch (FR-NW)

**FR-NW-001:** The system shall display a dashboard showing the current status of all 13 simulated network nodes across all five zones.

**FR-NW-002:** The system shall display the following metrics for each node: latency (ms), packet loss (%), uptime status (UP/DOWN) and throughput (Mbps).

**FR-NW-003:** The system shall refresh displayed node metrics at a configurable interval, with a default of 60 seconds.

**FR-NW-004:** The system shall display a time-series chart of historical metrics for any selected node over a user-selectable time range (minimum options: last 1 hour, last 6 hours, last 24 hours).

**FR-NW-005:** The system shall generate an anomaly alert when any monitored metric for a node exceeds its configured threshold, using the shared Anomaly Detection Service defined in Section 8.

**FR-NW-006:** Each anomaly alert shall record: the affected node, the affected metric, the threshold value, the actual value, and the UTC timestamp at which the anomaly was detected.

**FR-NW-007:** The system shall display all active and recent anomaly alerts on the dashboard, ordered by most recent first.

**FR-NW-008:** The system shall visually distinguish nodes in a DOWN state from nodes in an UP state on the dashboard.

**FR-NW-009:** The system shall provide a simulation control panel accessible to administrators that allows switching between three scenarios: Normal, High Latency/Packet Loss, and Node Downtime.

**FR-NW-010:** Scenario changes shall take effect within one simulation cycle (default 60 seconds) of being triggered.

**FR-NW-011:** The system shall support at least 7 days of seeded historical telemetry per node at the time of demonstration.

**FR-NW-012:** When a metric for a given node and metric combination returns to a non-anomalous value, the system shall mark the existing active alert for that node and metric as resolved rather than creating a new alert. The system shall not create a new active alert for the same node and metric while an existing unresolved alert for that combination is active.

### 4.2 Resident Ground-Truth Correlation (FR-RC)

**FR-RC-001:** The system shall automatically initiate a correlation analysis for every resident report within 5 seconds of the report being persisted to the database.

**FR-RC-002:** The correlation analysis shall retrieve all telemetry records for every node in the reported zone within a ±15-minute window of the reported occurrence timestamp.

**FR-RC-003:** The correlation analysis shall evaluate metrics independently for each node in the zone. A missing or insufficient baseline on one node shall not prevent evaluation of other nodes with sufficient evidence.

**FR-RC-004:** The correlation analysis shall compute a historical baseline for each relevant metric on each node using the rolling 7-day same-hour average and standard deviation. The baseline shall include only telemetry observations with a `recorded_at` timestamp strictly preceding the report's `occurred_at` timestamp.

**FR-RC-005:** The system shall use the shared Anomaly Detection Service (Section 8) to evaluate whether a metric value constitutes an anomaly, applying the same thresholds used by NetworkWatch.

**FR-RC-006:** The system shall require a minimum of 5 historical data points per metric per node before producing a non-Blind-Spot classification for that metric-node pair.

**FR-RC-007:** The system shall apply the symptom-to-metric mapping defined in Section 7 when selecting which metrics to evaluate for a given report.

**FR-RC-008:** The system shall classify each report as Corroborated, Unverified or Blind Spot according to the rules defined in Section 9, aggregating evidence across all nodes and metrics evaluated.

**FR-RC-009:** Each correlation analysis record shall store: the report ID, analysis timestamp (UTC), classification, the per-node telemetry values used, the baseline summary (mean, standard deviation, sample count) for each evaluated metric-node pair, and a human-readable rationale string.

**FR-RC-010:** The system shall never overwrite or delete a correlation analysis record. Each reassessment shall create a new record linked to the same report.

**FR-RC-011:** The administrator interface shall allow inspection of all correlation analysis records for a given report, including all previous assessments, ordered by analysis timestamp.

**FR-RC-012:** The system shall allow an administrator to request reassessment of any report via an explicit action in the administrator interface.

**FR-RC-013:** A reassessment shall retrieve the latest available telemetry for the original report's ±15-minute correlation window and recalculate the classification using a fresh historical baseline computed at reassessment time, using only observations that precede the original `occurred_at` timestamp. Future observations relative to the incident shall not contribute to the baseline.

**FR-RC-014:** The classification "Unverified" shall be accompanied by a display note stating that it does not imply the resident's report is false.

**FR-RC-015:** The classification "Blind Spot" shall be accompanied by a display note explaining that telemetry was insufficient to evaluate the report.

**FR-RC-016:** The system shall store the full per-node, per-metric supporting evidence for each analysis, sufficient for an administrator to independently verify the classification.

**FR-RC-017:** The administrator interface shall allow filtering of reports by zone, issue type and classification.

**FR-RC-018:** The administrator interface shall display a side-by-side comparison view for reports that have more than one analysis record.

### 4.3 Jirani AI (FR-AI)

**FR-AI-001:** The system shall provide a conversational AI assistant interface accessible to both administrators and residents.

**FR-AI-002:** The AI assistant shall be read-only. It shall not create, modify or delete any application data.

**FR-AI-003:** The system shall implement an abstract `AIProvider` interface. All LLM API calls shall be made through this interface. The concrete provider shall be selected via application configuration.

**FR-AI-004:** When answering a question, the system shall retrieve the following context: the last 10 relevant alerts, the last 10 relevant correlation records, current node status for all nodes, and relevant telemetry measurements for the zone, node or time period referenced in the question.

**FR-AI-005:** For questions referencing a specific older incident or time period, the system shall retrieve correlation records and telemetry relevant to that period rather than restricting retrieval to the most recent 10 records.

**FR-AI-006:** The AI assistant's response shall cite the specific records used (alert IDs, correlation analysis IDs, node names) so that the user can verify the sources.

**FR-AI-007:** The system shall instruct the AI provider, via the system prompt, that it must not invent metric values, node names or incidents not present in the retrieved context.

**FR-AI-008:** The system shall instruct the AI provider, via the system prompt, that it must not claim that a Corroborated classification proves that the network caused the resident's experience; it shall use appropriately qualified language (e.g. "consistent with", "suggests").

**FR-AI-009:** The AI assistant interface shall display a conversation history for the current session.

**FR-AI-010:** Resident-facing AI responses shall use plain, non-technical language. Administrator-facing responses may include technical detail.

**FR-AI-011:** If the AI provider is unavailable, the system shall return a clear error message rather than a fabricated response.

### 4.4 OfflineConnect (FR-OC)

**FR-OC-001:** The OfflineConnect portal shall be implemented as a section of the main JiraniNet web application, delivered as a Progressive Web Application (PWA).

**FR-OC-002:** The application shall register a Service Worker on first load.

**FR-OC-003:** The Service Worker shall apply a network-first caching strategy to GET requests to API routes and dashboard pages. POST, PUT, PATCH and DELETE requests shall not be intercepted or stored by the Service Worker cache; they shall always go directly to the network. API responses from authenticated endpoints shall not be stored in the Service Worker cache.

**FR-OC-004:** The Service Worker shall apply a cache-first caching strategy to all resident portal static assets (HTML, CSS, JavaScript, fonts, icons).

**FR-OC-005:** A resident shall be able to open the OfflineConnect portal, complete a connectivity report form and submit it while the device has no network connectivity.

**FR-OC-006:** When a resident creates a report in the browser, the application shall generate a UUID and assign it to the `client_report_id` field before storing the report in IndexedDB.

**FR-OC-007:** Reports submitted while offline shall be stored in the browser's IndexedDB with status "pending", including the `client_report_id` UUID.

**FR-OC-008:** The same `client_report_id` UUID shall be included in every synchronization attempt for that report. It shall not be regenerated between attempts.

**FR-OC-009:** The synchronization mechanism shall use the Background Sync API where the browser supports it, registering a sync tag when reports are queued.

**FR-OC-010:** Where Background Sync is not available, the application shall fall back to attempting synchronization when the browser's `online` event fires, indicating connectivity has been restored.

**FR-OC-011:** The application shall provide a "Sync Now" button that manually triggers synchronization of all pending reports, regardless of Background Sync availability.

**FR-OC-012:** When network connectivity is restored (detected via Background Sync, the `online` event, or manual trigger), the application shall attempt to synchronize all pending IndexedDB reports to the backend.

**FR-OC-013:** After a pending report is successfully synchronized, its status in IndexedDB shall be updated to "synced" and it shall be removed from the pending count.

**FR-OC-014:** If a sync attempt fails for a pending report due to a network error or server 5xx response, the report shall remain in IndexedDB with "pending" status. The failure shall be logged and the UI shall display a human-readable failure reason. The report shall not be silently discarded.

**FR-OC-015:** The portal shall display the current online/offline status, the number of reports pending synchronization and the result of the most recent sync attempt at all times. On page reload, the portal shall read IndexedDB state on initialisation and restore the correct pending report count and sync status without requiring any user action.

**FR-OC-016:** The OfflineConnect portal shall display a set of cached community resource pages (minimum: network issue FAQ, contact information) accessible without a network connection.

### 4.5 Simulation (FR-SIM)

**FR-SIM-001:** The system shall seed the database with at least 7 days of historical telemetry for all 13 nodes before the first demonstration run.

**FR-SIM-002:** Seeded telemetry shall use deterministic random generation (fixed seed value) so that demonstration results are reproducible.

**FR-SIM-003:** The simulation shall generate new telemetry records for all nodes at a configurable interval (default: 60 seconds).

**FR-SIM-004:** The simulation background thread shall be started once during application startup and stopped cleanly during application shutdown.

**FR-SIM-005:** The application shall prevent duplicate simulation threads from starting during development reloads (e.g. via a startup flag or thread registry).

**FR-SIM-006:** Under the Normal scenario, generated metrics shall fall within baseline ranges with low variance.

**FR-SIM-007:** Under the High Latency/Packet Loss scenario, affected nodes shall produce latency and packet loss values that exceed the anomaly thresholds defined in Section 8.

**FR-SIM-008:** Under the Node Downtime scenario, one or more designated nodes shall be marked DOWN and produce zero throughput for the duration of the scenario.

**FR-SIM-009:** Scenario transitions shall be persisted in application state so that the simulation thread applies the correct scenario on each generation cycle.

**FR-SIM-010:** The simulation shall invoke the shared Anomaly Detection Service after each generation cycle to evaluate generated metrics and produce alerts where thresholds are exceeded.

### 4.6 Authentication (FR-AUTH)

**FR-AUTH-001:** The MVP shall support two demo roles: Administrator and Resident.

**FR-AUTH-002:** Each role shall be associated with a hardcoded demo session token defined in application configuration (environment variable or config file excluded from version control).

**FR-AUTH-003:** Demo session tokens shall be passed by the client in an HTTP `Authorization` header. They shall not be embedded in publicly accessible frontend source files and shall never be stored in URL parameters. The mechanism for persisting the demo token across page refreshes (e.g. `sessionStorage` or `localStorage`) is a design decision to be resolved in the design specification; the chosen storage must not expose the token beyond the same origin.

**FR-AUTH-004:** Static frontend assets (HTML, CSS, JavaScript, Service Worker) and the Service Worker registration shall be accessible without a session token, so that the PWA can load and cache assets before a demo session is established.

**FR-AUTH-005:** All protected API endpoints shall require a valid demo session token in the `Authorization` header and return HTTP 401 if none is present or the token is invalid.

**FR-AUTH-006:** Administrator API endpoints shall return HTTP 403 if accessed with a resident token.

**FR-AUTH-007:** Resident API endpoints that return report data shall filter results to reports associated with the requesting resident's `resident_session_id`. The `resident_session_id` stored with a report shall be extracted by the backend from the validated `Authorization` header token at the time the report is received; it shall not be accepted as a client-supplied field in the request body. The resident-scoped report endpoint is not accessible with an administrator token; administrators access all reports through the administrator report endpoint (which is unrestricted).

**FR-AUTH-008:** Route-level permission checks shall be implemented in middleware or dependency injection so they can be replaced with a real authentication system without modifying route handlers.

**FR-AUTH-009:** The application shall not log session tokens.

**FR-AUTH-010:** A prominent comment in the authentication module and an entry in the project README shall state that the demo token system is for demonstration only and must not be used in production.

**FR-AUTH-011:** The system shall provide an API endpoint that returns all reports associated with the authenticated resident's `resident_session_id`, ordered by `submitted_at` descending.

---

## 5. Non-Functional Requirements

### 5.1 Performance

**NFR-001:** The NetworkWatch dashboard shall load and display current node status within 3 seconds on a local development machine.

**NFR-002:** A correlation analysis shall complete and persist its result within 5 seconds of a report being received.

**NFR-003:** The API shall respond to dashboard data requests within 2 seconds under normal simulation load.

**NFR-004:** The Jirani AI response shall be returned within 15 seconds under normal LLM API conditions.

### 5.2 Reliability

**NFR-005:** The simulation background thread shall recover from individual metric generation errors without stopping the thread. Failed generation cycles shall be logged and skipped.

**NFR-006:** The correlation engine shall handle missing or null telemetry values without raising unhandled exceptions.

**NFR-007:** Offline report synchronization shall be idempotent: re-submitting a report with a `client_report_id` that already exists in the database shall not create a duplicate report or trigger a duplicate correlation analysis.

**NFR-008:** The application shall start cleanly from a fresh database (empty except for seeded data) without manual intervention.

### 5.3 Usability

**NFR-009:** The resident report form shall be completable in under 60 seconds by a first-time user.

**NFR-010:** All classification labels (Corroborated, Unverified, Blind Spot) shall be accompanied by a plain-language tooltip or explanation visible in the UI.

**NFR-011:** The online/offline indicator shall be visible at all times on the OfflineConnect portal.

**NFR-012:** Error messages shown to users shall be written in plain language and not expose internal stack traces.

### 5.4 Maintainability

**NFR-013:** Anomaly thresholds shall be defined in a single application configuration file and not hardcoded in analysis logic.

**NFR-014:** The AIProvider interface shall be documented so that adding a new provider requires only implementing the interface and updating the configuration value.

**NFR-015:** Correlation classification logic shall be isolated in a dedicated module, separate from API route handlers and database access code.

**NFR-016:** Database models shall be defined using SQLAlchemy ORM. Raw SQL shall not be used except where explicitly justified.

**NFR-017:** The Anomaly Detection Service shall be implemented as a single shared module imported by both the simulation pipeline and the correlation engine. Its threshold configuration shall be read from the same configuration source by both consumers.

### 5.5 Security

**NFR-018:** User-supplied text inputs shall be validated against expected types and lengths before storage. Output containing user-supplied content shall be encoded for the rendering context (HTML entity encoding for HTML output) rather than relying solely on tag stripping.

**NFR-019:** The LLM API key shall be stored in an environment variable and never committed to source control.

**NFR-020:** Demo session tokens shall be stored in environment variables or a local config file excluded from version control.

**NFR-021:** The application shall not expose internal error details (stack traces, database schema information) in API error responses.

### 5.6 Testability

**NFR-022:** The correlation classification logic shall be fully testable without a running database or LLM API.

**NFR-023:** The simulation data generator shall accept an injectable random seed so tests can produce deterministic inputs.

**NFR-024:** The AIProvider interface shall be mockable so Jirani AI route tests do not require a live LLM API.

**NFR-025:** The Anomaly Detection Service shall be independently unit-testable, accepting metric values and configuration as inputs and returning a result without database access.

---

## 6. Data Models

The following describes the logical structure of each key entity. These are not code definitions.

### 6.1 NetworkNode

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `name` | String | Node identifier (e.g. "Node A1") |
| `zone` | String | Zone name (e.g. "Zone A") |
| `is_active` | Boolean | Whether the node is included in simulation |
| `created_at` | DateTime (UTC) | Record creation timestamp |

### 6.2 TelemetryRecord

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `node_id` | Integer | Foreign key → NetworkNode |
| `recorded_at` | DateTime (UTC) | Timestamp of the measurement |
| `latency_ms` | Float (nullable) | Latency in milliseconds |
| `packet_loss_pct` | Float (nullable) | Packet loss as a percentage (0–100) |
| `throughput_mbps` | Float (nullable) | Throughput in Mbps |
| `is_up` | Boolean | True if node was UP at measurement time |
| `scenario` | String (nullable) | Simulation scenario active at time of recording |

### 6.3 Alert

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `node_id` | Integer | Foreign key → NetworkNode |
| `metric` | String | Metric that triggered the alert (latency, packet_loss, throughput, uptime) |
| `threshold_value` | Float | The configured threshold that was exceeded |
| `actual_value` | Float | The measured value that triggered the alert |
| `triggered_at` | DateTime (UTC) | When the alert was generated |
| `resolved_at` | DateTime (UTC, nullable) | When the condition returned to normal (null = still active) |
| `scenario` | String (nullable) | Active simulation scenario at trigger time |

> **Active alert rule:** At most one unresolved Alert record shall exist per (node, metric) combination at any time. When an anomaly persists across consecutive cycles, the system updates the existing active alert's `actual_value` rather than inserting a new record. A new alert record is only created when no unresolved alert exists for that (node, metric) pair.

### 6.4 ResidentReport

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `client_report_id` | UUID | Client-generated UUID, unique constraint. Used for idempotent submission. |
| `resident_session_id` | String | The demo resident session token value, used to associate the report with its submitter. Not a foreign key to a user table. |
| `zone` | String | The zone selected by the resident |
| `issue_type` | Enum | One of: slow_connection, intermittent_connection, no_signal, other |
| `occurred_at` | DateTime (UTC) | Resident-provided or auto-captured occurrence time |
| `description` | String (nullable) | Optional free-text description (max 1000 characters) |
| `submitted_at` | DateTime (UTC) | Server-side timestamp when report was received |
| `sync_source` | Enum | One of: online, offline_sync |

### 6.5 CorrelationAnalysis

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `report_id` | Integer | Foreign key → ResidentReport |
| `analysed_at` | DateTime (UTC) | When this analysis was run |
| `classification` | Enum | One of: corroborated, unverified, blind_spot |
| `rationale` | String | Human-readable explanation of the classification |
| `is_reassessment` | Boolean | True if this is not the first analysis for this report |
| `telemetry_snapshot` | JSON | Per-node, per-metric telemetry values used (values and timestamps) |
| `baseline_summary` | JSON | Per-node, per-metric baseline: mean, std deviation, sample count |
| `window_start` | DateTime (UTC) | Start of the correlation window used |
| `window_end` | DateTime (UTC) | End of the correlation window used |
| `triggered_by` | Enum | One of: automatic, administrator |

> **Immutability rule:** CorrelationAnalysis records are insert-only. No application code path shall UPDATE or DELETE any record in this table.

### 6.6 AIConversation

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `role` | Enum | One of: administrator, resident |
| `started_at` | DateTime (UTC) | Conversation start time |

### 6.7 AIMessage

| Attribute | Type | Description |
|---|---|---|
| `id` | Integer | Primary key |
| `conversation_id` | Integer | Foreign key → AIConversation |
| `role` | Enum | One of: user, assistant |
| `content` | String | Message text |
| `sent_at` | DateTime (UTC) | Message timestamp |
| `context_references` | JSON (nullable) | IDs of alerts, analyses and telemetry records used to construct the prompt |

---

## 7. Symptom-to-Metric Mapping

The correlation engine shall evaluate only the metrics appropriate to the reported issue type. This mapping is authoritative and shall be implemented exactly as specified. Evaluation is performed independently per node per metric.

| Issue Type | Metrics Evaluated | Corroborated Condition |
|---|---|---|
| Slow connection | Latency, Throughput | Anomaly detected in latency OR throughput on at least one node with sufficient baseline |
| Intermittent connection | Packet loss, Uptime | Anomaly detected in packet loss OR uptime on at least one node with sufficient baseline |
| No signal | Uptime, Packet loss | Node DOWN during window on at least one node with sufficient baseline (uptime primary; packet loss secondary) |
| Other | Latency, Packet loss, Throughput, Uptime | Anomaly detected in ≥2 distinct metrics across the zone's nodes with sufficient baseline evidence |

---

## 8. Anomaly Detection Rules

The Anomaly Detection Service is a single shared module used by both NetworkWatch (for alert generation) and the Correlation engine (for classification). Both consumers apply identical threshold definitions from the same configuration source.

### 8.1 Statistical Baseline

For each metric on each node, the baseline is computed from historical telemetry as follows:

- **Scope:** Records for the specific node and metric within the same hour-of-day band (the hour of the target timestamp ±30 minutes), converted to community local time for bucket assignment, over the preceding 7 days.
- **Temporal constraint:** Only records with `recorded_at` strictly before the target event timestamp are included. This applies to both initial analysis and reassessment.
- **Mean (μ):** Arithmetic mean of all qualifying non-null values.
- **Standard deviation (σ):** Population standard deviation of the same sample set.
- **Sample count (n):** Count of qualifying non-null values used.

### 8.2 Timezone Handling

All timestamps are stored in UTC. When determining which historical records fall within the "same hour" baseline bucket, the system converts the target timestamp to the configured community timezone before extracting the hour band. The community timezone is set in application configuration (default: `Africa/Nairobi`).

### 8.3 Minimum Sample Guard

If `n < 5` for a given metric on a given node, that metric-node pair shall not contribute a Corroborated or Unverified result. If all evaluated metric-node pairs across the zone fail this guard, the report shall be classified as Blind Spot.

### 8.4 Zero Standard Deviation Guard

If `σ = 0`:
- If the current value equals μ: no anomaly.
- If the current value differs from μ: treat as an anomaly (any deviation from a perfectly stable baseline is significant).

### 8.5 Anomaly Threshold Rules

All threshold multipliers and absolute values shall be defined in application configuration and applied consistently by the shared Anomaly Detection Service.

| Metric | Anomaly Condition | Default Threshold |
|---|---|---|
| Latency (ms) | `current > μ + 2σ` | Multiplier: 2 |
| Packet loss (%) | `current > μ + 2σ` OR `current > 10%` (absolute) | Multiplier: 2; absolute: 10% |
| Throughput (Mbps) | `current < μ − 2σ` | Multiplier: 2 (below baseline) |
| Uptime | Node status is DOWN during the window | N/A (binary) |

### 8.6 Missing Value Handling

If a telemetry record has a null value for a required metric, that record shall be excluded from both baseline calculation and anomaly evaluation for that metric. If all records in the correlation window have null values for a metric on a given node, that metric-node pair is treated as having insufficient data.

### 8.7 Configurable Thresholds

All of the following shall be configurable without code changes:

- Statistical multiplier (default: 2)
- Absolute packet loss threshold (default: 10%)
- Minimum baseline sample count (default: 5)
- Correlation window duration (default: ±15 minutes)
- Historical baseline lookback window (default: 7 days)
- Baseline hour band (default: ±30 minutes)
- Community timezone (default: `Africa/Nairobi`)

### 8.8 Active Alert Deduplication

When the Anomaly Detection Service is invoked by the simulation pipeline:

1. Before creating a new Alert record for a (node, metric) pair, check whether an unresolved Alert already exists for that pair.
2. If one exists, update its `actual_value` to the latest measurement. Do not insert a new record.
3. If none exists, insert a new Alert record.
4. When a metric returns to a non-anomalous value, set `resolved_at` on the existing active Alert to the current UTC timestamp.

---

## 9. Correlation Classification Rules

### 9.1 Evaluation Unit

Evaluation is performed independently for each (node, metric) pair within the zone. Each pair produces one of three evidence states:

- **Anomaly confirmed:** The metric-node pair has n ≥ 5 baseline samples and the value is anomalous per Section 8.5.
- **No anomaly:** The metric-node pair has n ≥ 5 baseline samples and the value is not anomalous.
- **Insufficient evidence:** The metric-node pair fails the minimum sample guard (n < 5) or has no telemetry in the window.

### 9.2 Classification Logic

After evaluating all metric-node pairs indicated by the symptom mapping in Section 7:

**Corroborated:**
At least one metric-node pair yields "Anomaly confirmed" for a metric relevant to the reported symptom. For issue type "Other", at least two distinct metrics (not just two nodes for the same metric) must yield "Anomaly confirmed".

**Unverified:**
At least one metric-node pair yields "No anomaly" (i.e. sufficient evidence exists), and no metric-node pair yields "Anomaly confirmed".

**Blind Spot:**
Every evaluated metric-node pair yields "Insufficient evidence". No metric on any node in the zone has adequate telemetry or baseline data to evaluate the report.

### 9.3 Classification Priority

Corroborated > Unverified > Blind Spot. The first applicable classification in this order is assigned.

### 9.4 Rationale String Requirements

Each CorrelationAnalysis record shall include a rationale string stating:

- The correlation window (start and end timestamps, UTC)
- The community timezone used for baseline bucket calculation
- For each evaluated metric-node pair: the metric name, node name, baseline mean, standard deviation, sample count, values found in the window, anomaly threshold applied, and the evidence state (Anomaly confirmed / No anomaly / Insufficient evidence)
- The overall classification and the reason it was selected

### 9.5 Display Requirements

| Classification | Required UI Note |
|---|---|
| Corroborated | "Network telemetry shows conditions consistent with the reported issue." |
| Unverified | "Network telemetry does not show a matching anomaly. This does not mean the resident's report is incorrect." |
| Blind Spot | "Insufficient telemetry data was available to evaluate this report." |

### 9.6 Reassessment Rules

1. A reassessment shall be triggered only by an explicit administrator action.
2. The reassessment shall use the original report's `occurred_at` timestamp to define the correlation window (±15 minutes).
3. The reassessment shall retrieve the latest available telemetry for that window (not restricted to the telemetry snapshot from the original analysis).
4. The historical baseline shall be computed at reassessment time using only telemetry observations with `recorded_at` strictly before the original `occurred_at` timestamp. Telemetry added after the incident shall not influence the baseline.
5. A new CorrelationAnalysis record shall be created with `is_reassessment = True` and `triggered_by = administrator`.
6. No prior CorrelationAnalysis record shall be modified or deleted.
7. The administrator interface shall display all analysis records for a report in chronological order, with the most recent marked "Latest Assessment".

---

## 10. EARS-Style Acceptance Criteria

EARS patterns used:
- **Ubiquitous:** "The system shall [requirement]."
- **Event-driven:** "When [trigger], the system shall [response]."
- **Unwanted behaviour:** "If [condition], the system shall [response]."
- **State-driven:** "While [state], the system shall [behaviour]."
- **Optional feature:** "Where [feature is included], the system shall [behaviour]."

### 10.1 NetworkWatch

**AC-NW-01 (Event-driven):** When the NetworkWatch dashboard page loads, the system shall display the current status of all 13 nodes within 3 seconds.

**AC-NW-02 (Event-driven):** When a simulation cycle completes, the system shall store a new telemetry record for every active node and invoke the Anomaly Detection Service to evaluate each metric against its configured threshold.

**AC-NW-03 (Event-driven):** When the Anomaly Detection Service confirms an anomaly for a node and metric with no existing active alert, the system shall create a new Alert record and display it on the dashboard within one refresh cycle.

**AC-NW-04 (Event-driven):** When the Anomaly Detection Service confirms an anomaly for a node and metric with an existing active alert, the system shall update the existing alert's actual value and shall not create a duplicate alert record.

**AC-NW-05 (Event-driven):** When a previously anomalous metric returns to a normal value, the system shall set `resolved_at` on the existing active alert and remove it from the active alerts display.

**AC-NW-06 (State-driven):** While the Node Downtime scenario is active, the system shall mark the designated nodes as DOWN and reflect this status on the dashboard.

**AC-NW-07 (Unwanted behaviour):** If the simulation background thread encounters an error during a generation cycle, the system shall log the error and continue operating without stopping the thread.

**AC-NW-08 (Event-driven):** When an administrator selects a node and a time range, the system shall display a Chart.js time-series chart of that node's historical metrics for the selected range.

### 10.2 Resident Ground-Truth Correlation

**AC-RC-01 (Event-driven):** When a resident report is persisted to the database, the system shall initiate correlation analysis within 5 seconds.

**AC-RC-02 (Ubiquitous):** The system shall store a complete CorrelationAnalysis record — including per-node telemetry snapshot, per-node per-metric baseline summary, classification and rationale — for every analysis it completes.

**AC-RC-03 (Ubiquitous):** The system shall evaluate metrics independently for each node in the reported zone. A missing baseline on Node X shall not prevent evaluation of Node Y for the same metric.

**AC-RC-04 (Event-driven):** When an administrator requests reassessment of a report, the system shall create a new CorrelationAnalysis record and preserve all prior records for that report unchanged.

**AC-RC-05 (Unwanted behaviour):** If fewer than 5 historical telemetry samples exist for all evaluated metric-node pairs, the system shall classify the report as Blind Spot and record the reason in the rationale field.

**AC-RC-06 (Unwanted behaviour):** If the correlation engine encounters a null metric value in a telemetry record, the system shall exclude that record from baseline and anomaly calculations without raising an error.

**AC-RC-07 (Ubiquitous):** The historical baseline used for any analysis or reassessment shall contain only telemetry observations recorded before the report's `occurred_at` timestamp.

**AC-RC-08 (State-driven):** While displaying a report with multiple analysis records, the system shall show all records in chronological order and mark the most recent as "Latest Assessment".

**AC-RC-09 (Ubiquitous):** The system shall display the note "This does not mean the resident's report is incorrect" alongside every Unverified classification in the administrator interface.

### 10.3 Jirani AI

**AC-AI-01 (Event-driven):** When a user submits a question to Jirani AI, the system shall retrieve the last 10 relevant alerts, the last 10 relevant correlation records, current node status and relevant telemetry before constructing the prompt.

**AC-AI-02 (Ubiquitous):** The system shall include in every AI system prompt an explicit instruction that the assistant must not state metric values not present in the retrieved context.

**AC-AI-03 (Ubiquitous):** The system shall include in every AI system prompt an explicit instruction that the assistant must not claim that a Corroborated classification proves causation.

**AC-AI-04 (Unwanted behaviour):** If the LLM API returns an error or is unavailable, the system shall display a user-facing error message and shall not display a fabricated response.

**AC-AI-05 (Event-driven):** When a user asks about a specific older incident, the system shall retrieve correlation records and telemetry relevant to that incident rather than only the most recent 10 records.

**AC-AI-06 (Optional feature):** Where a resident is using the AI assistant, the system shall use a system prompt variant that requests plain-language explanations without technical jargon.

### 10.4 OfflineConnect

**AC-OC-01 (State-driven):** While the device has no network connectivity, the system shall allow a resident to complete and submit the connectivity report form using locally cached assets.

**AC-OC-02 (Event-driven):** When a resident submits a report in the browser, the system shall generate a UUID for `client_report_id` before storing the report in IndexedDB with status "pending".

**AC-OC-03 (Event-driven):** When a report is submitted while offline, the system shall store it in IndexedDB with status "pending" and increment the displayed pending count.

**AC-OC-04 (Where supported):** Where the Background Sync API is available, the system shall register a sync tag when reports are queued so that the Service Worker retries synchronization when connectivity is restored.

**AC-OC-05 (Where not supported):** Where Background Sync is not available, the system shall attempt synchronization when the browser's `online` event fires.

**AC-OC-06 (Event-driven):** When a pending report is successfully synchronized, the system shall update its IndexedDB status to "synced" and decrement the pending count.

**AC-OC-07 (Unwanted behaviour):** If a sync attempt fails for a pending report, the system shall retain the report in IndexedDB with "pending" status, record the failure reason, and display it to the resident. The report shall not be silently discarded.

**AC-OC-08 (Event-driven):** When the server receives a report submission with a `client_report_id` that already exists in the database, the system shall return a duplicate response without creating a new report or triggering a new correlation analysis.

**AC-OC-09 (Ubiquitous):** The system shall display the current online/offline status and the number of pending reports at all times on the OfflineConnect portal.

### 10.5 Simulation

**AC-SIM-01 (Ubiquitous):** The system shall seed the database with at least 7 days of deterministic historical telemetry for all 13 nodes using a fixed random seed before the first demonstration run.

**AC-SIM-02 (Event-driven):** When the application starts, the system shall start exactly one simulation background thread.

**AC-SIM-03 (Event-driven):** When the application shuts down, the system shall stop the simulation background thread cleanly without data corruption.

**AC-SIM-04 (State-driven):** While the High Latency/Packet Loss scenario is active, the system shall generate latency and packet loss values that exceed the configured anomaly thresholds for the affected nodes.

**AC-SIM-05 (Unwanted behaviour):** If the application is reloaded during development, the system shall not start a second simulation thread alongside the existing one.

---

## 11. Validation and Error Handling

### 11.1 Resident Report Input Validation

| Field | Validation Rule |
|---|---|
| `client_report_id` | Must be a valid UUID v4. Required. Reject with HTTP 422 if absent or malformed. |
| `resident_session_id` | Must not be accepted as a client-supplied field. The backend extracts this value from the validated `Authorization` header token and sets it server-side. Any `resident_session_id` field present in the request body shall be ignored. |
| `zone` | Must be one of: Zone A, Zone B, Zone C, Zone D, Zone E. Reject any other value with HTTP 422. |
| `issue_type` | Must be one of: slow_connection, intermittent_connection, no_signal, other. Reject any other value with HTTP 422. |
| `occurred_at` | Must be a valid ISO 8601 datetime. Must not be in the future. Must not be more than 30 days in the past. Reject invalid values with HTTP 422. |
| `description` | Optional. If provided, maximum 1000 characters. Strip leading/trailing whitespace. |

### 11.2 Duplicate Report Handling

If the server receives a report submission where `client_report_id` already exists in the database, it shall apply the following rules:

**Case A — Identical payload (genuine re-sync):** If `client_report_id` matches an existing record and the `zone`, `issue_type` and `occurred_at` values are identical, the server shall:
- Return HTTP 200 with a response body indicating the report was already received.
- Not create a new ResidentReport record.
- Not trigger a new correlation analysis.
- Not return HTTP 4xx or 5xx (the client shall treat this as a successful sync).

**Case B — Conflicting payload:** If `client_report_id` matches an existing record but `zone`, `issue_type` or `occurred_at` differs from the stored values, the server shall:
- Return HTTP 409 Conflict with an error body identifying which fields conflict.
- Not create a new ResidentReport record.
- Not modify the original report in any way.
- Not trigger a new correlation analysis.

### 11.3 API Error Response Standard

All API error responses shall use the following JSON structure:

```json
{
  "error": {
    "code": "<machine-readable error code>",
    "message": "<human-readable description>",
    "field": "<field name, if validation error — omit otherwise>"
  }
}
```

Internal stack traces, database schema details and raw exception messages shall not appear in API error responses.

### 11.4 HTTP Status Code Usage

| Situation | Status Code |
|---|---|
| Successful creation | 201 |
| Successful retrieval | 200 |
| Duplicate report — identical payload (already received) | 200 |
| Validation error | 422 |
| Duplicate report — conflicting payload | 409 |
| Missing or invalid session token | 401 |
| Insufficient permissions for role | 403 |
| Resource not found | 404 |
| Unexpected server error | 500 |

### 11.5 Correlation Engine Error Handling

- If telemetry retrieval fails, classify the report as Blind Spot and record the error reason in the rationale.
- If baseline computation fails for a metric-node pair (e.g. database error), exclude that pair and continue evaluating remaining pairs.
- If all metric-node pair computations fail, classify as Blind Spot.
- All correlation engine errors shall be logged with the report ID, timestamp and exception detail.

### 11.6 Simulation Error Handling

- If a single node's metric generation raises an exception, skip that node for the current cycle, log the error and continue.
- If the database write for a telemetry batch fails, log the error and retry on the next cycle. Do not crash the thread.

### 11.7 AI Provider Error Handling

- If the LLM API key is missing at startup, log a warning. Do not prevent the application from starting.
- If an API call times out or returns a non-200 response, return a structured error message to the user.
- If the retrieved context is empty (no relevant records found), include that fact in the prompt so the AI can respond honestly rather than hallucinating.

### 11.8 Offline Sync Error Handling

- If a sync request returns HTTP 200 indicating a duplicate (identical payload), mark the IndexedDB record as "synced".
- If a sync request returns HTTP 409 indicating a conflicting payload, mark the IndexedDB record as "conflict" and display the conflicting fields to the resident so they can inspect the issue. Do not retry automatically.
- If a sync request returns HTTP 422 (validation error), mark the IndexedDB record as "failed" with the server's error message so the resident can inspect and correct it.
- If a sync request returns a network error or 5xx, retain the record as "pending" for retry. Do not discard the report.

---

## 12. Security Requirements

### 12.1 Demo Authentication Limitations

**SR-001:** The MVP demo authentication system is strictly for demonstration purposes and is not suitable for production use. This limitation shall be documented in the README and in a prominent comment in the authentication module.

**SR-002:** Demo session tokens shall be defined in environment variables or a `.env` file. The `.env` file shall be listed in `.gitignore`.

**SR-003:** Demo session tokens shall be transmitted by clients in the `Authorization` header. They shall not be embedded in publicly accessible frontend source files (HTML, JavaScript bundles, or Service Worker scripts).

**SR-004:** The LLM API key shall be stored in an environment variable. It shall never appear in source code, logs or API responses.

### 12.2 Input Security

**SR-005:** All user-supplied text inputs (report description, AI query text) shall be validated for type and maximum length before storage.

**SR-006:** When user-supplied text is rendered in HTML output, it shall be HTML-entity-encoded at the point of rendering to prevent cross-site scripting (XSS). The application shall not use `innerHTML` or equivalent unsafe insertion methods to display user-provided content. Output encoding is the primary XSS defence; tag stripping alone is not sufficient.

**SR-007:** AI-generated response content shall be treated as untrusted when rendered in the browser. It shall be rendered as plain text or through a safe Markdown renderer that does not execute scripts. Raw HTML from the LLM shall not be injected into the DOM.

**SR-008:** Resident-provided text shall not be executed or evaluated as code at any point in the application.

### 12.3 API Security

**SR-009:** All protected API routes shall enforce session token authentication (FR-AUTH-005).

**SR-010:** Administrator-only routes (reassessment, simulation control, full report inspection) shall enforce the administrator role check (FR-AUTH-006).

**SR-011:** Resident-scoped report routes shall enforce that only reports belonging to the requesting resident's `resident_session_id` are returned. The `resident_session_id` for filtering shall be derived from the validated `Authorization` header token server-side, never from client-supplied request parameters (FR-AUTH-007).

**SR-012:** The application shall not expose a route that returns all telemetry or all reports without pagination or filtering, to prevent accidental data dumps.

### 12.4 Data Integrity

**SR-013:** The database shall use foreign key constraints to maintain referential integrity between reports and their correlation analyses.

**SR-014:** CorrelationAnalysis records shall be insert-only. No application code path shall issue an UPDATE or DELETE against the CorrelationAnalysis table.

**SR-015:** TelemetryRecord entries shall be insert-only. No application code path shall modify historical telemetry after insertion.

**SR-016:** The ResidentReport table shall enforce a unique constraint on `client_report_id` at the database level.

---

## 13. MVP Priorities and Out-of-Scope Features

### 13.1 In MVP Scope (must be complete by 1 December 2026)

| Priority | Feature |
|---|---|
| **P1** | Seeded historical telemetry for all 13 nodes (7 days, deterministic) |
| **P1** | Simulation background thread with configurable interval and clean lifecycle management |
| **P1** | Simulation scenario control (Normal, High Latency/Packet Loss, Node Downtime) |
| **P1** | NetworkWatch dashboard: live node status, current metrics, anomaly alerts |
| **P1** | Unified Anomaly Detection Service shared by NetworkWatch and Correlation engine |
| **P1** | Active alert deduplication (update existing active alert, do not create duplicates) |
| **P1** | Resident report submission — online path |
| **P1** | Offline report submission with IndexedDB queuing (OfflineConnect P1 scope) |
| **P1** | Basic synchronization: auto-sync on connectivity restore and manual Sync Now |
| **P1** | `client_report_id` UUID generation and idempotent server-side handling |
| **P1** | `resident_session_id` stored with reports; resident can view own reports only |
| **P1** | Automatic correlation analysis on report receipt |
| **P1** | Corroborated / Unverified / Blind Spot classification with full per-node evidence storage |
| **P1** | Symptom-to-metric mapping and statistical anomaly detection |
| **P1** | Historical baseline with temporal constraint (pre-incident observations only) |
| **P1** | Minimum-sample guard and Blind Spot fallback |
| **P1** | Jirani AI assistant with retrieved context and grounded responses |
| **P1** | AIProvider abstraction with one concrete LLM provider |
| **P1** | Demo admin/resident session tokens via Authorization header |
| **P1** | Service Worker registration and cache-first strategy for resident portal static assets |
| **P1** | Administrator reassessment trigger — ability to request reassessment of any report (FR-RC-012) |
| **P2** | Historical metric charts for individual nodes (Chart.js) |
| **P2** | Side-by-side comparison view of historical assessments for a report (FR-RC-018) |
| **P2** | Report filtering by zone, issue type and classification |
| **P2** | Background Sync API integration (with online-event fallback already in P1) |
| **P2** | AI context prioritization for older incidents |
| **P3** | Cached community resource pages in OfflineConnect |
| **P3** | Sync failure details UI (beyond basic failure indicator) |

### 13.2 Out of Scope for MVP

| Feature | Reason Deferred |
|---|---|
| Real authentication (JWT, OAuth, passwords) | Out of scope for hackathon; stub structure provided for later replacement |
| Resident contact details or severity ratings | Explicitly excluded by product decision |
| Semantic search over records | Too complex for MVP timeline |
| Physical network hardware integration | Simulation only for MVP |
| Multi-language / localization support | Post-MVP |
| Push notifications for alerts | Post-MVP |
| Report editing or deletion by residents | Not required for MVP |
| Admin user management (create/delete roles) | Post-MVP |
| Automated threshold tuning / ML-based anomaly detection | Post-MVP |
| Data export (CSV, PDF) | Post-MVP |
| Rate limiting on API endpoints | Post-MVP (noted as production concern) |
| End-to-end encryption of stored data | Post-MVP |
| Multi-tenancy (multiple communities) | Post-MVP |
| Background Sync API (beyond P2) | P2; online-event fallback covers P1 requirement |

---

## 14. Test Requirements

### 14.1 Unit Tests (Pytest)

The following modules shall have unit test coverage:

| Module | Key Test Scenarios |
|---|---|
| Anomaly Detection Service | Each threshold rule (latency, packet loss absolute, packet loss statistical, throughput, uptime DOWN); threshold boundary values; zero-σ edge case; null value exclusion; configurable threshold overrides; identical result when invoked from NetworkWatch path vs Correlation path with same inputs |
| Correlation engine — per-node evaluation | Corroborated when anomaly on one node; Unverified when evidence exists but no anomaly; Blind Spot when all nodes fail minimum sample guard; missing baseline on one node does not prevent evaluation of another node; symptom-to-metric mapping for each issue type |
| Correlation engine — baseline temporal constraint | Baseline excludes observations after `occurred_at`; reassessment baseline also excludes post-incident observations |
| Correlation engine — classification logic | Each issue type with sufficient evidence; "Other" requires ≥2 distinct metrics anomalous; priority order (Corroborated > Unverified > Blind Spot) |
| Simulation generator | Deterministic output with fixed seed; Normal scenario stays within thresholds; High Latency scenario exceeds thresholds; Node Downtime marks node DOWN |
| Alert deduplication | Active alert updated rather than duplicated on consecutive anomalous cycles; resolved_at set when metric normalises; new alert created after previous one resolved |
| Idempotency — client_report_id | Server returns 200 (already received) for duplicate UUID with identical payload; no new report created; no new correlation analysis triggered; server returns 409 for duplicate UUID with conflicting zone, issue_type or occurred_at; original report unchanged in both cases |
| Report ownership | Resident endpoint returns only reports matching resident_session_id derived from Authorization header; administrator endpoint returns all reports; request body field resident_session_id is ignored if supplied by client |
| Input validation | Valid and invalid zone values; valid and invalid issue types; future timestamps rejected; timestamps >30 days rejected; description length limit; malformed UUID rejected; missing client_report_id rejected |
| AI context retrieval | Correct number of records retrieved; prioritization by zone; older incident retrieval |

### 14.2 Integration Tests (Pytest)

| Scenario | Coverage |
|---|---|
| POST /reports → correlation analysis created | Full flow from report submission to persisted CorrelationAnalysis with correct classification |
| Duplicate POST /reports → 200, no duplicate | Assert report count unchanged; assert no second CorrelationAnalysis |
| Conflicting POST /reports → 409 | Assert HTTP 409 returned; assert original report payload unchanged; assert no second CorrelationAnalysis |
| resident_session_id not accepted from body | Assert that supplying a different resident_session_id in the request body does not alter which session ID is stored; stored value matches Authorization header token |
| Reassessment creates new record | Assert old record preserved and unchanged; new record created with is_reassessment=True |
| Reassessment baseline respects temporal constraint | Assert baseline sample set contains only pre-incident observations |
| AI endpoint returns cited sources | Assert context_references populated in AIMessage |
| Simulation thread lifecycle | Assert exactly one thread started on application start; assert clean shutdown |
| Demo token enforcement | Assert 401 without token; assert 403 for resident token on admin route; assert resident report endpoint filters by session |
| Alert deduplication — integration | Two consecutive anomalous simulation cycles produce one active Alert record, not two |

### 14.3 Property-Based Tests (Hypothesis)

| Property | Invariant to Test |
|---|---|
| Classification completeness | For any valid combination of telemetry and report inputs, the engine always returns exactly one of three classifications |
| Baseline temporal monotonicity | Adding post-incident observations to the database does not change the computed baseline for a past incident |
| Reassessment non-destructive | After reassessment, the count of CorrelationAnalysis records for a report is strictly greater than before |
| Threshold config | For any positive multiplier value, the Anomaly Detection Service produces a result without raising an exception |
| Alert count invariant | For any sequence of simulation cycles with any anomaly pattern, the count of unresolved alerts for a (node, metric) pair never exceeds 1 |
| Idempotency | Submitting the same (client_report_id, zone, issue_type, occurred_at) any number of times produces exactly one ResidentReport and one CorrelationAnalysis; submitting the same client_report_id with a different zone, issue_type or occurred_at always returns HTTP 409 and leaves the original record unchanged |

### 14.4 Manual Demonstration Test Scenarios

The following scenarios shall be verified manually before submission:

1. Submit a resident report while the High Latency scenario is active → verify Corroborated classification with per-node evidence visible.
2. Submit a resident report while the Normal scenario is active → verify Unverified classification with note that report is not disproved.
3. Submit a resident report immediately after seeding (insufficient baseline) → verify Blind Spot classification.
4. Take a device offline, submit a report, restore connectivity → verify auto-sync occurs without manual action; verify IndexedDB status updates to "synced".
5. Take a device offline, submit a report, press Sync Now after going online → verify manual sync works.
6. Submit the same report twice (same client_report_id, identical payload) → verify only one record in the database and HTTP 200 on the second submission. Submit the same client_report_id with a different zone → verify HTTP 409 and original report unchanged.
7. Ask Jirani AI about a specific zone during an active alert → verify cited alert and telemetry IDs in response.
8. Request admin reassessment → verify new CorrelationAnalysis record created; old record preserved; side-by-side view shows both.
9. Switch simulation scenario → verify dashboard updates within one cycle; verify new alert or alert resolution reflected.
10. Verify resident cannot access another resident's reports via the API.

---

## 15. Constraints and Assumptions

### 15.1 Solo Developer Constraint

The entire platform is designed and implemented by one person. Requirements have been scoped to be achievable within the available development time before 1 December 2026. No requirement should be added that cannot be completed in that timeframe without removing a P1 item.

### 15.2 Simulated Telemetry Assumption

All network telemetry is simulated. The system does not connect to physical network devices or real monitoring infrastructure. Simulated data is designed to be realistic enough to demonstrate correlation logic and AI-assisted analysis meaningfully.

### 15.3 Node Distribution

The 13 simulated nodes are distributed across zones as follows. This distribution is fixed and must be reflected in the database seed, simulation configuration and all documentation.

| Zone | Nodes | Count |
|---|---|---|
| Zone A | Node A1, Node A2, Node A3 | 3 |
| Zone B | Node B1, Node B2, Node B3 | 3 |
| Zone C | Node C1, Node C2, Node C3 | 3 |
| Zone D | Node D1, Node D2 | 2 |
| Zone E | Node E1, Node E2 | 2 |
| **Total** | | **13** |

### 15.4 Timeline Constraint

| Date | Milestone |
|---|---|
| 14 November 2026 | Requirements specification complete |
| TBD | Design specification complete |
| TBD | P1 features implemented and locally tested |
| 1 December 2026 | MVP feature-complete |
| 2–3 December 2026 | Integration, testing, deployment, demo preparation |
| 4 December 2026 | Submission deadline |

### 15.5 LLM API Assumption

The system assumes access to at least one functional LLM API (e.g. OpenAI, Google Gemini, Anthropic). The AIProvider abstraction isolates provider-specific code. If no API key is available during development, the AI feature may be stubbed; this shall be noted as a known limitation.

### 15.6 Browser Compatibility Assumption

The PWA and Service Worker features target modern browsers (Chrome, Firefox, Edge — latest stable versions). Background Sync API availability varies by browser; the online-event fallback covers environments where it is absent. Internet Explorer is not supported.

### 15.7 Single-Machine Deployment Assumption

For the hackathon, the application will run on a single local machine. No distributed deployment, containerization or cloud infrastructure is required for the submission, though the architecture shall not preclude these.

### 15.8 Timezone Assumption

The simulated community is assumed to operate in the `Africa/Nairobi` timezone (UTC+3, no DST). This value is configurable. All database timestamps are stored in UTC. Timezone conversion is applied only when computing same-hour baseline buckets.

### 15.9 Demo Token Persistence Assumption

The mechanism for persisting the demo session token across page refreshes is a design decision to be resolved in the design specification. Acceptable options include `sessionStorage` or `localStorage`, provided the chosen storage does not expose the token beyond the same origin. Tokens shall not be stored in URL parameters. The design specification must document the chosen approach and its security implications for a demo context.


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

*End of JiraniNet Requirements Specification v1.1*
