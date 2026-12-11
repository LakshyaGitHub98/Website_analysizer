"use client";
import {useState} from "react";
import {Download, RotateCw, Search} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Card} from "@/components/ui/card";
import {Badge} from "@/components/ui/badge";
import {Label} from "@/components/ui/label";
import {Input} from "@/components/ui/input";
import {NativeSelect,NativeSelectOption} from "@/components/ui/native-select";
import {Accordion,AccordionItem,AccordionTrigger,AccordionContent} from "@/components/ui/accordion";
import {categories, type Report,type Check} from "@/lib/sitefolio";
import {fixPlanMarkdown,reportIssues} from "@/lib/report-plan";

function Evidence({check}:{check:Check}){
  return <div className="stack"><p><strong>Evidence</strong> · {check.evidence}</p>{!check.passed&&<p><strong>Next action</strong> · {check.fix}</p>}</div>;
}
export function AuditReport({data,sample,stamp,rerun}:{data:Report;sample:boolean;stamp:string;rerun?:()=>void}){
  const [filter,setFilter]=useState("Needs attention");
  const [category,setCategory]=useState("All categories");
  const [query,setQuery]=useState("");
  const issues=reportIssues(data);
  const siteChecks=data.pages?data.pages.flatMap(page=>"checks" in page?page.checks:[]):data.checks;
  const sections=[
    ["report-overview","Overview"],
    ["report-checks","Page checks"],
    ...(data.pages?[["report-coverage","Coverage"]]:[]),
    ...(data.browser?[["report-browser","Playwright"]]:[]),
    ...(data.modules?.lab||data.lighthouse?[["report-lab","Lighthouse"]]:[]),
    ["report-technology","Technology"],
  ];
  const checks=data.checks.filter(c=>(filter==="All checks"||c.passed===(filter==="Passed"))&&(category==="All categories"||c.group===category)&&`${c.name} ${c.evidence} ${c.fix}`.toLowerCase().includes(query.toLowerCase())).sort((a,b)=>Number(a.passed)-Number(b.passed)||Number(b.priority==="High")-Number(a.priority==="High"));
  function download(content:string,type:string,name:string){
    const url=URL.createObjectURL(new Blob([content],{type}));
    const link=document.createElement("a");link.href=url;link.download=name;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <section className="band stack-lg break audit-report"><div className="bar report-heading"><div>{sample && <p className="sample-label">Sample report</p>}<h2>{data.title||data.url}</h2><p className="muted">{data.url} · {stamp}</p></div><div className="line">{rerun&&<Button variant="outline" onClick={rerun}><RotateCw/>Run again</Button>}<details className="export"><summary>Export report</summary><div className="export-options"><Button variant="outline" onClick={()=>download(fixPlanMarkdown(data,stamp),"text/markdown","sitefolio-fix-plan.md")}><Download/>Download fix plan</Button><Button variant="outline" onClick={()=>download(JSON.stringify(data,null,2),"application/json","sitefolio-report.json")}><Download/>JSON</Button></div></details></div></div>

  <Card id="report-overview" className="pad stack report-overview"><div className="bar"><div><h3>{issues.length?`${issues.length} issue${issues.length===1?"":"s"} to review`:"No issues found in scanned pages"}</h3></div><p className="muted">{data.siteSummary?.scanned??1} page{(data.siteSummary?.scanned??1)===1?"":"s"} checked{data.siteSummary?.failed?` · ${data.siteSummary.failed} unavailable`:""}</p></div>{data.siteSummary?.failed?<p>Some pages could not be checked. Review project coverage below before treating this report as complete.</p>:null}
    {!!issues.length&&<Accordion type="single" collapsible className="fix-list">
      {issues.map(issue=><AccordionItem key={issue.id} value={issue.id}>
        <AccordionTrigger><span className="fix-heading" data-priority={issue.priority}><small>{issue.priority} priority</small><strong>{issue.name}</strong><span>{issue.pages.length} {issue.pages.length===1?"page":"pages"}</span></span></AccordionTrigger>
        <AccordionContent><p className="fix-action">{issue.fix}</p>
          <ul className="fix-evidence">{issue.pages.map(url=>{
            const page=data.pages?.find(item=>item.url===url && "checks" in item);
            const evidence=page && "checks" in page ? page.checks.find(check=>check.id===issue.id && !check.passed)?.evidence : issue.evidence;
            return <li key={url}><strong>{url}</strong><p>{evidence}</p></li>;
          })}</ul>
        </AccordionContent>
      </AccordionItem>)}
    </Accordion>}
  </Card>
  <nav aria-label="Report sections" className="report-nav">
    {sections.map(([id,label])=><Button key={id} variant="ghost" size="sm" asChild><a href={"#"+id}>{label}</a></Button>)}
  </nav>
  <label className="report-jump">Jump to section
    <NativeSelect defaultValue="" onChange={event => {
      location.hash = event.target.value;
      event.target.value = "";
    }}>
      <NativeSelectOption value="" disabled>Select section</NativeSelectOption>
      {sections.map(([id, label]) => <NativeSelectOption key={id} value={id}>{label}</NativeSelectOption>)}
    </NativeSelect>
  </label>
  <div className="metrics">
    {categories.map(name=>{
      const items=siteChecks.filter(check=>check.group===name);
      const passed = items.filter(check => check.passed).length;
      return <a key={name} href="#report-checks" aria-label={name + ", " + passed + " of " + items.length + " checks passed"}
        aria-current={category === name ? "true" : undefined}
        onClick={() => {setCategory(name); setQuery(""); setFilter("All checks");}}>
        {name} <strong>{passed}/{items.length}</strong>
      </a>;
    })}
  </div>
  <div id="report-checks" className="bar report-checks"><div><h3>{data.pages?"Primary page checks":"Page checks"}</h3>{data.pages&&<small className="muted">{data.url}</small>}</div><div className="line check-filters"><Label htmlFor="filter">Show</Label><NativeSelect id="filter" value={filter} onChange={e=>setFilter(e.target.value)}>{["Needs attention","Passed","All checks"].map(s=><NativeSelectOption key={s}>{s}</NativeSelectOption>)}</NativeSelect><Label htmlFor="category">Category</Label><NativeSelect id="category" value={category} onChange={e=>setCategory(e.target.value)}>{["All categories",...categories].map(s=><NativeSelectOption key={s}>{s}</NativeSelectOption>)}</NativeSelect><div className="relative"><Search aria-hidden="true" className="search-icon"/><Input aria-label="Search checks" placeholder="Search checks" value={query} onChange={e=>setQuery(e.target.value)} className="pl-9"/></div></div></div>
  {checks.length?<Accordion type="multiple" defaultValue={[checks[0].id]}>{checks.map(c=><AccordionItem value={c.id} key={c.id}><AccordionTrigger><span><Badge variant="secondary">{c.passed?"Passed":c.priority}</Badge> {c.group} · {c.name}</span></AccordionTrigger><AccordionContent><Evidence check={c}/></AccordionContent></AccordionItem>)}</Accordion>:<div className="bar empty-checks"><p>No checks match this view.</p><Button size="sm" variant="outline" onClick={()=>{setFilter("All checks");setCategory("All categories");setQuery("");}}>Show all checks</Button></div>}
  {data.pages&&<div id="report-coverage"><h3>Project coverage{data.partial?" · partial results":""}</h3><Accordion type="multiple">{data.pages.map((p,i)=><AccordionItem value={String(i)} key={i}><AccordionTrigger>{p.url}</AccordionTrigger><AccordionContent>{"error" in p?p.error:p.checks.map(c=><div className="py-2" key={c.id}><strong>{c.name} · {c.passed?"Passed":c.priority}</strong><Evidence check={c}/></div>)}</AccordionContent></AccordionItem>)}</Accordion></div>}
  {data.browser&&<div id="report-browser" className="stack"><div><h3>Playwright mobile snapshot · {data.browser.status}</h3><p className="muted">{data.browser.scope||data.browser.reason} · 390 px viewport</p></div>{data.browser.blockedRequests? <p>External requests blocked: {data.browser.blockedRequests}. This snapshot may miss content loaded by external scripts. Do not treat passed checks as a full browser audit.</p>:null}{data.browser.checks?.map(check=><Card className="pad stack gap-1" key={check.id}><div className="line"><Badge variant="secondary">{check.passed?"Passed":"Review"}</Badge><strong>{check.name}</strong></div><p>{check.evidence}</p>{!check.passed&&<p><strong>Next action</strong> · {check.fix}</p>}</Card>)}{!!data.browser.errors?.length&&<Accordion type="single" collapsible><AccordionItem value="errors"><AccordionTrigger>Browser errors ({data.browser.errors.length})</AccordionTrigger><AccordionContent><p className="muted">Errors may be caused by blocked external resources in this snapshot.</p>{data.browser.errors.map((error,index)=><code key={index}>{error}</code>)}</AccordionContent></AccordionItem></Accordion>}</div>}
  {data.modules?.lab&&<div id="report-lab"><h3>Mobile Lighthouse · {data.modules.lab}</h3>{Object.entries({...data.labScores,...data.lab}).map(([key,val])=><p key={key}>{key} · {val}</p>)}</div>}
  {data.lighthouse&&<div id={data.modules?.lab?undefined:"report-lab"} className="stack"><p className="muted">Measured {data.lighthouse.analyzedAt||"during this run"} · Lighthouse {data.lighthouse.version||"version unavailable"} · mobile lab</p>{data.lighthouse.finalUrl&&data.lighthouse.finalUrl!==data.lighthouse.requestedUrl&&<p>Final page: {data.lighthouse.finalUrl}</p>}{data.lighthouse.opportunities.map(o=><Card className="pad" key={o.id}><strong>{o.name}</strong><p>Potential savings: {o.savingsMs} ms {o.display&&" · "+o.display}</p></Card>)}</div>}
  <div id="report-technology" className="stack"><h3>Technology and advisory check</h3>
  {data.technologies?.length?data.technologies.map(t=><Card key={t.name} className="pad gap-1"><p><strong>{t.name}</strong>{t.version?" · "+t.version:" · version unknown"}</p><small className="muted">Evidence: {t.evidence} · {t.confidence} confidence</small></Card>):<p>No supported technology markers detected.</p>}
  {data.advisories&&<><p className="muted">OSV check: {data.advisories.status} · {new Date(data.advisories.checkedAt).toLocaleString()}</p>{data.advisories.coverage.map(c=><p key={c.name}>{c.name} {c.version||""} · {c.status}</p>)}
  {data.advisories.status==="complete"&&data.advisories.items.length===0&&data.advisories.coverage.some(c=>c.status==="queried")&&<p>No matching OSV advisory was returned for the exact versions checked.</p>}
  {data.advisories.items.map(v=><Card key={v.technology+v.id} className="pad stack gap-1"><p><Badge variant="secondary">{v.recent?"Published recently":"Advisory"}</Badge> <strong>{v.technology} {v.version}</strong></p><p>{v.summary||v.id}</p><p>{v.fixedVersions.length?"Fixed versions listed: "+v.fixedVersions.join(", "):"Review the advisory for affected and fixed versions."}</p><a className="underline" href={v.source} target="_blank" rel="noopener noreferrer">Review {v.id} ↗</a></Card>)}
  {data.advisories.items.length>0&&<p className="muted">A public script filename is an indication of version. Confirm the deployed package before updating.</p>}</>}
  </div>
  {data.modules?.lab==="complete"&&<div><h3>Real-user experience</h3>{Object.keys(data.field||{}).length?<><p>{data.fieldScope}</p>{Object.entries(data.field||{}).map(([k,v])=><p key={k}>{k.replaceAll("_"," ")} · {v}</p>)}</>:<p>Field data unavailable for this page.</p>}{data.labFindings?.map((f,i)=><p key={i}><strong>{f.name}</strong> · {f.evidence}</p>)}</div>}
  {data.regressions&&<p>Since the previous run · Newly failing: {data.regressions.join(", ")||"none"} · Resolved: {data.resolved?.join(", ")||"none"}</p>}</section>;
}
