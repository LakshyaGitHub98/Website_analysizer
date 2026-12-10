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
            result = providers.search_rank(providers.rank_host("WWW.Example.com/path"),
                                           "leather bags", "in", "mobile", "test-key")
        self.assertEqual(result["match"]["position"], 3)
        self.assertEqual(result["match"]["page"], 2)
        self.assertEqual(result["match"]["url"], "https://blog.example.com/article")
        second_query = parse_qs(urlsplit(request.call_args.args[0]).query)
        self.assertEqual(second_query["start"], ["10"])
        self.assertEqual(second_query["q"], ["leather bags"])
        self.assertEqual(second_query["gl"], ["in"])
        self.assertEqual(second_query["location"], ["India"])
        self.assertNotIn("example.com", request.call_args.args[0])

    def test_reports_no_match_with_actual_coverage(self):
        with patch.object(providers, "request", return_value=search_page(["https://other.org"])):
            result = providers.search_rank("example.com", "query", "in", "desktop", "test-key")
        self.assertIsNone(result["match"])
        self.assertEqual((result["pagesChecked"], result["resultsChecked"]), (1, 1))
        self.assertEqual(result["firstResults"], [{"url": "https://other.org", "title": "other.org"}])

    def test_provider_failure_is_not_reported_as_no_match(self):
        with patch.object(providers, "request", return_value={"error": "provider quota"}):
            with self.assertRaises(ValueError):
                providers.search_rank("example.com", "query", "in", "desktop", "test-key")

    def test_brave_city_and_absolute_position(self):
        first = search_page(["https://other.org"], "https://serpapi.com/search.json?offset=1")
        second = search_page(["https://thekanpur78.in/"])
        second["organic_results"][0]["position"] = 21
        city = "Kanpur, Uttar Pradesh, India"
        with patch.object(providers, "request", side_effect=[first, second]) as request:
            result = providers.search_rank("thekanpur78.in", "kanpur 78", "in", None, "test-key",
                                           engine="brave", location=city)
        self.assertEqual(result["match"]["position"], 21)
        self.assertEqual(result["match"]["page"], 2)
        self.assertEqual(result["location"], city)
        params = parse_qs(urlsplit(request.call_args.args[0]).query)
        self.assertEqual(params["engine"], ["brave"])
        self.assertEqual(params["country"], ["in"])
        self.assertEqual(params["location"], ["Kanpur,Uttar Pradesh,India"])
        self.assertEqual(params["offset"], ["1"])
        self.assertNotIn("device", params)

    def test_brave_displayed_domain_without_destination_link(self):
        page = search_page([])
        page["organic_results"] = [{"displayed_link": "thekanpur78.in › food", "position": 1}]
        with patch.object(providers, "request", return_value=page):
            result = providers.search_rank("thekanpur78.in", "kanpur 78", "in", None, "test-key", engine="brave")
        self.assertEqual(result["domainsChecked"], 1)
        self.assertEqual(result["match"]["position"], 1)
        self.assertIsNone(result["match"]["url"])
