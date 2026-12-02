/* =====================================================================
   JiraniNet: shared refresh status for administrator pages

   One place for the refresh status text and time format, so every admin
   section shows the same wording:
       Data loaded at 10:04:12 · Auto Refresh disabled at 09:58:40

   Load before the page's own script:
       <script src="js/admin-refresh-status.js"></script>

   Page scripts call:
       JiraniAdminStatus.attach("statusElementId");   // once
       JiraniAdminStatus.record("initial" | "manual" | "auto");

   The "disabled at" time is written only by Settings when Auto Refresh is
   switched off (see stampAutoRefresh). Page loads never create it.
   ===================================================================== */
(() => {
    "use strict";

    const SETTINGS_KEY = "jiraninet_admin_settings";
    const LAST_AUTO_KEY = "jiraninet_admin_last_auto_refresh";

    // Browser locale and local timezone, used for every admin timestamp
    const timeFormat = new Intl.DateTimeFormat(undefined, {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit"
    });
    const dateTimeFormat = new Intl.DateTimeFormat(undefined, {
        day: "numeric",
        month: "short",
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit"
    });

    let statusElement = null;
    let dataText = "";

    function toDate(value) {
        if (value === null || value === undefined || value === "") return null;
        const date = value instanceof Date ? value : new Date(value);
        return Number.isNaN(date.getTime()) ? null : date;
    }

    // Time only for today, date and time for older stamps
    function formatTime(value) {
        const date = toDate(value);
        if (!date) return null;

        return date.toDateString() === new Date().toDateString()
            ? timeFormat.format(date)
            : dateTimeFormat.format(date);
    }

    // Same rules as dashboard.js: no saved settings = defaults (on);
    // unreadable settings = off, so they never start refreshing.
    function readAutoRefreshState() {
        let raw = null;

        try {
            raw = localStorage.getItem(SETTINGS_KEY);
        } catch (error) {
            return { enabled: true, disabledAt: null };
        }

        if (raw === null) return { enabled: true, disabledAt: null };

        try {
            const saved = JSON.parse(raw);

            if (!saved || typeof saved !== "object" || Array.isArray(saved)) {
                return { enabled: false, disabledAt: null };
            }

            const enabled = saved.autoRefresh === undefined
                ? true
                : saved.autoRefresh === true;

            return {
                enabled,
                disabledAt: enabled ? null : toDate(saved.autoRefreshDisabledAt)
            };
        } catch (error) {
            return { enabled: false, disabledAt: null };
        }
    }

    function autoRefreshText() {
        const state = readAutoRefreshState();

        if (!state.enabled) {
            const time = formatTime(state.disabledAt);
            return time ? `Auto Refresh disabled at ${time}` : "Auto Refresh disabled";
        }

        let lastAuto = null;

        try {
            lastAuto = formatTime(localStorage.getItem(LAST_AUTO_KEY));
        } catch (error) { /* storage blocked */ }

        return lastAuto
            ? `Auto Refresh on · last automatic refresh at ${lastAuto}`
            : "Auto Refresh on";
    }

    function render() {
        if (!statusElement) return;

        const autoText = autoRefreshText();
        statusElement.textContent = dataText ? `${dataText} · ${autoText}` : autoText;
    }

    function attach(elementId) {
        statusElement = document.getElementById(elementId);
        render();
    }

    // kind: "initial" (page opened), "manual" (Refresh button), "auto" (timer)
    function record(kind) {
        const now = new Date();
        const time = formatTime(now);

        if (kind === "auto") {
            dataText = `Data refreshed automatically at ${time}`;

            try {
                localStorage.setItem(LAST_AUTO_KEY, now.toISOString());
            } catch (error) { /* storage blocked */ }
        } else if (kind === "manual") {
            dataText = `Data refreshed at ${time}`;
        } else {
            dataText = `Data loaded at ${time}`;
        }

        render();
    }

    // Used by Settings when saving. Adds or keeps autoRefreshDisabledAt:
    // - switching off records the current time
    // - saving again while already off keeps the original time
    // - switching on removes it and clears the last automatic refresh time
    function stampAutoRefresh(previous, next) {
        const result = { ...next };

        if (result.autoRefresh === true) {
            delete result.autoRefreshDisabledAt;

            if (previous && previous.autoRefresh === false) {
                try {
                    localStorage.removeItem(LAST_AUTO_KEY);
                } catch (error) { /* storage blocked */ }
            }

            return result;
        }

        const kept = previous && previous.autoRefresh === false
            ? toDate(previous.autoRefreshDisabledAt)
            : null;

        result.autoRefreshDisabledAt = (kept || new Date()).toISOString();
        return result;
    }

    // Keep the Auto Refresh part current when settings change elsewhere
    window.addEventListener("storage", (event) => {
        if (
            event.key === SETTINGS_KEY ||
            event.key === LAST_AUTO_KEY ||
            event.key === null
        ) {
            render();
        }
    });

    window.addEventListener("pageshow", render);

    document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "visible") render();
    });

    window.JiraniAdminStatus = Object.freeze({
        attach,
        record,
        render,
        formatTime,
        stampAutoRefresh
    });
})();
