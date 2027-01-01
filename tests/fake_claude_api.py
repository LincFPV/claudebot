"""Stands in for Anthropic's API so the real Claude Code CLI can be tested without an account."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT = [
    ("I'll take a look.", "mcp__robot__look", {}),
    ("Clear ahead. Rolling forward.", "mcp__robot__drive",
     {"left": 30, "right": 30, "seconds": 0.5}),
    ("Now a program.", "mcp__robot__run_program",
     {"code": "from robot import Robot\nprint(Robot().drive(20, -20, seconds=0.4)['finished'])"}),
    ("All done, that was fun.", None, None),
]


class FakeApi(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    requests = []
    slow_tool = False

    def log_message(self, *_):
        pass

    def _reply(self, body, kind="application/json"):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):
        self._reply(b"")

    def do_GET(self):
        self._reply(b"{}")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        if "/messages" not in self.path or "count_tokens" in self.path:
            return self._reply(b'{"input_tokens": 10}')
        names = [t.get("name") for t in body.get("tools", [])]
        if "mcp__robot__look" not in names:
            step = ("ok", None, None)
        else:
            self.requests.append({"headers": dict(self.headers), "body": body})
            turn = sum(b.get("type") == "tool_use" for m in body["messages"]
                       if m["role"] == "assistant" and isinstance(m["content"], list)
                       for b in m["content"])
            step = SCRIPT[min(turn, len(SCRIPT) - 1)]
            if self.slow_tool:
                step = ("Going far.", "mcp__robot__drive", {"left": 50, "right": 50, "seconds": 9})
        return self._reply(self._stream(body, step), "text/event-stream")

    @staticmethod
    def _stream(body, step):
        said, tool, args = step
        events = [{"type": "message_start", "message": {
            "id": "msg_test", "type": "message", "role": "assistant", "content": [],
            "model": body.get("model", "test"), "stop_reason": None, "stop_sequence": None,
            "usage": {"input_tokens": 10, "output_tokens": 1}}},
            {"type": "content_block_start", "index": 0,
             "content_block": {"type": "text", "text": ""}},
            {"type": "content_block_delta", "index": 0,
             "delta": {"type": "text_delta", "text": said}},
            {"type": "content_block_stop", "index": 0}]
        if tool:
            events += [{"type": "content_block_start", "index": 1, "content_block": {
                "type": "tool_use", "id": f"toolu_{len(FakeApi.requests)}", "name": tool,
                "input": {}}},
                {"type": "content_block_delta", "index": 1, "delta": {
                    "type": "input_json_delta", "partial_json": json.dumps(args)}},
                {"type": "content_block_stop", "index": 1}]
        events += [{"type": "message_delta", "delta": {
            "stop_reason": "tool_use" if tool else "end_turn", "stop_sequence": None},
            "usage": {"output_tokens": 20}}, {"type": "message_stop"}]
        return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def start():
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeApi)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{server.server_port}"
