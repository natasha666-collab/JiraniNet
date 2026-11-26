document.addEventListener("DOMContentLoaded", () => {
    const totalReports = document.getElementById("totalReports");
    const pendingReports = document.getElementById("pendingReports");
    const corroboratedReports = document.getElementById("corroboratedReports");
    const reportsList = document.getElementById("communityReportsList");
    const reportsFeedback = document.getElementById("reportsFeedback");
    const refreshButton = document.getElementById("refreshReports");
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    const token = sessionStorage.getItem("jiraninet_admin_token");

    if (!token) {
        window.location.href = "login.html";
        return;
    }

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    function escapeHTML(value) {
        return String(value ?? "").replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    function formatDate(value) {
        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "Unknown date"
            : date.toLocaleString();
    }

    function renderReports(reports) {
        totalReports.textContent = reports.length;

        // Correlation outcomes are loaded separately from the detail endpoint.
        pendingReports.textContent = "—";
        corroboratedReports.textContent = "—";

        if (reports.length === 0) {
            reportsList.innerHTML = `
                <p class="empty-state">
                    No community reports have been submitted yet.
                </p>
            `;
            return;
        }

        reportsList.innerHTML = reports.map(report => `
            <article class="dashboard-panel report-card">
                <div class="panel-heading">
                    <div>
                        <h3>Report #${report.id}</h3>
                        <p>
                            Zone ${escapeHTML(report.zone)}
                            · ${escapeHTML(report.issue_type)}
                        </p>
                    </div>
                    <span class="report-status">Submitted</span>
                </div>

                <p>${escapeHTML(report.description || "No description provided.")}</p>

                <div class="report-meta">
                    <p>
                        <strong>Incident:</strong>
                        ${escapeHTML(formatDate(report.occurred_at))}
                    </p>
                    <p>
                        <strong>Received:</strong>
                        ${escapeHTML(formatDate(report.submitted_at))}
                    </p>
                </div>

                <div class="correlation-details" id="correlation-${report.id}">
                    <p>Loading correlation assessment...</p>
                </div>
            </article>
        `).join("");

        reports.forEach(report => {
            loadCorrelation(report.id);
        });
    }

    async function loadCorrelation(reportId) {
        const container = document.getElementById(`correlation-${reportId}`);

        if (!container) return;

        try {
            const response = await fetch(`/api/reports/${reportId}`, {
                headers: {
                    "Authorization": `Bearer ${token}`,
                    "Accept": "application/json"
                }
            });

            if (response.status === 401 || response.status === 403) {
                sessionStorage.removeItem("jiraninet_admin_token");
                window.location.href = "login.html";
                return;
            }

            if (!response.ok) {
                throw new Error("Could not load correlation assessment.");
            }

            const detail = await response.json();

            const outcome = detail.outcome || "Pending assessment";
            const rationale = detail.rationale || "No correlation assessment is available yet.";

            container.innerHTML = `
                <p><strong>Correlation:</strong> ${escapeHTML(outcome)}</p>
                <p>${escapeHTML(rationale)}</p>
            `;
        } catch (error) {
            console.error(`Report ${reportId} correlation error:`, error);

            container.innerHTML = `
                <p>Correlation assessment unavailable.</p>
            `;
        }
    }

    async function loadReports() {
        refreshButton.disabled = true;
        reportsFeedback.textContent = "Loading community reports...";

        try {
            const response = await fetch("/api/reports", {
                headers: {
                    "Authorization": `Bearer ${token}`,
                    "Accept": "application/json"
                }
            });

            if (response.status === 401 || response.status === 403) {
                sessionStorage.removeItem("jiraninet_admin_token");
                window.location.href = "login.html";
                return;
            }

            if (!response.ok) {
                throw new Error(`Server returned ${response.status}`);
            }

            const reports = await response.json();

            renderReports(reports);
            reportsFeedback.textContent =
                `${reports.length} community report(s) loaded successfully.`;

        } catch (error) {
            console.error("Community reports error:", error);

            reportsFeedback.textContent =
                "Unable to load community reports. Please try again.";
        } finally {
            refreshButton.disabled = false;
        }
    }

    refreshButton.addEventListener("click", loadReports);

    loadReports();
});
