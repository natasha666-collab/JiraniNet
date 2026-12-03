document.addEventListener("DOMContentLoaded", () => {
    const residentToken = sessionStorage.getItem(
        "jiraninet_resident_token"
    );

    if (!residentToken) {
        window.location.replace("resident-login.html");
        return;
    }

    const API_BASE = "/api";

    async function fetchResidentData(endpoint) {
        const response = await fetch(`${API_BASE}${endpoint}`, {
            method: "GET",
            headers: {
                "Authorization": `Bearer ${residentToken}`,
                "Accept": "application/json"
            }
        });

        // 401: session invalid or expired (cleared everywhere). 403: permission error.
        if (window.JiraniSession.handleAuthError(response, "resident")) {
            throw new Error("Your session has expired.");
        }

        if (!response.ok) {
            throw new Error(`Unable to load ${endpoint}.`);
        }

        return response.json();
    }

    function showError(message) {
        const errorElement = document.getElementById("profileError");

        if (errorElement) {
            errorElement.textContent = message;
            errorElement.hidden = false;
        }
    }

    async function loadResidentProfile() {
        try {
            const [profile, reportsData] = await Promise.all([
                fetchResidentData("/reports/profile"),
                fetchResidentData("/reports/mine")
            ]);

            const reports = Array.isArray(reportsData)
                ? reportsData
                : reportsData.reports || [];

            const assessedReports = reports.filter(report =>
                report.outcome &&
                report.outcome.toLowerCase() !== "pending"
            ).length;

            const pendingReports = reports.length - assessedReports;

            const residentName = profile.display_name || "Resident";

            document.getElementById("profileName").textContent =
                residentName;

            document.getElementById("headerResidentName").textContent =
                residentName;

            document.getElementById("profileAvatar").textContent =
                residentName.charAt(0).toUpperCase();

            // No id until the resident's first report creates the record.
            document.getElementById("profileResidentId").textContent =
                Number.isInteger(profile.id) ? `R-${profile.id}` : "Assigned with your first report";

            document.getElementById("profileAccountStatus").textContent =
                profile.is_demo ? "Demo Account" : "Active Account";

            document.getElementById("profileSessionStatus").textContent =
                "Active";

            document.getElementById("profileTotalReports").textContent =
                reports.length;

            document.getElementById("profilePendingReports").textContent =
                pendingReports;

            document.getElementById("profileAssessedReports").textContent =
                assessedReports;

            const latestReport = reports[0];

            document.getElementById("profileZone").textContent =
                latestReport?.zone || "No reports submitted yet";

        } catch (error) {
            console.error("Resident profile error:", error);

            if (error.message !== "Your session has expired.") {
                showError(
                    "Unable to load your profile. Please refresh the page."
                );
            }
        }
    }

    loadResidentProfile();
});
