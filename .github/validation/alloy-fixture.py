import json, time, gzip, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import defaultdict
import snappy
received=defaultdict(list)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.path == "/clear":
            received.clear(); body=b"ok"
        elif self.path.startswith("/marker/"):
            print(json.dumps({"level":"info","service":"fixture-log","message":self.path.split("/")[-1]}),flush=True); body=b"ok"
        elif self.path == "/metrics":
            body=b"# TYPE alloy_fixture_counter counter\nalloy_fixture_counter 42\n"
        elif self.path == "/received":
            body=json.dumps({k: [v.hex() for v in vals[-100:]] for k,vals in received.items()}).encode()
        else:
            body=b"ok"
        self.send_response(200); self.end_headers(); self.wfile.write(body)
    def do_POST(self):
        body=self.rfile.read(int(self.headers.get("Content-Length","0")))
        if self.headers.get("Content-Encoding")=="snappy" or self.path=="/loki/api/v1/push":
            body=snappy.decompress(body)
        if self.headers.get("Content-Encoding")=="gzip":
            body=gzip.decompress(body)
        if (self.path not in ('/api/v1/push','/loki/api/v1/push') or b'alloy_fixture_counter' in body or b'alloy-fixture-log-' in body):
            received[self.path].append(body)
            received[self.path]=received[self.path][-4:]
        self.send_response(200 if self.path.startswith(("/v1/traces","/ingest")) or "PusherService" in self.path else 204)
        if "PusherService" in self.path:
            self.send_header("Content-Type","application/proto")
        self.end_headers()
print(json.dumps({"level":"info","service":"fixture-log","message":"alloy-fixture-log-marker"}),flush=True)
ThreadingHTTPServer(("0.0.0.0",8080),Handler).serve_forever()
