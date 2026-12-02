// Tests for frontend/js/offline-sync.js using Node's built-in test runner.
// Run: node --test tests/frontend/offline-sync.test.mjs
// The script runs in a sandbox with an in-memory stand-in for the
// IndexedDB wrapper (window.JiraniNetOfflineDB) and a fake fetch.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";

const SOURCE = readFileSync(new URL("../../frontend/js/offline-sync.js", import.meta.url), "utf8");

function setup({ responses = [], online = true, token = "resident-token", reports = [] } = {}) {
    const store = new Map(reports.map((r) => [r.idempotency_key, { ...r }]));
    const calls = [];
    const queue = [...responses];

    const db = {
        async getAllReports() { return [...store.values()].map((r) => ({ ...r })); },
        async updateReport(key, updates) {
            if (store.has(key)) store.set(key, { ...store.get(key), ...updates });
        },
        async saveReport(r) { store.set(r.idempotency_key, { ...r }); }
    };

    async function fetch(url, init) {
        calls.push({ url, body: JSON.parse(init.body), auth: init.headers.Authorization });
        const next = queue.length ? queue.shift() : { status: 201 };
        if (next === "network") throw new TypeError("Failed to fetch");
        // Yield so concurrent runs could interleave if not guarded.
        await new Promise((resolve) => setTimeout(resolve, 5));
        return { status: next.status, json: async () => next.body || {} };
    }

    const window = { JiraniNetOfflineDB: db, dispatchEvent() {}, addEventListener() {} };
    const context = {
        window,
        fetch,
        navigator: { onLine: online },
        sessionStorage: { getItem: (k) => (k === "jiraninet_resident_token" ? token : null) },
        setTimeout: (fn, ms) => 0,      // do not run retry timers during tests
        clearTimeout: () => {},
        CustomEvent: class { constructor(type, init) { this.type = type; this.detail = init && init.detail; } },
        console: { error() {}, log() {} },
        Date, JSON, Math, Number, String, Array, Set, Promise, Object, Error, TypeError
    };

    vm.createContext(context);
    vm.runInContext(SOURCE, context);   // no `document`: auto-triggers are skipped

    return { sync: context.window.JiraniOfflineSync, store, calls };
}

const base = (key, extra = {}) => ({
    idempotency_key: key,
    zone: "Zone A",
    issue_type: "slow_connection",
    description: "slow",
    occurred_at: "2026-11-20T10:00:00+00:00",
    status: "pending",
    created_at: "2026-11-20T10:01:00+00:00",
    ...extra
});

test("classify maps HTTP statuses to sync outcomes", () => {
    const { sync } = setup();
    assert.equal(sync.classify(201), "synced");
    assert.equal(sync.classify(200), "synced");
    for (const s of [408, 429, 500, 503]) assert.equal(sync.classify(s), "temporary");
    for (const s of [401, 403]) assert.equal(sync.classify(s), "auth");
    for (const s of [400, 409, 422, 404]) assert.equal(sync.classify(s), "permanent");
});

test("backoff doubles from 30 s and is capped at 10 min", () => {
    const { sync } = setup();
    assert.equal(sync.backoffMs(1), 30000);
    assert.equal(sync.backoffMs(2), 60000);
    assert.equal(sync.backoffMs(3), 120000);
    assert.equal(sync.backoffMs(20), 600000);
});

test("network failure keeps the report pending with a retry time", async () => {
    const { sync, store } = setup({ responses: ["network"], reports: [base("k1")] });

    const summary = await sync.syncPending({ trigger: "load" });
    const report = store.get("k1");

    assert.equal(summary.pending, 1);
    assert.equal(report.status, "pending");
    assert.equal(report.attempts, 1);
    assert.ok(report.next_retry_at);
    assert.ok(store.has("k1"));   // never deleted
});

