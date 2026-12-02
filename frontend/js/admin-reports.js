document.addEventListener("DOMContentLoaded", () => {
    const totalReports = document.getElementById("totalReports");
    const pendingReports = document.getElementById("pendingReports");
    const corroboratedReports = document.getElementById("corroboratedReports");
    const reportsList = document.getElementById("communityReportsList");
    const reportsFeedback = document.getElementById("reportsFeedback");
    const refreshButton = document.getElementById("refreshReports");
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    const REFRESH_LABEL = "↻ Refresh Reports";
    let loading = false;

    const token = sessionStorage.getItem("jiraninet_admin_token");

    if (!token) {
        window.location.href = "login.html";
        return;
    }

    // Mobile sidebar navigation: shared js/resident-nav.js

    // Report cards and correlation details: js/admin-reports-shared.js
    const Reports = window.JiraniReports;

    // isInitialLoad: true only for the load when the page opens
    async function loadReports(isInitialLoad = false) {
        if (loading || !Reports) return;   // one request at a time

        loading = true;
        refreshButton.disabled = true;
        refreshButton.textContent = isInitialLoad === true ? "Loading…" : "Refreshing…";
        reportsFeedback.textContent = "Loading community reports...";

        try {
            const reports = await Reports.fetchReports();
            if (reports === null) return;   // redirected to login

            const summary = await Reports.fetchReportSummary();
            if (summary === null) return;

            totalReports.textContent = reports.length;
            pendingReports.textContent = summary.unassessed_reports ?? "—";
            corroboratedReports.textContent = summary.corroborated_reports ?? "—";

            Reports.renderReports(reportsList, reports);

            reportsFeedback.textContent =
                `${reports.length} community report(s) loaded successfully.`;

            window.JiraniAdminStatus?.record(isInitialLoad === true ? "initial" : "manual");

        } catch (error) {
            console.error("Community reports error:", error);

            reportsFeedback.textContent =
                "Unable to load community reports. Please try again.";
        } finally {
            loading = false;
            refreshButton.disabled = false;
            refreshButton.textContent = REFRESH_LABEL;
        }
    }

    refreshButton.addEventListener("click", () => loadReports(false));

    // Shared refresh status line (js/admin-refresh-status.js)
    window.JiraniAdminStatus?.attach("reportsRefreshStatus");

    loadReports(true);
});
