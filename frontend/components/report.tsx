"use client";
import {useState} from "react";
import {Download, RotateCw} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Card} from "@/components/ui/card";
import {Badge} from "@/components/ui/badge";
import {Label} from "@/components/ui/label";
import {NativeSelect,NativeSelectOption} from "@/components/ui/native-select";
import {Accordion,AccordionItem,AccordionTrigger,AccordionContent} from "@/components/ui/accordion";
import {categories, type Report,type Check} from "@/lib/sitefolio";

function Evidence({check}:{check:Check}){
  return <div className="stack"><p><strong>Evidence</strong> · {check.evidence}</p>{!check.passed&&<p><strong>Next action</strong> · {check.fix}</p>}</div>;
}
export function AuditReport({data,sample,stamp,rerun}:{data:Report;sample:boolean;stamp:string;rerun?:()=>void}){
  const [filter,setFilter]=useState("Needs attention");
  const checks=data.checks.filter(c=>filter==="All checks"||c.passed===(filter==="Passed")).sort((a,b)=>Number(a.passed)-Number(b.passed)||Number(b.priority==="High")-Number(a.priority==="High"));
  function download(){
    const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    const link=document.createElement("a");link.href=url;link.download="sitefolio-report.json";link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  return <section className="band stack-lg break"><div className="bar"><div><p className="kicker">{sample?"Sample report":"Audit report"}</p><h2>{data.title||data.url}</h2><p className="muted">{data.url} · {stamp}</p></div><div className="line">{rerun&&<Button variant="outline" onClick={rerun}><RotateCw/>Run again</Button>}<Button variant="outline" onClick={download}><Download/>Export JSON</Button></div></div>
  {data.siteSummary&&<Card className="pad"><h3>Site overview</h3><p>{data.siteSummary.scanned} pages scanned · {data.siteSummary.issues} distinct issues{data.siteSummary.failed? ` · ${data.siteSummary.failed} pages unavailable`:""}</p><small className="muted">Checks reflect pages scanned in this run.</small></Card>}
  {!!data.siteFindings?.length&&<div><h3>Fix first across this site</h3><div className="stack">{data.siteFindings.slice(0,5).map(item=><Card className="pad stack gap-1" key={item.id}><p><Badge variant="secondary">{item.priority}</Badge> <strong>{item.name}</strong></p><p>{item.fix}</p><small className="muted">Affects {item.pages.length} {item.pages.length===1?"page":"pages"} · {item.pages.join(", ")}</small></Card>)}</div></div>}
  <div className="metrics">{categories.map(name=>{const siteChecks=data.pages?data.pages.flatMap(p=>"checks" in p?p.checks:[]):data.checks;const items=siteChecks.filter(c=>c.group===name);return <Card key={name} className="pad gap-1"><span>{name}</span><strong>{items.filter(c=>c.passed).length}/{items.length}</strong><small className="muted">Checks passed {data.pages?"across pages":""}</small></Card>})}</div>
  <div className="bar"><div><h3>{data.pages?"Page findings":"Findings"}</h3>{data.pages&&<small className="muted">{data.url}</small>}</div><div className="line"><Label htmlFor="filter">Show</Label><NativeSelect id="filter" value={filter} onChange={e=>setFilter(e.target.value)}>{["Needs attention","Passed","All checks"].map(s=><NativeSelectOption key={s}>{s}</NativeSelectOption>)}</NativeSelect></div></div>
  {checks.length?<Accordion type="multiple" defaultValue={[checks[0].id]}>{checks.map(c=><AccordionItem value={c.id} key={c.id}><AccordionTrigger><span><Badge variant="secondary">{c.passed?"Passed":c.priority}</Badge> {c.group} · {c.name}</span></AccordionTrigger><AccordionContent><Evidence check={c}/></AccordionContent></AccordionItem>)}</Accordion>:<p>No checks match this view.</p>}
  {!!data.actions?.length&&<div><h3>Recommended fixes</h3><ol className="list-decimal pl-6">{data.actions.map(a=><li key={a.rule}>{a.text}</li>)}</ol></div>}
  {data.pages&&<div><h3>Project coverage{data.partial?" · partial results":""}</h3><Accordion type="multiple">{data.pages.map((p,i)=><AccordionItem value={String(i)} key={i}><AccordionTrigger>{p.url}</AccordionTrigger><AccordionContent>{"error" in p?p.error:p.checks.map(c=><div className="py-2" key={c.id}><strong>{c.name} · {c.passed?"Passed":c.priority}</strong><Evidence check={c}/></div>)}</AccordionContent></AccordionItem>)}</Accordion></div>}
  {data.modules?.lab&&<div><h3>Mobile Lighthouse · {data.modules.lab}</h3>{Object.entries({...data.labScores,...data.lab}).map(([key,val])=><p key={key}>{key} · {val}</p>)}</div>}
  {data.lighthouse&&<div className="stack"><p className="muted">Measured {data.lighthouse.analyzedAt||"during this run"} · Lighthouse {data.lighthouse.version||"version unavailable"} · mobile lab</p>{data.lighthouse.finalUrl&&data.lighthouse.finalUrl!==data.lighthouse.requestedUrl&&<p>Final page: {data.lighthouse.finalUrl}</p>}{data.lighthouse.opportunities.map(o=><Card className="pad" key={o.id}><strong>{o.name}</strong><p>Potential savings: {o.savingsMs} ms {o.display&&" · "+o.display}</p></Card>)}</div>}
  <div className="stack"><h3>Technology and advisory check</h3>
  {data.technologies?.length?data.technologies.map(t=><Card key={t.name} className="pad gap-1"><p><strong>{t.name}</strong>{t.version?" · "+t.version:" · version unknown"}</p><small className="muted">Evidence: {t.evidence} · {t.confidence} confidence</small></Card>):<p>No supported technology markers detected.</p>}
  {data.advisories&&<><p className="muted">OSV check: {data.advisories.status} · {new Date(data.advisories.checkedAt).toLocaleString()}</p>{data.advisories.coverage.map(c=><p key={c.name}>{c.name} {c.version||""} · {c.status}</p>)}
  {data.advisories.status==="complete"&&data.advisories.items.length===0&&data.advisories.coverage.some(c=>c.status==="queried")&&<p>No matching OSV advisory was returned for the exact versions checked.</p>}
  {data.advisories.items.map(v=><Card key={v.technology+v.id} className="pad stack gap-1"><p><Badge variant="secondary">{v.recent?"Published recently":"Advisory"}</Badge> <strong>{v.technology} {v.version}</strong></p><p>{v.summary||v.id}</p><p>{v.fixedVersions.length?"Fixed versions listed: "+v.fixedVersions.join(", "):"Review the advisory for affected and fixed versions."}</p><a className="underline" href={v.source} target="_blank" rel="noopener noreferrer">Review {v.id} ↗</a></Card>)}
  {data.advisories.items.length>0&&<p className="muted">A public script filename is an indication of version. Confirm the deployed package before updating.</p>}</>}
  </div>
  {data.modules?.lab==="complete"&&<div><h3>Real-user experience</h3>{Object.keys(data.field||{}).length?<><p>{data.fieldScope}</p>{Object.entries(data.field||{}).map(([k,v])=><p key={k}>{k.replaceAll("_"," ")} · {v}</p>)}</>:<p>Field data unavailable for this page.</p>}{data.labFindings?.map((f,i)=><p key={i}><strong>{f.name}</strong> · {f.evidence}</p>)}</div>}
  {data.regressions&&<p>Since the previous run · Newly failing: {data.regressions.join(", ")||"none"} · Resolved: {data.resolved?.join(", ")||"none"}</p>}</section>;
}
