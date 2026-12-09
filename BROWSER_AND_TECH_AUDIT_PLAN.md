# Browser, Lighthouse and technology audit plan

This plan extends Sitefolio's current public-page audit. The product should answer four questions after a URL is submitted. What is slow or broken for a visitor? Which pages have the problem? What technology is visibly in use? Does a known advisory match a version that the audit actually observed?

## Current release

The HTML scanner checks a limited number of public pages and returns evidence-backed SEO, accessibility, performance and security findings. A configured Google PageSpeed Insights key adds a mobile Lighthouse run for the primary page, including category scores, available lab metrics, field-data categories and the largest opportunities. Public HTML and headers identify a small set of technologies. Exact npm package versions visible in script filenames are queried against OSV. The report shows the query status, matched advisory, source, publication date and listed fixed versions. A missing version appears as unknown. Provider failure appears as unavailable.

The current Playwright companion renders only the already validated HTML snapshot. It runs in a separate container with no network or database access and returns rendered DOM checks, JavaScript errors and blocked-resource coverage. External scripts and styles are deliberately blocked. Live-resource browser audits remain a later phase requiring a controlled egress gateway.

## What the report should show

| Section | User decision | Data and presentation |
|---|---|---|
| Start here | Which fix has the best impact? | Three prioritized findings, affected page count, evidence and a concrete next action. |
| Lighthouse | Where is mobile experience slow? | Performance, accessibility, best-practices and SEO scores from one identified mobile run. Show LCP, CLS, TBT, run time, final URL, Lighthouse version and top opportunities. Show field Core Web Vitals only where PageSpeed supplies them and label their URL scope. |
| Browser checks | What breaks after rendering? | Console errors, failed requests, missing labels and navigation issues with an affected page and reproducible evidence. Distinguish a blocked page from a clean page. |
| Technology | What is visible on the public page? | Name, version if observed, evidence, detection confidence and page. Explain when the server hides its implementation. |
| Advisories | What should be reviewed or updated? | Exact package/version match, advisory ID, publication date, affected package, fixed versions if supplied, source link, lookup time and coverage state. Mark an advisory published within 90 days as recent. |
| Change since last run | What improved or regressed? | Compare scans with compatible scanner and device versions. Show new, recurring and resolved findings by stable rule fingerprint and page URL. |

## Phased implementation

### Phase 1. Evidence and advisory lookup

Normalize technology evidence into `name`, `version`, `ecosystem`, `package`, `confidence`, `evidence` and `pageUrl`. Recognize framework paths and generator markers. Query OSV only for exact versions with a reliable package mapping. Limit requests per run, cache results and show coverage for every detected technology. Retrieve full advisory records for the returned IDs. Review OSV pagination and mark a truncated result as partial.

**Exit check.** A page with a versioned jQuery file gets the version and an OSV query. A page that only exposes Next.js framework paths shows “version unknown”. An OSV timeout shows “lookup unavailable”. No state is presented as “safe” solely because an API returned zero records.

### Phase 2. Full Lighthouse presentation

Retain the raw Lighthouse JSON for a bounded period in private storage. Normalize score, metrics, opportunities, failed audits, collection profile, Lighthouse version and final URL into a versioned report schema. Render screenshots and filmstrips only after size limits and content filtering are defined. Allow a desktop run as an explicit user option after mobile is stable.

