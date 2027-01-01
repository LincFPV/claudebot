"""Over-the-air updates, with a pretend GitHub and pretend services but real files and swaps."""

import functools
import hashlib
import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import types

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, os.path.join(HERE, "image", "files")]

import recover  # noqa: E402
from robot import __version__, config, update, web  # noqa: E402


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def package(version, change=None, extra=()):
    """The real robot software with another number. `change` is {file: text}; None drops a file."""
    files = {}
    for folder, dirs, names in os.walk(os.path.join(HERE, "robot")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as f:
                files[os.path.relpath(path, HERE).replace(os.sep, "/")] = f.read()
    files["robot/VERSION"] = f"{version}\n".encode()
    for name, text in (change or {}).items():
        files[name] = text.encode()
    packed = io.BytesIO()
    with tarfile.open(fileobj=packed, mode="w:gz") as tar:
        for name, data in files.items():
            item = tarfile.TarInfo(name)
            item.size = len(data)
            tar.addfile(item, io.BytesIO(data))
        for item in extra:
            tar.addfile(item)
    return packed.getvalue()


@pytest.fixture
def pi(tmp_path, monkeypatch):
    """A pretend robot. `publish` makes a release, `run` is one visit from the updater."""
    root, state, site = tmp_path / "opt", tmp_path / "state", tmp_path / "site"
    for folder in (root, state, site):
        folder.mkdir()
    shutil.copytree(os.path.join(HERE, "robot"), root / "robot",
                    ignore=shutil.ignore_patterns("__pycache__"))
    for name, path in (("ROOT", root), ("STATE", state), ("LIVE", root / "robot"),
                       ("OTHER", root / "other"), ("TRIAL", root / "trial.json"),
                       ("STATUS", state / "status.json")):
        monkeypatch.setattr(recover, name, str(path))
    server = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Quiet, directory=str(site)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(update, "SOURCE", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setattr(update, "REQUEST", str(tmp_path / "request"))
    monkeypatch.setattr(web, "UPDATE_REQUEST", str(tmp_path / "request"))
    monkeypatch.setattr(web, "UPDATE_STATUS", str(state / "status.json"))
    monkeypatch.setattr(update, "TESTER", None)
    monkeypatch.setattr(update, "START_SECONDS", 1)
    monkeypatch.setattr(update, "STEADY_SECONDS", 0.1)
    monkeypatch.setattr(config, "CONFIG_PATH", str(tmp_path / "config.json"))
    monkeypatch.setattr(update.time, "sleep", lambda _: threading.Event().wait(0.05))
    pi = types.SimpleNamespace(root=root, state=state, idle=9999, restarts=0, broken=(),
                               motors_fail_on=(), request=tmp_path / "request")
    live = lambda: recover.version_in(recover.LIVE)     # noqa: E731

    def restart():
        pi.restarts += 1

    def ask(url):
        if live() in pi.broken:
            return {}
        if url == update.HARDWARE:
            return {"version": live(), "pid": pi.restarts, "ready": live() not in pi.motors_fail_on}
        return {"version": live(), "pid": pi.restarts, "idle_seconds": pi.idle}
    monkeypatch.setattr(recover, "restart", restart)
    monkeypatch.setattr(update, "ask", ask)

    def publish(version, data=None, /, **changes):
        data = data if data is not None else package(version)
        for folder in (site / "latest" / "download", site / "download" / f"v{version}"):
            folder.mkdir(parents=True, exist_ok=True)
        (site / "download" / f"v{version}" / f"claudebot-{version}.tar.gz").write_bytes(data)
        details = {"version": version, "needs": 1, "notes": "Better turns",
                   "sha256": hashlib.sha256(data).hexdigest(), **changes}
        (site / "latest" / "download" / "update.json").write_text(json.dumps(details))

    def run(order=None):
        """One run of claudebot-update.service, including its ExecStopPost step."""
        if order:
            assert web.ask_for_update(order) is None
        monkeypatch.setattr(update, "__version__", live())
        try:
            update.main()
        except SystemExit:
            pass
        finally:
            if recover.undo():
                recover.restart()
        assert not (root / "trial.json").exists() and not (root / "staging").exists()
        assert not pi.request.exists()
        return web.update_status()["message"]
    pi.publish, pi.run, pi.live = publish, run, live
    yield pi
    server.shutdown()


def test_installs_by_itself_when_nobody_is_using_it(pi):
    pi.publish("7.0.1")
    pi.idle = 20
    assert "when nobody is using" in pi.run()
    assert pi.live() == __version__ and pi.restarts == 0
    pi.idle = 600
    assert pi.run() == "Version 7.0.1 is installed"
    assert pi.live() == "7.0.1" and pi.restarts == 1
    assert web.update_status()["previous"] == __version__
    assert pi.run() == "Up to date" and pi.restarts == 1


def test_automatic_updates_can_be_turned_off(pi):
    config.save({"AUTO_UPDATE": "off"})
    pi.publish("7.0.1")
    assert pi.run() == "Version 7.0.1 is ready to install" and pi.live() == __version__
    assert web.update_status()["notes"] == "Better turns"
    assert pi.run("install") == "Version 7.0.1 is installed"


def test_checking_never_installs(pi):
    pi.publish("7.0.1")
    assert pi.run("check") == "Version 7.0.1 is ready to install" and pi.live() == __version__


@pytest.mark.parametrize("fault", ["broken", "motors_fail_on"])
def test_goes_back_if_the_new_version_fails(pi, fault):
    pi.publish("7.0.1")
    setattr(pi, fault, ("7.0.1",))
    assert pi.run() == (f"Version 7.0.1 didn't start properly, so the robot is on {__version__}")
    assert pi.live() == __version__ and pi.restarts == 2
    assert web.update_status()["previous"] is None     # the broken one isn't offered
    assert "won't install by itself" in pi.run() and pi.restarts == 2
    setattr(pi, fault, ())
    assert pi.run("install") == "Version 7.0.1 is installed"
    pi.publish("7.0.2")
    assert pi.run() == "Version 7.0.2 is installed"


def test_motors_that_were_already_off_dont_block_an_update(pi):
    pi.motors_fail_on = (__version__, "7.0.1")
    pi.publish("7.0.1")
    assert pi.run() == "Version 7.0.1 is installed"


@pytest.mark.parametrize("moment", ["before the swap", "after the swap"])
def test_power_cut_goes_back_and_gives_up_after_two(pi, moment, monkeypatch):
    class PowerCut(BaseException):
        pass

    def cut(*_):
        raise PowerCut
    pi.publish("7.0.1")
    monkeypatch.setattr(*(recover, "swap") if moment == "before the swap" else
                        (update, "wait_until_steady"), cut)
    for _ in range(2):
        monkeypatch.setattr(update, "__version__", pi.live())
        with pytest.raises(PowerCut):
            update.main()
        assert pi.live() == (__version__ if moment == "before the swap" else "7.0.1")
        undone = subprocess.run(        # the next start, as the card would do it
            ["python3", os.path.join(HERE, "image", "files", "recover.py")], check=False,
            env={**os.environ, "CLAUDEBOT_ROOT": str(pi.root),
                 "CLAUDEBOT_UPDATE_STATE": str(pi.state)}, capture_output=True, text=True)
        assert undone.returncode == 0, undone.stderr
        assert pi.live() == __version__ and not (pi.root / "trial.json").exists()
        assert "was interrupted" in web.update_status()["message"]
    assert "interrupted twice" in pi.run() and pi.live() == __version__


def test_going_back_sticks(pi):
    pi.publish("7.0.1")
    pi.run()
    assert pi.run("back") == f"Version {__version__} is installed" and pi.live() == __version__
    assert "You went back from it" in pi.run() and pi.live() == __version__
    assert "no earlier version" in pi.run("back")
    pi.publish("7.0.2")
    assert pi.run() == "Version 7.0.2 is installed"


def link(name):
    item = tarfile.TarInfo(name)
    item.type, item.linkname = tarfile.SYMTYPE, "/etc/passwd"
    return item


@pytest.mark.parametrize("data, changes, words", [
    (None, {"sha256": "0" * 64}, "damaged"),
    (None, {"needs": 2}, "new SD card image"),
    (None, {"version": "../../x"}, "version number"),
    (None, {"needs": "lots"}, "don't make sense"),
    (b"not an archive", {}, "unpacked"),
    (lambda: package("7.0.2"), {}, "isn't the version"),
    (lambda: package("7.0.1", {"robot/web.py": "def broken(:"}), {}, "mistake"),
    (lambda: package("7.0.1", {"robot/gyro.py": "import no_such_part"}), {}, "mistake"),
    (lambda: package("7.0.1", {"robot/../../escape": "x"}), {}, "shouldn't"),
    (lambda: package("7.0.1", {"/etc/escape": "x"}), {}, "shouldn't"),
    (lambda: package("7.0.1", {"etc/escape": "x"}), {}, "shouldn't"),
    (lambda: package("7.0.1", extra=[link("robot/link")]), {}, "shouldn't")])
def test_bad_updates_change_nothing(pi, data, changes, words):
    pi.publish("7.0.1", data() if callable(data) else data, **changes)
    assert words in pi.run()
    assert pi.live() == __version__ and pi.restarts == 0 and not (pi.root / "other").exists()
    assert not list(pi.root.parent.rglob("escape"))


def test_older_versions_and_no_releases(pi):
    assert pi.run() == "No update has been published yet"
    pi.publish("0.9.9")
    assert pi.run() == "Up to date"


def test_no_internet(pi, monkeypatch):
    monkeypatch.setattr(update, "SOURCE", "http://127.0.0.1:9")
    assert "couldn't reach GitHub" in pi.run()


def test_page_requests_are_checked(pi, tmp_path):
    assert web.ask_for_update("rm -rf") and not pi.request.exists()
    (pi.state / "status.json").write_text('{"state": "installing"}')
    assert "already" in web.ask_for_update("check")
    target = tmp_path / "precious"
    target.write_text("install")
    pi.request.symlink_to(target)
    assert update.take_order() == "" and target.exists() and not pi.request.is_symlink()
    os.mkfifo(pi.request)
    assert update.take_order() == ""


def test_the_packed_update_is_what_robots_expect(pi, tmp_path):
    out = tmp_path / "out"
    subprocess.run([sys.executable, os.path.join(HERE, "image", "make_update.py"), str(out)],
                   check=True)
    details = json.loads((out / "update.json").read_text())
    data = (out / f"claudebot-{__version__}.tar.gz").read_bytes()
    assert details["version"] == __version__ and details["notes"]
    assert details["sha256"] == hashlib.sha256(data).hexdigest()
    update.unpack(data, str(tmp_path / "fresh"))
    assert recover.version_in(tmp_path / "fresh" / "robot") == __version__


def test_services_answer_the_way_older_updaters_expect():
    """The version being replaced asks these questions, so the answers must never change shape."""
    from robot import daemon
    agent = types.SimpleNamespace(busy=False, finished=0)
    bank = types.SimpleNamespace(error=None)
    hardware = type("H", (daemon.Handler,), {"service": types.SimpleNamespace(bank=bank)})
    page = type("P", (web.Handler,), {"agent": agent, "auth": web.Auth()})
    servers = [http.server.ThreadingHTTPServer(("127.0.0.1", 0), h) for h in (hardware, page)]
    for server in servers:
        threading.Thread(target=server.serve_forever, daemon=True).start()
    first, second = (f"http://127.0.0.1:{s.server_port}" for s in servers)
    assert update.HARDWARE.endswith("/version") and update.PAGE.endswith("/api/local")
    assert update.ask(first + "/version") == {"version": __version__, "pid": os.getpid(),
                                              "ready": True}
    bank.error = "Still starting up"
    assert update.ask(first + "/version")["ready"] is False
    answer = update.ask(second + "/api/local")
    assert answer["version"] == __version__ and answer["pid"] == os.getpid()
    assert isinstance(answer["idle_seconds"], int)
    agent.busy = True
    assert update.ask(second + "/api/local")["idle_seconds"] == 0
    for server in servers:
        server.shutdown()
