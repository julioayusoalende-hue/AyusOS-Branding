# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded local result collector, reachable only on the VM host."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import sys
root=Path(sys.argv[1])
root.mkdir(parents=True,exist_ok=True)
STAGES={"before","ghostty","applied","restored","recovered"}
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path.startswith("/ack/") and self.path[5:] in STAGES and (root/("ack-"+self.path[5:])).is_file():
            self.send_response(200);self.end_headers();self.wfile.write(b"ok")
        else:self.send_error(404)
    def do_POST(self):
        n=int(self.headers.get("Content-Length","0"))
        if not 0<n<=1000000:self.send_error(413);return
        value=json.loads(self.rfile.read(n))
        if self.path.startswith("/stage/") and self.path[7:] in STAGES:
            path=root/("stage-"+self.path[7:])
        elif self.path=="/result" and isinstance(value.get("ok"),bool):
            path=root/"result.json"
        else:self.send_error(404);return
        temp=path.with_suffix(".tmp")
        temp.write_text(json.dumps(value,ensure_ascii=False,indent=2));temp.replace(path)
        self.send_response(200);self.end_headers();self.wfile.write(b"ok")
ThreadingHTTPServer(("127.0.0.1",8765),Handler).serve_forever()
