# Sitefolio SaaS roadmap

## Product and launch scope

Sitefolio helps small web teams and agencies find what to fix on public pages and track whether those fixes worked. The core journey is **audit a URL → inspect evidence → save the site → schedule a rerun → see what changed**.

Keep the first public page audit available without an account or domain verification. Require an account to save projects, share reports, schedule scans, and manage subscriptions. Keep the existing Next.js and shadcn interface, Python audit engine, and isolated Playwright snapshot worker. The first paid release can ship with snapshot checks and optional mobile Lighthouse.

## Starting point

| Already in the repository | Work before launch |
| --- | --- |
| Guest and project audits, report filters and exports, project history | Signed-in onboarding, recovery, report retention and deletion rules |
| Accounts, project owners and read-only viewers | Workspace membership, roles and company-owned billing |
| SQLite, in-process queue, recurring scheduler | Staging operations first, then durable jobs and shared state |
| Isolated Playwright HTML snapshots, optional mobile Lighthouse | Explicit coverage in product and pricing, reliable provider failure handling |
| Technology evidence and OSV matches for supported package versions | Clear advisory coverage, deduplicated change alerts and upgrade guidance |
| Stripe checkout, customer portal and signed webhook code | A workspace entitlement model and verification of the full billing lifecycle in test mode |

## Phases and release gates

| Phase | Deliverables | Ready when |
| --- | --- | --- |
| 0 · Private staging | Deploy one app instance with Docker Compose behind HTTPS. Keep the database on a persistent volume. Add structured logs, worker health, queue visibility, backup and restore, and a rollback runbook. Separate staging credentials from production. | A maintainer can deploy, restore to a separate instance, and roll back. A guest audit and a scheduled project run complete through the hosted UI. |
| 1 · Private beta | Invite 5–10 users. Improve the first scan → save → schedule flow. Add site history with new, resolved and recurring findings, scoped by page and audit type. Add account recovery, export and deletion paths, and give users clear coverage and quota states. | Most invited users can get to a useful fix without help. Users can rerun a site and see what improved. Cases where a page or provider fails remain visible in the report. |
| 2 · Workspaces and durable audits | Add workspace-scoped projects, memberships and usage. Move hosted state to PostgreSQL and persist jobs with lease-based processing, bounded retries and duplicate protection. Separate scan workers from the web app and run scheduling once per interval. | Restarting a worker preserves queued scans. Concurrent submissions respect usage limits. Access tests confirm reports, exports and billing are scoped to the right workspace. A dry-run migration reconciles accounts, projects and reports. |
| 3 · Paid beta | Connect Stripe subscriptions to workspace entitlements. Add pricing, explicit plan limits, checkout, billing portal, cancellation, and payment failure handling. Offer email summaries with controls for frequency and opt-out. | Checkout, failed payment, recovery, cancellation, downgrade, and duplicate or delayed webhooks each leave usage and access in the expected state. Track cost per usable report before setting prices. |
| 4 · Public launch | Publish landing, pricing, help, privacy and terms pages. Add support contact, service status, operational alerts and a staged rollout. Increase scan limits based on capacity and cost. | Restore and rollback drills pass, isolation and quotas hold during a load exercise, and the team can handle failed scans, stuck jobs and billing support. |
| Later · Deeper audits | Evaluate full page rendering in a separately isolated browser service, optional desktop Lighthouse, and private dependency inventory uploads. | Launch each independently after validating coverage, isolation, runtime and cost. |

## First production architecture

```mermaid
flowchart LR
    U["User"] --> W["Next.js UI and Python API"]
    W --> D["PostgreSQL: workspaces, reports, jobs and usage"]
    S["Scheduler"] --> D
    D --> A["Audit workers"]
    A --> B["Isolated Playwright snapshot worker"]
    A --> P["Optional PageSpeed and OSV lookups"]
    A --> D
    T["Stripe"] --> W
    D --> N["Notification worker"]
```

The staging deployment can use the existing SQLite and Compose setup while we learn how people use the product. Move to PostgreSQL and durable jobs before horizontally scaling the API or selling scheduled audits. Add a separate queue service if job volume and contention justify it. For the database migration, take a backup, rehearse on a copy, reconcile totals and ownership, and document the rollback point before cutover. [PostgreSQL backup and restore](https://www.postgresql.org/docs/current/backup.html)

### Product and engineering decisions

- **Workspace ownership.** Give users a personal workspace by default. Use Owner, Admin and Viewer roles for team access. Scope reads, writes and usage to the workspace on the server. Assign existing projects to their owners’ personal workspaces during migration.
- **Jobs and quotas.** Reserve quota when a job is accepted and give scheduled runs a stable key based on the project and scheduled time. Retries reuse that key. Release reservations for failures caused by the platform. Apply request, page and concurrency budgets per workspace, plus a global cap.
- **Reports.** Preserve exact evidence and scan scope. Compare compatible runs only. Use stable identifiers for checks and distinguish an unavailable page from a resolution. Keep older reports readable through schema changes.
- **Public URL handling.** Preserve current public destination checks, scan budgets and project crawl rules. Keep the network-disabled browser for snapshots. Any later live renderer requires independent network isolation, controlled outbound access and harmless fixture validation before exposure. [Playwright guidance for untrusted pages](https://playwright.dev/python/docs/docker)
- **Billing.** Use Stripe as the subscription source and store permissions and quotas in Sitefolio. Update them from verified, deduplicated events and reconcile periodically. Changing plans must never silently delete stored reports. [Stripe subscription webhooks](https://docs.stripe.com/billing/subscriptions/webhooks)
- **Data lifecycle.** Keep reports private by default. Define retention for reports, logs and backups. Provide workspace export and deletion, including clear treatment of backups. Redact credentials, authorization headers and sensitive URL values from telemetry.

## Proposed plans

| Plan | Intended user | Included |
| --- | --- | --- |
| Guest | Someone checking one page | A limited single-page audit and a temporary report |
| Free | An individual tracking a site | Saved projects, basic history and a small monthly scan allowance |
| Pro | A freelancer or site owner | Scheduled scans, more pages and runs, longer history and change alerts |
| Team · after paid beta | An agency or small web team | Shared workspaces, roles, pooled usage and workspace billing |

Set limits from measured queue time, scan duration and provider costs. Track cost per completed usable report, including failed attempts, storage and notifications. Use beta interviews and conversion data to set prices. Start with monthly subscriptions and included usage.

## First sprint

1. Choose the staging hostname and record the deployed commit. Review the current health routes in `server.py` and decide which diagnostics belong behind operator access.
2. Ship the staging runbook with deployment, HTTPS, logs, health checks, rollback and a backup restore drill.
3. Run hosted guest and scheduled-project journeys with controlled fixtures. Include provider timeout, worker restart, and unreadable-page cases.
4. Instrument first successful report, project saved and first successful scheduled run. Capture scan duration, queue wait and errors by module without logging raw page content.
5. Invite beta users after the staging gate. Give them one task: run an audit, pick a fix and return to compare the result.

## Measures for the beta

Collect a baseline before committing to an SLA. As initial beta targets, aim for 80% of invited evaluators to reach a usable first report without help, 95% of accepted eligible audits to produce a usable report, and 90% of scheduled jobs to start within 15 minutes of their due time. Track changes week over week alongside partial-result rate, queue time, repeat project usage, cost per usable result and billing reconciliation failures.

This roadmap uses the existing [browser and technology audit plan](BROWSER_AND_TECH_AUDIT_PLAN.md) for deeper audits.
