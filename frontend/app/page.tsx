"use client";
import {useEffect,useRef,useState} from "react";
import {ArrowUpRight, History} from "lucide-react";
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
    const session=++generation.current;setBusy(true);setView(null);setStatus("Opening audit…");
    try{
      let row:GuestRun;
      if(typeof input==="string"){const job=await api<{id:string;token:string}>("/api/audits",{url:input});row={...job,url:input,created:Date.now()};remember(row);}
      else row=input;
      await read(row,session);
    }catch(e){if(session===generation.current)setStatus(message(e));}
    finally{if(session===generation.current)setBusy(false);}
  }
  useEffect(()=>{setRecent(load());const id=new URLSearchParams(location.search).get("report");if(id&&/^[a-f0-9]{32}$/.test(id))void run({id,url:"",created:0});return()=>{generation.current++};},[]);
  useEffect(()=>{if(view)panel.current?.focus();},[view]);
  return <><section className="hero"><div className="intro"><div className="kicker">Website analyzer</div><h1>See what your website needs.</h1><p>Check search visibility, accessibility, performance and security. See the evidence behind each fix.</p></div>
  <Card className="scan-card stack"><h2>Analyze a page</h2><form className="stack" onSubmit={e=>{e.preventDefault();void run(url.trim());}}><Label htmlFor="url">Website address</Label><Input id="url" inputMode="url" autoComplete="url" placeholder="https://example.com" required maxLength={2048} value={url} onChange={e=>setUrl(e.target.value)}/><Button disabled={busy}>{busy?"Running audit…":"Run audit"}<ArrowUpRight/></Button></form><small role="status">{status}</small></Card></section>
  <div ref={panel} tabIndex={-1} className="outline-none">{view&&<AuditReport key={view.stamp+view.data.url} data={view.data} stamp={view.stamp} sample={!!view.demo} rerun={view.guest?()=>{setUrl(view.data.url);void run(view.data.url);}:undefined}/>}</div>
  <section className="band stack"><div className="bar"><h2>Recent audits</h2><Button variant="outline" disabled={busy} onClick={()=>{setView({data:sample,stamp:"Illustrative data",demo:true});setStatus("Viewing sample report.");}}>Explore sample report <ArrowUpRight/></Button></div>
  {recent.length?recent.map(row=><Button key={row.id} disabled={busy} variant="outline" className="justify-between h-auto whitespace-normal py-3 break" onClick={()=>void run(row)}><span>{row.url}</span><small>{date(row.created)}</small></Button>):<Card className="pad line flex-row"><History/><p>Your first audit will appear here. Guest reports stay available for seven days.</p></Card>}</section></>;
}
