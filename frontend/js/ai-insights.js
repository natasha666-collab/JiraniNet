/**
 * JiraniNet — Network Insights
 * Loads real dashboard statistics and generates rule-based network analysis.
 * Jirani AI is provided separately through the chat interface.
 */
const API_BASE = "/api";

document.addEventListener("DOMContentLoaded", () => {
    // Shared refresh status line (js/admin-refresh-status.js)
    window.JiraniAdminStatus?.attach("insightsRefreshStatus");

    loadInsights(true);

    const refreshButton = document.getElementById("refreshInsights");

    if (refreshButton) {
        refreshButton.addEventListener("click", () => loadInsights(false));
    }
});

async function apiRequest(endpoint) {
    const token = sessionStorage.getItem("jiraninet_admin_token");

    if (!token) {
        throw new Error("Administrator session not found. Please log in again.");
    }

    const response = await fetch(`${API_BASE}${endpoint}`, {
        headers: {
            "Authorization": `Bearer ${token}`,
            "Content-Type": "application/json"
        }
    });

    if (response.status === 401 || response.status === 403) {
        sessionStorage.removeItem("jiraninet_admin_token");
        window.location.replace("login.html");
        throw new Error("Administrator session expired. Redirecting to login.");
    }

    if (!response.ok) {
        throw new Error(`Request failed (${response.status}).`);
    }

    return response.json();
}

// isInitialLoad: true only for the load when the page opens
async function loadInsights(isInitialLoad = false) {
    const refreshStatus = document.getElementById("insightsRefreshStatus");
    const errorElement = document.getElementById("insightsError");
    const refreshButton = document.getElementById("refreshInsights");

    if (refreshButton) {
        refreshButton.disabled = true;
        refreshButton.textContent = "Refreshing...";
    }

    if (refreshStatus) {
        refreshStatus.textContent = isInitialLoad === true
            ? "Loading insights..."
            : "Refreshing insights...";
    }

    if (errorElement) {
        errorElement.textContent = "";
        errorElement.hidden = true;
    }

    try {
        const [summary, overview, performance] = await Promise.all([
            apiRequest("/insights/summary"),
            apiRequest("/dashboard/overview"),
            apiRequest("/dashboard/performance")
        ]);

        updateSummaryCards(summary, overview, performance);
        updateNetworkHealthAnalysis(summary, overview, performance);
        updateRecurringIssues(summary);
        updateZoneInsights(summary);
        updateRecommendations(summary, overview, performance);

        window.JiraniAdminStatus?.record(isInitialLoad === true ? "initial" : "manual");
        } catch (error) {
        console.error("AI Insights loading failed:", error);

            if (errorElement) {
                errorElement.textContent = error.message;
                errorElement.hidden = false;
            }

            if (refreshStatus) {
                refreshStatus.textContent = "Unable to refresh insights.";
            }
        } finally {
            if (refreshButton) {
                refreshButton.disabled = false;
                refreshButton.textContent = "↻ Refresh Insights";
            }
        }
    }

function setText(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}

function updateSummaryCards(summary, overview, performance) {
    const totalNodes = Number(overview.total_nodes || 0);
    const activeNodes = Number(overview.active_nodes || 0);

    const networkHealth = totalNodes > 0
        ? Math.round((activeNodes / totalNodes) * 100)
        : 0;

    setText("networkHealth", `${networkHealth}%`);
    setText("activeAnomalies", summary.active_alerts ?? 0);
    setText("corroboratedReports", summary.corroborated_reports ?? 0);
    setText("unverifiedReports", summary.unverified_reports ?? 0);
    setText("blindSpotReports", summary.blind_spot_reports ?? 0);
}

function updateNetworkHealthAnalysis(summary, overview, performance) {
    const totalNodes = Number(overview.total_nodes || 0);
    const activeNodes = Number(overview.active_nodes || 0);
    const inactiveNodes = Number(overview.inactive_nodes || 0);
    const averageLatency = performance.average_latency_ms;
    const averagePacketLoss = performance.average_packet_loss_pct;

    const health = totalNodes > 0
        ? Math.round((activeNodes / totalNodes) * 100)
        : 0;

    const message = [
        `Network availability is ${health}% (${activeNodes} of ${totalNodes} nodes active).`,
        `${inactiveNodes} nodes are currently inactive.`,
        `There are ${summary.active_alerts} active alerts.`,
        averageLatency != null
            ? `Average latency: ${Number(averageLatency).toFixed(2)} ms.`
            : "Average latency data is unavailable.",
        averagePacketLoss != null
            ? `Average packet loss: ${Number(averagePacketLoss).toFixed(2)}%.`
            : "Average packet loss data is unavailable."
    ].join(" ");

    setText("networkHealthAnalysis", message);
}

function updateRecurringIssues(summary) {
    const container = document.getElementById("recurringIssues");
    if (!container) return;

    const issues = summary.reports_by_issue_type || [];

    if (issues.length === 0) {
        container.textContent = "No community issues have been reported yet.";
        return;
    }

    container.replaceChildren();

    issues.forEach(issue => {
        const item = document.createElement("p");
        const label = String(issue.issue_type || "Unknown")
            .replaceAll("_", " ");

        item.textContent = `${label}: ${issue.count} report(s)`;
        container.appendChild(item);
    });
}

function updateZoneInsights(summary) {
    const container = document.getElementById("zoneInsights");
    if (!container) return;

    const zones = summary.reports_by_zone || [];

    if (zones.length === 0) {
        container.textContent = "No zone reports are available.";
        return;
    }

    container.replaceChildren();

    zones.forEach(zone => {
        const item = document.createElement("p");
        item.textContent = `${zone.zone}: ${zone.count} report(s)`;
        container.appendChild(item);
    });
}

function updateRecommendations(summary, overview, performance) {
    const container = document.getElementById("aiRecommendations");
    if (!container) return;

    const recommendations = [];

    if (summary.active_alerts > 0) {
        recommendations.push(
            `Investigate the ${summary.active_alerts} active network alert(s).`
        );
    }

    if (summary.blind_spot_reports > 0) {
        recommendations.push(
            `Review telemetry coverage for the ${summary.blind_spot_reports} Blind Spot report(s).`
        );
    }

    if (summary.unverified_reports > 0) {
        recommendations.push(
            `Compare the ${summary.unverified_reports} Unverified report(s) with additional network observations.`
        );
    }

    const worstZone = [...(summary.reports_by_zone || [])]
        .sort((a, b) => b.count - a.count)[0];

    if (worstZone) {
        recommendations.push(
            `${worstZone.zone} has the highest reported issue count (${worstZone.count}). Review its recent connectivity patterns.`
        );
    }

    if (recommendations.length === 0) {
        recommendations.push(
            "No immediate recommendations. Continue monitoring network performance and community reports."
        );
    }

    container.replaceChildren();

    recommendations.forEach(recommendation => {
        const item = document.createElement("p");
        item.textContent = recommendation;
        container.appendChild(item);
    });
}
