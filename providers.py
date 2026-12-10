"""Optional provider adapters. All provider destinations are fixed."""
import hashlib
import hmac
import json
import os
import re
import threading
import time
from collections import deque
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen
from technology import advisories


def request(url, data=None, headers=None, timeout=25):
    with urlopen(Request(url, data=data, headers=headers or {}), timeout=timeout) as response:
        return json.load(response)


RANK_COUNTRIES = {"in": "India", "us": "United States", "gb": "United Kingdom", "ca": "Canada", "au": "Australia"}
RANK_DEVICES = {"desktop", "mobile"}
RANK_ENGINES = {"google", "brave"}
RANK_SLOTS = threading.BoundedSemaphore(3)
RANK_LOCK = threading.Lock()
RANK_ATTEMPTS = deque()


def rank_host(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2048:
        raise ValueError("Enter a public website address.")
    value = value.strip()
    parsed = urlsplit(value if "://" in value else "https://" + value)
    host = (parsed.hostname or "").rstrip(".").encode("idna").decode().lower()
    label = r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
    if (parsed.scheme not in ("http", "https") or parsed.username is not None
            or len(host) > 253 or not re.fullmatch(rf"(?:{label}\.)+{label}", host)
            or not any(char.isalpha() for char in host.rsplit(".", 1)[-1])):
        raise ValueError("Enter a public website address, such as example.com.")
    return host.removeprefix("www.")


def allow_rank(client):
    now = time.monotonic()
    with RANK_LOCK:
        while RANK_ATTEMPTS and now - RANK_ATTEMPTS[0][0] >= 60:
            RANK_ATTEMPTS.popleft()
        if len(RANK_ATTEMPTS) >= 15 or sum(ip == client for _, ip in RANK_ATTEMPTS) >= 4:
            return False
        RANK_ATTEMPTS.append((now, client))
        return True


def rank_target(row):
    for field in ("link", "url", "displayed_link", "display_url", "domain"):
        value = row.get(field)
        if not isinstance(value, str) or not value.strip():
            continue
        value = value.strip()
        displayed = field in ("displayed_link", "display_url", "domain")
        if displayed:
            value = re.split(r"\s+[›»>]\s*", value, maxsplit=1)[0]
        if "\\" in value or any(char.isspace() or ord(char) < 32 for char in value):
            continue
        if value.startswith("//"):
            value = "https:" + value
        if "://" not in value:
            value = "https://" + value
        try:
            host = rank_host(value)
        except ValueError:
            continue
        return host, None if displayed else value
    return "", None


def search_rank(host, keyword, country, device, key=None, *, engine="google", location="", fetch_page=None):
    position = 0
    start = 0
    google = engine == "google"
    offset_param = "start" if google else "offset"
    params = dict(engine=engine, q=keyword)
    if google:
        params.update(gl=country, hl="en", device=device)
    else:
        params.update(country=country, language="en")
    search_location = location or RANK_COUNTRIES[country]
    params["location"] = ",".join(part.strip() for part in search_location.split(","))
    result = dict(domain=host, keyword=keyword, country=country, device=device if google else None,
                  engine=engine, location=location,
                  pagesChecked=0, resultsChecked=0, domainsChecked=0, firstResults=[], match=None)
    for page in range(1, 4):
        params[offset_param] = start
        data = (fetch_page(params) if fetch_page else
                request("https://serpapi.com/search.json?" + urlencode(dict(params, api_key=key)), timeout=8))
        if data.get("error") or data.get("search_metadata", {}).get("status") != "Success":
            raise ValueError("The search provider did not return results.")
        rows = data.get("organic_results", [])
        result["pagesChecked"] = page
        for row in rows:
            position += 1
            candidate, link = rank_target(row)
            if candidate:
                result["domainsChecked"] += 1
            if page == 1 and len(result["firstResults"]) < 5:
                result["firstResults"].append(dict(url=link, title=row.get("title") or candidate or "Untitled result"))
            if candidate == host or candidate.endswith("." + host):
                brave_position = row.get("position")
                rank = brave_position if not google and type(brave_position) is int and brave_position > 0 else position
                result["match"] = dict(page=page, position=rank, url=link,
                                       title=row.get("title") or candidate)
                break
        next_page = data.get("serpapi_pagination", {}).get("next")
        if result["match"] or not next_page or page == 3:
            break
        next_start = int(parse_qs(urlsplit(next_page).query)[offset_param][0])
        if next_start <= start:
            raise ValueError("Invalid search pagination.")
        start = next_start
    result["resultsChecked"] = position
    return result


def enrich(report, lab=False):
    failed = sorted((c for c in report["checks"] if not c["passed"]), key=lambda c: c["priority"] != "High")
    report["actions"] = [dict(rule=c["id"], text=c["fix"]) for c in failed[:3]]
    report["modules"] = {}
    report["advisories"] = advisories(report.get("technologies", []))
    if lab:
        try:
            query = urlencode({"url": report["url"], "key": os.environ["PAGESPEED_KEY"], "strategy": "mobile", "category": ["performance", "accessibility", "best-practices", "seo"]}, doseq=True)
            response = request("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + query, timeout=90)
            result = response["lighthouseResult"]
            if result.get("runtimeError"):
                raise ValueError("Incomplete Lighthouse run")
            report["lab"] = {k: result["audits"][k]["displayValue"] for k in ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time") if result["audits"].get(k, {}).get("displayValue")}
            report["labScores"] = {k: round(v["score"] * 100) for k,v in result["categories"].items() if isinstance(v.get("score"), (int,float))}
            experience = response.get("loadingExperience",{})
            fields = experience.get("metrics",{})
            report["field"] = {key: fields[key]["category"] for key in ("LARGEST_CONTENTFUL_PAINT_MS","INTERACTION_TO_NEXT_PAINT","CUMULATIVE_LAYOUT_SHIFT_SCORE") if fields.get(key,{}).get("category")}
            report["fieldScope"] = experience.get("id","")
            report["labFindings"] = [{"name":entry.get("title",key),"evidence":entry.get("displayValue") or "Failed in the mobile lab run."} for key,entry in result["audits"].items() if entry.get("scoreDisplayMode")=="binary" and entry.get("score")==0]
            opportunities = []
            for key, entry in result["audits"].items():
                savings = entry.get("details", {}).get("overallSavingsMs", 0)
                if isinstance(savings, (int, float)) and savings > 0:
                    opportunities.append({
                        "id": key,
                        "name": entry.get("title", key)[:160],
                        "savingsMs": round(savings),
                        "display": entry.get("displayValue", "")[:120],
                    })
            report["lighthouse"] = {
                "requestedUrl": report["url"],
                "finalUrl": result.get("finalDisplayedUrl", ""),
                "analyzedAt": result.get("fetchTime", ""),
                "version": result.get("lighthouseVersion", ""),
                "strategy": "mobile",
                "opportunities": sorted(opportunities, key=lambda item: -item["savingsMs"])[:5],
            }
            report["modules"]["lab"] = "complete"
        except Exception:
            report["modules"]["lab"] = "unavailable"
    return report


def billing_enabled():
    return os.getenv("SITEFOLIO_ENABLE_BILLING") == "1" and all(
        os.getenv(key) for key in ("STRIPE_SECRET_KEY", "STRIPE_PRICE_ID", "STRIPE_WEBHOOK_SECRET", "PUBLIC_ORIGIN")
    )


def stripe(path, fields=None, idempotency=None):
    headers = {"Authorization":"Bearer " + os.environ["STRIPE_SECRET_KEY"]}
    if idempotency:
        headers["Idempotency-Key"] = idempotency
    return request("https://api.stripe.com/v1/" + path, urlencode(fields).encode() if fields is not None else None, headers)


def stripe_event(raw, signature):
    fields = [item.strip().split("=",1) for item in signature.split(",") if "=" in item]
    timestamp = next((v for k,v in fields if k == "t"), "")
    if not timestamp.isdigit() or abs(time.time()-int(timestamp)) > 300:
        raise ValueError("Expired webhook.")
    expected = hmac.new(os.environ["STRIPE_WEBHOOK_SECRET"].encode(), timestamp.encode()+b"."+raw, hashlib.sha256).hexdigest()
    if not any(hmac.compare_digest(expected,v) for k,v in fields if k=="v1"):
        raise ValueError("Invalid webhook.")
    return json.loads(raw)
