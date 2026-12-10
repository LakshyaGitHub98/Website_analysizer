# Sitefolio · Website Analyzer

Sitefolio turns a public URL into evidence-backed fixes. A guest can audit a page immediately. A user can save a public site as a project, start its first audit immediately, schedule recurring audits and give teammates read access.

The [SaaS roadmap](SAAS_ROADMAP.md) covers private staging, beta, workspaces and public launch.

## Start

Requires Python 3.10+ and Node.js 22. From the repository root:

```sh
cd frontend
npm ci
npm run build
cd ..
python server.py
```

Open [the analyzer](http://127.0.0.1:8000) or [your workspace](http://127.0.0.1:8000/workspace). The generated Next.js UI uses shadcn components and the audit API uses the Python standard library. Real audits need outbound DNS and HTTP(S). The sample report works offline.

In the public analyzer, enter a website address and use **Keyword ranking** to check a phrase on Google or Brave Search. Choose the country and optionally enter a city or region. Google also supports a desktop or mobile setting. Sitefolio checks up to three result pages and shows the first matching site's organic position and URL, or how many results were checked. Add `SERPAPI_KEY` to the backend environment, including Render, to activate both engines. Only the keyword and search settings are sent to the search provider. Sitefolio matches the domain locally. The lookup needs no Sitefolio account.

## First project

1. Create an account in Workspace. Add a public HTTP(S) URL. The first audit starts immediately, with weekly monitoring and limited internal-link discovery enabled.
2. Review the top three fixes, affected pages and detailed evidence. Filter page checks by status, category or search term. Download a Markdown fix plan for the team, or export the complete report as JSON.
3. In **Monitoring settings**, choose manual, daily or weekly runs, change internal-link discovery, add URL-encoded paths and manage in-app alerts.
4. Rerun after a fix. Comparable reports show newly failing and resolved rules. Add an existing username under **Project access** to share read-only access, then revoke it from the same panel if needed.

Guest credentials live in the submitting browser. Guest reports expire after seven days. Workspace reports are accessible across signed-in devices for 90 days. Usernames are case-insensitive. Sessions expire after seven days. Account creation shows a one-time recovery code. Save it to reset the password later.

Project owners can open **SEO keyword rankings**, import the English `Queries.csv` from the site's Google Search Console Performance report, and filter by one keyword or phrase per line. Average position, clicks and impressions reflect the export's date range and filters. The import stays in the current browser tab and can be refreshed by importing a newer export.

| Limit | Default |
|---|---:|
| Monitored projects per owner | 3 |
| Pages per project run, including primary | 3 |
| Runs per project per rolling day | 10 |

Guests can submit 15 audits per source IP per rolling hour. A running project audit is reused on repeated submission. The scheduler checks due projects every minute while the process is running. After downtime it runs one overdue audit and schedules the next from that time.

## Audit coverage

The HTML worker evaluates titles, descriptions, canonical links, headings, image alternatives, language, mobile viewport, response-header latency, uncompressed HTML size, image dimensions, HTTPS, mixed content, cookie transport flags, CSP presence and content-type protection. Technology markers include their evidence. The default report shows observed pass counts and reviewed actions. Results concern the requested pages and the checks that ran.

The report lists public technology evidence from the primary page. Exact jQuery, Bootstrap and Lodash versions found in script filenames are checked against OSV's npm advisories. Framework or server versions without a supported package mapping remain visible with an explicit coverage status. Matched advisories link to OSV and show their publication date and fixed versions when supplied. Confirm the actual installed package before acting on a public fingerprint. OSV receives package names and versions, not the scanned URL.

Project audits enforce same-origin navigation and honor robots rules when fetching configured or discovered pages. The first successful page provides the summary when the primary page fails. Coverage identifies individual failures. The Playwright companion renders the primary page's validated HTML at a 390 px viewport and checks rendered labels, image alternatives, H1 count and horizontal overflow. It records JavaScript errors. External requests are blocked, so a page that needs external scripts or styles gets a partial browser result, never a claim of full browser coverage.

## Optional providers

Configure values in the service environment. Docker Compose can read a local ignored `.env` file. Unconfigured providers leave the core product usable.

| Feature | Variables | Operation |
|---|---|---|
| Mobile Lighthouse | `PAGESPEED_KEY` | Enable PageSpeed Insights in the Google project. The owner opts into sending the summary page URL to Google. Displays Performance, Accessibility, Best Practices and SEO scores, available LCP, CLS and blocking time, and the largest measured opportunities. |
| Keyword ranking | `SERPAPI_KEY` | Server-side SerpApi key for [Google](https://serpapi.com/search-api) and [Brave Search](https://serpapi.com/brave-search-api). Each lookup can consume up to three search requests from the provider quota. |

### Ranking admin

Set `RANK_ADMIN_TOKEN` and `RANK_KEY_ENCRYPTION` in the server environment. Generate the two values separately on a trusted machine and paste the outputs into the matching Render environment variables:

```sh
python -c "import secrets; print(secrets.token_urlsafe(32))"
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

After saving and deploying, open `/admin/` and unlock with `RANK_ADMIN_TOKEN`. Use a persistent `AUDIT_DB` volume and preserve `RANK_KEY_ENCRYPTION` across deploys so stored keys and counts remain available. Keep both values out of Git and chat. The existing `SERPAPI_KEY` fills slot 1 when the panel has no replacement for it.

The panel accepts up to three authorized SerpApi keys, stores panel keys encrypted, and shows attempts, failures and readiness per key. Sitefolio tries the next slot when a key returns HTTP 401, 403 or 429 and pauses the failed slot for 15 minutes. Keys on the same provider account can share a quota. **Check provider quota** reads SerpApi's [Account API](https://serpapi.com/account-api), and **Reset counts** clears Sitefolio's local totals. **Clear pause** makes a slot eligible again. Provider credit renewal is handled by SerpApi.

Provider references: [PageSpeed API](https://developers.google.com/speed/docs/insights/v5/reference/pagespeedapi/runpagespeed).

The [browser and technology audit plan](BROWSER_AND_TECH_AUDIT_PLAN.md) specifies the later live-resource browser phase, local Lighthouse worker, wider technology coverage, advisory confidence rules and release gates.

## Deployment

Use one always-on instance with a persistent database volume. The Docker image runs Waitress as an unprivileged user. Start the service with:

```sh
docker compose up -d --build
```

Compose exposes loopback port 8000, stores SQLite in the reports volume and runs Playwright in a separate browser container with no network, database volume or app credentials. The app and browser share only a bounded snapshot-job volume. Terminate HTTPS on your host or reverse proxy, set `PUBLIC_ORIGIN` to the public HTTPS origin and forward requests to the service. Restrict app egress to the public web at the network layer. Never expose the database volume through the web server. A shared reverse-proxy IP shares the guest rate limit by default. If the proxy overwrites X-Forwarded-For and is the only trusted upstream, set `TRUSTED_PROXY` to its exact address.

Without Docker, install the pinned production dependency and run the same application:

```sh
python -m pip install -r requirements.txt
python production.py
```

`HOST`, `PORT` and `AUDIT_DB` configure binding and storage. `BROWSER_JOBS_DIR` enables the optional browser bridge outside Compose, but it must point to a shared directory with a separately isolated worker. If unset or the worker is unavailable, the report says so and keeps the HTML audit. Check `GET /healthz` for application/database readiness. Preserve the database before upgrades. Restore it to the same path to recover accounts, schedules and history. The service adds missing workspace tables alongside existing guest audits. Interrupted queued or running jobs become failed on restart. The scheduler resumes persisted schedules; manual runs can be retried.

## API and tests

Submit `POST /api/audits` with JSON `{"url":"https://example.com"}`. HTTP 202 returns an audit ID and guest token. Poll `GET /api/audits/{id}` with `Authorization: Bearer <token>`. Project reports use the session cookie and membership checks. JSON workspace endpoints under `/api/workspace/` implement register, login, logout, projects, settings, run, share, unshare, and archive. `GET /api/workspace/me` returns accessible projects and recent runs.

```sh
python -m unittest discover -s tests
cd frontend
npm run typecheck
```

The browser acceptance test uses a temporary database, the production server and a controlled page fixture. It exercises an actual desktop and mobile-sized Chromium session. Install Playwright, Waitress and Chrome, then run `python tests/browser_journey.py` and `python tests/browser_worker_journey.py`. CI installs Chromium and sets `BROWSER_CHANNEL=chromium`. Provider tests use signed webhook fixtures and mocked external responses.

The [original product blueprint](Website%20Analyzer%20Blueprint.html) records the long-term architecture and release criteria. This release uses a single-process worker pool and SQLite. Horizontal scaling, live provider configuration and horizontal scaling require deployment setup.
