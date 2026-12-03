// Tests for frontend/js/session.js using Node's built-in test runner.
// Run: node --test tests/frontend/session.test.mjs
// The script runs in a sandbox with in-memory sessionStorage/localStorage.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../frontend/js/session.js", import.meta.url), "utf8");

class MemoryStorage {
    constructor(initial = {}) { this.map = new Map(Object.entries(initial)); }
    getItem(k) { return this.map.has(k) ? this.map.get(k) : null; }
    setItem(k, v) { this.map.set(k, String(v)); }
    removeItem(k) { this.map.delete(k); }
}

const FUTURE = () => new Date(Date.now() + 3600_000).toISOString();
const PAST = () => new Date(Date.now() - 1000).toISOString();

// Each call simulates one page load (a fresh script run) over the given storages.
function load({ session = new MemoryStorage(), local = new MemoryStorage(), noStorage = false } = {}) {
    const redirects = [];
    const context = {
        Date, JSON, Number, Object, String, Error, console,
        location: { replace: (url) => redirects.push(url) }
    };
    if (!noStorage) {
        context.sessionStorage = session;
        context.localStorage = local;
    }
    context.window = context;
    vm.createContext(context);
    vm.runInContext(SOURCE, context);
    return { api: context.JiraniSession, session, local, redirects };
}

test("without Remember me the token lives only in sessionStorage", () => {
    const { api, session, local } = load();
    api.set("admin", "jns1.a.b", { remember: false, expiresAt: FUTURE() });

    assert.equal(session.getItem("jiraninet_admin_token"), "jns1.a.b");
    assert.equal(local.getItem("jiraninet_admin_session"), null);
    assert.equal(api.get("admin"), "jns1.a.b");
    assert.equal(api.isRemembered("admin"), false);
});

test("a new tab or browser restart forgets a non-remembered session", () => {
    const first = load();
    first.api.set("resident", "jns1.r.s", { remember: false, expiresAt: FUTURE() });

    // New tab: empty sessionStorage, same localStorage.
    const next = load({ local: first.local });
    assert.equal(next.api.get("resident"), null);
});

test("Remember me survives a new tab and is restored into sessionStorage on load", () => {
    const first = load();
    first.api.set("admin", "jns1.remembered.sig", { remember: true, expiresAt: FUTURE() });
    assert.equal(first.api.isRemembered("admin"), true);

    const freshSession = new MemoryStorage();
    const next = load({ session: freshSession, local: first.local });

    // Hydrated before any page script runs, so existing pages that read
    // sessionStorage directly see the token.
    assert.equal(freshSession.getItem("jiraninet_admin_token"), "jns1.remembered.sig");
    assert.equal(next.api.get("admin"), "jns1.remembered.sig");
});

test("expired remembered sessions are discarded", () => {
    const local = new MemoryStorage({
        jiraninet_resident_session: JSON.stringify({ token: "jns1.old.sig", expires_at: PAST() })
    });
    const session = new MemoryStorage();
    const { api } = load({ session, local });

    assert.equal(api.get("resident"), null);
    assert.equal(session.getItem("jiraninet_resident_token"), null);
    assert.equal(local.getItem("jiraninet_resident_session"), null);
});

test("corrupt remembered entries are discarded", () => {
    for (const raw of ["not json", "{}", JSON.stringify({ token: "", expires_at: FUTURE() }),
                       JSON.stringify({ token: "jns1.x.y", expires_at: "soon" })]) {
        const local = new MemoryStorage({ jiraninet_admin_session: raw });
        const { api } = load({ local });
        assert.equal(api.get("admin"), null, raw);
        assert.equal(local.getItem("jiraninet_admin_session"), null, raw);
    }
});

test("clear removes both copies (sign-out)", () => {
    const { api, session, local } = load();
    api.set("admin", "jns1.a.b", { remember: true, expiresAt: FUTURE() });
    api.clear("admin");

    assert.equal(session.getItem("jiraninet_admin_token"), null);
    assert.equal(local.getItem("jiraninet_admin_session"), null);
    assert.equal(load({ local }).api.get("admin"), null);
});

test("signing in again without Remember me forgets the remembered copy", () => {
    const { api, local } = load();
    api.set("resident", "jns1.one.sig", { remember: true, expiresAt: FUTURE() });
    api.set("resident", "jns1.two.sig", { remember: false, expiresAt: FUTURE() });

    assert.equal(local.getItem("jiraninet_resident_session"), null);
    assert.equal(api.get("resident"), "jns1.two.sig");
});

test("admin and resident sessions are independent", () => {
    const { api } = load();
    api.set("admin", "jns1.admin.sig", { remember: true, expiresAt: FUTURE() });
    api.set("resident", "jns1.res.sig", { remember: false, expiresAt: FUTURE() });
    api.clear("resident");

    assert.equal(api.get("admin"), "jns1.admin.sig");
    assert.equal(api.get("resident"), null);
});

test("unknown roles are rejected", () => {
    const { api } = load();
    assert.throws(() => api.get("root"));
    assert.throws(() => api.set("root", "x", {}));
});

test("works without any storage available", () => {
    const { api } = load({ noStorage: true });
    assert.equal(api.get("admin"), null);
    api.set("admin", "jns1.a.b", { remember: true, expiresAt: FUTURE() });
    api.clear("admin");
});

// ── Invalidation: 401 vs 403 ─────────────────────────────────────────────────

