/* =====================================================================
   JiraniNet OfflineConnect: shared synchronization for saved reports

   Loaded on every resident page (after offline-db.js). Uses the existing
   IndexedDB store (window.JiraniNetOfflineDB, keyed by idempotency_key).

   Statuses stored on each report:
     pending        waiting for connectivity or the next retry
     syncing        being submitted now
     synced         accepted by the server (200/201)
     failed         permanent problem (400/409/422, other 4xx); has last_error
     auth_required  401/403: the resident must sign in again

   Rules
   - The original idempotency_key is always resent; a new one is never made.
     The server answers a repeated key with the existing report, so retries
     cannot create duplicates.
   - Reports are never deleted by synchronization.
   - Network errors, 408, 429 and 5xx keep the report pending, with a retry
     delay of 30 s doubling up to 10 min.
   - 401/403 stop the run. Automatic retries of auth_required happen only on a
     page load (for example after signing in again) or via Sync Now, never in
     a timer loop.
   - One run at a time: Web Locks across tabs, plus an in-page flag. A report
     stuck in "syncing" for over 2 minutes (closed tab) becomes pending again.
   - No tokens are written to IndexedDB. Authenticated API responses are not
     cached (the service worker never intercepts /api/).
   ===================================================================== */
(() => {
    "use strict";

    const TOKEN_KEY = "jiraninet_resident_token";
    const LOCK_NAME = "jiraninet-offline-sync";
    const BASE_DELAY_MS = 30 * 1000;
    const MAX_DELAY_MS = 10 * 60 * 1000;
    const STALE_SYNCING_MS = 2 * 60 * 1000;

    let running = false;
    let retryTimer = null;

    function db() {
        return window.JiraniNetOfflineDB || null;
    }

    function backoffMs(attempts) {
        const n = Math.max(1, attempts || 1);
        return Math.min(BASE_DELAY_MS * 2 ** (n - 1), MAX_DELAY_MS);
    }

    // "synced" | "temporary" | "auth" | "permanent"
    function classify(status) {
        if (status === 200 || status === 201) return "synced";
        if (status === 401 || status === 403) return "auth";
        if (status === 408 || status === 429 || status >= 500) return "temporary";
        return "permanent";
    }

    // Safe, resident-friendly message from a 4xx body (string or FastAPI list).
    function validationMessage(body) {
        const detail = body && body.detail;

        if (typeof detail === "string" && detail.trim()) {
            return detail.trim().slice(0, 300);
        }

        if (Array.isArray(detail)) {
            const messages = detail
                .map((item) => (item && typeof item.msg === "string" ? item.msg : ""))
                .map((msg) => msg.replace(/^Value error,\s*/i, "").trim())
                .filter(Boolean);

            if (messages.length) return [...new Set(messages)].join(" ").slice(0, 300);
        }

        return "The server could not accept this report.";
    }

    function isDue(report, now, trigger) {
        if (report.status === "syncing") {
            const started = Date.parse(report.sync_started_at || "");
            return !Number.isFinite(started) || now - started > STALE_SYNCING_MS;
        }

        if (report.status === "pending") {
            // Reconnecting or Sync Now: try at once instead of waiting.
            if (trigger === "manual" || trigger === "online") return true;
            const next = Date.parse(report.next_retry_at || "");
            return !Number.isFinite(next) || next <= now;
        }

        // Legacy records from the earlier sync code: "failed" with no reason
        // were usually temporary network errors, so retry them.
        if (report.status === "failed" && !report.last_error) return true;

        if (report.status === "auth_required") {
            return trigger === "manual" || trigger === "load";
        }

        return false;
    }

    function notify(summary) {
        try {
            window.dispatchEvent(new CustomEvent("jiraninet:offline-sync", { detail: summary }));
        } catch (error) { /* non-browser environment */ }
    }

    async function scheduleRetry() {
        clearTimeout(retryTimer);
        retryTimer = null;

        const store = db();
        if (!store) return;

        const reports = await store.getAllReports();
        const times = reports
            .filter((r) => r.status === "pending" && r.next_retry_at)
            .map((r) => Date.parse(r.next_retry_at))
            .filter(Number.isFinite);

        if (!times.length) return;

        const wait = Math.max(Math.min(...times) - Date.now(), 1000);
        retryTimer = setTimeout(() => syncPending({ trigger: "retry" }), wait);
    }

    async function submit(report, token) {
        return fetch("/api/reports", {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Authorization": `Bearer ${token}`
            },
            body: JSON.stringify({
                idempotency_key: report.idempotency_key,   // always the original key
                zone: report.zone,
                issue_type: report.issue_type,
                description: report.description,
                occurred_at: report.occurred_at
            })
        });
    }

    async function runOnce(trigger) {
        const store = db();
        const summary = { trigger, attempted: 0, synced: 0, pending: 0, failed: 0, auth: false, skipped: false };

        if (!store) return { ...summary, skipped: true, reason: "no-db" };
        if (typeof navigator !== "undefined" && navigator.onLine === false) {
            return { ...summary, skipped: true, reason: "offline" };
        }

        const token = sessionStorage.getItem(TOKEN_KEY);
        if (!token) return { ...summary, skipped: true, reason: "no-token", auth: true };

        const now = Date.now();
        const due = (await store.getAllReports())
            .filter((report) => report.idempotency_key && isDue(report, now, trigger))
            .sort((a, b) => String(a.created_at).localeCompare(String(b.created_at)));

        for (const report of due) {
            const key = report.idempotency_key;
            const attempts = (report.attempts || 0) + 1;

            await store.updateReport(key, {
                status: "syncing",
                sync_started_at: new Date().toISOString(),
                attempts
            });

            summary.attempted++;

            let response = null;
            try {
                response = await submit(report, token);
            } catch (error) {
                response = null;   // network failure
            }

            const kind = response ? classify(response.status) : "temporary";

            if (kind === "synced") {
                await store.updateReport(key, {
                    status: "synced",
                    synced_at: new Date().toISOString(),
                    last_error: null,
                    next_retry_at: null
                });
                summary.synced++;
                continue;
            }

            if (kind === "auth") {
                await store.updateReport(key, {
                    status: "auth_required",
                    last_error: "Your session has ended. Sign in again to send this report.",
                    next_retry_at: null
                });
                summary.auth = true;
                break;   // the same token will fail for the rest too
            }

            if (kind === "temporary") {
                const delay = backoffMs(attempts);
                await store.updateReport(key, {
                    status: "pending",
                    last_error: response
                        ? `The server was temporarily unavailable (HTTP ${response.status}). It will retry automatically.`
                        : "No connection to the server. It will retry automatically.",
                    next_retry_at: new Date(Date.now() + delay).toISOString()
                });
                summary.pending++;
                continue;
            }

            // Permanent: keep the report and explain why.
            const body = await response.json().catch(() => ({}));
            await store.updateReport(key, {
                status: "failed",
                last_error: validationMessage(body),
                next_retry_at: null
            });
            summary.failed++;
        }

        return summary;
    }

    async function syncPending(options = {}) {
        const trigger = options.trigger || "manual";

        if (running) return { trigger, skipped: true, reason: "busy" };
        running = true;

        try {
            let summary;

            if (typeof navigator !== "undefined" && navigator.locks && navigator.locks.request) {
                summary = await navigator.locks.request(LOCK_NAME, { ifAvailable: true }, (lock) =>
                    lock ? runOnce(trigger) : { trigger, skipped: true, reason: "busy" }
                );
            } else {
                summary = await runOnce(trigger);
            }

            notify(summary);
            return summary;
        } catch (error) {
            console.error("OfflineConnect synchronization error:", error);
            const summary = { trigger, skipped: true, reason: "error" };
            notify(summary);
            return summary;
        } finally {
            running = false;
            try {
                await scheduleRetry();
            } catch (error) { /* ignore */ }
        }
    }

    window.JiraniOfflineSync = Object.freeze({
        syncPending,
        classify,
        backoffMs,
        validationMessage,
        isDue
    });

    // Automatic triggers on every resident page.
    if (typeof document !== "undefined" && !window.__jiraniOfflineSyncInit) {
        window.__jiraniOfflineSyncInit = true;

        const start = () => syncPending({ trigger: "load" });

        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", start);
        } else {
            start();
        }

        window.addEventListener("online", () => syncPending({ trigger: "online" }));
    }
})();
