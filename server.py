"""Run with python server.py. One process owns the bounded local job queue."""
import hashlib
import base64
import mimetypes
import re
import json
import os
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from analyzer import FALLBACK, analyze, fetch, reason, target
import browser_audit
import providers
import rank_admin
import workspace

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("AUDIT_DB", str(ROOT / "reports.sqlite3"))
MAX_WORKERS = 3
MAX_JOBS = 12
POOL = ThreadPoolExecutor(MAX_WORKERS)
SLOTS = threading.BoundedSemaphore(MAX_JOBS)
STARTED = int(time.time())
TTL = 7 * 86400
FRONTEND = ROOT / "frontend" / "out"


def static_asset(path):
    if path in ("/", "/workspace", "/workspace/", "/admin", "/admin/"):
        file = FRONTEND / path.strip("/") / "index.html"
    elif path.startswith("/_next/static/") and re.fullmatch(r"/[A-Za-z0-9_./~%-]+", path):
        file = FRONTEND / path.lstrip("/")
    else:
        return None
    file = file.resolve()
    if file.is_relative_to(FRONTEND.resolve()) and file.is_file():
        media = {".js":"text/javascript",".css":"text/css",".html":"text/html"}.get(file.suffix)
        return file.read_bytes(), media or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
    return None


def database():
    connection = sqlite3.connect(DB, timeout=10)
    connection.row_factory = sqlite3.Row
    return connection


def health():
    started = STARTED
    payload = {
        "ok": True,
        "service": "sitefolio-analyzer",
        "time": int(time.time()),
        "uptime_seconds": max(0, int(time.time()) - started),
        "database": {"ok": False},
        "queue": {
            "max_workers": MAX_WORKERS,
            "max_jobs": MAX_JOBS,
            "available_slots": None,
        },
    }
    try:
        with database() as db:
            db.execute("SELECT 1")
            rows = db.execute(
                "SELECT state, COUNT(*) AS n FROM audits WHERE state IN ('queued','fetching','analyzing') GROUP BY state"
            ).fetchall()
            counts = {row["state"]: int(row["n"]) for row in rows}
        payload["database"]["ok"] = True
        payload["queue"]["active_jobs"] = sum(counts.values())
        payload["queue"]["queued"] = counts.get("queued", 0)
        payload["queue"]["running"] = counts.get("fetching", 0) + counts.get("analyzing", 0)
    except Exception as exc:
        payload["ok"] = False
        payload["database"] = {"ok": False, "error": type(exc).__name__}

    # BoundedSemaphore doesn't expose a reliable public count across Python versions;
    # derive from active job ceiling when DB is reachable, else report unknown.
    active = payload["queue"].get("active_jobs")
    payload["queue"]["available_slots"] = None if active is None else max(0, MAX_JOBS - active)
    return payload


def init():
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS audits(id TEXT PRIMARY KEY, token TEXT, client TEXT, created INTEGER, state TEXT, payload TEXT)")
        workspace.schema(db)
        rank_admin.schema(db)
        prune(db)
        db.execute("UPDATE audits SET state='failed',payload=? WHERE state IN ('queued','fetching','analyzing')", (json.dumps({"error": "The service restarted. Run this audit again."}),))


def update(key, state, payload=None):
    with database() as db:
        db.execute("UPDATE audits SET state=?,payload=? WHERE id=?", (state, json.dumps(payload), key))
        watch=db.execute("SELECT w.project FROM watches w JOIN project_runs r ON r.project=w.project WHERE r.audit=?",(key,)).fetchone()
        if watch and state in ("complete","failed"):
            message=None
            if state=="failed":
                message="Audit failed · "+payload["error"]
            elif payload.get("partial"):
                message="Some pages or integrations returned partial results."
            else:
                prev=db.execute("SELECT a.payload FROM audits a JOIN project_runs r ON r.audit=a.id WHERE r.project=? AND r.audit!=? AND a.state='complete' ORDER BY r.rowid DESC LIMIT 1",(watch[0],key)).fetchone()
                if prev:
                    old=json.loads(prev[0])
                    if old["url"]==payload["url"] and old["version"]==payload["version"]:
                        passed={c["id"] for c in old["checks"] if c["passed"]}
                        changed=[c["name"] for c in payload["checks"] if not c["passed"] and c["id"] in passed]
                        if changed:
                            message="Newly failing · "+", ".join(changed)
            if message:
                db.execute("INSERT OR REPLACE INTO alerts VALUES(?,?,?)",(watch[0],key,message))


