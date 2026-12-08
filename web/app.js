"use strict";
const el = id => document.getElementById(id);
const groups = ["SEO", "Accessibility", "Performance", "Security"];
const key = "sitefolio.history.v1";
let historyRows = [];
try { historyRows = JSON.parse(localStorage.getItem(key)) || []; } catch {}
if (!Array.isArray(historyRows)) historyRows = [];
historyRows = historyRows.filter(row => row && row.created > Date.now() - 7 * 86400000);
let current, generation = 0;

function node(tag, text, cls) {
  const item = document.createElement(tag);
  item.textContent = text;
  if (cls) item.className = cls;
  return item;
}
function save() {
  try { localStorage.setItem(key, JSON.stringify(historyRows)); } catch {}
  renderHistory();
}
function renderHistory() {
  const list = el("recent");
  list.replaceChildren();
  for (const row of historyRows) {
    const btn = node("button", "", "row");
    btn.append(node("strong", row.url), node("small", new Date(row.created).toLocaleString()));
    btn.onclick = () => openRun(row);
    list.append(btn);
  }
  if (!historyRows.length) list.append(node("p", "Your first audit will appear here. Reports are available in this browser for seven days.", "empty"));
}
function renderFindings() {
  const list = el("findings");
  list.replaceChildren();
  const filter = el("filter").value;
  const checks = current.checks.filter(c => filter === "All checks" || c.passed === (filter === "Passed"));
  checks.sort((a,b) => Number(a.passed) - Number(b.passed) || Number(b.priority === "High") - Number(a.priority === "High"));
  for (const c of checks) {
    const detail = document.createElement("details");
    const summary = node("summary", "");
    summary.append(node("b", c.passed ? "Passed" : c.priority), document.createTextNode(c.group + " · " + c.name));
    detail.append(summary, node("p", "Evidence · " + c.evidence));
    if (!c.passed) detail.append(node("p", "Next action · " + c.fix));
    list.append(detail);
  }
  if (checks.length && !checks[0].passed) list.firstChild.open = true;
  if (!checks.length) list.append(node("p", "No checks match this view.", "empty"));
}
function report(data, row) {
  current = data;
  el("report").hidden = false;
  el("reportLabel").textContent = row ? "AUDIT REPORT" : "SAMPLE REPORT";
  el("reportTitle").textContent = data.title || new URL(data.url).hostname;
  el("meta").textContent = data.url + " · HTML inspection · " + (row ? new Date(row.created).toLocaleString() : "Illustrative data");
  el("metrics").replaceChildren();
  for (const group of groups) {
    const checks = data.checks.filter(c => c.group === group);
    const card = node("div", group, "metric");
    card.append(node("strong", checks.filter(c => c.passed).length + "/" + checks.length), node("small", "checks passed"));
    el("metrics").append(card);
  }
  el("signals").textContent = data.signals.map(([name, evidence]) => name + " · " + evidence).join(" | ") || "No supported technology markers detected.";
  el("comparison").textContent = "";
  el("coverage").replaceChildren();
  if (data.actions?.length) {
    el("coverage").append(node("h3","Recommended fixes"));
    const list=node("ol","");
    data.actions.forEach(a => list.append(node("li",a.text)));
    el("coverage").append(list);
  }
  if (data.pages) {
    el("coverage").append(node("h3", data.partial ? "Project coverage · partial results" : "Project coverage"));
    for (const page of data.pages) {
      const panel=node("details","");
      panel.append(node("summary", page.url));
      if (page.error) panel.append(node("p",page.error));
      else for (const c of page.checks) panel.append(node("p",(c.passed ? "Passed" : c.priority)+" · "+c.name+" — "+c.evidence+(c.passed ? "" : " "+c.fix)));
      el("coverage").append(panel);
    }
    if (data.modules?.lab) {
      el("coverage").append(node("h3","Mobile Lighthouse · "+data.modules.lab));
      for (const [name,value] of Object.entries({...data.labScores,...data.lab})) el("coverage").append(node("p",name+" · "+value));
    }
    if (data.modules?.ai) el("coverage").append(node("p","AI prioritization · "+data.modules.ai));
    if (data.regressions) el("comparison").textContent="Since the previous primary-page audit · Newly failing: "+(data.regressions.join(", ") || "none")+" · Resolved: "+(data.resolved.join(", ") || "none");
  }
  if (row && !row.project) {
    const previous = historyRows.find(r => r.created < row.created && r.finalUrl === data.url && r.version === data.version && r.outcomes);
    if (previous) {
      const resolved = data.checks.filter(c => c.passed && previous.outcomes[c.id] === false);
      const regressions = data.checks.filter(c => !c.passed && previous.outcomes[c.id] === true);
      el("comparison").textContent = "Since the previous audit · " + resolved.length + " resolved · " + regressions.length + " newly failing";
    }
  }
  el("rerun").hidden = !row || !!row.project;
  el("filter").value = "Needs attention";
  renderFindings();
  el("reportTitle").focus();
}
async function openRun(row) {
  const session = ++generation;
  el("report").hidden = true;
  el("status").textContent = "Loading audit…";
  try {
    while (session === generation) {
      const res = await fetch("/api/audits/" + row.id, {headers:row.token ? {Authorization:"Bearer " + row.token} : {}});
      const data = await res.json();
      if (session !== generation) return;
      if (!res.ok || data.state === "failed") throw Error(data.error || data.result?.error || "Audit failed.");
      if (data.state === "complete") {
        row.finalUrl = data.result.url;
        row.version = data.result.version;
        row.outcomes = Object.fromEntries(data.result.checks.map(c => [c.id, c.passed]));
        if (!row.project) save();
        row.created=data.created*1000;
        el("status").textContent = "Audit complete.";
        report(data.result, row);
        return;
      }
      el("status").textContent = ({queued:"Waiting for a worker…",fetching:"Reading the page…",analyzing:"Checking page evidence…"})[data.state];
      await new Promise(resolve => setTimeout(resolve, 800));
    }
  } catch (err) { if (session === generation) el("status").textContent = err.message; }
}
el("form").onsubmit = async event => {
  event.preventDefault();
  el("run").disabled = true;
  el("status").textContent = "Submitting page…";
  const url = el("url").value.trim();
  try {
    const response = await fetch("/api/audits", {method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({url})});
    const result = await response.json();
    if (!response.ok) throw Error(result.error || "Unable to submit audit.");
    const row = {url, created:Date.now(), id:result.id, token:result.token};
    historyRows.unshift(row);
    historyRows = historyRows.slice(0, 50);
    save();
    await openRun(row);
  } catch (err) { el("status").textContent = err.message; }
  finally { el("run").disabled = false; }
};
el("filter").onchange = renderFindings;
el("rerun").onclick = () => { el("url").value = current.url; el("form").requestSubmit(); };
el("export").onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(current,null,2)], {type:"application/json"}));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "sitefolio-report.json";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url),1000);
};
el("sample").onclick = () => {
  generation++;
  el("status").textContent = "Viewing an illustrative report.";
  report({title:"Studio North",url:"https://example.com/studio",signals:[],checks:[
    {group:"SEO", name:"Page title",passed:true,evidence:"Studio North — Independent design studio"},
    {group:"Accessibility",name:"Image alternatives",passed:false,priority:"High",evidence:"2 of 8 images lack alt attributes.",fix:"Describe the two project images in context."},
    {group:"Performance",name:"HTML transfer size",passed:true,evidence:"32,056 bytes of uncompressed HTML."},
    {group:"Security",name:"HTTPS connection",passed:true,evidence:"TLS certificate verified."}
  ]}, null);
};
renderHistory();
const projectReport=new URLSearchParams(location.search).get("report");
if (projectReport && /^[a-f0-9]{32}$/.test(projectReport)) openRun({id:projectReport,project:true});
