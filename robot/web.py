"""The control page: talk to Claude, watch what it does, drive by hand, change settings."""

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import agent as agent_module
from . import __version__, config
from .agent import Agent
from .client import Robot, RobotError

log = logging.getLogger("claudebot.web")

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = int(os.environ.get("CLAUDEBOT_WEB_PORT", "80"))
PASSWORD_FILE = os.environ.get("CLAUDEBOT_PASSWORD_FILE", "/etc/claudebot/web-password")
UPDATE_STATUS = os.environ.get("CLAUDEBOT_UPDATE_STATUS", "/var/lib/claudebot-update/status.json")
UPDATE_REQUEST = os.environ.get("CLAUDEBOT_UPDATE_REQUEST", "/var/lib/claudebot/update-request")
WEEK = 7 * 24 * 3600


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1)
    return f"{salt}:{digest.hex()}"


def update_status():
    """What update.py last reported, plus the version that's running."""
    try:
        with open(UPDATE_STATUS, encoding="utf-8") as f:
            status = json.load(f)
    except (OSError, ValueError):
        status = {}
    return {"version": __version__, "supported": os.path.isdir(os.path.dirname(UPDATE_STATUS)),
            **{k: status.get(k) for k in ("state", "message", "latest", "notes", "previous")}}


def ask_for_update(order):
    """Leave a note for update.py, which runs separately as root. Returns a problem or None."""
    if order not in ("check", "install", "back"):
        return "That isn't something the updater can do"
    if update_status()["state"]:
        return "An update is already under way"
    with open(UPDATE_REQUEST + ".tmp", "w", encoding="ascii") as f:
        f.write(order)
    os.replace(UPDATE_REQUEST + ".tmp", UPDATE_REQUEST)
    return None


