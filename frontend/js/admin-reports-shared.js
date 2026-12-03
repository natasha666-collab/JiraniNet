/* =====================================================================
   JiraniNet: shared community report loading and rendering (admin)

   Used by admin-reports.html (full list) and dashboard.html (five most
   recent reports). Existing endpoints only:
       GET /api/reports        list, newest first
       GET /api/reports/{id}   detail with the latest correlation outcome
       GET /api/insights/summary

   Exposes window.JiraniReports. Load before the page's own script.
   ===================================================================== */
(() => {
    "use strict";

    const TOKEN_KEY = "jiraninet_admin_token";

    const OUTCOME_LABELS = {
        CORROBORATED: { label: "Corroborated", pill: "pill-ok" },
        UNVERIFIED: { label: "Unverified", pill: "pill-warn" },
        BLIND_SPOT: { label: "Blind spot", pill: "pill-danger" }
    };

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    function formatDate(value) {
        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "Unknown date"
            : date.toLocaleString();
    }

    // Timestamp confidence (from the API; independent of correlation outcome)
    const CONFIDENCE = {
        high: { label: "High", pill: "pill-ok" },
        medium: { label: "Medium", pill: "pill-warn" },
        low: { label: "Low", pill: "pill-danger" },
        unknown: { label: "Unknown", pill: "pill-muted" }
    };

    function confidenceInfo(report) {
        return CONFIDENCE[report.timestamp_confidence] || CONFIDENCE.unknown;
    }

    function formatDelay(minutes) {
        if (typeof minutes !== "number" || !Number.isFinite(minutes)) return "not available";
        if (minutes < 1) return "under 1 min";
        if (minutes < 60) return `${Math.round(minutes)} min`;
        const hours = Math.floor(minutes / 60);
        const rest = Math.round(minutes % 60);
        if (hours < 24) return rest ? `${hours} h ${rest} min` : `${hours} h`;
        const days = Math.floor(hours / 24);
        return `${days} d ${hours % 24} h`;
    }

    function issueLabel(value) {
        const text = String(value || "Unknown issue").replaceAll("_", " ").toLowerCase();
        return text.charAt(0).toUpperCase() + text.slice(1);
    }

    function redirectToLogin() {
        sessionStorage.removeItem(TOKEN_KEY);
        window.location.href = "login.html";
    }

    // Returns parsed JSON, or null after redirecting to sign-in on 401.
    // Errors carry .status so callers can show 403, 404 and similar cases clearly.
    async function fetchJSON(path, options = {}) {
        const token = sessionStorage.getItem(TOKEN_KEY);

        if (!token) {
            redirectToLogin();
            return null;
        }

        const response = await fetch(path, {
            method: options.method || "GET",
            headers: {
                "Authorization": `Bearer ${token}`,
                "Accept": "application/json"
            }
        });

        // 401: session invalid or expired; cleared everywhere, back to sign-in.
        // 403: valid session without permission; reported as an error below.
        if (window.JiraniSession.handleAuthError(response, "admin")) {
            return null;
        }

        if (!response.ok) {
            const error = new Error(
                response.status === 403
                    ? "You do not have permission for this action."
                    : `Server returned ${response.status}`
            );
            error.status = response.status;
            throw error;
        }

        return response.json();
    }

    const fetchReports = () => fetchJSON("/api/reports");
    const fetchReportSummary = () => fetchJSON("/api/insights/summary");
    const fetchReport = (id) => fetchJSON(`/api/reports/${encodeURIComponent(id)}`);
    const fetchHistory = (id) => fetchJSON(`/api/reports/${encodeURIComponent(id)}/history`);
    const reassessReport = (id) =>
        fetchJSON(`/api/reports/${encodeURIComponent(id)}/reassess`, { method: "POST" });

    function outcomeInfo(outcome) {
        return OUTCOME_LABELS[outcome] || { label: outcome ? String(outcome) : "Pending", pill: "pill-muted" };
    }

    // The rationale is stored as a JSON string; fall back to plain text.
    function parseRationale(rationale) {
        if (!rationale) return null;
        if (typeof rationale === "object") return rationale;
        try {
            const parsed = JSON.parse(rationale);
            return parsed && typeof parsed === "object" ? parsed : { summary: String(rationale) };
        } catch {
            return { summary: String(rationale) };
        }
    }

    /* ---------- correlation (verification status) ---------- */

    async function loadCorrelation(reportId, elementId, compact) {
        const container = document.getElementById(elementId);
        if (!container) return;

        try {
            const detail = await fetchJSON(`/api/reports/${encodeURIComponent(reportId)}`);
            if (!detail) return;

            if (compact) {
                const known = OUTCOME_LABELS[detail.outcome];
                container.className = `pill ${known ? known.pill : "pill-muted"}`;
                container.textContent = known ? known.label : "Pending";
                return;
            }

            const outcome = detail.outcome || "Pending assessment";
            let rationale = "No correlation assessment is available yet.";

            if (detail.rationale) {
                try {
                    const parsed = typeof detail.rationale === "string"
                        ? JSON.parse(detail.rationale)
                        : detail.rationale;

                    rationale = parsed.summary || "Correlation assessment completed.";
                } catch {
                    rationale = detail.rationale;
                }
            }

            container.innerHTML = `
                <p><strong>Correlation:</strong> ${escapeHTML(outcome)}</p>
                <p>${escapeHTML(rationale)}</p>
            `;
        } catch (error) {
            console.error(`Report ${reportId} correlation error:`, error);

            if (compact) {
                container.className = "pill pill-muted";
                container.textContent = "Unavailable";
            } else {
                container.innerHTML = "<p>Correlation assessment unavailable.</p>";
            }
        }
    }

    /* ---------- rendering ---------- */

    function fullCard(report) {
        return `
            <article class="dashboard-panel report-card">
                <div class="panel-heading">
                    <div>
                        <h3>Report #${escapeHTML(report.id)}</h3>
                        <p>
                            Zone ${escapeHTML(report.zone)}
                            · ${escapeHTML(report.issue_type)}
                        </p>
                    </div>
                    <span class="report-status">Submitted</span>
                </div>

                <p>${escapeHTML(report.description || "No description provided.")}</p>

                <div class="report-meta">
                    <p>
                        <strong>Incident:</strong>
                        ${escapeHTML(formatDate(report.occurred_at))}
                    </p>
                    <p>
                        <strong>Received:</strong>
                        ${escapeHTML(formatDate(report.submitted_at))}
                    </p>
                    <p>
                        <strong>Timestamp confidence:</strong>
                        <span class="pill ${confidenceInfo(report).pill}">${escapeHTML(confidenceInfo(report).label)}</span>
                        · delay ${escapeHTML(formatDelay(report.submission_delay_minutes))}
                    </p>
                </div>

                <div class="correlation-details" id="correlation-${escapeHTML(report.id)}">
                    <p>Loading correlation assessment...</p>
                </div>

                <a href="report-detail.html?id=${encodeURIComponent(report.id)}" class="panel-link">
                    View details and assessment history →
                </a>
            </article>
        `;
    }

    function compactItem(report) {
        return `
            <li class="overview-report">
                <div>
                    <strong>${escapeHTML(issueLabel(report.issue_type))}</strong>
                    <span class="overview-report-meta">
                        Zone ${escapeHTML(report.zone)}
                        · ${escapeHTML(formatDate(report.submitted_at))}
                        · Time confidence: ${escapeHTML(confidenceInfo(report).label)}
                    </span>
                </div>
                <span class="pill pill-muted" id="overview-correlation-${escapeHTML(report.id)}">
                    Checking…
                </span>
            </li>
        `;
    }

    // options: { compact: boolean, limit: number, emptyText: string }
    function renderReports(container, reports, options = {}) {
        if (!container) return;

        const compact = options.compact === true;
        const list = Array.isArray(reports) ? reports : [];
        const shown = options.limit ? list.slice(0, options.limit) : list;

        if (shown.length === 0) {
            container.innerHTML = `
                <p class="empty-state">
                    ${escapeHTML(options.emptyText || "No community reports have been submitted yet.")}
                </p>
            `;
            return;
        }

        container.innerHTML = compact
            ? `<ul class="overview-reports">${shown.map(compactItem).join("")}</ul>`
            : shown.map(fullCard).join("");

        shown.forEach(report => {
            loadCorrelation(
                report.id,
                compact ? `overview-correlation-${report.id}` : `correlation-${report.id}`,
                compact
            );
        });
    }

    window.JiraniReports = Object.freeze({
        fetchReports,
        fetchReportSummary,
        fetchReport,
        fetchHistory,
        reassessReport,
        renderReports,
        escapeHTML,
        formatDate,
        formatDelay,
        confidenceInfo,
        outcomeInfo,
        issueLabel,
        parseRationale
    });
})();
