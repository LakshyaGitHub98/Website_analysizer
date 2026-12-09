"""Public-page technology evidence and bounded OSV advisory lookups."""
import json
import re
import copy
import threading
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

OSV = "https://api.osv.dev"
_cache = {}
_cache_lock = threading.Lock()
VERSION = re.compile(r"\d+\.\d+(?:\.\d+)?(?:[.-][A-Za-z0-9]+)?")
SCRIPTS = {
    "jQuery": ("jQuery", "jquery", re.compile(r"(?:^|[/_-])jquery(?:[.-]|/)(\d+\.\d+(?:\.\d+)?)(?:[.-]|/|$)", re.I)),
    "Bootstrap": ("Bootstrap", "bootstrap", re.compile(r"(?:^|[/_-])bootstrap(?:[.-]|/)(\d+\.\d+(?:\.\d+)?)(?:[.-]|/|$)", re.I)),
    "Lodash": ("Lodash", "lodash", re.compile(r"(?:^|[/_-])lodash(?:[.-]|/)(\d+\.\d+(?:\.\d+)?)(?:[.-]|/|$)", re.I)),
}


def detect(page, headers):
    found = {}

    def add(name, evidence, version=None, package=None):
        current = found.get(name)
        if not current or version and not current["version"]:
            found[name] = {
                "name": name,
                "version": version,
                "evidence": evidence[:180],
                "confidence": "high" if version else "medium",
                "package": package,
                "ecosystem": "npm" if package else None,
            }

    generator = next((m.get("content", "") for m in page.tags.get("meta", [])
                      if m.get("name", "").lower() == "generator"), "")
    if generator.lower().startswith("wordpress"):
        version = VERSION.search(generator)
        add("WordPress", "Generator meta tag: " + generator, version.group() if version else None)
    for script in page.tags.get("script", []):
        src = script.get("src", "")
        path = urlsplit(src).path
        if "/_next/static/" in path:
            add("Next.js", "Script path contains /_next/static/")
        if "/_nuxt/" in path:
            add("Nuxt", "Script path contains /_nuxt/")
        if "/wp-content/" in path:
            add("WordPress", "Script path contains /wp-content/")
        for name, package, pattern in SCRIPTS.values():
            match = pattern.search(path)
            if match:
                add(name, f"Script filename: {path[-150:]}", match.group(1), package)
    server = headers.get("Server", "")
    if server:
        name = server.split("/", 1)[0].split(" ", 1)[0]
        if name.lower() in ("nginx", "apache", "cloudflare"):
            version = VERSION.search(server)
            add(name, "Server response header", version.group() if version else None)
    return list(found.values())


def osv_request(path, payload=None):
    body = json.dumps(payload).encode() if payload is not None else None
    headers = {"Content-Type": "application/json", "User-Agent": "Sitefolio/2.0"}
    with urlopen(Request(OSV + path, body, headers), timeout=8) as response:
        content = response.read(512 * 1024 + 1)
    if len(content) > 512 * 1024:
        raise ValueError("OSV response exceeded limit")
    return json.loads(content)


def advisories(technologies):
    matches = [tech for tech in technologies if tech["package"] and tech["version"]]
    cache_key = tuple((tech["name"], tech["version"], tech["package"]) for tech in technologies)
    with _cache_lock:
        cached = _cache.get(cache_key)
        if cached and cached[0] > time.monotonic():
            return copy.deepcopy(cached[1])
    result = {
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "status": "complete" if matches else "no versioned packages",
        "items": [],
        "coverage": [{"name": t["name"], "version": t["version"],
                      "status": "queried" if t in matches[:8] else
                                "not checked (limit)" if t in matches else
                                "version unknown" if not t["version"] else "advisory source unsupported"}
                     for t in technologies],
    }
    if not matches:
        return result
    queries = [{"package": {"name": t["package"], "ecosystem": t["ecosystem"]},
                "version": t["version"]} for t in matches[:8]]
    try:
        response = osv_request("/v1/querybatch", {"queries": queries})
        rows = response["results"]
        if len(rows) != len(queries):
            raise ValueError("Incomplete OSV response")
        cutoff = datetime.now(timezone.utc) - timedelta(days=90)
        for tech, row in zip(matches[:8], rows):
            if row.get("next_page_token") or len(row.get("vulns", [])) > 5:
                result["status"] = "partial"
                next(c for c in result["coverage"] if c["name"] == tech["name"])["status"] = "partial advisory list"
            for summary in row.get("vulns", [])[:5]:
                advisory_id = summary.get("id", "")
                if not re.fullmatch(r"[A-Za-z0-9_-]{3,80}", advisory_id):
                    continue
                detail = osv_request("/v1/vulns/" + advisory_id)
                published = detail.get("published")
                try:
                    recent = datetime.fromisoformat(published.replace("Z", "+00:00")) >= cutoff if published else False
                except ValueError:
                    recent = False
                fixed = sorted({event["fixed"] for affected in detail.get("affected", [])
                                if affected.get("package", {}).get("name") == tech["package"]
                                and affected.get("package", {}).get("ecosystem") == tech["ecosystem"]
                                for rng in affected.get("ranges", []) for event in rng.get("events", [])
                                if event.get("fixed")})[:5]
                result["items"].append({
                    "id": advisory_id,
                    "technology": tech["name"],
                    "version": tech["version"],
                    "summary": detail.get("summary", "")[:300],
                    "published": published,
                    "recent": recent,
                    "fixedVersions": fixed,
                    "source": "https://osv.dev/vulnerability/" + advisory_id,
                })
    except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
        result["status"] = "unavailable"
        result["items"] = []
        for coverage in result["coverage"]:
            if coverage["status"] == "queried":
                coverage["status"] = "lookup unavailable"
    if result["status"] in ("complete", "partial", "no versioned packages"):
        with _cache_lock:
            if len(_cache) >= 256:
                _cache.pop(next(iter(_cache)))
            _cache[cache_key] = (time.monotonic() + 6 * 3600, copy.deepcopy(result))
    return result
