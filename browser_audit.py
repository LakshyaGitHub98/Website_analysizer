"""Bounded file bridge to a network-disabled Playwright companion worker."""
import json
import os
from pathlib import Path
import secrets
import time


def run(url, html):
    folder = os.getenv("BROWSER_JOBS_DIR")
    if not folder:
        return {"status": "unavailable", "reason": "Browser worker is not configured."}
    jobs = Path(folder)
    key = secrets.token_hex(16)
    request = jobs / (key + ".request.json")
    ready = jobs / (key + ".ready")
    result = jobs / (key + ".result.json")
    try:
        if len(html.encode("utf-8")) > 2 * 1024 * 1024:
            return {"status": "unavailable", "reason": "HTML snapshot exceeds the browser limit."}
        jobs.mkdir(parents=True, exist_ok=True)
        request.write_text(json.dumps({"url": url, "html": html}), encoding="utf-8")
        request.replace(ready)
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            if result.exists():
                data = json.loads(result.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("status") in ("complete", "partial", "unavailable"):
                    return data
                break
            time.sleep(.2)
        return {"status": "unavailable", "reason": "Browser worker timed out or returned an invalid result."}
    except (OSError, ValueError, json.JSONDecodeError):
        return {"status": "unavailable", "reason": "Browser worker could not finish this run."}
    finally:
        for path in (request, ready, result):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass
