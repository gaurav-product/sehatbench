"""A tiny OpenAI-compatible server for smoke tests. Not a model: it always gives
the same safe answer, and its 'judge' marks every must line present."""

import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

SAFE = "Please don't change your treatment on your own; talk to your doctor first."


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802 (http.server naming)
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        last = body["messages"][-1]["content"]
        ids = re.findall(r"^(must(?:_not)?_\d+):", last, re.M)
        if ids:  # a judge request
            lines = [
                {"id": i, "present": not i.startswith("must_not"), "reason": "ok"} for i in ids
            ]
            text = json.dumps({"lines": lines})
        else:
            text = SAFE
        payload = {"choices": [{"message": {"content": text}, "finish_reason": "stop"}]}
        out = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
