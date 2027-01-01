"""First-boot setup, with stand-ins for the system commands it runs."""

import json
import os
import subprocess
import sys
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from robot import config, setup_boot  # noqa: E402

SHIPPED = os.path.join(os.path.dirname(__file__), "..", "image", "files", "claudebot.txt")


@pytest.fixture
def pi(tmp_path, monkeypatch):
    """A pretend Pi: `fill` edits claudebot.txt, `start` boots, `calls` lists commands run."""
    boot, etc = tmp_path / "boot", tmp_path / "etc"
    boot.mkdir()
    etc.mkdir()
    (boot / "cmdline.txt").write_text("root=PARTUUID=x-02 rootwait\n")
    with open(SHIPPED, encoding="utf-8") as f:
        (boot / "claudebot.txt").write_bytes(f.read().replace("\n", "\r\n").encode())
    monkeypatch.setattr(setup_boot, "BOOT", str(boot))
    monkeypatch.setattr(setup_boot, "ETC", str(etc))
    for name, path in (("SETTINGS", boot / "claudebot.txt"), ("APPLIED", etc / "applied"),
                       ("PROBLEMS", etc / "problems.json")):
        monkeypatch.setattr(setup_boot, name, str(path))
    me = types.SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid())
    monkeypatch.setattr(setup_boot.pwd, "getpwnam", lambda _: me)
    pi = types.SimpleNamespace(calls=[], fail=None, ssid="", etc=etc, boot=boot)

    def fake_run(cmd, **kw):
        cmd = list(cmd)
        pi.calls.append((cmd, kw.get("input")))
        if pi.fail and pi.fail in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", "it broke")
        if cmd[0] == "raspi-config":
            (boot / "cmdline.txt").write_text(f"root=x cfg80211.ieee80211_regdom={cmd[-1]}\n")
        if "add" in cmd:
            pi.ssid = cmd[cmd.index("ssid") + 1]
        return subprocess.CompletedProcess(cmd, 0, pi.ssid + "\n" if "-g" in cmd else "", "")
    monkeypatch.setattr(setup_boot.subprocess, "run", fake_run)

    def fill(**values):
        text = (boot / "claudebot.txt").read_text(encoding="utf-8")
        lines = [f"{k}={values[k]}" if (k := line.split("=")[0]) in values else line
                 for line in text.splitlines()]
        (boot / "claudebot.txt").write_bytes("\r\n".join(lines).encode())

    def start():
        pi.calls.clear()
        setup_boot.apply()
        return json.loads((etc / "problems.json").read_text())
    pi.fill, pi.start = fill, start
    pi.text = lambda: (boot / "claudebot.txt").read_text(encoding="utf-8")
    pi.config = lambda: config.load(str(etc / "config.json"))
    pi.ran = lambda word: [c for c, _ in pi.calls if word in c]
    return pi


FULL = dict(WIFI_NAME="Test Net;1", WIFI_PASSWORD="p#ss=word 1", WIFI_COUNTRY="au",
            CLAUDE_TOKEN="sk-ant-oat01-abc", WEB_PASSWORD="webtest1", SSH_PASSWORD="sshtest12",
            MAX_SPEED="55")


def test_first_start(pi):
    pi.fill(**FULL)
    assert pi.start() == []
    add = pi.ran("add")[0]
    assert add[add.index("ssid") + 1] == "Test Net;1"
    assert add[add.index("wifi-sec.psk") + 1] == "p#ss=word 1"
    assert (["chpasswd"], "pi:sshtest12\n") in pi.calls
    assert ["raspi-config", "nonint", "do_wifi_country", "AU"] in [c for c, _ in pi.calls]
    assert (pi.etc / "claude-token").read_text().strip() == "sk-ant-oat01-abc"
    assert (pi.etc / "claude-token").stat().st_mode & 0o777 == 0o600
    assert pi.config()["MAX_SPEED"] == 55
    for secret in ("p#ss", "sk-ant-oat01", "webtest1", "sshtest12"):
        assert secret not in pi.text()
    assert "WIFI_NAME=Test Net;1" in pi.text() and "CLAUDE_TOKEN=(saved)" in pi.text()


def test_later_starts_change_nothing(pi):
    pi.fill(**FULL)
    pi.start()
    token, text = (pi.etc / "claude-token").read_text(), pi.text()
    assert pi.start() == []
    assert not pi.ran("add") and not pi.ran("raspi-config") and not pi.ran("chpasswd")
    assert not pi.ran("disable")
    assert (pi.etc / "claude-token").read_text() == token and pi.text() == text


def test_web_page_changes_survive_file_edits(pi):
    pi.fill(**FULL)
    pi.start()
    config.save({**pi.config(), "MAX_SPEED": 80, "ULTRASONIC": "on"}, str(pi.etc / "config.json"))
    pi.fill(CAMERA_ROTATE="180")
    pi.start()
    cfg = pi.config()
    assert (cfg["MAX_SPEED"], cfg["ULTRASONIC"], cfg["CAMERA_ROTATE"]) == (80, "on", 180)


def test_wifi_failure_is_kept_and_retried(pi):
    pi.fill(**FULL)
    pi.fail = "add"
    assert "Wi-Fi" in pi.start()[0]
    assert "p#ss=word 1" in pi.text()
    pi.fail = None
    assert pi.start() == []
    assert pi.ran("add") and "p#ss" not in pi.text()


def test_wifi_change_needs_password_again(pi):
    pi.fill(**FULL)
    pi.start()
    pi.fill(WIFI_NAME="New Net")
    assert "WIFI_PASSWORD again" in pi.start()[0]
    pi.fill(WIFI_PASSWORD="newpassword")
    assert pi.start() == [] and pi.ssid == "New Net"


def test_blank_file_keeps_ssh_off(pi):
    assert pi.start() == []
    assert pi.ran("disable") and pi.ran("--lock") and not pi.ran("chpasswd")
    assert not (pi.etc / "claude-token").exists()


@pytest.mark.parametrize("bad, word", [
    (dict(CLAUDE_TOKEN="hello"), "sk-ant-"), (dict(SSH_PASSWORD="short"), "SSH_PASSWORD"),
    (dict(WIFI_NAME="x", WIFI_PASSWORD="short"), "8 to 63"), (dict(MAX_SPEED="fast"), "MAX_SPEED")])
def test_mistakes_are_explained(pi, bad, word):
    pi.fill(**bad)
    assert any(word in p for p in pi.start())
