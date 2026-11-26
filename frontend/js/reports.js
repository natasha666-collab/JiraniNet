document.addEventListener("DOMContentLoaded", () => {
    const token = sessionStorage.getItem("jiraninet_resident_token");
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    const reportForm = document.getElementById("report-form");
    const reportHistory = document.getElementById("report-history");
    const reportsList = document.getElementById("reports-list");
    const formFeedback = document.getElementById("form-feedback");
    const submitButton = document.getElementById("submit-report");

    const zoneInput = document.getElementById("zone");
    const issueInput = document.getElementById("issue-type");
    const descriptionInput = document.getElementById("description");
    const occurredAtInput = document.getElementById("occurred-at");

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

                const status = document.createElement("p");
                status.textContent =
                    `Assessment: ${report.outcome || "Awaiting assessment"}`;

                card.append(heading, issue, description, date, status);
                reportsList.appendChild(card);
            });

        } catch (error) {
            console.error("Report history error:", error);
            reportsList.textContent = error.message;
        }
    }

    // Submit one connectivity report.
    reportForm.addEventListener("submit", async (event) => {
        event.preventDefault();

        const occurredAt = new Date(occurredAtInput.value);

        if (
            !occurredAtInput.value ||
            Number.isNaN(occurredAt.getTime())
        ) {
            formFeedback.textContent =
                "Please enter a valid date and time.";
            formFeedback.style.color = "#dc2626";
            return;
        }

        const payload = {
            zone: zoneInput.value,
            issue_type: issueInput.value,
            description: descriptionInput.value.trim(),
            occurred_at: occurredAt.toISOString(),
            idempotency_key: crypto.randomUUID()
        };

        submitButton.disabled = true;
        submitButton.textContent = "Submitting...";
                if (!navigator.onLine) {
                    try {
                        await window.JiraniNetOfflineDB.saveReport({
                        ...payload,
                        status: "pending",
                        created_at: new Date().toISOString()
                        });

                        formFeedback.textContent =
                            "You are offline. Your report has been saved on this device and will be synchronized when you reconnect.";
                        formFeedback.style.color = "#16a34a";

                        reportForm.reset();

                    } catch (error) {
                        console.error("Could not save offline report:", error);

                        formFeedback.textContent =
                            "Your report could not be saved locally. Please try again.";
                        formFeedback.style.color = "#dc2626";

                    } finally {
                        submitButton.disabled = false;
                        submitButton.textContent = "Submit Report";
                    }

                    return;
                }
        formFeedback.textContent = "";

        try {
            const response = await fetch("/api/reports", {
                method: "POST",
                headers: {
                    "Authorization": `Bearer ${token}`,
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                body: JSON.stringify(payload)
            });

            if (await handleUnauthorized(response)) return;

            const result = await response.json().catch(() => ({}));

            if (!response.ok) {
                const message = typeof result.detail === "string"
                    ? result.detail
                    : "Unable to submit your report. Please try again.";

                throw new Error(message);
            }

            formFeedback.textContent =
                "Your connectivity report was submitted successfully.";
            formFeedback.style.color = "#16a34a";

            reportForm.reset();

            await loadMyReports();

        } catch (error) {
            if (!navigator.onLine || error instanceof TypeError) {
                try {
                    await window.JiraniNetOfflineDB.saveReport({
                    ...payload,
                    status: "pending",
                    created_at: new Date().toISOString()
                    });

                    formFeedback.textContent =
                        "Connection lost. Your report has been saved on this device for synchronization.";
                    formFeedback.style.color = "#16a34a";

                    reportForm.reset();
                } catch (storageError) {
                    console.error("Could not save report locally:", storageError);
                    formFeedback.textContent =
                        "Connection lost and the report could not be saved locally.";
                    formFeedback.style.color = "#dc2626";
                }
            } else {
                formFeedback.textContent = error.message;
                formFeedback.style.color = "#dc2626";
            }

        } finally {
            submitButton.disabled = false;
            submitButton.textContent = "Submit Report";
        }
    });

    // Load the resident's report history when the page opens.
    reportForm.hidden = false;
    reportHistory.hidden = false;

    loadMyReports();
});
