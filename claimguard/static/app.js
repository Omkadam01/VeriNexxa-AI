
"use strict";
const pages = {
  overview: ["Executive Overview","▦"], claims: ["Claims Explorer","⌕"],
  validate: ["Real-Time Validation","▷"], studio: ["AI Rule Studio","✧"],
  registry: ["Rule Version Registry","▤"], reload: ["Hot Reload Monitoring","⟳"],
  benchmark: ["Benchmark Lab","◷"], audit: ["Audit Reports","▧"],
  sources: ["Data Sources & Methodology","ⓘ"]
};
const sections = [["Workspace","overview","claims","validate"],["Rule operations","studio","registry","reload"],
                  ["Evidence","benchmark","audit","sources"]];
const ctx = {state:null, batch:null, query:"", status:"", page:0, impact:null, compare:null, draft:null, explanation:null};
const main = document.querySelector("main");
let timer, noticeTimer, sequence = 0;
const e = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"})[c]);
const n = v => v == null ? "—" : new Intl.NumberFormat().format(v);
const f = (v,d=2) => v == null ? "—" : Number(v).toFixed(d);
const pct = v => v == null ? "—" : `${f(v*100,1)}%`;
const dt = value => value ? new Date(value).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"}) : "—";
const qs = values => new URLSearchParams(values).toString();
const badge = (value,type="") => `<span class="badge ${type}">${e(value)}</span>`;
const empty = value => `<div class="empty">${e(value)}</div>`;
const panel = (heading, copy, content, action="") => `<section class="panel"><div class="panel-head"><div><h2>${e(heading)}</h2>${copy?`<p class="muted">${e(copy)}</p>`:""}</div>${action}</div>${content}</section>`;
const title = (label,copy,action="") => `<div class="page"><div><h1>${e(label)}</h1><p>${e(copy)}</p></div>${action}</div>`;
const card = (label,value,copy,icon) => `<article class="card"><div class="card-top">${e(label)}<span class="card-icon" aria-hidden="true">${icon}</span></div><div class="value">${e(value)}</div><small>${e(copy)}</small></article>`;
const table = (heads,body) => `<div class="table"><table><thead><tr>${heads.map(h=>`<th scope="col">${e(h)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
const cells = values => `<tr>${values.map(v=>`<td>${v}</td>`).join("")}</tr>`;
const profile = key => ({"demo":"Synthetic fixtures","cms":"CMS practitioner","cms-mue":"CMS practitioner · MUE only"})[key] ?? key;
const statusName = key => ({REVIEW:"Review",INVALID:"Invalid",NO_EDIT:"No edit",NO_VERSION:"No rule version",
   NO_PUBLIC_MUE_FLAG:"No public MUE flag",DATA_QUALITY:"Data quality",PTP:"PTP",MUE:"MUE",CUSTOM:"Local policy"})[key] ?? key;
const statusBadge = key => badge(statusName(key),(["REVIEW","NO_VERSION"].includes(key)?"warn":key==="INVALID"?"bad":
  ["NO_EDIT","NO_PUBLIC_MUE_FLAG"].includes(key)?"ok":"info"));
const button = (label,act,extra="",secondary=false) => `<button type="button" data-act="${act}" ${extra} class="${secondary?"secondary":""}">${e(label)}</button>`;
const batch = () => ctx.state.batches.find(b=>b.id===ctx.batch) || ctx.state.batches[0];
const batchSelect = id => `<label class="grow">Batch<select id="${id}">${ctx.state.batches.map(b=>`<option value="${b.id}" ${b.id===ctx.batch?"selected":""}>${e(b.name)} · ${n(b.lines)} lines · g${b.generation}</option>`).join("")}</select></label>`;
const actor = id => `<label>Actor<input id="${id}" maxlength="80" value="Local operator"></label>`;

async function api(path, body) {
  const headers = {};
  const token = sessionStorage.getItem("cg_admin_token");
  if (token) headers["X-Admin-Token"] = token;
  let options;
  if (body === undefined) {
    options = {headers};
  } else if (body instanceof Blob) {
    options = {method:"POST",headers:{...headers,"Content-Type":"text/csv"},body};
  } else {
    options = {method:"POST",headers:{...headers,"Content-Type":"application/json"},body:JSON.stringify(body)};
  }
  const response = await fetch(path,options);
  const value = await response.json();
  if (!response.ok) throw Error(value.error || "Request failed");
  return value;
}
function notify(message,failed=false){
  clearTimeout(noticeTimer);
  const box=document.querySelector("#notice");
  box.className=failed?"callout error":"callout";
  box.textContent=message;
  noticeTimer=setTimeout(()=>{box.textContent="";},7000);
}
async function refresh(){
  ctx.state=await api("/api/state");
  if (!ctx.batch || !ctx.state.batches.some(b=>b.id===ctx.batch)) ctx.batch=ctx.state.batches[0]?.id;
  const modeLabel = ctx.state.mode==="public" ? " · Public demo" : ctx.state.mode==="readonly" ? " · Read-only" : "";
  document.querySelector("#profile-label").textContent=profile(ctx.state.profile)+modeLabel;
  const topEl = document.querySelector("#top-snapshot");
  topEl.textContent=`Registry generation ${ctx.state.generation}${modeLabel}`;
  let authBtn = document.querySelector("#auth-toggle");
  if (ctx.state.mode === "public" && ctx.state.admin_configured) {
    if (!authBtn) {
      authBtn = document.createElement("button");
      authBtn.id = "auth-toggle";
      authBtn.type = "button";
      authBtn.className = "secondary";
      authBtn.style.marginLeft = "8px";
      authBtn.addEventListener("click", async () => {
        if (sessionStorage.getItem("cg_admin_token")) {
          sessionStorage.removeItem("cg_admin_token");
          notify("Signed out. Returning to read-only demo view.");
          await refresh(); await render();
          return;
        }
        const entered = window.prompt("Enter the interactive demo access token:");
        if (!entered) return;
        try {
          const resp = await fetch("/api/auth/check", {headers:{"X-Admin-Token":entered.trim()}});
          const data = await resp.json();
          if (resp.ok && data.authenticated) {
            sessionStorage.setItem("cg_admin_token", entered.trim());
            notify("Interactive demo unlocked for this browser tab.");
            await refresh(); await render();
          } else {
            notify(data.error || "Invalid demo access token.", true);
          }
        } catch (err) {
          notify(err.message || "Authentication check failed.", true);
        }
      });
      topEl.parentElement.appendChild(authBtn);
    }
    authBtn.textContent = sessionStorage.getItem("cg_admin_token") ? "Lock demo" : "Unlock demo";
  } else if (authBtn) {
    authBtn.remove();
  }
}
function route(){const key=location.hash.slice(1);return Object.hasOwn(pages,key)?key:"overview";}
function navigation(key){
  document.querySelector("#crumb").textContent=pages[key][0];
  document.querySelector("#nav").innerHTML=sections.map(([name,...links])=>`<div class="nav-section">${name}</div>${
    links.map(k=>`<a href="#${k}" ${key===k?'aria-current="page"':""}><span class="nav-icon" aria-hidden="true">${pages[k][1]}</span><span class="nav-text">${pages[k][0]}</span></a>`).join("")
  }`).join("");
}
function bars(counts){
  const entries=Object.entries(counts || {});
  if(!entries.length) return empty("No findings in this batch.");
  const max=Math.max(1,...entries.map(entry=>entry[1]));
  return entries.sort((a,b)=>b[1]-a[1]).map(([key,count],i)=>`<div class="bar-row">
    <span>${e(statusName(key))}</span><div class="track" aria-hidden="true"><div class="fill ${i%3===1?"alternate":i%3===2?"notice":""}" style="--percent:${100*count/max}"></div></div><strong>${n(count)}</strong>
  </div>`).join("");
}
function versionRows(){
  return ctx.state.versions.map(v=>`<div class="registry-row"><div><strong>${e(v.quarter)}</strong>
    <small>${e(v.version)}</small></div>${badge(`${n(v.active_ptp_intervals)} PTP · ${n(v.mue_rows)} MUE`,"ok")}</div>`).join("") || empty("No quarters loaded.");
}
function overview(){
  const b=batch(), s=ctx.state;
  const acc=s.accuracy;
  const hero=`<section class="hero"><div><div class="kicker">${e(profile(s.profile))}</div><h1>Executive Overview</h1>
    <p>Review coding edits, service-date coverage and the claims behind every finding.</p></div><a class="button" href="#validate">Run validation <span aria-hidden="true">↗</span></a></section>`;
  const stats=`<section class="stats" aria-label="Selected batch metrics">
    ${card("Claim lines",n(b?.lines),"Selected validation batch","▦")}
    ${card("Lines for review",n(b?b.status.REVIEW??0:null),"PTP, MUE or local policy","⚑")}
    ${card("Separate claims",n(b?.claims),"Distinct claim identifiers","▤")}
    ${card("Loaded quarters",n(s.versions.length),`Registry generation ${s.generation}`,"◷")}
  </section>`;
  const cards=`<div class="grid">
    ${panel("Line outcomes",b?.name || "Selected batch",bars(b?.status),'<a class="action-link" href="#claims">Explore lines →</a>')}
    ${panel("Rule coverage","Published snapshots by service quarter",versionRows(),'<a class="action-link" href="#registry">Registry →</a>')}
  </div>`;
  const evidence=acc ? `<div class="flow"><div class="row">${badge(`${pct(acc.precision)} precision`,"ok")}${badge(`${pct(acc.recall)} recall`,"ok")}${badge(`${n(acc.lines)} baseline fixture lines`)}</div>${
    s.accuracy_extended?`<div class="row">${badge(`${pct(s.accuracy_extended.precision)} precision`,"ok")}${badge(`${pct(s.accuracy_extended.recall)} recall`,"ok")}${badge(`${n(s.accuracy_extended.lines)} extended fixture lines · ${n(s.accuracy_extended.true_positives)} TP`)}</div>`:""}${
    s.cms_full?`<small class="muted">Official MUE run: ${n(s.cms_full.lines)} lines from the full Carrier archive · ${n(s.cms_full.findings)} review leads.</small>`:s.cms_pilot?`<small class="muted">Official CMS MUE pilot: ${n(s.cms_pilot.lines)} DE-SynPUF-derived lines · ${n(s.cms_pilot.findings)} review leads (MUE only; full PTP awaits licensed files).</small>`:""}</div>` :
    empty("Run the accuracy command to publish fixture evidence.");
  return hero+stats+cards+`<div class="grid equal">
    ${panel("Findings by category","A claim line can have several findings.",bars(b?.edits))}
    ${panel("Correctness evidence","Hand-labeled fixtures (distinct from CMS corpus).",evidence,'<a class="action-link" href="#benchmark">See evidence →</a>')}
  </div>`;
}
function inspectHit(hit) {
  return `<div class="explain"><strong>${e(statusName(hit.category))} · <code>${e(hit.rule_id)}</code></strong>
    <div>${e(hit.reason)}</div><div>${e(hit.review_action)}</div>
    <small>${e([hit.source,hit.version,hit.quarter].filter(Boolean).join(" · "))}
    ${hit.indicator==null?"":` · Indicator ${e(hit.indicator)}`}
    ${hit.related_code?" · Related "+e(hit.related_code):""}
    ${hit.unit_limit==null?"":` · ${e(hit.observed_units)} observed / ${e(hit.unit_limit)} limit`}
    ${hit.modifiers?` · Modifiers ${e(hit.modifiers)} (documentation ${hit.modifier_documented?"entered":"unverified"})`:""}</small></div>`;
}
async function claims(){
  const b=batch();
  const header=title("Claims Explorer","Filter a validation batch and open its finding explanations.");
  if(!b) return header+empty("Validate synthetic claim lines to populate the explorer.");
  const out=await api("/api/claims?"+qs({batch:b.id,q:ctx.query,status:ctx.status,page:ctx.page}));
  const hits=Map.groupBy ? Map.groupBy(out.findings,h=>h.row) : out.findings.reduce((map,h)=>map.set(h.row,[...map.get(h.row)||[],h]),new Map());
  const rows=out.lines.map(row=>{
    const related=hits.get(row.row) || [];
    return cells([`<code>${e(row.claim_id)}</code><br><small class="muted">Line ${e(row.line_id)}</small>`,
      e(row.service_date)||"—",`<code>${e(row.code)}</code>`,n(row.units),e(row.modifiers)||"—",statusBadge(row.status),
      related.length?`<details><summary>${n(related.length)} ${related.length===1?"finding":"findings"}</summary>${related.map(inspectHit).join("")}</details>`:"—"]);
  }).join("");
  const statusOptions=["","REVIEW","NO_EDIT","NO_PUBLIC_MUE_FLAG","INVALID","NO_VERSION"];
  const filters=`<form class="row" id="filters">${batchSelect("explore-batch")}<label class="grow">Search<input id="search" value="${e(ctx.query)}" placeholder="Claim, line, provider or code"></label>
    <label>Status<select id="status">${statusOptions.map(k=>`<option value="${k}" ${k===ctx.status?"selected":""}>${e(statusName(k)||"All statuses")}</option>`).join("")}</select></label>
    <button>Apply filters</button></form>`;
  const max=Math.max(0,Math.ceil(out.total/out.page_size)-1);
  const paging=`<div class="row" style="justify-content:space-between;margin-top:12px"><span class="muted">${n(out.total)} matching lines · page ${ctx.page+1} of ${max+1}</span><div class="row">
    ${button("Previous","prev",ctx.page===0?"disabled":"",true)}${button("Next","next",ctx.page>=max?"disabled":"",true)}</div></div>`;
  return header+panel("Choose and filter a batch","",filters)+panel("Claim lines","",rows?table(
    ["Claim / line","Service date","Code","Units","Modifiers","Outcome","Explanation"],rows)+paging:empty("No lines match this filter."));
}
function validateView(){
  const demo=ctx.state.profile==="demo", b=batch();
  const examples=demo?panel("Run synthetic fixtures","Includes modifier cases, daily aggregates and a quarter that can be hot-loaded.",
      `<div class="row"><label>Claim lines<select id="fixture-lines"><option>240</option><option>1000</option><option>10000</option></select></label>${button("Validate fixture batch","fixture")}</div>`):
    panel("Run DE-SynPUF Carrier claims","Processes complete synthetic beneficiary cohorts. Larger files use the narrower 00 prefix.",
      button("Validate Carrier selection","carrier",ctx.state.carrier?"":"disabled"));
  const upload=panel("Upload synthetic claims","CSV only. Use a complete provider, beneficiary and service-date cohort.",
    `<form id="upload" class="row"><label class="grow">Claims CSV<input id="csv" type="file" accept=".csv,text/csv" required></label><button>Validate CSV</button></form>
      <p class="muted" style="margin-top:10px">Required columns · claim_id, line_id, provider_id, beneficiary_id, service_date, code, units. Optional · modifiers, modifier_documented.</p>`);
  return title("Real-Time Validation","Adjudicate synthetic claim lines against the registry pinned when processing starts.")+
    '<div class="grid equal">'+examples+upload+'</div>'+
    (b?panel("Selected result",`${b.name} · generation ${b.generation}`,bars(b.status),
      '<a class="action-link" href="#claims">Open Claims Explorer →</a>'):empty("Validation results will appear here."));
}
async function studioView(){
  const studio=await api("/api/studio");
  const selected=ctx.draft && studio.rules.find(r=>r.id===ctx.draft.id&&r.revision===ctx.draft.revision);
  if(selected)ctx.draft=selected;
  const prov=ctx.state.providers||{};
  const gInfo=prov.gemini||{configured:ctx.state.gemini,model:"gemini-3.8-flash"};
  const qInfo=prov.groq||{configured:ctx.state.groq,model:"openai/gpt-oss-20b"};
  const provBadges=`<div class="row" style="margin-bottom:10px">${
    badge(`Gemini · ${gInfo.configured?gInfo.model:"offline fallback"}`,gInfo.configured?"ok":"info")
  }${badge(`Groq · ${qInfo.configured?qInfo.model:"offline fallback"}`,qInfo.configured?"ok":"info")
  }${badge("Offline templates · ready","ok")}</div>`;
  const template="Flag A1002 above 1 units per line from 2026-10-01 through 2027-03-31";
  const compose=panel("Draft a local policy","Only this instruction is sent to an AI provider — never claim data or PHI.",
    `${provBadges}<form class="flow" id="author"><label>Policy instruction<textarea id="prompt" maxlength="400" required>${e(template)}</textarea></label>
    <div class="row"><label>AI provider<select id="mode">
      <option value="offline">Offline deterministic templates</option>
      <option value="auto">Auto failover (Gemini → Groq → Offline)</option>
      <option value="gemini">Gemini (${e(gInfo.configured?gInfo.model:"offline fallback")})</option>
      <option value="groq">Groq (${e(qInfo.configured?qInfo.model:"offline fallback")})</option>
    </select></label>
    ${actor("author-actor")}<button>Create draft</button></div></form>
    <details><summary>Supported offline templates and structured editor</summary><p class="muted">Flag A1002 with A1001 on the same day from 2026-10-01 through 2027-03-31.</p>
    <form class="flow" id="structured"><label>Draft JSON<textarea id="structured-json" required>${e(JSON.stringify(ctx.edit || {kind:"line_units",code:"A1002",limit:1,effective:"2026-10-01",expires:"2027-04-01",description:"Review units above one for this code."},null,2))}</textarea></label>
    <label>Revise existing rule ID (optional)<input id="revise-id" value="${e(ctx.revise||"")}"></label><button>Save structured draft</button></form></details>`);
  const r=ctx.draft;
  const adminNote=ctx.state.admin_protected?`<small class="muted">Activation requires an admin token in hosted demo mode.</small>`:"";
  const action=r?`<div class="flow">
    <div>${badge(`r${r.revision} · ${r.state}`,r.state==="active"?"ok":"info")} ${badge(`origin: ${r.origin||"local"}`)} <code>${e(r.id)}</code></div>
    <p class="muted" style="margin:0">${e(r.description)}</p>
    <div class="row">${batchSelect("studio-batch")}${actor("reviewer")}${button("Simulate on batch","simulate",
        r.state==="draft" && batch()?"":"disabled")}${button("Explain policy","explain","",true)}</div>
    ${ctx.explanation?`<div class="callout"><strong>Policy explanation (${e(ctx.explanation.origin)})</strong><br>${e(ctx.explanation.explanation)}</div>`:""}
    ${ctx.impact?`<div class="callout">${n(ctx.impact.edits_added)} added · ${n(ctx.impact.edits_removed)} removed · ${n(ctx.impact.lines)} lines<br>
         ${n(ctx.impact.duplicates.length)} duplicates · ${n(ctx.impact.conflicts.length)} conflicts</div>`:""}
    <div class="row"><label class="checkbox"><input id="approval" type="checkbox">Approve activation</label>
      ${button("Activate revision","approve",r.state==="draft"?"":"disabled",true)}
      ${button("Edit as new revision","revision","",true)}</div>${adminNote}</div>`:
    empty("Select or create a draft to simulate a prospective change.");
  const history=studio.rules.map(x=>cells([`<code>${e(x.id)}</code>`,n(x.revision),e(x.kind),e(x.code),
    e(x.origin||"—"),badge(x.state,x.state==="active"?"ok":"info"),
    button("Open","open-draft",`data-id="${e(x.id)}" data-revision="${n(x.revision)}"`,true)])).join("");
  const audits=studio.audit.slice(0,20).map(x=>cells([e(x.action),`<code>${e(x.id)}</code>`,n(x.revision),e(x.actor),e(dt(x.time))])).join("");
  return title("AI Rule Studio","Author, explain, simulate and approve restricted policy rules with revision history.")+
    `<div class="grid equal">${compose}${panel("Draft review","Simulation uses the selected batch and its pinned CMS generation.",action)}</div>${
    panel("Rule revisions","Activation requires human approval after simulation.",history?table(["Rule","Revision","Type","Code","Origin","State",""],history):empty("No local drafts yet."))}${
    panel("Policy audit trail","Recent authoring and approval events.",audits?table(["Action","Rule","Revision","Actor","Time"],audits):empty("No policy events yet."))}`;
}
function registryView(){
  const opts=ctx.state.versions.map(v=>`<option value="${e(v.quarter)}">${e(v.quarter)}</option>`).join("");
  const comparisons=ctx.compare?Object.entries(ctx.compare).map(([type,changes])=>`<div class="flow">
    <h3>${e(type)}</h3><div class="row">${Object.entries(changes).map(([k,v])=>badge(`${n(v.count)} ${k}`)).join("")}</div>
    <details><summary>View change examples</summary><pre>${e(JSON.stringify(changes,null,2))}</pre></details></div>`).join(""):"";
  return title("Rule Version Registry","Inspect quarter-specific source files and compare active edits.")+
    panel("Published versions","The date of service selects one quarter in the pinned generation.",versionRows()+
      ctx.state.versions.map(v=>`<details><summary>Source manifest · ${e(v.quarter)}</summary><pre>${e(JSON.stringify(v.files,null,2))}</pre></details>`).join(""))+
    panel("Compare quarter start dates","Counts reflect edits active at each quarter start.",
      `<form id="compare" class="row"><label>From<select id="first">${opts}</select></label>
      <label>To<select id="second">${opts}</select></label><button ${ctx.state.versions.length<2?"disabled":""}>Compare quarters</button></form>
      ${comparisons?`<div class="grid equal" style="margin-top:14px">${comparisons}</div>`:""}`);
}
function reloadView(){
  const options=[...(ctx.state.next_fixture?[["fixture-next","Synthetic fixture 2027Q2"]]:[]),
    ...ctx.state.bundles.map(x=>[x,x])];
  const controls=`<div class="row"><label class="grow">Prepared bundle<select id="bundle">${options.map(([k,v])=>`<option value="${e(k)}">${e(v)}</option>`).join("")}</select></label>
  ${actor("reload-actor")}${button("Publish snapshot","reload",options.length?"":"disabled")}${button("Roll back last publication","rollback",ctx.state.generation?"":"disabled",true)}</div>${
    ctx.state.admin_protected?'<p class="muted" style="margin-top:8px">Hosted demo mode: publishing and rollback require an admin token.</p>':""}`;
  const records=ctx.state.reloads.map(r=>cells([n(r.generation),e(r.action),badge(r.status,r.status==="published"?"ok":"bad"),
    e(r.quarter)||"—",e(r.actor),e(dt(r.time)),e(r.reason)||"—"])).join("");
  return title("Hot Reload Monitoring","Publish validated bundles while in-flight batches retain their pinned generation.")+
    panel("Publish or roll back",`Current generation ${ctx.state.generation}`,controls)+
    panel("Publication log","Includes attempted loads rejected during bundle validation.",
      records?table(["Generation","Action","Result","Quarter","Actor","Time","Reason"],records):empty("No publication events."))+
    panel("Concurrent test evidence","Reload overlap, timing and reconciliation are measured in Benchmark Lab.",
      '<a class="button secondary" href="#benchmark">Open Benchmark Lab</a>');
}
function benchmarkView(){
  const {benchmark:b,benchmark_status:s,accuracy:a,accuracy_extended:ax}=ctx.state;
  const status= s.state==="failed"?`<div class="callout error">${e(s.error)}</div>` :
    s.state==="running"?`<div class="callout">Running ${n(s.lines)} fixture lines. Measurements will appear here.</div>`:"";
  const actions=`${status}<div class="row"><label>Fixture line count<select id="bench-lines"><option value="20000">20,000</option><option value="100000">100,000</option>${ctx.state.mode==="public"?"":'<option value="1000000">1,000,000</option>'}</select></label>
    ${button("Run benchmark","benchmark",s.state==="running"?"disabled":"")}
    ${b?'<a class="button secondary" href="/api/benchmark" target="_blank" rel="noopener">Open measured JSON</a>':""}</div>`;
  const stats=b?`<section class="stats">
    ${card("Engine only",`${f(b.engine_only.seconds)} s`,`${n(Math.round(b.engine_only.lines_per_second))} lines per second`,"▷")}
    ${card("End to end",`${f(b.end_to_end.seconds)} s`,`${n(Math.round(b.end_to_end.lines_per_second))} lines/s · ${b.end_to_end.csv_writer||"pandas"} CSV`,"↔")}
    ${card("Reload",`${f(b.concurrent_reload.reload_seconds*1000,1)} ms`,`${n(b.concurrent_reload.batches_overlapping_reload)} overlapping batches`,"⟳")}
    ${card("Dropped / duplicate claims",`${n(b.concurrent_reload.dropped_claims)} / ${n(b.concurrent_reload.duplicate_claims_across_batches)}`,"Concurrent ID reconciliation","✓")}</section>`:"";
  const stages=b?(()=>{
    const e2e=b.end_to_end;
    const rows=[["Read CSV",e2e.input_read_or_generate_seconds],["Normalize",e2e.normalize_seconds],["Adjudicate",e2e.engine_seconds],["Export CSV",e2e.export_seconds]];
    const max=Math.max(0.01,...rows.map(r=>r[1]));
    return `<div style="margin-top:14px"><h3 style="margin-bottom:6px">End-to-end stage breakdown (${f(e2e.seconds)} s total · ${n(e2e.findings)} findings)</h3>${
      rows.map(([label,sec],i)=>`<div class="bar-row"><span>${e(label)}</span><div class="track" aria-hidden="true"><div class="fill ${i%3===1?"alternate":i%3===2?"notice":""}" style="--percent:${100*sec/max}"></div></div><strong style="min-width:48px">${f(sec,2)} s</strong></div>`).join("")
    }</div>`;
  })():"";
  const lab=b?panel("Latest measurement",b.rule_scope,stats+stages+
    `<p class="muted" style="margin-top:12px">${n(b.lines)} lines · ${n(b.batch_size)} per batch · ${e(dt(b.timestamp))}
      · engine peak RSS ${f(b.engine_only.peak_rss_bytes/1048576,1)} MiB · E2E peak RSS ${f(b.end_to_end.peak_rss_bytes/1048576,1)} MiB</p>
      <details><summary>Hardware and reload details</summary><pre>${e(JSON.stringify({host:b.host,reload:b.concurrent_reload},null,2))}</pre></details>`):
    panel("Latest measurement","",empty("No measured benchmark is available yet."));
  const accRows=[
    ...(a?[cells(["Baseline fixture",n(a.lines),n(a.true_positives),pct(a.precision),pct(a.recall),pct(a.f1),`${n(a.false_positives)} / ${n(a.false_negatives)}`])]:[]),
    ...(ax?[cells(["Extended hand-labeled suite",n(ax.lines),n(ax.true_positives),pct(ax.precision),pct(ax.recall),pct(ax.f1),`${n(ax.false_positives)} / ${n(ax.false_negatives)}`])]:[]),
  ].join("");
  const accuracy=accRows?table(["Suite","Lines","TP","Precision","Recall","F1","FP / FN"],accRows):
    empty("No accuracy evidence is available yet.");
  return title("Benchmark Lab","Measure the engine, CSV pipeline and concurrent rule publication.")+
    panel("Run a reproducible workload","Fixture traffic includes historical dates, modifier exceptions and unit violations.",actions)+
    lab+panel("Independent fixture accuracy","Hand-specified PTP and MUE labels (distinct from official CMS corpus verification).",accuracy);
}
function auditView(){
  const b=batch();
  if(!b)return title("Audit Reports","Export finding-level evidence and replay claims.")+empty("No completed validation batches.");
  const generationOptions=Array.from({length:ctx.state.generation+1},(_,i)=>`<option ${i===b.generation?"selected":""} value="${i}">Generation ${i}</option>`).join("");
  const controls=`<div class="row">${batchSelect("audit-batch")}
    <a class="button" href="/api/export?${e(qs({batch:b.id,kind:"findings"}))}">Download findings CSV</a>
    <a class="button secondary" href="/api/export?${e(qs({batch:b.id,kind:"lines"}))}">Download line outcomes</a></div>`;
  const rows=ctx.state.batches.map(row=>cells([e(row.name),`<code>${e(row.id)}</code>`,n(row.lines),n(row.findings),n(row.generation),e(dt(row.time))])).join("");
  return title("Audit Reports","Export review findings and re-run archived claims against a selected generation.")+
    panel("Download reports","Includes rule ID, version, service date, observed units and suggested review action.",controls)+
    panel("Historical replay","The archived batch supplies the original claims and local policy revisions.",
      `<div class="row"><label>Registry snapshot<select id="replay-generation">${generationOptions}</select></label>
      ${button("Replay batch","replay")}</div>`)+
    panel("Validation batches","Most recent archived runs.",table(["Batch","ID","Lines","Findings","Generation","Time"],rows));
}
function sourcesView(){
  const sources=Object.entries(ctx.state.sources).map(([name,url])=>`<div class="registry-row"><strong>${e(name)}</strong>
    <a class="action-link" href="${e(url)}" target="_blank" rel="noopener">Open CMS source ↗</a></div>`).join("");
  const pilot=ctx.state.cms_pilot;
  const statusRows=[
    cells(["Practitioner MUE 2026 Q4 (effective 2026-10-01)","data/raw/2026Q4/mue.zip",badge("Verified locally (15,212 rows)","ok")]),
    cells(["Practitioner MUE 2027 Q1 (effective 2027-01-01 R1)","data/raw/2027Q1/mue.zip",badge("Verified locally (15,275 rows)","ok")]),
    cells(["Practitioner PTP 2026 Q4 v323r0 (f1–f4)","data/raw/2026Q4/",badge("Requires AMA license download","warn")]),
    cells(["Practitioner PTP 2027 Q1 v330r0 (f1–f4)","data/raw/2027Q1/",badge("Requires AMA license download","warn")]),
    cells(["DE-SynPUF Carrier Sample 1A","data/raw/synpuf/",badge(ctx.state.cms_full?`Complete archive processed (${n(ctx.state.cms_full.lines)} lines)`:pilot?`8 MiB prefix pilot (${n(pilot.lines)} lines)`:"Pending full archive","info")]),
  ].join("");
  return title("Data Sources & Methodology","Source provenance, adjudication scope and synthetic-data transformations.")+
    `<div class="grid equal">${panel("Official sources","Practitioner NCCI and synthetic claims sources.",sources)}
    ${panel("Current workspace",profile(ctx.state.profile),versionRows())}</div>${
    panel("Dataset verification checklist","Clear distinction between locally verified public releases and license-gated files.",
      table(["Release","Expected local path","Status"],statusRows))}${
    panel("Claims preparation","DE-SynPUF Carrier Claims 1A covers 2008–2010.",
      '<p class="muted">The pipeline expands HCPCS slots and maps whole source dates into selected test quarters. It preserves the original date, uses performing-provider IDs or a deterministic proxy, imputes units and leaves modifiers empty.</p>')}${
    panel("Review policy","Use public or synthetic inputs only.",
      '<p class="muted">PTP matches directed code pairs by provider, beneficiary and service date. Supported exceptions require submitted documentation evidence. MAI 1 tests each line. MAI 2 and 3 aggregate applicable units by service date. Each result is a potential issue to review. Optional Gemini authoring sends only the policy instruction text — never claim rows, identifiers or PHI.</p>')}`;
}
const views={overview,claims,validate:validateView,studio:studioView,registry:registryView,reload:reloadView,
             benchmark:benchmarkView,audit:auditView,sources:sourcesView};
async function render(){
  clearTimeout(timer);
  const key=route(), own=++sequence;
  navigation(key);
  try{
    if(!ctx.state)await refresh();
    const html=await views[key]();
    if(own!==sequence)return;
    main.innerHTML=html;
    if(key==="registry" && ctx.state.versions.length>1){
      document.querySelector("#first").value=ctx.compareFrom || ctx.state.versions[0].quarter;
      document.querySelector("#second").value=ctx.compareTo || ctx.state.versions[1].quarter;
    }
    if(key==="benchmark" && ctx.state.benchmark_status.state==="running")
      timer=setTimeout(async()=>{await refresh();await render();},1800);
  }catch(error){if(own===sequence)main.innerHTML=empty(error.message);}
}
const get=id=>document.getElementById(id);
const val=id=>get(id)?.value;
async function task(element,callback){
  element.disabled=true;
  try {await callback();}
  catch(error){notify(error.message,true);}
  finally{element.disabled=false;}
}
async function batchResult(result){
  ctx.batch=result.id;
  ctx.page=0;ctx.query="";ctx.status="";
  await refresh();
  await render();
  notify(`Validated ${n(result.lines)} lines. ${n(result.findings)} findings recorded.`);
}
main.addEventListener("submit",event=>{
  event.preventDefault();
  const form=event.target, submit=form.querySelector("button");
  task(submit,async()=>{
    if(form.id==="filters"){
      ctx.batch=val("explore-batch");ctx.query=val("search");ctx.status=val("status");ctx.page=0;
    }else if(form.id==="upload"){
      const file=get("csv").files[0];
      if(!file)throw Error("Choose a synthetic claims CSV");
      await batchResult(await api("/api/upload",file));return;
    }else if(form.id==="author" || form.id==="structured"){
      const data={actor:val("author-actor")};
      if(form.id==="author"){data.prompt=val("prompt");data.mode=val("mode");}
      else {data.structured=JSON.parse(val("structured-json"));data.revise_id=val("revise-id");}
      ctx.draft=await api("/api/draft",data);ctx.impact=null;ctx.explanation=null;ctx.edit=null;ctx.revise=null;
      const check=ctx.draft.checks;
      notify(`Draft saved. ${check.duplicates.length} duplicate and ${check.conflicts.length} conflict matches.`);
    }else if(form.id==="compare"){
      ctx.compareFrom=val("first");ctx.compareTo=val("second");
      ctx.compare=await api("/api/compare?"+qs({first:ctx.compareFrom,second:ctx.compareTo}));
    }
    await render();
  });
});
main.addEventListener("change",event=>{
  if(event.target.id==="audit-batch"){ctx.batch=event.target.value;render();}
  if(event.target.id==="studio-batch"){ctx.batch=event.target.value;ctx.impact=null;}
});
main.addEventListener("click",event=>{
  const element=event.target.closest("button[data-act]");
  if(!element)return;
  task(element,async()=>{
    const act=element.dataset.act;
    if(act==="fixture")return batchResult(await api("/api/fixture",{lines:Number(val("fixture-lines"))}));
    if(act==="carrier")return batchResult(await api("/api/carrier",{}));
    if(act==="replay")return batchResult(await api("/api/replay",{batch:batch().id,generation:Number(val("replay-generation"))}));
    if(act==="prev" || act==="next")ctx.page+=act==="next"?1:-1;
    if(act==="open-draft"){ctx.draft={id:element.dataset.id,revision:Number(element.dataset.revision)};ctx.impact=null;ctx.explanation=null;}
    if(act==="explain"){
      ctx.explanation=await api("/api/explain",{id:ctx.draft.id,revision:ctx.draft.revision,mode:val("mode")||"auto"});
    }
    if(act==="simulate" || act==="approve"){
      const data={id:ctx.draft.id,revision:ctx.draft.revision,actor:val("reviewer"),batch:val("studio-batch")};
      if(act==="simulate")ctx.impact=await api("/api/simulate",data);
      else {
        data.confirmed=get("approval").checked;
        ctx.draft=await api("/api/approve",data);
        notify("Revision approved and active for subsequent validations.");
      }
    }
    if(act==="revision"){
      const {kind,code,other_code,limit,effective,expires,description,id}=ctx.draft;
      ctx.edit={kind,code,other_code,limit,effective,expires,description};ctx.revise=id;
    }
    if(act==="reload" || act==="rollback"){
      const result=await api("/api/"+act,{actor:val("reload-actor"),bundle:val("bundle")});
      notify(`Registry generation ${result.generation} published.`);
      ctx.compare=null;
    }
    if(act==="benchmark")await api("/api/benchmark",{lines:Number(val("bench-lines"))});
    await refresh();
    await render();
    if(act==="revision")get("structured-json").closest("details").open=true;
  });
});
window.addEventListener("hashchange",()=>{render();main.focus();});
render();
