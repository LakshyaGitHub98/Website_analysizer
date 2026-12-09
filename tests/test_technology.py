import unittest
from unittest.mock import patch

import technology
from analyzer import Page


class TechnologyTest(unittest.TestCase):
    def test_evidence_and_exact_version(self):
        parser = Page()
        parser.feed('<meta name="generator" content="WordPress 6.7.1">'
                    '<script src="/_next/static/chunk.js"></script>'
                    '<script src="https://cdn.example/jquery-3.7.1.min.js"></script>')
        detected = technology.detect(parser, {"Server": "nginx/1.27.3"})
        names = {item["name"]: item for item in detected}
        self.assertEqual(names["jQuery"]["version"], "3.7.1")
        self.assertEqual(names["jQuery"]["package"], "jquery")
        self.assertIsNone(names["Next.js"]["version"])
        self.assertEqual(names["WordPress"]["version"], "6.7.1")
        self.assertEqual(names["nginx"]["version"], "1.27.3")

    def test_osv_match_and_missing_version(self):
        detected = [
            {"name": "jQuery", "version": "1.12.4", "package": "jquery", "ecosystem": "npm"},
            {"name": "Next.js", "version": None, "package": None, "ecosystem": None},
        ]
        summary = {"results": [{"vulns": [{"id": "GHSA-test-1234"}]}]}
        detail = {"summary": "Example issue", "published": "2026-12-01T00:00:00Z",
                  "affected": [{"package": {"name": "jquery", "ecosystem": "npm"},
                                "ranges": [{"events": [{"introduced": "0"}, {"fixed": "3.0.0"}]}]}]}
        with patch.object(technology, "osv_request", side_effect=[summary, detail]) as request:
            result = technology.advisories(detected)
        self.assertEqual(request.call_args_list[0].args[0], "/v1/querybatch")
        self.assertEqual(result["items"][0]["fixedVersions"], ["3.0.0"])
        self.assertEqual(result["coverage"][1]["status"], "version unknown")

    def test_osv_failure_is_visible(self):
        detected = [{"name": "jQuery", "version": "1.12.4", "package": "jquery", "ecosystem": "npm"}]
        with patch.object(technology, "osv_request", side_effect=OSError):
            result = technology.advisories(detected)
        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["coverage"][0]["status"], "lookup unavailable")
