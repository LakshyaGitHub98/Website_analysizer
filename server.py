"""Run with python server.py. One process owns the bounded local job queue."""
import hashlib
import json
import os
import secrets
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from analyzer import analyze, fetch, target

ROOT = Path(__file__).resolve().parent
DB = os.environ.get("AUDIT_DB", str(ROOT / "reports.sqlite3"))
POOL = ThreadPoolExecutor(3)
SLOTS = threading.BoundedSemaphore(12)
TTL = 7 * 86400
ASSETS = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"), "/style.css": ("style.css", "text/css")}


def database():
    return sqlite3.connect(DB, timeout=10)


def init():
    with database() as db:
        db.execute("CREATE TABLE IF NOT EXISTS audits(id TEXT PRIMARY KEY, token TEXT, client TEXT, created INTEGER, state TEXT, payload TEXT)")
        db.execute("DELETE FROM audits WHERE created < ?", (time.time() - TTL,))
        db.execute("UPDATE audits SET state='failed',payload=? WHERE state IN ('queued','fetching','analyzing')", (json.dumps({"error": "The service restarted. Run this audit again."}),))


def update(key, state, payload=None):
    with database() as db:
        db.execute("UPDATE audits SET state=?,payload=? WHERE id=?", (state, json.dumps(payload), key))


def work(key, url):
    try:
        update(key, "fetching")
        data = fetch(url)
        update(key, "analyzing")
        update(key, "complete", analyze(*data))
    except ValueError as exc:
        update(key, "failed", {"error": str(exc)[:200]})
    except Exception:
        update(key, "failed", {"error": "The page could not be read. Check its address, TLS certificate or availability."})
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
        self.send_header("Content-Type", media + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; object-src 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ASSETS:
            name, media = ASSETS[path]
            return self.reply(200, (ROOT / "web" / name).read_bytes(), media)
        if path.startswith("/api/audits/"):
            with database() as db:
                row = db.execute("SELECT token,created,state,payload FROM audits WHERE id=?", (path.split("/")[-1],)).fetchone()
            auth = self.headers.get("Authorization", "").removeprefix("Bearer ")
            if row and secrets.compare_digest(digest(auth), row[0]) and row[1] > time.time() - TTL:
                return self.reply(200, dict(created=row[1], state=row[2], result=json.loads(row[3])))
        self.reply(404, {"error": "Report or page unavailable."})

    def do_POST(self):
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
                db.execute("DELETE FROM audits WHERE created < ?", (now - TTL,))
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


if __name__ == "__main__":
    init()
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    print(f"Website Analyzer running at http://{host}:{port}", flush=True)
    ThreadingHTTPServer((host, port), Handler).serve_forever()
