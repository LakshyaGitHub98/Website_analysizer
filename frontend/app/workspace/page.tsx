"use client";
import {useEffect,useState,type FormEvent} from "react";
import {Plus,LogOut} from "lucide-react";
import {Button} from "@/components/ui/button";
import {Input} from "@/components/ui/input";
import {Label} from "@/components/ui/label";
import {Card} from "@/components/ui/card";
import {Alert,AlertDescription} from "@/components/ui/alert";
import {ProjectCard} from "@/components/project";
import {api,message,type Workspace} from "@/lib/sitefolio";

export default function Dashboard(){
  const [state,setState]=useState<Workspace|null>(null),[notice,setNotice]=useState(""),[busy,setBusy]=useState(false),[register,setRegister]=useState(false);
  const [site,setSite]=useState(""),[recover,setRecover]=useState(false),[recoveryCode,setRecoveryCode]=useState("");
  async function refresh(){setState(await api<Workspace>("/api/workspace/me"));}
  useEffect(()=>{refresh().catch(e=>setNotice(message(e)));},[]);
  async function action(path:string,body:object,success="",redirect?: "report"|"billing"){
    setBusy(true);setNotice("Working…");
    try{const res=await api<{id:string;url:string}>("/api/workspace/"+path,body);
      if(redirect){location.assign(redirect==="report"?"/?report="+res.id:res.url);return;}
      await refresh();setNotice(success);if(path==="projects")setSite("");
    }catch(e){setNotice(message(e));}finally{setBusy(false);}
  }
  async function addProject(event:FormEvent<HTMLFormElement>){
    event.preventDefault();setBusy(true);setNotice("Adding site and starting its first audit…");
    try{
      const project=await api<{id:string}>("/api/workspace/projects",{url:site});
      setSite("");
      const job=await api<{id:string}>("/api/workspace/run",{project:project.id});
      location.assign("/?report="+job.id);
    }catch(error){await refresh();setNotice(message(error));setBusy(false);}
  }
  async function auth(e:FormEvent<HTMLFormElement>){
    e.preventDefault();setBusy(true);setNotice("Working…");
    try {
      const data=new FormData(e.currentTarget);
      const result=await api<{recovery?:string}>("/api/workspace/"+(recover?"recover":register?"register":"login"),Object.fromEntries(data));
      if(result.recovery)setRecoveryCode(result.recovery);
      setRecover(false);setRegister(false);await refresh();
      setNotice(recover?"Password changed. Save your new recovery code.":register?"Account created. Save your recovery code.":"Signed in.");
    }catch(error){setNotice(message(error));}finally{setBusy(false);}
  }
  return <><div className="workspace-title"><p className="kicker">Monitoring</p><h1>Your workspace</h1><p className="muted">{state?.name?state.name+" · "+(state.pro?"Pro":"Free")+" plan":"Sign in to monitor your sites and review changes."}</p></div>
  {notice&&<Alert className="mb-4" role="status"><AlertDescription>{notice}</AlertDescription></Alert>}
  {recoveryCode&&<Alert className="mb-4" role="status"><AlertDescription><strong>Save this recovery code now.</strong> It is shown once and can reset your password. <code>{recoveryCode}</code><Button variant="outline" onClick={()=>setRecoveryCode("")}>I saved it</Button></AlertDescription></Alert>}
  {!state?<p role="status">{notice?<Button variant="outline" onClick={()=>refresh().catch(e=>setNotice(message(e)))}>Retry</Button>:"Loading workspace…"}</p>:!state.name?<Card className="auth pad stack"><h2>{recover?"Recover account":register?"Create account":"Sign in"}</h2><form onSubmit={auth} className="stack"><Label htmlFor="name">Username</Label><Input id="name" name="name" autoComplete="username" pattern="[A-Za-z0-9_\-]{3,40}" required/>{recover&&<><Label htmlFor="code">Recovery code</Label><Input id="code" name="code" required autoComplete="off"/></>}<Label htmlFor="password">{recover?"New password":"Password"}</Label><Input id="password" name="password" type="password" autoComplete={register||recover?"new-password":"current-password"} minLength={10} maxLength={200} required/><Button disabled={busy}>{recover?"Reset password":register?"Create account":"Sign in"}</Button></form><Button variant="ghost" disabled={busy} onClick={()=>{setRecover(false);setRegister(!register);}}>{register||recover?"Use an existing account":"Create an account"}</Button>{!recover&&!register&&<Button variant="link" onClick={()=>setRecover(true)}>Use recovery code</Button>}</Card>:
  <div className="stack-lg"><div className="bar"><Card className="pad flex-1"><form onSubmit={addProject} className="stack"><Label htmlFor="site">Add a site to monitor</Label><div className="line"><Input className="flex-1 min-w-40" value={site} id="site" onChange={e=>setSite(e.target.value)} placeholder="https://example.com" required/><Button disabled={busy}><Plus/>Add &amp; scan</Button></div><p className="muted">Your first audit starts immediately. Weekly monitoring is ready to use.</p></form></Card><div className="line">{state.billing&&<Button disabled={busy} onClick={()=>action(state.pro?"portal":"checkout",{},"","billing")}>{state.pro?"Manage subscription":"Upgrade to Pro"}</Button>}<Button variant="outline" disabled={busy} onClick={()=>action("logout",{},"Signed out.")}><LogOut/>Sign out</Button></div></div>
  <section><h2>Projects</h2>{state.projects.length?state.projects.map(p=><ProjectCard key={p.id} p={p} busy={busy} labAvailable={state.lab} act={action}/>):<Card className="pad mt-4">Add a site to start the first audit and weekly monitoring.</Card>}</section></div>}</>;
}
