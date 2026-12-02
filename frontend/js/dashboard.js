// ============================================
// JIRANINET - ADMIN DASHBOARD
// ============================================

// Retrieve the administrator token from this session
const adminToken = sessionStorage.getItem("jiraninet_admin_token");
const SETTINGS_KEY = "jiraninet_admin_settings";
const ALLOWED_REFRESH_INTERVALS = ["30", "60", "300"];
const DEFAULT_REFRESH_INTERVAL = 60;
let autoRefreshTimer = null;
let refreshInFlight = false;
let autoRequestController = null;

// Dashboard elements
const dashboardError = document.getElementById("dashboardError");
const refreshButton = document.getElementById("refreshDashboard");

// Redirect users who have not signed in
if (!adminToken) {
    window.location.replace("login.html");
}

// Update a dashboard element
function updateElement(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value ?? 0;
    }
}

// Display dashboard errors
function showDashboardError(message) {
    dashboardError.textContent = message;
    dashboardError.hidden = false;
}

// Fetch and display dashboard overview.
// Automatic refreshes skip when a request is already running and can be
// cancelled when automatic refresh is switched off.
// isInitialLoad: true only for the load when the page opens, so it is not
// reported as a refresh.
async function loadDashboard(isAutomatic = false, isInitialLoad = false) {
    if (!adminToken) return;

    if (isAutomatic === true && refreshInFlight) return;

    let controller = null;

    if (isAutomatic === true) {
        controller = new AbortController();
        autoRequestController = controller;
    }

    const signal = controller ? controller.signal : undefined;

    refreshInFlight = true;
    dashboardError.hidden = true;
    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const response = await fetch("/api/dashboard/overview", {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${adminToken}`,
                "Accept": "application/json"
            },
            signal
        });

        if (response.status === 401 || response.status === 403) {
            sessionStorage.removeItem("jiraninet_admin_token");
            window.location.replace("login.html");
            return;
        }

        if (!response.ok) {
            throw new Error("Unable to retrieve dashboard information.");
        }

        const data = await response.json();

        // Automatic refresh was switched off while this request was pending
        if (signal && signal.aborted) return;

        // Update the main statistics cards
        updateElement("totalNodes", data.total_nodes);
        updateElement("activeNodes", data.active_nodes);
        updateElement("inactiveNodes", data.inactive_nodes);
        updateElement("activeAlerts", data.active_alerts);
        updateElement("resolvedAlerts", data.resolved_alerts);

        // Update network summary panel
        updateElement("summaryTotalNodes", data.total_nodes);
        updateElement("summaryActiveNodes", data.active_nodes);
        updateElement("summaryInactiveNodes", data.inactive_nodes);

        // Update alert summary panel
        updateElement("summaryActiveAlerts", data.active_alerts);
        updateElement("summaryResolvedAlerts", data.resolved_alerts);
        window.JiraniAdminStatus?.record(
            isAutomatic === true ? "auto"
                : isInitialLoad === true ? "initial"
                : "manual"
        );

    } catch (error) {
        // A cancelled automatic request is expected, not an error
        if (signal && signal.aborted) return;

        console.error("Dashboard loading error:", error);

        showDashboardError(
            "Unable to load network information. Please check your connection and try again."
        );

    } finally {
        if (autoRequestController === controller) {
            autoRequestController = null;
        }

        refreshInFlight = false;
        refreshButton.disabled = false;
        refreshButton.textContent = "↻ Refresh Data";
    }
}

// Read and validate the saved automatic refresh preferences.
// Returns { enabled: boolean, interval: seconds }.
function readAutoRefreshSettings() {
    const defaults = {
        enabled: true,
        interval: DEFAULT_REFRESH_INTERVAL
    };

    let raw;

    try {
        raw = localStorage.getItem(SETTINGS_KEY);
    } catch (error) {
        console.error("Could not read automatic refresh settings:", error);
        return defaults;
    }

    // No saved preferences: use the defaults
    if (raw === null) {
        return defaults;
    }

    let saved;

    try {
        saved = JSON.parse(raw);
    } catch (error) {
        console.error("Saved dashboard settings are not valid JSON:", error);
        return { enabled: false, interval: DEFAULT_REFRESH_INTERVAL };
    }

    // Unreadable preferences must not start automatic refreshing
    if (saved === null || typeof saved !== "object" || Array.isArray(saved)) {
        return { enabled: false, interval: DEFAULT_REFRESH_INTERVAL };
    }

    let enabled;

    if (saved.autoRefresh === undefined) {
        enabled = true;
    } else {
        enabled = saved.autoRefresh === true;
    }

    let interval = DEFAULT_REFRESH_INTERVAL;
    const savedInterval = saved.refreshInterval;

    if (
        (typeof savedInterval === "string" || typeof savedInterval === "number") &&
        ALLOWED_REFRESH_INTERVALS.includes(String(savedInterval))
    ) {
        interval = Number(savedInterval);
    }

    return { enabled, interval };
}

// Stop the timer and cancel any pending automatic request
function stopAutoRefresh() {
    if (autoRefreshTimer) {
        clearInterval(autoRefreshTimer);
        autoRefreshTimer = null;
    }

    if (autoRequestController) {
        autoRequestController.abort();
        autoRequestController = null;
    }
}

function configureAutoRefresh() {
    // Always clear the existing timer first
    if (autoRefreshTimer) {
        clearInterval(autoRefreshTimer);
        autoRefreshTimer = null;
    }

    try {
        const settings = readAutoRefreshSettings();

        if (!settings.enabled) {
            stopAutoRefresh();
            return;
        }

        autoRefreshTimer = setInterval(
            () => loadDashboard(true),
            settings.interval * 1000
        );

    } catch (error) {
        console.error("Could not configure automatic refresh:", error);
        stopAutoRefresh();
    }
}

// Refresh dashboard when requested (always available)
refreshButton.addEventListener("click", () => loadDashboard(false));

// Mobile sidebar navigation: shared js/resident-nav.js

// "Active Network Alerts" preference: show or hide the dashboard's alert
// cards and Alert Summary panel. Missing value = shown (the default);
// any value other than true hides them, matching settings.js.
function applyAlertVisibility() {
    let showAlerts = true;

    try {
        const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");

        if (saved && typeof saved === "object" && saved.showAlerts !== undefined) {
            showAlerts = saved.showAlerts === true;
        }
    } catch (error) {
        console.error("Could not read alert display settings:", error);
    }

    ["activeAlerts", "resolvedAlerts", "summaryActiveAlerts"].forEach((id) => {
        const container = document.getElementById(id)
            ?.closest(".stat-card, .dashboard-panel");

        if (container) {
            container.hidden = !showAlerts;
        }
    });
}

// "Community Report Updates" preference: show or hide the Community Reports
// panel. Same rules as showAlerts (missing = shown, non-true = hidden).
function applyReportsVisibility() {
    let showReports = true;

    try {
        const saved = JSON.parse(localStorage.getItem(SETTINGS_KEY) || "{}");

        if (saved && typeof saved === "object" && saved.showReports !== undefined) {
            showReports = saved.showReports === true;
        }
    } catch (error) {
        console.error("Could not read report display settings:", error);
    }

    const panel = document.querySelector(".overview-reports-panel");

    if (panel) {
        panel.hidden = !showReports;
    }
}

// Community Reports panel: five most recent reports, refreshed on its own
// (shared loading and rendering: js/admin-reports-shared.js)
const overviewReportsButton = document.getElementById("refreshOverviewReports");
const overviewReportsList = document.getElementById("overviewReportsList");
const overviewReportsFeedback = document.getElementById("overviewReportsFeedback");
const OVERVIEW_REPORTS_LABEL = "↻ Refresh Reports";
let overviewReportsLoading = false;

async function loadOverviewReports(isInitialLoad = false) {
    const Reports = window.JiraniReports;

    if (overviewReportsLoading || !Reports || !overviewReportsList) return;

    overviewReportsLoading = true;

    if (overviewReportsButton) {
        overviewReportsButton.disabled = true;
        overviewReportsButton.textContent = isInitialLoad === true ? "Loading…" : "Refreshing…";
    }

    if (overviewReportsFeedback) {
        overviewReportsFeedback.textContent = "Loading community reports...";
    }

    try {
        const reports = await Reports.fetchReports();
        if (reports === null) return;   // redirected to login

        Reports.renderReports(overviewReportsList, reports, { compact: true, limit: 5 });

        if (overviewReportsFeedback) {
            const shown = Math.min(reports.length, 5);
            overviewReportsFeedback.textContent =
                `Showing ${shown} of ${reports.length} community report(s).`;
        }

        // The page's initial load is recorded by loadDashboard
        if (isInitialLoad !== true) {
            window.JiraniAdminStatus?.record("manual");
        }

    } catch (error) {
        console.error("Overview community reports error:", error);

        if (overviewReportsFeedback) {
            overviewReportsFeedback.textContent =
                "Unable to load community reports. Please try again.";
        }
    } finally {
        overviewReportsLoading = false;

        if (overviewReportsButton) {
            overviewReportsButton.disabled = false;
            overviewReportsButton.textContent = OVERVIEW_REPORTS_LABEL;
        }
    }
}

overviewReportsButton?.addEventListener("click", () => loadOverviewReports(false));

// Apply every saved dashboard preference
function applySavedSettings() {
    configureAutoRefresh();
    applyAlertVisibility();
    applyReportsVisibility();
}

// Shared refresh status line (js/admin-refresh-status.js)
window.JiraniAdminStatus?.attach("dashboardRefreshStatus");

// Load dashboard information when the page opens (not an automatic refresh)
loadDashboard(false, true);
loadOverviewReports(true);

// Apply the administrator's saved preferences
applySavedSettings();

// Apply preference changes made in another tab (key is null when storage is cleared)
window.addEventListener("storage", (event) => {
    if (event.key === SETTINGS_KEY || event.key === null) {
        applySavedSettings();
    }
});

// Re-read preferences when the page is shown, including back/forward cache restores
window.addEventListener("pageshow", applySavedSettings);

// Re-read preferences when the tab becomes visible again
document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
        applySavedSettings();
    }
});
