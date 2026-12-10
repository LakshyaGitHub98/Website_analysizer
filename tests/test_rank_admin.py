import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import ExitStack, closing
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet

import rank_admin
import production
import server


class RankAdminTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "rank.db"
        self.token = "operator-token-" + "x" * 24
        stack.enter_context(patch.dict(os.environ, {
            "RANK_ADMIN_TOKEN": self.token, "RANK_KEY_ENCRYPTION": Fernet.generate_key().decode(),
            "SERPAPI_KEY": "environment-key-" + "a" * 30,
        }))
        with closing(self.database()) as db, db:
            rank_admin.schema(db)

    def database(self):
        return sqlite3.connect(self.path)

    def test_admin_authentication_and_encrypted_storage(self):
        self.assertFalse(rank_admin.authorized("Bearer wrong"))
        self.assertTrue(rank_admin.authorized("Bearer " + self.token))
        key = "private-key-" + "s" * 35
        with closing(self.database()) as db, db:
            rank_admin.edit(db, "save", 2, key)
        with closing(self.database()) as db:
            item = rank_admin.configured_keys(db)[2]
            self.assertNotIn(key.encode(), item[1])
            self.assertNotIn(key, json.dumps(rank_admin.snapshot(db)))
            self.assertEqual(rank_admin.reveal(item), key)

    def test_quota_failover_cooldown_and_reset(self):
        backup = "backup-key-" + "b" * 30
        with closing(self.database()) as db, db:
            rank_admin.edit(db, "save", 2, backup)
        success = {"search_metadata": {"status": "Success"}, "organic_results": []}
        limited = HTTPError("https://serpapi.com/search.json", 429, "Limited", {}, None)
        with patch.object(rank_admin.providers, "request", side_effect=[limited, success, success]) as request:
            self.assertEqual(rank_admin.search_page(self.database, {"engine": "google", "start": 10}), success)
            self.assertEqual(rank_admin.search_page(self.database, {"engine": "google", "start": 20}), success)
        queries = [parse_qs(urlsplit(call.args[0]).query) for call in request.call_args_list]
        self.assertEqual([q["api_key"][0] for q in queries], [os.environ["SERPAPI_KEY"], backup, backup])
        self.assertEqual([q["start"][0] for q in queries], ["10", "10", "20"])
        with closing(self.database()) as db, db:
            primary, secondary = rank_admin.snapshot(db)["slots"]
            self.assertEqual((primary["attempts"], primary["failures"], primary["status"]), (1, 1, "HTTP 429"))
            self.assertGreater(primary["cooldownUntil"], 0)
            self.assertEqual((secondary["attempts"], secondary["failures"]), (2, 0))
            rank_admin.edit(db, "reset", 1)
            primary = rank_admin.snapshot(db)["slots"][0]
            self.assertEqual(primary["attempts"], 0)
            self.assertGreater(primary["cooldownUntil"], 0)

    def test_quota_response_does_not_include_provider_secrets(self):
        with closing(self.database()) as db:
            item = rank_admin.configured_keys(db)[1]
        with patch.object(rank_admin.providers, "request", return_value={
            "api_key": item[1], "account_email": "owner@example.com", "total_searches_left": 90,
        }):
            self.assertEqual(rank_admin.quota(item), {"total_searches_left": 90})

    def test_http_routes_hide_provider_failures_and_protect_mutations(self):
        def submit(path, payload, token=""):
            body = json.dumps(payload).encode()
            environ = {"REQUEST_METHOD": "POST", "PATH_INFO": path, "REMOTE_ADDR": "127.0.0.1",
                       "CONTENT_TYPE": "application/json", "CONTENT_LENGTH": str(len(body)),
                       "HTTP_AUTHORIZATION": token, "wsgi.input": BytesIO(body)}
            statuses = []
            response = production.application(environ, lambda status, _: statuses.append(status))
            return statuses[0], json.loads(response[0])

        with patch.object(server, "DB", str(self.path)), patch.object(rank_admin.providers, "request", side_effect=OSError("private provider detail")):
            key_payload = {"action": "save", "slot": 2, "key": "backup-key-" + "x" * 30}
            self.assertTrue(submit("/api/admin/ranking", key_payload)[0].startswith("401"))
            self.assertTrue(submit("/api/admin/ranking", key_payload, "Bearer " + self.token)[0].startswith("200"))
            status, public = submit("/api/keyword-rank", {"url": "example.com", "keyword": "example",
                                                          "country": "in", "device": "desktop"})
            self.assertTrue(status.startswith("503"))
            self.assertEqual(public, {"error": rank_admin.PUBLIC_ERROR})
