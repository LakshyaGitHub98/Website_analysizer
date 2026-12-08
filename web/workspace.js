"use strict";
const $=id=>document.getElementById(id);
let registration=false, state;
function element(tag,text,cls) {
  const n=document.createElement(tag);
  n.textContent=text;
  if(cls) n.className=cls;
  return n;
}
async function api(action,body) {
  const options=body===undefined?{}:{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)};
  const res=await fetch("/api/workspace/"+action, options);
  const data=await res.json();
  if(!res.ok) throw Error(data.error || "Request failed.");
  return data;
}
async function perform(button,fn) {
  button.disabled=true;
  $("dashboard").inert=true;
  $("notice").textContent="Working…";
  try {
    const message=await fn();
    await refresh();
    $("notice").textContent=message || "";
  } catch(e){ $("notice").textContent=e.message; $("notice").scrollIntoView({block:"nearest"}); }
  finally{ button.disabled=false; $("dashboard").inert=false; }
}
function action(label,fn){
  const button=element("button",label);
  button.onclick=()=>perform(button,fn);
  return button;
}
function field(label,input) {
  const n=element("label",label);
  n.append(input);
  return n;
}
function checkbox(label,value,enabled) {
  const input=document.createElement("input");
  input.type="checkbox"; input.checked=!!value; input.disabled=!enabled;
  const n=element("label","","check");
  n.append(input,document.createTextNode(label));
  return [n,input];
}
function controls(p) {
  const box=element("details","");
  box.append(element("summary","Monitoring settings"));
  const cadence=document.createElement("select");
  for(const [name,days] of [["Manual",0],["Daily",1],["Weekly",7]]) cadence.add(new Option(name,days,false,p.cadence===days*86400));
  const paths=document.createElement("textarea"); paths.rows=3; paths.value=p.paths.join("\n"); paths.placeholder="/about\n/contact";
  const [lab,labInput]=checkbox("Send the primary page URL to Google PageSpeed for a mobile lab audit",p.lab,state.lab);
  const [ai,aiInput]=checkbox("Prioritize reviewed fixes with OpenAI",p.ai,state.ai);
  const [watch,watchInput]=checkbox("Show workspace alerts for regressions and incomplete runs",p.watch,true);
  const save=action("Save settings",async()=>{
    await api("settings",{project:p.id,days:Number(cadence.value),paths:paths.value.split("\n").map(s=>s.trim()).filter(Boolean),lab:labInput.checked,ai:aiInput.checked,watch:watchInput.checked});
    return "Monitoring settings saved.";
  });
  box.append(field("Frequency",cadence),field("Additional paths · one per line",paths),lab,ai,watch,save);
  return box;
}
function collaborators(p){
  const box=element("details",""), name=document.createElement("input");
  box.append(element("summary","Project access"),field("Registered username",name),action("Grant viewer access",async()=>{
    await api("share",{project:p.id,name:name.value}); return "Viewer added.";
  }));
  for(const member of p.members){
    const line=element("div","","inline");
    line.append(element("span",member),action("Revoke access",async()=>{await api("unshare",{project:p.id,name:member});return "Access revoked.";})); box.append(line);
  }
  return box;
}
function card(p){
  const article=element("article","","project-card");
  const head=element("div","","section-head"), info=element("div","");
  info.append(element("p",p.verified?"VERIFIED SITE":"VERIFICATION REQUIRED","eyebrow"),element("h3",new URL(p.url).hostname),element("p",p.url));
  head.append(info);
  if(p.verified && p.isOwner) head.append(action("Run project audit",async()=>{
    const job=await api("run",{project:p.id}); location.assign("/?report="+encodeURIComponent(job.id));
  }));
  article.append(head);
  for(const alert of p.alerts){
    const link=element("a",alert.message,"row"); link.href="/?report="+encodeURIComponent(alert.audit);article.append(link);
  }
  if(p.isOwner){
    if(!p.verified){
      article.append(element("p","Add this meta tag to the HTML head of your HTTPS homepage and keep it there for scheduled runs."),element("code",'<meta name="sitefolio-verification" content="'+p.proof+'">'),action("Verify ownership",async()=>{await api("verify",{project:p.id});return "Ownership verified.";}));
    }
    article.append(controls(p),collaborators(p));
  }
  if(p.cadence) article.append(element("p","Next scheduled run · "+new Date(p.due*1000).toLocaleString()));
  if(p.runs.length){
    article.append(element("h4","Audit history"));
    for(const run of p.runs){
      const link=element("a",new Date(run.created*1000).toLocaleString()+" · "+run.state,"row");
      link.href="/?report="+encodeURIComponent(run.id); article.append(link);
    }
  } else article.append(element("p","Completed and scheduled runs will appear here."));
  if(p.isOwner) article.append(action("Remove project",async()=>{
    if(!confirm("Remove this project, stop its schedule and revoke access to its reports?"))return "";
    await api("archive",{project:p.id}); return "Project removed.";
  }));
  return article;
}
async function refresh(){
  state=await api("me");
  $("auth").hidden=!!state.name; $("dashboard").hidden=!state.name; $("logout").hidden=!state.name;
  $("identity").textContent=state.name ? state.name+" · "+(state.pro?"Pro":"Free")+" plan" : "Sign in to monitor your sites and review changes.";
  $("billing").hidden=!state.billing; $("billing").textContent=state.pro?"Manage subscription":"Upgrade to Pro";
  $("projects").replaceChildren(...state.projects.map(card));
  if(!state.projects.length) $("projects").append(element("p","Add your first site to set up ownership verification and recurring audits.","empty"));
}
$("switch").onclick=()=>{
  registration=!registration;
  $("authTitle").textContent=$("authButton").textContent=registration?"Create account":"Sign in";
  $("switch").textContent=registration?"Use an existing account":"Create an account";
  $("password").autocomplete=registration?"new-password":"current-password";
};
$("authForm").onsubmit=e=>{e.preventDefault();perform($("authButton"),async()=>{
  await api(registration?"register":"login",{name:$("name").value,password:$("password").value}); $("password").value="";
});};
$("newProject").onsubmit=e=>{e.preventDefault();perform(e.submitter,async()=>{await api("projects",{url:$("site").value});$("site").value="";return "Project created.";});};
$("logout").onclick=()=>perform($("logout"),()=>api("logout",{}).then(()=>"Signed out."));
$("billing").onclick=()=>perform($("billing"),async()=>{const session=await api(state.pro?"portal":"checkout",{});location.assign(session.url);});
refresh().catch(e=>{$("notice").textContent=e.message;});
