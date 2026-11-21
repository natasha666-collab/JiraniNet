const adminToken = sessionStorage.getItem("jiraninet_admin_token");

const errorElement = document.getElementById("performanceError");
const refreshButton = document.getElementById("refreshPerformance");

if (!adminToken) {
    window.location.replace("login.html");
}

function updateMetric(id, value, suffix = "") {
    const element = document.getElementById(id);

    if (element) {
        element.textContent =
            value === null || value === undefined
                ? "—"
                : `${value}${suffix}`;
    }
}

function showError(message) {
    errorElement.textContent = message;
    errorElement.hidden = false;
}

async function loadPerformance() {
    if (!adminToken) return;

    errorElement.hidden = true;
    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const response = await fetch("/api/dashboard/performance", {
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
            throw new Error("Unable to retrieve performance data.");
        }

        const data = await response.json();

        updateMetric("averageLatency", data.average_latency_ms);
        updateMetric("averageThroughput", data.average_throughput_mbps);
        updateMetric("averagePacketLoss", data.average_packet_loss_pct);
        updateMetric("totalMeasurements", data.total_measurements);
        updateMetric("onlineMeasurements", data.online_measurements);
        updateMetric("offlineMeasurements", data.offline_measurements);

        const updatedElement = document.getElementById("recordedAt");

        if (updatedElement) {
            updatedElement.textContent = data.recorded_at
                ? new Date(data.recorded_at).toLocaleString()
                : "No recent recording available";;
        }
        const refreshStatus = document.getElementById("performanceRefreshStatus");

        if (refreshStatus) {
            refreshStatus.textContent =
                `✓ Data successfully refreshed at ${new Date().toLocaleTimeString()}`;
        }

    } catch (error) {
        console.error("Performance loading error:", error);
        showError("Unable to load performance data. Please try again.");
    } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "↻ Refresh Data";
    }
}

refreshButton.addEventListener("click", loadPerformance);

loadPerformance();