The existing PageSpeed integration can provide a hosted Lighthouse run while the browser worker is being built. Google PageSpeed runs Lighthouse on the submitted URL and returns lab results. Field data may be absent. [PageSpeed API](https://developers.google.com/speed/docs/insights/v5/reference/pagespeedapi/runpagespeed)

**Exit check.** Every score names its run profile. The UI shows “unavailable” for an incomplete PageSpeed result and keeps the HTML audit accessible. A rerun under a different profile has a visible comparison warning.

### Phase 3. Isolated Playwright worker

Place Chromium in a dedicated worker service and run as an unprivileged user. Give the worker no database credentials or access to the app's internal network. Force all outbound browser traffic through an egress gateway that blocks private, loopback, link-local, metadata and reserved destinations on every connection, including redirects and subresources. Revalidate DNS and the destination at the gateway. Use strict per-run time, page, memory, download and network-byte limits. Start a new browser context for each audit and close it on every outcome.

Playwright can then capture rendered DOM, console errors, failed requests, page timings and screenshots. Use axe-core in the browser for machine-detectable accessibility rules. Keep manual-review items visible for keyboard flow, alt-text quality and content meaning. Reserve interactive actions for read-only navigation. Never submit forms, log in or click purchase controls during an audit.

The official Playwright container guidance calls for a separate non-root user and a seccomp profile when crawling untrusted sites. The published image includes browsers and system dependencies, while the Playwright package is installed separately. [Playwright Docker guidance](https://playwright.dev/python/docs/docker)

**Exit check.** Integration tests attempt redirects, DNS changes, iframe loads and subresource requests to private IP ranges. Every attempt is blocked at the gateway. Worker timeout and crash leave a partial report with the other modules intact.

### Phase 4. Local Lighthouse worker

Run Lighthouse through its Node API against an isolated Chrome process in the same controlled egress environment. Use separate browser instances for Playwright checks and Lighthouse so one run does not contaminate the other's state. Run a calibrated mobile profile, record the Lighthouse and Chrome versions, and retain the JSON result. Compare Lighthouse scores only when profile and major tool version match. [Lighthouse programmatic guidance](https://github.com/GoogleChrome/lighthouse/blob/main/docs/readme.md)

**Exit check.** Repeat a fixture run three times and publish the range of scores. A crashed Chrome process is reaped. The report identifies which modules completed and which failed.

### Phase 5. Wider technology coverage

Add maintained, license-reviewed fingerprint data and version parsers for CMS, server and frontend libraries. Require direct evidence before mapping a technology to an OSV ecosystem. Introduce optional repository or SBOM upload for an account owner who wants exact dependency analysis. Keep that upload private, scan the lockfile with a parser, and avoid treating an external site's public HTML as a full dependency inventory.

**Exit check.** Every vulnerability row has a specific package and version. Every unversioned technology shows the evidence and an “unable to assess version” state. A report does not infer a deployed package from a generic framework asset alone.

## Advisory matching rules

OSV's batch API accepts exact package/version queries and returns advisory IDs with results in request order. Sitefolio should fetch each selected record for details and respect the API's per-query pagination token. The initial implementation caps the number of displayed matches and marks the list partial if more exist. [OSV query batch](https://google.github.io/osv.dev/post-v1-querybatch/), [OSV package and version query](https://google.github.io/osv.dev/post-v1-query/)

Use these states consistently.

| State | Meaning | User copy |
|---|---|---|
| Matched | OSV returned an advisory for the observed package/version | “Possible affected version. Confirm the installed package, then review the fixed release.” |
| No match | The exact query completed with zero records | “No matching OSV advisory was returned at this check time.” |
| Version unknown | Technology detected without a dependable version | “Version unavailable from this public page.” |
| Unsupported | Evidence does not map to an OSV ecosystem | “Advisory lookup unavailable for this technology.” |
| Unavailable | Provider timed out or returned an invalid response | “Advisory lookup could not finish. Retry later.” |
| Partial | The query had more matches than the report cap | “Additional advisories may exist. Open the source for the full list.” |

Show the advisory publication date separately from its last-modified time. “Recent” means published within the previous 90 days. Include older active advisories in the report. Fixed-version events are evidence to review, since an upgrade may require application changes. Avoid an automatic “upgrade to this exact version” command until package ecosystem and compatibility are validated.

## Data, operations and release gates

Persist `audit_id`, `page_url`, `module`, `module_version`, `status`, `started_at`, `completed_at` and a bounded result payload. Store technology evidence and advisory IDs with the scan snapshot so a future advisory update does not silently rewrite old reports. Refresh advisory lookup for scheduled scans. Record provider latency, error rate, number of exact-version matches, browser memory peak and cost per scan. Set queue concurrency from measured load.

Before public rollout, run fixture sites covering a static page, JavaScript-rendered page, redirects, a denied robots path, intentional console error, known vulnerable package version and unknown-version framework. Compare one report manually against Chrome DevTools and the OSV record. Require private-network egress tests to pass. Run an accessibility pass on the report UI at mobile and desktop sizes. Track false-positive corrections and let users dismiss a finding with a reason in a later workspace release.
