"use strict";
const assert = require("node:assert/strict");
const { spawn } = require("node:child_process");
const fs = require("node:fs/promises");
const path = require("node:path");

const [phase = "after", url = "http://127.0.0.1:8787/", out = "work/redesign-evidence"] = process.argv.slice(2);
const chrome = process.env.CHROME_BIN || "C:/Program Files/Google/Chrome/Application/chrome.exe";
const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
const chromeArgs = ["--headless=new", "--disable-gpu", "--no-first-run", "--disable-background-timer-throttling",
  "--disable-renderer-backgrounding", "--remote-debugging-port=0", "--user-data-dir=" + path.resolve(out, "chrome-" + Date.now()), "about:blank"];
const proc = spawn(chrome, chromeArgs, { windowsHide:true, stdio:["ignore", "ignore", "pipe"] });
const pages = ["home","claims-overview","claims-explorer","claims-validate","claims-studio","claims-registry",
  "claims-reload","claims-bench","claims-sources","policy","risk","audit"];
let ws;
const root = path.resolve(out, phase);
const checks = { phase, routes: [], errors: [], httpFailures: [], viewports: [], workflows: [] };

async function endpoint(){
  return new Promise((resolve, reject)=>{
    const timer = setTimeout(()=>reject(Error("Chrome debugger did not start")),15000);
    proc.once("error",reject);
    proc.stderr.on("data", data=>{
      const uri = String(data).match(/DevTools listening on ws:\/\/127\.0\.0\.1:\d+/)?.[0];
      if(uri){ clearTimeout(timer); resolve(uri.replace("DevTools listening on ws:","http:")); }
    });
  });
}