test("401 clears both copies, redirects to the role's sign-in page and returns true", () => {
    for (const [role, page] of [["admin", "login.html"], ["resident", "resident-login.html"]]) {
        const { api, session, local, redirects } = load();
        api.set(role, "jns1.valid.sig", { remember: true, expiresAt: FUTURE() });

        assert.equal(api.handleAuthError({ status: 401 }, role), true);
        assert.equal(session.getItem(api.SESSION_KEYS[role]), null);
        assert.equal(local.getItem(api.REMEMBER_KEYS[role]), null);
        assert.deepEqual([...redirects], [page]);
    }
});

test("an invalid remembered token is never restored again after a 401", () => {
    // Page load 1: remembered token is hydrated, the API rejects it.
    const first = load();
    first.api.set("admin", "jns1.revoked.sig", { remember: true, expiresAt: FUTURE() });
    const restored = load({ local: first.local });
    assert.equal(restored.api.get("admin"), "jns1.revoked.sig");
    restored.api.handleAuthError({ status: 401 }, "admin");

    // Page loads 2..4 (any page, new tabs): nothing comes back.
    for (let i = 0; i < 3; i++) {
        const next = load({ local: first.local });
        assert.equal(next.api.get("admin"), null);
        assert.equal(next.session.getItem("jiraninet_admin_token"), null);
    }
});

test("403 keeps a valid session in both locations and does not redirect", () => {
    const { api, session, local, redirects } = load();
    api.set("admin", "jns1.valid.sig", { remember: true, expiresAt: FUTURE() });

    assert.equal(api.handleAuthError({ status: 403 }, "admin"), false);
    assert.equal(session.getItem("jiraninet_admin_token"), "jns1.valid.sig");
    assert.notEqual(local.getItem("jiraninet_admin_session"), null);
    assert.equal(redirects.length, 0);
    assert.equal(load({ local }).api.get("admin"), "jns1.valid.sig");   // still remembered
});

test("success and server errors leave the session untouched", () => {
    for (const status of [200, 201, 404, 422, 429, 500, 503]) {
        const { api, session, redirects } = load();
        api.set("resident", "jns1.valid.sig", { remember: true, expiresAt: FUTURE() });
        assert.equal(api.handleAuthError({ status }, "resident"), false, String(status));
        assert.equal(session.getItem("jiraninet_resident_token"), "jns1.valid.sig", String(status));
        assert.equal(redirects.length, 0, String(status));
    }
});

test("401 with redirect disabled clears both copies without navigating", () => {
    const { api, local, redirects } = load();
    api.set("resident", "jns1.valid.sig", { remember: true, expiresAt: FUTURE() });
    assert.equal(api.handleAuthError({ status: 401 }, "resident", { redirect: false }), true);
    assert.equal(local.getItem("jiraninet_resident_session"), null);
    assert.equal(redirects.length, 0);
});

test("a 401 for one role does not end the other role's session", () => {
    const { api } = load();
    api.set("admin", "jns1.admin.sig", { remember: true, expiresAt: FUTURE() });
    api.set("resident", "jns1.res.sig", { remember: true, expiresAt: FUTURE() });
    api.handleAuthError({ status: 401 }, "resident");
    assert.equal(api.get("admin"), "jns1.admin.sig");
    assert.equal(api.get("resident"), null);
});

// ── Static audit of the page scripts ─────────────────────────────────────────

const JS_DIR = new URL("../../frontend/js/", import.meta.url);
const pageScripts = readdirSync(JS_DIR).filter((f) => f.endsWith(".js") && f !== "session.js");

test("no page script treats 403 as a reason to sign out", () => {
    // offline-sync.js only classifies statuses for its retry logic; it never
    // touches stored sessions (checked by the next test).
    const offenders = pageScripts
        .filter((f) => f !== "offline-sync.js")
        .filter((f) => /status\s*===\s*401\s*\|\|\s*\w+\.status\s*===\s*403/.test(
            readFileSync(new URL(f, JS_DIR), "utf8")));
    assert.deepEqual(offenders, []);
});

test("page scripts never delete a stored session directly on an API error", () => {
    // Allowed direct removals: sign-out fallbacks (only when session.js is
    // missing) and the no-token redirect in admin-reports-shared.js.
    const allowed = new Set(["settings.js", "resident-settings.js", "admin-reports-shared.js"]);
    const offenders = pageScripts
        .filter((f) => !allowed.has(f))
        .filter((f) => /removeItem\(\s*("jiraninet_(admin|resident)_token"|TOKEN_KEY)/.test(
            readFileSync(new URL(f, JS_DIR), "utf8")));
    assert.deepEqual(offenders, []);
});

test("every script that handles a 401 uses JiraniSession.handleAuthError", () => {
    const missing = pageScripts
        .filter((f) => !["offline-sync.js", "auth.js", "resident-auth.js"].includes(f))
        .filter((f) => {
            const src = readFileSync(new URL(f, JS_DIR), "utf8");
            return /\b401\b/.test(src) && !src.includes("handleAuthError");
        });
    assert.deepEqual(missing, []);
});

test("existing storage keys are unchanged for compatibility", () => {
    const { api } = load();
    assert.equal(api.SESSION_KEYS.admin, "jiraninet_admin_token");
    assert.equal(api.SESSION_KEYS.resident, "jiraninet_resident_token");
});
