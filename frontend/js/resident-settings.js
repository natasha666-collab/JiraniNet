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

            if (response.status === 401 || response.status === 403) {
                sessionStorage.removeItem("jiraninet_resident_token");
                window.location.replace("resident-login.html");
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

            document.getElementById("settingsResidentId").textContent =
                `R-${profile.id}`;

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
        sessionStorage.removeItem("jiraninet_resident_token");
        window.location.replace("resident-login.html");
    }

    elements.save.addEventListener("click", savePreferences);
    elements.logout.addEventListener("click", logoutResident);

    loadPreferences();
    loadResidentAccount();

    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    if (menuToggle && sidebar) {
        menuToggle.addEventListener("click", () => {
            sidebar.classList.toggle("active");
        });
    }
});
