"""GET and PUT /api/data: the saved list and ads, behind APP_PASSWORD, stored in Redis (Upstash REST).

Environment: APP_PASSWORD (12+ characters) and the store's REST URL and token.
"""
import hmac
import json
import os
import time
import urllib.request
from http.server import BaseHTTPRequestHandler
from urllib.parse import unquote

KEY, BACKUP = "data", "data:previous"
WRONG_PASSWORD_DELAY = 1.0  # ponytail: slows guessing, not a rate limit; the long password is the protection
MAX_BODY = 4_000_000

# one step inside Redis, so two devices saving at once cannot both win
SAVE = """
local old = redis.call('GET', KEYS[1])
local rev = old and cjson.decode(old).rev or 0
if rev ~= tonumber(ARGV[1]) then return 0 end
if old then redis.call('SET', KEYS[2], old) end
redis.call('SET', KEYS[1], ARGV[2])
return 1
"""


def env(*names):
    return next((os.environ[n] for n in names if os.environ.get(n)), None)


def redis(*command):
    url = env("KV_REST_API_URL", "UPSTASH_REDIS_REST_URL")
    token = env("KV_REST_API_TOKEN", "UPSTASH_REDIS_REST_TOKEN")
    if not url or not token:
        raise OSError("no store configured")
    request = urllib.request.Request(url, json.dumps(command).encode(),
                                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return json.load(response)["result"]


class handler(BaseHTTPRequestHandler):
    def send(self, status, body=None):
        raw = json.dumps(body if body is not None else {}, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)

    def allowed(self):
        """Answers the request itself when the password is not set up or wrong."""
        password = os.environ.get("APP_PASSWORD", "")
        if len(password) < 12:
            self.send(503, {"error": "Set APP_PASSWORD (12 characters or more)."})
            return False
        given = unquote(self.headers.get("Authorization", "").removeprefix("Bearer "))
        if hmac.compare_digest(given.encode(), password.encode()):
            return True
        time.sleep(WRONG_PASSWORD_DELAY)
        self.send(401)
        return False

    def do_GET(self):
        if not self.allowed():
            return
        try:
            doc = redis("GET", KEY)
            self.send(200, json.loads(doc) if doc else {"rev": 0, "flats": [], "ads": {}, "names": {}, "places": []})
        except (OSError, ValueError, KeyError):
            self.send(502, {"error": "Storage is not reachable."})

    def do_PUT(self):
        try:  # read the body before answering, so a refused upload still gets its status back
            size = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(size) if 0 < size <= MAX_BODY else b""
        except ValueError:
            raw = b""
        if not self.allowed():
            return
        try:
            assert self.headers.get("Content-Type") == "application/json"
            new = json.loads(raw)
            rev, flats, ads = new["rev"], new["flats"], new["ads"]
            names, places = new.get("names", {}), new.get("places", [])
            assert type(rev) is int and isinstance(flats, list) and isinstance(ads, dict) and isinstance(names, dict) and isinstance(places, list)
        except (AssertionError, ValueError, KeyError, TypeError):
            return self.send(400)
        doc = json.dumps({"rev": rev + 1, "flats": flats, "ads": ads, "names": names, "places": places}, ensure_ascii=False)
        try:
            saved = redis("EVAL", SAVE, 2, KEY, BACKUP, rev, doc)
        except (OSError, ValueError, KeyError):
            return self.send(502, {"error": "Storage is not reachable."})
        self.send(200, {"rev": rev + 1}) if saved else self.send(409)
