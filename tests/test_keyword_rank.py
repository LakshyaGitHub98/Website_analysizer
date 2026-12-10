import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import providers


def search_page(links, next_page=None):
    return {
        "search_metadata": {"status": "Success"},
        "organic_results": [{"link": link} for link in links],
        "serpapi_pagination": {"next": next_page},
    }


class KeywordRankTests(unittest.TestCase):
    def test_first_matching_domain_on_second_page(self):
        pages = [
            search_page(["https://notexample.com", "https://example.com.other.org"],
                        "https://serpapi.com/search.json?start=10"),
            search_page(["https://blog.example.com/article", "https://example.com"]),
        ]
        with patch.object(providers, "request", side_effect=pages) as request:
            result = providers.google_rank(providers.rank_host("WWW.Example.com/path"),
                                           "leather bags", "in", "mobile", "test-key")
        self.assertEqual(result["match"]["position"], 3)
        self.assertEqual(result["match"]["page"], 2)
        self.assertEqual(result["match"]["url"], "https://blog.example.com/article")
        second_query = parse_qs(urlsplit(request.call_args.args[0]).query)
        self.assertEqual(second_query["start"], ["10"])
        self.assertEqual(second_query["q"], ["leather bags"])
        self.assertNotIn("example.com", request.call_args.args[0])

    def test_reports_no_match_with_actual_coverage(self):
        with patch.object(providers, "request", return_value=search_page(["https://other.org"])):
            result = providers.google_rank("example.com", "query", "in", "desktop", "test-key")
        self.assertIsNone(result["match"])
        self.assertEqual((result["pagesChecked"], result["resultsChecked"]), (1, 1))

    def test_provider_failure_is_not_reported_as_no_match(self):
        with patch.object(providers, "request", return_value={"error": "provider quota"}):
            with self.assertRaises(ValueError):
                providers.google_rank("example.com", "query", "in", "desktop", "test-key")
