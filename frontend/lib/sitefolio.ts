export type Check = {id:string; group:string; name:string; passed:boolean; priority:string; evidence:string; fix:string};
export type PageResult = {url:string; title:string; checks:Check[]; version:string; signals:[string,string][]};
export type Report = PageResult & {
  actions?: {rule:string;text:string}[]; partial?:boolean; modules?:{lab?:string;browser?:string};
  pages?:(PageResult | {url:string;error:string})[]; lab?:Record<string,string>;
  labScores?:Record<string,number>; regressions?:string[]; resolved?:string[];
  field?:Record<string,string>; fieldScope?:string; labFindings?:{name:string;evidence:string}[];
  siteSummary?:{scanned:number;failed:number;issues:number};
  siteFindings?:{id:string;group:string;name:string;priority:string;fix:string;pages:string[]}[];
  technologies?:{name:string;version:string|null;evidence:string;confidence:string;package:string|null;ecosystem:string|null}[];
  advisories?:{checkedAt:string;status:string;items:{id:string;technology:string;version:string;summary:string;published:string|null;recent:boolean;fixedVersions:string[];source:string}[];coverage:{name:string;version:string|null;status:string}[]};
  lighthouse?:{requestedUrl:string;finalUrl:string;analyzedAt:string;version:string;strategy:string;opportunities:{id:string;name:string;savingsMs:number;display:string}[]};
  browser?:{status:string;reason?:string;scope?:string;signals?:{title:string;controls:number;unlabelled:number;images:number;missingAlt:number;h1:number;horizontalOverflow:boolean;viewport:number;documentWidth:number;renderedTextLength:number};checks?:{id:string;name:string;passed:boolean;evidence:string;fix:string}[];errors?:string[];blockedRequests?:number;blockedExamples?:string[]};
};
export type GuestRun = {id:string; url:string; created:number; token?:string; finalUrl?:string; version?:string; outcomes?:Record<string,boolean>};
export type Project = {id:string;url:string;isOwner:boolean;cadence:number;due:number;paths:string[];lab:number;discover:number;watch:boolean;members:string[];alerts:{audit:string;message:string}[];runs:{id:string;created:number;state:string}[]};
export type Workspace = {name:string|null;pro:boolean;billing:boolean;lab:boolean;projects:Project[]};
export async function api<T>(path:string, body?:object, headers?:HeadersInit):Promise<T> {
  const res=await fetch(path,{method:body?"POST":"GET",headers:{"Content-Type":"application/json",...headers},body:body?JSON.stringify(body):undefined,cache:"no-store"});
  const data=await res.json();
  if(!res.ok) throw new Error(data.error || "The request failed. Please try again.");
  return data;
}
export const message=(e:unknown)=>e instanceof Error?e.message:"An unexpected error occurred.";
export const date=(ms:number)=>new Date(ms).toLocaleString(undefined,{dateStyle:"medium",timeStyle:"short"});
export const categories=["SEO","Accessibility","Performance","Security"];
export const sample:Report={title:"Studio North",url:"https://example.com/studio",version:"sample",signals:[],checks:[
  {id:"title",group:"SEO",name:"Page title",passed:true,priority:"High",evidence:"Studio North — Independent design studio",fix:""},
  {id:"alt",group:"Accessibility",name:"Image alternatives",passed:false,priority:"High",evidence:"2 of 8 images lack an alt attribute.",fix:"Describe the two project images in context."},
  {id:"weight",group:"Performance",name:"HTML transfer size",passed:true,priority:"Medium",evidence:"32,056 bytes of uncompressed HTML.",fix:""},
  {id:"https",group:"Security",name:"HTTPS connection",passed:true,priority:"High",evidence:"TLS certificate verified.",fix:""}
]};
