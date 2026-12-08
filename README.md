# Sitefolio · Website Analyzer

Submit a public page, inspect the evidence behind each check, fix the page and compare a repeat audit. Built with Python 3.10+ and browser-native HTML, CSS and JavaScript. The application runs without package installation or API keys.

## Run locally

```sh
python server.py
```

Open http://127.0.0.1:8000. The sample report works offline. Live audits require outbound DNS and HTTP(S). Use `PORT`, `HOST` and `AUDIT_DB` to change the defaults. The default bind address is loopback.

## What ships

* A responsive URL form, live job stages, actionable evidence, category pass counts, a findings filter, JSON export and a sample report.
* Up to twelve HTML and response checks covering SEO, accessibility, transport, headers, response latency and document weight. Technology hints include their source. Performance observations are from the worker's network. Browser rendering, Lighthouse scores, field vitals and manual accessibility review require separate measurements.
* Recent audit access on the submitting browser, reruns and change counts for matching final URLs and rule versions. Clearing browser storage loses guest access.
* A bounded three-worker queue, per-client quota, public-IP checks at every redirect, pinned connections, verified TLS, response size limits and single-process SQLite persistence. The worker reads one HTML document and never executes site scripts or visits discovered links.

## API

`POST /api/audits` with JSON `{"url":"https://example.com"}` returns HTTP 202 with an ID and bearer token. Poll `GET /api/audits/{id}` with `Authorization: Bearer <token>`. States are queued, fetching, analyzing, complete and failed. Complete responses include the final URL, measurements, version, technology evidence and check outcomes. Tokens are stored hashed server-side. Guest access expires after seven days. Expired rows are pruned at startup and admission.

## Delivery and operations

Open **Website Analyzer Blueprint.html** for the target architecture, product specifications, phased backlog, UI behaviour and launch gates. This implementation is a single-process HTML audit MVP. Browser workers, AI summaries, account-based projects, verified multi-page crawling, schedules and paid billing remain roadmap work.

Use one process with persistent writable storage. Put TLS, request limits and a restricted outbound network in front of a public deployment. The built-in HTTP server is intended for local use. A reverse proxy sharing one source IP will share its quota. Stop the service and back up the database file before migration. On restart, interrupted runs appear as failed and can be rerun.

## Verification

```sh
python -m unittest discover -s tests
node --check web/app.js
```
