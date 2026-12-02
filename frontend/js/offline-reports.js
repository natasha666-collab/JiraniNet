// JiraniNet: Offline Reports page (display only).
// Synchronization itself lives in js/offline-sync.js and runs on every
// resident page; this page shows the results and offers Sync Now.
document.addEventListener("DOMContentLoaded", async () => {
    const pendingCount = document.getElementById("pendingCount");
    const syncedCount = document.getElementById("syncedCount");
    const failedCount = document.getElementById("failedCount");
    const connectionStatus = document.getElementById("connectionStatus");
    const syncFeedback = document.getElementById("syncFeedback");
    const reportsList = document.getElementById("offlineReportsList");
    const syncNowButton = document.getElementById("syncNowButton");
    // Mobile navigation: js/resident-nav.js

    const residentToken = sessionStorage.getItem("jiraninet_resident_token");

    if (!residentToken) {
        window.location.href = "resident-login.html";
        return;
    }

    const STATUS_TEXT = {
        pending: { label: "Pending", note: "Waiting for a connection or the next retry." },
        syncing: { label: "Syncing", note: "Being sent now." },
        synced: { label: "Synced", note: "Received by JiraniNet." },
        failed: { label: "Failed", note: "This report could not be accepted." },
        auth_required: { label: "Sign-in required", note: "Sign in again, then press Sync Now." }
    };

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

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = text;
        return node;
    }

    function renderReports(reports) {
        const count = (...statuses) => reports.filter((r) => statuses.includes(r.status)).length;

        pendingCount.textContent = count("pending", "syncing");
        syncedCount.textContent = count("synced");
        failedCount.textContent = count("failed", "auth_required");

        if (reports.length === 0) {
            reportsList.replaceChildren(el("p", "empty-state", "No offline reports have been saved."));
            return;
        }

        const cards = reports
            .slice()
            .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
            .map((report) => {
                const info = STATUS_TEXT[report.status] || STATUS_TEXT.pending;
                const card = el("article", "report-card");

                const header = el("div", "report-card-header");
                header.append(
                    el("strong", "", String(report.issue_type || "Connectivity issue").replaceAll("_", " ")),
                    el("span", `offline-status status-${report.status || "pending"}`, info.label)
                );

                const details = el("small", "",
                    `Zone: ${report.zone || "Not specified"} · Saved: ${formatDate(report.created_at)}` +
                    (report.synced_at ? ` · Synced: ${formatDate(report.synced_at)}` : "")
                );

                card.append(
                    header,
                    el("p", "", report.description || "No description provided."),
                    details,
                    el("p", "offline-status-note",
                        report.status === "synced" ? info.note : (report.last_error || info.note))
                );

                return card;
            });

        reportsList.replaceChildren(...cards);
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

    function describe(summary) {
        if (!summary) return "";
        if (summary.reason === "offline") return "You are offline. Reports stay saved and will send when you reconnect.";
        if (summary.reason === "busy") return "Synchronization is already in progress.";
        if (summary.reason === "no-token") return "Sign in again to send your saved reports.";
        if (summary.reason === "error") return "Could not synchronize reports. Please try again.";
        if (summary.auth) return "Your session has ended. Sign in again, then press Sync Now.";
        if (!summary.attempted) return "There are no reports waiting to synchronize.";
        return `Synchronization finished: ${summary.synced} synced, ${summary.pending} will retry, ${summary.failed} failed.`;
    }

    syncNowButton.addEventListener("click", async () => {
        if (!window.JiraniOfflineSync) return;

        syncNowButton.disabled = true;
        syncFeedback.textContent = "Checking saved reports...";

        try {
            const summary = await window.JiraniOfflineSync.syncPending({ trigger: "manual" });
            syncFeedback.textContent = describe(summary);
        } finally {
            syncNowButton.disabled = false;
            await refreshReports();
        }
    });

    // Results of automatic runs (page load, reconnect, retry timer).
    window.addEventListener("jiraninet:offline-sync", async (event) => {
        if (event.detail && event.detail.trigger !== "manual") {
            const text = describe(event.detail);
            if (event.detail.attempted || event.detail.auth) syncFeedback.textContent = text;
        }
        await refreshReports();
    });

    window.addEventListener("online", updateConnectionStatus);
    window.addEventListener("offline", updateConnectionStatus);

    updateConnectionStatus();
    await refreshReports();
});
