"""Whole chain: web page -> real Claude Code CLI -> robot tools -> real buildhat -> fake HAT."""

import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.request

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fake_claude_api  # noqa: E402
from test_robot import moving, reset, world  # noqa: E402,F401  (fixtures)
from robot import agent, config, web  # noqa: E402


class Browser:
    def __init__(self, base):
        self.base = base
        self.open = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())).open

    def __call__(self, path, body=None, **headers):
        data = None if body is None else json.dumps(body).encode()
        try:
            res = self.open(urllib.request.Request(self.base + path, data, headers), timeout=30)
        except urllib.error.HTTPError as exc:
            res = exc
        raw = res.read()
        return res.status, json.loads(raw) if "json" in res.headers["Content-Type"] else raw


@pytest.fixture(scope="module")
def site(world, tmp_path_factory):  # noqa: F811
    tmp = tmp_path_factory.mktemp("state")
    agent.STATE = str(tmp)
    agent.TOKEN_FILE = str(tmp / "token")
    web.PASSWORD_FILE = str(tmp / "password")
    config.CONFIG_PATH = str(tmp / "config.json")
    config.save(world.cfg)
    os.environ["CLAUDEBOT_DAEMON"] = world.robot._base
    os.environ["CLAUDEBOT_TEST_API"] = fake_claude_api.start()
    web.Handler.auth = web.Auth()
    web.Handler.robot = world.robot
    web.Handler.agent = agent.Agent(world.robot)
    server = web.ThreadingHTTPServer(("127.0.0.1", 0), web.Handler)
    import threading
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"


@pytest.fixture(scope="module")
def browser(site):
    b = Browser(site)
    assert b("/api/hello")[1] == {"password_set": False, "signed_in": False}
    assert b("/api/status")[0] == 401
    assert b("/api/create-password", {"password": "abc"})[0] == 409
    assert b("/api/create-password", {"password": "test-pass-1"})[0] == 200
    return b


def follow(browser, after=0, until="idle", limit=60):
    events, end = [], time.monotonic() + limit
    while time.monotonic() < end:
        for e in browser(f"/api/events?after={after}")[1]["events"]:
            events.append(e)
            after = e["n"]
            if e["kind"] == until:
                return events
    raise AssertionError(f"timed out; saw {events}")


def test_page_is_protected(site, browser):
    stranger = Browser(site)
    for path in ("/api/status", "/api/camera", "/api/settings", "/api/events?after=0"):
        assert stranger(path)[0] == 401
    for path in ("/api/send", "/api/stop", "/api/token", "/api/settings", "/api/drive"):
        assert stranger(path, {"message": "hi"})[0] == 401
    assert stranger("/api/create-password", {"password": "takeover1"})[0] == 409
    assert stranger("/api/login", {"password": "wrong"})[0] == 403
    assert stranger("/api/login", {"password": "test-pass-1"})[0] == 200
    assert stranger("/api/status")[0] == 200
    assert browser("/api/stop", {}, Origin="http://evil.example")[0] == 403
    assert b"ClaudeBot" in Browser(site)("/")[1]


def test_claude_sees_and_drives(world, browser):  # noqa: F811
    status, r = browser("/api/send", {"message": "hello"})
    assert status == 409 and "token" in r["error"]
    assert browser("/api/token", {"token": "nonsense"})[0] == 409
    assert browser("/api/token", {"token": "sk-ant-oat01-\nfake"})[0] == 200
    assert os.stat(agent.TOKEN_FILE).st_mode & 0o777 == 0o600
    assert "sk-ant" not in json.dumps(browser("/api/settings")[1])

    start = world.hat.motors[1].pos
    assert browser("/api/send", {"message": "Drive somewhere"})[0] == 200
    assert browser("/api/send", {"message": "again"})[0] == 409
    assert browser("/api/drive", {"left": 1, "right": 1})[0] == 409
    events = follow(browser)
    kinds = [e["kind"] for e in events]
    assert "error" not in kinds, events
    assert [e["name"] for e in events if e["kind"] == "tool"] == ["look", "drive", "run_program"]
    assert events[-2]["text"] == "All done, that was fun."
    assert world.hat.motors[1].pos - start > 30 and not moving(world)
    photo = next(e for e in events if e["kind"] == "photo")
    assert browser(f"/api/photo/{photo['id']}")[1][:2] == b"\xff\xd8"
    assert any("True" in e["text"] for e in events if e["kind"] == "result")

    assert not any("[Image:" in e.get("text", "") for e in events)

    seen = fake_claude_api.FakeApi.requests
    first, second = seen[0], seen[1]
    assert first["headers"].get("Authorization") == "Bearer sk-ant-oat01-fake"
    tools = {t["name"] for t in first["body"]["tools"]}
    assert len([t for t in tools if t.startswith("mcp__robot__")]) == 7, tools
    # The CLI may list an inert placeholder, but nothing that runs commands or touches files.
    assert {t for t in tools if not t.startswith("mcp__robot__")} <= {"DeferredToolPlaceholder"}
    assert "small physical robot" in json.dumps(first["body"]["system"])
    assert '"type": "image"' in json.dumps(second["body"]["messages"])

    # A second message continues the same conversation.
    count = len(seen)
    browser("/api/send", {"message": "Once more"})
    follow(browser, after=events[-1]["n"])
    assert "Drive somewhere" in json.dumps(seen[count]["body"]["messages"])


def test_stop_button_stops_claude_and_motors(world, browser):  # noqa: F811
    assert browser("/api/new", {})[0] == 200
    fake_claude_api.FakeApi.slow_tool = True
    try:
        browser("/api/send", {"message": "Go far"})
        for _ in range(200):
            if moving(world):
                break
            time.sleep(0.1)
        assert moving(world)
        time.sleep(0.3)
        began = time.monotonic()
        assert browser("/api/stop", {})[0] == 200
        assert not moving(world) and time.monotonic() - began < 1
        events = follow(browser)
        assert events[-2] == {**events[-2], "kind": "note", "text": "Stopped"}
        time.sleep(1)
        assert not moving(world)
        assert browser("/api/events?after=0")[1]["busy"] is False
    finally:
        fake_claude_api.FakeApi.slow_tool = False


def test_settings_save(world, browser, monkeypatch):  # noqa: F811
    restarted = []
    monkeypatch.setattr(world.robot, "restart", lambda: restarted.append(1))
    assert browser("/api/settings", {"settings": {"MAX_SPEED": "500"}})[0] == 409
    assert browser("/api/settings", {"settings": {"ULTRASONIC": "on", "EVIL": "x"}})[0] == 200
    saved = browser("/api/settings")[1]["settings"]
    assert saved["ULTRASONIC"] == "on" and "EVIL" not in saved and restarted == [1]
