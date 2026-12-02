document.addEventListener("DOMContentLoaded", () => {
    const token = sessionStorage.getItem("jiraninet_resident_token");
    // Mobile navigation: js/resident-nav.js

    // Report submission only. Report history is on my-reports.html (my-reports.js).
    const reportForm = document.getElementById("report-form");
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

    // Turn a failed response into a safe, resident-friendly message.
    // Only 4xx validation messages are shown; server errors stay generic.
    function submissionErrorMessage(status, result) {
        const generic = "Unable to submit your report. Please try again.";

        if (status < 400 || status >= 500 || !result) return generic;

        const detail = result.detail;

        if (typeof detail === "string" && detail.trim()) {
            return detail.trim().slice(0, 300);
        }

        // FastAPI validation errors: detail = [{ loc, msg, type }, ...]
        if (Array.isArray(detail)) {
            const messages = detail
                .map((item) => (item && typeof item.msg === "string" ? item.msg : ""))
                .map((msg) => msg.replace(/^Value error,\s*/i, "").trim())
                .filter(Boolean);

            if (messages.length) {
                return [...new Set(messages)].join(" ").slice(0, 300);
            }
        }

        return generic;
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
                const failure = new Error(submissionErrorMessage(response.status, result));
                // 408, 429 and 5xx are temporary: keep the report for retry.
                failure.temporary =
                    response.status === 408 || response.status === 429 || response.status >= 500;
                throw failure;
            }

            formFeedback.textContent =
                "Your connectivity report was submitted successfully. You can follow its assessment in My Reports.";
            formFeedback.style.color = "#16a34a";

            reportForm.reset();

        } catch (error) {
            if (!navigator.onLine || error instanceof TypeError || error.temporary) {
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

    reportForm.hidden = false;
});
