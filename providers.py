"""Optional provider adapters. All provider destinations are fixed."""
import hashlib
import hmac
import json
import os
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def request(url, data=None, headers=None, timeout=25):
    with urlopen(Request(url, data=data, headers=headers or {}), timeout=timeout) as response:
        return json.load(response)


def enrich(report, lab=False, ai=False):
    failed = sorted((c for c in report["checks"] if not c["passed"]), key=lambda c: c["priority"] != "High")
    report["actions"] = [dict(rule=c["id"], text=c["fix"]) for c in failed[:3]]
    report["modules"] = {}
    if lab:
        try:
            query = urlencode({"url": report["url"], "key": os.environ["PAGESPEED_KEY"], "strategy": "mobile", "category": ["performance", "accessibility"]}, doseq=True)
            result = request("https://www.googleapis.com/pagespeedonline/v5/runPagespeed?" + query, timeout=90)["lighthouseResult"]
            if result.get("runtimeError"):
                raise ValueError("Incomplete Lighthouse run")
            report["lab"] = {k: result["audits"][k]["displayValue"] for k in ("largest-contentful-paint", "cumulative-layout-shift", "total-blocking-time") if result["audits"].get(k, {}).get("displayValue")}
            report["labScores"] = {k: round(v["score"] * 100) for k,v in result["categories"].items() if isinstance(v.get("score"), (int,float))}
            report["modules"]["lab"] = "complete"
        except Exception:
            report["modules"]["lab"] = "unavailable"
    if ai and failed:
        try:
            # Only send curated rules and remedies. No page content or identifiers.
            payload = {"model": os.environ["OPENAI_MODEL"], "store": False, "max_output_tokens": 400,
                       "instructions": "Prioritize up to three of these website repairs. Output a JSON array of their rule IDs only.",
                       "input": json.dumps([{"id": c["id"], "priority": c["priority"], "fix": c["fix"]} for c in failed])}
            result = request("https://api.openai.com/v1/responses", json.dumps(payload).encode(), {"Content-Type":"application/json", "Authorization":"Bearer " + os.environ["OPENAI_API_KEY"]})
            output = "".join(p.get("text", "") for msg in result["output"] for p in msg.get("content", []) if p.get("type") == "output_text")
            ids = json.loads(output)
            rules = {c["id"]:c["fix"] for c in failed}
            if not isinstance(ids, list) or not 1 <= len(ids) <= 3 or len(set(ids)) != len(ids) or any(i not in rules for i in ids):
                raise ValueError("Unexpected recommendation")
            report["actions"] = [dict(rule=i,text=rules[i]) for i in ids]
            report["modules"]["ai"] = "complete"
        except Exception:
            report["modules"]["ai"] = "template fallback"
    return report


def billing_enabled():
    return all(os.getenv(k) for k in ("STRIPE_SECRET_KEY","STRIPE_PRICE_ID","STRIPE_WEBHOOK_SECRET","PUBLIC_ORIGIN"))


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
