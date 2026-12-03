// JiraniNet: browser session storage.
//
// Load this script FIRST on every page. It holds the signed session token
// issued by POST /api/auth/session (never the master access token).
//
//  * Without "Remember me" the session token lives in sessionStorage only and
//    ends when the tab closes.
//  * With "Remember me" a copy, with its expiry, is also kept in localStorage.
//    On each page load it is copied back into sessionStorage, so the existing
//    page scripts (which read sessionStorage) keep working unchanged.
//  * Expired remembered sessions are discarded automatically. Signing out,
//    or any 401 from the API (handleAuthError), clears both copies. A 403 is
//    a permission error for a valid session and clears nothing.
(function (global) {
    "use strict";

    const SESSION_KEYS = {
        admin: "jiraninet_admin_token",
        resident: "jiraninet_resident_token"
    };

    const REMEMBER_KEYS = {
        admin: "jiraninet_admin_session",
        resident: "jiraninet_resident_session"
    };

    const LOGIN_PAGES = {
        admin: "login.html",
        resident: "resident-login.html"
    };

    function store(name) {
        try {
            return global[name] || null;
        } catch (error) {
            return null;   // storage disabled (privacy mode)
        }
    }

    function checkRole(role) {
        if (!Object.prototype.hasOwnProperty.call(SESSION_KEYS, role)) {
            throw new Error(`Unknown role: ${role}`);
        }
    }

    function nowMs() {
        return Date.now();
    }

    function readRemembered(role) {
        const local = store("localStorage");
        if (!local) return null;

        let entry = null;
        try {
            entry = JSON.parse(local.getItem(REMEMBER_KEYS[role]) || "null");
        } catch (error) {
            entry = null;
        }

        const expires = entry && Date.parse(entry.expires_at);
        if (!entry || typeof entry.token !== "string" || !entry.token ||
            Number.isNaN(expires) || expires <= nowMs()) {
            try { local.removeItem(REMEMBER_KEYS[role]); } catch (error) { /* ignore */ }
            return null;
        }

        return entry;
    }

    function get(role) {
        checkRole(role);
        const session = store("sessionStorage");
        const current = session && session.getItem(SESSION_KEYS[role]);
        if (current) return current;

        const remembered = readRemembered(role);
        if (!remembered) return null;

        if (session) {
            try { session.setItem(SESSION_KEYS[role], remembered.token); } catch (error) { /* ignore */ }
        }
        return remembered.token;
    }

    function set(role, token, options) {
        checkRole(role);
        const remember = Boolean(options && options.remember);
        const expiresAt = options && options.expiresAt;
        const session = store("sessionStorage");
        const local = store("localStorage");

        if (session) session.setItem(SESSION_KEYS[role], token);

        if (!local) return;
        if (remember && expiresAt) {
            local.setItem(REMEMBER_KEYS[role], JSON.stringify({ token, expires_at: expiresAt }));
        } else {
            local.removeItem(REMEMBER_KEYS[role]);
        }
    }

    function clear(role) {
        checkRole(role);
        const session = store("sessionStorage");
        const local = store("localStorage");
        try { if (session) session.removeItem(SESSION_KEYS[role]); } catch (error) { /* ignore */ }
        try { if (local) local.removeItem(REMEMBER_KEYS[role]); } catch (error) { /* ignore */ }
    }

    function isRemembered(role) {
        checkRole(role);
        return readRemembered(role) !== null;
    }

    // One rule for every API response, used by all pages:
    //  * 401: the session is invalid or expired. Clear BOTH copies (so it can
    //    never be restored from localStorage again) and go to sign-in.
    //    Returns true; the caller should stop.
    //  * 403: the session is valid but not allowed to do this. Nothing is
    //    cleared; returns false so the caller shows its normal error.
    //  * Anything else: returns false.
    function handleAuthError(response, role, options) {
        checkRole(role);
        if (!response || response.status !== 401) return false;

        clear(role);

        const redirect = !(options && options.redirect === false);
        if (redirect && global.location && typeof global.location.replace === "function") {
            global.location.replace(LOGIN_PAGES[role]);
        }
        return true;
    }

    // Restore remembered sessions before any page script reads sessionStorage.
    function hydrate() {
        Object.keys(SESSION_KEYS).forEach((role) => {
            try { get(role); } catch (error) { /* ignore */ }
        });
    }

    hydrate();

    global.JiraniSession = {
        get, set, clear, isRemembered, hydrate, handleAuthError,
        SESSION_KEYS, REMEMBER_KEYS, LOGIN_PAGES
    };
})(typeof window !== "undefined" ? window : globalThis);
