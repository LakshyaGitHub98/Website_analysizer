"use client";
import {useState} from "react";
import {KeywordRankings} from "@/components/keyword-rankings";
import {Button} from "@/components/ui/button";


import {Input} from "@/components/ui/input";
import {Textarea} from "@/components/ui/textarea";
import {Checkbox} from "@/components/ui/checkbox";
import {Label} from "@/components/ui/label";
import {Accordion,AccordionItem,AccordionTrigger,AccordionContent} from "@/components/ui/accordion";
import {NativeSelect,NativeSelectOption} from "@/components/ui/native-select";
import {AlertDialog,AlertDialogTrigger,AlertDialogContent,AlertDialogHeader,AlertDialogTitle,AlertDialogDescription,AlertDialogFooter,AlertDialogCancel,AlertDialogAction} from "@/components/ui/alert-dialog";
import {date,type Project} from "@/lib/sitefolio";
type Act=(path:string,body:object,success?:string,redirect?:"report")=>Promise<void>;
export function ProjectCard({p,busy,labAvailable,act}:{p:Project;busy:boolean;labAvailable:boolean;act:Act}){
 const [days,setDays]=useState(String(p.cadence/86400)),[paths,setPaths]=useState(p.paths.join("\n")),[watch,setWatch]=useState(p.watch),[lab,setLab]=useState(!!p.lab),[name,setName]=useState("");
 const id=p.id;
 const [discover,setDiscover]=useState(!!p.discover);
 return <article className="project stack break"><div className="bar"><div><h3 className="mt-2">{new URL(p.url).hostname}</h3><p className="muted">{p.url}</p></div>{p.isOwner&&<Button disabled={busy} onClick={()=>act("run",{project:id},"","report")}>Run project audit</Button>}</div>
 {p.alerts.map(a=><Button key={a.audit} asChild variant="outline" className="whitespace-normal h-auto py-2"><a href={"/?report="+a.audit}>{a.message}</a></Button>)}
 <div className="project-status">
   <p>Latest run · {p.runs[0] ? p.runs[0].state : "No runs yet"}</p>
   {!!p.cadence&&<p>Next scheduled run · {date(p.due*1000)}</p>}
   {!p.cadence && <p>Schedule · Manual</p>}
 </div>
 <details className="project-details"><summary>Project details</summary><div className="stack">
 {p.isOwner&&<>
 <KeywordRankings projectId={id}/>
 <Accordion type="multiple"><AccordionItem value="settings"><AccordionTrigger>Monitoring settings</AccordionTrigger><AccordionContent><form className="stack short" onSubmit={e=>{e.preventDefault();void act("settings",{project:id,paths:paths.split("\n").map(s=>s.trim()).filter(Boolean),days:Number(days),watch,lab,discover},"Monitoring settings saved.");}}>
 <Label htmlFor={id+"days"}>Frequency</Label><NativeSelect id={id+"days"} value={days} onChange={e=>setDays(e.target.value)}>{[["0","Manual"],["1","Daily"],["7","Weekly"]].map(([v,t])=><NativeSelectOption key={v} value={v}>{t}</NativeSelectOption>)}</NativeSelect>
 <Label htmlFor={id+"paths"}>Additional paths · one per line</Label><Textarea id={id+"paths"} value={paths} placeholder={"/about\n/contact"} onChange={e=>setPaths(e.target.value)}/>
 <Label><Checkbox checked={discover} onCheckedChange={v=>setDiscover(v===true)}/> Follow internal page links up to the plan limit</Label>
 {labAvailable&&<Label><Checkbox checked={lab} onCheckedChange={v=>setLab(v===true)}/> Send the primary URL to Google PageSpeed for a mobile lab audit</Label>}
 <Label><Checkbox checked={watch} onCheckedChange={v=>setWatch(v===true)}/> Show alerts for regressions and incomplete runs</Label><Button disabled={busy}>Save settings</Button></form></AccordionContent></AccordionItem>
 <AccordionItem value="access"><AccordionTrigger>Project access</AccordionTrigger><AccordionContent><form className="stack short" onSubmit={e=>{e.preventDefault();void act("share",{project:id,name},"Viewer added.");}}><Label htmlFor={id+"member"}>Registered username</Label><Input id={id+"member"} required value={name} onChange={e=>setName(e.target.value)}/><Button disabled={busy}>Grant viewer access</Button></form>{p.members.map(m=><div className="bar" key={m}>{m}<Button variant="outline" disabled={busy} onClick={()=>act("unshare",{project:id,name:m},"Access revoked.")}>Revoke access</Button></div>)}</AccordionContent></AccordionItem></Accordion></>}
 <div className="stack"><h3>Audit history</h3>{p.runs.length?p.runs.map(r=><Button key={r.id} asChild variant="outline"><a href={"/?report="+r.id}>{date(r.created*1000)} · {r.state}</a></Button>):<p className="muted">Project runs will appear here.</p>}</div>
 {p.isOwner&&<AlertDialog><AlertDialogTrigger asChild><Button variant="ghost" disabled={busy} className="justify-self-start">Remove project</Button></AlertDialogTrigger><AlertDialogContent><AlertDialogHeader><AlertDialogTitle>Remove this project?</AlertDialogTitle><AlertDialogDescription>This stops its schedule and revokes access to its reports.</AlertDialogDescription></AlertDialogHeader><AlertDialogFooter><AlertDialogCancel>Cancel</AlertDialogCancel><AlertDialogAction onClick={()=>act("archive",{project:id},"Project removed.")}>Remove project</AlertDialogAction></AlertDialogFooter></AlertDialogContent></AlertDialog>}</div></details></article>;
}
