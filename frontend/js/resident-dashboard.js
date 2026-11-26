document.addEventListener("DOMContentLoaded", () => {
    const residentToken = sessionStorage.getItem(
        "jiraninet_resident_token"
    );

    const totalReportsElement = document.getElementById(
        "residentTotalReports"
    );

    const pendingReportsElement = document.getElementById(
        "residentPendingReports"
    );

    const assessedReportsElement = document.getElementById(
        "residentAssessedReports"
    );

    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    // Protect the resident dashboard.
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

    async function loadResidentDashboard() {
        try {
            const response = await fetch("/api/reports/mine", {
                method: "GET",
                headers: {
                    "Authorization": `Bearer ${residentToken}`,
                    "Accept": "application/json"
                }
            });

            if (response.status === 401 || response.status === 403) {
                sessionStorage.removeItem("jiraninet_resident_token");
                window.location.replace("resident-login.html");
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load your resident dashboard.");
            }

            const data = await response.json();

            const reports = Array.isArray(data)
                ? data
                : data.reports || data.items || data.value || [];

            const totalReports = reports.length;

            const assessedReports = reports.filter(report =>
                report.outcome &&
                report.outcome.toLowerCase() !== "pending"
            ).length;

            const pendingReports = totalReports - assessedReports;

            totalReportsElement.textContent = totalReports;
            pendingReportsElement.textContent = pendingReports;
            assessedReportsElement.textContent = assessedReports;

        } catch (error) {
            console.error("Resident dashboard error:", error);

            totalReportsElement.textContent = "—";
            pendingReportsElement.textContent = "—";
            assessedReportsElement.textContent = "—";
        }
    }

    loadResidentDashboard();
});
