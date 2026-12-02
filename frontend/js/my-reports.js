// JiraniNet: My Reports (resident report history only).
// Report submission lives in reports.js on reports.html.
document.addEventListener("DOMContentLoaded", () => {
    const token = sessionStorage.getItem("jiraninet_resident_token");
    const reportsList = document.getElementById("reports-list");
    // Mobile navigation: js/resident-nav.js

    // Require an existing resident session.
    if (!token) {
        window.location.replace("resident-login.html");
        return;
    }

    async function handleUnauthorized(response) {
        if (response.status === 401 || response.status === 403) {
            sessionStorage.removeItem("jiraninet_resident_token");
            window.location.replace("resident-login.html");
            return true;
        }

        return false;
    }

    // Load reports belonging to the signed-in resident.
    async function loadMyReports() {
        reportsList.textContent = "Loading your reports...";

        try {
            const response = await fetch("/api/reports/mine", {
                headers: {
                    "Authorization": `Bearer ${token}`,
                    "Accept": "application/json"
                }
            });

            if (await handleUnauthorized(response)) return;

            if (!response.ok) {
                throw new Error("Unable to load your reports.");
            }

            const data = await response.json();

            const reports = Array.isArray(data)
                ? data
                : data.reports || data.items || data.value || [];

            reportsList.replaceChildren();

            if (reports.length === 0) {
                const emptyMessage = document.createElement("p");
                emptyMessage.className = "empty-state";
                emptyMessage.textContent =
                    "You have not submitted any reports yet.";

                reportsList.appendChild(emptyMessage);
                return;
            }

            reports.forEach((report) => {
                const card = document.createElement("article");
                card.className = "report-card";

                const heading = document.createElement("h3");
                heading.textContent =
                    `Report #${report.id ?? report.report_id} — ${report.zone}`;

                const issue = document.createElement("p");
                issue.textContent =
                    `Issue: ${(report.issue_type || "").replaceAll("_", " ")}`;

                const description = document.createElement("p");
                description.textContent =
                    report.description || "No description provided.";

                const date = document.createElement("p");
                date.textContent = `Experienced: ${
                    report.occurred_at
                        ? new Date(report.occurred_at).toLocaleString()
                        : "Not available"
                }`;

                const submitted = document.createElement("p");
                submitted.textContent = `Submitted: ${
                    report.submitted_at
                        ? new Date(report.submitted_at).toLocaleString()
                        : "Not available"
                }`;

                // Plain-language timestamp confidence (no scores or thresholds)
                const timing = document.createElement("p");
                timing.textContent = `Time accuracy: ${
                    {
                        high: "High (reported soon after it happened)",
                        medium: "Medium (reported within an hour)",
                        low: "Low (reported more than an hour later)"
                    }[report.timestamp_confidence] || "Not available"
                }`;

                const status = document.createElement("p");
                status.textContent =
                    `Assessment: ${report.outcome || "Awaiting assessment"}`;

                card.append(heading, issue, description, date, submitted, timing, status);
                reportsList.appendChild(card);
            });

        } catch (error) {
            console.error("Report history error:", error);
            reportsList.textContent = error.message;
        }
    }

    loadMyReports();
});
