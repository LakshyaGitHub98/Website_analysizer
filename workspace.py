"""Account workspaces, project access, scheduling and billing."""
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from http.cookies import SimpleCookie
from urllib.parse import urlsplit, urljoin
from urllib.robotparser import RobotFileParser

from analyzer import AGENT, Page, analyze, fetch, reason, target
import browser_audit
import providers


class Problem(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message
        super().__init__(message)


def schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, name TEXT UNIQUE, salt BLOB, password BLOB, customer TEXT UNIQUE, pro INTEGER DEFAULT 0);
    CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, user TEXT, expires INTEGER);
    CREATE TABLE IF NOT EXISTS recovery(user TEXT PRIMARY KEY, digest TEXT);
    CREATE TABLE IF NOT EXISTS attempts(client TEXT, created INTEGER);
    CREATE INDEX IF NOT EXISTS attempts_client ON attempts(client, created);
    CREATE TABLE IF NOT EXISTS projects(id TEXT PRIMARY KEY, owner TEXT, url TEXT, cadence INTEGER DEFAULT 0, due INTEGER DEFAULT 0, paths TEXT DEFAULT '[]', lab INTEGER DEFAULT 0, UNIQUE(owner,url));
    CREATE TABLE IF NOT EXISTS members(project TEXT, user TEXT, PRIMARY KEY(project,user));
    CREATE TABLE IF NOT EXISTS project_runs(audit TEXT PRIMARY KEY, project TEXT, created INTEGER);
    CREATE INDEX IF NOT EXISTS runs_project ON project_runs(project,created);
    CREATE TABLE IF NOT EXISTS billing_events(id TEXT PRIMARY KEY, created INTEGER);
    CREATE TABLE IF NOT EXISTS watches(project TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS alerts(project TEXT, audit TEXT PRIMARY KEY, message TEXT);
    CREATE TABLE IF NOT EXISTS checkouts(user TEXT PRIMARY KEY, url TEXT, expires INTEGER);
    """)
    if "discover" not in {row[1] for row in db.execute("PRAGMA table_info(projects)")}:
        db.execute("ALTER TABLE projects ADD COLUMN discover INTEGER NOT NULL DEFAULT 0")


def stamp():
    return int(time.time())


def token_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def account(db, handler):
    cookie = SimpleCookie()
    cookie.load(handler.headers.get("Cookie",""))
    sid = cookie["sid"].value if "sid" in cookie else ""
    user = db.execute("SELECT u.* FROM users u JOIN sessions s ON s.user=u.id WHERE s.token=? AND s.expires>?", (token_hash(sid),stamp())).fetchone()
    return user, token_hash(sid)


def password_hash(password, salt):
    return hashlib.scrypt(password.encode(),salt=salt,n=16384,r=8,p=1,dklen=32)


def recovery_key(db, uid):
    code = secrets.token_urlsafe(24)
    db.execute("INSERT OR REPLACE INTO recovery VALUES(?,?)",(uid,token_hash(code)))
    return code


def authenticate(db, handler, action, body):
    name, password = body.get("name"), body.get("password")
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{3,40}",name) or not isinstance(password,str) or not 10<=len(password)<=200:
        raise Problem(422,"Use a 3–40 character username and a password of 10–200 characters.")
    client = token_hash(handler.client_address[0])
    db.execute("BEGIN IMMEDIATE")
    db.execute("DELETE FROM attempts WHERE created<?",(stamp()-900,))
    if db.execute("SELECT count(*) FROM attempts WHERE client=?",(client,)).fetchone()[0]>=20:
        raise Problem(429,"Too many sign-in attempts. Try again in 15 minutes.")
    db.execute("INSERT INTO attempts VALUES(?,?)",(client,stamp()))
    db.commit()
    user = db.execute("SELECT * FROM users WHERE name=?",(name.lower(),)).fetchone()
    if action=="register":
        salt, uid = secrets.token_bytes(16), secrets.token_hex(16)
        try:
            db.execute("INSERT INTO users(id,name,salt,password) VALUES(?,?,?,?)",(uid,name.lower(),salt,password_hash(password,salt)))
        except sqlite3.IntegrityError:
            raise Problem(409,"That username is unavailable.")
    elif action=="recover":
        code = body.get("code")
        if not user or not isinstance(code,str) or not db.execute("DELETE FROM recovery WHERE user=? AND digest=?",(user["id"],token_hash(code))).rowcount:
            raise Problem(401,"Incorrect username or recovery code.")
        uid=user["id"]
        salt=secrets.token_bytes(16)
        db.execute("UPDATE users SET salt=?,password=? WHERE id=?",(salt,password_hash(password,salt),uid))
        db.execute("DELETE FROM sessions WHERE user=?",(uid,))
    else:
        match = password_hash(password,user["salt"] if user else bytes(16))
        if not user or not hmac.compare_digest(match,user["password"]):
            raise Problem(401,"Incorrect username or password.")
        uid = user["id"]
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?",(stamp(),))
    db.execute("INSERT INTO sessions VALUES(?,?,?)",(token_hash(token),uid,stamp()+86400*7))
    handler.session_cookie = cookie_header(token,604800)
    return {"ok":True,"recovery":recovery_key(db,uid)} if action in ("register","recover") else {"ok":True}


def cookie_header(value, age):
    secure = "; Secure" if os.getenv("PUBLIC_ORIGIN","").startswith("https://") else ""
    return f"sid={value}; Path=/; HttpOnly; SameSite=Strict; Max-Age={age}{secure}"


def origin(url):
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def project_report(project):
    site = origin(project["url"])
    robots = RobotFileParser()
    robots.parse(fetch(site+"/robots.txt", origin=site, plain=True)[2].splitlines())
    urls = list(dict.fromkeys([project["url"]] + [site+p for p in json.loads(project["paths"])]))
    limit = 10 if project["pro"] else 3
    pages = []
    browser_snapshot = None
    for url in urls:
        try:
            if not robots.can_fetch(AGENT,url):
                raise ValueError("Disallowed by robots.txt.")
            # Check policy on every redirect before opening the next destination.
            snapshot = fetch(url,origin=site,allowed=robots.can_fetch)
            if browser_snapshot is None:
                browser_snapshot = (snapshot[0], snapshot[2])
            pages.append(analyze(*snapshot))
            if project["discover"] and len(urls) < limit:
                document = Page()
                document.feed(snapshot[2])
                for anchor in document.tags.get("a", []):
                    href = anchor.get("href","").strip()
                    if not href or href.startswith("#") or "download" in anchor:
                        continue
                    try:
                        candidate = target(urljoin(snapshot[0],href))
                    except ValueError:
                        continue
                    if origin(candidate)==site and not urlsplit(candidate).query and candidate not in urls and robots.can_fetch(AGENT,candidate):
                        urls.append(candidate)
                    if len(urls)>=limit:
                        break
        except (ValueError,OSError) as exc:
            pages.append({"url":url,"error":reason(exc)[:180]})
    usable = next((p for p in pages if "checks" in p),None)
    if not usable:
        raise ValueError(pages[0]["error"])
    result = providers.enrich(dict(usable),project["lab"])
    if browser_snapshot and os.getenv("BROWSER_JOBS_DIR"):
        result["browser"] = browser_audit.run(*browser_snapshot)
        result["modules"]["browser"] = result["browser"]["status"]
    result["pages"] = pages
    successful = [page for page in pages if "checks" in page]
    findings = {}
    for page in successful:
        for check in page["checks"]:
            if not check["passed"]:
                item = findings.setdefault(check["id"], {
                    "id": check["id"],
                    "group": check["group"],
                    "name": check["name"],
                    "priority": check["priority"],
                    "fix": check["fix"],
                    "pages": [],
                })
                item["pages"].append(page["url"])
    result["siteFindings"] = sorted(
        findings.values(),
        key=lambda item: (item["priority"] != "High", -len(item["pages"]), item["name"]),
    )
    result["siteSummary"] = {
        "scanned": len(successful),
        "failed": len(pages) - len(successful),
        "issues": len(result["siteFindings"]),
    }
    result["actions"] = [
        {"rule": item["id"], "text": item["fix"], "affected": len(item["pages"])}
        for item in result["siteFindings"][:3]
    ]
    result["partial"] = any("error" in p for p in pages) or any(v!="complete" for v in result["modules"].values())
    return result


def find_project(db, uid, pid, owner=False):
    p = db.execute("SELECT p.*,u.pro FROM projects p JOIN users u ON u.id=p.owner WHERE p.id=? AND (p.owner=? OR EXISTS(SELECT 1 FROM members WHERE project=p.id AND user=?))",(pid,uid,uid)).fetchone()
    if not p or (owner and p["owner"]!=uid):
        raise Problem(404,"Project unavailable.")
    return p


def list_projects(db, uid):
    result=[]
    for row in db.execute("SELECT p.id,p.owner,p.url,p.cadence,p.due,p.paths,p.lab,p.discover FROM projects p WHERE owner=? OR id IN (SELECT project FROM members WHERE user=?) ORDER BY rowid DESC",(uid,uid)):
        p=dict(row)
        p["isOwner"]=p.pop("owner")==uid
        p["paths"]=json.loads(p["paths"])
        p["watch"]=bool(db.execute("SELECT 1 FROM watches WHERE project=?",(p["id"],)).fetchone())
        p["alerts"]=[dict(a) for a in db.execute("SELECT audit,message FROM alerts WHERE project=? ORDER BY rowid DESC LIMIT 10",(p["id"],))]
        p["runs"]=[dict(r) for r in db.execute("SELECT a.id,a.created,a.state FROM audits a JOIN project_runs r ON r.audit=a.id WHERE r.project=? ORDER BY r.created DESC,r.rowid DESC LIMIT 20",(p["id"],))]
        p["members"]=[r[0] for r in db.execute("SELECT name FROM users JOIN members ON user=id WHERE project=?",(p["id"],))] if p["isOwner"] else []
        result.append(p)
    return result


def settings(db, p, body):
    days=body.get("days",0)
    paths=body.get("paths",[])
    if days not in (0,1,7) or not isinstance(paths,list) or len(paths)>(9 if p["pro"] else 2):
        raise Problem(422,"Choose a supported schedule and stay within the page limit.")
    for path in paths:
        if not isinstance(path,str) or not path.startswith("/") or path.startswith("//") or len(path)>512 or target(origin(p["url"])+path)!=origin(p["url"])+path:
            raise Problem(422,"Each additional page must be a URL-encoded path on this site.")
    lab = body.get("lab") is True
    if lab and not os.getenv("PAGESPEED_KEY"):
        raise Problem(422,"This integration is unavailable.")
    db.execute("UPDATE projects SET paths=?,cadence=?,due=?,lab=?,discover=? WHERE id=?",(json.dumps(paths),days*86400,stamp()+days*86400 if days else 0,lab,body.get("discover") is True,p["id"]))
    if body.get("watch") is True:
        db.execute("INSERT OR IGNORE INTO watches VALUES(?)",(p["id"],))
    else:
        db.execute("DELETE FROM watches WHERE project=?",(p["id"],))


def billing(db,user,action):
    if not providers.billing_enabled():
        raise Problem(503,"Billing is unavailable on this installation.")
    customer=user["customer"]
    if not customer:
        customer=providers.stripe("customers",{"metadata[user_id]":user["id"]},"sitefolio-user-"+user["id"])["id"]
        db.execute("UPDATE users SET customer=? WHERE id=?",(customer,user["id"]))
        db.commit()
    base=os.environ["PUBLIC_ORIGIN"].rstrip("/")+"/workspace"
    if action=="portal" or user["pro"]:
        response=providers.stripe("billing_portal/sessions",{"customer":customer,"return_url":base})
    else:
        pending=db.execute("SELECT url FROM checkouts WHERE user=? AND expires>?",(user["id"],stamp())).fetchone()
        if pending:
            return {"url":pending[0]}
        response=providers.stripe("checkout/sessions",{"customer":customer,"mode":"subscription","line_items[0][price]":os.environ["STRIPE_PRICE_ID"],"line_items[0][quantity]":1,"success_url":base,"cancel_url":base},"checkout-"+user["id"]+"-"+str(stamp()//1800))
        db.execute("INSERT OR REPLACE INTO checkouts VALUES(?,?,?)",(user["id"],response["url"],response["expires_at"]))
    return {"url":response["url"]}


def webhook(db,raw,signature):
    if not providers.billing_enabled():
        raise Problem(503,"Billing is disabled.")
    event=providers.stripe_event(raw,signature)
    if not event["type"].startswith("customer.subscription."):
        return {"ok":True}
    db.execute("BEGIN IMMEDIATE")
    if db.execute("SELECT 1 FROM billing_events WHERE id=?",(event["id"],)).fetchone():
        return {"ok":True}
    customer=event["data"]["object"]["customer"]
    if db.execute("SELECT 1 FROM users WHERE customer=?",(customer,)).fetchone():
        from urllib.parse import urlencode
        query=urlencode({"customer":customer,"price":os.environ["STRIPE_PRICE_ID"],"status":"all","limit":100})
        subs=providers.stripe("subscriptions?"+query)["data"]
        pro=any(s["status"] in ("active","trialing") for s in subs)
        db.execute("UPDATE users SET pro=? WHERE customer=?",(pro,customer))
        db.execute("DELETE FROM checkouts WHERE user IN (SELECT id FROM users WHERE customer=?)",(customer,))
    db.execute("INSERT INTO billing_events VALUES(?,?)",(event["id"],stamp()))
    return {"ok":True}


def route(db,handler,path,body,enqueue):
    action=path.removeprefix("/api/workspace/").strip("/")
    post=handler.command=="POST"
    if post and action in ("register","login","recover"):
        return authenticate(db,handler,action,body)
    user,session=account(db,handler)
    if not post and action=="me":
        return {"name":user["name"] if user else None,"pro":bool(user and user["pro"]),"billing":providers.billing_enabled(),"lab":bool(os.getenv("PAGESPEED_KEY")),"projects":list_projects(db,user["id"]) if user else []}
    if not user:
        raise Problem(401,"Sign in to open your workspace.")
    if not post:
        raise Problem(404,"Unknown workspace endpoint.")
    uid=user["id"]
    if action=="recovery-key":
        password=body.get("password")
        if not isinstance(password,str) or not hmac.compare_digest(password_hash(password,user["salt"]),user["password"]):
            raise Problem(401,"Incorrect password.")
        return {"recovery":recovery_key(db,uid)}
    if action=="logout":
        db.execute("DELETE FROM sessions WHERE token=?",(session,))
        handler.session_cookie=cookie_header("",0)
    elif action=="projects":
        url=target(body.get("url"))
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT count(*) FROM projects WHERE owner=?",(uid,)).fetchone()[0]>=(20 if user["pro"] else 3):
            raise Problem(429,"Project limit reached.")
        try:
            project_id = secrets.token_hex(12)
            db.execute(
                "INSERT INTO projects(id,owner,url,cadence,due,discover) VALUES(?,?,?,?,?,?)",
                (project_id,uid,url,7*86400,stamp()+7*86400,1),
            )
            db.execute("INSERT INTO watches VALUES(?)", (project_id,))
        except sqlite3.IntegrityError:
            raise Problem(409,"This project already exists.")
        return {"id":project_id}
    elif action in ("checkout","portal"):
        return billing(db,user,action)
    else:
        p=find_project(db,uid,body.get("project",""),owner=True)
        if action=="settings":
            settings(db,p,body)
        elif action=="run":
            return enqueue(db,p)
        elif action in ("share","unshare"):
            member=db.execute("SELECT id FROM users WHERE name=?",(str(body.get("name","")).lower(),)).fetchone()
            if not member or member[0]==uid:
                raise Problem(422,"Enter another registered username.")
            if action=="share":
                db.execute("INSERT OR IGNORE INTO members VALUES(?,?)",(p["id"],member[0]))
            else:
                db.execute("DELETE FROM members WHERE project=? AND user=?",(p["id"],member[0]))
        elif action=="archive":
            db.execute("DELETE FROM members WHERE project=?",(p["id"],))
            db.execute("DELETE FROM projects WHERE id=?",(p["id"],))
        else:
            raise Problem(404,"Unknown workspace action.")
    return {"ok":True}
