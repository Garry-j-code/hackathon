"""Offline tests of the dashboard's web-app serving and the single-email endpoint (fake MongoDB, no ERPNext)."""

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from ar import dashboard


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs

    def find_one(self, query, projection=None):
        return next((d for d in self.docs if all(d.get(k) == v for k, v in query.items())), None)

    def find(self, query=None, projection=None):
        out = [dict(d) for d in self.docs]
        if projection and projection.get("body") == 0:
            for d in out:
                d.pop("body", None)
        return FakeCursor(out)


class FakeCursor(list):
    def sort(self, field, direction=1):
        return FakeCursor(sorted(self, key=lambda d: d[field]))


class FakeDb:
    def __init__(self):
        self.emails = FakeCollection([{"key": "MAIL-0001", "from": "a@x.com", "subject": "Hi", "body": "Secret body", "label": "noise"}])
        self.events = FakeCollection([{"ts": "2026-01-01T10:00:00+00:00", "kind": "mail_received", "key": "MAIL-0001", "sender": "a@x.com", "agent": "system"}])


class EmailStateTest(unittest.TestCase):
    def test_returns_text_and_timeline(self):
        with mock.patch.object(dashboard.store, "db", return_value=FakeDb()):
            found = dashboard.email_state("MAIL-0001")
            self.assertEqual(found["body"], "Secret body")
            self.assertEqual(found["steps"][0]["kind"], "mail_received")

    def test_unknown_or_malformed_key_is_none(self):
        with mock.patch.object(dashboard.store, "db", return_value=FakeDb()):
            self.assertIsNone(dashboard.email_state("MAIL-9999"))
            self.assertIsNone(dashboard.email_state("../etc/passwd"))

    def test_no_database_is_none(self):
        with mock.patch.object(dashboard.store, "db", return_value=None):
            self.assertIsNone(dashboard.email_state("MAIL-0001"))


class StaticServingTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "dist" / "assets").mkdir(parents=True)
        (root / "dist" / "index.html").write_text("<html>app</html>")
        (root / "dist" / "assets" / "a.js").write_text("console.log(1)")
        (root / "secret.txt").write_text("outside the build folder")
        patcher = mock.patch.object(dashboard, "WEB_DIST", root / "dist")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, r.headers.get("Content-Type"), r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get("Content-Type"), e.read().decode()

    def test_app_routes_get_index_so_reload_works(self):
        for path in ("/", "/app", "/app/emails/MAIL-0005", "/app/queue?x=1"):
            status, ctype, body = self.get(path)
            self.assertEqual((status, body), (200, "<html>app</html>"), path)
            self.assertTrue(ctype.startswith("text/html"))

    def test_assets_are_served_with_their_type(self):
        status, ctype, body = self.get("/assets/a.js")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/javascript"))

    def test_missing_asset_is_404_not_the_app(self):
        self.assertEqual(self.get("/assets/missing.js")[0], 404)

    def test_cannot_read_outside_the_build_folder(self):
        for path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
            status, _, body = self.get(path)
            self.assertNotIn("outside the build folder", body, path)

    def test_unknown_api_path_is_404(self):
        self.assertEqual(self.get("/api/nope")[0], 404)
        self.assertEqual(self.get("/api/email/MAIL-0001")[0], 404)  # no database in this test


if __name__ == "__main__":
    unittest.main()