async function run(){
  await fs.mkdir(root,{recursive:true});
  const service = await endpoint();
  const tabs = await (await fetch(service + "/json/list")).json();
  ws = new WebSocket(tabs.find(item=>item.type==="page").webSocketDebuggerUrl);
  await new Promise((resolve,reject)=>{ ws.addEventListener("open",resolve,{once:true}); ws.addEventListener("error",reject,{once:true}); });
  let id = 0;
  const pending = new Map();
  ws.addEventListener("message", event=>{
    const d = JSON.parse(event.data);
    if(pending.has(d.id)){
      const handler = pending.get(d.id);
      pending.delete(d.id);
      if(d.error) handler.reject(Error(JSON.stringify(d.error))); else handler.resolve(d.result);
    } else if(d.method==="Runtime.exceptionThrown") checks.errors.push(d.params.exceptionDetails.text);
    else if(d.method==="Log.entryAdded" && d.params.entry.level==="error" && d.params.entry.source!=="network") checks.errors.push(d.params.entry.text);
    else if(d.method==="Network.responseReceived" && d.params.response.status>=400){
      checks.httpFailures.push({path:new URL(d.params.response.url).pathname,status:d.params.response.status});
    }
  });
  const send = (method, params={}) => new Promise((resolve,reject)=>{
    const key=++id, timeout = setTimeout(()=>{pending.delete(key); reject(Error("CDP timed out: "+method));},12000);
    pending.set(key,{resolve:d=>{clearTimeout(timeout);resolve(d);},reject:e=>{clearTimeout(timeout);reject(e);}});
    ws.send(JSON.stringify({id:key,method,params}));
  });
  const evaluate = async expression => {
    const d = await send("Runtime.evaluate",{expression,awaitPromise:true,returnByValue:true,userGesture:true});
    if(d.exceptionDetails) throw Error(d.exceptionDetails.exception?.description || expression);
    return d.result.value;
  };
  const until = async(expression, timeout=10000)=>{
    const end = Date.now()+timeout;
    while(Date.now()<end){if(await evaluate(expression)) return; await pause(100);}
    throw Error("Timed out: "+expression+" | "+await evaluate("document.querySelector('main')?.innerText.slice(0,350)"));
  };
  const viewport = (width,height)=>send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:1,mobile:width<600});
  const show = async route=>{
    await evaluate("location.hash="+JSON.stringify("#"+route)+";true");
    await until("typeof ctx!=='undefined' && ctx.state && document.querySelector('main h1') && !document.querySelector('main [role=alert]')");
    await pause(180);
    return evaluate("({title:document.querySelector('main h1').textContent, headings:[...document.querySelectorAll('main h2')].map(x=>x.textContent), controls:[...document.querySelectorAll('main button, main summary,main a,main input,main select')].length, tables:document.querySelectorAll('main table').length, charts:document.querySelectorAll('main [role=img]').length})");
  };
  const capture = async name => {
    const {data}=await send("Page.captureScreenshot",{format:"png",fromSurface:true});
    await fs.writeFile(path.join(root,name+".png"),Buffer.from(data,"base64"));
  };
  const click = selector => evaluate("document.querySelector("+JSON.stringify(selector)+").click(); true");
  const change = (selector, value) => set(selector,value,true);
  const set = (selector,value,emit=false) => evaluate("(()=>{const el=document.querySelector("+JSON.stringify(selector)+");el.value="+JSON.stringify(value)+";"+(emit?"el.dispatchEvent(new Event('change',{bubbles:true}));":"")+"return true})()");
  const file = (selector,name,type,content)=>evaluate("(()=>{const dt=new DataTransfer();dt.items.add(new File(["+JSON.stringify(content)+"],"+JSON.stringify(name)+",{type:"+JSON.stringify(type)+"}));document.querySelector("+JSON.stringify(selector)+").files=dt.files;return true})()");
  await send("Runtime.enable");
  await send("Log.enable");
  await send("Network.enable");
  await send("Page.enable");
  await viewport(1440,960);
  await send("Page.navigate",{url});
  await until("typeof ctx!=='undefined' && ctx.state && document.querySelector('main h1')");
  for(const r of pages){
    const d = await show(r);
    checks.routes.push({route:r,...d});
    await capture(r);
  }
  assert.equal(new Set(checks.routes.map(x=>x.title)).size,pages.length);
  if(phase!=="before"){
    const done = description => checks.workflows.push(description);
    const visible = el => "Boolean(document.querySelector("+JSON.stringify(el)+")?.getClientRects().length)";
    const enter = async key =>{
      const code = {Escape:27,Enter:13}[key];
      await send("Input.dispatchKeyEvent",{type:"keyDown",key,code:key,windowsVirtualKeyCode:code});
      await send("Input.dispatchKeyEvent",{type:"keyUp",key,code:key,windowsVirtualKeyCode:code});
    };
    const settle = () => until("document.querySelector('main').getAttribute('aria-busy')==='false'");
    const act = name => click("[data-act='"+name+"']");
    const downloads = path.join(root,"downloads-" + Date.now());
    const fileExists = async name => fs.stat(path.join(downloads,name)).then(()=>true,()=>false);
    const waitDownloaded = async name => {
      for(let i=0;i<40;i++){if(await fileExists(name)) return;await pause(150);}
      throw Error("Download missing: "+name);
    };
    await fs.mkdir(downloads,{recursive:true});
    await send("Page.setDownloadBehavior",{behavior:"allow",downloadPath:downloads});

    await show("home");
    assert.equal(await evaluate("document.querySelectorAll('#nav > .nav-link').length"),5);
    assert.equal(await evaluate("ctx.state.can_modify"),false);
    const publicBatch = await evaluate("ctx.state.batches[0].id");
    await click("a[data-audit-item]");
    await until("location.hash==='#audit' && document.querySelector('main details[open] .explain')");
    done("Overview links to the specific finding and opens its evidence");
    await show("claims-validate");
    assert.equal(await evaluate("document.querySelector('[data-act=run-fixture]').disabled"),true);
    assert.equal(await evaluate("document.querySelector('#csv-file').disabled"),true);
    await click("#auth-toggle");
    await until("document.querySelector('#access-dialog').open");
    await set("#access-token","invalid-test-token");
    await click("#access-submit");
    await until("!document.querySelector('#access-error').hidden");
    assert.equal(await evaluate("ctx.state.can_modify"),false);
    assert(process.env.CLAIMGUARD_ADMIN_TOKEN,"Set the local synthetic operator token before running the browser suite");
    await set("#access-token",process.env.CLAIMGUARD_ADMIN_TOKEN);
    await click("#access-submit");
    await until("ctx.state?.can_modify===true && document.querySelector('main').getAttribute('aria-busy')==='false'");
    assert.notEqual(await evaluate("ctx.state.batches[0].id"),publicBatch);
    done("Read-only view, invalid access error, operator unlock and workspace isolation");

    await act("run-fixture");
    await until("ctx.state.batches.some(b=>b.id===ctx.batch && b.name==='Synthetic fixture batch')");
    await settle();
    const fixture = await evaluate("ctx.state.batches.find(b=>b.id===ctx.batch)");
    await act("batch-replay");
    await until("ctx.state.batches.find(b=>b.id===ctx.batch)?.replay_of==="+JSON.stringify(fixture.id));
    assert.equal(await evaluate("ctx.state.batches.find(b=>b.id===ctx.batch).generation"),fixture.generation);
    await settle();
    await file("#csv-file","qa-claims.csv","text/csv","claim_id,line_id,provider_id,beneficiary_id,service_date,code,units\nUITest,1,P01,B01,2026-10-17,A1002,6\n");
    await click("#f-upload button");
    await until("ctx.state.batches.find(b=>b.id===ctx.batch)?.lines===1");
    await settle();
    done("Fixture validation, historical replay at pinned generation and CSV upload");

    await show("claims-explorer");
    await set("#q-claims","A1002");
    await click("#f-claims button");
    await until("document.querySelector('main tbody tr')?.textContent.includes('A1002') && document.querySelector('main').getAttribute('aria-busy')==='false'");
    await click("main tbody details summary");
    await until("document.querySelector('main details[open] .explain')?.innerText.includes('Timeline')");
    await click("main .compact-menu summary");
    await click("a[data-download='claims-findings.csv']");
    await waitDownloaded("claims-findings.csv");
    assert.match(await fs.readFile(path.join(downloads,"claims-findings.csv"),"utf8"),/rule_id/);
    await click("main .compact-menu summary");
    await click("a[data-download='claims-lines.csv']");
    await waitDownloaded("claims-lines.csv");
    const historyBatch=await evaluate("ctx.state.batches.find(b=>b.id===ctx.batch)");
    await set("#claims-batch",fixture.id);
    await set("#q-claims","");
    await click("#f-claims button");
    await until("ctx.batch==="+JSON.stringify(fixture.id));
    await settle();
    await act("c-next");
    await until("ctx.page===1");
    await settle();
    await act("c-prev");
    await until("ctx.page===0");
    await settle();
    await set("#q-claims","unmatched claim");
    await click("#f-claims button");
    await until("document.querySelector('main .empty')?.textContent.includes('No matching lines')");
    done("Claim search, batch selection, pagination, finding timeline, empty state and both CSV downloads");

    await show("claims-studio");
    assert.deepEqual(await evaluate("[...document.querySelector('#d-mode').options].map(x=>x.value)"),["offline","auto","groq","gemini"]);
    await act("draft-example");
    assert.match(await evaluate("document.querySelector('#d-prompt').value"),/A1002/);
    await click("#f-draft button:not([type])");
    await until("ctx.draft?.state==='draft' && document.querySelector('[data-act=d-sim]')");
    await act("d-exp");
    await until("ctx.explanation?.origin==='offline'");
    await settle();
    await act("d-sim");
    await until("ctx.impact && document.querySelector('main').innerText.includes('Rule-engine simulation')");
    await settle();
    await click("#d-confirm");
    await act("d-approve");
    await until("ctx.draft?.state==='active' && !document.querySelector('#d-confirm')");
    await capture("rule-studio-operator");
    done("Provider selection, offline draft, contextual explanation, deterministic simulation and approval");

    await show("claims-registry");
    await click("#f-cmp button");
    await until("ctx.compare && document.querySelector('main details.panel-disclosure')");
    await show("claims-reload");
    const generation = await evaluate("ctx.state.generation");
    await act("rl-pub");
    await until("ctx.state.generation>"+generation);
    await settle();
    await act("rl-back");
    await until("document.querySelector('#notice').textContent.includes('Rolled back')");
    await settle();
    const pinned = await evaluate("ctx.state.batches.find(b=>b.id==="+JSON.stringify(historyBatch.id)+")");
    assert.equal(pinned.generation,historyBatch.generation);
    done("Quarter comparison, fixture publication, rollback and historical batch preservation");

    await show("claims-bench");
    await act("bench-run");
    await until("ctx.state.benchmark_status.state==='complete'",65000);
    await settle();
    await click("a[data-download='benchmark.json']");
    await waitDownloaded("benchmark.json");
    assert.equal(JSON.parse(await fs.readFile(path.join(downloads,"benchmark.json"),"utf8")).lines,20000);
    done("Dedicated performance page, measured fixture run and JSON download");

    await show("policy");
    await change("#pol-cmp-svc","Sleep Study");
    await until("ctx.policyComp?.service==='Sleep Study' && document.querySelector('main').getAttribute('aria-busy')==='false'");
    await act("policy-source");
    await until("ctx.policyDetail?.sha256 && document.querySelector('main').innerText.includes('SHA-256')");
    await click("details.panel-disclosure summary");
    await act("policy-close");
    await settle();
    await click("[data-act=policy-tool][data-view=ask]");
    await until(visible("#pol-q"));
    await set("#pol-q","Does Payer A require prior authorization for sleep studies?");
    await click("#f-pol-ask button");
    await until("ctx.policyAnswer?.citations?.length>0 && document.querySelector('main .evidence-answer')");
    assert.match(await evaluate("document.querySelector('main .evidence-answer').innerText"),/Source excerpts/);
    await capture("policy-cited-answer");
    await set("#pol-q","quantum teleportation dental care");
    await click("#f-pol-ask button");
    await until("ctx.policyAnswer?.evidence_found===false");
    await settle();
    await click("[data-act=policy-tool][data-view=upload]");
    await until(visible("#pol-file"));
    await file("#pol-file","qa-policy.txt","text/plain","Sleep testing is covered when medically necessary. No prior authorization is required. Effective date: 2027-01-01.\n");
    await set("#pol-payer","QA Synthetic Payer");
    await set("#pol-svc-in","Sleep Study");
    await set("#pol-version","1.1");
    await click("#f-pol-up button");
    await until("ctx.policyTab==='library' && document.querySelector('main').innerText.includes('QA Synthetic Payer')");
    await set("#pol-filter","QA Synthetic Payer");
    await click("#f-pol-filter button");
    await until("ctx.policyData.policies.length===1");
    done("Policy comparison, source and hash, cited offline answer, abstention, versioned upload and library search");

    await show("risk");
    await click(".panel-disclosure summary");
    assert.equal(await evaluate("Boolean(document.querySelector('details[open] table'))"),true);
    await set("#risk-category","DATA_QUALITY");
    await click("#f-risk-filter button");
    await until("document.querySelector('#f-risk-filter').closest('.panel').querySelector('tbody')?.innerText.includes('Data quality') && ctx.riskCategory==='DATA_QUALITY'");
    await settle();
    await click("a[data-download='risk-findings.csv']");
    await waitDownloaded("risk-findings.csv");
    await act("risk-upload");
    await until(visible("#risk-file"));
    await file("#risk-file","qa-rates.csv","text/csv","hospital_name,ms_drg,rate_usd\nQA Synthetic Hospital,470,999999\n");
    await click("#f-risk-up button");
    await until("ctx.riskData?.dataset?.provenance==='USER_UPLOAD' && document.querySelector('main').getAttribute('aria-busy')==='false'");
    await act("risk-upload");
    await until(visible("#risk-file"));
    await act("risk-reset");
    await until("ctx.riskData?.dataset?.provenance==='SYNTHETIC_DEMO' && document.querySelector('main').getAttribute('aria-busy')==='false'");
    done("Rate chart and equivalent values, anomaly filters, export, normalized upload and synthetic reset");

    await show("audit");
    await change("#aud-mod","");
    await settle();
    await act("audit-next");
    await until("ctx.auditPage===1");
    await settle();
    await change("#aud-mod","risk");
    await until("ctx.auditData.items.every(item=>item.module==='risk') && document.querySelector('main').getAttribute('aria-busy')==='false'");
    const edit = "details:has([data-audit-edit])";
    await click(edit+" summary");
    const selected = await evaluate("document.querySelector('details[open] [data-st]').dataset.st");
    await set("details[open] [data-st]","Escalated");
    await set("details[open] [data-cm]","QA synthetic review note");
    await click("details[open] [data-act=aud-save]");
    await until("ctx.auditData.items.some(item=>item.item_id==="+JSON.stringify(selected)+" && item.status==='Escalated')");
    await settle();
    await change("#aud-st","Escalated");
    await until("ctx.auditData.total===1 && document.querySelector('main').getAttribute('aria-busy')==='false'");
    await click("main .compact-menu summary");
    await click("a[data-download='unified-audit.csv']");
    await waitDownloaded("unified-audit.csv");
    assert.match(await fs.readFile(path.join(downloads,"unified-audit.csv"),"utf8"),/QA synthetic review note/);
    await click("main .compact-menu summary");
    await click("a[data-report]");
    let reportTab;
    for(let i=0;i<30 && !reportTab;i++){
      reportTab=(await (await fetch(service+"/json/list")).json()).find(t=>t.title==="VeriNexxa Unified Audit Report");
      if(!reportTab) await pause(150);
    }
    assert(reportTab,"Printable report did not open");
    await fetch(service+"/json/close/"+reportTab.id);
    done("Audit pagination, module and status filters, reviewer note, CSV and printable report");
    await click("#auth-toggle");
    await until("ctx.state?.can_modify===false && document.querySelector('main').getAttribute('aria-busy')==='false'");
    const anonymousExport = await evaluate("fetch('/api/audit/export').then(r=>r.text())");
    assert(!anonymousExport.includes("QA synthetic review note"));
    assert.equal(await evaluate("sessionStorage.getItem('cg_admin_token')"),null);
    done("Lock revokes browser token and anonymous export excludes operator review");

    await show("home");
    await click("#preferences-toggle");
    await click("#theme-toggle");
    assert.equal(await evaluate("document.documentElement.dataset.theme"),"dark");
    await enter("Escape");
    assert.equal(await evaluate("!document.querySelector('#preferences').open"),true);
    await capture("dark-overview");
    await click("#preferences-toggle");
    await click("#theme-toggle");
    const localeTitles={hi:"कार्यस्थल का अवलोकन",mr:"कार्यक्षेत्राचा आढावा",es:"Resumen del espacio de trabajo",en:"Workspace overview"};
    for(const [lang,title] of Object.entries(localeTitles)){
      await change("#lang-select",lang);
      await until("document.documentElement.lang==="+JSON.stringify(lang)+" && document.querySelector('main h1')?.textContent==="+JSON.stringify(title));
      assert.equal(await evaluate("localStorage.getItem('vn_lang')"),lang);
      await capture("overview-"+lang);
    }
    await click("#tour-btn");
    for(let i=0;i<8;i++){
      await until("ctx.tourIdx==="+i+" && !document.querySelector('#tour-overlay').hidden");
      if(i<7) { await click("#tour-overlay [data-act=tour-next]"); await settle(); }
    }
    await click("#tour-overlay [data-act=tour-prev]");
    await until("ctx.tourIdx===6");
    await click("#tour-overlay [data-act=tour-close]");
    await until("document.querySelector('#tour-overlay').hidden");
    done("Both themes, four locales, persisted preferences and all eight tour steps");

    for (const [width,height] of [[1440,960],[768,1024],[390,844],[320,780]]){
      await viewport(width,height);
      for(const route of (width<600?pages:["home","claims-explorer","policy","risk","audit"])){
        await show(route);
        const measured=await evaluate("document.documentElement.scrollWidth");
        assert(measured<=width,route+" overflows at "+width+": "+measured);
        checks.viewports.push({route,width,documentWidth:measured});
      }
    }
    await viewport(390,844);
    await show("claims-explorer");
    await click("#nav-toggle");
    assert.equal(await evaluate("document.querySelector('#shell').inert"),true);
    await until("document.activeElement.id==='nav-close'");
    await capture("mobile-navigation");
    await enter("Escape");
    assert.equal(await evaluate("document.activeElement.id"),"nav-toggle");
    await evaluate("document.querySelector('.skip').focus();true");
    await enter("Enter");
    assert.equal(await evaluate("document.activeElement.id + location.hash"),"main#claims-explorer");
    done("Responsive layout, mobile drawer focus, Escape and keyboard skip link");

    const prevent = event=>{ const x=JSON.parse(event.data); if(x.method!=="Fetch.requestPaused") return;
      send("Fetch.fulfillRequest",{requestId:x.params.requestId,responseCode:503,
        responseHeaders:[{name:"Content-Type",value:"application/json"}],
        body:Buffer.from(JSON.stringify({error:"Synthetic availability check"})).toString("base64")}).catch(()=>{}); };
    ws.addEventListener("message",prevent);
    await send("Fetch.enable",{patterns:[{urlPattern:"*/api/risk/summary"}]});
    await evaluate("location.hash='#risk';true");
    await until("document.querySelector('main [role=alert]')?.textContent.includes('Synthetic availability check')");
    await send("Fetch.disable");
    ws.removeEventListener("message",prevent);
    await act("retry");
    await until("document.querySelector('main h1')?.textContent==='Risk & Anomalies'");
    done("API failure feedback and retry recovery");
    assert.deepEqual(checks.errors,[]);
    assert.deepEqual(checks.httpFailures.filter(error=>!(error.status===401 && error.path==="/api/auth/check") &&
      !(error.status===503 && error.path==="/api/risk/summary")),[]);
  }
  await viewport(390,844);
  await show("home");
  await capture("mobile-overview");
  await fs.writeFile(path.join(root,"browser-results.json"),JSON.stringify(checks,null,2)+"\n");
  console.log(JSON.stringify(checks));
}
run().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>{if(ws)ws.close();proc.kill();});
