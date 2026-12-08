import hashlib
import hmac
import json
import os
import tempfile
import threading
import time
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener
from wsgiref.simple_server import make_server

import production
import providers
import server
import workspace


class WorkspaceTest(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        db=patch.object(server,"DB",str(Path(folder.name)/"test.db"))
        db.start()
        self.addCleanup(db.stop)
        server.init()
        self.http=make_server("127.0.0.1",0,production.application)
        self.base="http://127.0.0.1:"+str(self.http.server_port)
        thread=threading.Thread(target=self.http.serve_forever,daemon=True)
        thread.start()
        self.addCleanup(self.http.server_close)
        self.addCleanup(self.http.shutdown)
        self.owner=build_opener(HTTPCookieProcessor(CookieJar()))
        self.viewer=build_opener(HTTPCookieProcessor(CookieJar()))

    def api(self,path,body=None,client=None):
        req=Request(self.base+path,json.dumps(body).encode() if body is not None else None,{"Content-Type":"application/json"})
        with (client or self.owner).open(req,timeout=5) as res:
            return json.load(res)

    def call(self,action,body=None,client=None):
        return self.api("/api/workspace/"+action,body,client)

    def test_project_journey(self):
        self.call("register",{"name":"owner","password":"long-test-password"})
        self.call("register",{"name":"viewer","password":"other-test-password"},self.viewer)
        self.call("projects",{"url":"https://example.com/"})
        p=self.call("me")["projects"][0]
        source='<html><head><meta name="sitefolio-verification" content="'+p["proof"]+'"><title>Home</title></head></html>'
        def fixture(url,**kwargs):
            body="User-agent: *\nDisallow: /private" if kwargs.get("plain") else source
            return url,{},body,70,len(body)
        args={"project":p["id"]}
        with patch.object(workspace,"fetch",side_effect=fixture):
            self.call("verify",args)
            self.call("settings",dict(args,paths=["/public","/private"],days=1,watch=True))
            with server.database() as db:
                db.execute("UPDATE projects SET due=0")
            server.tick()
            server.tick()
            runs=self.call("me")["projects"][0]["runs"]
            self.assertEqual(len(runs),1)
            url="/api/audits/"+runs[0]["id"]
            for _ in range(100):
                data=self.api(url)
                if data["state"]=="complete":
                    break
                time.sleep(.02)
            self.assertTrue(data["result"]["partial"])
            self.assertEqual(len(data["result"]["pages"]),3)
            self.assertEqual(len(self.call("me")["projects"][0]["alerts"]),1)
            with self.assertRaises(HTTPError):
                self.api(url,client=self.viewer)
            self.call("share",dict(args,name="viewer"))
            self.assertEqual(self.api(url,client=self.viewer)["state"],"complete")
            with self.assertRaises(HTTPError):
                self.call("run",args,self.viewer)
            self.call("unshare",dict(args,name="viewer"))
            with self.assertRaises(HTTPError):
                self.api(url,client=self.viewer)
        self.call("logout",{})
        self.assertIsNone(self.call("me")["name"])
        self.call("login",{"name":"owner","password":"long-test-password"})
        self.assertEqual(self.call("me")["name"],"owner")

    def test_billing_replay_and_cancellation(self):
        self.call("register",{"name":"payer","password":"long-test-password"})
        with server.database() as db:
            db.execute("UPDATE users SET customer='cus_test'")
        env={"STRIPE_SECRET_KEY":"fixture","STRIPE_PRICE_ID":"price_fixture","STRIPE_WEBHOOK_SECRET":"wh_fixture","PUBLIC_ORIGIN":"https://site.example"}
        with patch.dict(os.environ,env), patch.object(providers,"stripe") as stripe:
            for sequence,status in enumerate(["active","canceled"]):
                stripe.return_value={"data":[{"status":status}]}
                event={"id":str(sequence),"type":"customer.subscription.updated","data":{"object":{"customer":"cus_test"}}}
                raw=json.dumps(event).encode()
                ts=str(int(time.time()))
                sig=hmac.new(b"wh_fixture",ts.encode()+b"."+raw,hashlib.sha256).hexdigest()
                with server.database() as db:
                    with self.assertRaises(ValueError):
                        workspace.webhook(db,raw,"t="+ts+",v1=incorrect")
                    workspace.webhook(db,raw,"t="+ts+",v1="+sig)
                with server.database() as db:
                    workspace.webhook(db,raw,"t="+ts+",v1="+sig)
                self.assertEqual(self.call("me")["pro"],status=="active")
            self.assertEqual(stripe.call_count,2)

    def test_optional_provider_outputs(self):
        report={"url":"https://example.com/","checks":[{"id":"title","passed":False,"priority":"High","fix":"Set a title."}]}
        lab={"lighthouseResult":{"categories":{"performance":{"score":.87}},"audits":{"largest-contentful-paint":{"displayValue":"2.3 s"}}}}
        ai={"output":[{"content":[{"type":"output_text","text":'["title"]'}]}]}
        with patch.dict(os.environ,{"PAGESPEED_KEY":"sample","OPENAI_MODEL":"sample","OPENAI_API_KEY":"sample"}),patch.object(providers,"request",side_effect=[lab,ai]) as request:
            providers.enrich(report,True,True)
            self.assertEqual(report["labScores"]["performance"],87)
            self.assertEqual(report["modules"]["ai"],"complete")
            self.assertNotIn(b"example.com",request.call_args.args[1])
        with patch.object(providers,"request",side_effect=OSError):
            providers.enrich(report,True,True)
            self.assertEqual(report["modules"],{"lab":"unavailable","ai":"template fallback"})

    def test_checkout_reuse_and_portal(self):
        self.call("register",{"name":"customer","password":"long-test-password"})
        env={"STRIPE_SECRET_KEY":"fixture","STRIPE_PRICE_ID":"price_fixture","STRIPE_WEBHOOK_SECRET":"wh_fixture","PUBLIC_ORIGIN":"https://site.example"}
        responses=[{"id":"cus_1"},{"url":"https://checkout.stripe.com/example","expires_at":int(time.time())+3600},{"url":"https://billing.stripe.com/example"}]
        with patch.dict(os.environ,env),patch.object(providers,"stripe",side_effect=responses) as stripe:
            first=self.call("checkout",{})
            self.assertEqual(first,self.call("checkout",{}))
            self.assertEqual(self.call("portal",{})["url"],responses[-1]["url"])
            self.assertEqual(stripe.call_count,3)
