"""Runs the Claude Code CLI and turns its output into events for the web page."""

import base64
import json
import logging
import os
import signal
import subprocess
import sys
import tempfile
import threading
from collections import OrderedDict, deque

from . import config

log = logging.getLogger("claudebot.agent")

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.environ.get("CLAUDEBOT_STATE", "/var/lib/claudebot")
TOKEN_FILE = os.environ.get("CLAUDEBOT_TOKEN_FILE", "/etc/claudebot/claude-token")
CLAUDE = os.environ.get("CLAUDEBOT_CLAUDE", "claude")
KEEP_PHOTOS = 12


def read_token():
    try:
        with open(TOKEN_FILE, encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def save_token(token):
    fd = os.open(TOKEN_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(token.strip() + "\n")


class Agent:
    """One conversation with Claude, and the list of events the page shows."""

    def __init__(self, robot):
        self._robot = robot
        self._events = deque(maxlen=400)
        self._next = 1
        self._photos = OrderedDict()
        self._cond = threading.Condition()
        self._proc = None
        self._stopping = False
        self.busy = False
        self.session = None

    # ---- events --------------------------------------------------------------------------

    def _emit(self, kind, **data):
        with self._cond:
            self._events.append({"n": self._next, "kind": kind, **data})
            self._next += 1
            self._cond.notify_all()

    def events_after(self, n, wait):
        """Events newer than n, waiting a while if there are none yet."""
        with self._cond:
            if n >= self._next:   # the page is from before a restart
                n = 0
            if self._next - 1 <= n:
                self._cond.wait(wait)
            return {"events": [e for e in self._events if e["n"] > n], "busy": self.busy}

    def photo(self, key):
        return self._photos.get(key)

    def _keep_photo(self, block):
        source = block.get("source") or {}
        data = source.get("data") or block.get("data")
        if not data:
            return
        with self._cond:
            key = str(self._next)
            self._photos[key] = base64.b64decode(data)
            while len(self._photos) > KEEP_PHOTOS:
                self._photos.popitem(last=False)
        self._emit("photo", id=key)

    # ---- control -------------------------------------------------------------------------

    def send(self, message):
        """Start working on a message. Returns a problem, or None if it started."""
        if not read_token():
            return "Add your Claude token in Settings first"
        with self._cond:
            if self.busy:
                return "Claude is still working. Press Stop first"
            self.busy = True
            self._stopping = False
        self._emit("you", text=message)
        threading.Thread(target=self._run, args=(message,), daemon=True).start()
        return None

    def stop(self):
        """Stop Claude and the motors."""
        self._stopping = True
        self._kill()
        self._robot.stop()

    def new_conversation(self):
        if self.busy:
            return "Claude is still working. Press Stop first"
        self.session = None
        with self._cond:
            self._events.clear()
        self._emit("cleared")
        return None

    def _kill(self):
        proc = self._proc
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    # ---- running the CLI --------------------------------------------------------------------

    def _system_prompt(self, cfg):
        with open(os.path.join(HERE, "prompt.md"), encoding="utf-8") as f:
            prompt = f.read()
        if cfg["ROBOT_DESCRIPTION"]:
            prompt += f"\nYour builder describes your body like this: {cfg['ROBOT_DESCRIPTION']}\n"
        if cfg["ULTRASONIC"] == "on":
            prompt += (f"\nYou have a forward ultrasonic sensor. Forward moves stop by themselves "
                       f"{cfg['STOP_DISTANCE_CM']} cm from an obstacle. It can miss soft, thin or "
                       "angled things, and it can't see drops.\n")
        else:
            prompt += "\nYou have no distance sensor, so nothing stops you from hitting things.\n"
        try:
            with open(os.path.join(STATE, "notes.md"), encoding="utf-8") as f:
                prompt += "\nNotes you saved earlier:\n" + f.read()
        except OSError:
            pass
        return prompt

    def _command(self, cfg, prompt_file):
        server = {"command": sys.executable, "args": ["-m", "robot.mcp_server"],
                  "env": {"PYTHONPATH": os.path.dirname(HERE),
                          "CLAUDEBOT_NOTES": os.path.join(STATE, "notes.md")}}
        cmd = [CLAUDE, "-p", "--output-format", "stream-json", "--verbose",
               "--mcp-config", json.dumps({"mcpServers": {"robot": server}}),
               "--strict-mcp-config", "--tools", "", "--allowedTools", "mcp__robot",
               "--permission-mode", "dontAsk", "--system-prompt-file", prompt_file,
               "--max-turns", str(cfg["MAX_TURNS"])]
        if cfg["CLAUDE_MODEL"]:
            cmd += ["--model", cfg["CLAUDE_MODEL"]]
        if self.session:
            cmd += ["--resume", self.session]
        return cmd

    @staticmethod
    def _environment():
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("ANTHROPIC_", "CLAUDE_CODE_"))}
        # Lets the test suite point the real CLI at a fake server.
        if "CLAUDEBOT_TEST_API" in os.environ:
            env["ANTHROPIC_BASE_URL"] = os.environ["CLAUDEBOT_TEST_API"]
        token = read_token()
        env["ANTHROPIC_API_KEY" if token.startswith("sk-ant-api") else
            "CLAUDE_CODE_OAUTH_TOKEN"] = token
        env.update(HOME=STATE, MCP_TOOL_TIMEOUT="400000",
                   CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
        return env

    def _run(self, message):
        problem = None
        try:
            cfg = config.load()
            workdir = os.path.join(STATE, "work")
            os.makedirs(workdir, exist_ok=True)
            prompt_file = os.path.join(STATE, "system-prompt.md")
            with open(prompt_file, "w", encoding="utf-8") as f:
                f.write(self._system_prompt(cfg))
            with tempfile.TemporaryFile() as errors:
                self._proc = subprocess.Popen(
                    self._command(cfg, prompt_file), cwd=workdir, env=self._environment(),
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors,
                    start_new_session=True)
                if self._stopping:
                    self._kill()
                try:
                    self._proc.stdin.write(message.encode())
                    self._proc.stdin.close()
                except BrokenPipeError:
                    pass
                finished = False
                for line in self._proc.stdout:
                    try:
                        finished = self._on_message(json.loads(line)) or finished
                    except ValueError:
                        continue
                self._proc.wait()
                if not finished:
                    errors.seek(0)
                    detail = errors.read().decode("utf-8", "replace").strip()[-600:]
                    problem = f"Claude stopped unexpectedly. {detail}".strip()
        except FileNotFoundError:
            problem = ("Claude Code is still downloading. That happens once, on the "
                       "first start, and takes a few minutes. Try again shortly")
        except Exception as exc:
            log.exception("Claude run failed")
            problem = f"{type(exc).__name__}: {exc}"
        finally:
            try:
                self._robot.stop()
            except Exception as exc:
                log.warning("Could not stop the motors: %s", exc)
            with self._cond:
                self.busy = False
            if self._stopping:
                self._emit("note", text="Stopped")
            elif problem:
                self._emit("error", text=problem)
            self._emit("idle")

    def _on_message(self, msg):
        """Handle one line of CLI output. True means the run ended properly."""
        kind = msg.get("type")
        if msg.get("session_id"):
            self.session = msg["session_id"]
        if kind == "assistant" and not msg.get("error"):
            for block in msg.get("message", {}).get("content", []):
                if block.get("type") == "text" and block["text"].strip():
                    self._emit("claude", text=block["text"])
                elif block.get("type") == "tool_use":
                    self._emit("tool", name=block["name"].replace("mcp__robot__", ""),
                               input=block.get("input") or {})
        elif kind == "user":
            content = msg.get("message", {}).get("content")
            for block in content if isinstance(content, list) else []:
                if block.get("type") != "tool_result":
                    continue
                inner = block.get("content")
                for part in inner if isinstance(inner, list) else [{"type": "text",
                                                                   "text": str(inner)}]:
                    if part.get("type") == "image":
                        self._keep_photo(part)
                    elif part.get("type") == "text" and not part["text"].startswith("[Image: "):
                        self._emit("result", text=part["text"][:1500],
                                   failed=bool(block.get("is_error")))
        elif kind == "result":
            if msg.get("subtype") == "error_max_turns":
                self._emit("note", text="Paused after its step limit. Say “keep going” to continue")
            elif msg.get("is_error"):
                detail = msg.get("result") or "; ".join(map(str, msg.get("errors") or []))
                self._emit("error", text=str(detail or msg.get("subtype"))[:600])
            return True
        return False
