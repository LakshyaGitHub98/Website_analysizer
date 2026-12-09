import type {Check, Report} from "@/lib/sitefolio";

export type Issue = {id:string; group:string; name:string; priority:string; fix:string; evidence:string; pages:string[]};

export function reportIssues(report:Report):Issue[] {
  if (report.pages) {
    const byId = new Map<string,Issue>();
    for (const page of report.pages) {
      if (!("checks" in page)) continue;
      for (const check of page.checks.filter(item=>!item.passed)) {
        const issue = byId.get(check.id) || {id:check.id,group:check.group,name:check.name,priority:check.priority,fix:check.fix,evidence:check.evidence,pages:[]};
        if (!issue.pages.includes(page.url)) issue.pages.push(page.url);
        byId.set(check.id,issue);
      }
    }
    return sortIssues([...byId.values()]);
  }
  return sortIssues(report.checks.filter(check=>!check.passed).map((check:Check)=>({
    id:check.id,group:check.group,name:check.name,priority:check.priority,fix:check.fix,evidence:check.evidence,pages:[report.url],
  })));
}

function sortIssues(issues:Issue[]) {
  return issues.sort((a,b)=>Number(b.priority==="High")-Number(a.priority==="High") || b.pages.length-a.pages.length || a.name.localeCompare(b.name));
}

function clean(value:string) { return value.replace(/[\r\n]+/g," ").replace(/[\\`*_{}[\]()#+.!|>]/g,"\\$&"); }

export function fixPlanMarkdown(report:Report, stamp:string) {
  const issues = reportIssues(report);
  const lines = [`# Website audit fix plan`,"",`Site: ${clean(report.url)}`,`Run: ${clean(stamp)}`,`Pages checked: ${report.siteSummary?.scanned ?? 1}`,`Issues: ${issues.length}`,""];
  if (report.siteSummary?.failed) lines.push(`${report.siteSummary.failed} page(s) could not be checked. Review coverage before treating this as a complete audit.`,"");
  if (!issues.length) lines.push("No failing checks were found in the pages scanned.","");
  issues.forEach((issue,index)=>{
    lines.push(`## ${index+1}. ${clean(issue.name)} (${clean(issue.priority)})`,"",`Category: ${clean(issue.group)}`,`Evidence: ${clean(issue.evidence)}`,`Action: ${clean(issue.fix)}`,`Affected pages: ${issue.pages.length}`, ...issue.pages.map(url=>`- ${clean(url)}`),"");
  });
  if (report.browser?.checks?.length) {
    lines.push(`## Playwright mobile snapshot (${clean(report.browser.status)})`,"",clean(report.browser.scope||""),"");
    if (report.browser.blockedRequests) lines.push(`${report.browser.blockedRequests} external requests were blocked; findings may be incomplete.`,"");
    for (const check of report.browser.checks.filter(item=>!item.passed)) lines.push(`- ${clean(check.name)}: ${clean(check.evidence)} Action: ${clean(check.fix)}`);
    lines.push("");
  }
  if (report.advisories?.items.length) {
    lines.push("## Technology advisories","");
    for (const item of report.advisories.items) lines.push(`- ${clean(item.technology)} ${clean(item.version)}: ${clean(item.id)} — ${item.source}`);
    lines.push("", "Confirm the deployed package and version before updating.","");
  }
  return lines.join("\n");
}