def prune(db):
    db.execute("DELETE FROM audits WHERE created < ? AND (created < ? OR id NOT IN (SELECT audit FROM project_runs))",(time.time()-TTL,time.time()-90*86400))
    db.execute("DELETE FROM project_runs WHERE audit NOT IN (SELECT id FROM audits)")
    db.execute("DELETE FROM alerts WHERE audit NOT IN (SELECT id FROM audits)")
    db.execute("DELETE FROM watches WHERE project NOT IN (SELECT id FROM projects)")


def enqueue_project(db, project, scheduled=False):
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    project = workspace.find_project(db,project["owner"],project["id"],owner=True)
    now = int(time.time())
    if scheduled and (not project["cadence"] or project["due"]>now):
        raise workspace.Problem(409,"This project is not due for a scheduled audit.")
    if not project["pro"]:
        eligible = db.execute("SELECT id FROM projects WHERE owner=? ORDER BY rowid LIMIT 3",(project["owner"],)).fetchall()
        if project["id"] not in {p[0] for p in eligible}:
            raise workspace.Problem(429,"Monitoring is limited to the first three projects. Remove an earlier project to monitor this one.")
    active=db.execute("SELECT a.id FROM project_runs r JOIN audits a ON a.id=r.audit WHERE r.project=? AND a.state IN ('queued','fetching','analyzing')",(project["id"],)).fetchone()
    if active:
        return {"id":active[0]}
    count=db.execute("SELECT count(*) FROM project_runs WHERE project=? AND created>?",(project["id"],now-86400)).fetchone()[0]
    if count >= (100 if project["pro"] else 10) or not SLOTS.acquire(blocking=False):
        raise workspace.Problem(429,"Project quota reached or workers busy.")
    key=secrets.token_hex(16)
    try:
        db.execute("INSERT INTO audits VALUES(?,?,?,?,?,?)",(key,"project",project["owner"],now,"queued","null"))
        db.execute("INSERT INTO project_runs VALUES(?,?,?)",(key,project["id"],now))
        if scheduled:
            db.execute("UPDATE projects SET due=? WHERE id=?",(now+project["cadence"],project["id"]))
        db.commit()
        options=dict(project)
        if not project["pro"]:
            options["paths"]=json.dumps(json.loads(options["paths"])[:2])
        POOL.submit(work,key,project["url"],options)
    except Exception:
        SLOTS.release()
        raise
    return {"id":key}


def tick():
    with database() as db:
        prune(db)
        db.commit()
        projects=db.execute("SELECT * FROM projects WHERE cadence>0 AND due<=? ORDER BY due",(time.time(),)).fetchall()
        for project in projects:
            try:
                enqueue_project(db,project,scheduled=True)
                db.commit()
            except workspace.Problem:
                db.rollback()


def scheduler():
    while True:
        try:
            tick()
        except sqlite3.Error:
            print("Scheduler database unavailable; retrying in one minute.", flush=True)
        time.sleep(60)


