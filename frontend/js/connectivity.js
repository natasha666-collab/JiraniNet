document.addEventListener("DOMContentLoaded", () => {
    const residentToken = sessionStorage.getItem(
        "jiraninet_resident_token"
    );

    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    // Protect the resident connectivity page.
    if (!residentToken) {
        window.location.replace("resident-login.html");
        return;
    }

    // Mobile sidebar navigation.
    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }
});
    const networkStatusElement = document.getElementById("networkStatus");
    const activeNodesElement = document.getElementById("activeNodes");
    const networkAlertsElement = document.getElementById("networkAlerts");
    const availabilityMessage = document.getElementById("availabilityMessage");

    async function loadConnectivity() {
        try {
            const response = await fetch("/api/reports/connectivity/summary", {
                headers: {
                    "Authorization": `Bearer ${sessionStorage.getItem("jiraninet_resident_token")}`,
                    "Accept": "application/json"
                }
            });

            if (response.status === 401 || response.status === 403) {
                sessionStorage.removeItem("jiraninet_resident_token");
                window.location.replace("resident-login.html");
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to retrieve connectivity information.");
            }

            const data = await response.json();

            const statusLabels = {
                available: "Available",
                degraded: "Degraded",
                unavailable: "Unavailable",
                unknown: "Unknown"
            };

            networkStatusElement.textContent =
                statusLabels[data.status] || "Unknown";

            activeNodesElement.textContent =
                `${data.active_nodes} / ${data.total_nodes}`;

            networkAlertsElement.textContent = data.down_nodes;

            availabilityMessage.textContent =
                data.status === "available"
                    ? "All monitored active network nodes are currently available."
                    : data.status === "degraded"
                        ? `${data.down_nodes} monitored network node(s) are currently unavailable.`
                        : data.status === "unavailable"
                            ? "No monitored active network nodes are currently available."
                            : "Network availability information is currently unknown.";

        } catch (error) {
            console.error("Connectivity loading error:", error);

            networkStatusElement.textContent = "Unavailable";
            activeNodesElement.textContent = "—";
            networkAlertsElement.textContent = "—";
            availabilityMessage.textContent =
                "Unable to load connectivity information. Please try again later.";
        }
    }

    loadConnectivity();