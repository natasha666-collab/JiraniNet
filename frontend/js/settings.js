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

    // Shared refresh status line (js/admin-refresh-status.js)
    window.JiraniAdminStatus?.attach("settingsRefreshStatus");
    checkAdminSession();
    loadAIConfiguration();

    document.getElementById("saveSettings")
        ?.addEventListener("click", saveSettings);

    document.getElementById("logoutButton")
        ?.addEventListener("click", logoutAdmin);
    const menuToggle = document.getElementById("menuToggle");
    const sidebar = document.getElementById("sidebar");

    // Mobile sidebar navigation: shared js/resident-nav.js
    });

// Keep saved preferences valid so the dashboard and this page agree.
// A missing autoRefresh uses the default; any non-boolean value means off.
function normalizeSettings(saved) {
    const source =
        saved && typeof saved === "object" && !Array.isArray(saved)
            ? saved
            : {};
    const merged = { ...DEFAULT_SETTINGS, ...source };

    ["autoRefresh", "showAlerts", "showReports"].forEach((key) => {
        if (source[key] !== undefined) {
            merged[key] = source[key] === true;
        }
    });

    if (!["30", "60", "300"].includes(String(merged.refreshInterval))) {
        merged.refreshInterval = DEFAULT_SETTINGS.refreshInterval;
    }

    merged.refreshInterval = String(merged.refreshInterval);

    // Disabled time is only meaningful while Auto Refresh is off and valid
    if (
        merged.autoRefresh === true ||
        typeof merged.autoRefreshDisabledAt !== "string" ||
        Number.isNaN(new Date(merged.autoRefreshDisabledAt).getTime())
    ) {
        delete merged.autoRefreshDisabledAt;
    }

    return merged;
}

function getSavedSettings() {
    try {
        const saved = localStorage.getItem(SETTINGS_KEY);

        return saved
            ? normalizeSettings(JSON.parse(saved))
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
    const previous = getSavedSettings();

    let settings = {
        autoRefresh: document.getElementById("autoRefresh").checked,
        refreshInterval: document.getElementById("refreshInterval").value,
        showAlerts: document.getElementById("showAlerts").checked,
        showReports: document.getElementById("showReports").checked
    };

    // Record when Auto Refresh was switched off; keep that time on later saves
    if (window.JiraniAdminStatus) {
        settings = window.JiraniAdminStatus.stampAutoRefresh(previous, settings);
    }

    try {
        localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));

        document.getElementById("settingsMessage").textContent =
            "Preferences saved successfully.";

        window.JiraniAdminStatus?.render();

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
        const remembered = window.JiraniSession && window.JiraniSession.isRemembered("admin");
        status.textContent = remembered
            ? "Signed in. This device remembers your session until it expires or you sign out."
            : "Signed in for this browser tab.";
        badge.textContent = remembered ? "Remembered" : "Signed in";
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

        // 401: session invalid or expired (cleared everywhere). 403: permission error.
        if (window.JiraniSession.handleAuthError(response, "admin")) {
            return;
        }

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
    // Clears both this tab's session and any remembered session.
    if (window.JiraniSession) {
        window.JiraniSession.clear("admin");
    } else {
        sessionStorage.removeItem("jiraninet_admin_token");
    }
    window.location.href = "login.html";
}
