"""api/parse.py: an AI model reads one ad."""
import io
import json
import os
import pathlib
import sys
import threading
import unittest
import urllib.error
import urllib.request
from http.server import HTTPServer
from unittest import mock

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "api"))
import data  # noqa: E402
import parse  # noqa: E402

PASSWORD = "test-password-only"
FLAT = {"district": "العزيزية", "rent_sar": 23000, "period": "yearly", "rooms": 5,
        "translation": "Flat for rent in Al Aziziyah"}


def reply(content):
    return io.BytesIO(json.dumps({"choices": [{"message": {"content": content}}]}).encode())


def refused(status):
    return urllib.error.HTTPError(parse.URL, status, "no", {}, io.BytesIO())


class Phones(unittest.TestCase):
    def test_phone_numbers_are_removed(self):
        for phone in ("0501234567", "+966 50 123 4567", "966501234567", "050-123-4567", "٠٥٠١٢٣٤٥٦٧"):
            cleaned = parse.without_phones(f"واتساب {phone} الآن")
            self.assertEqual(cleaned, "واتساب  الآن", phone)

    def test_rent_and_rooms_are_kept(self):
        text = "5 غرف\nالإيجار 23,000 ريال\n٢٠٠٠٠ سنوي"
        self.assertEqual(parse.without_phones(text), text)


class Api(unittest.TestCase):
    def setUp(self):
        os.environ["APP_PASSWORD"] = PASSWORD
        os.environ["GROQ_API_KEY"] = "test-key"
        data.WRONG_PASSWORD_DELAY = 0
        self.server = HTTPServer(("127.0.0.1", 0), parse.handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.sent = []
        self.answer = lambda: reply(json.dumps({"flats": [FLAT]}))
        real = urllib.request.urlopen

        def fake(request, *args, **kwargs):
            if request.full_url != parse.URL:
                return real(request, *args, **kwargs)
            self.sent.append(request)
            return self.answer()

        patcher = mock.patch("urllib.request.urlopen", fake)
        patcher.start()
        self.addCleanup(patcher.stop)

    def call(self, body, password=PASSWORD):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.server.server_port}/api/parse", json.dumps(body).encode(),
            {"Content-Type": "application/json", "Authorization": "Bearer " + password})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    def test_reads_an_ad_without_sending_the_phone_number(self):
        self.assertEqual(self.call({"text": "شقة في العزيزية 0501234567"}), (200, {"flats": [FLAT]}))
        sent = json.loads(self.sent[0].data)
        self.assertEqual(sent["messages"][-1]["content"], "شقة في العزيزية ")
        self.assertEqual(sent["model"], parse.MODEL)
        self.assertTrue(sent["response_format"]["json_schema"]["strict"])
        self.assertEqual(self.sent[0].get_header("Authorization"), "Bearer test-key")

    def test_each_flat_is_asked_for_in_english_too(self):
        self.call({"text": "شقة"})
        flat = json.loads(self.sent[0].data)["response_format"]["json_schema"]["schema"]["properties"]["flats"]["items"]
        self.assertIn("translation", flat["required"])

    def test_translates_one_saved_ad(self):
        self.answer = lambda: reply(json.dumps({"translation": "Flat for rent"}))
        self.assertEqual(self.call({"text": "شقة للإيجار 0501234567", "task": "translate"}),
                         (200, {"translation": "Flat for rent"}))
        sent = json.loads(self.sent[0].data)
        self.assertEqual(sent["messages"][0]["content"], parse.TRANSLATE)
        self.assertEqual(sent["messages"][1]["content"], "شقة للإيجار ")
        self.answer = lambda: reply('{"translation": 5}')
        self.assertEqual(self.call({"text": "شقة", "task": "translate"})[0], 502)

    def test_places_a_district_that_is_not_on_the_list(self):
        ask = {"text": "شقة في المثال 0501234567", "task": "district", "name": "المثال", "names": ["قربان", "العزيزية"]}
        self.answer = lambda: reply('{"district": "قربان"}')
        self.assertEqual(self.call(ask), (200, {"district": "قربان"}))
        sent = json.loads(self.sent[0].data)["messages"]
        self.assertEqual(sent[0]["content"], parse.PLACE)
        for part in ("المثال", "قربان, العزيزية"):
            self.assertIn(part, sent[1]["content"])
        self.assertNotIn("0501234567", sent[1]["content"])
        self.answer = lambda: reply('{"district": "somewhere else"}')
        self.assertEqual(self.call(ask), (200, {"district": ""}), "only a listed district is passed on")
        for wrong in ({"name": ""}, {"name": 5}, {"names": []}, {"names": ["x"] * 201}, {"names": [5]}):
            self.assertEqual(self.call({**ask, **wrong})[0], 400, str(wrong)[:40])
        self.assertEqual(len(self.sent), 2)

    def test_needs_the_password(self):
        self.assertEqual(self.call({"text": "شقة"}, password="wrong-password-123")[0], 401)
        self.assertEqual(self.sent, [])

    def test_bad_input(self):
        for body in ({}, {"text": ""}, {"text": 5}, {"text": "x" * 6001}, []):
            self.assertEqual(self.call(body)[0], 400, str(body)[:40])
        self.assertEqual(self.sent, [])

    def test_missing_key(self):
        del os.environ["GROQ_API_KEY"]
        self.assertEqual(self.call({"text": "شقة"}), (503, {"error": "no AI key is set"}))

    def test_failures_come_back_as_a_short_reason(self):
        def raising(error):
            def answer():
                raise error
            return answer

        for answer, expected in [(raising(refused(429)), (429, "AI limit reached")),
                                 (raising(refused(401)), (502, "AI key was refused")),
                                 (raising(refused(500)), (502, "AI not reachable")),
                                 (raising(urllib.error.URLError("down")), (502, "AI not reachable")),
                                 (lambda: reply("not json"), (502, "AI reply not understood")),
                                 (lambda: reply('{"flats": "none"}'), (502, "AI reply not understood"))]:
            self.answer = answer
            status, body = self.call({"text": "شقة"})
            self.assertEqual((status, body["error"]), expected)


if __name__ == "__main__":
    unittest.main()
