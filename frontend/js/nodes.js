const adminToken = sessionStorage.getItem("jiraninet_admin_token");

const errorElement = document.getElementById("nodesError");
const refreshButton = document.getElementById("refreshNodes");
const tableBody = document.getElementById("nodesTableBody");

if (!adminToken) {
    window.location.replace("login.html");
}

function updateNodeCount(id, value) {
    const element = document.getElementById(id);

    if (element) {
        element.textContent = value;
    }
}

function formatMetric(value, suffix = "") {
    return value === null || value === undefined
        ? "—"
        : `${value}${suffix}`;
}

function formatDate(value) {
    return value
        ? new Date(value).toLocaleString()
        : "No telemetry";
}

function createCell(row, value) {
    const cell = row.insertCell();
    cell.textContent = value;
    return cell;
}

function createStatusCell(row, label, statusClass) {
    const cell = row.insertCell();
    const status = document.createElement("span");

    status.className = `node-status ${statusClass}`;
    status.textContent = label;

    cell.appendChild(status);
}

function showNodesError(message) {
    errorElement.textContent = message;
    errorElement.hidden = false;
}

async function loadNodes() {
    if (!adminToken) return;

    errorElement.hidden = true;
    refreshButton.disabled = true;
    refreshButton.textContent = "Loading...";

    try {
        const response = await fetch("/api/dashboard/nodes", {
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
            throw new Error("Unable to retrieve network nodes.");
        }

        const data = await response.json();
        const nodes = data.nodes || [];

        const onlineNodes = nodes.filter(node => node.is_up === true).length;
        const offlineNodes = nodes.filter(node => node.is_up === false).length;

        updateNodeCount("totalNodesCount", data.count ?? nodes.length);
        updateNodeCount("onlineNodesCount", onlineNodes);
        updateNodeCount("offlineNodesCount", offlineNodes);

        tableBody.replaceChildren();

        if (nodes.length === 0) {
            const row = tableBody.insertRow();
            const cell = row.insertCell();

            cell.colSpan = 8;
            cell.textContent = "No network nodes found.";
            return;
        }

        nodes.forEach(node => {
            const row = tableBody.insertRow();

            createCell(row, node.name ?? `Node ${node.id}`);
            createCell(row, node.zone ?? "—");

            createStatusCell(
                row,
                node.is_active ? "Enabled" : "Disabled",
                node.is_active ? "status-enabled" : "status-disabled"
            );

            let connectivityLabel = "No telemetry";
            let connectivityClass = "status-unknown";

            if (node.is_up === true) {
                connectivityLabel = "Online";
                connectivityClass = "status-online";
            } else if (node.is_up === false) {
                connectivityLabel = "Offline";
                connectivityClass = "status-offline";
            }

            createStatusCell(row, connectivityLabel, connectivityClass);

            createCell(row, formatMetric(node.latency_ms, " ms"));
            createCell(row, formatMetric(node.throughput_mbps, " Mbps"));
            createCell(row, formatMetric(node.packet_loss_pct, "%"));
            createCell(row, formatDate(node.last_recorded_at));
        });

        const updatedElement = document.getElementById("nodesUpdated");

        if (updatedElement) {
    updatedElement.textContent =
        `✓ Data successfully refreshed at ${new Date().toLocaleTimeString()}`;
    }

    } catch (error) {
        console.error("Network nodes loading error:", error);
        showNodesError(
            "Unable to load network nodes. Please try again."
        );
    } finally {
        refreshButton.disabled = false;
        refreshButton.textContent = "↻ Refresh Data";
    }
}

refreshButton.addEventListener("click", loadNodes);

loadNodes();
