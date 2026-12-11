"""Optional real-browser acceptance test. Run from the repository root."""
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from playwright.sync_api import expect, sync_playwright
from cryptography.fernet import Fernet
from waitress import create_server
import production
import providers
import server
import technology
import workspace


def main():
    with tempfile.TemporaryDirectory() as folder, patch.object(server,"DB",str(Path(folder)/"test.db")):
        server.init()
        app=create_server(production.application,host="127.0.0.1",port=0)
        thread=threading.Thread(target=app.run,daemon=True)
        thread.start()
        base="http://127.0.0.1:"+str(app.effective_port)
        def page_fixture(url,**kwargs):
            html='<html lang="en"><head><title>Studio test</title><script src="/jquery-1.12.4.min.js"></script></head></html>'
            return url,{},"" if kwargs.get("plain") else html,40,len(html)
        def advisory(path,payload=None):
            if path=="/v1/querybatch":
                return {"results":[{"vulns":[{"id":"GHSA-test-1234"}]}]}
            return {"summary":"Example vulnerability for browser journey","published":"2026-12-01T00:00:00Z","affected":[]}
        def search_results(url, **kwargs):
            if "engine=brave" in url:
                assert "q=kanpur+78" in url and "location=Kanpur%2CUttar+Pradesh%2CIndia" in url
                return {"search_metadata": {"status": "Success"}, "organic_results": [
                    {"link": "https://thekanpur78.in/", "position": 1},
                ]}
            assert "q=studio+test" in url and "gl=in" in url and "device=mobile" in url
            return {"search_metadata": {"status": "Success"}, "organic_results": [
                {"link": "https://competitor.example.org"},
                {"link": "https://www.example.com/studio"},
            ]}
        try:
            with patch.object(workspace,"fetch",side_effect=page_fixture),patch.object(server,"fetch",side_effect=page_fixture),patch.object(technology,"osv_request",side_effect=advisory),sync_playwright() as pw:
                browser=pw.chromium.launch(channel=os.getenv("BROWSER_CHANNEL","chrome"),headless=True)
                page=browser.new_page(viewport={"width":1280,"height":850})
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(base)
                page.get_by_text("What gets checked",exact=True).click()
                expect(page.get_by_text("Measure response time",exact=False)).to_be_visible()
                page.get_by_role("button",name="Explore sample report").click()
                page.locator(".fix-list button").first.click()
                expect(page.locator(".fix-evidence").first).to_contain_text("https://example.com/studio")
                page.get_by_label("Website address").fill("example.com")
                with patch.dict(os.environ, {"SERPAPI_KEY": "browser-test"}), patch.object(providers,"request",side_effect=search_results):
                    page.get_by_label("Keyword or phrase").fill("studio test")
                    page.get_by_label("Device",exact=True).select_option("mobile")
                    page.get_by_role("button",name="Check ranking").click()
                    expect(page.get_by_text("Organic position #2 · Google page 1")).to_be_visible()
                    expect(page.get_by_role("link",name="https://www.example.com/studio")).to_be_visible()
                    page.get_by_label("Website address").fill("thekanpur78.in")
                    page.get_by_label("Keyword or phrase").fill("kanpur 78")
                    page.get_by_label("Search engine").select_option("brave")
                    page.get_by_label("City or region (optional)").fill("Kanpur, Uttar Pradesh, India")
                    expect(page.get_by_label("Device",exact=True)).to_have_count(0)
                    page.get_by_role("button",name="Check ranking").click()
                    expect(page.get_by_text("Organic position #1 · Brave Search page 1")).to_be_visible()
                    expect(page.get_by_role("link",name="https://thekanpur78.in/")).to_be_visible()
                    page.get_by_label("Website address").fill("example.com")
                    page.get_by_role("button",name="Check ranking").click()
                    expect(page.get_by_text("Outside the results checked")).to_be_visible()
                    expect(page.get_by_role("link",name="Compare in Brave Search")).to_be_visible()
                    page.get_by_role("button",name="See top results checked").click()
                    expect(page.get_by_role("link",name="thekanpur78.in",exact=True)).to_be_visible()
                page.get_by_label("Website address").fill("example.com")
                page.get_by_role("button",name="Run audit").click()
                expect(page.get_by_role("heading",name="Studio test")).to_be_visible()
                expect(page.get_by_role("heading").filter(has_text="to review")).to_be_visible()
                expect(page.get_by_role("heading",name="Technology and advisory check")).to_be_visible()
                expect(page.get_by_role("link",name="Review GHSA-test-1234")).to_be_visible()
                page.get_by_role("navigation",name="Report sections").get_by_role("link",name="Technology").click()
                expect(page).to_have_url(base + "/#report-technology")
                page.get_by_role("link",name="SEO",exact=False).click()
                expect(page.get_by_label("Category")).to_have_value("SEO")
                expect(page).to_have_url(base + "/#report-checks")
                page.get_by_label("Show").select_option("Needs attention")
                page.get_by_label("Search checks").fill("Page title")
                expect(page.get_by_text("No checks match this view.")).to_be_visible()
                page.get_by_role("button",name="Show all checks").click()
                expect(page.get_by_label("Search checks")).to_have_value("")
                expect(page.get_by_label("Category")).to_have_value("All categories")
                page.get_by_label("Show").select_option("Passed")
                expect(page.get_by_text("Page title",exact=False).first).to_be_visible()
                page.get_by_text("Export report", exact=True).click()
                with page.expect_download() as download:
                    page.get_by_role("button",name="Download fix plan").click()
                assert download.value.suggested_filename == "sitefolio-fix-plan.md"
                with page.expect_download():
                    page.get_by_role("button",name="JSON").click()
                page.get_by_role("link",name="Workspace").click()
                page.get_by_role("button",name="Create an account").click()
                page.get_by_label("Username",exact=True).fill("designer")
                page.get_by_label("Password").fill("test-only-password")
                page.get_by_role("button",name="Create account",exact=True).click()
                page.get_by_label("Add a site to monitor").fill("https://example.com")
                page.get_by_role("button",name="Add & scan").click()
                expect(page.get_by_role("heading").filter(has_text="to review")).to_be_visible()
                page.get_by_role("link",name="Workspace").click()
                page.get_by_text("Project details",exact=True).click()
                page.get_by_text("Monitoring settings",exact=True).click()
                page.get_by_label("Frequency").select_option("7")
                page.get_by_label("Additional paths").fill("/work")
                page.get_by_role("button",name="Save settings").click()
                expect(page.get_by_text("Next scheduled run",exact=False)).to_be_visible()
                page.set_viewport_size({"width":360,"height":800})
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_role("button",name="SEO keyword rankings").click()
                page.get_by_label("Import Search Console queries").set_input_files({
                    "name": "Queries.csv",
                    "mimeType": "text/csv",
                    "buffer": b'\xef\xbb\xbfTop queries,Clicks,Impressions,CTR,Position\r\n"design, studio",8,120,6.67%,3.5\r\nweb audit,2,30,6.67%,11\r\n',
                })
                expect(page.get_by_role("rowheader",name="design, studio")).to_be_visible()
                page.get_by_label("Keywords to find").fill("WEB AUDIT")
                expect(page.get_by_role("rowheader",name="design, studio")).to_have_count(0)
                expect(page.get_by_role("row",name="web audit 11 2 30")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                page.get_by_role("button",name="Run project audit").click()
                expect(page.get_by_role("heading",name="Project coverage",exact=True)).to_be_visible()
                page.get_by_text("https://example.com/work",exact=True).click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                token = "local-admin-browser-token-" + "t" * 20
                secret = "local-browser-key-" + "k" * 25
                with patch.dict(os.environ, {"RANK_ADMIN_TOKEN": token, "RANK_KEY_ENCRYPTION": Fernet.generate_key().decode(), "SERPAPI_KEY": ""}):
                    page.goto(base + "/admin/")
                    page.get_by_label("Admin token").fill(token)
                    page.get_by_role("button",name="Unlock panel").click()
                    expect(page.get_by_role("button",name="Lock panel")).to_be_visible()
                    page.locator("#rank-key-1").fill(secret)
                    page.get_by_role("button",name="Save key",exact=True).first.click()
                    expect(page.get_by_text("Ranking settings updated.")).to_be_visible()
                    expect(page.get_by_text("0 requests · 0 failed · Ready")).to_be_visible()
                    expect(page.locator("#rank-key-1")).to_have_value("")
                    page.get_by_role("button",name="Lock panel").click()
                    expect(page.get_by_label("Admin token")).to_have_value("")
                assert not errors, errors
                browser.close()
                print("PASS: desktop guest audit, filter, export, account, one-step project scan, schedule and mobile multi-page report.")
        finally:
            app.close()
            thread.join(timeout=2)


if __name__=="__main__":
    main()
