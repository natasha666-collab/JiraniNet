// JiraniNet: admin report detail, assessment history and reassessment.
// Uses existing admin endpoints via js/admin-reports-shared.js:
//   GET  /api/reports/{id}            report + latest outcome
//   GET  /api/reports/{id}/history    all assessments, oldest first
//   POST /api/reports/{id}/reassess   admin-only, returns the new assessment

(() => {
    "use strict";

    const Reports = window.JiraniReports;
    const token = sessionStorage.getItem("jiraninet_admin_token");

    if (!token) {
        window.location.replace("login.html");
        return;
    }

    const reportId = Number.parseInt(new URLSearchParams(window.location.search).get("id"), 10);

    const els = {
        title: document.getElementById("reportTitle"),
        headerTitle: document.getElementById("reportHeaderTitle"),
        error: document.getElementById("reportError"),
        details: document.getElementById("reportDetails"),
        description: document.getElementById("reportDescription"),
        history: document.getElementById("assessmentHistory"),
        historyCount: document.getElementById("historyCount"),
        reassess: document.getElementById("reassessButton"),
        message: document.getElementById("reassessMessage")
    };

    const REASSESS_LABEL = "↻ Reassess Report";
    let busy = false;

    function el(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text !== undefined && text !== null) node.textContent = text;
        return node;
    }

    function pill(info) {
        return el("span", `pill ${info.pill}`, info.label);
    }

    function showError(text) {
        els.error.textContent = text;
        els.error.hidden = false;
    }

    function formatNumber(value) {
        return typeof value === "number" && Number.isFinite(value)
            ? String(Math.round(value * 100) / 100)
            : "—";
    }

    function metricLabel(metric) {
        return String(metric || "").replaceAll("_", " ");
    }

    /* ---------- report details ---------- */

    function detailRow(label, valueNode) {
        const row = el("div", "settings-row");
        row.append(el("h3", "", label));
        const value = el("div", "report-detail-value");
        value.append(valueNode);
        row.append(value);
        return row;
    }

    function renderReport(report) {
        const confidence = Reports.confidenceInfo(report);
        const delay = Reports.formatDelay(report.submission_delay_minutes);

        els.title.textContent = `Report #${report.id}`;
        els.headerTitle.textContent = `Report #${report.id}`;
        document.title = `Report #${report.id} | JiraniNet`;

        const confidenceNode = el("span");
        confidenceNode.append(pill(confidence), document.createTextNode(` · delay ${delay}`));

        const outcomeNode = report.outcome
            ? pill(Reports.outcomeInfo(report.outcome))
            : el("span", "", "Not yet assessed");

        els.details.replaceChildren(
            detailRow("Zone", document.createTextNode(report.zone ?? "—")),
            detailRow("Issue type", document.createTextNode(Reports.issueLabel(report.issue_type))),
            detailRow("Occurred (reported by resident)", document.createTextNode(Reports.formatDate(report.occurred_at))),
            detailRow("Received by server", document.createTextNode(Reports.formatDate(report.submitted_at))),
            detailRow("Timestamp confidence", confidenceNode),
            detailRow("Current assessment", outcomeNode)
        );

        els.description.textContent = report.description || "No description provided.";
    }

    /* ---------- assessment history ---------- */

    function evidenceTable(evidence) {
        const wrapper = el("div", "nodes-table-wrapper");
        const table = el("table", "evidence-table");
        const head = table.createTHead().insertRow();

        ["Node", "Metric", "Value", "Threshold", "Status", "Baseline (mean ± sd, n)", "Reason"]
            .forEach((title) => head.appendChild(el("th", "", title)));

        const body = table.createTBody();

        evidence.forEach((item) => {
            const row = body.insertRow();
            const baseline = item.baseline_mean == null
                ? `— (n=${item.baseline_samples ?? 0})`
                : `${formatNumber(item.baseline_mean)} ± ${formatNumber(item.baseline_std)} (n=${item.baseline_samples ?? 0})`;

            [
                item.node_name ?? `Node ${item.node_id ?? "?"}`,
                metricLabel(item.metric),
                formatNumber(item.current_value),
                formatNumber(item.threshold),
                metricLabel(item.status),
                baseline,
                item.reason || "—"
            ].forEach((value) => row.insertCell().textContent = value);
        });

        wrapper.append(table);
        return wrapper;
    }

    function historyItem(assessment, isLatest) {
        const rationale = Reports.parseRationale(assessment.rationale) || {};
        const item = el("article", `history-item${isLatest ? " is-latest" : ""}`);

        const header = el("div", "history-item-head");
        const title = el("div");
        title.append(
            el("strong", "", assessment.assessment_type === "reassessment" ? "Reassessment" : "Initial assessment"),
            el("span", "history-item-time", Reports.formatDate(assessment.assessed_at))
        );

        const badges = el("div", "history-item-badges");
        if (isLatest) badges.append(el("span", "pill pill-ok history-latest", "Latest"));
        badges.append(pill(Reports.outcomeInfo(assessment.outcome)));

        header.append(title, badges);
        item.append(header);

        item.append(el("p", "history-summary", rationale.summary || "No summary recorded."));

        const meta = el("p", "history-meta");
        const parts = [
            `Window: ${Reports.formatDate(assessment.window_start)} to ${Reports.formatDate(assessment.window_end)} (${assessment.timezone})`
        ];
        if (Array.isArray(rationale.relevant_metrics) && rationale.relevant_metrics.length) {
            parts.push(`Metrics checked: ${rationale.relevant_metrics.map(metricLabel).join(", ")}`);
        }
        if (Array.isArray(rationale.anomalous_metrics)) {
            parts.push(`Anomalous: ${rationale.anomalous_metrics.length ? rationale.anomalous_metrics.map(metricLabel).join(", ") : "none"}`);
        }
        meta.textContent = parts.join(" · ");
        item.append(meta);

        if (Array.isArray(rationale.evidence) && rationale.evidence.length) {
            const details = el("details", "history-evidence");
            details.append(el("summary", "", `Telemetry evidence (${rationale.evidence.length})`));
            details.append(evidenceTable(rationale.evidence));
            item.append(details);
        }

        return item;
    }

    function renderHistory(history) {
        const assessments = Array.isArray(history && history.assessments) ? history.assessments : [];

        els.historyCount.textContent = `${assessments.length} assessment(s)`;

        if (assessments.length === 0) {
            els.history.replaceChildren(
                el("p", "empty-state", "This report has not been assessed yet.")
            );
            return;
        }

        // API returns oldest first; keep chronological order, mark the last.
        els.history.replaceChildren(
            ...assessments.map((assessment, index) =>
                historyItem(assessment, index === assessments.length - 1)
            )
        );
    }

    /* ---------- loading ---------- */

    async function loadAll(kind) {
        els.error.hidden = true;

        const [reportResult, historyResult] = await Promise.allSettled([
            Reports.fetchReport(reportId),
            Reports.fetchHistory(reportId)
        ]);

        if (reportResult.status === "fulfilled" && reportResult.value) {
            renderReport(reportResult.value);
        } else if (reportResult.status === "rejected") {
            const notFound = reportResult.reason && reportResult.reason.status === 404;
            showError(notFound ? "Report not found." : "Unable to load this report. Please try again.");
            els.details.replaceChildren(el("p", "empty-state", "Report details are unavailable."));
            els.reassess.disabled = true;
        }

        if (historyResult.status === "fulfilled" && historyResult.value) {
            renderHistory(historyResult.value);
        } else if (historyResult.status === "rejected") {
            els.history.replaceChildren(
                el("p", "empty-state", "Unable to load the assessment history. Please try again.")
            );
        }

        if (reportResult.status === "fulfilled" && historyResult.status === "fulfilled") {
            window.JiraniAdminStatus?.record(kind);
        }
    }

    async function reassess() {
        if (busy) return;   // one reassessment at a time

        busy = true;
        els.reassess.disabled = true;
        els.reassess.textContent = "Reassessing…";
        els.message.textContent = "";
        els.message.style.color = "";

        try {
            const assessment = await Reports.reassessReport(reportId);
            if (!assessment) return;   // redirected to login

            els.message.textContent =
                `Reassessment complete: ${Reports.outcomeInfo(assessment.outcome).label}.`;
            await loadAll("manual");
        } catch (error) {
            console.error("Reassessment failed:", error);
            els.message.textContent = error && error.status === 404
                ? "Report not found. It may have been removed."
                : "Reassessment failed. Please try again.";
            els.message.style.color = "#B91C1C";
        } finally {
            busy = false;
            els.reassess.disabled = false;
            els.reassess.textContent = REASSESS_LABEL;
        }
    }

    window.JiraniAdminStatus?.attach("reportRefreshStatus");

    if (!Reports || !Number.isInteger(reportId) || reportId < 1) {
        showError("No valid report was selected. Open a report from Community Reports.");
        els.reassess.disabled = true;
        els.details.replaceChildren(el("p", "empty-state", "No report selected."));
        els.history.replaceChildren(el("p", "empty-state", "No report selected."));
        return;
    }

    els.reassess.addEventListener("click", reassess);
    loadAll("initial");
})();
