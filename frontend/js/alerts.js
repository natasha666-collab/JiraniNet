const adminToken = sessionStorage.getItem("jiraninet_admin_token");

const errorElement = document.getElementById("alertsError");
const refreshButton = document.getElementById("refreshAlerts");
const filterElement = document.getElementById("alertFilter");
const tableBody = document.getElementById("alertsTableBody");

let allAlerts = [];
let nodeNames = new Map();

if (!adminToken) {
    window.location.replace("login.html");
}

function updateAlertCount(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}

function formatValue(value) {
    return value === null || value === undefined
        ? "—"
        : value;
}

function formatDate(value) {
    return value
        ? new Date(value).toLocaleString()
        : "—";
}

function createCell(row, value) {
    const cell = row.insertCell();
    cell.textContent = value;
    return cell;
}

function createStatusCell(row, statusValue) {
    const cell = row.insertCell();
    const status = document.createElement("span");

    const isActive = statusValue === "active";

    status.className = `node-status ${
        isActive ? "status-offline" : "status-online"
    }`;

    status.textContent = isActive ? "Active" : "Resolved";

    cell.appendChild(status);
}

function showAlertsError(message) {
    errorElement.textContent = message;
    errorElement.hidden = false;
}

function updateAlertSummary(alerts) {
    const activeCount = alerts.filter(
        alert => alert.status === "active"
    ).length;

    const resolvedCount = alerts.filter(
        alert => alert.status === "resolved"
    ).length;

    updateAlertCount("totalAlerts", alerts.length);
    updateAlertCount("activeAlertsCount", activeCount);
    updateAlertCount("resolvedAlertsCount", resolvedCount);
}

function displayAlerts(alerts) {
    tableBody.replaceChildren();

    if (alerts.length === 0) {
        const row = tableBody.insertRow();
        const cell = row.insertCell();

        cell.colSpan = 7;
        cell.textContent = "No alerts found for this filter.";

        return;
    }

    alerts.forEach(alert => {
        const row = tableBody.insertRow();

        createCell(row, nodeNames.get(alert.node_id) || `Unknown Node (${alert.node_id})`);
        createCell(row, alert.metric);
        createCell(row, formatValue(alert.current_value));
        createCell(row, formatValue(alert.threshold));
        createCell(row, alert.reason);
        createStatusCell(row, alert.status);
        createCell(row, formatDate(alert.last_detected_at));
    });
}

function applyAlertFilter() {
    const selectedStatus = filterElement.value;

    const filteredAlerts = selectedStatus === "all"
        ? allAlerts
        : allAlerts.filter(
            alert => alert.status === selectedStatus
        );

    displayAlerts(filteredAlerts);
}

// isInitialLoad: true only for the load when the page opens, so it is not
// reported as a refresh.
async function loadAlerts(isInitialLoad = false) {
    if (!adminToken) return;

    errorElement.hidden = true;
    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const nodesResponse = await fetch("/api/dashboard/nodes", {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${adminToken}`,
                "Accept": "application/json"
            }
        });

        if (!nodesResponse.ok) {
            throw new Error("Unable to retrieve network node names.");
        }

        const nodesData = await nodesResponse.json();

        nodeNames = new Map(
            (nodesData.nodes || []).map(node => [node.id, node.name])
        );
        const response = await fetch("/api/alerts", {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${adminToken}`,
                "Accept": "application/json"
            }
        });

        if (response.status === 401 || response.status === 403) {
            sessionStorage.removeItem("jiraninet_admin_token");
            window.location.replace("login.html");
            return;
        }

        if (!response.ok) {
            throw new Error("Unable to retrieve network alerts.");
        }

        const data = await response.json();

        allAlerts = data.alerts || [];

        updateAlertSummary(allAlerts);
        applyAlertFilter();

        window.JiraniAdminStatus?.record(isInitialLoad === true ? "initial" : "manual");

    } catch (error) {
        console.error("Alerts loading error:", error);

        showAlertsError(
            "Unable to load network alerts. Please try again."
        );
    } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "↻ Refresh Data";
    }
}

refreshButton.addEventListener("click", () => loadAlerts(false));
filterElement.addEventListener("change", applyAlertFilter);

// Mobile sidebar navigation: shared js/resident-nav.js

// Shared refresh status line (js/admin-refresh-status.js)
window.JiraniAdminStatus?.attach("alertsUpdated");

loadAlerts(true);