def work(key, url, project=None):
    try:
        update(key, "fetching")
        if project:
            update(key,"analyzing")
            result=workspace.project_report(project)
        else:
            data = fetch(url)
            update(key, "analyzing")
            result=providers.enrich(analyze(*data))
            if os.getenv("BROWSER_JOBS_DIR"):
                result["browser"] = browser_audit.run(data[0], data[2])
                result["modules"]["browser"] = result["browser"]["status"]
        update(key, "complete", result)
    except ValueError as exc:
        update(key, "failed", {"error": reason(exc)})
    except Exception:
        update(key, "failed", {"error": FALLBACK})
    finally:
        SLOTS.release()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(10)

    def reply(self, status, data, media="application/json"):
        raw = json.dumps(data).encode() if media == "application/json" else data
        self.send_response(status)
        if getattr(self,"session_cookie",None):
            self.send_header("Set-Cookie",self.session_cookie)
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        policy = "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'"
        if media == "text/html":
            scripts = re.findall(rb"<script(?:\s[^>]*)?>(.*?)</script>", raw, re.S)
            hashes = ["'sha256-" + base64.b64encode(hashlib.sha256(script).digest()).decode() + "'" for script in scripts if script]
            policy += "; script-src 'self' " + " ".join(hashes) + "; style-src 'self' 'unsafe-inline'"
        self.send_header("Content-Security-Policy", policy)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/admin/ranking":
            return self.ranking_admin()
        if path == "/api/keyword-rank":
            with closing(database()) as db:
                available = bool(rank_admin.configured_keys(db))
            return self.reply(200, {"available": available})
        if path in ("/healthz", "/health", "/api/health"):
            payload = health()
            return self.reply(200 if payload["ok"] else 503, payload)
        if path.startswith("/api/workspace/"):
            return self.workspace_request(path)
        asset = static_asset(path)
        if asset:
            return self.reply(200, *asset)
        if path.startswith("/api/audits/"):
            with database() as db:
                key=path.split("/")[-1]
                row = db.execute("SELECT token,created,state,payload FROM audits WHERE id=?", (key,)).fetchone()
                if row and row["token"]=="project":
                    user,_=workspace.account(db,self)
                    relation=db.execute("SELECT project FROM project_runs WHERE audit=?",(key,)).fetchone()
                    try:
                        if user and relation and row["created"]>time.time()-90*86400:
                            workspace.find_project(db,user["id"],relation[0])
                            result=json.loads(row["payload"])
                            if result and row["state"]=="complete":
                                previous=db.execute("SELECT a.payload FROM audits a JOIN project_runs r ON r.audit=a.id WHERE r.project=? AND a.state='complete' AND r.rowid<(SELECT rowid FROM project_runs WHERE audit=?) ORDER BY r.rowid DESC LIMIT 1",(relation[0],key)).fetchone()
                                if previous:
                                    prior=json.loads(previous[0])
                                    if prior["url"]==result["url"] and prior["version"]==result["version"]:
                                        before={c["id"]:c["passed"] for c in prior["checks"]}
                                        result["regressions"]=[c["name"] for c in result["checks"] if not c["passed"] and before.get(c["id"]) is True]
                                        result["resolved"]=[c["name"] for c in result["checks"] if c["passed"] and before.get(c["id"]) is False]
                            return self.reply(200,dict(created=row["created"],state=row["state"],result=result))
                    except workspace.Problem:
                        pass
                    return self.reply(404,{"error":"Report unavailable."})
            auth = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if row and secrets.compare_digest(digest(auth), row[0]) and row[1] > time.time() - TTL:
                return self.reply(200, dict(created=row[1], state=row[2], result=json.loads(row[3])))
        self.reply(404, {"error": "Report or page unavailable."})

    def ranking_admin(self):
        if not rank_admin.authorized(self.headers.get("Authorization", "")):
            return self.reply(401, {"error": "Admin access requires a valid token."})
        try:
            if self.command != "POST":
                with closing(database()) as db:
                    return self.reply(200, rank_admin.snapshot(db))
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4096 or self.headers.get_content_type() != "application/json":
                raise rank_admin.AdminError("Send a small JSON request.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or type(body.get("slot")) is not int or not 1 <= body["slot"] <= 3:
                raise rank_admin.AdminError("Choose a key slot from 1 to 3.")
            action, slot = body.get("action"), body["slot"]
            with closing(database()) as db, db:
                if action == "quota":
                    item = rank_admin.configured_keys(db).get(slot)
                    if not item:
                        raise rank_admin.AdminError("This slot has no key.")
                else:
                    rank_admin.edit(db, action, slot, body.get("key"))
                    payload = rank_admin.snapshot(db)
            return self.reply(200, rank_admin.quota(item) if action == "quota" else payload)
        except rank_admin.AdminError as exc:
            return self.reply(422, {"error": str(exc)})
        except (ValueError, sqlite3.Error):
            return self.reply(422, {"error": "Could not apply the admin request."})

    def keyword_rank(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 8192 or self.headers.get_content_type() != "application/json":
                raise ValueError("Send a small JSON request.")
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Enter a website and keyword.")
            host = providers.rank_host(body.get("url"))
            keyword = body.get("keyword")
            country, device = body.get("country"), body.get("device")
            engine, location = body.get("engine", "google"), body.get("location", "")
            if not isinstance(keyword, str) or not 0 < len(keyword.strip()) <= 150:
                raise ValueError("Enter a keyword or phrase up to 150 characters.")
            if not isinstance(engine, str) or engine not in providers.RANK_ENGINES:
                raise ValueError("Choose Google or Brave Search.")
            if (not isinstance(country, str) or country not in providers.RANK_COUNTRIES
                    or (engine == "google" and (not isinstance(device, str) or device not in providers.RANK_DEVICES))):
                raise ValueError("Choose a supported country and device.")
            if not isinstance(location, str) or len(location.strip()) > 120 or any(ord(c) < 32 for c in location):
                raise ValueError("Enter a city or region up to 120 characters.")
        except ValueError as exc:
            return self.reply(422, {"error": str(exc)})
        if not providers.RANK_SLOTS.acquire(blocking=False):
            return self.reply(429, {"error": "Ranking checks are busy. Try again shortly."})
        try:
            if not providers.allow_rank(self.client_address[0]):
                return self.reply(429, {"error": "Too many ranking checks. Try again in a minute."})
            try:
                result = providers.search_rank(host, keyword.strip(), country, device,
                                               engine=engine, location=location.strip(),
                                               fetch_page=lambda params: rank_admin.search_page(database, params))
            except (OSError, ValueError, AttributeError, TypeError, KeyError, sqlite3.Error):
                return self.reply(503, {"error": rank_admin.PUBLIC_ERROR})
            return self.reply(200, result)
        finally:
            providers.RANK_SLOTS.release()

    def do_POST(self):
        if self.path == "/api/admin/ranking":
            return self.ranking_admin()
        if self.path == "/api/keyword-rank":
            return self.keyword_rank()
        if self.path.startswith("/api/workspace/") or self.path=="/api/stripe/webhook":
            return self.workspace_request(self.path)
        if self.path != "/api/audits":
            return self.reply(404, {"error": "Unknown endpoint."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError("Send a small JSON request.")
            body = json.loads(self.rfile.read(length))
            url = target(body.get("url") if isinstance(body, dict) else None)
        except (ValueError, UnicodeError) as exc:
            return self.reply(422, {"error": str(exc)})
        if not SLOTS.acquire(blocking=False):
            return self.reply(429, {"error": "The audit queue is full. Try again shortly."})
        key, token = secrets.token_hex(16), secrets.token_urlsafe(32)
        client = digest(self.client_address[0])
        now = int(time.time())
        try:
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                prune(db)
                count = db.execute("SELECT count(*) FROM audits WHERE client=? AND created>?", (client, now - 3600)).fetchone()[0]
                if count >= 15:
                    SLOTS.release()
                    return self.reply(429, {"error": "Hourly limit reached. Try again after your oldest audit is one hour old."})
                db.execute("INSERT INTO audits VALUES(?,?,?,?,?,?)", (key, digest(token), client, now, "queued", "null"))
            POOL.submit(work, key, url)
        except Exception:
            SLOTS.release()
            raise
        self.reply(202, dict(id=key, token=token))

    def workspace_request(self,path):
        try:
            with database() as db:
                if path=="/api/stripe/webhook":
                    length=int(self.headers.get("Content-Length",0))
                    if not 0<length<=262144:
                        raise ValueError("Invalid webhook length.")
                    result=workspace.webhook(db,self.rfile.read(length),self.headers.get("Stripe-Signature",""))
                else:
                    body={}
                    if self.command=="POST":
                        length=int(self.headers.get("Content-Length",0))
                        if not 0<length<=8192 or self.headers.get_content_type()!="application/json":
                            raise ValueError("A small JSON object is required.")
                        body=json.loads(self.rfile.read(length))
                        if not isinstance(body,dict):
                            raise ValueError("Invalid request.")
                    result=workspace.route(db,self,path,body,enqueue_project)
            self.reply(200,result)
        except workspace.Problem as exc:
            self.reply(exc.status,{"error":exc.message})
        except (ValueError,UnicodeError):
            self.reply(422,{"error":"Invalid request or unreadable site. Check the address and submitted values."})
        except OSError:
            self.reply(502,{"error":"External service unavailable. Check connectivity and configuration."})


if __name__ == "__main__":
    init()
    threading.Thread(target=scheduler,daemon=True).start()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Website Analyzer running at http://{host}:{port}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
