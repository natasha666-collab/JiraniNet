// ============================================
// JIRANINET - ADMIN DASHBOARD
// ============================================

// Retrieve the administrator token from this session
const adminToken = sessionStorage.getItem("jiraninet_admin_token");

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

// Fetch and display dashboard overview
async function loadDashboard() {
    if (!adminToken) return;

    dashboardError.hidden = true;
    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const response = await fetch("/api/dashboard/overview", {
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
            throw new Error("Unable to retrieve dashboard information.");
        }

        const data = await response.json();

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
        const refreshStatus = document.getElementById("dashboardRefreshStatus");

        if (refreshStatus) {
            refreshStatus.textContent =
                `✓ Data successfully refreshed at ${new Date().toLocaleTimeString()}`;
        }

    } catch (error) {
        console.error("Dashboard loading error:", error);

        showDashboardError(
            "Unable to load network information. Please check your connection and try again."
        );

    } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "↻ Refresh Data";
    }
}

// Refresh dashboard when requested
refreshButton.addEventListener("click", loadDashboard);

// Mobile sidebar navigation
const menuToggle = document.getElementById("menuToggle");
const sidebar = document.getElementById("sidebar");

menuToggle.addEventListener("click", () => {
    sidebar.classList.toggle("open");
});

// Load dashboard information when the page opens
loadDashboard();