class Auth:
    """One password for the page. The first visitor sets it if the SD card file didn't."""

    def __init__(self):
        self._sessions = {}
        self._lock = threading.Lock()

    @staticmethod
    def _stored():
        try:
            with open(PASSWORD_FILE, encoding="utf-8") as f:
                return f.read().strip()
        except OSError:
            return ""

    @property
    def is_set(self):
        return bool(self._stored())

    def create(self, password):
        """Set the first password. Returns a problem or None."""
        if len(password) < 6:
            return "Use at least 6 characters"
        try:
            fd = os.open(PASSWORD_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            return "A password is already set"
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(hash_password(password))
        return None

    def login(self, password):
        with self._lock:   # one try at a time slows guessing
            stored = self._stored()
            salt = stored.split(":")[0]
            if stored and hmac.compare_digest(stored, hash_password(password, salt)):
                return True
            time.sleep(1)
            return False

    def new_session(self):
        key = secrets.token_urlsafe(32)
        self._sessions = {k: t for k, t in self._sessions.items() if t > time.time()}
        self._sessions[key] = time.time() + WEEK
        return key

    def valid(self, cookie_header):
        cookie = SimpleCookie(cookie_header or "").get("claudebot")
        return bool(cookie) and self._sessions.get(cookie.value, 0) > time.time()


class Handler(BaseHTTPRequestHandler):
    """Serves the page and its JSON API."""

    protocol_version = "HTTP/1.1"
    timeout = 60
    auth = None
    agent = None
    robot = None
    last_used = time.monotonic()

    def log_message(self, fmt, *args):
        log.debug(fmt, *args)

    def _send(self, status, body, kind="application/json", cookie=None):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:")
        if cookie:
            self.send_header("Set-Cookie", f"claudebot={cookie}; Path=/; HttpOnly; "
                                           f"SameSite=Strict; Max-Age={WEEK}")
        self.end_headers()
        self.wfile.write(body)

    def _answer(self, problem):
        self._send(409 if problem else 200, {"error": problem} if problem else {"ok": True})

    def do_GET(self):
        url = urlparse(self.path)
        try:
            if url.path == "/":
                with open(os.path.join(HERE, "static", "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if url.path == "/api/hello":
                return self._send(200, {"password_set": self.auth.is_set,
                                        "signed_in": self.auth.valid(self.headers.get("Cookie"))})
            if url.path == "/api/local" and self.client_address[0] == "127.0.0.1":
                used = max(Handler.last_used, self.agent.finished)
                return self._send(200, {
                    "version": __version__, "pid": os.getpid(),
                    "idle_seconds": 0 if self.agent.busy else int(time.monotonic() - used)})
            if not self.auth.valid(self.headers.get("Cookie")):
                return self._send(401, {"error": "Sign in first"})
            if url.path == "/api/events":
                after = int(parse_qs(url.query).get("after", ["0"])[0])
                return self._send(200, self.agent.events_after(after, wait=20))
            if url.path == "/api/status":
                return self._send(200, self.robot.status())
            if url.path == "/api/camera":
                return self._send(200, self.robot.photo(), "image/jpeg")
            if url.path.startswith("/api/photo/"):
                data = self.agent.photo(url.path.rsplit("/", 1)[1])
                if data:
                    return self._send(200, data, "image/jpeg")
            if url.path == "/api/settings":
                return self._send(200, {"settings": config.load(),
                                        "token_set": bool(agent_module.read_token())})
            if url.path == "/api/update":
                return self._send(200, update_status())
            return self._send(404, {"error": "Not found"})
        except RobotError as exc:
            self._send(409, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except ValueError as exc:
            self._send(400, {"error": str(exc)})

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length") or 0)
            if size > 50_000:
                self.close_connection = True
                return self._send(413, {"error": "Too large"})
            raw = self.rfile.read(size)
            origin = self.headers.get("Origin")
            if origin and urlparse(origin).netloc != self.headers.get("Host"):
                return self._send(403, {"error": "Wrong origin"})
            body = json.loads(raw or b"{}")
            if self.path == "/api/create-password":
                problem = self.auth.create(str(body.get("password", "")))
                if problem:
                    return self._answer(problem)
                return self._send(200, {"ok": True}, cookie=self.auth.new_session())
            if self.path == "/api/login":
                if not self.auth.login(str(body.get("password", ""))):
                    return self._send(403, {"error": "That password isn't right"})
                return self._send(200, {"ok": True}, cookie=self.auth.new_session())
            if not self.auth.valid(self.headers.get("Cookie")):
                return self._send(401, {"error": "Sign in first"})
            return self._action(body)
        except RobotError as exc:
            self._send(409, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            self._send(400, {"error": f"Bad request: {exc}"})

    def _action(self, body):
        if self.path == "/api/update":
            if self.agent.busy and body.get("do") != "check":
                return self._answer("Claude is still working. Press Stop first")
            return self._answer(ask_for_update(body.get("do")))
        Handler.last_used = time.monotonic()
        if self.path == "/api/stop":
            self.agent.stop()
            return self._answer(None)
        if self.path == "/api/send":
            message = str(body["message"]).strip()[:8000]
            return self._answer(self.agent.send(message) if message else "Type something first")
        if self.path == "/api/new":
            return self._answer(self.agent.new_conversation())
        if self.path == "/api/drive":
            if self.agent.busy:
                return self._answer("Claude is driving. Press Stop to take over")
            return self._send(200, self.robot.drive(body["left"], body["right"], seconds=0.6))
        if self.path == "/api/travel":
            if self.agent.busy:
                return self._answer("Claude is driving. Press Stop to take over")
            if body.get("turn_degrees") is not None:
                return self._send(200, self.robot.turn(float(body["turn_degrees"])))
            return self._send(200, self.robot.forward(float(body["forward_cm"])))
        if self.path == "/api/aim":
            if self.agent.busy:
                return self._answer("Claude is using the camera. Press Stop to take over")
            return self._send(200, self.robot.aim(body.get("pan"), body.get("tilt")))
        if self.path == "/api/test-motor":
            if self.agent.busy:
                return self._answer("Claude is driving. Press Stop to take over")
            return self._send(200, self.robot.motors({body["port"]: 30}, seconds=0.8))
        if self.path == "/api/token":
            token = "".join(str(body["token"]).split())
            if not token.startswith("sk-ant-"):
                return self._answer("That doesn't look right. Claude tokens start with sk-ant-")
            agent_module.save_token(token)
            return self._answer(None)
        if self.path == "/api/settings":
            wanted = {**config.load(), **{k: v for k, v in body["settings"].items()
                                         if k in config.DEFAULTS}}
            cfg, problems = config.validate(wanted)
            if problems:
                return self._answer(". ".join(problems))
            if self.agent.busy:
                return self._answer("Claude is still working. Press Stop first")
            config.save(cfg)
            self.robot.restart()
            return self._answer(None)
        return self._send(404, {"error": "Not found"})


def main():
    logging.basicConfig(level=logging.INFO, format="%(name)s: %(message)s")
    Handler.auth = Auth()
    Handler.robot = Robot()
    Handler.agent = Agent(Handler.robot)
    threading.Thread(target=Handler.agent.watch_mesh, daemon=True).start()
    server = ThreadingHTTPServer(("", PORT), Handler)
    server.daemon_threads = True
    log.info("Control page ready on port %s", PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
