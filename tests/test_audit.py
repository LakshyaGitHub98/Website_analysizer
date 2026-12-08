import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import analyzer
import server


class AnalyzerTest(unittest.TestCase):
    def test_public_destinations(self):
        for addr in ["127.0.0.1", "169.254.169.254", "::1", "224.0.0.1", "64:ff9b::7f00:1"]:
            with self.subTest(addr=addr), patch("socket.getaddrinfo", return_value=[(None, socket.SOCK_STREAM, None, None, (addr, 80))]):
                with self.assertRaises(ValueError):
                    analyzer.public_address("test", 80)

    def test_target(self):
        self.assertEqual(analyzer.target("example.com/a b#view"), "https://example.com/a%20b")
        for url in ["file:///a", "http://user@example.com", "https://example.com:5000"]:
            with self.assertRaises(ValueError):
                analyzer.target(url)

    def test_optional_images(self):
        result = analyzer.analyze("https://example.com", {}, "<title>A</title><svg><title>Icon</title></svg>", 1, 20)
        self.assertNotIn("alt", [c["id"] for c in result["checks"]])
        self.assertEqual(result["title"], "A")

    def test_guest_lifecycle(self):
        fixture = ("https://example.com/", {}, '<html lang="en"><title>Example</title><img src="x">', 50, 84)
        with tempfile.TemporaryDirectory() as folder, patch.object(server, "DB", str(Path(folder)/"audit.db")), patch.object(server, "fetch", return_value=fixture):
            server.init()
            with server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler) as http:
                thread = threading.Thread(target=http.serve_forever, daemon=True)
                thread.start()
                try:
                    base = "http://127.0.0.1:" + str(http.server_port)
                    with urlopen(base) as response:
                        self.assertIn(b"Run audit", response.read())
                    req = Request(base + "/api/audits", data=json.dumps({"url":"example.com"}).encode(), headers={"Content-Type":"application/json"})
                    with urlopen(req) as response:
                        self.assertEqual(response.status, 202)
                        run = json.load(response)
                    url = base + "/api/audits/" + run["id"]
                    with self.assertRaises(HTTPError) as exc:
                        urlopen(url)
                    self.assertEqual(exc.exception.code, 404)
                    for _ in range(50):
                        with urlopen(Request(url, headers={"Authorization":"Bearer " + run["token"]})) as response:
                            data = json.load(response)
                        if data["state"] == "complete":
                            break
                        time.sleep(.05)
                    self.assertEqual(data["state"], "complete")
                    self.assertFalse(next(c for c in data["result"]["checks"] if c["id"] == "alt")["passed"])
                finally:
                    http.shutdown()
                    thread.join()
