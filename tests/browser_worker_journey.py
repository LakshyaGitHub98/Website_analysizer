"""Acceptance check for the Playwright snapshot worker. Run after browser install."""
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import sync_playwright
import browser_audit
import browser_worker


def main():
    html = """<!doctype html><html><head><title>Snapshot</title></head><body>
    <h1>Snapshot</h1><input id=search><img src='/missing.png'>
    <script>document.body.insertAdjacentHTML('beforeend', '<button>Ready</button>');
    fetch('http://127.0.0.1/private').catch(() => {});</script></body></html>"""
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=os.getenv("BROWSER_CHANNEL", "chrome"), headless=True)
        try:
            result = browser_worker.audit("https://example.com/", html, browser)
            assert result["status"] == "partial", result
            assert result["blockedRequests"] >= 1, result
            assert result["signals"]["unlabelled"] == 1, result
            assert result["signals"]["missingAlt"] == 1, result
            assert result["signals"]["h1"] == 1, result
            assert any(not check["passed"] for check in result["checks"]), result
        finally:
            browser.close()
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {"BROWSER_JOBS_DIR": folder}):
        def responder():
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                paths = list(Path(folder).glob("*.ready"))
                if paths:
                    source = paths[0]
                    source.with_name(source.name.replace(".ready", ".result.json")).write_text('{"status":"complete","checks":[]}', encoding="utf-8")
                    return
                time.sleep(.02)
        worker = threading.Thread(target=responder)
        worker.start()
        result = browser_audit.run("https://example.com/", html)
        worker.join(timeout=5)
        assert result["status"] == "complete", result
    print("PASS: Playwright snapshot findings, blocked network requests and file bridge.")


if __name__ == "__main__":
    main()
