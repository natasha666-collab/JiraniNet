/**
 * JiraniNet — Administrator Settings
 */

const SETTINGS_KEY = "jiraninet_admin_settings";

const DEFAULT_SETTINGS = {
    autoRefresh: true,
    refreshInterval: "60",
    showAlerts: true,
    showReports: true
};

document.addEventListener("DOMContentLoaded", () => {
    loadSettings();
    checkAdminSession();
    loadAIConfiguration();

    document.getElementById("saveSettings")
        ?.addEventListener("click", saveSettings);

    document.getElementById("logoutButton")
        ?.addEventListener("click", logoutAdmin);
});

function getSavedSettings() {
    try {
        const saved = localStorage.getItem(SETTINGS_KEY);

        return saved
            ? { ...DEFAULT_SETTINGS, ...JSON.parse(saved) }
            : { ...DEFAULT_SETTINGS };
    } catch (error) {
        console.error("Could not read settings:", error);
        return { ...DEFAULT_SETTINGS };
    }
}

function loadSettings() {
    const settings = getSavedSettings();

    document.getElementById("autoRefresh").checked =
        settings.autoRefresh;

    document.getElementById("refreshInterval").value =
        settings.refreshInterval;

    document.getElementById("showAlerts").checked =
        settings.showAlerts;

    document.getElementById("showReports").checked =
        settings.showReports;
}

function saveSettings() {
    const settings = {
        autoRefresh: document.getElementById("autoRefresh").checked,
        refreshInterval: document.getElementById("refreshInterval").value,
        showAlerts: document.getElementById("showAlerts").checked,
        showReports: document.getElementById("showReports").checked
    };

    try {
        localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));

        document.getElementById("settingsMessage").textContent =
            "Preferences saved successfully.";

    } catch (error) {
        console.error("Could not save settings:", error);

        document.getElementById("settingsMessage").textContent =
            "Unable to save preferences in this browser.";
    }
}

function checkAdminSession() {
    const token = sessionStorage.getItem("jiraninet_admin_token");
    const status = document.getElementById("sessionStatus");
    const badge = document.getElementById("sessionBadge");

    if (token) {
        status.textContent = "Administrator token is present in this browser session.";
        badge.textContent = "Token present";
    } else {
        status.textContent = "No administrator session found. Please log in again.";
        badge.textContent = "No session";
        badge.style.background = "#fee2e2";
        badge.style.color = "#991b1b";
    }
}

async function loadAIConfiguration() {
    const providerElement = document.getElementById("aiProvider");
    const modelElement = document.getElementById("aiModel");

    try {
        const token = sessionStorage.getItem("jiraninet_admin_token");

        if (!token) {
            throw new Error("Administrator session not found.");
        }

        const response = await fetch("/api/insights/config", {
            headers: {
                "Authorization": `Bearer ${token}`
            }
        });

        if (!response.ok) {
            throw new Error(`Configuration request failed (${response.status}).`);
        }

        const config = await response.json();

        providerElement.textContent = config.provider || "Not configured";
        modelElement.textContent = config.model || "Not configured";

    } catch (error) {
        console.error("Could not load AI configuration:", error);

        providerElement.textContent = "Unavailable";
        modelElement.textContent = "Unavailable";
    }
}

function logoutAdmin() {
    sessionStorage.removeItem("jiraninet_admin_token");
    window.location.href = "login.html";
}
