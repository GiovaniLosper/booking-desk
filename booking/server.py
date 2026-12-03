"""Local-only web server with a password-protected admin area. Standard library only."""
import hashlib
import hmac
import json
import secrets
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .core import estimate

WEB = Path(__file__).resolve().parent.parent / "web"
FILES = {"/": ("index.html", "text/html"), "/admin": ("admin.html", "text/html"),
         "/app.css": ("app.css", "text/css"), "/book.js": ("book.js", "text/javascript"),
         "/admin.js": ("admin.js", "text/javascript")}
SESSION_SECONDS = 8 * 3600
MAX_FAILURES, LOCK_SECONDS = 5, 60


class Auth:
    def __init__(self, password, clock=time.monotonic):
        self.salt, self.clock = secrets.token_bytes(16), clock
        self.digest = self._hash(password)
        self.sessions, self.failures, self.locked_until = {}, 0, 0

    def _hash(self, password):
        return hashlib.scrypt(password.encode(), salt=self.salt, n=2**14, r=8, p=1)

    def login(self, password):
        if self.clock() < self.locked_until:
            raise PermissionError("Too many attempts. Wait a minute")
        if not isinstance(password, str) or not hmac.compare_digest(self._hash(password), self.digest):
            self.failures += 1
            if self.failures >= MAX_FAILURES:
                self.failures, self.locked_until = 0, self.clock() + LOCK_SECONDS
            raise PermissionError("Wrong password")
        self.failures = 0
        token = secrets.token_urlsafe(32)
        self.sessions[token] = self.clock() + SESSION_SECONDS
        return token

    def valid(self, token):
        return self.sessions.get(token, 0) > self.clock()

    def logout(self, token):
        self.sessions.pop(token, None)


def make_server(desk, auth, port):
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, status, payload, kind="application/json", cookie=None):
            data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy",
                             "default-src 'self'; img-src data:; frame-ancestors 'none'")
            self.send_header("X-Content-Type-Options", "nosniff")
            if cookie:
                self.send_header("Set-Cookie", cookie)
            self.end_headers()
            self.wfile.write(data)

        def local_host(self):
            host = self.headers.get("Host", "").rsplit(":", 1)[0]
            return host in ("127.0.0.1", "localhost")

        def token(self):
            try:
                jar = SimpleCookie(self.headers.get("Cookie", ""))
            except CookieError:
                return ""
            # Cookies ignore ports, so the name carries it to avoid clashes.
            item = jar.get(f"desk{self.server.server_port}")
            return item.value if item else ""

        def cookie(self, value, age):
            return (f"desk{self.server.server_port}={value}; Path=/; Max-Age={age};"
                    " HttpOnly; SameSite=Strict")

        def do_GET(self):
            if not self.local_host():
                return self.send(403, {"error": "Forbidden"})
            if self.path == "/api/catalogue":
                with lock:
                    return self.send(200, desk.catalogue())
            if self.path == "/api/bookings":
                with lock:
                    if not auth.valid(self.token()):
                        return self.send(401, {"error": "Sign in first"})
                    return self.send(200, {"bookings": desk.all()})
            if self.path in FILES:
                name, kind = FILES[self.path]
                return self.send(200, (WEB / name).read_bytes(), kind)
            self.send(404, {"error": "Not found"})

        def do_POST(self):
            # Requiring JSON blocks cross-site form posts.
            if not self.local_host() or self.headers.get("Content-Type") != "application/json":
                return self.send(403, {"error": "Forbidden"})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= 20_000:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(length))
                with lock:
                    if self.path == "/api/estimate":
                        return self.send(200, estimate(data.get("service"), data.get("hours"),
                                                       data.get("extras")))
                    if self.path == "/api/request":
                        return self.send(200, desk.request(
                            data.get("name"), data.get("email"), data.get("service"),
                            data.get("day"), data.get("hours"), data.get("extras"),
                            data.get("notes", "")))
                    if self.path == "/api/login":
                        token = auth.login(data.get("password"))
                        return self.send(200, {"ok": True},
                                         cookie=self.cookie(token, SESSION_SECONDS))
                    if not auth.valid(self.token()):
                        return self.send(401, {"error": "Sign in first"})
                    if self.path == "/api/logout":
                        auth.logout(self.token())
                        return self.send(200, {"ok": True}, cookie=self.cookie("", 0))
                    if self.path == "/api/decide":
                        if type(data.get("approve")) is not bool:
                            raise ValueError("Choose approve or decline")
                        desk.decide(data.get("id"), data["approve"], data.get("quote"),
                                    data.get("message", ""))
                        return self.send(200, {"bookings": desk.all()})
                    self.send(404, {"error": "Not found"})
            except PermissionError as error:
                self.send(401, {"error": str(error)})
            except (ValueError, TypeError, AttributeError, KeyError) as error:
                self.send(400, {"error": str(error)})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
