# Sitefolio · Website Analyzer

Sitefolio turns a public URL into evidence-backed fixes. A guest can audit a page immediately. A site owner can create a private project, verify an HTTPS site, schedule recurring audits and give teammates read access.

## Start

Requires Python 3.10 or newer. From the repository root:

```sh
python server.py
```

Open [the analyzer](http://127.0.0.1:8000) or [your workspace](http://127.0.0.1:8000/workspace). Core features run with the Python standard library. Real audits need outbound DNS and HTTP(S). The sample report works offline.

## First project

1. Create an account in Workspace. Add the HTTPS URL for the primary page.
2. Copy the generated verification meta tag into the **head of the site's HTTPS homepage**. The homepage and project must use the same origin. Keep the tag published and select **Verify ownership**.
3. In **Monitoring settings**, enter additional URL-encoded paths, select manual, daily or weekly runs and optionally enable in-app alerts. Save.
4. Select **Run project audit**. Open a finding to see the underlying observation and suggested fix. Inspect coverage for each page, expand failed checks, or export JSON.
5. Rerun after a fix. Comparable primary-page reports show newly failing and resolved rules. Alerts for regressions, partial results and failures appear on the project card when enabled. Add an existing username under **Project access** to share read-only access. Revoke access from the same panel.

Guest credentials live in the submitting browser. Guest reports expire after seven days. Workspace reports are accessible across signed-in devices for 90 days. Usernames are case-insensitive. Sessions expire after seven days. This release has no email-based password reset.

| Limit | Free | Pro |
|---|---:|---:|
| Monitored projects per owner | 3 | 20 |
| Pages per project run, including primary | 3 | 10 |
| Runs per project per rolling day | 10 | 100 |

Guests can submit 15 audits per source IP per rolling hour. A running project audit is reused on repeated submission. The scheduler checks due projects every minute while the process is running. After downtime it runs one overdue audit and schedules the next from that time. Downgraded workspaces retain reports and monitoring continues within free limits.

## Audit coverage

The HTML worker evaluates titles, descriptions, canonical links, headings, image alternatives, language, mobile viewport, response-header latency, uncompressed HTML size, HTTPS, CSP presence and content-type protection. Technology markers include their evidence. The default report shows observed pass counts and reviewed actions. Results concern the requested pages and the checks that ran.

Project audits recheck ownership before every run, enforce same-origin navigation and honor robots rules when fetching the configured content pages. The first successful page provides the summary when the primary page fails. Coverage identifies individual failures. The browser measurements below are optional.

## Optional providers

Configure values in the service environment. Docker Compose can read a local ignored `.env` file. Unconfigured providers leave the core product usable.

| Feature | Variables | Operation |
|---|---|---|
| Mobile Lighthouse | `PAGESPEED_KEY` | Enable PageSpeed Insights in the Google project. The owner opts into sending the summary page URL to Google. Displays lab Performance and Accessibility scores plus available LCP, CLS and blocking time. |
| AI prioritization | `OPENAI_API_KEY`, `OPENAI_MODEL` | Use a model available to your account that supports the Responses API. Sends reviewed rule IDs, priority and remedies. Validates returned IDs. Reviewed fixes remain available on provider failure. |
| Subscription billing | `STRIPE_SECRET_KEY`, `STRIPE_PRICE_ID`, `STRIPE_WEBHOOK_SECRET`, `PUBLIC_ORIGIN` | Configure a recurring price and enable the Stripe customer portal. Use one Stripe mode consistently. Checkout and the portal are available from Workspace. |

Register **POST /api/stripe/webhook** in Stripe for customer.subscription.created, customer.subscription.updated and customer.subscription.deleted. Stripe signatures and timestamp freshness are verified. The service reconciles the customer's current subscriptions for the configured price and deduplicates events. Active and trialing subscriptions grant Pro. Use test mode to exercise checkout, cancellation, upgrade and webhook replay before switching to live billing. Pricing and currency come from your Stripe price.

Provider references: [PageSpeed API](https://developers.google.com/speed/docs/insights/v5/reference/pagespeedapi/runpagespeed), [OpenAI Responses](https://platform.openai.com/docs/api-reference/responses/create), [Stripe Checkout](https://docs.stripe.com/api/checkout/sessions/create).

## Deployment

Use one always-on instance with a persistent database volume. The Docker image runs Waitress as an unprivileged user. Start the service with:

```sh
docker compose up -d --build
```

Compose exposes loopback port 8000 and stores the SQLite database in the reports volume. Terminate HTTPS on your host or reverse proxy, set `PUBLIC_ORIGIN` to the public HTTPS origin and forward requests to the service. Restrict worker egress to the public web at the network layer. Never expose the database volume through the web server. A shared reverse-proxy IP shares the guest rate limit by default. If the proxy overwrites X-Forwarded-For and is the only trusted upstream, set `TRUSTED_PROXY` to its exact address.

Without Docker, install the pinned production dependency and run the same application:

```sh
python -m pip install -r requirements.txt
python production.py
```

`HOST`, `PORT` and `AUDIT_DB` configure binding and storage. Check `GET /healthz` for application/database readiness. Preserve the database before upgrades. Restore it to the same path to recover accounts, schedules and history. The service adds missing workspace tables alongside existing guest audits. Interrupted queued or running jobs become failed on restart. The scheduler resumes persisted schedules; manual runs can be retried.

## API and verification

Submit `POST /api/audits` with JSON `{"url":"https://example.com"}`. HTTP 202 returns an audit ID and guest token. Poll `GET /api/audits/{id}` with `Authorization: Bearer <token>`. Project reports use the session cookie and membership checks. JSON workspace endpoints under `/api/workspace/` implement register, login, logout, projects, verify, settings, run, share, unshare, archive, checkout and portal. `GET /api/workspace/me` returns accessible projects and recent runs.

```sh
python -m unittest discover -s tests
node --check web/app.js
node --check web/workspace.js
```

The browser acceptance test uses a temporary database, the production server and a controlled page fixture. It exercises an actual desktop and mobile-sized Chromium session. Install Playwright, Waitress and Chrome, then run `python tests/browser_journey.py`. CI installs Chromium and sets `BROWSER_CHANNEL=chromium`. Provider tests use signed webhook fixtures and mocked external responses.

The [original product blueprint](Website%20Analyzer%20Blueprint.html) records the long-term architecture and release criteria. This release uses a single-process worker pool and SQLite. Horizontal scaling, field Core Web Vitals and open-ended site discovery remain future work.
