"use strict";
const I18N = window.VN_I18N || { en: {} };
const ctx = {
  lang: I18N[localStorage.getItem("vn_lang")] ? localStorage.getItem("vn_lang") : "en",
  theme: localStorage.getItem("vn_theme") || "light",
  platform: null, state: null, batch: null, query: "", status: "", page: 0,
  impact: null, compare: null, draft: null, explanation: null,
  policyData: null, policyService: "", policyComp: null, policyAnswer: null, policyDetail: null,
  riskData: null, riskCategory: "", riskQuery: "", riskPage: 0, riskUpload: false,
  auditData: null, auditMod: "", auditStatus: "", auditDisp: "", auditQuery: "", auditSort: "priority_desc", auditPage: 0, auditFocus: null,
  policyQuery: "", policyTab: "comparison", policyTools: "",
  tourIdx: -1,
  authSession: null, csrfToken: "",
};
const t = k => (I18N[ctx.lang] && I18N[ctx.lang][k]) || (I18N.en && I18N.en[k]) || k;
const label = text => window.VN_LABELS?.[text]?.[ctx.lang] || text;
const e = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;" })[c]);
const n = v => v == null ? "—" : new Intl.NumberFormat(ctx.lang).format(v);
const f = (v, d = 2) => v == null ? "—" : Number(v).toFixed(d);
const pct = v => v == null ? "—" : `${f(v * 100, 1)}%`;
const dt = v => v ? new Date(v).toLocaleString(ctx.lang, { dateStyle:"medium", timeStyle:"short" }) : "—";
const qs = v => new URLSearchParams(v).toString();
const icons = {
  home: '<rect x="3.5" y="3.5" width="7" height="7" rx="1"/><rect x="13.5" y="3.5" width="7" height="7" rx="1"/><rect x="3.5" y="13.5" width="7" height="7" rx="1"/><rect x="13.5" y="13.5" width="7" height="7" rx="1"/>',
  claims: '<path d="M7 3h8l4 4v14H5V3zM14 3v5h5M8 12h8M8 16h5"/>',
  policy: '<path d="M12 5c-2.5-1.8-5.7-1.9-9-1v15c3.5-1 6.3-.6 9 1 2.7-1.6 5.5-2 9-1V4c-3.3-.9-6.5-.8-9 1zM12 5v15"/>',
  risk: '<path d="M4 19V5m0 14h16M7 15l4-5 3 3 5-7"/>',
  audit: '<path d="M9 5H5v16h14V5h-4M9 3h6v4H9zM8 13l2 2 5-5"/>',
  tools: '<path d="M4 7h16M4 12h16M4 17h16"/><circle cx="9" cy="7" r="2" fill="currentColor"/><circle cx="15" cy="12" r="2" fill="currentColor"/><circle cx="10" cy="17" r="2" fill="currentColor"/>',
  shield: '<path d="M12 3l7.5 3.3v5c0 4.7-3.2 7.8-7.5 9.7-4.3-1.9-7.5-5-7.5-9.7v-5zM9 12l2 2 4-4"/>',
  upload: '<path d="M12 16V4m-4 4 4-4 4 4M5 15v5h14v-5"/>',
  download: '<path d="M12 4v11m-4-4 4 4 4-4M5 16v4h14v-4"/>',
  arrow: '<path d="M4 12h15m-5-5 5 5-5 5"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  menu: '<path d="M4 6h16M4 12h16M4 18h16"/>',
  close: '<path d="m6 6 12 12M18 6 6 18"/>',
  clock: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7v5l3 2"/>',
  lock: '<rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
};
const icon = name => `<svg class="icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${icons[name] || ""}</svg>`;
const badge = (val, cls = "") => `<span class="badge ${cls}">${e(val)}</span>`;
const empty = msg => `<div class="empty">${e(label(msg))}</div>`;
const panel = (h, copy, body, act = "") => `<section class="panel"><div class="panel-head"><div><h2>${e(label(h))}</h2>${copy ? `<p class="muted">${e(label(copy))}</p>` : ""}</div>${act}</div>${body}</section>`;
const titleBar = (h, copy, act = "", context = "") => `<div class="page"><div><h1>${e(label(h))}</h1>${copy ? `<p>${e(label(copy))}</p>` : ""}${context}</div>${act ? `<div class="page-actions">${act}</div>` : ""}</div>`;
const card = (lbl, val, note, name = "", href = "") => {
  const content = `<div class="card-top">${name ? icon(name) : ""}${e(label(lbl))}</div><div class="value">${e(val)}</div>${note ? `<small>${e(note)}</small>` : ""}`;
  return href ? `<a class="card stat-link" href="${href}">${content}</a>` : `<div class="card">${content}</div>`;
};
const tbl = (heads, rows, description = "Data table") => `<div class="table" role="region" aria-label="${e(label(description))}" tabindex="0"><table><thead><tr>${heads.map(h => `<th scope="col">${e(label(h))}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>`;
const contextLine = (name, text) => `<div class="context-line">${icon(name)}${e(label(text))}</div>`;
const actionLink = (href, text, name = "", primary = false) => `<a class="button${primary ? "" : " secondary"}" href="${href}">${name ? icon(name) : ""}${e(label(text))}</a>`;
const tr = vals => `<tr>${vals.map(v => `<td>${v}</td>`).join("")}</tr>`;
const btn = (lbl, act, extra = "", sec = false) => `<button type="button" data-act="${act}" ${extra} class="${sec ? "secondary" : ""}">${e(label(lbl))}</button>`;
const main = document.getElementById("main");
let noticeTimer, seq = 0;

function notify(msg, failed = false) {
  clearTimeout(noticeTimer);
  const box = document.getElementById("notice");
  box.className = failed ? "callout error" : "callout";
  box.textContent = label(msg);
  noticeTimer = setTimeout(() => { box.textContent = ""; }, 6500);
}
function requestHeaders(includeCsrf = false) {
  const headers = {};
  const tok = sessionStorage.getItem("cg_admin_token");
  if (tok) headers["X-Admin-Token"] = tok;
  if (includeCsrf && ctx.csrfToken) headers["X-CSRF-Token"] = ctx.csrfToken;
  return headers;
}

async function api(path, body, isMultipart = false) {
  const headers = requestHeaders(body !== undefined);
  let opts;
  if (body === undefined) opts = { headers, credentials: "same-origin" };
  else if (isMultipart) opts = { method: "POST", headers, body, credentials: "same-origin" };
  else if (body instanceof Blob) opts = { method: "POST", headers: { ...headers, "Content-Type": "text/csv" }, body, credentials: "same-origin" };
  else opts = { method: "POST", headers: { ...headers, "Content-Type": "application/json" }, body: JSON.stringify(body), credentials: "same-origin" };
  const resp = await fetch(path, opts);
  const val = await resp.json().catch(() => null);
  if (resp.status === 401 && ctx.authSession?.auth_required) {
    location.replace("/login?expired=1");
    throw Error("Session expired.");
  }
  if (!resp.ok || val === null) throw Error(val?.error || `HTTP ${resp.status}`);
  return val;
}

const primaryRoutes = [
  ["home", "home", "Overview"],
  ["claims-overview", "claims", "Claims Intelligence"],
  ["policy", "policy", "Policy Intelligence"],
  ["risk", "risk", "Risk & Anomalies"],
  ["audit", "audit", "Audit & Compliance"],
];
const claimRoutes = [
  ["claims-overview", "Claim summary"],
  ["claims-explorer", "Claim explorer"],
  ["claims-patterns", "Cross-claim patterns"],
  ["claims-validate", "Validate claims"],
];
const toolRoutes = [
  ["claims-studio", "Rule Studio"],
  ["claims-registry", "Rule registry"],
  ["claims-reload", "Snapshot updates"],
  ["claims-bench", "Performance evidence"],
  ["claims-sources", "Data sources"],
];
const routeNames = new Map([
  ...primaryRoutes.map(([id,, name]) => [id, name]), ...claimRoutes, ...toolRoutes,
]);
const route = () => routeNames.has(location.hash.slice(1)) ? location.hash.slice(1) : "home";
const claimNav = key => claimRoutes.some(([id]) => id === key)
  ? `<nav class="claim-tabs" aria-label="${e(label("Claims workflows"))}">${claimRoutes.map(([id, name]) =>
    `<a href="#${id}"${id === key ? ' aria-current="page"' : ""}>${e(label(name))}</a>`).join("")}</nav>`
  : "";
const accessMode = () => {
  if (!ctx.platform) return "";
  if (!ctx.state?.can_modify) return label("Read-only demo");
  return label(ctx.platform.mode === "local" ? "Local workspace" : "Operator access");
};

const tourSteps = [
  { route: "home", text: "Start with the latest claim outcomes and open audit items." },
  { route: "claims-overview", text: "Check claim-line outcomes and the rule generation used for the selected batch." },
  { route: "claims-explorer", text: "Search claim lines and open a finding to see its rule, release and service date." },
  { route: "claims-studio", text: "Draft a rule, simulate it locally and review the impact before approval." },
  { route: "claims-registry", text: "Compare quarters and see which rule snapshots are loaded." },
  { route: "policy", text: "Compare coverage for a service and open the source excerpt." },
  { route: "risk", text: "Inspect case-rate cohorts and filter rate anomalies or data-quality flags." },
  { route: "audit", text: "Review evidence, save a decision, and export the audit queue." },
];

function applyTheme() {
  document.documentElement.dataset.theme = ctx.theme;
  document.getElementById("theme-toggle").textContent = label(ctx.theme === "dark" ? "Light theme" : "Dark theme");
}

function applyNav(key) {
  const nav = document.getElementById("nav");
  const toolsActive = toolRoutes.some(([id]) => id === key);
  const toolsOpen = nav.querySelector(".nav-group")?.open || toolsActive;
  const link = ([id, name], symbol = "", active = key === id) =>
    `<a class="nav-link${active ? " is-active" : ""}" href="#${id}"${key === id ? ' aria-current="page"' : ""}>${symbol ? icon(symbol) : ""}<span>${e(label(name))}</span></a>`;
  nav.innerHTML = `<div class="nav-caption">${e(label("Workspace"))}</div>${primaryRoutes.map(([id, symbol, name]) =>
    link([id, name], symbol, id === key || (id === "claims-overview" && claimRoutes.some(([child]) => child === key)))
  ).join("")}
  <details class="nav-group"${toolsOpen ? " open" : ""}>
    <summary>${icon("tools")}${e(label("Rule tools"))}<span class="end">${icon("chevron")}</span></summary>
    <div class="nav-sub">${toolRoutes.map(item => link(item)).join("")}</div>
  </details>`;
  document.getElementById("crumb").textContent = label(routeNames.get(key));
  document.getElementById("tour-btn").textContent = t("btn_tour");
  document.getElementById("top-snapshot").textContent = accessMode();
  document.getElementById("profile-label").textContent = accessMode();
  for (const item of document.querySelectorAll("[data-label]")) item.textContent = label(item.dataset.label);
  for (const [id, text] of [["nav-toggle","Open navigation"],["nav-close","Close navigation"],["preferences-toggle","Preferences"]]) {
    document.getElementById(id).setAttribute("aria-label",label(text));
  }
}

const accessDialog = document.getElementById("access-dialog");
const accessError = document.getElementById("access-error");

function resetOperatorView() {
  Object.assign(ctx, {
    platform: null, state: null, batch: null, query: "", status: "", page: 0,
    draft: null, explanation: null, impact: null, compare: null, policyData: null, policyComp: null,
    policyAnswer: null, policyDetail: null, policyService: "", policyQuery: "", policyTab: "comparison", policyTools: "",
    riskData: null, riskCategory: "", riskQuery: "", riskPage: 0, riskUpload: false,
    auditData: null, auditMod: "", auditStatus: "", auditDisp: "", auditQuery: "", auditSort: "priority_desc", auditPage: 0, auditFocus: null,
  });
}

function syncAuthButton() {
  const slot = document.getElementById("auth-slot");
  const { mode, admin_configured: configured } = ctx.platform;
  const sessionAuth = ctx.authSession?.auth_required && ctx.authSession?.authenticated;
  if (sessionAuth) {
    let button = slot.querySelector("button[data-session-logout]");
    if (!button) {
      slot.replaceChildren();
      button = document.createElement("button");
      button.id = "auth-toggle";
      button.type = "button";
      button.dataset.sessionLogout = "1";
      button.className = "secondary small-btn";
      button.addEventListener("click", async () => {
        try {
          await fetch("/api/auth/logout", {
            method: "POST",
            credentials: "same-origin",
            headers: ctx.csrfToken ? { "X-CSRF-Token": ctx.csrfToken } : {},
          });
        } catch {}
        sessionStorage.removeItem("cg_admin_token");
        location.replace("/login");
      });
      slot.append(button);
    }
    button.textContent = label("Sign out");
    return;
  }
  if (mode !== "public" || !configured) { slot.replaceChildren(); return; }
  let button = slot.querySelector("button");
  if (!button) {
    button = document.createElement("button");
    button.id = "auth-toggle";
    button.type = "button";
    button.className = "secondary small-btn";
    button.addEventListener("click", async () => {
      if (!sessionStorage.getItem("cg_admin_token")) {
        accessError.hidden = true;
        accessDialog.showModal();
        return;
      }
      sessionStorage.removeItem("cg_admin_token");
      resetOperatorView();
      notify("Signed out. Returned to read-only demo view.");
      await render({ loading: true });
    });
    slot.append(button);
  }
  button.textContent = sessionStorage.getItem("cg_admin_token") ? label("Lock workspace") : label("Unlock workspace");
}

async function refreshCore() {
  try {
    const sr = await fetch("/api/auth/session", { credentials: "same-origin" });
    if (sr.ok) {
      ctx.authSession = await sr.json();
      ctx.csrfToken = ctx.authSession?.csrf_token || "";
      if (ctx.authSession?.auth_required && !ctx.authSession?.authenticated) {
        location.replace("/login");
        return;
      }
    }
  } catch {}
  const [p, s] = await Promise.all([api("/api/platform/overview"), api("/api/state")]);
  if (p.mode === "public" && !s.can_modify && sessionStorage.getItem("cg_admin_token")) {
    sessionStorage.removeItem("cg_admin_token");
    resetOperatorView();
  }
  ctx.platform = p;
  ctx.state = s;
  if (!s.batches.some(b => b.id === ctx.batch)) ctx.batch = s.batches[0]?.id;
  document.getElementById("profile-label").textContent = accessMode();
  document.getElementById("top-snapshot").textContent = accessMode();
  syncAuthButton();
}

const currentBatch = () => ctx.state.batches.find(b => b.id === ctx.batch) || ctx.state.batches[0];
const statusLabels = {
  REVIEW: "For review", NO_EDIT: "No edit", NO_PUBLIC_MUE_FLAG: "No public MUE flag",
  INVALID: "Invalid data", NO_VERSION: "No rule version",
};
const sourceName = value => label({
  SYNTHETIC_DEMO: "Synthetic fixture", CMS_DE_SYNPUF: "CMS synthetic data", USER_UPLOAD: "Operator upload",
  UNVERIFIED: "Unverified source", OFFICIAL_MUE: "Official CMS MUE",
}[value] || value || "Unverified source");
const reviewStatuses = ["Open", "Under Review", "Escalated", "Resolved", "Dismissed"];
const statusName = status => status === "Open"
  ? (window.VN_LABELS?.["Open status"]?.[ctx.lang] || "Open") : label(statusLabels[status] || status);
const moduleNames = { claims: "Claims", policy: "Policy", risk: "Risk" };
const byCount = counts => Object.entries(counts || {}).filter(([,v]) => v > 0).sort((a,b) => b[1] - a[1]);
const bars = counts => {
  const entries = byCount(counts);
  if (!entries.length) return empty("No entries recorded.");
  const max = entries[0][1];
  return entries.map(([k,v]) =>
    `<div class="bar-row"><span>${e(statusName(k))}</span><div class="track" aria-hidden="true"><div class="fill ${k === "REVIEW" ? "alt" : ""}" style="--percent:${100 * v / max}%"></div></div><strong>${n(v)}</strong></div>`
  ).join("");
};
const lineMix = batch => {
  const all = byCount(batch?.status);
  const sum = all.reduce((total, [, value]) => total + value, 0);
  if (!sum) return empty("No claim outcomes yet.");
  const color = key => key === "REVIEW" ? "alt" : key === "NO_EDIT" || key === "NO_PUBLIC_MUE_FLAG" ? "" : "neutral";
  const segments = all.map(([key,value]) => `<span class="${color(key)}" style="width:${100 * value / sum}%"></span>`).join("");
  const details = all.map(([key,value]) => `<span class="plot-key"><span class="swatch ${color(key)}" aria-hidden="true"></span>${e(statusName(key))} <strong>${n(value)}</strong></span>`).join("");
  return `<div class="status-chart"><div class="stacked-bar" aria-hidden="true">${segments}</div><div class="plot-legend">${details}</div></div>`;
};
const batchContext = b => b
  ? `${sourceName(b.provenance || (b.profile === "demo" && b.name.startsWith("Synthetic") ? "SYNTHETIC_DEMO" : ""))} · ${n(b.lines)} ${label("claim lines")}`
  : label("No batch selected");
const moreLink = (href, title) => `<a class="text-link" href="${href}">${e(label(title))}${icon("arrow")}</a>`;

async function viewHome() {
  const { audit, risk } = ctx.platform;
  const queue = await api("/api/audit/queue");
  const latest = ctx.state.batches[0];
  const demo = ctx.state.profile === "demo" && !ctx.state.can_modify;
  const actions = actionLink("#claims-validate", "Validate claims", "upload") + actionLink("#audit", "Review queue", "arrow", true);
  const metrics = `<section class="stats" aria-label="${e(label("Workspace totals"))}">
    ${card("Claim lines for review", n(latest?.status?.REVIEW ?? 0), batchContext(latest), "claims", "#claims-explorer")}
    ${card("Policy variations", n(audit.by_module?.policy ?? 0), label("In the audit queue"), "policy", "#policy")}
    ${card("Rate review leads", n(risk.findings), sourceName(risk.provenance), "risk", "#risk")}
    ${card("Open audit items", n(audit.by_status?.Open ?? 0), label("Awaiting review"), "audit", "#audit")}
  </section>`;
  const pending = queue.items.filter(item => !["Resolved","Dismissed"].includes(item.status)).slice(0,3);
  const prioritized = pending.map(item => `<a class="queue-link" href="#audit" data-audit-item="${e(item.item_id)}" data-audit-module="${e(item.module)}">
    <span class="queue-icon">${icon(item.module)}</span><span class="queue-label"><strong>${e(item.title)}</strong>
      <small>${e(label(moduleNames[item.module] || item.module))} · ${e(label(item.priority_label))} ${e(label("priority"))}</small></span>${icon("chevron")}</a>`).join("");
  const activity = audit.recent_history || [];
  const historyRows = activity.map(h => tr([e(label(moduleNames[h.module] || h.module)),
    `<code>${e(h.item_id)}</code>`, badge(statusName(h.status), "info"), e(h.reviewer),
    `<span class="activity-time">${e(dt(h.updated_at))}</span>`])).join("");
  return titleBar("Workspace overview", "Review findings across claims, policy and payment rates.", actions,
    demo ? contextLine("shield", "Synthetic demonstration data") : "")
    + metrics
    + `<div class="grid">${panel("Latest claim outcomes", latest ? batchContext(latest) : "", lineMix(latest), moreLink("#claims-explorer", "Explore claims"))}
      ${panel("Prioritized findings", "", prioritized || empty("No open findings."), moreLink("#audit", "Open queue"))}</div>`
    + panel("Recent review activity", "", historyRows
      ? tbl(["Module", "Finding", "Status", "Reviewer", "Time"], historyRows, "Recent review activity")
      : empty("Reviewer decisions will appear here."));
}

function viewClaimsOverview() {
  const b = currentBatch();
  return titleBar("Claims Intelligence", "Inspect the selected claim batch and its rule-engine outcomes.",
    actionLink("#claims-validate", "Validate claims", "upload", true), contextLine("claims", batchContext(b)))
    + `<section class="stats">
      ${card("Claim lines", n(b?.lines), label("Submitted in selected batch"), "claims")}
      ${card("Claim lines for review", n(b?.status?.REVIEW ?? 0), label("Rule-engine outcomes"), "audit")}
      ${card("Distinct claims", n(b?.claims), label("Unique claim identifiers"), "policy")}
      ${card("Rule generation", n(b?.generation), label("Pinned to this batch"), "shield")}
    </section>
    <div class="grid">${panel("Line outcomes", "", bars(b?.status), moreLink("#claims-explorer", "Explore claims"))}
      ${panel("Findings by rule type", "One claim line can trigger multiple edits.", bars(b?.edits))}</div>`;
}

async function viewClaimsExplorer() {
  const b = currentBatch();
  if (!b) return titleBar("Claims Explorer", "") + empty("Validate a batch first.");
  const out = await api("/api/claims?" + qs({ batch: b.id, q: ctx.query, status: ctx.status, page: ctx.page }));
  const hitsMap = new Map();
  for (const h of out.findings) {
    if (!hitsMap.has(h.row)) hitsMap.set(h.row, []);
    hitsMap.get(h.row).push(h);
  }
  const rows = out.lines.map(row => {
    const related = hitsMap.get(row.row) || [];
    const explainHtml = related.map(h => {
      const prio = (h.category === "PTP" && h.indicator === 0) ? badge("High priority", "bad") : badge(h.category === "MUE" ? "Medium priority" : "Info", "warn");
      return `<div class="explain"><strong>${e(h.category)} · <code>${e(h.rule_id)}</code></strong> ${prio}<div>${e(h.reason)}</div><div><em>Action:</em> ${e(h.review_action)}</div><small>Timeline: Service ${e(h.service_date || "—")} → Quarter ${e(h.quarter || "—")} → Snapshot ${e(h.version || "—")} → Outcome ${e(row.status)}</small></div>`;
    }).join("");
    return tr([
      `<code>${e(row.claim_id)}</code><br><small class="muted">Line ${e(row.line_id)}</small>`,
      e(row.service_date) || "—", `<code>${e(row.code)}</code>`, n(row.units), e(row.modifiers) || "—",
      badge(statusName(row.status), row.status === "REVIEW" || row.status === "NO_VERSION" ? "warn" : row.status === "INVALID" ? "bad" : "ok"),
      related.length ? `<details><summary>${related.length} ${related.length === 1 ? "finding" : "findings"}</summary>${explainHtml}</details>` : "—",
    ]);
  }).join("");
  const batchOptions = ctx.state.batches.map(batch => `<option value="${e(batch.id)}" ${batch.id === b.id ? "selected" : ""}>${e(batch.name)} · g${batch.generation}</option>`).join("");
  const statuses = Object.keys(statusLabels).map(value => `<option value="${value}" ${ctx.status === value ? "selected" : ""}>${e(statusName(value))}</option>`).join("");
  const filters = `<form class="toolbar" id="f-claims">
    <label class="grow">Batch<select id="claims-batch">${batchOptions}</select></label>
    <label class="grow">Search<input id="q-claims" maxlength="100" value="${e(ctx.query)}" placeholder="${e(label("Claim ID, provider or code"))}"></label>
    <label>Status<select id="s-claims"><option value="">All outcomes</option>${statuses}</select></label>
    <button>Filter</button>
  </form>`;
  const maxPage = Math.max(0, Math.ceil(out.total / out.page_size) - 1);
  const pagination = pager("c", Math.min(ctx.page, maxPage), maxPage + 1, out.total, out.page_size);
  const downloads = `<details class="compact-menu"><summary class="menu-button">${icon("download")}${e(label("Export"))}</summary><div class="menu-panel">${["findings", "lines"].map(kind =>
    `<a class="button secondary" data-download="claims-${kind}.csv" href="/api/export?${e(qs({ batch:b.id, kind }))}">${e(label(kind === "findings" ? "Findings CSV" : "Line outcomes CSV"))}</a>`).join("")}</div></details>`;
  return titleBar("Claim explorer", "Filter claim lines and trace each finding to its rule and service date.",
    downloads, contextLine("claims", batchContext(b)))
    + panel("Claim lines", "", filters + (rows ? tbl(["Claim / Line", "Service date", "Code", "Units", "Modifiers", "Outcome", "Finding details"], rows, "Claim lines") : empty("No matching lines.")) + pagination);
}

function pager(prefix, page, pages, total, size) {
  const first = total ? page * size + 1 : 0;
  const last = Math.min(total, (page + 1) * size);
  return `<div class="pagination"><span>${n(first)}–${n(last)} / ${n(total)}</span><div class="row">
    ${btn("Previous", prefix + "-prev", page === 0 ? "disabled" : "", true)}
    ${btn("Next", prefix + "-next", page + 1 >= pages ? "disabled" : "", true)}</div></div>`;
}

function viewClaimsValidate() {
  const b = currentBatch();
  const maxL = ctx.state.max_lines;
  const fixtureCount = [240, 1000, 10000].filter(count => count <= maxL);
  const fixtureEnabled = ctx.state.profile === "demo" && fixtureCount.length > 0;
  const fixture = fixtureEnabled ? `<div class="row"><label>Lines<select id="fx-lines">${fixtureCount.map(count =>
    `<option value="${count}">${n(count)}</option>`).join("")}</select></label>${btn("Validate fixture", "run-fixture", "data-write")}</div>`
    : empty("Fixture validation is available in the demo profile.");
  const uploads = panel("Upload a claims CSV", "Use synthetic claim data and include complete encounters.",
    `<form id="f-upload" class="flow" data-write><label>Claims CSV<input id="csv-file" type="file" accept=".csv,text/csv" required></label>
    <div><button>${e(label("Validate CSV"))}</button></div></form>
    <details class="panel-disclosure"><summary>${e(label("CSV requirements"))}</summary><p class="muted"><code>claim_id, line_id, provider_id, beneficiary_id, service_date, code, units</code></p></details>`);
  const replays = b
    ? `<div class="row center"><span class="source-label">${e(b.name)} · g${b.generation}</span>${btn("Replay original generation", "batch-replay", "data-write", true)}</div>`
    : empty("Validate a batch before replaying it.");
  return titleBar("Validate claims", "Validate an upload or reproduce an earlier run with its original rules.")
    + `<div class="grid">${uploads}${panel("Synthetic fixture", "", fixture)}</div>`
    + panel("Historical replay", "", replays + (ctx.state.carrier ? `<div class="row">${btn("Run prepared Carrier cohort", "run-carrier", "data-write", true)}</div>` : ""));
}

const exampleDraft = "Flag A1002 above 1 units per line from 2026-10-01 through 2027-03-31";
async function viewClaimsStudio() {
  const st = await api("/api/studio");
  const providers = ctx.state.providers || {};
  const options = [
    ["offline", "Offline templates"], ["auto", "Automatic provider selection"],
    ["groq", "Groq"], ["gemini", "Gemini"],
  ].map(([value,name]) => `<option value="${value}" ${value === (ctx.draftMode || "offline") ? "selected" : ""}>${e(label(name))}${
    providers[value] && value !== "offline" ? ` · ${e(providers[value].configured ? providers[value].model : label("offline fallback"))}` : ""
  }</option>`).join("");
  const r = ctx.draft && st.rules.find(x => x.id === ctx.draft.id && x.revision === ctx.draft.revision);
  if (r) ctx.draft = r;
  const compose = panel("Draft a rule", "Enter a policy instruction. Keep claim identifiers and confidential data out of the prompt.",
    `<form class="flow" id="f-draft" data-write>
      <label>Policy instruction<textarea id="d-prompt" maxlength="400" required>${e(ctx.draftPrompt || "")}</textarea></label>
      <div class="row center">${btn("Use example", "draft-example", "", true)}</div>
      <div class="row"><label class="grow">Provider<select id="d-mode">${options}</select></label>
      <label class="grow">Author<input id="d-actor" value="${e(ctx.draftActor || "Analyst")}" maxlength="80" required></label>
      <button>Create draft</button></div></form>`);
  const review = r ? `<div class="flow">
    <div class="row center">${badge(r.state, r.state === "active" ? "ok" : "info")}<code>${e(r.id)} · r${r.revision}</code></div>
    <p class="muted">${e(label("Draft origin"))} · ${e(r.origin || "local")}</p><p data-source-text>${e(r.description)}</p>
    <div class="row">${btn("Simulate", "d-sim", r.state !== "draft" || !currentBatch() ? "disabled data-write" : "data-write")}
      ${btn("Explain policy", "d-exp", "data-write", true)}</div>
    ${ctx.explanation ? `<div class="evidence-answer"><strong>${e(label("Explanation"))} · ${e(ctx.explanation.origin)}</strong><p data-source-text>${e(ctx.explanation.explanation)}</p></div>` : ""}
    ${ctx.impact ? `<div class="callout"><strong>${e(label("Rule-engine simulation"))}</strong><p>${n(ctx.impact.edits_added)} ${e(label("added"))} · ${n(ctx.impact.edits_removed)} ${e(label("removed"))} · ${n(ctx.impact.conflicts.length)} ${e(label("conflicts"))}</p></div>` : ""}
    ${r.state === "draft" ? `<div class="row"><label class="checkbox"><input id="d-confirm" type="checkbox" data-write>Approve activation</label>${btn("Activate", "d-approve", "data-write", true)}</div>` : ""}
  </div>` : empty("Create or open a draft rule.");
  const rows = st.rules.map(x => tr([`<code>${e(x.id)}</code>`, x.revision, e(x.kind), `<code>${e(x.code)}</code>`,
    e(x.origin), badge(x.state, x.state === "active" ? "ok" : "info"), btn("View draft", "d-open", `data-id="${e(x.id)}" data-rev="${x.revision}"`, true)])).join("");
  return titleBar("Rule Studio", "AI or offline templates propose rules. Simulation and approval take place in the local rule engine.")
    + `<div class="grid equal">${compose}${panel("Review the draft", "", review)}</div>`
    + panel("Rule revisions", "", rows ? tbl(["Rule ID", "Revision", "Type", "Code", "Origin", "State", ""], rows, "Rule revisions") : empty("No drafts yet."));
}

function viewClaimsRegistry() {
  const versions = ctx.state.versions;
  const first = ctx.compareFrom ?? versions[0]?.quarter;
  const second = ctx.compareTo ?? versions.at(-1)?.quarter;
  const options = selected => versions.map(v => `<option value="${e(v.quarter)}" ${selected === v.quarter ? "selected" : ""}>${e(v.quarter)}</option>`).join("");
  const rows = versions.map(v => tr([`<strong>${e(v.quarter)}</strong>`, e(v.version), n(v.active_ptp_intervals), n(v.mue_rows)])).join("");
  const results = ctx.compare ? Object.entries(ctx.compare).map(([type, differences]) => `<details class="panel-disclosure">
    <summary>${e(type)} · ${Object.entries(differences).map(([change, {count}]) => `${n(count)} ${e(change)}`).join(" · ")}</summary>
    <pre>${e(JSON.stringify(differences, null, 2))}</pre></details>`).join("") : "";
  return titleBar("Rule registry", "Inspect loaded quarterly tables and compare their active edits.",
    actionLink("#claims-reload", "Snapshot updates", "tools"))
    + panel("Published quarters", "", rows ? tbl(["Quarter", "Release", "PTP intervals", "MUE rules"], rows, "Published quarters") : empty("No rule snapshots are loaded."))
    + panel("Compare quarters", "", `<form id="f-cmp" class="toolbar">
      <label>From<select id="cmp-a" ${versions.length < 2 ? "disabled" : ""}>${options(first)}</select></label>
      <label>To<select id="cmp-b" ${versions.length < 2 ? "disabled" : ""}>${options(second)}</select></label>
      <button ${versions.length < 2 ? "disabled" : ""}>Compare</button></form><div class="flow">${results}</div>`);
}

function viewClaimsReload() {
  const options = [...(ctx.state.next_fixture ? [["fixture-next", "Synthetic fixture 2027Q2"]] : []), ...ctx.state.bundles.map(x => [x, x])];
  const rows = ctx.state.reloads.map(r => tr([r.generation, e(r.action), badge(r.status, r.status === "published" ? "ok" : "warn"), e(r.quarter || "—"), e(r.actor), e(dt(r.time))])).join("");
  return titleBar("Snapshot updates", "Publish a prepared bundle or roll back. In-flight batches keep their original generation.",
    actionLink("#claims-registry", "Rule registry"), contextLine("shield", `${label("Active generation")} · g${ctx.state.generation}`))
    + panel("Publish a snapshot", "", `<div class="row"><label class="grow">Bundle<select id="rl-bundle" data-write ${options.length ? "" : "disabled"}>${
      options.length ? options.map(([k,v]) => `<option value="${e(k)}">${e(v)}</option>`).join("") : `<option value="">${e(label("No prepared bundles"))}</option>`
    }</select></label>${btn("Publish snapshot", "rl-pub", options.length ? "data-write" : "disabled data-write")}${
      btn("Rollback", "rl-back", ctx.state.generation > 1 ? "data-write" : "disabled data-write", true)}</div>`)
    + panel("Publication history", "", rows ? tbl(["Generation", "Action", "Status", "Quarter", "Actor", "Time"], rows, "Publication history") : empty("No publication events."));
}

function viewClaimsBench() {
  const s = ctx.state;
  const b = s.benchmark;
  const running = s.benchmark_status?.state === "running";
  const run = s.can_modify ? `<div class="toolbar">
    <label>Fixture lines<select id="bench-size" ${running ? "disabled" : ""}>
      <option value="20000">20,000</option><option value="100000">100,000</option>${ctx.platform.mode === "local" ? '<option value="1000000">1,000,000</option>' : ""}
    </select></label>${btn("Run benchmark", "bench-run", running ? "disabled" : "")}
    ${running ? `<span role="status">${e(label("Benchmark running…"))}</span>` : ""}
  </div>` : "";
  const results = b ? [
    ["Engine only", b.engine_only], ["End-to-end CSV", b.end_to_end], ["Concurrent reload workload", b.concurrent_reload],
  ].map(([name,row]) => tr([e(label(name)), `${f(row.seconds)} s`, n(Math.round(row.lines_per_second))])).join("") : "";
  const suites = [s.accuracy, s.accuracy_extended].filter(Boolean);
  const accuracy = suites.flatMap(suite => Object.entries(suite.by_category || {}).filter(([,result]) => result.precision != null)
    .map(([category,m]) => tr([n(suite.lines), e(category), pct(m.precision), pct(m.recall), pct(m.f1), n(m.false_positives), n(m.false_negatives)]))).join("");
  const alert = s.benchmark_status?.state === "failed" ? `<p class="callout error" role="alert">${e(s.benchmark_status.error || label("Benchmark failed."))}</p>` : "";
  return titleBar("Performance evidence", "Measured fixture throughput and independently labeled fixture accuracy.",
    b ? `<a class="button secondary" data-download="benchmark.json" href="/api/benchmark">${icon("download")}${e(label("Benchmark JSON"))}</a>` : "")
    + panel("Fixture benchmark", b?.rule_scope || "", run + alert + (results
      ? `<p class="source-label">${n(b.lines)} ${e(label("fixture lines"))} · ${e(dt(b.timestamp))}</p>${tbl(["Workload", "Elapsed", "Lines per second"], results, "Fixture benchmark")}`
      : empty("No measured benchmark is available.")) + (b
      ? `<p class="muted">${e(label("Dropped claim lines"))}: ${n(b.concurrent_reload.dropped_lines)} · ${e(label("Duplicate claim lines"))}: ${n(b.concurrent_reload.duplicate_lines)}</p>` : ""))
    + panel("Fixture accuracy", "PTP and MUE fixture results have separate denominators from official corpus evaluation.",
      accuracy ? tbl(["Fixture lines", "Rule type", "Precision", "Recall", "F1", "False positives", "False negatives"], accuracy, "Fixture accuracy") : empty("No fixture accuracy evidence is available."));
}

function viewClaimsSources() {
  const s = ctx.state;
  const old = s.cms_full;
  const url = value => typeof value === "string" && value.startsWith("https://") ? value : "";
  const external = (name, key) => url(s.sources?.[key]) ?
    `<a href="${e(url(s.sources[key]))}" target="_blank" rel="noopener">${e(name)}</a>` : e(name);
  const rows = [
    tr([external("CMS practitioner MUE", "MUE archive"), e(label("Historical verification")), e("2026Q4 · 2027Q1")]),
    tr([external("CMS DE-SynPUF Carrier Sample 1A", "DE-SynPUF"), e(label(old ? "Historical MUE evaluation" : "No local evidence")), old ? `${n(old.lines)} ${e(label("normalized synthetic lines"))}` : "—"]),
    tr([external("CMS practitioner PTP", "PTP"), badge(label("Licensed archives pending"), "warn"), e(label("8 practitioner files"))]),
  ].join("");
  return titleBar("Data sources", "Source provenance and licensing for historical verification.")
    + panel("Claims datasets", "", tbl(["Source", "Verification state", "Scope"], rows, "Claims datasets"))
    + panel("Workspace data", "", `<div class="flow">
      <p>${e(label("Policy and Risk workspaces start with synthetic fixtures. Operator uploads retain their own provenance."))}</p>
      ${moreLink("#claims-bench", "Performance evidence")}
    </div>`);
}

async function viewPolicy() {
  const data = await api("/api/policy/list" + (ctx.policyTab === "library" && ctx.policyQuery ? "?" + qs({ q:ctx.policyQuery }) : ""));
  ctx.policyData = data;
  const services = data.services;
  const service = services.includes(ctx.policyService) ? ctx.policyService : services[0] || "";
  ctx.policyService = service;
  const comparison = ctx.policyTab === "comparison" && service
    ? await api("/api/policy/compare?" + qs({service})) : null;
  ctx.policyComp = comparison;
  const serviceOptions = (selected) => services.map(svc => `<option value="${e(svc)}" ${svc === selected ? "selected" : ""}>${e(svc)}</option>`).join("");
  const sourceButton = (id, ref) => btn(ref || "View source", "policy-source", `data-id="${e(id)}"`, true);
  const rows = comparison?.policies.map(p => tr([
    `<strong>${e(p.payer)}</strong>${p.is_baseline ? `<small class="muted">${e(label("Reference"))}</small>` : ""}`,
    e(label(p.coverage_decision)),
    e(label(p.prior_auth_required === null ? "Unclear" : p.prior_auth_required ? "Required" : "Not required")),
    e(p.frequency_limit || "—"), e(p.effective_date || "—"),
    p.variations.length ? e(p.variations.join(" · ")) : "—", sourceButton(p.id, p.source_section),
  ])).join("");
  const library = data.policies.map(p => tr([
    `<strong>${e(p.title)}</strong><small class="muted">${e(p.payer)}</small>`, e(p.service), e(p.version),
    e(sourceName(p.provenance)), sourceButton(p.id),
  ])).join("");
  const controls = `<div class="toolbar"><label>Select service<select id="pol-cmp-svc" ${service ? "" : "disabled"}>${serviceOptions(service)}</select></label>
    ${comparison?.baseline_payer ? `<span class="count">${e(label("Reference"))} · ${e(comparison.baseline_payer)} · ${e(sourceName(comparison.baseline_provenance))}</span>` : ""}</div>`;
  const comparePanel = panel("Compare coverage", "Compare policy documents for one service against a named reference.", controls +
    (rows ? tbl(["Payer", "Decision", "Prior authorization", "Frequency", "Effective", "Variation", "Source"], rows, "Compare coverage")
      : empty("No policies for this service.")));
  const libraryPanel = panel("Document library", "", `<form id="f-pol-filter" class="toolbar">
    <label class="grow">Search<input id="pol-filter" maxlength="100" value="${e(ctx.policyQuery)}" placeholder="${e(label("Payer, service or document title"))}"></label><button>Filter</button></form>`
    + (library ? tbl(["Document", "Service", "Version", "Provenance", "Source"], library, "Document library")
      : empty("No policy documents match your search.")));
  const answer = ctx.policyAnswer;
  const live = answer && /^(Gemini|Groq) /.test(answer.origin);
  const answerPanel = answer ? `<div class="evidence-answer">
    <strong>${e(label(live ? "AI-assisted answer" : "Source excerpts"))}</strong>
    <small class="muted"> · ${e(answer.origin)}</small><p data-source-text>${e(answer.answer)}</p>
    ${answer.citations.length ? `<ul>${answer.citations.map(c =>
      `<li>${sourceButton(c.policy_id, `${c.payer} · ${c.ref} · v${c.version}`)}</li>`).join("")}</ul>` : ""}
  </div>` : "";
  const tools = ctx.policyTools === "ask"
    ? panel("Ask about a policy", "Offline retrieval returns source excerpts. Optional AI answers are labeled with the provider.",
      `<form id="f-pol-ask" class="flow" data-write><label>Question<input id="pol-q" required maxlength="300" placeholder="${e(label("Does this service require prior authorization?"))}"></label>
      <div class="row"><label class="grow">Service<select id="pol-ask-svc"><option value="">All services</option>${serviceOptions(ctx.askService || service)}</select></label>
      <label>Mode<select id="pol-mode">${[["offline","Offline retrieval"],["auto","Automatic provider selection"],["groq","Groq"],["gemini","Gemini"]]
        .map(([value, name]) => `<option value="${value}" ${value === (ctx.policyMode || "offline") ? "selected" : ""}>${e(label(name))}</option>`).join("")}</select></label><button>${e(t("btn_ask"))}</button></div>
      </form>` + answerPanel)
    : ctx.policyTools === "upload" ? panel("Add policy document", "PDF, HTML, Markdown or plain text, up to 10 MiB. Use public source documents.",
      `<form id="f-pol-up" class="flow" data-write><label>File<input id="pol-file" type="file" accept=".pdf,.txt,.md,.html,.htm" required></label>
      <div class="row"><label class="grow">Payer<input id="pol-payer" required maxlength="80"></label>
      <label class="grow">Service<input id="pol-svc-in" required maxlength="80"></label>
      <label>Version<input id="pol-version" value="1.0" maxlength="20" required></label><button>${e(label("Add document"))}</button></div></form>`)
    : "";
  const detail = ctx.policyDetail;
  const source = detail ? panel("Document source", detail.title, `<div class="flow">
    <p>${e(detail.payer)} · v${e(detail.version)} · ${e(sourceName(detail.provenance))}</p>
    <code>SHA-256: ${e(detail.sha256)}</code>
    ${(detail.chunks || []).map(chunk => `<details class="panel-disclosure"><summary>${e(chunk.ref)}</summary><p data-source-text>${e(chunk.text)}</p></details>`).join("")}</div>`,
    btn("Close source", "policy-close", "", true)) : "";
  const tabs = `<div class="segment" role="group" aria-label="${e(label("Policy views"))}">
    ${btn("Comparison", "policy-tab", `data-view="comparison" aria-pressed="${ctx.policyTab === "comparison"}"`, true)}
    ${btn("Document library", "policy-tab", `data-view="library" aria-pressed="${ctx.policyTab === "library"}"`, true)}
  </div>`;
  const actions = ctx.state.can_modify
    ? btn("Ask about a policy", "policy-tool", `data-view="ask" aria-expanded="${ctx.policyTools === "ask"}"`, true)
      + btn("Add document", "policy-tool", `data-view="upload" aria-expanded="${ctx.policyTools === "upload"}"`)
    : "";
  return titleBar("Policy Intelligence", "Compare coverage, inspect source passages and look up policy requirements.", actions,
    data.summary.uploaded_count === 0 ? contextLine("policy", "Synthetic demonstration policies") : "")
    + tabs + source + (ctx.policyTab === "library" ? libraryPanel : comparePanel) + tools;
}

// Rate cohorts and anomaly review
const dollars = amount => amount == null ? "—" : new Intl.NumberFormat(ctx.lang,
  { style:"currency", currency:"USD", maximumFractionDigits:0 }).format(amount);

function drgChartSvg(drgs) {
  if (!drgs.length) return empty("No comparable case rates.");
  const visible = drgs.slice(0, 8);
  const high = Math.max(1, ...visible.flatMap(d => [d.max_usd, d.medicare_benchmark_usd || 0]));
  const magnitude = 10 ** Math.floor(Math.log10(high / 4));
  const step = Math.ceil(high / (4 * magnitude)) * magnitude;
  const width = 800, left = 100, right = 98, plotWidth = width - left - right;
  const height = 41 + visible.length * 31;
  const at = value => left + Number(value) / (step * 4) * plotWidth;
  const grid = Array.from({length:5}, (_, i) => `<g>
    <line class="plot-grid" x1="${at(i*step)}" x2="${at(i*step)}" y1="6" y2="${height - 31}"/>
    <text x="${at(i*step)}" y="${height-12}" text-anchor="middle" font-size="11" fill="currentColor">${e(dollars(i*step))}</text></g>`).join("");
  const marks = visible.map((d,i) => {
    const y = i * 31 + 19;
    const cohort = `DRG ${d.ms_drg}${d.cohort ? ` · ${d.cohort}` : ""}`;
    return `<g><title>${e(cohort)} · ${e(dollars(d.median_usd))} ${e(label("median"))}</title>
      <text x="3" y="${y+4}" font-size="13" font-weight="600" fill="currentColor">DRG ${e(d.ms_drg)}</text>
      <line class="plot-range" x1="${at(d.min_usd)}" x2="${at(d.max_usd)}" y1="${y}" y2="${y}" stroke-width="1.5"/>
      <rect class="plot-iqr" x="${at(d.q1_usd)}" y="${y-5}" width="${Math.max(1,at(d.q3_usd)-at(d.q1_usd))}" height="10" rx="2"/>
      ${d.medicare_benchmark_usd ? `<line class="plot-reference" x1="${at(d.medicare_benchmark_usd)}" x2="${at(d.medicare_benchmark_usd)}" y1="${y-12}" y2="${y+12}" stroke-width="2" stroke-dasharray="3 2"/>` : ""}
      <circle class="plot-median" cx="${at(d.median_usd)}" cy="${y}" r="3.5"/>
      <text x="${width-right+20}" y="${y+4}" font-size="12" fill="currentColor">${e(dollars(d.median_usd))}</text></g>`;
  }).join("");
  const reference = visible.some(d => d.medicare_benchmark_usd);
  const values = visible.map(d => tr([e(d.ms_drg), e(d.cohort || "—"), n(d.hospitals), e(dollars(d.min_usd)),
    e(dollars(d.q1_usd)), e(dollars(d.median_usd)), e(dollars(d.q3_usd)), e(dollars(d.max_usd))])).join("");
  return `<div class="chart-frame" tabindex="0" role="region" aria-label="${e(label("Case-rate distribution"))}">
    <svg class="chart-svg" viewBox="0 0 ${width} ${height}" role="img" aria-label="${e(label("Case-rate ranges and medians by DRG"))}">${grid}${marks}</svg>
    </div><div class="plot-legend"><span class="plot-key"><span class="swatch neutral" aria-hidden="true"></span>${e(label("Min–max"))}</span>
    <span class="plot-key"><span class="swatch" aria-hidden="true"></span>${e(label("Middle 50%"))}</span>
    <span class="plot-key"><strong>●</strong>${e(label("Median"))}</span>
    ${reference ? `<span class="plot-key"><span class="swatch alt" aria-hidden="true"></span>${e(label("Synthetic reference"))}</span>` : ""}</div>
    ${drgs.length > visible.length ? `<p class="muted">${e(label("Showing the first eight cohorts."))}</p>` : ""}
    <details class="panel-disclosure"><summary>${e(label("Chart values"))}</summary>${tbl(["DRG", "Cohort", "Hospitals", "Min", "Q1", "Median", "Q3", "Max"], values, "Chart values")}</details>`;
}

const listPage = (rows, selected, limit = 10) => {
  const pages = Math.max(1, Math.ceil(rows.length / limit));
  const page = Math.max(0, Math.min(selected, pages - 1));
  return {page, pages, limit, items:rows.slice(page * limit, (page + 1)*limit)};
};
async function viewRisk() {
  const r = await api("/api/risk/summary");
  ctx.riskData = r;
  const query = ctx.riskQuery.trim().toLowerCase();
  const findings = r.findings.filter(x =>
    (!ctx.riskCategory || x.category === ctx.riskCategory) &&
    (!query || [x.hospital_name,x.ms_drg,x.cohort].some(value => String(value || "").toLowerCase().includes(query))));
  const slice = listPage(findings, ctx.riskPage);
  ctx.riskPage = slice.page;
  const rows = slice.items.map(x => tr([
    `<strong>${e(x.hospital_name)}</strong><small>DRG ${e(x.ms_drg)}${x.cohort ? ` · ${e(x.cohort)}` : ""}</small>`,
    e(label(x.category === "DATA_QUALITY" ? "Data quality" : "Rate anomaly")),
    e(dollars(x.rate_usd)), e(dollars(x.peer_median_usd)), badge(label(x.priority), x.priority === "High" ? "warn" : "info"),
    `<details><summary>${e(label("View reason"))}</summary><div class="explain" data-source-text>${e(x.reason)}</div></details>`,
  ])).join("");
  const exportLink = `<a class="button secondary" data-download="risk-findings.csv" href="/api/risk/export">${icon("download")}${e(label("Export findings"))}</a>`;
  const upload = ctx.state.can_modify && ctx.riskUpload ? panel("Load rate data", "",
      `
      <form id="f-risk-up" class="flow" data-write><p class="muted">${e(label("Upload normalized CSV or JSON with hospital_name, ms_drg and rate_usd."))}</p>
      <label>File<input id="risk-file" type="file" accept=".csv,.json" required></label><div class="row"><button>${e(label("Analyze rates"))}</button>${btn("Restore synthetic data", "risk-reset", "data-write", true)}</div></form>`) : "";
  const controls = exportLink + (ctx.state.can_modify
    ? btn("Load rate data", "risk-upload", `aria-expanded="${ctx.riskUpload}"`) : "");
  const toolbar = `<form id="f-risk-filter" class="toolbar"><label class="grow">Search<input id="risk-query" maxlength="100" value="${e(ctx.riskQuery)}" placeholder="${e(label("Hospital name or DRG"))}"></label>
    <label>Category<select id="risk-category">${[["","All categories"],["STATISTICAL_ANOMALY","Rate anomaly"],["DATA_QUALITY","Data quality"]]
      .map(([value,name]) => `<option value="${value}" ${value === ctx.riskCategory ? "selected" : ""}>${e(label(name))}</option>`).join("")}</select></label><button>Filter</button></form>`;
  const provenance = sourceName(r.dataset?.provenance);
  return titleBar("Risk & Anomalies", "Review rate outliers and data-quality flags across comparable case rates.", controls, contextLine("risk", provenance))
    + upload
    + `<section class="stats">${card("Rates analyzed", n(r.rows_total), provenance, "risk")}
      ${card("Comparable case rates", n(r.comparable_rows), "", "claims")}
      ${card("Rate anomalies", n(r.findings.filter(finding => finding.category === "STATISTICAL_ANOMALY").length), label("Require review"), "audit")}
      ${card("Data-quality flags", n(r.data_quality_issues), label("Excluded from comparison"), "shield")}
    </section>`
    + panel("Case-rate distribution", "Peer cohorts are grouped by MS-DRG, payer and plan when available.", drgChartSvg(r.drgs))
    + panel("Findings", "Statistical signals and data-quality flags require human review.", toolbar
      + (rows ? tbl(["Hospital / DRG", "Category", "Rate", "Peer median", "Priority", "Evidence"], rows, "Rate findings")
        : empty("No findings match your filters."))
      + pager("risk", slice.page, slice.pages, findings.length, slice.limit))
    + (r.synthetic_validation?.has_ground_truth
      ? `<details class="panel-disclosure"><summary>${e(label("Synthetic validation evidence"))}</summary>
        <p>${e(label("Precision"))} ${pct(r.synthetic_validation.precision)} · ${e(label("Recall"))} ${pct(r.synthetic_validation.recall)} · F1 ${pct(r.synthetic_validation.f1)}</p></details>` : "");
}

const reviewDispositions = ["Unreviewed", "Confirmed Issue", "False Positive", "Insufficient Documentation", "Needs Policy Clarification"];
async function viewAudit() {
  const [q, fb] = await Promise.all([
    api("/api/audit/queue?" + qs({
      module: ctx.auditMod, status: ctx.auditStatus, disposition: ctx.auditDisp,
      q: ctx.auditQuery, sort: ctx.auditSort, page: ctx.auditPage, page_size: 25,
    })),
    api("/api/audit/feedback"),
  ]);
  ctx.auditData = q;
  ctx.auditPage = q.page || 0;
  const focused = ctx.auditFocus;
  ctx.auditFocus = null;
  const rows = q.items.map(i => {
    const review = ctx.state.can_modify ? `<details><summary>${e(label("Review finding"))}</summary><div class="explain flow" data-audit-edit>
      <label>Status<select data-st="${e(i.item_id)}">${reviewStatuses.map(s =>
        `<option value="${e(s)}" ${s === i.status ? "selected" : ""}>${e(statusName(s))}</option>`).join("")}</select></label>
      <label>Disposition<select data-dp="${e(i.item_id)}">${reviewDispositions.map(d =>
        `<option value="${e(d)}" ${d === (i.disposition || "Unreviewed") ? "selected" : ""}>${e(d)}</option>`).join("")}</select></label>
      <label>Assignee<input data-as="${e(i.item_id)}" value="${e(i.assignee || "")}" maxlength="80" placeholder="Analyst name"></label>
      <label>Reviewer note<input data-cm="${e(i.item_id)}" value="${e(i.comment || "")}" maxlength="600"></label>
      ${btn("Save", "aud-save", `data-id="${e(i.item_id)}" data-mod="${e(i.module)}" data-write`)} </div></details>` : "";
    const dispBadge = i.disposition && i.disposition !== "Unreviewed"
      ? ` ${badge(i.disposition, i.disposition === "False Positive" ? "warn" : i.disposition === "Confirmed Issue" ? "ok" : "info")}` : "";
    const assigneeLine = i.assignee ? ` · ${e(i.assignee)}` : "";
    return tr([
      `<strong>${e(i.title)}</strong><small>${e(label(moduleNames[i.module] || i.module))} · <code>${e(i.item_id)}</code>${assigneeLine}</small>
      <details ${focused === i.item_id ? "open" : ""}><summary>${e(label("View evidence"))}</summary><div class="explain" data-source-text>${e(i.summary)}<small>${e(i.source)}</small></div></details>`,
      badge(`${label(i.priority_label)} · ${n(i.priority_score)}`, i.priority_label === "High" ? "warn" : "info"),
      badge(statusName(i.status), i.status === "Escalated" ? "warn" : i.status === "Resolved" ? "ok" : "") + dispBadge,
      e(sourceName(i.provenance)), ...(ctx.state.can_modify ? [review] : []),
    ]);
  }).join("");
  const fbStats = `<section class="stats">${card("Reviewed", n(fb.total_records), `${n(fb.decided_records)} decided`, "audit")
    + card("Confirmed Issues", n(fb.by_disposition?.["Confirmed Issue"] || 0), "Human-confirmed leads", "shield")
    + card("False Positives", n(fb.by_disposition?.["False Positive"] || 0), "Marked FP by analysts", "clock")
    + card("FP Rate", fb.overall_false_positive_rate == null ? "—" : pct(fb.overall_false_positive_rate), "Feedback-derived", "risk")}</section>`;
  const filter = `<div class="toolbar">
    <label>Search<input id="aud-q" value="${e(ctx.auditQuery)}" placeholder="ID, rule, claim…"></label>
    <label>Module<select id="aud-mod"><option value="">All modules</option>${Object.entries(moduleNames).map(([v,nm]) =>
      `<option value="${v}" ${ctx.auditMod === v ? "selected" : ""}>${e(label(nm))}</option>`).join("")}</select></label>
    <label>Status<select id="aud-st"><option value="">All statuses</option>${reviewStatuses.map(s =>
      `<option value="${e(s)}" ${ctx.auditStatus === s ? "selected" : ""}>${e(statusName(s))}</option>`).join("")}</select></label>
    <label>Disposition<select id="aud-dp"><option value="">All dispositions</option>${reviewDispositions.map(d =>
      `<option value="${e(d)}" ${ctx.auditDisp === d ? "selected" : ""}>${e(d)}</option>`).join("")}</select></label>
    <label>Sort<select id="aud-sort">
      <option value="priority_desc" ${ctx.auditSort === "priority_desc" ? "selected" : ""}>Priority (high → low)</option>
      <option value="priority_asc" ${ctx.auditSort === "priority_asc" ? "selected" : ""}>Priority (low → high)</option>
      <option value="updated_desc" ${ctx.auditSort === "updated_desc" ? "selected" : ""}>Recently updated</option>
      <option value="module_asc" ${ctx.auditSort === "module_asc" ? "selected" : ""}>Module</option>
    </select></label>
    ${btn("Apply", "aud-apply", "", true)}
    <span class="count">${n(q.total)} ${e(label("matching findings"))}</span>
  </div>`;
  const prioPanel = ctx.state.can_modify && q.priority_weights ? `<details class="panel-disclosure"><summary>${e(label("Priority weights configuration"))}</summary>
    <div class="explain flow" data-prio-form>
      <div class="grid">${Object.entries(q.priority_weights).map(([k,v]) =>
        `<label>${e(k)}<input type="number" min="0" max="100" data-pw="${e(k)}" value="${n(v)}"></label>`).join("")}</div>
      ${btn("Save priority weights", "aud-prio-save", "data-write")}
    </div></details>` : "";
  const exports = `<details class="compact-menu"><summary class="menu-button">${icon("download")}${e(label("Export queue"))}</summary><div class="menu-panel">
    <a class="button secondary" data-download="unified-audit.csv" href="/api/audit/export">${e(t("btn_export_csv"))}</a>
    <a class="button secondary" data-download="analyst-feedback.csv" href="/api/audit/export?mode=feedback">Feedback CSV</a>
    <a class="button secondary" data-report href="/api/audit/report" target="_blank" rel="noopener">${e(t("btn_print"))}</a></div></details>`;
  return titleBar("Audit & Compliance", "Review, assign, and record human dispositions across Claims, Patterns, Policy and Risk.", exports)
    + fbStats
    + panel("Review queue", "Priority is a configurable heuristic — never a fraud probability.", filter + (rows
      ? tbl(["Finding", "Priority", "Status / Disposition", "Provenance", ...(ctx.state.can_modify ? ["Action"] : [])], rows, "Review queue")
      : empty("No items match the current filter.")) + pager("audit", q.page || 0, Math.max(1, q.total_pages || 1), q.total, q.page_size || 25) + prioPanel);
}

function renderTour() {
  const tour = document.getElementById("tour-overlay");
  const step = tourSteps[ctx.tourIdx];
  tour.hidden = !step;
  if (!step) return;
  const copy = window.VN_TOUR_COPY?.[ctx.tourIdx]?.[ctx.lang] || step.text;
  tour.innerHTML = `<small class="muted">${e(t("tour_title"))} · ${ctx.tourIdx + 1} / ${tourSteps.length}</small>
    <h3>${e(label(routeNames.get(step.route)))}</h3><p class="muted">${e(copy)}</p>
    <div class="row">${btn(t("tour_prev"), "tour-prev", ctx.tourIdx === 0 ? "disabled" : "", true)}
    ${btn(t("tour_close"), "tour-close", "", true)}
    ${btn(t("tour_next"), "tour-next", ctx.tourIdx === tourSteps.length - 1 ? "disabled" : "")}</div>`;
}

async function viewClaimsPatterns() {
  const b = currentBatch();
  if (!b) return titleBar("Cross-claim patterns", "No claims batch loaded yet.") + empty("Run a batch to analyze cross-claim patterns.");
  const [rep, linkRes] = await Promise.all([
    api("/api/patterns/analyze?" + qs({ batch: b.id })),
    api("/api/claims/policy-links?" + qs({ batch: b.id })),
  ]);
  const linkByFid = new Map((linkRes.links || []).map(l => [l.finding_id, l]));
  const stats = `<section class="stats">${card("Lines analyzed", n(rep.lines_analyzed), sourceName(rep.provenance), "claims")
    + card("Pattern indicators", n(rep.total_findings), "Review leads only", "risk")
    + card("Exact / Near Dupes", n((rep.by_pattern?.EXACT_DUPLICATE || 0) + (rep.by_pattern?.NEAR_DUPLICATE || 0)), "Across distinct claim IDs", "shield")
    + card("Split / Frequency", n((rep.by_pattern?.SPLIT_BILLING || 0) + (rep.by_pattern?.ROLLING_FREQUENCY || 0)), "Multi-day windows", "clock")}</section>`;
  const rows = (rep.findings || []).slice(0, 60).map(pf => {
    const lnk = linkByFid.get(pf.finding_id);
    const polHtml = lnk?.linked
      ? `${badge(lnk.policy_title || lnk.policy_id, "info")}<small>v${e(lnk.policy_version || "")} · eff ${e(lnk.effective_date || "")}</small>`
      : `<small class="muted">Unverified indicator — no matching policy</small>`;
    const auditHref = `<a class="text-link" data-audit-module="claims" data-audit-item="${e(pf.finding_id)}" href="#audit">Review in queue${icon("arrow")}</a>`;
    return tr([
      `<strong>${e(pf.pattern_type)}</strong><small>${e(pf.code)} · ${e(pf.provider_id)} · ${e(pf.beneficiary_id)}</small>
       <details><summary>Evidence &amp; legitimate explanations</summary><div class="explain" data-source-text>
         <p>${e(pf.supporting_evidence)}</p>
         <small><strong>Related claims:</strong> ${e((pf.related_claim_ids || []).join(", ") || "Cohort-level")}</small><br>
         <small><strong>Legitimate explanations:</strong> ${e((pf.legitimate_explanations || []).join(" · "))}</small><br>
         <small><strong>Action:</strong> ${e(pf.recommended_action)}</small>
       </div></details>`,
      badge(pf.severity, pf.severity === "High" ? "warn" : "info"),
      polHtml,
      auditHref,
    ]);
  }).join("");
  const exp = `<a class="button secondary" data-download="patterns-${e(b.id)}.csv" href="/api/patterns/export?${qs({ batch: b.id })}">${icon("download")}${e(t("btn_export_csv"))}</a>`;
  return titleBar("Cross-claim patterns", "Deterministic review indicators across distinct claims — never proof of fraud or automatic denials.", exp, claimNav("claims-patterns"))
    + stats
    + panel("Pattern indicators", `${n(rep.total_findings)} indicators for batch ${b.name}`,
      rows ? tbl(["Pattern & Evidence", "Severity", "Linked Policy", "Action"], rows, "Cross-claim patterns")
           : empty("No cross-claim patterns detected in this batch."));
}

const views = {
  home: viewHome, "claims-overview": viewClaimsOverview, "claims-explorer": viewClaimsExplorer,
  "claims-patterns": viewClaimsPatterns,
  "claims-validate": viewClaimsValidate, "claims-studio": viewClaimsStudio,
  "claims-registry": viewClaimsRegistry, "claims-reload": viewClaimsReload,
  "claims-bench": viewClaimsBench, "claims-sources": viewClaimsSources,
  policy: viewPolicy, risk: viewRisk, audit: viewAudit,
};
const readOnlyMessages = new Set(["claims-validate", "claims-studio", "claims-reload"]);
function translateControls(container) {
  if (ctx.lang === "en") return;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      return node.parentElement.closest("pre,code,textarea,[data-source-text]") ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT;
    },
  });
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const value = node.textContent.trim();
    const localized = label(value);
    if (value === localized) continue;
    const option = node.parentElement.closest("option");
    if (option && !option.hasAttribute("value")) option.value = option.value;
    node.textContent = node.textContent.replace(value, localized);
  }
}

async function render({loading = false, focus = ""} = {}) {
  const key = route(), own = ++seq;
  document.documentElement.lang = ctx.lang;
  document.title = `${label(routeNames.get(key))} · VeriNexxa`;
  applyTheme();
  applyNav(key);
  renderTour();
  main.setAttribute("aria-busy", "true");
  if (loading || !ctx.state) main.innerHTML = `<div class="loading" role="status">${e(label("Loading workspace…"))}</div>`;
  try {
    if (!ctx.platform || !ctx.state) await refreshCore();
    const html = await views[key]();
    if (own !== seq) return;
    main.innerHTML = html;
    const heading = main.querySelector(".page");
    if (heading) {
      heading.insertAdjacentHTML("afterend", claimNav(key));
      if (!ctx.state.can_modify && readOnlyMessages.has(key)) {
        const tabs = main.querySelector(".claim-tabs") || heading;
        tabs.insertAdjacentHTML("afterend", `<div class="access-notice">${icon("lock")}${e(label("Read-only access. Unlock the workspace to make changes."))}</div>`);
      }
    }
    if (!ctx.state.can_modify) {
      main.querySelectorAll("form[data-write] input, form[data-write] button, form[data-write] textarea, form[data-write] select, button[data-write], input[data-write], select[data-write]")
        .forEach(control => { control.disabled = true; });
    }
    translateControls(main);
    syncAuthButton();
  } catch (err) {
    if (own === seq) main.innerHTML = `<section class="panel"><h1>${e(label("Workspace could not load"))}</h1>
      <p class="callout error" role="alert">${e(label(err.message))}</p><div class="row">${btn("Try again", "retry")}</div></section>`;
  } finally {
    if (own === seq) {
      main.setAttribute("aria-busy", "false");
      if (focus === "main") {
        const tour = tourSteps[ctx.tourIdx]?.route === key && document.querySelector("#tour-overlay button:not(:disabled)[data-act=tour-next], #tour-overlay button[data-act=tour-close]");
        (tour || main).focus({preventScroll:true});
      }
      else if (focus) document.getElementById(focus)?.focus({preventScroll:true});
    }
  }
}

const preferences = document.getElementById("preferences");
const accessInput = document.getElementById("access-token");
for (const el of document.querySelectorAll("[data-icon]")) el.innerHTML = icon(el.dataset.icon === "settings" ? "tools" : el.dataset.icon);
document.getElementById("access-cancel").addEventListener("click", () => accessDialog.close());
accessDialog.addEventListener("close", () => { accessInput.value = ""; accessError.hidden = true; });
document.getElementById("access-form").addEventListener("submit", async ev => {
  ev.preventDefault();
  const token = accessInput.value.trim();
  if (!token) return;
  const button = document.getElementById("access-submit");
  button.disabled = true;
  accessError.hidden = true;
  try {
    const response = await fetch("/api/auth/check", { headers:{"X-Admin-Token":token} });
    const result = await response.json();
    if (!response.ok || !result.authenticated) throw Error(result.error || "Invalid demo access token.");
    if (!accessDialog.open) return;
    accessDialog.close();
    resetOperatorView();
    sessionStorage.setItem("cg_admin_token", token);
    notify("Workspace unlocked.");
    await render({loading:true,focus:"main"});
  } catch (error) {
    if (accessDialog.open) { accessError.textContent = label(error.message); accessError.hidden = false; }
  } finally { button.disabled = false; }
});

const sidebar = document.getElementById("sidebar");
const navToggle = document.getElementById("nav-toggle");
const scrim = document.querySelector(".nav-scrim");
function drawer(open, returnFocus = false) {
  sidebar.classList.toggle("is-open", open);
  navToggle.setAttribute("aria-expanded", String(open));
  document.getElementById("shell").inert = open;
  document.querySelector(".skip").inert = open;
  scrim.hidden = !open;
  if (open) requestAnimationFrame(() => {
    if (sidebar.classList.contains("is-open")) document.getElementById("nav-close").focus();
  });
  else if (returnFocus) navToggle.focus();
}
navToggle.addEventListener("click", () => drawer(true));
document.getElementById("nav-close").addEventListener("click", () => drawer(false,true));
scrim.addEventListener("click", () => drawer(false,true));
sidebar.addEventListener("click", event => {
  if (event.target.closest("a[href^='#']") && sidebar.classList.contains("is-open")) {
    drawer(false);
    main.focus({preventScroll:true});
  }
});
matchMedia("(max-width: 850px)").addEventListener("change", () => drawer(false));
document.addEventListener("keydown", event => {
  if (event.key === "Escape" && sidebar.classList.contains("is-open")) { drawer(false,true); return; }
  if (event.key === "Escape" && preferences.open) {
    preferences.open = false;
    document.getElementById("preferences-toggle").focus();
  }
});
document.addEventListener("click", event => {
  if (preferences.open && !preferences.contains(event.target)) preferences.open = false;
  for (const menu of main.querySelectorAll(".compact-menu[open]")) {
    if (!menu.contains(event.target)) menu.open = false;
  }
});

document.getElementById("lang-select").value = ctx.lang;
document.getElementById("lang-select").addEventListener("change", ev => {
  ctx.lang = ev.target.value;
  localStorage.setItem("vn_lang", ctx.lang);
  render();
});
document.getElementById("theme-toggle").addEventListener("click", () => {
  ctx.theme = ctx.theme === "dark" ? "light" : "dark";
  localStorage.setItem("vn_theme", ctx.theme);
  applyTheme();
});
document.getElementById("tour-btn").addEventListener("click", () => {
  preferences.open = false;
  ctx.tourIdx = 0;
  location.hash = "#home";
  renderTour();
  document.querySelector("#tour-overlay button[data-act=tour-next]").focus();
});
document.getElementById("tour-overlay").addEventListener("click", ev => {
  const b = ev.target.closest("button[data-act]");
  if (!b) return;
  if (b.dataset.act === "tour-close") {
    ctx.tourIdx = -1;
    renderTour();
    document.getElementById("preferences-toggle").focus();
    return;
  }
  const change = b.dataset.act === "tour-prev" ? -1 : 1;
  ctx.tourIdx = Math.min(tourSteps.length - 1, Math.max(0, ctx.tourIdx + change));
  location.hash = "#" + tourSteps[ctx.tourIdx].route;
  renderTour();
});

const field = id => document.getElementById(id);
const value = id => field(id).value;
main.addEventListener("change", ev => {
  const {id, value:next} = ev.target;
  if (id === "pol-cmp-svc") {
    ctx.policyService = next;
    ctx.policyAnswer = null;
    ctx.policyDetail = null;
    render({focus:id});
  } else if (id === "aud-mod" || id === "aud-st") {
    if (id === "aud-mod") ctx.auditMod = next; else ctx.auditStatus = next;
    ctx.auditPage = 0;
    render({focus:id});
  } else if (id === "d-mode") {
    ctx.draftMode = next;
  }
});

async function mutate(callback, control, refresh = true) {
  control.disabled = true;
  try {
    await callback();
    if (refresh) await refreshCore();
    await render();
  } catch (err) { notify(err.message, true); }
  finally { control.disabled = false; }
}

main.addEventListener("submit", ev => {
  ev.preventDefault();
  const form = ev.target, button = form.querySelector("button[type=submit],button:not([type])");
  if (!button || button.disabled) return;
  if (form.matches("[data-write]") && !ctx.state.can_modify) return;
  const handlers = {
    "f-claims": () => {
      Object.assign(ctx, { batch:value("claims-batch"), query:value("q-claims"), status:value("s-claims"), page:0 });
    },
    "f-upload": async () => {
      const r = await api("/api/upload", field("csv-file").files[0]);
      Object.assign(ctx, { batch:r.id,query:"",status:"",page:0 });
      notify(`Validated ${n(r.lines)} lines.`);
    },
    "f-draft": async () => {
      Object.assign(ctx, {draftPrompt:value("d-prompt"),draftMode:value("d-mode"),draftActor:value("d-actor")});
      ctx.draft = await api("/api/draft", { prompt:ctx.draftPrompt, mode:ctx.draftMode, actor:ctx.draftActor });
      ctx.impact = ctx.explanation = null;
      notify("Draft created.");
    },
    "f-cmp": async () => {
      ctx.compareFrom = value("cmp-a"); ctx.compareTo = value("cmp-b");
      ctx.compare = await api("/api/compare?" + qs({first:ctx.compareFrom, second:ctx.compareTo}));
    },
    "f-pol-filter": () => { ctx.policyQuery = value("pol-filter"); ctx.policyDetail = null; },
    "f-pol-ask": async () => {
      ctx.askService = value("pol-ask-svc"); ctx.policyMode = value("pol-mode");
      ctx.policyAnswer = await api("/api/policy/ask", { question:value("pol-q"), service:ctx.askService, mode:ctx.policyMode });
    },
    "f-pol-up": async () => {
      const fd = new FormData();
      fd.append("file", field("pol-file").files[0]); fd.append("payer",value("pol-payer"));
      fd.append("service", value("pol-svc-in")); fd.append("version",value("pol-version"));
      const record = await api("/api/policy/upload", fd, true);
      Object.assign(ctx, {policyTools:"",policyTab:"library",policyQuery:"",policyService:record.service,policyDetail:null});
      notify("Policy document indexed.");
    },
    "f-risk-up": async () => {
      const fd = new FormData();
      fd.append("file",field("risk-file").files[0]);
      await api("/api/risk/upload",fd,true);
      Object.assign(ctx, {riskCategory:"",riskQuery:"",riskPage:0,riskUpload:false});
      notify("Rate data analyzed.");
    },
    "f-risk-filter": () => {
      Object.assign(ctx, {riskQuery:value("risk-query"),riskCategory:value("risk-category"),riskPage:0});
    },
  };
  const handler = handlers[form.id];
  if (handler) mutate(handler, button, ["f-upload","f-draft","f-pol-up","f-risk-up"].includes(form.id));
});

let benchmarkPoll;
function watchBenchmark() {
  clearTimeout(benchmarkPoll);
  benchmarkPoll = setTimeout(async () => {
    try {
      await refreshCore();
      if (ctx.state.benchmark_status.state === "running") watchBenchmark();
      else if (route() === "claims-bench") render();
    } catch (error) { notify(error.message, true); }
  },1000);
}

async function exportFile(link) {
  const report = link.hasAttribute("data-report");
  const popup = report ? window.open("about:blank", "_blank") : null;
  if (report && !popup) { notify("Allow pop-ups to open the report.",true); return; }
  try {
    const response = await fetch(link.href,{headers:requestHeaders()});
    if (!response.ok) throw Error(`Export failed (HTTP ${response.status}).`);
    if (report) {
      popup.opener = null;
      popup.document.open();
      popup.document.write(await response.text());
      popup.document.close();
    } else {
      const url = URL.createObjectURL(await response.blob());
      const anchor = Object.assign(document.createElement("a"), {href:url, download:link.dataset.download});
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
    }
  } catch (err) { if (popup) popup.close(); notify(err.message, true); }
}

main.addEventListener("click", ev => {
  const auditLink = ev.target.closest("a[data-audit-item]");
  if (auditLink) {
    Object.assign(ctx, {auditStatus:"",auditMod:auditLink.dataset.auditModule,auditPage:0,auditFocus:auditLink.dataset.auditItem});
    return;
  }
  const link = ev.target.closest("a[data-download], a[data-report]");
  if (link && (link.hasAttribute("data-download") || sessionStorage.getItem("cg_admin_token"))) {
    ev.preventDefault();
    link.closest(".compact-menu")?.removeAttribute("open");
    exportFile(link);
    return;
  }

  const b = ev.target.closest("button[data-act]");
  if (!b || b.disabled || (b.hasAttribute("data-write") && !ctx.state?.can_modify)) return;
  const action = b.dataset.act;
  if (action === "retry") { render({loading:true}); return; }
  if (action === "draft-example") {
    field("d-prompt").value = ctx.draftPrompt = exampleDraft;
    field("d-prompt").focus();
    return;
  }
  const handlers = {
    "c-prev": () => { ctx.page = Math.max(0,ctx.page - 1); },
    "c-next": () => { ctx.page++; },
    "audit-prev": () => { ctx.auditPage = Math.max(0,ctx.auditPage - 1); },
    "audit-next": () => { ctx.auditPage++; },
    "risk-prev": () => { ctx.riskPage = Math.max(0,ctx.riskPage - 1); },
    "risk-next": () => { ctx.riskPage++; },
    "risk-upload": () => { ctx.riskUpload = !ctx.riskUpload; },
    "policy-tab": () => { ctx.policyTab = b.dataset.view; ctx.policyDetail = null; },
    "policy-tool": () => { ctx.policyTools = ctx.policyTools === b.dataset.view ? "" : b.dataset.view; },
    "policy-source": async () => { ctx.policyDetail = await api("/api/policy/detail?" + qs({ id:b.dataset.id })); },
    "policy-close": () => { ctx.policyDetail = null; },
    "run-fixture": async () => {
      const r = await api("/api/fixture",{lines:Number(value("fx-lines"))});
      Object.assign(ctx,{batch:r.id,query:"",status:"",page:0});
      notify(`Validated ${n(r.lines)} fixture lines.`);
    },
    "run-carrier": async () => {
      const r = await api("/api/carrier",{});
      Object.assign(ctx,{batch:r.id,query:"",status:"",page:0});
      notify(`Validated ${n(r.lines)} lines at generation ${r.generation}.`);
    },
    "batch-replay": async () => {
      const r = await api("/api/replay",{batch:currentBatch().id});
      Object.assign(ctx,{batch:r.id,query:"",status:"",page:0});
      notify(`Validated ${n(r.lines)} lines at generation ${r.generation}.`);
    },
    "bench-run": async () => {
      await api("/api/benchmark",{lines:Number(value("bench-size"))});
      watchBenchmark();
    },
    "d-open": () => {
      ctx.draft = {id:b.dataset.id,revision:Number(b.dataset.rev)};
      ctx.impact = ctx.explanation = null;
    },
    "d-sim": async () => {
      ctx.impact = await api("/api/simulate",{id:ctx.draft.id,revision:ctx.draft.revision,batch:currentBatch().id});
    },
    "d-exp": async () => {
      ctx.explanation = await api("/api/explain",{id:ctx.draft.id,revision:ctx.draft.revision,mode:value("d-mode")});
    },
    "d-approve": async () => {
      ctx.draft = await api("/api/approve",{id:ctx.draft.id,revision:ctx.draft.revision,confirmed:field("d-confirm").checked});
      notify("Rule activated.");
    },
    "rl-pub": async () => {
      await api("/api/reload",{bundle:value("rl-bundle")});
      ctx.compare = null;
      notify("Snapshot published.");
    },
    "rl-back": async () => {
      await api("/api/rollback",{});
      ctx.compare = null;
      notify("Rolled back to prior generation.");
    },
    "risk-reset": async () => {
      await api("/api/risk/reset",{});
      Object.assign(ctx,{riskCategory:"",riskQuery:"",riskPage:0});
      notify("Synthetic rate data restored.");
    },
    "aud-apply": () => {
      Object.assign(ctx, {
        auditQuery: value("aud-q"),
        auditMod: value("aud-mod"),
        auditStatus: value("aud-st"),
        auditDisp: value("aud-dp"),
        auditSort: value("aud-sort"),
        auditPage: 0,
      });
    },
    "aud-prio-save": async () => {
      const form = b.closest("[data-prio-form]");
      const weights = {};
      for (const inp of form.querySelectorAll("input[data-pw]")) {
        weights[inp.dataset.pw] = Number(inp.value);
      }
      await api("/api/audit/priority-config", { weights });
      notify("Priority weights saved.");
    },
    "aud-save": async () => {
      const edit = b.closest("[data-audit-edit]");
      const status = edit.querySelector("select[data-st]").value;
      const disposition = edit.querySelector("select[data-dp]")?.value || "Unreviewed";
      const assignee = edit.querySelector("input[data-as]")?.value || "";
      await api("/api/audit/update",{item_id:b.dataset.id,module:b.dataset.mod,status,
        disposition,assignee,comment:edit.querySelector("[data-cm]").value,actor:"Reviewer"});
      notify("Review saved.");
    },
  };
  const handler = handlers[action];
  if (!handler) return;
  mutate(handler,b,["run-fixture","run-carrier","batch-replay","bench-run","d-approve","rl-pub","rl-back","risk-reset","aud-save","aud-prio-save"].includes(action))
    .then(() => {
      if (action === "policy-tool" && ctx.policyTools) {
        field(ctx.policyTools === "ask" ? "pol-q" : "pol-file")?.focus();
      } else if (action === "risk-upload" && ctx.riskUpload) {
        field("risk-file")?.focus();
      } else if (action === "policy-source" && ctx.policyDetail) {
        main.querySelector(".panel-disclosure > summary")?.focus();
      }
    });
});

document.querySelector(".skip").addEventListener("click", event => {
  event.preventDefault();
  main.focus();
});
window.addEventListener("hashchange", () => {
  window.scrollTo(0,0);
  render({loading:true,focus:"main"});
});
render();
