document.addEventListener("DOMContentLoaded", async () => {
    const pendingCount = document.getElementById("pendingCount");
    const syncedCount = document.getElementById("syncedCount");
    const failedCount = document.getElementById("failedCount");
    const connectionStatus = document.getElementById("connectionStatus");
    const syncFeedback = document.getElementById("syncFeedback");
    const reportsList = document.getElementById("offlineReportsList");
    const syncNowButton = document.getElementById("syncNowButton");
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    const residentToken = sessionStorage.getItem("jiraninet_resident_token");

    if (!residentToken) {
        window.location.href = "resident-login.html";
        return;
    }

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    function updateConnectionStatus() {
        connectionStatus.textContent = navigator.onLine
            ? "You are currently online."
            : "You are offline. Reports will remain saved on this device.";
    }

    function formatDate(value) {
        const date = new Date(value);

        return Number.isNaN(date.getTime())
            ? "Unknown date"
            : date.toLocaleString();
    }

    function renderReports(reports) {
        const pending = reports.filter(report => report.status === "pending");
        const synced = reports.filter(report => report.status === "synced");
        const failed = reports.filter(report => report.status === "failed");

        pendingCount.textContent = pending.length;
        syncedCount.textContent = synced.length;
        failedCount.textContent = failed.length;

        if (reports.length === 0) {
            reportsList.innerHTML = `
                <p class="empty-state">
                    No offline reports have been saved.
                </p>
            `;
            return;
        }

        reportsList.innerHTML = reports
            .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
            .map(report => `
                <article class="report-card">
                    <div class="report-card-header">
                        <strong>${escapeHTML(report.issue_type || "Connectivity issue")}</strong>
                        <span>${escapeHTML(report.status || "pending")}</span>
                    </div>
                    <p>${escapeHTML(report.description || "No description provided.")}</p>
                    <small>
                        Zone: ${escapeHTML(report.zone || "Not specified")}
                        · Saved: ${escapeHTML(formatDate(report.created_at))}
                    </small>
                </article>
            `)
            .join("");
    }

    function escapeHTML(value) {
        return String(value).replace(/[&<>"']/g, character => ({
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        })[character]);
    }

    async function refreshReports() {
        try {
            const reports = await window.JiraniNetOfflineDB.getAllReports();
            renderReports(reports);
        } catch (error) {
            console.error("Could not load offline reports:", error);
            syncFeedback.textContent = "Unable to load reports saved on this device.";
        }
    }

    async function syncPendingReports() {
        if (!navigator.onLine) {
            syncFeedback.textContent = "You are offline. Reconnect before synchronizing.";
            return;
        }

        const token = sessionStorage.getItem("jiraninet_resident_token");

        if (!token) {
            window.location.href = "resident-login.html";
            return;
        }

        syncNowButton.disabled = true;
        syncFeedback.textContent = "Checking saved reports...";

        try {
            const reports = await window.JiraniNetOfflineDB.getAllReports();
            const pending = reports.filter(report =>
                report.status === "pending" || report.status === "failed"
            );

            if (pending.length === 0) {
                syncFeedback.textContent = "There are no reports waiting to synchronize.";
                return;
            }

            let synced = 0;
            let failed = 0;

            for (const report of pending) {
                try {
                    const response = await fetch("/api/reports", {
                        method: "POST",
                        headers: {
                            "Content-Type": "application/json",
                            "Authorization": `Bearer ${token}`
                        },
                        body: JSON.stringify({
                            idempotency_key: report.idempotency_key,
                            zone: report.zone,
                            issue_type: report.issue_type,
                            description: report.description,
                            occurred_at: report.occurred_at
                        })
                    });

                    if (response.status === 401 || response.status === 403) {
                        sessionStorage.removeItem("jiraninet_resident_token");
                        window.location.href = "resident-login.html";
                        return;
                    }

                    if (!response.ok) {
                        throw new Error(`Server returned ${response.status}`);
                    }

                    await window.JiraniNetOfflineDB.updateReport(
                        report.idempotency_key,
                        {
                            status: "synced",
                            synced_at: new Date().toISOString()
                        }
                    );

                    synced++;
                } catch (error) {
                    console.error("Report synchronization failed:", error);

                    await window.JiraniNetOfflineDB.updateReport(
                        report.idempotency_key,
                        { status: "failed" }
                    );

                    failed++;
                }
            }

            syncFeedback.textContent =
                `Synchronization complete. ${synced} synced, ${failed} failed.`;

            await refreshReports();
        } catch (error) {
            console.error("Synchronization error:", error);
            syncFeedback.textContent = "Could not synchronize reports. Please try again.";
        } finally {
            syncNowButton.disabled = false;
        }
    }

    syncNowButton.addEventListener("click", syncPendingReports);

    window.addEventListener("online", () => {
        updateConnectionStatus();
        syncPendingReports();
    });

    window.addEventListener("offline", updateConnectionStatus);

    updateConnectionStatus();
    await refreshReports();
});