test("5xx, 408 and 429 are temporary", async () => {
    for (const status of [500, 503, 408, 429]) {
        const { sync, store } = setup({ responses: [{ status }], reports: [base("k")] });
        await sync.syncPending({ trigger: "load" });
        assert.equal(store.get("k").status, "pending", `HTTP ${status}`);
    }
});

test("reconnecting retries at once and reuses the original idempotency key", async () => {
    const future = new Date(Date.now() + 600000).toISOString();
    const { sync, store, calls } = setup({
        responses: [{ status: 201 }],
        reports: [base("original-key", { attempts: 2, next_retry_at: future })]
    });

    const delayed = await sync.syncPending({ trigger: "retry" });
    assert.equal(delayed.attempted, 0);   // still inside its retry delay

    await sync.syncPending({ trigger: "online" });

    assert.equal(calls.length, 1);
    assert.equal(calls[0].body.idempotency_key, "original-key");
    assert.equal(store.get("original-key").status, "synced");
});

test("synced reports are not sent again", async () => {
    const { sync, calls } = setup({ reports: [base("k1")] });

    await sync.syncPending({ trigger: "manual" });
    await sync.syncPending({ trigger: "manual" });

    assert.equal(calls.length, 1);
});

test("validation errors become failed with the server's explanation", async () => {
    const { sync, store } = setup({
        responses: [{ status: 422, body: { detail: [{ msg: "Value error, occurred_at cannot be in the future." }] } }],
        reports: [base("k1")]
    });

    await sync.syncPending({ trigger: "manual" });

    assert.equal(store.get("k1").status, "failed");
    assert.equal(store.get("k1").last_error, "occurred_at cannot be in the future.");

    // Failed reports with a reason are not retried automatically.
    const again = await sync.syncPending({ trigger: "load" });
    assert.equal(again.attempted, 0);
});

test("401 stops the run, keeps reports and does not loop", async () => {
    const { sync, store, calls } = setup({
        responses: [{ status: 401 }],
        reports: [base("a", { created_at: "1" }), base("b", { created_at: "2" })]
    });

    const summary = await sync.syncPending({ trigger: "load" });

    assert.equal(summary.auth, true);
    assert.equal(calls.length, 1);                       // stopped after first
    assert.equal(store.get("a").status, "auth_required");
    assert.equal(store.get("b").status, "pending");      // untouched, preserved

    const timerRun = await sync.syncPending({ trigger: "retry" });
    assert.equal(timerRun.attempted, 1);                 // only "b"; "a" waits for load/manual
});

test("no token or offline means nothing is sent", async () => {
    const noToken = setup({ token: null, reports: [base("k")] });
    assert.equal((await noToken.sync.syncPending({ trigger: "load" })).reason, "no-token");

    const offline = setup({ online: false, reports: [base("k")] });
    assert.equal((await offline.sync.syncPending({ trigger: "load" })).reason, "offline");

    assert.equal(noToken.calls.length + offline.calls.length, 0);
});

test("simultaneous triggers do not submit the same report twice", async () => {
    const { sync, calls } = setup({ reports: [base("k1"), base("k2")] });

    const results = await Promise.all([
        sync.syncPending({ trigger: "load" }),
        sync.syncPending({ trigger: "online" }),
        sync.syncPending({ trigger: "manual" })
    ]);

    assert.equal(calls.length, 2);
    assert.equal(results.filter((r) => r.reason === "busy").length, 2);
});

test("a report stuck in syncing from a closed tab is retried later", async () => {
    const old = new Date(Date.now() - 5 * 60000).toISOString();
    const recent = new Date().toISOString();
    const { sync, calls } = setup({
        reports: [
            base("stale", { status: "syncing", sync_started_at: old }),
            base("active", { status: "syncing", sync_started_at: recent })
        ]
    });

    await sync.syncPending({ trigger: "load" });

    assert.deepEqual(calls.map((c) => c.body.idempotency_key), ["stale"]);
});
