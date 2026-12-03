import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path

from booking.core import Desk, estimate
from booking.server import Auth, make_server

TODAY = date(2026, 12, 3)
TEST_PASSWORD = "unit-test-only-value"


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.desk = Desk(":memory:", Path(self.tmp.name), lambda: TODAY)
        self.addCleanup(self.desk.db.close)

    def book(self, day="2026-12-10", email="a@b.example"):
        self.desk.request("Sam", email, "product", day, 2, [])
        return max(b["id"] for b in self.desk.all())

    def test_estimate_adds_up(self):
        self.assertEqual(estimate("product", 4, ["retouch"])["total"], 150000 + 4 * 65000 + 90000)

    def test_bad_input_is_rejected(self):
        for args in (("product", 1, []), ("product", True, []), ("nope", 3, []), ("event", 4, ["x"])):
            with self.assertRaises(ValueError):
                estimate(*args)
        for day, email in (("2026-12-04", "a@b.example"), ("2027-12-01", "a@b.example"),
                           ("soon", "a@b.example"), ("2026-12-10", "a@b.example\nBcc: x@y.example")):
            with self.assertRaises(ValueError):
                self.book(day, email)

    def test_approval_writes_email_and_blocks_the_day(self):
        first, second = self.book(), self.book(email="c@d.example")
        self.desk.decide(first, True, quote=300000)
        self.assertEqual(len(list(Path(self.tmp.name).glob("*.eml"))), 1)
        with self.assertRaisesRegex(ValueError, "already approved"):
            self.desk.decide(second, True)
        with self.assertRaisesRegex(ValueError, "already booked"):
            self.book()
        with self.assertRaises(sqlite3.IntegrityError):
            self.desk.db.execute("UPDATE bookings SET status='approved' WHERE id=?", (second,))

    def test_a_request_is_decided_once(self):
        booking = self.book()
        self.desk.decide(booking, False)
        with self.assertRaisesRegex(ValueError, "already been decided"):
            self.desk.decide(booking, True)

    def test_sample_data_shows_a_clash(self):
        self.desk.seed()
        self.assertEqual(sum(b["clash"] for b in self.desk.all()), 1)

    def test_login_locks_after_repeated_failures(self):
        now = [0]
        auth = Auth(TEST_PASSWORD, lambda: now[0])
        for _ in range(5):
            with self.assertRaises(PermissionError):
                auth.login("wrong")
        with self.assertRaisesRegex(PermissionError, "Too many"):
            auth.login(TEST_PASSWORD)
        now[0] = 61
        token = auth.login(TEST_PASSWORD)
        self.assertTrue(auth.valid(token))
        now[0] += 9 * 3600
        self.assertFalse(auth.valid(token))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        desk = Desk(":memory:", Path(self.tmp.name), lambda: TODAY)
        desk.seed()
        server = make_server(desk, Auth(TEST_PASSWORD), 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(desk.db.close)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_port}"

    def call(self, path, body=None, headers=None):
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data,
                                         {"Content-Type": "application/json", **(headers or {})})
        try:
            with urllib.request.urlopen(request) as response:
                return response.status, response.headers, json.loads(response.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.headers, json.loads(error.read())

    def test_admin_needs_a_session(self):
        self.assertEqual(self.call("/api/bookings")[0], 401)
        self.assertEqual(self.call("/api/decide", {"id": 1, "approve": True})[0], 401)
        status, headers, _ = self.call("/api/login", {"password": TEST_PASSWORD})
        self.assertEqual(status, 200)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        cookie = {"Cookie": headers["Set-Cookie"].split(";")[0]}
        self.assertEqual(self.call("/api/bookings", headers=cookie)[0], 200)
        self.assertEqual(self.call("/api/decide", {"id": 1, "approve": True}, cookie)[0], 200)
        self.call("/api/logout", {}, cookie)
        self.assertEqual(self.call("/api/bookings", headers=cookie)[0], 401)

    def test_foreign_host_and_form_posts_are_refused(self):
        self.assertEqual(self.call("/api/catalogue", headers={"Host": "evil.example"})[0], 403)
        self.assertEqual(self.call("/api/login", {}, {"Content-Type": "text/plain"})[0], 403)


if __name__ == "__main__":
    unittest.main()
