document.addEventListener("DOMContentLoaded", () => {
    const residentToken = sessionStorage.getItem(
        "jiraninet_resident_token"
    );

    if (!residentToken) {
        window.location.replace("resident-login.html");
        return;
    }

    const STORAGE_KEY = "jiraninet_resident_settings";

    const elements = {
        connectivity: document.getElementById("connectivityNotifications"),
        reports: document.getElementById("reportNotifications"),
        autoSync: document.getElementById("autoSyncReports"),
        save: document.getElementById("saveResidentSettings"),
        message: document.getElementById("settingsMessage"),
        error: document.getElementById("settingsError"),
        logout: document.getElementById("residentLogout")
    };

    const defaults = {
        connectivityNotifications: true,
        reportNotifications: true,
        autoSyncReports: true
    };

    function loadPreferences() {
        try {
            const saved = JSON.parse(
                localStorage.getItem(STORAGE_KEY) || "{}"
            );

            elements.connectivity.checked =
                saved.connectivityNotifications ?? defaults.connectivityNotifications;

            elements.reports.checked =
                saved.reportNotifications ?? defaults.reportNotifications;

            elements.autoSync.checked =
                saved.autoSyncReports ?? defaults.autoSyncReports;

        } catch (error) {
            console.error("Settings loading error:", error);

            elements.connectivity.checked = true;
            elements.reports.checked = true;
            elements.autoSync.checked = true;
        }
    }

    async function loadResidentAccount() {
        try {
            const response = await fetch("/api/reports/profile", {
                headers: {
                    "Authorization": `Bearer ${residentToken}`,
                    "Accept": "application/json"
                }
            });

            // 401: session invalid or expired (cleared everywhere). 403: permission error.
            if (window.JiraniSession.handleAuthError(response, "resident")) {
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load resident account.");
            }

            const profile = await response.json();
            const name = profile.display_name || "Resident";

            document.getElementById("settingsResidentName").textContent = name;
            document.getElementById("settingsProfileName").textContent = name;
            document.getElementById("settingsAvatar").textContent =
                name.charAt(0).toUpperCase();

            // No id until the resident's first report creates the record.
            document.getElementById("settingsResidentId").textContent =
                Number.isInteger(profile.id) ? `R-${profile.id}` : "Assigned with your first report";

            document.getElementById("settingsSessionStatus").textContent =
                "Active";

        } catch (error) {
            console.error("Resident settings profile error:", error);

            elements.error.textContent =
                "Unable to load account information. Please refresh the page.";

            elements.error.hidden = false;
        }
    }

    function savePreferences() {
        const preferences = {
            connectivityNotifications: elements.connectivity.checked,
            reportNotifications: elements.reports.checked,
            autoSyncReports: elements.autoSync.checked
        };

        try {
            localStorage.setItem(
                STORAGE_KEY,
                JSON.stringify(preferences)
            );

            elements.message.textContent = "Preferences saved successfully.";
        } catch (error) {
            console.error("Settings save error:", error);
            elements.message.textContent =
                "Unable to save preferences on this device.";
        }
    }

    function logoutResident() {
        // Clears both this tab's session and any remembered session.
        if (window.JiraniSession) {
            window.JiraniSession.clear("resident");
        } else {
            sessionStorage.removeItem("jiraninet_resident_token");
        }
        window.location.replace("resident-login.html");
    }

    elements.save.addEventListener("click", savePreferences);
    elements.logout.addEventListener("click", logoutResident);

    loadPreferences();
    loadResidentAccount();

    // Mobile navigation: js/resident-nav.js
});
