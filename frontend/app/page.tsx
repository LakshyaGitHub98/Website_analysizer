"use client";
import {useEffect,useRef,useState} from "react";
import {ArrowRight, ArrowUpRight, Gauge, Globe2, History, LoaderCircle, ScanLine, SearchCheck, ShieldCheck, Accessibility} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {Card} from "@/components/ui/card";
import {AuditReport} from "@/components/report";
import {api,date,message,sample,type GuestRun,type Report} from "@/lib/sitefolio";

const store="sitefolio.history.v1";
function load():GuestRun[]{
  try {const rows=JSON.parse(localStorage.getItem(store)||"[]");return Array.isArray(rows)?rows.filter(r=>r?.token&&r.created>Date.now()-7*86400000):[];}catch{return [];}
}
export default function Analyzer(){
  const [url,setUrl]=useState(""),[recent,setRecent]=useState<GuestRun[]>([]),[status,setStatus]=useState("Single page · No account required"),[busy,setBusy]=useState(false);
  const [view,setView]=useState<{data:Report;stamp:string;demo?:boolean;guest?:boolean}|null>(null);
  const [failed,setFailed]=useState(false);
  const generation=useRef(0),panel=useRef<HTMLDivElement>(null);
  function remember(row:GuestRun){
    const rows=[row,...load().filter(r=>r.id!==row.id)].sort((a,b)=>b.created-a.created).slice(0,50);
    try{localStorage.setItem(store,JSON.stringify(rows));}catch{}
    setRecent(rows);
  }
  async function read(row:GuestRun,session:number){
    while(session===generation.current){
      const job=await api<{state:string;created:number;result:Report&{error?:string}}>("/api/audits/"+row.id,undefined,row.token?{Authorization:"Bearer "+row.token}:undefined);
      if(session!==generation.current)return;
      if(job.state==="failed")throw Error(job.result?.error||"Audit failed.");
      if(job.state==="complete"){
        const data=job.result;
        if(row.token){
          const prev=load().find(r=>r.created<row.created&&r.finalUrl===data.url&&r.version===data.version&&r.outcomes);
          if(prev){data.regressions=data.checks.filter(c=>!c.passed&&prev.outcomes?.[c.id]===true).map(c=>c.name);data.resolved=data.checks.filter(c=>c.passed&&prev.outcomes?.[c.id]===false).map(c=>c.name);}
          remember({...row,finalUrl:data.url,version:data.version,outcomes:Object.fromEntries(data.checks.map(c=>[c.id,c.passed]))});
        }
        setView({data,stamp:date(job.created*1000),guest:!!row.token});setStatus("Audit complete.");return;
      }
      setStatus(({queued:"Waiting for a worker…",fetching:"Reading the page…",analyzing:"Checking page evidence…"} as Record<string,string>)[job.state]||"Processing…");
      await new Promise(resolve=>setTimeout(resolve,750));
    }
  }
  async function run(input:string|GuestRun){
    const session=++generation.current;setBusy(true);setFailed(false);setView(null);setStatus("Opening audit…");
    try{
      let row:GuestRun;
      if(typeof input==="string"){const job=await api<{id:string;token:string}>("/api/audits",{url:input});row={...job,url:input,created:Date.now()};remember(row);}
      else row=input;
      await read(row,session);
    }catch(e){if(session===generation.current){setStatus(message(e));setFailed(true);}}
    finally{if(session===generation.current)setBusy(false);}
  }
  useEffect(()=>{setRecent(load());const id=new URLSearchParams(location.search).get("report");if(id&&/^[a-f0-9]{32}$/.test(id))void run({id,url:"",created:0});return()=>{generation.current++};},[]);
  useEffect(()=>{if(view)panel.current?.focus();},[view]);

  function showSample(){
    setFailed(false);
    setView({data:sample,stamp:"Illustrative data",demo:true});
    setStatus("Viewing sample report.");
  }

  return <><section className="hero" aria-labelledby="hero-title">
    <div className="intro">
      <p className="kicker">Website analyzer</p>
      <h1 id="hero-title">See what your<br className="hero-break"/> website needs<span>.</span></h1>
      <p>Audit a public page and get a clear list of what to fix first.</p>
      <Button variant="ghost" className="sample-link" disabled={busy} onClick={showSample}>Explore sample report <ArrowUpRight/></Button>
    </div>
    <Card className="scan-card stack">
      <div className="scan-icon"><ScanLine aria-hidden="true"/></div>
      <h2>Analyze a page</h2>
      <form className="stack" onSubmit={e=>{e.preventDefault();void run(url.trim());}}>
        <Label htmlFor="url">Website address</Label>
        <div className="scan-input"><Globe2 aria-hidden="true"/><Input id="url" inputMode="url" autoComplete="url" spellCheck={false} placeholder="https://example.com" required maxLength={2048} value={url} onChange={e=>setUrl(e.target.value)}/></div>
        <Button disabled={busy} className="scan-submit">{busy?"Running audit…":"Run audit"}{busy?<LoaderCircle className="animate-spin motion-reduce:animate-none"/>:<ArrowRight/>}</Button>
      </form>
      <small className={failed?"scan-error":"scan-status"} role={failed?"alert":"status"}>{status}</small>
    </Card>
    <ul className="audit-scope" aria-label="Audit categories">
      <li><SearchCheck/>SEO</li><li><Accessibility/>Accessibility</li>
      <li><Gauge/>Performance</li><li><ShieldCheck/>Security</li>
    </ul>
  </section>
  <div ref={panel} tabIndex={-1} className="outline-none">{view&&<AuditReport key={view.stamp+view.data.url} data={view.data} stamp={view.stamp} sample={!!view.demo} rerun={view.guest?()=>{setUrl(view.data.url);void run(view.data.url);}:undefined}/>}</div>
  <section className="band stack history"><h2>Recent audits</h2>
  {recent.length?recent.map(row=><Button key={row.id} disabled={busy} variant="outline" className="history-row break" onClick={()=>void run(row)}><span>{row.url}</span><small>{date(row.created)}</small><ArrowUpRight aria-hidden="true"/></Button>):<Card className="history-empty"><History aria-hidden="true"/><p>Your first audit will appear here. Guest reports stay available for seven days.</p></Card>}</section></>;
}
