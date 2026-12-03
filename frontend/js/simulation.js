// JiraniNet: admin Network Simulation control panel.
// Talks only to the admin-protected /api/simulation endpoints.

const adminToken = sessionStorage.getItem("jiraninet_admin_token");

if (!adminToken) {
    window.location.replace("login.html");
}

const SCENARIO_LABELS = {
    normal: "Normal",
    high_latency_packet_loss: "High latency & packet loss",
    node_downtime: "Node downtime"
};

const els = {
    error: document.getElementById("simulationError"),
    running: document.getElementById("simRunning"),
    scenario: document.getElementById("simScenario"),
    interval: document.getElementById("simInterval"),
    list: document.getElementById("scenarioList"),
    scenarioMessage: document.getElementById("scenarioMessage"),
    workerMessage: document.getElementById("workerMessage"),
    workerBadge: document.getElementById("workerBadge"),
    downtime: document.getElementById("downtimeTargets"),
    refresh: document.getElementById("refreshSimulation"),
    reset: document.getElementById("resetScenario"),
    start: document.getElementById("startSimulation"),
    stop: document.getElementById("stopSimulation")
};

let busy = false;

function label(name) {
    return SCENARIO_LABELS[name] || name;
}

function setMessage(element, text, isError = false) {
    element.textContent = text;
    element.style.color = isError ? "#B91C1C" : "";
}

async function api(path, options = {}) {
    const response = await fetch(`/api/simulation${path}`, {
        method: options.method || "GET",
        headers: {
            "Authorization": `Bearer ${adminToken}`,
            "Accept": "application/json",
            ...(options.body ? { "Content-Type": "application/json" } : {})
        },
        body: options.body ? JSON.stringify(options.body) : undefined
    });

    // 401: session invalid or expired (cleared everywhere). 403: permission
    // error, shown below with the server's message.
    if (window.JiraniSession.handleAuthError(response, "admin")) {
        throw new Error("Session expired.");
    }

    const data = await response.json().catch(() => ({}));

    if (!response.ok) {
        throw new Error(
            typeof data.detail === "string"
                ? data.detail
                : `Request failed (${response.status}).`
        );
    }

    return data;
}

function render(state) {
    els.error.hidden = true;
    els.running.textContent = state.running ? "Running" : "Stopped";
    els.scenario.textContent = label(state.scenario);
    els.interval.textContent = `${state.interval_seconds}s`;
    els.workerBadge.textContent = state.running ? "Running" : "Stopped";
    els.workerBadge.style.background = state.running ? "" : "#FEE2E2";
    els.workerBadge.style.color = state.running ? "" : "#991B1B";
    els.downtime.textContent = state.downtime_targets.join(", ") || "None";
    els.start.disabled = busy || state.running;
    els.stop.disabled = busy || !state.running;
    els.reset.disabled = busy || state.scenario === "normal";

    els.list.replaceChildren();

    state.available_scenarios.forEach((item) => {
        const row = document.createElement("div");
        row.className = "settings-row";

        const text = document.createElement("div");
        const title = document.createElement("h3");
        title.textContent = label(item.name);
        const description = document.createElement("p");
        description.textContent = item.description;
        text.append(title, description);

        const button = document.createElement("button");
        button.type = "button";
        const active = item.name === state.scenario;
        button.className = active ? "btn btn-primary" : "btn btn-secondary";
        button.textContent = active ? "Active" : "Activate";
        button.disabled = busy || active;
        button.setAttribute("aria-pressed", String(active));
        button.addEventListener("click", () => changeScenario(item.name));

        row.append(text, button);
        els.list.appendChild(row);
    });
}

async function run(action, messageElement) {
    if (busy) return;   // ignore repeated clicks while a request runs

    busy = true;
    [els.start, els.stop, els.reset, els.refresh].forEach((b) => { b.disabled = true; });

    try {
        await action();
    } catch (error) {
        console.error("Simulation control error:", error);
        setMessage(messageElement, error.message, true);
    } finally {
        busy = false;
        els.refresh.disabled = false;
        try {
            render(await api("/status"));
        } catch (error) {
            els.error.textContent = "Unable to load simulation status. Please try again.";
            els.error.hidden = false;
        }
    }
}

function changeScenario(name) {
    run(async () => {
        const state = await api("/scenario", { method: "POST", body: { scenario: name } });
        setMessage(
            els.scenarioMessage,
            state.changed
                ? `Scenario set to ${label(state.scenario)}. It applies from the next cycle.`
                : `${label(state.scenario)} is already active.`
        );
    }, els.scenarioMessage);
}

async function loadStatus(isInitialLoad = false) {
    try {
        const state = await api("/status");
        render(state);
        window.JiraniAdminStatus?.record(isInitialLoad === true ? "initial" : "manual");
    } catch (error) {
        console.error("Simulation status error:", error);
        els.error.textContent = "Unable to load simulation status. Please try again.";
        els.error.hidden = false;
    }
}

els.refresh.addEventListener("click", () => loadStatus(false));

els.reset.addEventListener("click", () => changeScenario("normal"));

els.start.addEventListener("click", () => run(async () => {
    const state = await api("/start", { method: "POST" });
    setMessage(els.workerMessage, state.changed ? "Simulation started." : "Simulation is already running.");
}, els.workerMessage));

els.stop.addEventListener("click", () => run(async () => {
    const state = await api("/stop", { method: "POST" });
    setMessage(els.workerMessage, state.changed ? "Simulation stopped. Existing data is kept." : "Simulation is already stopped.");
}, els.workerMessage));

// Mobile sidebar navigation: shared js/resident-nav.js

window.JiraniAdminStatus?.attach("simulationRefreshStatus");

if (adminToken) {
    loadStatus(true);
}
