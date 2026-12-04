"""api/data.py: the saved list behind a password."""
import json
import os
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from urllib.parse import quote

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "api"))
import data  # noqa: E402

PASSWORD = "test-password-only ñ"


class FakeStore:
    """Stands in for the Redis calls: GET, and the one compare-and-set script."""
    def __init__(self):
        self.keys = {}

    def __call__(self, *cmd):
        if cmd[0] == "GET":
            return self.keys.get(cmd[1])
        assert cmd[0] == "EVAL" and cmd[1] == data.SAVE and cmd[2] == 2
        key, backup, rev, doc = cmd[3:]
        old = self.keys.get(key)
        if (json.loads(old)["rev"] if old else 0) != rev:
            return 0
        if old:
            self.keys[backup] = old
        self.keys[key] = doc
        return 1


class Api(unittest.TestCase):
    def setUp(self):
        os.environ["APP_PASSWORD"] = PASSWORD
        self.store = data.redis = FakeStore()
        data.WRONG_PASSWORD_DELAY = 0
        self.server = HTTPServer(("127.0.0.1", 0), data.handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method="GET", body=None, password=PASSWORD, kind="application/json"):
        headers = {"Content-Type": kind}
        if password is not None:
            headers["Authorization"] = "Bearer " + quote(password)
        raw = body if body is None or isinstance(body, bytes) else json.dumps(body).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.server.server_port}/api/data", raw,
                                     headers, method=method)
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            e.close()
            return e.code, None

    def test_save_and_read_back(self):
        self.assertEqual(self.call(), (200, {"rev": 0, "flats": [], "ads": {}, "names": {}, "places": []}))
        doc = {"rev": 0, "flats": [{"note": "قربان"}], "ads": {"1": {"rent": 18000}}, "names": {"المثال": "Qurban"},
               "places": [{"name": "Example", "p": [1, 2]}]}
        self.assertEqual(self.call("PUT", doc), (200, {"rev": 1}))
        self.assertEqual(self.call(), (200, {**doc, "rev": 1}))

    def test_stale_save_is_refused_and_previous_version_kept(self):
        self.call("PUT", {"rev": 0, "flats": [1], "ads": {}})
        self.assertEqual(self.call("PUT", {"rev": 0, "flats": [], "ads": {}})[0], 409)
        self.assertEqual(self.call()[1]["flats"], [1])
        self.call("PUT", {"rev": 1, "flats": [], "ads": {}})
        self.assertEqual(json.loads(self.store.keys[data.BACKUP])["flats"], [1])

    def test_wrong_or_missing_password(self):
        for password in (None, "", "wrong-password-123"):
            self.assertEqual(self.call(password=password)[0], 401)
            self.assertEqual(self.call("PUT", {"rev": 0, "flats": [], "ads": {}}, password=password)[0], 401)
        self.assertEqual(self.store.keys, {})

    def test_refuses_everything_without_a_long_password_set(self):
        for value in ("", "short"):
            os.environ["APP_PASSWORD"] = value
            self.assertEqual(self.call(password=value)[0], 503)
        del os.environ["APP_PASSWORD"]
        self.assertEqual(self.call()[0], 503)

    def test_bad_requests(self):
        for body in (b"not json", {"rev": 0, "flats": "x", "ads": {}}, {"rev": "0", "flats": [], "ads": {}}, {"rev": 0, "flats": [], "ads": {}, "names": []},
                     {"rev": 0, "flats": [], "ads": {}, "places": {}}, []):
            self.assertEqual(self.call("PUT", body)[0], 400, body)
        self.assertEqual(self.call("PUT", {"rev": 0, "flats": [], "ads": {}}, kind="text/plain")[0], 400)

    def test_store_failure_is_reported(self):
        def broken(*cmd):
            raise OSError("down")
        data.redis = broken
        self.assertEqual(self.call()[0], 502)


if __name__ == "__main__":
    unittest.main()
